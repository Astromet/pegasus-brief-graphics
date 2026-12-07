import io, math, datetime as dt, json
import numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import cartopy.crs as ccrs, cartopy.feature as cfeature
from route import OUT, RET, along, nm, DEP, ARR, kt, TOTAL
LON0, LON1, LAT0, LAT1 = -90.3, -79.4, 23.6, 30.7
m = lambda la: math.degrees(math.log(math.tan(math.pi / 4 + math.radians(la) / 2)))
W = 1410; H = int(round(W * (m(LAT1) - m(LAT0)) / (LON1 - LON0)))
def frac(la, lo):
    return (lo - LON0) / (LON1 - LON0), (m(LAT1) - m(la)) / (m(LAT1) - m(LAT0))
pc = ccrs.PlateCarree()
fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
ax = fig.add_axes([0, 0, 1, 1], projection=ccrs.Mercator())
ax.set_extent([LON0, LON1, LAT0, LAT1], crs=pc); ax.set_aspect("auto")
ax.add_feature(cfeature.OCEAN.with_scale("50m") if False else cfeature.NaturalEarthFeature("physical", "land", "50m"), facecolor="#efe6cf", edgecolor="none", zorder=1)
ax.set_facecolor("#a9d3ea")
ax.add_feature(cfeature.LAKES.with_scale("50m"), facecolor="#a9d3ea", edgecolor="#6b8fa6", linewidth=0.5, zorder=1.5)
ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="#4a4a4a", linewidth=0.9, zorder=2)
ax.add_feature(cfeature.STATES.with_scale("50m"), edgecolor="#8a8a8a", linewidth=0.6, zorder=2)
ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="#8a8a8a", linewidth=0.6, zorder=2)
for lo in range(-90, -78, 2):
    ax.plot([lo, lo], [LAT0, LAT1], transform=pc, color="#5a7d93", lw=0.5, ls=(0, (2, 3)), zorder=2.2)
for la in range(24, 31, 2):
    ax.plot([LON0, LON1], [la, la], transform=pc, color="#5a7d93", lw=0.5, ls=(0, (2, 3)), zorder=2.2)
# return track with direction arrows (KSC -> SSC)
lats = [p[0] for p in RET]; lons = [p[1] for p in RET]
ax.plot(lons, lats, transform=pc, color="white", lw=7, zorder=3, solid_capstyle="round")
ax.plot(lons, lats, transform=pc, color="#1336c8", lw=3.6, zorder=3.1, solid_capstyle="round")
for d in np.arange(60, TOTAL - 30, 70):
    a = along(RET, d); b = along(RET, d + 8)
    ax.annotate("", xy=(b[1], b[0]), xytext=(a[1], a[0]), xycoords=pc._as_mpl_transform(ax), textcoords=pc._as_mpl_transform(ax),
                arrowprops=dict(arrowstyle="-|>,head_length=0.9,head_width=0.5", color="#1336c8", lw=0), zorder=3.2)
# noon positions (red), port and SSC markers
noons = []
t = DEP.replace(hour=12, minute=0)
while t < ARR:
    p = along(RET, kt * (t - DEP).total_seconds() / 3600); noons.append((t, p)); t += dt.timedelta(days=1)
for _, p in noons:
    ax.plot(p[1], p[0], "o", ms=15, mfc="#e01b1b", mec="white", mew=2.2, transform=pc, zorder=5)
KSC = (28.41, -80.60); END = RET[-1]; SSC = (30.36, -89.60)
ax.plot(KSC[1], KSC[0], "*", ms=26, mfc="#ffd400", mec="black", mew=1.2, transform=pc, zorder=6)
ax.plot(END[1], END[0], "s", ms=13, mfc="#ffd400", mec="black", mew=1.2, transform=pc, zorder=6)
ax.plot(SSC[1], SSC[0], "^", ms=15, mfc="#ffd400", mec="black", mew=1.2, transform=pc, zorder=6)
fig.savefig("route_return.png", dpi=100); plt.close(fig)
pos = {"noons": [(t.strftime("%Y-%m-%d"), *frac(*p), p[0], p[1]) for t, p in noons],
       "ksc": frac(*KSC), "end": frac(*END), "ssc": frac(*SSC), "W": W, "H": H}
json.dump(pos, open("route_pos.json", "w"), indent=1)
print(W, H, ARR)
