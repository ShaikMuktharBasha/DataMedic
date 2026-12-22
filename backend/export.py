import io
from html import escape

from openpyxl import Workbook

WEIGHTS = "Health = 45% completeness + 30% uniqueness + 25% validity."


def safe_value(v):
    if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + v
    return v


def xlsx(df):
    stream = io.BytesIO()
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Cleaned data")
    sheet.append([safe_value(x) for x in df.columns])
    for row in df.itertuples(index=False, name=None):
        sheet.append([safe_value(v) for v in row])
    workbook.save(stream)
    return stream.getvalue()


def csv(df):
    safe = df.map(safe_value)
    safe.columns = [safe_value(x) for x in safe.columns]
    return safe.to_csv(index=False).encode("utf-8-sig")


def report(ds):
    p = ds.quality
    rows = "".join(f"<tr><th>{escape(c['name'])}</th><td>{escape(c['type'])}</td>"
                   f"<td>{c['missing']}</td><td>{c['invalid']}</td><td>{c['unique']}</td></tr>"
                   for c in p["columns"])
    summary = {"Health score": "score", "Rows": "rows", "Missing values": "missing",
               "Duplicates": "duplicates", "Invalid formats": "invalid"}
    comparison = "".join(f"<tr><th>{name}</th><td>{ds.baseline[key]}</td><td>{p[key]}</td></tr>"
                         for name, key in summary.items())
    parts = "".join(f"<li>{name}: {score:.2f}%</li>" for name, score in p["parts"].items())
    models = ds.detection["models"]
    anomalies = "".join(
        f"<h3>{label} ({models[key]['count']} flagged)</h3><ul>" +
        "".join(f"<li>Row {r['id']}: {r['score']:.5f} — " +
                escape("; ".join(f"{e['feature']}: {e['detail']}" for e in r["reasons"])) + "</li>"
                for r in models[key]["rows"]) + "</ul>"
        for key, label in [("isolation", "Isolation Forest"), ("lof", "Local Outlier Factor")] if key in models
    )
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>DataMedic quality report</title><style>body{{font:16px system-ui;color:#172924;max-width:900px;margin:4rem auto;padding:0 1rem}}
table{{border-collapse:collapse;width:100%;margin:1rem 0 2rem}}th,td{{text-align:left;border-bottom:1px solid #ddd;padding:.6rem}}
h1,h2{{color:#087957}}</style><h1>DataMedic quality report</h1><p>{escape(ds.name)}</p>
<h2>Quality comparison</h2><table><tr><th>Metric</th><th>Original</th><th>Current</th></tr>{comparison}</table>
<p>{WEIGHTS} Completeness measures populated cells, uniqueness measures nonduplicate rows, and validity measures populated cells matching inferred or selected types.</p>
<ul>{parts}</ul><h2>Column profile</h2><table><tr><th>Column</th><th>Type</th><th>Missing</th>
<th>Invalid</th><th>Unique</th></tr>{rows}</table><h2>Anomaly detection</h2>
<p>Sensitivity: {ds.sensitivity:g}%. Shared flags: {ds.detection['overlap']}.</p>
{escape(ds.detection['reason'] or '')}{anomalies}</html>"""
