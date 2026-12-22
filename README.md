# DataMedic

DataMedic profiles spreadsheet data, runs two unsupervised anomaly detectors, and previews cleaning changes before committing them. The React dashboard and FastAPI service run on a single origin in production.

[Open the live DataMedic dashboard](https://datamedic-mu.vercel.app)

## Run locally

Use Python 3.11+ and Node.js 22. From the project root:

```sh
python -m venv .venv
# PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn backend.main:app --reload
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 for the sample workspace or http://localhost:5173/?view=home for the landing page. To override settings, copy `.env.example` to `.env` and add `--env-file .env` to the Uvicorn command.

## Health and detection

Health is `0.45 × completeness + 0.30 × uniqueness + 0.25 × validity`, rounded to one decimal. Each component is a percentage rounded to two decimals first.

| Component | Calculation |
| --- | --- |
| Completeness | 100 × populated cells / all cells |
| Uniqueness | 100 × (rows minus duplicates after first occurrence) / rows |
| Validity | 100 × valid populated cells / populated cells, or 100 with no populated cells |

Profiling infers number, date, boolean, email, or text. A candidate type generally needs 75% agreement among populated cells. Email and date headers can supply a stronger hint. Blank cells and the case-insensitive tokens NA, N/A, NULL, and NaN are considered missing. Invalid formats are counted against the inferred or selected type.

Numeric and date features use median-centered robust scaling, falling back to standard deviation when the median absolute deviation is zero, with extreme inputs clipped for modeling. Categorical features use frequency-based rarity. Missingness indicators are used for eligible features. ID-named columns and uninformative features are skipped. Isolation Forest uses seed 42 and 100 trees. LOF uses up to 20 neighbors. Sensitivity targets the top ceiling(n × sensitivity / 100) scores per model and excludes scores tied at or below the median. Scores from different algorithms use different scales. Explanations describe feature deviations and category frequencies rather than model attribution or proof of bad data.

The deterministic fixture is [backend/sample.csv](backend/sample.csv). Its 376 records include 15 labeled injected anomalies. The built-in sample excludes the label from both the profile and ML input. Regenerate with `python -m backend.generate_sample` and evaluate with `python -m backend.evaluate`. This fixture checks reproducibility and validates the workflow under synthetic conditions.

The cleaning plan runs in order. Conversion can replace invalid values with missing values. Apply requires a current preview token and explicit approval for anomaly removal. Undo holds the last three changes. Reset restores the original values and inferred schema. Reports compare current quality to the upload baseline. Spreadsheet exports prefix formula-like text with an apostrophe.

## API

Swagger UI is at `/docs` and the schema is at `/openapi.json`. Keep the returned dataset ID private. Send it as an `X-Dataset` header for existing-dataset operations.

| Method and endpoint | Input and result |
| --- | --- |
| GET /api/health | Status and upload limit in bytes |
| POST /api/sample | Start a session with the built-in sample |
| GET /api/sample/download | Download the labeled CSV fixture |
| POST /api/datasets?filename=orders.csv | Raw CSV/XLSX file body, returns ID and dataset state |
| GET /api/dataset | Current profile, original baseline, model results, and revision |
| DELETE /api/dataset | Release the session immediately |
| GET /api/rows | Supports q, column, value, issue, sort, direction, page, and size |
| POST /api/detect | JSON `{"sensitivity":5}` |
| POST /api/clean/preview | JSON `{"actions":[{"kind":"deduplicate"}]}`, returns changes and token |
| POST /api/clean/apply | JSON `{"token":"…","approveRemoval":false}` |
| POST /api/clean/undo, /api/clean/reset | Restore the previous or original version |
| GET /api/export/{csv\|xlsx\|html} | Download current data or HTML report |

Upload and sample endpoints optionally accept the existing dataset header to replace that session. Invalid uploads return 422, oversized files return 413, stale previews return 409, and expired sessions return 404.

## Verification

```sh
python -m pytest -q
python -m backend.evaluate
cd frontend
npm run typecheck
npm run build
```

## Deploy

For Vercel, link the repository root to one project. `vercel.json` routes the Vite dashboard and FastAPI service through the same domain. Connect an expiring Redis store using the Marketplace integration or configure a TLS connection string in `KV_URL` or `REDIS_URL`. Store a generated Fernet key in the sensitive environment variable `DATAMEDIC_SESSION_KEY`. Sessions, pending previews, and undo history are encrypted before storage and expire after 30 minutes of inactivity by default. Vercel uploads are capped at 4 MiB to fit function request limits.

Connect a Git repository containing this project to [Render Blueprints](https://render.com/docs/infrastructure-as-code) and apply `render.yaml`. The Docker image builds and serves the UI and API together. Render checks `/api/health`. The Blueprint configures one free instance. For a local container, run `docker build -t datamedic .` and `docker run --rm -p 8000:8000 datamedic`.

Sessions live in one process, expire after 30 minutes of inactivity by default, and are lost on restart. Capacity pressure evicts the oldest inactive session. Keep a single instance and worker. The default upload limit is 5 MiB, 10,000 rows and 60 columns, with UTF-8 comma-delimited CSV and the first worksheet of XLSX supported. Public deployment has no user accounts. Use a private deployment or an access-controlled gateway for organizational data.
