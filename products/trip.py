"""Pegasus trip schedule (assets/trip.json): where the barge is at any time, and plain-language
place names for positions."""
import datetime as dt
import json
import math

from .common import ASSETS

# outbound track: SSC river mouth -> Port Canaveral (read off the original route graphic)
OUTBOUND = [(29.05, -89.30), (28.70, -88.75), (27.70, -87.10), (26.40, -85.70), (25.10, -84.40),
            (24.55, -82.85), (24.42, -81.80), (24.55, -80.90), (25.20, -80.15), (25.80, -80.05),
            (26.80, -80.00), (27.50, -80.15), (28.00, -80.40), (28.41, -80.60)]
TRACKS = {"outbound": OUTBOUND, "return": OUTBOUND[::-1]}

REFS = [("Port Canaveral", 28.41, -80.60), ("Melbourne", 28.08, -80.60), ("Fort Pierce", 27.47, -80.29),
        ("Jupiter Inlet", 26.94, -80.07), ("Palm Beach", 26.71, -80.03), ("Fort Lauderdale", 26.12, -80.10),
        ("Miami", 25.77, -80.13), ("Key Largo", 25.09, -80.44), ("Marathon", 24.71, -81.09),
        ("Key West", 24.55, -81.80), ("Dry Tortugas", 24.63, -82.87), ("Naples", 26.14, -81.79),
        ("Tampa Bay", 27.60, -82.76), ("Cedar Key", 29.14, -83.03), ("Apalachicola", 29.73, -84.98),
        ("Pensacola", 30.35, -87.31), ("Mobile Bay", 30.23, -88.03), ("Pascagoula", 30.34, -88.55),
        ("Gulfport", 30.36, -89.09), ("Chandeleur Islands", 29.85, -88.84), ("Southwest Pass", 28.93, -89.43),
        ("Port Fourchon", 29.10, -90.20)]


def load():
    t = json.loads((ASSETS / "trip.json").read_text())
    for leg in t["legs"]:
        for k in ("depart", "arrive", "start", "end"):
            if leg.get(k):
                leg[k] = dt.datetime.fromisoformat(leg[k])
    return t


def nm(a, b):
    la = math.radians((a[0] + b[0]) / 2)
    return 60 * math.hypot(b[0] - a[0], (b[1] - a[1]) * math.cos(la))


def along(path, d):
    for a, b in zip(path, path[1:]):
        L = nm(a, b)
        if d <= L:
            f = d / L if L else 0
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
        d -= L
    return path[-1]


def where(trip, t):
    """(leg, (lat, lon)) at time t (aware datetime)."""
    legs = trip["legs"]
    for leg in legs:
        if leg["kind"] == "transit" and leg["depart"] <= t < leg["arrive"]:
            path = [tuple(p) for p in leg["path"]] if leg.get("path") else TRACKS[leg["track"]]
            cps = leg.get("checkpoints")
            if cps:  # timed checkpoints along the path: constant speed between each pair
                pts = [(dt.datetime.fromisoformat(c["t"]), c["along_nm"]) for c in cps]
                for (t0, d0), (t1, d1) in zip(pts, pts[1:]):
                    if t0 <= t <= t1:
                        return leg, along(path, d0 + (d1 - d0) * ((t - t0) / (t1 - t0)))
                return leg, along(path, pts[-1][1] if t > pts[-1][0] else pts[0][1])
            total = sum(nm(a, b) for a, b in zip(path, path[1:]))
            f = (t - leg["depart"]) / (leg["arrive"] - leg["depart"])
            return leg, along(path, f * total)
        if leg["kind"] == "port" and leg["start"] <= t and (leg["end"] is None or t < leg["end"]):
            return leg, (leg["lat"], leg["lon"])
    first = legs[0]
    if t < (first.get("depart") or first.get("start")):
        p = TRACKS[first["track"]][0] if first["kind"] == "transit" else (first["lat"], first["lon"])
        return first, p
    last = legs[-1]
    return last, (last["lat"], last["lon"]) if last["kind"] == "port" else TRACKS[last["track"]][-1]


def final_arrival(trip):
    return max(leg["arrive"] for leg in trip["legs"] if leg["kind"] == "transit")


def place(lat, lon):
    """'25 nm SE of Miami' style name for a position."""
    best = min(REFS, key=lambda r: nm((lat, lon), (r[1], r[2])))
    d = nm((lat, lon), (best[1], best[2]))
    if d < 6:
        return f"off {best[0]}"
    brg = math.degrees(math.atan2((lon - best[2]) * math.cos(math.radians(lat)), lat - best[1])) % 360
    pts = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
    return f"{5 * round(d / 5):.0f} nm {pts[int((brg + 11.25) // 22.5) % 16]} of {best[0]}"


def area(lat, lon):
    """General area name for a position, for public slides: no coordinates or exact ranges."""
    near = min(REFS, key=lambda r: nm((lat, lon), (r[1], r[2])))[0]
    if lon > -80.45 and lat > 25.25:
        return f"Atlantic off {near}"
    if lat < 25.25 and lon > -82.95:
        return f"Florida Straits near {near}"
    if lat > 29.75 and lon < -88.3:
        return "Mississippi Sound"
    if lat < 26.5:
        return "Southeast Gulf"
    if lat < 28.6:
        return "Eastern Gulf" if lon > -86.0 else "Central Gulf"
    return f"Northern Gulf off {near}"
