"""Slide 3 route forecast table, worked out from the latest model guidance at the barge's
scheduled position (assets/trip.json).

GFS 0.25 deg (2-m temperature, 10-m wind, precipitation rate, CAPE) and GFS-Wave 0.16 deg
(significant wave height, peak period) are read every 3 hours over the route area from NOMADS,
once per model run (cached as route_gfs.npz / route_wave.npz). For each day the table shows,
every 3-hourly value is taken at the barge's position at that time, so a day that starts in port
and ends at sea is described as it happens.

Rows: today through today+4, but never past the day after the barge's final arrival.
Output: route_table.json (rows + key points), which the deck build writes into slides 2 and 3.
"""
import datetime as dt
import json
import math
import tempfile
import time
from zoneinfo import ZoneInfo

import numpy as np
import requests

from . import trip as T
from .common import UA, get, now_local

ET = ZoneInfo("America/New_York")
BOX = dict(leftlon=-92.0, rightlon=-78.0, toplat=32.0, bottomlat=22.0)
STEP = 3
GFS = ("https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl?file=gfs.t{cc:02d}z.pgrb2.0p25.f{fff:03d}"
       "&var_TMP=on&var_UGRD=on&var_VGRD=on&var_PRATE=on&var_CAPE=on"
       "&lev_2_m_above_ground=on&lev_10_m_above_ground=on&lev_surface=on"
       "&subregion=&leftlon={leftlon}&rightlon={rightlon}&toplat={toplat}&bottomlat={bottomlat}"
       "&dir=%2Fgfs.{ymd}%2F{cc:02d}%2Fatmos")
GFS_IDX = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.{ymd}/{cc:02d}/atmos/gfs.t{cc:02d}z.pgrb2.0p25.f{fff:03d}.idx"
WAVE = ("https://nomads.ncep.noaa.gov/cgi-bin/filter_gfswave.pl?file=gfswave.t{cc:02d}z.global.0p16.f{fff:03d}.grib2"
        "&var_HTSGW=on&var_PERPW=on&lev_surface=on"
        "&subregion=&leftlon={l}&rightlon={r}&toplat={toplat}&bottomlat={bottomlat}"
        "&dir=%2Fgfs.{ymd}%2F{cc:02d}%2Fwave%2Fgridded")
WAVE_IDX = ("https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.{ymd}/{cc:02d}/wave/gridded/"
            "gfswave.t{cc:02d}z.global.0p16.f{fff:03d}.grib2.idx")
RAIN = 0.25          # mm/h: a grid point counts as raining
AREA_NM = 40         # coverage is judged over this radius around the barge
TSTORM_CAPE = 1000   # J/kg with rain around: thunderstorms possible


# ---------------------------------------------------------------- data

def _posted(url):
    for i in range(3):
        try:
            return requests.head(url, headers=UA, timeout=30, allow_redirects=True).status_code == 200
        except requests.RequestException:
            time.sleep(4 * (i + 1))
    return False


def _run(idx, last_valid):
    """Newest run whose file for the last valid time needed is posted."""
    now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3, minutes=30)
    start = now.replace(hour=now.hour - now.hour % 6, minute=0, second=0, microsecond=0)
    for back in range(0, 30, 6):
        init = start - dt.timedelta(hours=back)
        fff = int((last_valid - init).total_seconds() // 3600)
        fff = min(384, fff + (-fff) % STEP)
        if _posted(idx.format(ymd=f"{init:%Y%m%d}", cc=init.hour, fff=fff)):
            return init
    return None


def _grib(url):
    import pygrib
    data = get(url, tries=3, timeout=90).content
    if not data.startswith(b"GRIB"):
        raise RuntimeError("not GRIB")
    with tempfile.NamedTemporaryFile(suffix=".grb2") as tf:
        tf.write(data)
        tf.flush()
        g = pygrib.open(tf.name)
        recs = list(g)
        g.close()
    return recs


def _load(out, name, init, hours, fetch):
    """Cached fields for one run: {var: array[time, y, x]}, lats, lons, valid times."""
    path = out / f"route_{name}.npz"
    try:
        z = np.load(path, allow_pickle=False)
        if str(z["run"]) == f"{init:%Y%m%d%H}" and list(z["hours"]) == list(hours):
            return {k: z[k] for k in z.files}
    except Exception:  # noqa: BLE001
        pass
    fields = {}
    for i, h in enumerate(hours):
        vals, lats, lons = fetch(init, h)
        for k, v in vals.items():
            fields.setdefault(k, np.full((len(hours),) + v.shape, np.nan, dtype=np.float32))[i] = v
        time.sleep(0.4)  # be gentle with NOMADS
    lons = np.where(lons > 180, lons - 360, lons)
    res = dict(fields, lats=lats.astype(np.float32), lons=lons.astype(np.float32),
               hours=np.array(hours), run=np.array(f"{init:%Y%m%d%H}"))
    np.savez_compressed(path, **res)
    return res


def _gfs_fetch(init, h):
    recs = _grib(GFS.format(cc=init.hour, fff=h, ymd=f"{init:%Y%m%d}", **BOX))
    by = {}
    for r in recs:
        by.setdefault((r.shortName, r.typeOfLevel), r)
    t2, lats, lons = by[("2t", "heightAboveGround")].data()
    u = by[("10u", "heightAboveGround")].values
    v = by[("10v", "heightAboveGround")].values
    pr = by.get(("prate", "surface"))
    cape = by.get(("cape", "surface"))
    z = np.zeros_like(t2)
    return ({"t2": (t2 - 273.15) * 9 / 5 + 32, "u": u * 1.943844, "v": v * 1.943844,
             "prate": (pr.values * 3600 if pr is not None else z), "cape": (cape.values if cape is not None else z)},
            lats, lons)


def _wave_fetch(init, h):
    last = None
    for l, r in ((360 + BOX["leftlon"], 360 + BOX["rightlon"]), (BOX["leftlon"], BOX["rightlon"])):
        try:
            recs = _grib(WAVE.format(cc=init.hour, fff=h, ymd=f"{init:%Y%m%d}", l=l, r=r,
                                     toplat=BOX["toplat"], bottomlat=BOX["bottomlat"]))
        except Exception as e:  # noqa: BLE001
            last = e
            continue
        by = {r.shortName: r for r in recs}
        hs, lats, lons = by["swh"].data()
        return ({"hs": np.ma.filled(hs.astype(float), np.nan) * 3.28084,
                 "per": np.ma.filled(by["perpw"].values.astype(float), np.nan)}, lats, lons)
    raise last


# ---------------------------------------------------------------- sampling

def _interp(F, var, t_idx, lat, lon, ocean=False):
    """Bilinear-ish nearest sample; with ocean=True, the nearest grid point with a value."""
    lats, lons = F["lats"], F["lons"]
    if lats.ndim == 1:
        lons, lats = np.meshgrid(lons, lats)
    a = F[var][t_idx]
    d2 = (lats - lat) ** 2 + ((lons - lon) * math.cos(math.radians(lat))) ** 2
    if ocean:
        d2 = np.where(np.isfinite(a), d2, np.inf)
    i = np.unravel_index(np.argmin(d2), d2.shape)
    return float(a[i]) if np.isfinite(d2[i]) else float("nan")


def _area(F, var, t_idx, lat, lon, nm_r):
    lats, lons = F["lats"], F["lons"]
    if lats.ndim == 1:
        lons, lats = np.meshgrid(lons, lats)
    d = 60 * np.hypot(lats - lat, (lons - lon) * math.cos(math.radians(lat)))
    return F[var][t_idx][d <= nm_r]


DIRS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def _dir(u, v):
    deg = (math.degrees(math.atan2(-u, -v)) + 360) % 360  # direction wind blows FROM
    return DIRS[int((deg + 11.25) // 22.5) % 16]


def _range(lo, hi, step, unit):
    lo, hi = step * round(lo / step), step * round(hi / step)
    if hi <= lo:
        hi = lo + step
    if lo <= 0 and unit == "kt":
        return f"{hi} kt or less"
    return f"{lo}–{hi} {unit}"


def _ft(lo, hi):
    lo, hi = round(lo), round(hi)
    if hi <= 1:
        return "1 ft or less"
    lo = max(1, lo)
    return f"~{hi} ft" if lo >= hi else f"{lo}–{hi} ft"


def _coverage(frac):
    return None if frac < 0.08 else "Isolated" if frac < 0.25 else "Scattered" if frac < 0.55 else "Numerous"


# ---------------------------------------------------------------- wording with trends

def _span(vals, step, maxw):
    """lo, hi on a step grid around vals, at most maxw wide (centered on the mean if wider)."""
    lo, hi = step * round(min(vals) / step), step * round(max(vals) / step)
    if hi <= lo:
        hi = lo + step
    if hi - lo > maxw:
        mid = sum(vals) / len(vals)
        lo = step * round((mid - maxw / 2) / step)
        hi = lo + maxw
    return max(0, lo), hi


NB = "\u2060–\u2060"   # en dash that never breaks a line (word joiners on both sides)


def _kt(lo, hi):
    return f"{hi}\u00a0kt or less" if lo <= 0 else f"{lo}{NB}{hi}\u00a0kt"


def _halves(xs):
    k = max(1, len(xs) // 2)
    return xs[:k], xs[k:] or xs[-1:]


def wind_words(uv):
    """'NW 20–30 kt, becoming N 10–20 kt late' style; ranges never wider than 10 kt."""
    sp = [math.hypot(u, v) for u, v in uv]
    def vdir(part):
        uu, vv = np.mean([w[0] for w in part]), np.mean([w[1] for w in part])
        return ("Light and variable" if math.hypot(uu, vv) < 2.5 else _dir(uu, vv)), math.degrees(math.atan2(-uu, -vv)) % 360
    if max(sp) - min(sp) <= 10:
        lo, hi = _span(sp, 5, 10)
        d, _ = vdir(uv)
        return "Light and variable" if (d.startswith("Light") and hi <= 5) else f"{d} {_kt(lo, hi)}"
    a, b = _halves(uv)
    sa, sb = [math.hypot(*w) for w in a], [math.hypot(*w) for w in b]
    (da, ang_a), (db, ang_b) = vdir(a), vdir(b)
    ra, rb = _span(sa, 5, 10), _span(sb, 5, 10)
    turn = abs((ang_b - ang_a + 180) % 360 - 180) >= 45 and not (da.startswith("Light") or db.startswith("Light"))
    if ra == rb and not turn:
        return f"{da} {_kt(*ra)}"
    if turn:
        return f"{da} {_kt(*ra)}, becoming {db} {_kt(*rb)} late"
    trend = "increasing" if np.mean(sb) > np.mean(sa) else "diminishing"
    return f"{da} {_kt(*ra)} {trend} to {_kt(*rb)} late"


def _ftr(lo, hi):
    if hi <= 1:
        return "1 ft or less"
    lo = max(1, lo)
    return f"~{hi}\u00a0ft" if lo >= hi else f"{lo}{NB}{hi}\u00a0ft"


def seas_words(hs):
    """'1–3 ft building to 4–6 ft' style; a single range when the day holds within ~2 ft."""
    def span(v):
        lo, hi = math.floor(min(v)), math.ceil(max(v))
        if hi - lo > 2:
            m = round(sum(v) / len(v))
            lo, hi = max(0, m - 1), max(1, m + 1)
        return lo, hi
    if max(hs) - min(hs) <= 2.0:
        return _ftr(*span(hs))
    a, b = _halves(hs)
    ra, rb = span(a), span(b)
    if ra == rb:
        return _ftr(*ra)
    trend = "building" if np.mean(b) > np.mean(a) else "subsiding"
    return f"{_ftr(*ra)} {trend} to {_ftr(*rb)}"


gap_fill = []   # days whose seas used GFS-Wave somewhere NDFD had no data


def day_row(trip, day, G, Wv, nd=None):
    """One table row for a local date, sampling every 3-hourly guidance time at the barge's position."""
    g_valid = [dt.datetime.strptime(str(G["run"]), "%Y%m%d%H").replace(tzinfo=dt.timezone.utc) + dt.timedelta(hours=int(h))
               for h in G["hours"]]
    w_valid = [dt.datetime.strptime(str(Wv["run"]), "%Y%m%d%H").replace(tzinfo=dt.timezone.utc) + dt.timedelta(hours=int(h))
               for h in Wv["hours"]] if Wv else []
    d0 = dt.datetime(day.year, day.month, day.day, tzinfo=ET)
    temps_night, temps_day, winds, seas, pers, cov_day, cov_eve, storm = [], [], [], [], [], [], [], False
    for i, vt in enumerate(g_valid):
        lt = vt.astimezone(ET)
        if not (d0 <= lt < d0 + dt.timedelta(days=1)):
            continue
        leg, (la, lo) = T.where(trip, vt)
        tp = leg.get("temp_point") if leg["kind"] == "port" else None
        t = _interp(G, "t2", i, *(tp or (la, lo)))
        (temps_night if lt.hour < 10 else temps_day).append(t)
        if 7 <= lt.hour <= 22:
            winds.append((_interp(G, "u", i, la, lo), _interp(G, "v", i, la, lo)))
        rain = _area(G, "prate", i, la, lo, AREA_NM)
        cape = _area(G, "cape", i, la, lo, AREA_NM)
        frac = float(np.mean(rain >= RAIN)) if rain.size else 0.0
        (cov_day if 7 <= lt.hour <= 19 else cov_eve).append(frac)
        if frac >= 0.08 and cape.size and float(np.nanmax(np.where(rain >= RAIN, cape, 0))) >= TSTORM_CAPE:
            storm = True
    if nd is not None:   # NWS NDFD wave height at the barge (or adjacent waters in port), every 3 h by day
        from .ndfd_seas import ndfd_at
        for hh in range(7, 23, 3):
            vt = dt.datetime(day.year, day.month, day.day, hh, tzinfo=ET)
            leg, (la, lo) = T.where(trip, vt)
            sp = leg.get("seas_point") if leg["kind"] == "port" else (la, lo)
            if sp:
                h = ndfd_at(nd, vt, sp[0], sp[1])
                if not np.isfinite(h) and w_valid:   # no NDFD here (offshore grids end ~day 4): GFS-Wave
                    j = min(range(len(w_valid)), key=lambda i: abs((w_valid[i] - vt).total_seconds()))
                    if abs((w_valid[j] - vt).total_seconds()) <= 1.6 * 3600:
                        h = _interp(Wv, "hs", j, sp[0], sp[1], ocean=True)
                        if np.isfinite(h):
                            gap_fill.append(day)
                if np.isfinite(h):
                    seas.append(h)
        w_valid = []     # NDFD (GFS-Wave only where NDFD has no data) replaces GFS-Wave for the seas column
    for i, vt in enumerate(w_valid):
        lt = vt.astimezone(ET)
        if not (d0 <= lt < d0 + dt.timedelta(days=1)) or not (7 <= lt.hour <= 19):
            continue
        leg, (la, lo) = T.where(trip, vt)
        sp = leg.get("seas_point") if leg["kind"] == "port" else (la, lo)
        if not sp:
            continue
        h = _interp(Wv, "hs", i, sp[0], sp[1], ocean=True)
        if np.isfinite(h):
            seas.append(h)
            if lt.hour in (12, 13):
                pers.append(_interp(Wv, "per", i, sp[0], sp[1], ocean=True))

    # location / status text
    noon = dt.datetime(day.year, day.month, day.day, 12, tzinfo=ET)
    leg, (la, lo) = T.where(trip, noon)
    events = []
    for lg in trip["legs"]:
        if lg["kind"] == "transit":
            if lg["depart"].astimezone(ET).date() == day:
                events.append(f"Depart {lg['from']} {when(lg['depart']).replace(lg['depart'].astimezone(ET).strftime('%A') + ' ', '').replace(' ' + lg['depart'].astimezone(ET).strftime('%A'), '')}")
            if lg["arrive"].astimezone(ET).date() == day:
                events.append(f"Arrive {lg['to']} {when(lg['arrive']).replace(lg['arrive'].astimezone(ET).strftime('%A') + ' ', '').replace(' ' + lg['arrive'].astimezone(ET).strftime('%A'), '')}")
    if leg["kind"] == "port":
        here = "At SSC" if leg["place"] == "SSC" else f"{leg['place']} (in port)"
        loc = "; ".join(events + ([] if leg["place"] == "SSC" else ["in port"])) if events else here
    else:
        loc = T.area(la, lo)
        if events:
            loc = "; ".join(events) + f"; midday: {loc}"

    # temperatures
    allt = temps_night + temps_day   # whole local day: a front can make the afternoon cooler than the morning
    lo_t = min(allt) if allt else None
    hi_t = max(allt) if allt else None
    temp = f"{lo_t:.0f}F / {hi_t:.0f}F" if lo_t is not None else "—"
    # wind
    wind = wind_words(winds) if winds else "—"
    # seas
    if leg["kind"] == "port" and not leg.get("seas_point"):
        sea = "In port (no seas)"
    elif seas:
        sea = seas_words(seas)
        if leg["kind"] == "port":
            sea = "Adjacent waters: " + sea
    else:
        sea = "—"
    # showers / thunderstorms
    cd, ce = _coverage(max(cov_day, default=0)), _coverage(max(cov_eve, default=0))
    kind = "showers and thunderstorms" if storm else "showers"
    if not cd and not ce:
        wx = "None expected"
    elif cd and ce and cd == ce:
        wx = f"{cd} {kind}"
    elif cd and ce:
        wx = f"{cd} {kind} by day, {ce.lower()} at night"
    elif cd:
        wx = f"{cd} {kind} by day"
    else:
        wx = f"{ce} {kind} at night"
    return {"day": f"{day:%a} {day.day} {day:%b}", "date": f"{day:%Y-%m-%d}", "location": loc, "temp": temp,
            "wind": wind, "seas": sea, "wx": wx, "max_seas": max(seas) if seas else None, "storm": storm,
            "where": leg.get("place") if leg["kind"] == "port" else T.area(la, lo)}


def window(trip, today):
    last = min(today + dt.timedelta(days=4), T.final_arrival(trip).astimezone(ET).date() + dt.timedelta(days=1))
    n = (last - today).days + 1
    return [today + dt.timedelta(days=i) for i in range(max(0, n))]


def when(t):
    """'Friday evening' style wording for public slides (no exact times)."""
    t = t.astimezone(ET)
    day, h = t.strftime("%A"), t.hour
    if h < 5:
        return f"early {day} morning"
    if h < 10:
        return f"{day} morning"
    if h < 12:
        return f"{day} late morning"
    if h < 17:
        return f"{day} afternoon"
    if h < 21:
        return f"{day} evening"
    return f"late {day} night"


def key_points(trip, rows):
    pts = []
    if rows:
        r = rows[0]
        wx = "no showers expected" if r["wx"] == "None expected" else r["wx"].lower()
        pts.append(f"Today: {r['wind']}, seas {r['seas'].replace('Adjacent waters: ', '')}; {wx}"
                   if r["seas"] not in ("—", "In port (no seas)") else f"Today: {r['wind']}; {wx}")
        sea_rows = [x for x in rows if x["max_seas"] is not None]
        if sea_rows:
            top = max(sea_rows, key=lambda x: x["max_seas"])
            pts.append(f"Highest seas {top['day']}: up to {round(top['max_seas'])} ft ({top['where']})")
        storms = [x["day"].split()[0] for x in rows if x["storm"]]
        pts.append(f"Thunderstorms possible: {', '.join(storms)}" if storms else "No thunderstorms expected along the route")
    sched = []
    now = dt.datetime.now(ET)
    for lg in trip["legs"]:
        if lg["kind"] == "transit" and lg["arrive"] > now:
            if lg["depart"] > now:
                sched.append(f"depart {lg['from']} {when(lg['depart'])}")
            sched.append(f"arrive {lg['to']} {when(lg['arrive'])} (approximate)")
    if sched:
        s = "; ".join(sched)
        pts.append(s[0].upper() + s[1:])
    return pts + list(trip.get("key_points_extra", []))


def build(out):
    trip = T.load()
    today = now_local().date()
    days = window(trip, today)
    result = {"built": dt.datetime.now(ET).isoformat(timespec="minutes"), "rows": [], "key_points": []}
    if not days:
        result["key_points"] = [f"Trip complete: arrived {trip['legs'][-1].get('place', 'SSC')} "
                                f"{T.final_arrival(trip).astimezone(ET):%a %-m/%-d}"]
        (out / "route_table.json").write_text(json.dumps(result, indent=1))
        return "trip complete; no rows"
    end = dt.datetime(days[-1].year, days[-1].month, days[-1].day, tzinfo=ET) + dt.timedelta(days=1)
    start = dt.datetime(days[0].year, days[0].month, days[0].day, tzinfo=ET)
    g_init = _run(GFS_IDX, end.astimezone(dt.timezone.utc))
    if g_init is None:
        raise RuntimeError("no GFS run found")
    hrs = [h for h in range(0, 385, STEP)
           if start.astimezone(dt.timezone.utc) - dt.timedelta(hours=3) <= g_init + dt.timedelta(hours=h) <= end]
    hrs = [h for h in hrs if h <= 120 or h % 3 == 0]
    G = _load(out, "gfs", g_init, hrs, _gfs_fetch)
    note_w = ""
    Wv = None
    w_init = _run(WAVE_IDX, end.astimezone(dt.timezone.utc))
    if w_init is not None:
        whrs = [h for h in range(0, 385, STEP)
                if start.astimezone(dt.timezone.utc) <= w_init + dt.timedelta(hours=h) <= end]
        try:
            Wv = _load(out, "wave", w_init, whrs, _wave_fetch)
            note_w = f", GFS-Wave {w_init:%d/%HZ}"
        except Exception as e:  # noqa: BLE001
            note_w = f", GFS-Wave failed ({type(e).__name__})"
    nd, note_n = None, ""
    try:
        from .ndfd_seas import load_ndfd
        nd = load_ndfd(out)
        note_n = ", seas from NDFD"
    except Exception as e:  # noqa: BLE001
        note_n = f", NDFD failed ({type(e).__name__}): seas from GFS-Wave"
    gap_fill.clear()
    rows = [day_row(trip, d, G, Wv, nd) for d in days]
    if gap_fill:
        note_n += f" (GFS-Wave where NDFD has no data: {', '.join(sorted({f'{d:%a}' for d in gap_fill}))})"
    result.update(rows=rows, key_points=key_points(trip, rows), gfs=f"{g_init:%Y-%m-%dT%HZ}",
                  wave=("NDFD" if nd is not None else (f"{w_init:%Y-%m-%dT%HZ}" if Wv else None)))
    (out / "route_table.json").write_text(json.dumps(result, indent=1))
    return f"{len(rows)} rows from GFS {g_init:%d/%HZ}{note_w}{note_n}"
