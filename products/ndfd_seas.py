"""Seas slides, left map: NWS NDFD significant wave height (ft) with GFS 10-m wind barbs, valid
18Z (1 PM EST) on each of the next five days, drawn on the same canvas layout as NCEP's MAG
GFS-Wave images (1280 x 1024 at 1x, here 2x) so the slides' crops (map, color scale, header strip)
fit both side by side.

Files: wave_hgt_d1.png ... wave_hgt_d5.png, plus ndfd_waveh.npz (NDFD wave height over the route
area, every forecast time; also read by route_table.py for slide 3).
"""
import datetime as dt
import email.utils
import io
import json
import math
import tempfile
import time

import numpy as np
import requests

from .common import UA, get, now_local, unavailable

NDFD = ["https://tgftp.nws.noaa.gov/SL.us008001/ST.opnl/DF.gr2/DC.ndfd/AR.conus/VP.001-003/ds.waveh.bin",
        "https://tgftp.nws.noaa.gov/SL.us008001/ST.opnl/DF.gr2/DC.ndfd/AR.conus/VP.004-007/ds.waveh.bin"]
BOX = (21.0, 32.0, -93.5, -76.5)          # lat0, lat1, lon0, lon1 kept from the NDFD grid
THIN = 2                                  # keep every 2nd NDFD point (~5 km)
GFS = ("https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl?file=gfs.t{cc:02d}z.pgrb2.0p25.f{fff:03d}"
       "&var_UGRD=on&var_VGRD=on&lev_10_m_above_ground=on"
       "&subregion=&leftlon=-94&rightlon=-76&toplat=32&bottomlat=21&dir=%2Fgfs.{ymd}%2F{cc:02d}%2Fatmos")
N_DAYS = 5

# ---- MAG GOAM canvas geometry (1x px): x = 91 + (lon + 98) * 56.55; 30N at y=140, 22N at y=644
S = 2                                     # render scale
CW, CH = 1280 * S, 1024 * S
MAP = (400, 96, 1280, 600)                # map area the slide shows (x0, y0, x1, y1): 92.5W-77W, 22.7N-30.7N
SCALE = (0, 480, 64, 1000)                # color scale area
STRIP = (315, 75, 975, 104)               # header line (run, valid time)
_m = lambda la: math.degrees(math.log(math.tan(math.pi / 4 + math.radians(la) / 2)))
_im = lambda m: math.degrees(2 * math.atan(math.exp(math.radians(m))) - math.pi / 2)
_AY = (644 - 140) / (_m(30) - _m(22))
LON = lambda x: -98 + (x - 91) / 56.55
LAT = lambda y: _im(_m(30) - (y - 140) / _AY)

LEVELS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30]
COLORS = ["#0a1fb0", "#1d4fe0", "#3b82f0", "#5fb4f5", "#40d0d8", "#3ed38a", "#7ad83a", "#c8e23a",
          "#f2e23a", "#f5b12e", "#ef7a26", "#dd3b1f", "#b01a1a", "#7a1414"]


# ------------------------------------------------------------------ data

def _modified(url):
    try:
        r = requests.head(url, headers=UA, timeout=30)
        return r.headers.get("Last-Modified", "")
    except requests.RequestException:
        return ""


def load_ndfd(out):
    """NDFD wave height (ft) over BOX for every forecast time; cached until the files change."""
    path = out / "ndfd_waveh.npz"
    stamp = "|".join(_modified(u) for u in NDFD)
    try:
        z = np.load(path, allow_pickle=False)
        if str(z["stamp"]) == stamp and stamp.strip("|"):
            return {k: z[k] for k in z.files}
    except Exception:  # noqa: BLE001
        pass
    import pygrib
    times, grids, lats, lons, keep = [], [], None, None, None
    for url in NDFD:
        data = get(url, tries=3, timeout=180).content
        with tempfile.NamedTemporaryFile(suffix=".grb2") as tf:
            tf.write(data)
            tf.flush()
            g = pygrib.open(tf.name)
            for r in g:
                if lats is None:
                    la, lo = r.latlons()
                    la, lo = la[::THIN, ::THIN], lo[::THIN, ::THIN]
                    lo = np.where(lo > 180, lo - 360, lo)
                    rows = np.where(((la >= BOX[0]) & (la <= BOX[1]) & (lo >= BOX[2]) & (lo <= BOX[3])).any(axis=1))[0]
                    cols = np.where(((la >= BOX[0]) & (la <= BOX[1]) & (lo >= BOX[2]) & (lo <= BOX[3])).any(axis=0))[0]
                    keep = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
                    lats, lons = la[keep], lo[keep]
                vt = r.validDate.replace(tzinfo=dt.timezone.utc)
                if vt in times:
                    continue
                v = np.ma.filled(r.values.astype(np.float32), np.nan)[::THIN, ::THIN][keep]
                units = getattr(r, "units", "m")
                if units.lower().startswith("m"):
                    v = v * 3.28084
                times.append(vt)
                grids.append(v.astype(np.float16))
            g.close()
    order = np.argsort([t.timestamp() for t in times])
    res = {"hs": np.stack([grids[i] for i in order]), "lats": lats.astype(np.float32), "lons": lons.astype(np.float32),
           "valid": np.array([int(times[i].timestamp()) for i in order]), "stamp": np.array(stamp)}
    np.savez_compressed(path, **res)
    return res


def ndfd_at(nd, when, lat, lon, max_hours=3.5):
    """NDFD wave height (ft) at a time and place: nearest forecast time (within max_hours) and the
    nearest grid point with a value (water)."""
    k = int(np.argmin(np.abs(nd["valid"] - when.timestamp())))
    if abs(int(nd["valid"][k]) - when.timestamp()) > max_hours * 3600:
        return float("nan")
    a = nd["hs"][k].astype(np.float32)
    d2 = (nd["lats"] - lat) ** 2 + ((nd["lons"] - lon) * math.cos(math.radians(lat))) ** 2
    d2 = np.where(np.isfinite(a), d2, np.inf)
    i = np.unravel_index(np.argmin(d2), d2.shape)
    return float(a[i]) if np.isfinite(d2[i]) and d2[i] < 0.25 ** 2 else float("nan")


def _gfs_wind(valids):
    """GFS 10-m wind (kt) at each valid time from the newest run that has them all."""
    from .gfs_maps import find_run
    import pygrib
    init = find_run(valids)
    if init is None:
        return None, {}
    out = {}
    for v in valids:
        fff = int((v - init).total_seconds() // 3600)
        try:
            data = get(GFS.format(cc=init.hour, fff=fff, ymd=f"{init:%Y%m%d}"), tries=3, timeout=90).content
            with tempfile.NamedTemporaryFile(suffix=".grb2") as tf:
                tf.write(data)
                tf.flush()
                g = pygrib.open(tf.name)
                by = {r.shortName: r for r in g}
                g.close()
            u, la, lo = by["10u"].data()
            out[v] = (la, np.where(lo > 180, lo - 360, lo), u * 1.943844, by["10v"].values * 1.943844)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    return init, out


def _gfs_wave(valids):
    """GFS-Wave significant wave height (ft) at each valid time, over the seas map area, from the newest
    run that has them all. Used only where NDFD has no data (NDFD's offshore grids stop around day 4)."""
    from .route_table import WAVE, WAVE_IDX, _grib, _run
    init = _run(WAVE_IDX, max(valids))
    if init is None:
        return None, {}
    out = {}
    for v in valids:
        fff = int((v - init).total_seconds() // 3600)
        try:
            recs = _grib(WAVE.format(cc=init.hour, fff=fff, ymd=f"{init:%Y%m%d}", l=360 - 93.5, r=360 - 76.5,
                                     toplat=32, bottomlat=21))
            hs, la, lo = {r.shortName: r for r in recs}["swh"].data()
            out[v] = (la, np.where(lo > 180, lo - 360, lo), np.ma.filled(hs.astype(float), np.nan) * 3.28084)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    return init, out


# ------------------------------------------------------------------ drawing

def render(nd, valid, wind, gfs_init, wave=None):
    import matplotlib
    matplotlib.use("Agg")
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    import matplotlib.colors as mcolors
    import matplotlib.pyplot as plt
    from PIL import Image, ImageDraw
    from .common import font

    plt.rcParams['hatch.color'] = '#333333'
    plt.rcParams['hatch.linewidth'] = 1.0
    pc = ccrs.PlateCarree()
    x0, y0, x1, y1 = MAP
    w, h = (x1 - x0) * S, (y1 - y0) * S
    fig = plt.figure(figsize=(w / 100, h / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1], projection=ccrs.Mercator())
    ax.set_extent([LON(x0), LON(x1), LAT(y1), LAT(y0)], crs=pc)
    ax.set_aspect("auto")
    ax.set_facecolor("white")
    cmap = mcolors.ListedColormap(COLORS)
    norm = mcolors.BoundaryNorm(LEVELS, cmap.N)
    k = int(np.argmin(np.abs(nd["valid"] - valid.timestamp())))
    hs = np.ma.masked_invalid(nd["hs"][k].astype(np.float32))
    filled = False
    if wave is not None:   # GFS-Wave underneath, stippled, shows only where NDFD has no data
        wla, wlo, whs = wave
        if np.isfinite(whs).any():
            ax.pcolormesh(wlo, wla, np.ma.masked_invalid(whs), cmap=cmap, norm=norm, transform=pc,
                          shading="auto", zorder=0.5)
            ax.contourf(wlo, wla, np.where(np.isfinite(whs), 1.0, np.nan), levels=[0.5, 1.5], colors="none",
                        hatches=["..."], transform=pc, zorder=0.6)
            counts = np.isfinite(nd["hs"]).reshape(len(nd["hs"]), -1).sum(1)
            filled = bool(np.isfinite(nd["hs"][k]).sum() < 0.9 * counts.max())
    ax.pcolormesh(nd["lons"], nd["lats"], hs, cmap=cmap, norm=norm, transform=pc, shading="auto", zorder=1)
    ax.add_feature(cfeature.LAND.with_scale("50m"), facecolor="white", edgecolor="none", zorder=2)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="black", linewidth=1.1, zorder=3)
    ax.add_feature(cfeature.STATES.with_scale("50m"), edgecolor="black", linewidth=0.6, zorder=3)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="black", linewidth=0.6, zorder=3)
    for lo in range(-96, -74, 2):
        ax.plot([lo, lo], [18, 34], transform=pc, color="black", lw=0.8, ls=(0, (4, 4)), zorder=3.5)
    for la in range(20, 34, 2):
        ax.plot([-100, -70], [la, la], transform=pc, color="black", lw=0.8, ls=(0, (4, 4)), zorder=3.5)
    if wind:
        la, lo, u, v = wind
        s = 2  # every 0.5 degree
        ax.barbs(lo[::s, ::s], la[::s, ::s], u[::s, ::s], v[::s, ::s], transform=pc, length=5.2,
                 linewidth=0.8, color="black", zorder=4, sizes=dict(emptybarb=0))
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    mapimg = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")

    canvas = Image.new("RGB", (CW, CH), "white")
    canvas.paste(mapimg, (x0 * S, y0 * S))
    d = ImageDraw.Draw(canvas)
    # header line in the strip area (the slide shows it enlarged above the map)
    vt = valid
    text = f"NDFD WAVE HT (FT) + GFS 10M WIND (KT) VALID {vt:%a %m/%d/%y %HUTC}".upper()
    sx0, sy0, sx1, sy1 = [c * S for c in STRIP]
    # same block font, size and baseline as the header on the MAG period map beside it
    from . import magfont
    magfont.draw(d, text, (sx0 + sx1) / 2 - magfont.width(text, S) / 2, sy0 + 11 * S, scale=S)
    if filled:   # say where the stippled area comes from, in the map's lower left corner
        note = "STIPPLED: GFS-WAVE (NO NDFD DATA)"
        nx, ny = x0 * S + 10 * S, y1 * S - 22 * S
        d.rectangle([nx - 4 * S, ny - 4 * S, nx + magfont.width(note, S) + 2 * S, ny + 13 * S],
                    fill="white", outline="black", width=S)
        magfont.draw(d, note, nx, ny, scale=S)
    # color scale: discrete boxes with labels, like the MAG images
    lx0, ly0, lx1, ly1 = [c * S for c in SCALE]
    n = len(COLORS)
    bh = (ly1 - ly0 - 30 * S) / n
    fl = font(int(13 * S), False)
    for i, c in enumerate(COLORS):
        yb = ly1 - 10 * S - (i + 1) * bh
        d.rectangle([lx0 + 8 * S, yb, lx0 + 24 * S, yb + bh - 1], fill=c, outline="black")
        d.text((lx0 + 27 * S, yb + bh - 9 * S), f"{LEVELS[i]}", fill="black", font=fl)
    d.text((lx0 + 27 * S, ly1 - 10 * S - n * bh - 9 * S), f"{LEVELS[-1]}", fill="black", font=fl)
    d.text((lx0 + 6 * S, ly0 + 2 * S), "FT", fill="black", font=font(int(13 * S), True))
    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue()


# Peak wave period scale for the right-hand (MAG GFS-Wave) maps, drawn in the same style as the
# wave height scale above. Colors and class limits are MAG's own (seconds), so the map still matches.
PER_EDGES = [2, 4, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21]
PER_COLORS = ["#104e8b", "#0000ff", "#1e90ff", "#00b2ee", "#00eeee", "#00ff00", "#00cd00", "#008b00",
              "#7fff00", "#ffff00", "#eeee00", "#ffd700", "#ff7f00", "#ff0000", "#ee4000", "#cd0000",
              "#8b0000", "#cd8500"]


def period_scale():
    """PNG of the period scale alone, the size of the SCALE area on the 2x canvas."""
    from PIL import Image, ImageDraw
    from .common import font
    S = 2
    lx0, ly0, lx1, ly1 = [c * S for c in SCALE]
    im = Image.new("RGB", (lx1 - lx0, ly1 - ly0), "white")
    d = ImageDraw.Draw(im)
    n = len(PER_COLORS)
    bh = (ly1 - ly0 - 30 * S) / n
    fl = font(int(13 * S), False)
    for i, c in enumerate(PER_COLORS):
        yb = (ly1 - ly0) - 10 * S - (i + 1) * bh
        d.rectangle([8 * S, yb, 24 * S, yb + bh - 1], fill=c, outline="black")
        if i:
            d.text((27 * S, yb + bh - 9 * S), f"{PER_EDGES[i - 1]}", fill="black", font=fl)
    d.text((6 * S, 2 * S), "SEC", fill="black", font=font(int(13 * S), True))
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def build(out):
    today = now_local().date()
    days = [today + dt.timedelta(days=i) for i in range(N_DAYS)]
    valids = [dt.datetime(d.year, d.month, d.day, 18, tzinfo=dt.timezone.utc) for d in days]
    (out / "wave_per_scale.png").write_bytes(period_scale())
    nd = load_ndfd(out)
    gfs_init, winds = _gfs_wind(valids)
    try:
        wave_init, waves = _gfs_wave(valids)
    except Exception:  # noqa: BLE001
        wave_init, waves = None, {}
    meta, made, missing = {}, 0, []
    for i, (day, v) in enumerate(zip(days, valids), start=1):
        key = f"wave_hgt_d{i}"
        if abs(int(nd["valid"][np.argmin(np.abs(nd["valid"] - v.timestamp()))]) - v.timestamp()) > 3.5 * 3600:
            (out / f"{key}.png").write_bytes(unavailable("NDFD Wave Height", day, "NDFD has no data for 18Z",
                                                         size=(CW, CH), center=(0.66, 0.36)))
            missing.append(key)
            continue
        w = winds.get(v)
        (out / f"{key}.png").write_bytes(render(nd, v, (w if w else None), gfs_init, waves.get(v)))
        meta[key] = {"valid": f"{day:%Y-%m-%d}", "ndfd": str(nd["stamp"]), "gfs": f"{gfs_init:%Y-%m-%dT%HZ}" if gfs_init else None}
        made += 1
    (out / "ndfd_seas.json").write_text(json.dumps(meta, indent=1))
    note = f"{made} NDFD wave maps" + (f" with GFS {gfs_init:%d/%HZ} winds" if gfs_init else " (no GFS winds)")
    if missing:
        note += f"; not available: {', '.join(missing)}"
    if made == 0:
        raise RuntimeError(note)
    return note


def preview(out):
    """For the Product preview workflow: the wave maps plus the slide 3 table, without touching the deck."""
    from . import route_table
    return build(out) + " | " + route_table.build(out)
