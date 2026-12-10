# NASA Pegasus barge forecast graphics (SSC to KSC)

**Current deck (all images embedded, rebuilt every 30 minutes):** https://astromet.github.io/pegasus-brief-graphics/Pegasus_Barge_Brief.pptx

Status of every product (last good update, errors): https://astromet.github.io/pegasus-brief-graphics/

A scheduled GitHub Action rebuilds the auto-updating images for the Pegasus barge forecast
PowerPoint every 30 minutes and publishes them with GitHub Pages at
`https://astromet.github.io/pegasus-brief-graphics/<file>`. The deck links to those addresses,
so opening it pulls the latest images; the published deck also has them saved inside it.

| File | Slide | What it is |
|---|---|---|
| `gfs_map_d1.png` … `gfs_map_d5.png` | Forecast Charts (5 days) | GFS surface map (6-h precip, cloud, MSLP, 10-m wind barbs every 0.5°), 98W-70W and 20N-35N, valid 18Z today … today+4 |
| `Pegasus_Barge_Brief.pptx` | | the deck, with dated titles and every current image embedded |

The Seas slides' left maps are drawn here: NWS NDFD significant wave height (ft) with GFS 10-m wind barbs, valid 18Z (`products/ndfd_seas.py`, files `wave_hgt_d1.png` … `wave_hgt_d5.png`), on the same layout as NCEP's images. The right maps link straight to NCEP MAG GFS-Wave (Gulf of America) peak period images from the 06Z run at
forecast hours 012, 036, 060, 084 and 108, which are 18Z (1 PM EST) on today … today+4. Those
addresses never change, so the template works even without this site. Each build switches the links in
the published deck to the newest GFS-Wave run NCEP has posted (00Z, 06Z, 12Z or 18Z), still valid 18Z each day. Each map is cropped to
92.5W-78W, 22.7N-30.7N (New Orleans to Port Canaveral; south edge where NDFD data ends); the color scale beside it and the strip above
it (model run and valid time) are crops of the same linked image. The 06Z run posts about 5 AM ET.

The other slides also link straight to their sources (NHC outlooks, NWS radar, SSEC winds aloft,
WPC surface analysis and QPF, SERFC 48-h QPF).

Each GFS map shows its valid date and model run. If a day's map can't be drawn, that slide shows a
"not available" card rather than another day's map.

Slide 4 (NHC Tropical Outlooks) is hidden by default: right-click it in PowerPoint and choose
**Hide Slide** again to show it during hurricane season.

## Each trip

`assets/trip.json` holds the schedule (departures, port stays, arrivals, ET). Every build works out
the slide 3 route table and the slide 2 key points from the newest GFS (temperature, wind,
showers/thunderstorms) runs and NWS NDFD wave height (seas) at the barge's scheduled position, every 3 hours
through each day (`products/route_table.py`). Rows run from today through today+4, but stop at the
day after the final arrival. In port, seas are for the adjacent waters (`seas_point`).

The route map on slide 2 is drawn with `tools/route/` when the schedule changes.
Edit them in the downloaded deck, or replace `assets/pegasus_template.pptx` with the edited deck
(keep the linked pictures) so the hourly builds carry them.

## Running

- Run by hand: **Actions → Update Pegasus graphics → Run workflow**
- Preview one product: **Actions → Product preview**, target `gfs_maps:build`
  (results land on the `exp-out` branch)
- Locally: `pip install -r requirements.txt && python build.py site`
