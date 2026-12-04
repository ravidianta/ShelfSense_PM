"""Shelf analysis: split the image into one vertical zone per facing and decide if each is occupied.
Baseline = classical CV (edge density + colour saturation). Swap classify_zone() for a CNN later."""
import os
import cv2
import numpy as np

EMPTY_BELOW = float(os.getenv("EMPTY_BELOW", 0.2))   # occupied ratio below this -> empty
LOW_BELOW = float(os.getenv("LOW_BELOW", 0.7))       # below this -> low, else in_stock
EDGE_T = float(os.getenv("EDGE_T", 0.03))            # fraction of edge pixels that implies a product
SAT_T = float(os.getenv("SAT_T", 45))                # mean saturation that implies a product

def classify_zone(edges, sat):
    score = max(edges / EDGE_T, sat / SAT_T)          # >= 1 means product present
    return score >= 1, score

def analyse(img_bytes: bytes, facings: int = 12) -> dict:
    img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("File is not a valid image")
    img = cv2.resize(img, (960, max(1, int(960 * img.shape[0] / img.shape[1]))))
    blur = cv2.GaussianBlur(img, (5, 5), 0)
    edge_map = cv2.Canny(cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY), 60, 150)
    sat_map = cv2.cvtColor(blur, cv2.COLOR_BGR2HSV)[:, :, 1]
    w = img.shape[1] // facings
    zones = []
    for i in range(facings):
        sl = slice(i * w, (i + 1) * w)
        e, s = float((edge_map[:, sl] > 0).mean()), float(sat_map[:, sl].mean())
        occ, score = classify_zone(e, s)
        zones.append({"zone": i, "occupied": bool(occ), "score": round(score, 2)})
    occupied = sum(z["occupied"] for z in zones)
    ratio = occupied / facings
    status = "empty" if ratio < EMPTY_BELOW else "low" if ratio < LOW_BELOW else "in_stock"
    margin = np.mean([min(abs(z["score"] - 1), 1) for z in zones])  # how far zones sit from the threshold
    return {"occupied": occupied, "total": facings, "status": status,
            "confidence": round(float(0.5 + 0.5 * margin), 3), "zones": zones}
