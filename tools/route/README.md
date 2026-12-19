# Route map for slide 2

`route.py` holds the track (read off the original outbound graphic, SSC river mouth to Port Canaveral),
the departure time and the trip length; it prints the noon-ET positions. `draw.py` draws the map
(`route_return.png`) and writes `route_pos.json` with each marker's position as a fraction of the
image, used to place the slide's editable labels.

For a new trip: change `DEP`, `RET_H` (or reverse the direction) in `route.py`, run
`python draw.py`, then replace the picture on slide 2 of `assets/pegasus_template.pptx`.

## Trip of 12/7 (GS2-11 route timing chart)

Slide 2 uses `route_2026-12-07_blurred.png`: the route timing chart with the track, distance and
bearing labels, vessel name and destination icons blurred (OPSEC). The original chart is not kept in
this public repo. The track in `assets/trip.json` was traced from the chart (fitted to real
coastlines) and rounded to 0.1 deg; checkpoint times are the chart's 6 PM labels.

## Trip of 12/20 (SSC to KSC)

Same track as the 12/7 trip, reversed, with the same leg timing; departure assumed about midnight
Saturday night 12/19 (1 AM ET Sunday), arriving Port Canaveral Thursday afternoon 12/24. Slide 2 keeps
the blurred 12/7 chart (same track) with labels moved to the new evening positions.

**Re-timed 12/19:** the barge left SSC Friday night 12/18 and was just south of Gulfport about 10 AM ET
Saturday 12/19. `assets/trip.json` keeps the same track and leg timing, moved 18 h 45 min earlier:
arrival at Port Canaveral is now about Wednesday evening 12/23. The slide 2 labels were renamed to match
(the markers did not move): Friday night, late Saturday/Sunday/Monday/Tuesday night, and Wednesday evening.

## Trip of 12/19 (GS2-11 route timing chart, trip to Port Canaveral)

New route chart received 12/19 with noon and midnight markers from noon Sat 12/19 to midnight Tue/Wed 12/23.
The chart was georeferenced against the coastline (Mercator fit, ~96% land/water agreement), the waypoints
were read off it, and each marker was projected onto the track. `assets/trip.json` now uses that track
(rounded to 0.1 deg; south of the Keys and up the Gulf Stream side of the east coast) and those checkpoints.
Before noon Sat it holds at the river mouth until 7:45 AM; arrival at Port Canaveral is about 7:15 AM ET
Wednesday 12/23 at the last leg's pace (6.7 kt).

Slide 2 uses `route_2026-12-19_band.png`: the chart with the track, waypoints, distance labels, other tracks
and vessel icon removed, softened within 60 nm of the route, and the route drawn only as a translucent band
about 60 nm either side (OPSEC). The band and softening are on water only; land (the Florida peninsula etc.) is left clear. Labels give the day only (Depart SSC Friday night, Sunday, Monday, Tuesday,
Arrive Port Canaveral Wednesday morning). The original chart is not kept in this public repo.
