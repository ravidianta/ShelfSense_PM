# ShelfSense backend (MVP)

FastAPI + OpenCV + SQLAlchemy (SQLite by default, PostgreSQL via `DATABASE_URL`). Plain HTML pages are served from `app/static/`.

## Run
    pip install -r requirements.txt
    python scripts/make_samples.py          # synthetic full/low/empty shelf photos
    uvicorn app.main:app --reload           # http://localhost:8000  (API docs: /docs)
Demo login: manager@store.com / shelfsense. Data is seeded on first start (8 shelves, 6 days of history).
Try it: Shelf monitoring page -> pick a shelf -> upload `samples/1_empty.jpg` -> alert appears on Alerts page.
Simulated camera feed: `python scripts/watch_folder.py samples http://localhost:8000` (file name = `<shelf_id>_*.jpg`).

## Layout
- `app/analysis.py`  zone-based detection: one zone per facing, edge density + saturation, then Full/Low/Empty by occupied ratio
- `app/alerts.py`    alert rules: severity, one open alert per shelf+kind (cooldown), auto-resolve on restock, optional Telegram
- `app/main.py`      REST API and static pages; `app/db.py` models; `app/seed.py` demo data

## API (maps to the Figma screens)
| Screen | Endpoint |
|---|---|
| Login | `POST /api/login` |
| Dashboard | `GET /api/dashboard` |
| Robot monitoring | `GET /api/robot`, `POST /api/robot/{pause,resume,dock}` |
| Shelf monitoring | `GET /api/shelves?status=&q=`, `GET /api/shelves/{id}`, `POST /api/scans` (form: shelf_id, file), `GET /api/scans/{id}/image` |
| Alerts | `GET /api/alerts?state=all|unresolved|resolved`, `POST /api/alerts/{id}/resolve` |
| Reports | `GET /api/reports`, `GET /api/reports/export` (CSV) |

## Tuning (env vars)
`EMPTY_BELOW` (0.2), `LOW_BELOW` (0.7), `EDGE_T` (0.03), `SAT_T` (45), `CONFIRM_SCANS` (1; use 2 to require two consecutive bad scans),
`TELEGRAM_TOKEN` + `TELEGRAM_CHAT_ID`, `DATABASE_URL`, `UPLOAD_DIR`.
Thresholds are tuned for the synthetic images; retune on real shelf photos and report a confusion matrix.

## Known gaps
- Auth is a stub (no tokens checked). Robot is simulated state, not hardware.
- Misplaced-item detection is a placeholder alert only; needs a product classifier (YOLO/CNN).
- Fixed vertical grid per facing; real shelves need per-camera zone calibration.

## Frontend handoff
Pages are unstyled on purpose. Keep the element ids and `app.js` helpers (`api`, `ago`, `layout`); restyle the HTML/CSS and add a chart to `reports.html`.
