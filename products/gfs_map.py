"""GFS surface map drawn from raw NOMADS GRIB in a clean, GALWEM-like style:
tan land, light blue-gray ocean, 6-h precipitation (green -> dark green -> yellow -> red),
dark gray MSLP isobars, black 10-m wind barbs, and a dotted lat/lon grid with inline labels.

Pegasus frame: 98W-70W, 19.8N-35N in an undistorted Mercator view, the whole image shown on
the slide (no crop). The product line sits in a white band along the bottom. Rendered at
SCALE x the base size for sharpness."""
import datetime as dt
import io
import tempfile

import numpy as np

from .common import get

SCALE = 2
LON0, LON1, LAT0, LAT1 = -98.0, -70.0, 19.8, 35.0
BAND = 34          # px: white band for the product line along the bottom
BARB_STEP = 2      # grid points between wind barbs on the 0.25-degree grid (2 = every 0.5 degree)


def _m(lat):
    """Mercator y in degrees."""
    return np.degrees(np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)))


W = 1280
H = int(round(W * (_m(LAT1) - _m(LAT0)) / (LON1 - LON0)))   # undistorted: 787


def _px(lon, lat):
    """Image pixel coordinates (W x H frame) of lon/lat."""
    return (np.asarray(lon) - LON0) / (LON1 - LON0) * W, (_m(LAT1) - _m(np.asarray(lat))) / (_m(LAT1) - _m(LAT0)) * H


def _lonlat(x, y):
    return LON0 + x / W * (LON1 - LON0), _inv_merc(_m(LAT1) - y / H * (_m(LAT1) - _m(LAT0)))


NOMADS = ("https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl?"
          "file=gfs.t{cc:02d}z.pgrb2.0p25.f{fff:03d}"
          "&lev_mean_sea_level=on&lev_10_m_above_ground=on&lev_surface=on&lev_entire_atmosphere=on"
          "&var_PRMSL=on&var_UGRD=on&var_VGRD=on&var_APCP=on&var_TCDC=on"
          "&subregion=&leftlon=-115&rightlon=-35&toplat=52&bottomlat=-8&dir=%2Fgfs.{ymd}%2F{cc:02d}%2Fatmos")
LAND, OCEAN = "#f6e7c8", "#d9e6e8"
LINE = "#4a4a4a"
# 6-h precipitation (inches): light green = light ... dark green ... yellow ... red
P_LEVELS = [0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 1.00, 1.50, 2.00, 10.0]
P_COLORS = ["#c9ecbd", "#93d58a", "#4fb35a", "#23843a", "#0f5c27", "#f4e65a", "#f2b233", "#e8562a", "#c0141c"]


def _inv_merc(m):
    return np.degrees(2 * np.arctan(np.exp(np.radians(m))) - np.pi / 2)


def _fields(init, fff):
    """MSLP (mb), 10-m u/v (kt), 6-h precip ending at fff (in), total cloud (%), lats, lons."""
    import pygrib

    def grab(f):
        data = get(NOMADS.format(cc=init.hour, fff=f, ymd=f"{init:%Y%m%d}"), tries=3, timeout=90).content
        with tempfile.NamedTemporaryFile(suffix=".grb2") as tf:
            tf.write(data)
            tf.flush()
            g = pygrib.open(tf.name)
            recs = list(g)
            g.close()
        return recs

    recs = grab(fff)
    by = {}
    for r in recs:
        by.setdefault(r.shortName, []).append(r)
    mslp, lats, lons = (by.get("prmsl") or by["msl"])[0].data()
    u = by["10u"][0].values * 1.943844
    v = by["10v"][0].values * 1.943844
    # APCP: use a record covering exactly (fff-6, fff]; else difference of 0-based totals
    ap = {(int(r.startStep), int(r.endStep)): r.values for r in by.get("tp", [])}
    if (fff - 6, fff) in ap:
        pcp = ap[(fff - 6, fff)]
    elif (0, fff) in ap:
        prev = {(int(r.startStep), int(r.endStep)): r.values for r in grab(fff - 6) if r.shortName == "tp"}
        if (0, fff - 6) in prev:
            pcp = ap[(0, fff)] - prev[(0, fff - 6)]
        elif (fff - 12, fff - 6) in prev and (fff - 12, fff) in ap:
            pcp = ap[(fff - 12, fff)] - prev[(fff - 12, fff - 6)]
        else:
            pcp = ap[(0, fff)] - next(iter(prev.values())) if prev else ap[(0, fff)]
    elif ap:
        (s, e), vals = max(ap.items(), key=lambda kv: kv[0][1])
        pcp = vals
    else:
        pcp = np.zeros_like(mslp)
    pcp = np.clip(np.asarray(pcp), 0, None) / 25.4  # kg m-2 (mm) -> inches
    # total cloud cover (%): the record with the shortest averaging period ending at fff
    tc = [r for r in by.get("tcc", []) if int(getattr(r, "endStep", fff)) == fff] or by.get("tcc", [])
    if tc:
        r = min(tc, key=lambda r: int(r.endStep) - int(r.startStep))
        cloud = np.asarray(r.values)
    else:
        cloud = np.zeros_like(pcp)
    lons = np.where(lons > 180, lons - 360, lons)
    return np.asarray(mslp) / 100.0, np.asarray(u), np.asarray(v), pcp, cloud, lats, lons


def render(init, fff):
    """PNG bytes of the map for GFS run `init` (UTC) at forecast hour fff."""
    import matplotlib
    matplotlib.use("Agg")
    import cartopy.crs as ccrs
    import cartopy.feature as cfeature
    import matplotlib.patheffects as pe
    import matplotlib.pyplot as plt

    mslp, u, v, pcp, cloud, lats, lons = _fields(init, fff)
    lon0, lon1, lat0, lat1 = LON0, LON1, LAT0, LAT1
    proj = ccrs.Mercator()
    pc = ccrs.PlateCarree()
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100 * SCALE)
    ax = fig.add_axes([0, 0, 1, 1], projection=proj)
    ax.set_extent([lon0, lon1, lat0, lat1], crs=pc)
    ax.set_aspect("auto")  # frame is sized to the undistorted Mercator aspect
    ax.set_facecolor(OCEAN)
    ax.add_feature(cfeature.LAND.with_scale("50m"), facecolor=LAND, edgecolor="none", zorder=0)
    ax.add_feature(cfeature.LAKES.with_scale("50m"), facecolor=OCEAN, edgecolor=LINE, linewidth=0.4, zorder=0.5)

    # total cloud cover: medium-gray veil (distinct from the blue-gray ocean), more opaque where cloudier (under the precip)
    # same shading as the KSC briefing's GFS maps
    ax.contourf(lons, lats, cloud, levels=[20, 40, 60, 80, 101], transform=pc, zorder=0.8,
                colors=[(0.63, 0.64, 0.66, a) for a in (0.21, 0.32, 0.44, 0.56)])
    cf = ax.contourf(lons, lats, pcp, levels=P_LEVELS, colors=P_COLORS, alpha=0.82, transform=pc, zorder=1)

    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="#000000", linewidth=1.3, zorder=2.2)  # above the state outlines, which also trace the US coast
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="#2b2b2b", linewidth=0.8, zorder=2)
    ax.add_feature(cfeature.STATES.with_scale("50m"), edgecolor="#555555", linewidth=0.5, zorder=2)

    # dotted lat/lon grid with inline labels (like the GALWEM chart), dark enough to read over water
    GRID = "#262626"
    for lo in range(-105, -50, 5):
        ax.plot([lo, lo], [lat0, lat1], transform=pc, color=GRID, lw=1.0, ls=(0, (1, 2.2)), zorder=2.5)
    for la in range(5, 45, 5):
        ax.plot([lon0, lon1], [la, la], transform=pc, color=GRID, lw=1.0, ls=(0, (1, 2.2)), zorder=2.5)
    halo = [pe.withStroke(linewidth=1.6, foreground="white")]
    for lo in range(-100, -50, 5):
        for la in range(10, 45, 5):
            ax.text(lo + 0.15, la + 0.35, f"{la}N", transform=pc, fontsize=7, color=GRID, fontweight="bold",
                    zorder=2.6, path_effects=halo)
            ax.text(lo + 0.15, la - 2.1, f"{abs(lo)}W", transform=pc, fontsize=7, color=GRID, fontweight="bold",
                    rotation=90, zorder=2.6, path_effects=halo)

    # MSLP every 4 mb, dark gray, labeled
    cs = ax.contour(lons, lats, mslp, levels=np.arange(960, 1060, 4), colors="#363636", linewidths=1.15,
                    transform=pc, zorder=3)
    for t in ax.clabel(cs, fmt="%d", fontsize=7.5, inline=True, inline_spacing=3):
        t.set_color("#262626")

    _highs_lows(ax, pc, lons, lats, mslp, pe)

    # 10-m wind barbs (kt) every 0.5 degree
    s = BARB_STEP
    ax.barbs(lons[::s, ::s], lats[::s, ::s], u[::s, ::s], v[::s, ::s], transform=pc, length=4.0,
             linewidth=0.7, color="black", zorder=4, sizes=dict(emptybarb=0))

    # product line in a white band along the bottom of the image
    valid = init + dt.timedelta(hours=fff)
    ax.add_patch(plt.Rectangle((0, 0), 1, BAND / H, transform=ax.transAxes, color="white", zorder=8))
    ax.text(0.5, BAND / 2 / H, f"GFS {init:%m/%d/%y %H}UTC  {fff:03d}HR FCST  VALID {valid:%a %m/%d/%y %H}UTC   "
            "6-HR PRECIP (IN), CLOUD COVER, MSLP (MB), 10-M WIND (KT)",
            transform=ax.transAxes, ha="center", va="center", fontsize=7.5, zorder=9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100 * SCALE)
    plt.close(fig)
    from PIL import Image  # 256-color PNG keeps the deck small with no visible loss
    im = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    out = io.BytesIO()
    im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(out, "PNG", optimize=True)
    return out.getvalue()


def _highs_lows(ax, pc, lons, lats, mslp, pe, win=29, min_depth=1.5):
    """Stamp a blue H / red L (with central pressure) at MSLP highs and lows that sit in
    the map. A center must be the extreme within ~7 deg and stand out
    from its surroundings by at least `min_depth` mb."""
    from scipy import ndimage
    sm = ndimage.gaussian_filter(mslp, 2.0)
    mean = ndimage.uniform_filter(sm, win)
    X, Y = _px(lons, lats)
    vis = (X > 25) & (X < W - 25) & (Y > 25) & (Y < H - BAND - 15)
    halo = [pe.withStroke(linewidth=3, foreground="white")]
    for kind, ext, color in (("H", ndimage.maximum_filter, "#0033cc"), ("L", ndimage.minimum_filter, "#d40000")):
        peak = (sm == ext(sm, size=win, mode="nearest")) & vis
        if kind == "H":
            peak &= sm - mean >= min_depth
        else:
            peak &= mean - sm >= min_depth
        for j, i in zip(*np.nonzero(peak)):
            ax.text(lons[j, i], lats[j, i], kind, transform=pc, color=color, fontsize=20, fontweight="bold",
                    ha="center", va="center", zorder=7, path_effects=halo)
            ax.text(lons[j, i], lats[j, i] - 1.0, f"{mslp[j, i]:.0f}", transform=pc, color=color, fontsize=8,
                    fontweight="bold", ha="center", va="top", zorder=7, path_effects=halo)
