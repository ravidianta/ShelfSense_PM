"""Simulates a camera feed: posts any new image dropped in a folder to the API.
File name must start with the shelf id, e.g. 3_anything.jpg  ->  shelf 3.
Usage: python scripts/watch_folder.py samples http://localhost:8000"""
import sys, time
from pathlib import Path
import requests

folder, api = Path(sys.argv[1]), sys.argv[2].rstrip("/")
seen = set()
while True:
    for f in sorted(folder.glob("*.jpg")):
        if f in seen: continue
        seen.add(f)
        r = requests.post(f"{api}/api/scans", data={"shelf_id": int(f.name.split("_")[0])}, files={"file": f.open("rb")})
        print(f.name, r.status_code, r.json().get("scan", r.text))
    time.sleep(2)
