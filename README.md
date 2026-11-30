# NASA Pegasus barge forecast graphics (SSC to KSC)

**Current deck (all images embedded, rebuilt every hour):** https://astromet.github.io/pegasus-brief-graphics/Pegasus_Barge_Brief.pptx

Status of every product (last good update, errors): https://astromet.github.io/pegasus-brief-graphics/

A scheduled GitHub Action rebuilds the auto-updating images for the Pegasus barge forecast
PowerPoint every hour and publishes them with GitHub Pages at
`https://astromet.github.io/pegasus-brief-graphics/<file>`. The deck links to those addresses,
so opening it pulls the latest images; the published deck also has them saved inside it.

| File | Slide | What it is |
|---|---|---|
| `gfs_map_d1.png` … `gfs_map_d5.png` | Forecast Charts (5 days) | GFS surface map (6-h precip, cloud, MSLP, 10-m wind, 1000-500 mb thickness) valid 18Z today … today+4 |
| `wave_hgt_d1.png` … `wave_hgt_d5.png` | Seas (5 days) | GFS-Wave significant wave height (ft), Gulf and Florida waters, valid 18Z today … today+4 |
| `wave_per_d1.png` … `wave_per_d5.png` | Seas (5 days) | GFS-Wave peak wave period (s) with peak direction arrows, same times |
| `Pegasus_Barge_Brief.pptx` | | the deck, with dated titles and every current image embedded |

The other slides link straight to their sources (NHC outlooks, NWS radar, SSEC winds aloft,
WPC surface analysis and QPF, SERFC 48-h QPF).

Each map shows its valid date and model run. If a day's data can't be had, that slide shows a
"not available" card rather than another day's map.

## Each trip

Slide 2 (key points and route graphic) and slide 3 (route forecast table) are edited by hand.
Edit them in the downloaded deck, or replace `assets/pegasus_template.pptx` with the edited deck
(keep the linked pictures) so the hourly builds carry them.

## Running

- Run by hand: **Actions → Update Pegasus graphics → Run workflow**
- Preview one product: **Actions → Product preview**, target `waves:build` or `gfs_maps:build`
  (results land on the `exp-out` branch)
- Locally: `pip install -r requirements.txt && python build.py site`
