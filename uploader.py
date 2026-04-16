import html as html_lib
import json
import os
import re
import sys
from pathlib import Path

import requests

def _load_env():
    env_path = Path(__file__).parent / ".env"
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

_load_env()

_BASE = os.environ["CMS_BASE_URL"]
_WS = os.environ["CMS_WORKSPACE_ID"]
_PRJ = os.environ["CMS_PROJECT_ID"]
_MDL = os.environ["CMS_MODEL_ID"]
_TOKEN = os.environ["CMS_INTEGRATION_TOKEN"]


_AUTH = {"Authorization": f"Bearer {_TOKEN}"}


def _upload_photo(name, data):
    url = f"{_BASE}/api/{_WS}/projects/{_PRJ}/assets"
    r = requests.post(url, headers=_AUTH, files={"file": (name, data)})
    r.raise_for_status()
    return r.json()["id"]


def upload_trip(*, title, date, gps_log, weather=None, photos=None):
    asset_ids = [_upload_photo(name, data) for name, data in (photos or [])]

    fields = [
        {"key": "title", "type": "text", "value": title},
        {"key": "date", "type": "date", "value": date},
        {"key": "gps_log", "type": "geometryObject", "value": json.dumps(gps_log)},
    ]
    if weather is not None:
        fields.append({"key": "weather", "type": "textArea", "value": weather})
    if asset_ids:
        fields.append({"key": "photo", "type": "asset", "value": asset_ids[0]})

    url = f"{_BASE}/api/{_WS}/projects/{_PRJ}/models/{_MDL}/items"
    r = requests.post(url, headers={**_AUTH, "Content-Type": "application/json"}, json={"fields": fields})
    r.raise_for_status()
    data = r.json()
    requests.post(f"{url}/{data['id']}/publish", headers=_AUTH).raise_for_status()
    return data


def _fetch_trip(yymmdd):
    base = f"https://6e5d.com/hiking/{yymmdd}/"
    page = requests.get(base).content.decode("utf-8")

    title = re.search(r"<title>(.*?)</title>", page).group(1)

    m = re.search(r"<h2>天気</h2>(.*?)<h2>", page, re.DOTALL)
    weather = html_lib.unescape(m.group(1).strip()) if m else None

    yy, mm, dd = yymmdd[:2], yymmdd[2:4], yymmdd[4:]
    date = f"20{yy}-{mm}-{dd}T00:00:00.000Z"

    csv_text = requests.get(base + "route.csv").text
    segments, current = [], []
    for line in csv_text.splitlines():
        if line.strip() == "":
            if current:
                segments.append(current)
                current = []
        else:
            parts = line.split()
            current.append([float(parts[1]), float(parts[0])])  # [lon, lat]
    if current:
        segments.append(current)
    gps_log = (
        {"type": "LineString", "coordinates": segments[0]}
        if len(segments) == 1
        else {"type": "MultiLineString", "coordinates": segments}
    )

    photo = requests.get(base + "photo.jpg").content
    return title, weather, date, gps_log, photo


if __name__ == "__main__":
    yymmdd = sys.argv[1]
    title, weather, date, gps_log, photo = _fetch_trip(yymmdd)
    result = upload_trip(title=title, date=date, gps_log=gps_log, weather=weather, photos=[("photo.jpg", photo)])
    print(result)
