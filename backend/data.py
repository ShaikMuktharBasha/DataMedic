import csv
import io
import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook

MAX_BYTES = int(os.getenv("DATAMEDIC_MAX_MB", "4" if os.getenv("VERCEL") else "5")) * 1024**2
MAX_ROWS = 10_000
MAX_COLS = 60
MAX_CELL = 4096
SAMPLE = Path(__file__).resolve().parent / "sample.csv"
MISSING = {"", "na", "n/a", "null", "nan"}
TYPES = {"Number", "Date", "Email", "Boolean", "Text"}


def parse_file(name, raw):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("File is empty or exceeds the upload limit.")
    ext = Path(name).suffix.lower()
    if ext == ".csv":
        try:
            decoded = raw.decode("utf-8-sig")
            if "\x00" in decoded:
                raise ValueError("CSV contains binary data.")
            rows = csv.reader(io.StringIO(decoded, newline=""), strict=True)
            return from_rows(rows)
        except (UnicodeError, csv.Error) as exc:
            raise ValueError("Upload a valid UTF-8 CSV with consistent, comma-separated rows.") from exc
    if ext != ".xlsx":
        raise ValueError("Choose a CSV or XLSX file.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            if len(members) > 500 or sum(x.file_size for x in members) > 20 * 1024**2:
                raise ValueError("Workbook expands beyond the supported size.")
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True, keep_links=False)
        try:
            sheet = workbook.worksheets[0]
            sheet.reset_dimensions()
            return from_rows(sheet.values, spreadsheet=True)
        finally:
            workbook.close()
    except ValueError:
        raise
    except MemoryError:
        raise
    except Exception as exc:
        raise ValueError("This workbook could not be read as XLSX.") from exc


def from_rows(rows, spreadsheet=False):
    rows = iter(rows)
    header = [str(x).strip() if x is not None else "" for x in next(rows, ())]
    if spreadsheet:
        while header and not header[-1]:
            header.pop()
    if not header or len(header) > MAX_COLS or any(not x or len(x) > 150 for x in header):
        raise ValueError(f"Use 1–{MAX_COLS} named columns with headers up to 150 characters.")
    if len(set(header)) != len(header):
        raise ValueError("Column names must be unique.")
    data = []
    for line, row in enumerate(rows, 2):
        if line > MAX_ROWS + 1:
            raise ValueError(f"Use at most {MAX_ROWS:,} data rows.")
        if not row:
            continue
        if spreadsheet:
            if any(value is not None for value in row[len(header):]):
                raise ValueError(f"Row {line} has data outside the header.")
            row = list(row[:len(header)]) + [None] * max(0, len(header) - len(row))
        if len(row) != len(header):
            raise ValueError(f"Row {line} has {len(row)} cells. Expected {len(header)}.")
        cells = [str(value).strip() if value is not None else "" for value in row]
        if any(len(cell) > MAX_CELL for cell in cells):
            raise ValueError(f"Cells must be at most {MAX_CELL:,} characters.")
        data.append([None if cell.lower() in MISSING else cell for cell in cells])
    if not data:
        raise ValueError("Include at least one data row.")
    df = pd.DataFrame(data, columns=header, dtype=object)
    df.index = pd.RangeIndex(1, len(df) + 1)
    return df


def formatted(series, kind):
    values = series.astype("string")
    if kind == "Number":
        out = pd.to_numeric(values, errors="coerce").astype(float)
        return out.where(np.isfinite(out))
    if kind == "Date":
        date_like = values.str.match(r"^(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})(?:[ T].+)?$", na=False)
        return pd.to_datetime(values.where(date_like), format="mixed", errors="coerce", utc=True)
    if kind == "Email":
        return values.where(values.str.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", na=False))
    if kind == "Boolean":
        return values.str.lower().map({"true": "true", "false": "false", "yes": "true", "no": "false"})
    return values


def infer(series, name):
    if series.notna().sum() == 0:
        return "Text"
    lower = name.lower()
    if "email" in lower:
        return "Email"
    if lower in {"date", "timestamp"} or lower.endswith(("_date", "_at")):
        return "Date"
    present = series.dropna()
    if present.astype(str).str.fullmatch(r"0\d+").any():
        candidates = ["Boolean", "Date", "Email"]
    else:
        candidates = ["Number", "Boolean", "Date", "Email"]
    for kind in candidates:
        if formatted(present, kind).notna().mean() >= 0.75:
            return kind
    return "Text"


def records(df):
    return [{"id": int(idx), "values": [None if pd.isna(v) else v for v in row]}
            for idx, row in zip(df.index, df.itertuples(index=False, name=None))]


def profile(df, schema):
    columns, recommendations = [], []
    for name, kind in schema.items():
        source = df[name]
        parsed = formatted(source, kind)
        missing = int(source.isna().sum())
        invalid = int((source.notna() & parsed.isna()).sum())
        specs = {"median": None, "min": None, "max": None}
        distribution = []
        if kind == "Number" and parsed.notna().any():
            values = parsed.dropna().astype(float)
            low, high = float(values.min()), float(values.max())
            scale = max(abs(low), abs(high), 1.0)
            normalized = values.to_numpy() / scale
            start, end = np.quantile(normalized, [.05, .95])
            if low == high:
                distribution = [{"label": f"{low:.4g}", "count": len(values)}]
            else:
                if start >= end or (end - start) >= .6 * (normalized.max() - normalized.min()):
                    start, end = normalized.min(), normalized.max()
                middle = normalized[(normalized >= start) & (normalized <= end)]
                counts, edges = np.histogram(middle, bins=10, range=(start, end))
                distribution = [{"label": f"{a*scale:.4g}", "count": int(count), "end": f"{b*scale:.4g}"}
                                for a, b, count in zip(edges, edges[1:], counts)]
                if (normalized < start).any():
                    distribution.insert(0, {"label": f"< {start*scale:.4g}", "count": int((normalized < start).sum())})
                if (normalized > end).any():
                    distribution.append({"label": f"> {end*scale:.4g}", "count": int((normalized > end).sum())})
            specs = {"median": float(np.median(normalized) * scale), "min": low, "max": high}
        elif kind != "Number":
            distribution = [{"label": str(key) if len(str(key)) <= 160 else str(key)[:159] + "…", "count": int(count)}
                            for key, count in parsed.value_counts().head(10).items()]
        unique = int(source.nunique())
        columns.append({"name": name, "type": kind, "missing": missing, "invalid": invalid,
                        "unique": unique, "distribution": distribution, **specs})
        if invalid or (kind in {"Number", "Date", "Boolean"} and
                       (kind != "Number" or any(isinstance(v, str) for v in source.dropna()))):
            if invalid or kind == "Number" or (source.notna() & source.ne(
                parsed.dt.strftime("%Y-%m-%dT%H:%M:%SZ") if kind == "Date" else parsed
            ).fillna(False)).any():
                recommendations.append({"kind": "convert", "column": name, "target": kind})
        if missing and parsed.notna().any():
            recommendations.append({"kind": "impute", "column": name})
    rows = len(df)
    duplicates = int(df.duplicated().sum())
    if duplicates:
        recommendations.insert(0, {"kind": "deduplicate"})
    missing = sum(col["missing"] for col in columns)
    invalid = sum(col["invalid"] for col in columns)
    cells = max(1, rows * len(columns))
    parts = {"Completeness": round(100 * (1 - missing / cells), 2) if rows else 0,
             "Uniqueness": round(100 * (1 - duplicates / max(1, rows)), 2) if rows else 0,
             "Validity": round(100 * (1 - invalid / max(1, cells - missing)), 2) if rows else 0}
    score = round(.45 * parts["Completeness"] + .30 * parts["Uniqueness"] + .25 * parts["Validity"], 1)
    return {"rows": rows, "columns": columns, "missing": missing, "invalid": invalid,
            "duplicates": duplicates, "score": score, "parts": parts, "recommendations": recommendations}


def load_sample():
    df = parse_file("sample.csv", SAMPLE.read_bytes())
    labels = set(df.index[df.pop("injected_anomaly").eq("1")].tolist())
    return df, labels
