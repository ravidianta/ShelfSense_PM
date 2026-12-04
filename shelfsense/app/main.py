import csv, io, json, os, uuid
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from . import analysis, alerts
from .db import Base, engine, SessionLocal, Shelf, Scan, Alert, now
from .seed import seed

BASE = Path(__file__).parent
UPLOADS = Path(os.getenv("UPLOAD_DIR", BASE.parent / "uploads")); UPLOADS.mkdir(parents=True, exist_ok=True)
ROBOT = {"id": "SS-BOT-001", "name": "Shelf Bot 01", "aisle": 4, "task": "Shelf scanning", "battery": 78,
         "network": "Connected", "status": "scanning"}  # simulated robot state

@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        seed(s)
    yield

app = FastAPI(title="ShelfSense API", lifespan=lifespan)

def get_db():
    with SessionLocal() as s:
        yield s

def iso(dt): return dt.isoformat() + "Z"

def latest_scan(s, shelf_id):
    return s.scalars(select(Scan).where(Scan.shelf_id == shelf_id).order_by(Scan.ts.desc(), Scan.id.desc())).first()

def scan_out(sc):
    return {"id": sc.id, "ts": iso(sc.ts), "occupied": sc.occupied, "total": sc.total, "status": sc.status,
            "confidence": sc.confidence, "has_image": bool(sc.image_path)}

def shelf_out(s, sh):
    sc = latest_scan(s, sh.id)
    return {"id": sh.id, "aisle": sh.aisle, "category": sh.category, "code": sh.code, "product": sh.product,
            "total": sh.total_facings, "occupied": sc.occupied if sc else None, "status": sc.status if sc else "unknown",
            "confidence": sc.confidence if sc else None, "last_scan": iso(sc.ts) if sc else None,
            "scan_id": sc.id if sc else None}

def alert_out(s, a):
    sh = s.get(Shelf, a.shelf_id)
    return {"id": a.id, "kind": a.kind, "severity": a.severity, "message": a.message, "ts": iso(a.ts),
            "resolved": a.resolved, "aisle": sh.aisle, "category": sh.category, "product": sh.product, "shelf_code": sh.code}

# ---------- Auth (demo stub: replace with real users/JWT before production) ----------
@app.post("/api/login")
def login(body: dict):
    if body.get("email") == "manager@store.com" and body.get("password") == "shelfsense":
        return {"token": "demo-token", "name": "Store Manager", "store": "Central Store"}
    raise HTTPException(401, "Invalid email or password")

# ---------- Dashboard ----------
@app.get("/api/dashboard")
def dashboard(s=Depends(get_db)):
    shelves = [shelf_out(s, sh) for sh in s.scalars(select(Shelf))]
    n = len(shelves) or 1
    empty = sum(x["status"] == "empty" for x in shelves); low = sum(x["status"] == "low" for x in shelves)
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    all_aisles = {x["aisle"] for x in shelves}
    done = {s.get(Shelf, sc.shelf_id).aisle for sc in s.scalars(select(Scan).where(Scan.ts >= today))}
    recent = s.scalars(select(Alert).order_by(Alert.ts.desc()).limit(5)).all()
    return {"products_monitored": sum(x["total"] for x in shelves), "aisles": len(all_aisles),
            "in_stock_pct": round(100 * sum(x["status"] == "in_stock" for x in shelves) / n),
            "needs_attention": empty + low, "empty": empty, "low": low, "robot": ROBOT,
            "recent_alerts": [alert_out(s, a) for a in recent],
            "scan_progress": {"pct": round(100 * len(done) / max(len(all_aisles), 1)), "aisles_done": len(done), "aisles_total": len(all_aisles)}}

# ---------- Robot ----------
@app.get("/api/robot")
def robot(s=Depends(get_db)):
    aisles = sorted({sh.aisle for sh in s.scalars(select(Shelf))})
    return {**ROBOT, "aisles": aisles}

@app.post("/api/robot/{action}")
def robot_action(action: str):
    if action == "pause": ROBOT.update(status="paused", task="Paused")
    elif action == "resume": ROBOT.update(status="scanning", task="Shelf scanning")
    elif action == "dock": ROBOT.update(status="docked", task="Returning to dock", aisle=0)
    else: raise HTTPException(404, "Unknown action")
    return ROBOT

# ---------- Shelves & scans ----------
@app.get("/api/shelves")
def shelves(status: str | None = None, q: str | None = None, s=Depends(get_db)):
    out = [shelf_out(s, sh) for sh in s.scalars(select(Shelf).order_by(Shelf.aisle))]
    if status: out = [x for x in out if x["status"] == status]
    if q: out = [x for x in out if q.lower() in (x["product"] + x["category"]).lower()]
    return out

@app.get("/api/shelves/{shelf_id}")
def shelf_detail(shelf_id: int, s=Depends(get_db)):
    sh = s.get(Shelf, shelf_id)
    if not sh: raise HTTPException(404, "Shelf not found")
    hist = s.scalars(select(Scan).where(Scan.shelf_id == shelf_id).order_by(Scan.ts.desc(), Scan.id.desc()).limit(10)).all()
    return {**shelf_out(s, sh), "zones": json.loads(hist[0].zones) if hist else [], "history": [scan_out(h) for h in hist]}

@app.post("/api/scans")
async def create_scan(shelf_id: int = Form(...), file: UploadFile = File(...), s=Depends(get_db)):
    sh = s.get(Shelf, shelf_id)
    if not sh: raise HTTPException(404, "Shelf not found")
    data = await file.read()
    try:
        res = analysis.analyse(data, sh.total_facings)
    except ValueError as e:
        raise HTTPException(400, str(e))
    prev = latest_scan(s, shelf_id)
    path = UPLOADS / f"{uuid.uuid4().hex}.jpg"; path.write_bytes(data)
    sc = Scan(shelf_id=shelf_id, occupied=res["occupied"], total=res["total"], status=res["status"],
              confidence=res["confidence"], image_path=str(path), zones=json.dumps(res["zones"]))
    s.add(sc); s.flush()
    alert = alerts.evaluate(s, sh, sc)
    s.commit()
    return {"scan": scan_out(sc), "zones": res["zones"], "change": (sc.occupied - prev.occupied) if prev else 0,
            "alert": alert_out(s, alert) if alert else None}

@app.get("/api/scans/{scan_id}/image")
def scan_image(scan_id: int, s=Depends(get_db)):
    sc = s.get(Scan, scan_id)
    if not sc or not sc.image_path: raise HTTPException(404, "No image for this scan")
    return FileResponse(sc.image_path, media_type="image/jpeg")

# ---------- Alerts ----------
@app.get("/api/alerts")
def list_alerts(state: str = "all", s=Depends(get_db)):
    q = select(Alert).order_by(Alert.ts.desc())
    if state == "unresolved": q = q.where(Alert.resolved == False)  # noqa: E712
    if state == "resolved": q = q.where(Alert.resolved == True)     # noqa: E712
    rows = [alert_out(s, a) for a in s.scalars(q)]
    open_ = [a for a in rows if not a["resolved"]]
    counts = {"critical": sum(a["severity"] == "critical" for a in open_), "high": sum(a["severity"] == "high" for a in open_),
              "other": sum(a["severity"] == "medium" for a in open_)}
    return {"counts": counts, "alerts": rows}

@app.post("/api/alerts/{alert_id}/resolve")
def resolve(alert_id: int, s=Depends(get_db)):
    a = s.get(Alert, alert_id)
    if not a: raise HTTPException(404, "Alert not found")
    a.resolved = True; s.commit()
    return alert_out(s, a)

# ---------- Reports ----------
@app.get("/api/reports")
def reports(s=Depends(get_db)):
    since = now() - timedelta(days=7)
    scans = s.scalars(select(Scan).where(Scan.ts >= since).order_by(Scan.ts)).all()
    by_day = {}
    for sc in scans: by_day.setdefault(sc.ts.date().isoformat(), []).append(sc.occupied / sc.total)
    trend = [{"date": d, "availability": round(100 * sum(v) / len(v), 1)} for d, v in sorted(by_day.items())]
    al = s.scalars(select(Alert).where(Alert.ts >= since)).all()
    avg = round(100 * sum(sc.occupied / sc.total for sc in scans) / max(len(scans), 1), 1)
    recent = s.scalars(select(Scan).order_by(Scan.ts.desc(), Scan.id.desc()).limit(8)).all()
    return {"trend": trend,
            "summary": {"total_scans": len(scans), "aisles_covered": len({s.get(Shelf, x.shelf_id).aisle for x in scans}),
                        "issues_detected": len(al), "issues_resolved": sum(a.resolved for a in al), "avg_availability": avg},
            "recent_scans": [{**scan_out(x), "aisle": s.get(Shelf, x.shelf_id).aisle, "product": s.get(Shelf, x.shelf_id).product} for x in recent]}

@app.get("/api/reports/export")
def export(s=Depends(get_db)):
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["scan_id", "time_utc", "aisle", "shelf", "product", "occupied", "total", "status", "confidence"])
    for sc in s.scalars(select(Scan).order_by(Scan.ts.desc())):
        sh = s.get(Shelf, sc.shelf_id)
        w.writerow([sc.id, iso(sc.ts), sh.aisle, sh.code, sh.product, sc.occupied, sc.total, sc.status, sc.confidence])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=shelfsense_report.csv"})

# Plain HTML pages (frontend teammate: restyle these files, keep the element ids)
app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
