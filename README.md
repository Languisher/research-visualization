# Research Visualization

A skill for turning a seed paper or a reading list into a literature map you can check. Follow citations in both directions, compare what each method actually changes, and keep a source link behind every paper in the timeline.

Use it when you want to understand how a research area developed, find the papers behind a claim, or turn an existing set of references into a figure. The workflow produces paper cards, typed citation links, a coverage note, and figures you can regenerate from structured data.

## Install

In Codex, run:

```text
$skill-installer install https://github.com/Languisher/research-visualization/tree/main/skills/research-visualization
```

Restart Codex after installing. For another Agent Skills client, copy the [skill folder](skills/research-visualization/) into that client's skills directory.

## Use it

```text
$research-visualization Start with DPMA: Learning to Compress Mixture-of-Experts Models.
Map how methods remove, merge, or replace experts. Follow the relevant citations,
record where each result comes from, and export a clickable timeline and reading map.
```

If you already have the data, ask the skill to plot your list. The [JSON renderer](skills/research-visualization/README.md) exports SVG and PNG for timelines, taxonomies, and count heatmaps. The [grouped timeline example](skills/research-visualization/examples/survey-timeline-grouped.json) shows how to give parent categories and leaf rails their own labels in the figure.

## Examples

**MoE expert compression over time.** This literature review tracks 185 papers across 18 research tracks, with 2026 expanded by month. It records coverage through December 8, 2026. Individual papers link to their sources in the SVG.

[![Multi-track MoE expert compression timeline](docs/examples/timeline.png)](docs/examples/timeline.svg)

**Reading outward from DPMA.** This map shows 19 selected papers. Arrows point from the citing paper to the cited work. Baseline comparisons in DPMA are marked in rose.

[![Selected citation paths through MoE expert compression research](docs/examples/reading-paths.png)](docs/examples/reading-paths.svg)

To follow source links in either figure, download and open the SVG in a browser.

## Credits

The timeline layout and drawing primitives adapt [Awesome Robot-Use Agents](https://github.com/nssmd/awesome-robot-use-agents). The [upstream notes](skills/research-visualization/references/upstream.md) record the source revision and its CC0 1.0 notice.
