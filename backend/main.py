import asyncio
import contextlib
import time
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import export, session
from .cleaning import Action, clean, summarize_changes
from .data import MAX_BYTES, SAMPLE, formatted, load_sample, parse_file, profile, records
from .ml import detect

DatasetKey = Annotated[str, Header(alias="X-Dataset", min_length=32, max_length=32)]
OptionalKey = Annotated[str | None, Header(alias="X-Dataset", max_length=32)]


def prune_sessions():
    with session.LOCK:
        session.prune()


@contextlib.asynccontextmanager
async def lifespan(app):
    async def sweep():
        while True:
            await asyncio.sleep(30)
            await run_in_threadpool(prune_sessions)

    task = asyncio.create_task(sweep())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="DataMedic", version="1.0.0", lifespan=lifespan)


@app.middleware("http")
async def headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(ValueError)
async def bad_input(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


def get_dataset(key):
    session.prune()
    ds = session.SESSIONS.get(key)
    if ds is None:
        raise HTTPException(404, "This dataset has expired. Load the sample or upload your file again.")
    ds.expires = time.monotonic() + session.TTL
    return ds


@app.get("/api/health")
def health():
    return {"status": "ok", "maxUploadBytes": MAX_BYTES}


@app.post("/api/sample", status_code=201)
def sample(key: OptionalKey = None):
    with session.LOCK:
        df, labels = load_sample()
        return session.create("retail_orders.csv", df, labels, replace=key)


@app.get("/api/sample/download")
def sample_download():
    return FileResponse(SAMPLE, filename="retail_orders_labeled.csv", media_type="text/csv")


@app.post("/api/datasets", status_code=201)
async def upload(request: Request, filename: Annotated[str, Query(min_length=1, max_length=200)], key: OptionalKey = None):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "The file exceeds the upload limit.")
        raw.extend(chunk)

    def process():
        with session.LOCK:
            name = filename.replace("\\", "/").rsplit("/", 1)[-1]
            df = parse_file(name, raw)
            return session.create(name, df, replace=key)

    return await run_in_threadpool(process)


@app.get("/api/dataset")
def snapshot(key: DatasetKey):
    with session.LOCK:
        return get_dataset(key).state()


@app.delete("/api/dataset", status_code=204)
def delete(key: DatasetKey):
    with session.LOCK:
        session.SESSIONS.pop(key, None)


@app.get("/api/rows")
def list_rows(key: DatasetKey, q: Annotated[str, Query(max_length=250)] = "",
              column: Annotated[str, Query(max_length=150)] = "", value: Annotated[str, Query(max_length=4096)] = "",
              issue: Literal["all", "missing", "duplicates", "invalid", "isolation", "lof"] = "all",
              sort: Annotated[str, Query(max_length=150)] = "", direction: Literal["asc", "desc"] = "asc",
              page: Annotated[int, Query(ge=1)] = 1, size: Annotated[int, Query(ge=1, le=100)] = 20):
    with session.LOCK:
        ds = get_dataset(key)
        source, schema = ds.current
        df = source
        if issue == "missing":
            df = df[df.isna().any(axis=1)]
        elif issue == "duplicates":
            df = df[df.duplicated()]
        elif issue == "invalid":
            mask = df.isna().all(axis=1) & False
            for name, kind in schema.items():
                mask |= df[name].notna() & formatted(df[name], kind).isna()
            df = df[mask]
        elif issue in {"isolation", "lof"}:
            ids = {r["id"] for r in ds.detection["models"].get(issue, {}).get("rows", [])}
            df = df[df.index.isin(ids)]
        if column and value:
            if column not in schema:
                raise ValueError("Unknown filter column.")
            df = df[df[column].astype("string").str.contains(value, case=False, regex=False, na=False)]
        if q:
            match = df.isna().all(axis=1) & False
            for name in df.columns:
                match |= df[name].astype("string").str.contains(q, case=False, regex=False, na=False)
            df = df[match]
        if sort:
            if sort not in schema:
                raise ValueError("Unknown sort column.")
            ordered = formatted(df[sort], schema[sort]).sort_values(ascending=direction == "asc", kind="stable")
            df = df.loc[ordered.index]
        start = (page - 1) * size
        return {"total": len(df), "rows": records(df.iloc[start:start+size]), "revision": ds.revision}


class DetectionRequest(BaseModel):
    sensitivity: float = Field(ge=1, le=20)


@app.post("/api/detect")
def rerun(key: DatasetKey, body: DetectionRequest):
    with session.LOCK:
        ds = get_dataset(key)
        ds.detection = detect(*ds.current, body.sensitivity)
        ds.sensitivity = body.sensitivity
        ds.pending = None
        return ds.state()


class PreviewRequest(BaseModel):
    actions: list[Action] = Field(min_length=1, max_length=60)


@app.post("/api/clean/preview")
def preview(key: DatasetKey, body: PreviewRequest):
    with session.LOCK:
        ds = get_dataset(key)
        approved = {r["id"] for model in ds.detection["models"].values() for r in model["rows"]}
        updated = clean(*ds.current, body.actions, approved)
        token = uuid.uuid4().hex
        result = {"token": token, "before": ds.quality, "after": profile(*updated),
                  **summarize_changes(ds.current[0], updated[0])}
        ds.pending = (token, updated, any(action.kind == "remove" for action in body.actions))
        return result


class ApplyRequest(BaseModel):
    token: str = Field(min_length=32, max_length=32)
    approveRemoval: bool = False


@app.post("/api/clean/apply")
def apply(key: DatasetKey, body: ApplyRequest):
    with session.LOCK:
        ds = get_dataset(key)
        if not ds.pending or ds.pending[0] != body.token:
            raise HTTPException(409, "Preview the current changes before applying.")
        if ds.pending[2] and not body.approveRemoval:
            raise HTTPException(409, "Explicit approval is required to remove flagged records.")
        ds.history = [*ds.history, ds.current][-3:]
        ds.mutate(ds.pending[1])
        return ds.state()


@app.post("/api/clean/{operation}")
def restore(key: DatasetKey, operation: Literal["undo", "reset"]):
    with session.LOCK:
        ds = get_dataset(key)
        if operation == "undo":
            if not ds.history:
                raise HTTPException(409, "No cleaning changes to undo.")
            ds.mutate(ds.history.pop())
        elif ds.current is not ds.original:
            ds.history = [*ds.history, ds.current][-3:]
            ds.mutate(ds.original)
        else:
            ds.pending = None
        return ds.state()


@app.get("/api/export/{kind}")
def download(key: DatasetKey, kind: Literal["csv", "xlsx", "html"]):
    with session.LOCK:
        ds = get_dataset(key)
        if kind == "html":
            value, media = export.report(ds), "text/html"
        elif kind == "csv":
            value, media = export.csv(ds.current[0]), "text/csv"
        else:
            value, media = export.xlsx(ds.current[0]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return Response(value, media_type=media, headers={"Content-Disposition": f'attachment; filename="datamedic.{"report.html" if kind == "html" else kind}"'})


DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
