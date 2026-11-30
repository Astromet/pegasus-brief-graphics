"""GFS surface maps for the Pegasus Forecast Charts slides: gfs_map_d1.png (today) ...
gfs_map_d5.png, each valid 18Z (1 PM EST) on its day, drawn from NOMADS GRIB by gfs_map.render.

gfs_maps.json records the day and run of each file. If a day can't be drawn, its old image is
kept only if it shows that same day; otherwise a "not available" card goes in its place.
"""
import datetime as dt
import json
import time

import requests

from .common import UA, now_local
from .gfs_map import render

N_DAYS = 5
IDX = ("https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.{ymd}/{cc:02d}/atmos/"
       "gfs.t{cc:02d}z.pgrb2.0p25.f{fff:03d}.idx")
# the slides crop the map (l 10.2%, r 12.5%, b 36.8%): center of the part that shows
CROP_CENTER = (0.489, 0.316)


def _posted(url):
    for attempt in range(3):
        try:
            return requests.head(url, headers=UA, timeout=30, allow_redirects=True).status_code == 200
        except requests.RequestException:
            time.sleep(5 * (attempt + 1))
    return False


def find_run(valids):
    """Newest GFS run on NOMADS with both the first and last valid time posted."""
    now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3, minutes=30)
    start = now.replace(hour=now.hour - now.hour % 6, minute=0, second=0, microsecond=0)
    for back in range(0, 30, 6):
        init = start - dt.timedelta(hours=back)
        fhs = [int((v - init).total_seconds() // 3600) for v in valids]
        if min(fhs) >= 6 and all(_posted(IDX.format(ymd=f"{init:%Y%m%d}", cc=init.hour, fff=f))
                                 for f in (fhs[0], fhs[-1])):
            return init
    return None


def build(out):
    from .common import unavailable
    today = now_local().date()
    days = [today + dt.timedelta(days=i) for i in range(N_DAYS)]
    valids = [dt.datetime(d.year, d.month, d.day, 18, tzinfo=dt.timezone.utc) for d in days]
    try:
        meta = json.loads((out / "gfs_maps.json").read_text())
    except Exception:  # noqa: BLE001
        meta = {}
    init = find_run(valids)
    made, missing, errors = 0, [], []
    for i, (day, valid) in enumerate(zip(days, valids), start=1):
        key = f"gfs_map_d{i}"
        data = None
        if init:
            fff = int((valid - init).total_seconds() // 3600)
            try:
                data = render(init, fff)
            except Exception as e:  # noqa: BLE001
                errors.append(f"d{i}: {type(e).__name__}: {str(e)[:60]}")
        if data is not None:
            (out / f"{key}.png").write_bytes(data)
            meta[key] = {"valid": f"{day:%Y-%m-%d}", "run": f"{init:%Y-%m-%dT%HZ}"}
            made += 1
        elif meta.get(key, {}).get("valid") != f"{day:%Y-%m-%d}" or not (out / f"{key}.png").exists():
            why = errors[-1] if errors else "GFS run not found on NOMADS"
            (out / f"{key}.png").write_bytes(unavailable("GFS Surface Map", day, why, size=(2560, 2048),
                                                         center=CROP_CENTER))
            meta[key] = {"valid": f"{day:%Y-%m-%d}", "run": None}
            missing.append(key)
    (out / "gfs_maps.json").write_text(json.dumps(meta, indent=1))
    note = f"GFS {init:%d/%HZ}: {made} maps" if init else "no GFS run found"
    if missing:
        note += f"; not available: {', '.join(missing)}"
    if errors:
        note += f"; {'; '.join(errors[:3])}"
    if made == 0:
        raise RuntimeError(note)
    return note
