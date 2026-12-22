import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from backend import session
from backend.data import MAX_BYTES
from backend.evaluate import evaluate
from backend.main import app
from backend.redis_sessions import pack, unpack


@pytest.fixture
def client():
    session.SESSIONS.clear()
    with TestClient(app) as client:
        yield client
    session.SESSIONS.clear()


def upload(client, source, filename="test.csv"):
    return client.post("/api/datasets", params={"filename": filename}, content=source)


def test_csv_profile_exploration_and_exports(client):
    source = b"price,region,email\n10,North,a@example.com\n,South,invalid\n10,North,a@example.com\n30,West,b@example.com"
    response = upload(client, source)
    assert response.status_code == 201
    body = response.json()
    headers = {"X-Dataset": body["id"]}
    p = body["profile"]
    assert (p["rows"], p["missing"], p["duplicates"], p["invalid"]) == (4, 1, 1, 1)
    assert p["score"] == 86.5
    assert body["detection"]["reason"]
    rows = client.get("/api/rows?issue=invalid&column=region&value=sou", headers=headers).json()
    assert [r["id"] for r in rows["rows"]] == [2]
    order = client.get("/api/rows?sort=price&direction=desc&size=2", headers=headers).json()
    assert [r["id"] for r in order["rows"]] == [4, 1]
    csv = client.get("/api/export/csv", headers=headers)
    assert csv.content.decode("utf-8-sig").startswith("price,region,email")
    assert csv.headers["cache-control"] == "no-store"
    workbook = client.get("/api/export/xlsx", headers=headers)
    assert list(load_workbook(io.BytesIO(workbook.content)).active.values)[1][1] == "North"
    report = client.get("/api/export/html", headers=headers)
    assert "Health = 45% completeness" in report.text
    assert client.delete("/api/dataset", headers=headers).status_code == 204
    assert client.get("/api/dataset", headers=headers).status_code == 404


@pytest.mark.parametrize("content,name,status", [
    (b"a,b\n1\n", "bad.csv", 422),
    (b"a,a\n1,2\n", "bad.csv", 422),
    (b"a\n\x00\n", "bad.csv", 422),
    (b"garbage", "bad.xlsx", 422),
    (b"a\n1\n", "bad.xls", 422),
    (b"", "empty.csv", 422),
])
def test_rejects_bad_uploads(client, content, name, status):
    assert upload(client, content, name).status_code == status


def test_rejects_oversized_upload(client):
    assert upload(client, b"a" * (MAX_BYTES + 1), "large.csv").status_code == 413


def test_xlsx_and_constant_columns(client):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["a", "b"])
    for _ in range(6):
        sheet.append([1])
    file = io.BytesIO()
    workbook.save(file)
    response = upload(client, file.getvalue(), "sheet.xlsx")
    assert response.status_code == 201
    d = response.json()
    assert d["profile"]["missing"] == 6
    assert d["detection"]["reason"]


def test_cleaning_preview_approval_and_undo(client):
    data = client.post("/api/sample").json()
    headers = {"X-Dataset": data["id"]}
    flag = data["detection"]["models"]["isolation"]["rows"][0]["id"]
    actions = [{"kind": "remove", "ids": [flag]}, {"kind": "deduplicate"},
               {"kind": "convert", "column": "order_date", "target": "Date"},
               {"kind": "impute", "column": "order_date"}]
    preview = client.post("/api/clean/preview", headers=headers, json={"actions": actions})
    assert preview.status_code == 200, preview.text
    p = preview.json()
    assert p["after"]["rows"] == data["profile"]["rows"] - 17
    assert p["after"]["invalid"] == 0
    assert client.get("/api/dataset", headers=headers).json()["profile"] == data["profile"]
    path = "/api/clean/apply"
    assert client.post(path, headers=headers, json={"token": p["token"]}).status_code == 409
    result = client.post(path, headers=headers, json={"token": p["token"], "approveRemoval": True})
    assert result.status_code == 200
    assert result.json()["profile"] == p["after"]
    assert client.post(path, headers=headers, json={"token": p["token"], "approveRemoval": True}).status_code == 409
    assert client.post("/api/clean/undo", headers=headers).json()["profile"] == data["profile"]
    p = client.post("/api/clean/preview", headers=headers, json={"actions": actions[1:]}).json()
    assert client.post(path, headers=headers, json={"token": p["token"]}).status_code == 200
    assert client.post("/api/clean/reset", headers=headers).json()["profile"] == data["profile"]
    assert client.post("/api/clean/undo", headers=headers).json()["profile"] == p["after"]


def test_models_reproducible_and_fixture_performance(client):
    first = client.post("/api/sample").json()
    headers = {"X-Dataset": first["id"]}
    again = client.post("/api/detect", headers=headers, json={"sensitivity": 5}).json()
    assert first["detection"] == again["detection"]
    assert "injected_anomaly" not in [col["name"] for col in first["profile"]["columns"]]
    stricter = client.post("/api/detect", headers=headers, json={"sensitivity": 1}).json()
    for name, model in first["detection"]["models"].items():
        assert stricter["detection"]["models"][name]["count"] < model["count"]
    for metrics in evaluate().values():
        assert metrics["precision"] >= .7
        assert metrics["recall"] >= .9


def test_formula_and_html_escape(client):
    response = upload(client, b"note\n=1+2\n", "<script>.csv")
    headers = {"X-Dataset": response.json()["id"]}
    assert "'=1+2" in client.get("/api/export/csv", headers=headers).text
    assert "<script>" not in client.get("/api/export/html", headers=headers).text
    result = client.get("/api/export/xlsx", headers=headers)
    cell = load_workbook(io.BytesIO(result.content)).active["A2"]
    assert cell.data_type == "s"


def test_shared_session_round_trip_preserves_preview_and_restore(client):
    data = client.post("/api/sample").json()
    headers = {"X-Dataset": data["id"]}
    dataset = session.SESSIONS[data["id"]]
    assert unpack(pack(dataset), session.Dataset).current[0].equals(dataset.original[0])
    preview = client.post("/api/clean/preview", headers=headers, json={"actions": [
        {"kind": "deduplicate"}, {"kind": "convert", "column": "order_value", "target": "Number"}
    ]}).json()
    restored = unpack(pack(dataset), session.Dataset)
    restored.expires = dataset.expires
    assert restored.pending[0] == preview["token"]
    assert restored.current is restored.original
    session.SESSIONS[data["id"]] = restored
    applied = client.post("/api/clean/apply", headers=headers, json={"token": preview["token"]})
    assert applied.status_code == 200
    assert applied.json()["profile"] == preview["after"]
    rollback = unpack(pack(restored), session.Dataset)
    rollback.expires = restored.expires
    session.SESSIONS[data["id"]] = rollback
    assert client.post("/api/clean/undo", headers=headers).json()["profile"] == data["profile"]
