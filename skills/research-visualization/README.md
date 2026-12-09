# Render a figure from JSON

Run these commands from the skill folder. Install Python 3.10+ and Fontconfig (`brew install fontconfig` on macOS, or `apt install fontconfig fonts-texgyre fonts-noto-cjk` on Debian or Ubuntu). The renderer prefers TeX Gyre Termes for Latin labels and uses Fontconfig to find fallback fonts for other characters.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/render.py examples/timeline.json figures
.venv/bin/python scripts/render.py examples/survey-timeline.json figures
.venv/bin/python scripts/render.py examples/survey-timeline-grouped.json figures
.venv/bin/python scripts/render.py examples/taxonomy.json figures
.venv/bin/python scripts/render.py examples/taxonomy-tree.json figures
.venv/bin/python scripts/render.py examples/heatmap.json figures
```

Each command writes an SVG with outlined text and a 2× PNG. Files use the input's stem. Edit the JSON to change labels and rebuild the figure. Matching fonts and dependencies are needed for identical output across machines.

| Figure | Input |
| --- | --- |
| Standard timeline | Provide strictly increasing ISO dates and labels in `ticks`. Each interval takes equal width. Lanes have `name`, optional `hue`, and dated `events` with a `label`. |
| Survey timeline | Set `type` to `survey-timeline` and specify `expanded_year`. Supply `hue` for each lane and optionally `icon`. Events can have `source` for the label's URL and `code_url` for a filled label. Set `kind: benchmark` on a lane for diamond markers. |
| Grouped survey timeline | Replace the top-level `lanes` with `groups`. Each group has a `name` and a list of leaf `lanes`. Use the same lane and event fields as in a flat survey timeline. |
| Taxonomy | Give each group a `name` and an optional `hue`. Use `children` for subgroups and `items` for strings in a leaf group. |
| Heatmap | Provide `columns` and `rows`. Each row has a `name` and a list of `values` of the same length as the columns. Use nonnegative integers for counts and `null` for unknown values. |

All figures take `type`, `title`, and optional `subtitle` and `width`. The default width is 500 design units (900 CSS pixels). Supported hues include blue, purple, teal, orange, pink, green, and slate. Preserve source metadata in the JSON. The survey timeline uses event sources directly and other modes ignore extra fields. Labels in scripts that need contextual shaping or bidirectional layout require a shaping-aware renderer.

To verify a grouped timeline, trace a paper label along its rail to the leaf and its parent. In the SVG, select the label to open its `source`.
