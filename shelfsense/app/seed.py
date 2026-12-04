import random
from datetime import timedelta
from sqlalchemy import select, func
from .db import Shelf, Scan, Alert, now
from . import alerts

SHELVES = [(1, "Beverages", "B2", "Sparkling water", 1), (3, "Snacks", "A1", "Potato chips", 3),
           (5, "Dairy", "C3", "Whole milk", 8), (7, "Pantry", "D1", "Pasta sauce", 12),
           (2, "Drinks", "A4", "Orange juice", 11), (4, "Bakery", "A2", "Sliced bread", 12),
           (6, "Frozen", "B1", "Ice cream", 10), (8, "Household", "C1", "Dish soap", 12)]

def status_for(o, t=12):
    r = o / t
    return "empty" if r < 0.2 else "low" if r < 0.7 else "in_stock"

def seed(s):
    if s.scalar(select(func.count(Shelf.id))):
        return
    rnd = random.Random(7)
    for aisle, cat, code, prod, today in SHELVES:
        sh = Shelf(aisle=aisle, category=cat, code=code, product=prod)
        s.add(sh); s.flush()
        for d in range(6, 0, -1):                       # fake history so Reports has a trend
            for h in (9, 13, 17):
                o = rnd.choice([12, 12, 11, 10, 9, 8, 4, 2])
                s.add(Scan(shelf_id=sh.id, ts=now() - timedelta(days=d, hours=24 - h), occupied=o, total=12,
                           status=status_for(o), confidence=0.9))
        sc = Scan(shelf_id=sh.id, ts=now() - timedelta(minutes=rnd.randint(2, 30)), occupied=today, total=12,
                  status=status_for(today), confidence=0.95)
        s.add(sc); s.flush()
        alerts.evaluate(s, sh, sc)
        if prod == "Pasta sauce":                       # stretch feature placeholder
            s.add(Alert(shelf_id=sh.id, scan_id=sc.id, kind="misplaced", severity="medium", message="Product appears misplaced"))
    s.commit()
