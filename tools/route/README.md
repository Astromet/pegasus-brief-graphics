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
