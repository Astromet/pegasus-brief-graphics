"""Pegasus return-trip timeline: track mirrors the outbound graphic, reversed."""
import datetime as dt, math
# outbound track (SSC river mouth -> Port Canaveral), read off the slide-2 graphic
OUT = [(29.05, -89.30), (28.70, -88.75), (27.70, -87.10), (26.40, -85.70), (25.10, -84.40),
       (24.55, -82.85), (24.42, -81.80), (24.55, -80.90), (25.20, -80.15), (25.80, -80.05),
       (26.80, -80.00), (27.50, -80.15), (28.00, -80.40), (28.41, -80.60)]
def nm(a, b):
    la = math.radians((a[0] + b[0]) / 2)
    return 60 * math.hypot(b[0] - a[0], (b[1] - a[1]) * math.cos(la))
def along(path, d):
    for a, b in zip(path, path[1:]):
        L = nm(a, b)
        if d <= L:
            f = d / L
            return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
        d -= L
    return path[-1]
TOTAL = sum(nm(a, b) for a, b in zip(OUT, OUT[1:]))
PLAN_OUT_H = 111.5                      # the graphic's planned trip: 7:30pm 11/27 -> 11:00am 12/02
RET_H = PLAN_OUT_H + 24                 # "about a day longer"
RET = OUT[::-1]
DEP = dt.datetime(2026, 12, 7, 8, 0)    # delayed: morning of Mon 12/7, ET
ARR = DEP + dt.timedelta(hours=RET_H)
kt = TOTAL / RET_H
if __name__ == "__main__":
    print(f"track {TOTAL:.0f} nm; outbound plan {TOTAL/PLAN_OUT_H:.1f} kt; return {kt:.1f} kt over {RET_H} h; arrive {ARR:%a %d %b %H:%M} ET")
    t = DEP.replace(hour=12, minute=0)
    while t < ARR:
        p = along(RET, kt * (t - DEP).total_seconds() / 3600)
        print(f"noon {t:%a %d %b}: {p[0]:.2f}N {abs(p[1]):.2f}W")
        t += dt.timedelta(days=1)
    # inbound today: arrive Port Canaveral ~08:00 tomorrow at the slow pace seen on the way out
    out_actual_h = (dt.datetime(2026, 12, 3, 8) - dt.datetime(2026, 11, 27, 20, 30)).total_seconds() / 3600
    v_in = TOTAL / out_actual_h
    p = along(RET, v_in * 20)
    print(f"inbound pace {v_in:.1f} kt -> noon Wed 02 Dec: {p[0]:.2f}N {abs(p[1]):.2f}W")
