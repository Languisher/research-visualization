# Research Visualization

A skill for turning a seed paper or a reading list into a literature map you can check. Follow citations in both directions, compare what each method actually changes, and keep a source link behind every paper in the timeline.

Use it when you want to understand how a research area developed, find the papers behind a claim, or turn an existing set of references into a figure. The workflow stores its reading queue and evidence locally so you can resume a review. It exports paper cards, citation links, coverage records, and figures you can regenerate from structured data.

## Install

In Codex, run:

```text
$skill-installer install https://github.com/Languisher/research-visualization/tree/main/skills/research-visualization
```

Restart Codex after installing. For another Agent Skills client, copy the [skill folder](skills/research-visualization/) into that client's skills directory. Install Python and the rendering dependencies using the [setup guide](skills/research-visualization/README.md).

## Use it

```text
$research-visualization Start with DPMA: Learning to Compress Mixture-of-Experts Models.
Map how methods remove, merge, or replace experts. Follow the relevant citations,
record where each result comes from, and export a clickable timeline and reading map.
```

If you already have the data, ask the skill to plot your list. The [JSON renderer](skills/research-visualization/README.md) exports SVG and PNG for timelines, taxonomies, and count heatmaps. The [grouped timeline example](skills/research-visualization/examples/survey-timeline-grouped.json) shows how to give parent categories and leaf rails their own labels in the figure.

## Examples

**MoE expert compression over time.** Seven papers from the review illustrate different ways to change stored weights or choose expert precision at runtime. The axis expands 2026 by month. Each paper label opens its source in the SVG.

[![Multi-track MoE expert compression timeline](docs/examples/timeline.png)](docs/examples/timeline.svg)

**Selected citations from DPMA.** Read across DPMA's row to find citations and baseline records. A cell can hold multiple pieces of evidence for the same pair. Open the [example explorer](docs/examples/index.html) locally to inspect each record.

[![Selected DPMA citation and baseline evidence](docs/examples/reading-paths.png)](docs/examples/reading-paths.svg)

Download the SVGs and open them in a browser to follow their links. The relation matrix opens the explorer from the same directory. To regenerate both examples, use the [timeline input](docs/examples/timeline.json), [relation input](docs/examples/reading-paths.json), and [example instructions](docs/examples/README.md).

## Credits

The timeline layout and drawing primitives adapt [Awesome Robot-Use Agents](https://github.com/nssmd/awesome-robot-use-agents). The [upstream notes](skills/research-visualization/references/upstream.md) record the source revision and its CC0 1.0 notice.
