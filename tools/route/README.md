# Route map for slide 2

`route.py` holds the track (read off the original outbound graphic, SSC river mouth to Port Canaveral),
the departure time and the trip length; it prints the noon-ET positions. `draw.py` draws the map
(`route_return.png`) and writes `route_pos.json` with each marker's position as a fraction of the
image, used to place the slide's editable labels.

For a new trip: change `DEP`, `RET_H` (or reverse the direction) in `route.py`, run
`python draw.py`, then replace the picture on slide 2 of `assets/pegasus_template.pptx`.
