"""Pegasus barge seas maps: GFS-Wave significant wave height and peak wave period/direction
over the Gulf and Florida waters (Stennis to KSC), valid 18Z (1 PM EST) on each of the next
five days.

Files (stable names, so the Pegasus deck can link to them):
  wave_hgt_d1.png ... wave_hgt_d5.png   significant wave height (ft)
  wave_per_d1.png ... wave_per_d5.png   peak wave period (s) with peak direction arrows
  waves.json                            run and valid date of each file

Day 1 is today (Eastern). The valid date and model run are printed on every image. If the
GFS-Wave data can't be had for a day, that day's image is replaced with a plain "not available"
card rather than left showing a different day.
"""
import datetime as dt
import io
import json
import tempfile
import time

import numpy as np
import requests

from .common import UA, get, now_local

N_DAYS = 5
W, H = 1512, 1000          # fits the deck's picture frames (5.49 x 3.63 M EMU)
LON0, LON1, LAT0, LAT1 = -92.5, -77.5, 22.5, 31.5
GRIDS = ("global.0p16", "atlocn.0p16")
IDX = ("https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/gfs.{ymd}/{cc:02d}/wave/gridded/"
       "gfswave.t{cc:02d}z.{grid}.f{fff:03d}.grib2.idx")
FILTER = ("https://nomads.ncep.noaa.gov/cgi-bin/filter_gfswave.pl?"
          "dir=%2Fgfs.{ymd}%2F{cc:02d}%2Fwave%2Fgridded&file=gfswave.t{cc:02d}z.{grid}.f{fff:03d}.grib2"
          "&var_HTSGW=on&var_PERPW=on&var_DIRPW=on&lev_surface=on"
          "&subregion=&leftlon={l}&rightlon={r}&toplat={t}&bottomlat={b}")
# fallback for the period map: NCEP MAG's ready-made GFS-Wave Gulf image
MAG_PER = "https://mag.ncep.noaa.gov/data/gfs-wave/{cc:02d}/gfs-wave_goam_{fff:03d}_peak_dir_per.gif"

SITES = [("SSC", 30.36, -89.60), ("KSC", 28.41, -80.60)]
LAND, OCEAN_NAN = "#efe6d2", "#ffffff"
H_LEVELS = [0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 30]
H_COLORS = ["#08306b", "#1f5fa8", "#3b8bd0", "#6cb6e6", "#3fbf9a", "#8fd14f", "#f0e442",
            "#f5b041", "#e8702a", "#d7301f", "#a50f63", "#7a0177", "#4d004b"]
P_LEVELS = list(range(0, 21, 1))


def _head_ok(url):
    for attempt in range(3):
        try:
            return requests.head(url, headers=UA, timeout=30, allow_redirects=True).status_code == 200
        except requests.RequestException:
            time.sleep(4 * (attempt + 1))
    return False


def _find_run(valids):
    """Newest GFS-Wave run (and grid) on NOMADS that has every valid time in `valids`."""
    now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3, minutes=30)
    start = now.replace(hour=now.hour - now.hour % 6, minute=0, second=0, microsecond=0)
    for back in range(0, 30, 6):
        init = start - dt.timedelta(hours=back)
        for grid in GRIDS:
            fhs = [int((v - init).total_seconds() // 3600) for v in valids]
            if min(fhs) < 0:
                continue
            if all(_head_ok(IDX.format(ymd=f"{init:%Y%m%d}", cc=init.hour, grid=grid, fff=f))
                   for f in (fhs[0], fhs[-1])):
                return init, grid
    return None, None


def _fields(init, grid, fff):
    """(lats, lons, height ft, period s, direction deg-from) for one forecast hour."""
    import pygrib
    last = None
    # NOMADS wants 0-360 longitudes on the global wave grids; try that first, then -180..180
    for l, r in ((360 + LON0 - 1, 360 + LON1 + 1), (LON0 - 1, LON1 + 1)):
        url = FILTER.format(ymd=f"{init:%Y%m%d}", cc=init.hour, grid=grid, fff=fff,
                            l=l, r=r, t=LAT1 + 1, b=LAT0 - 1)
        try:
            data = get(url, tries=3, timeout=90).content
            if not data.startswith(b"GRIB"):
                raise RuntimeError("NOMADS did not return GRIB")
        except Exception as e:  # noqa: BLE001
            last = e
            continue
        with tempfile.NamedTemporaryFile(suffix=".grb2") as tf:
            tf.write(data)
            tf.flush()
            g = pygrib.open(tf.name)
            by = {r.shortName: r for r in g}
            g.close()
        hs, lats, lons = by["swh"].data()
        per = by["perpw"].values
        dirp = by["dirpw"].values
        lons = np.where(lons > 180, lons - 360, lons)
        return lats, lons, np.ma.masked_invalid(hs) * 3.28084, np.ma.masked_invalid(per), np.ma.masked_invalid(dirp)
    raise last


def _frame(title, valid, init, fff):
    """Figure + map axes + colorbar axes sized for the slide picture frames."""
    import matplotlib
    matplotlib.use("Agg")
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    import matplotlib.pyplot as plt

    pc = ccrs.PlateCarree()
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    ax = fig.add_axes([0.095, 0.085, 0.835, 0.845], projection=ccrs.Mercator())
    cax = fig.add_axes([0.035, 0.105, 0.022, 0.805])
    ax.set_extent([LON0, LON1, LAT0, LAT1], crs=pc)
    ax.set_aspect("auto")
    ax.add_feature(cfeature.LAND.with_scale("50m"), facecolor=LAND, edgecolor="none", zorder=3)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="black", linewidth=1.0, zorder=4)
    ax.add_feature(cfeature.STATES.with_scale("50m"), edgecolor="#777777", linewidth=0.5, zorder=4)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="#444444", linewidth=0.6, zorder=4)
    gl = ax.gridlines(crs=pc, draw_labels=True, linewidth=0.5, color="#555555", alpha=0.5, linestyle=":",
                      xlocs=range(-92, -76, 2), ylocs=range(22, 33, 2), zorder=5)
    gl.top_labels = gl.left_labels = False
    gl.xlabel_style = gl.ylabel_style = {"size": 16}
    for name, la, lo in SITES:
        ax.plot(lo, la, "o", ms=12, mfc="black", mec="white", mew=2, transform=pc, zorder=7)
        ax.text(lo + 0.18, la + 0.12, name, transform=pc, fontsize=20, fontweight="bold", zorder=7,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
    local = valid.astimezone(now_local().tzinfo)
    fig.text(0.5, 0.968, title, ha="center", va="center", fontsize=28, fontweight="bold")
    fig.text(0.5, 0.028, f"Valid {local:%a %d %b %Y} {local:%-I %p} ET ({valid:%H}Z)    "
             f"GFS-Wave {init:%d %b %HZ} run, F{fff:03d}", ha="center", va="center", fontsize=19, fontweight="bold")
    return fig, ax, cax, pc


def _png(fig):
    import matplotlib.pyplot as plt
    from PIL import Image
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100)
    plt.close(fig)
    im = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    out = io.BytesIO()
    im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, "PNG", optimize=True)
    return out.getvalue()


def render_height(lats, lons, hs, valid, init, fff):
    import matplotlib.colors as mcolors
    import matplotlib.patheffects as pe
    import matplotlib.pyplot as plt
    fig, ax, cax, pc = _frame("Significant Wave Height (ft)", valid, init, fff)
    cmap = mcolors.ListedColormap(H_COLORS)
    norm = mcolors.BoundaryNorm(H_LEVELS, cmap.N)
    cf = ax.pcolormesh(lons, lats, hs, cmap=cmap, norm=norm, transform=pc, shading="auto", zorder=1)
    cs = ax.contour(lons, lats, hs, levels=[2, 4, 6, 8, 10, 12, 15], colors="black", linewidths=0.7,
                    transform=pc, zorder=2)
    for t in ax.clabel(cs, fmt="%d", fontsize=15, inline=True):
        t.set_path_effects([pe.withStroke(linewidth=2.5, foreground="white")])
    cb = plt.colorbar(cf, cax=cax, ticks=H_LEVELS[:-1])
    cb.ax.tick_params(labelsize=16)
    cb.set_label("ft", fontsize=17)
    cb.ax.yaxis.set_label_position("left")
    return _png(fig)


def render_period(lats, lons, per, dirp, valid, init, fff):
    import matplotlib.pyplot as plt
    fig, ax, cax, pc = _frame("Peak Wave Period (s) & Direction", valid, init, fff)
    cf = ax.pcolormesh(lons, lats, per, cmap="jet", vmin=0, vmax=20, transform=pc, shading="auto", zorder=1)
    # arrows point the way the waves travel (DIRPW is the direction they come from)
    s = max(1, int(round(0.5 / abs(float(lats[1, 0] - lats[0, 0]))))) if lats.shape[0] > 1 else 1
    la, lo, d = lats[::s, ::s], lons[::s, ::s], np.radians(np.ma.filled(dirp[::s, ::s], np.nan) + 180.0)
    ax.quiver(lo, la, np.sin(d), np.cos(d), transform=pc, angles="xy", scale=48, width=0.0022,
              headwidth=4, headlength=4.5, color="black", zorder=2, regrid_shape=None)
    cb = plt.colorbar(cf, cax=cax, ticks=range(0, 21, 2))
    cb.ax.tick_params(labelsize=16)
    cb.set_label("seconds", fontsize=17)
    cb.ax.yaxis.set_label_position("left")
    return _png(fig)


def unavailable(kind, day, why="", size=(W, H), center=(0.5, 0.5)):
    """Plain card used when a day's map can't be made (never show another day's map).
    `center` is where the text block sits, as fractions of the card (for cropped pictures)."""
    from PIL import Image, ImageDraw
    from .common import font
    W, H = size
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([4, 4, W - 5, H - 5], outline=(150, 150, 150), width=3)
    lines = [(f"{kind}", 44, True), (f"{day:%A %d %B %Y}", 40, False), ("Not available this update", 36, False)]
    if why:
        lines.append((why[:90], 22, False))
    y = int(H * center[1]) - 120
    for text, fs, bold in lines:
        f = font(fs, bold)
        w = d.textlength(text, font=f)
        d.text((W * center[0] - w / 2, y), text, fill=(60, 60, 60), font=f)
        y += fs + 30
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def build(out):
    today = now_local().date()
    days = [today + dt.timedelta(days=i) for i in range(N_DAYS)]
    valids = [dt.datetime(d.year, d.month, d.day, 18, tzinfo=dt.timezone.utc) for d in days]
    try:
        meta = json.loads((out / "waves.json").read_text())
    except Exception:  # noqa: BLE001
        meta = {}
    init, grid = _find_run(valids)
    made, missing = 0, []
    for i, (day, valid) in enumerate(zip(days, valids), start=1):
        fff = int((valid - init).total_seconds() // 3600) if init else None
        hgt = per = None
        why = "GFS-Wave run not found on NOMADS"
        if init:
            try:
                lats, lons, hs, pp, dd = _fields(init, grid, fff)
                hgt = render_height(lats, lons, hs, valid, init, fff)
                per = render_period(lats, lons, pp, dd, valid, init, fff)
            except Exception as e:  # noqa: BLE001
                why = f"{type(e).__name__}: {str(e)[:70]}"
            if per is None:  # NCEP MAG's own Gulf period map, if our render failed
                try:
                    per = get(MAG_PER.format(cc=init.hour, fff=fff), tries=2, timeout=40).content
                except Exception:  # noqa: BLE001
                    pass
        for kind, data, label in (("hgt", hgt, "Significant Wave Height"), ("per", per, "Peak Wave Period & Direction")):
            key = f"wave_{kind}_d{i}"
            prev = meta.get(key, {})
            if data is not None:
                (out / f"{key}.png").write_bytes(data)
                meta[key] = {"valid": f"{day:%Y-%m-%d}", "run": f"{init:%Y-%m-%dT%HZ}", "fff": fff}
                made += 1
            elif prev.get("valid") != f"{day:%Y-%m-%d}" or not (out / f"{key}.png").exists():
                (out / f"{key}.png").write_bytes(unavailable(label, day, why))
                meta[key] = {"valid": f"{day:%Y-%m-%d}", "run": None}
                missing.append(key)
            # else: keep the image already published for this same day
    (out / "waves.json").write_text(json.dumps(meta, indent=1))
    note = f"GFS-Wave {init:%d/%HZ} {grid}: {made} maps" if init else "no GFS-Wave run found"
    if missing:
        note += f"; not available: {', '.join(missing)}"
    if made == 0:
        raise RuntimeError(note)
    return note
