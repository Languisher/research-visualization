# Upstream drawing reference

The timeline layout and drawing primitives adapt `nssmd/awesome-robot-use-agents` at revision `14c547a5968c7c13f0136e6ac57223ca776cb590`. At that revision the README declares CC0 1.0 and identifies material from kairunwen's earlier repository as MIT. This skill adapts the figure code. The upstream robotics dataset, screenshots, and font files are separate from this package. [Upstream notice](https://github.com/nssmd/awesome-robot-use-agents/blob/14c547a5968c7c13f0136e6ac57223ca776cb590/README.md#license)

- **Canvas.** `Fig` encapsulates primitives, labels, lines, and arrows. `tw` measures font advance widths using the same metrics used to emit glyph paths. Each category uses one hue with a pale background (`wash`), text color (`ink`), and emphasis color (`solid`). Pass real background colors to contrast checks. [Upstream figkit.py](https://github.com/nssmd/awesome-robot-use-agents/blob/14c547a5968c7c13f0136e6ac57223ca776cb590/scripts/figkit.py)
- **Label placement.** The upstream layout tries chronological, reverse, and 300 seeded shuffled orders to avoid collisions between labels and vertical connectors. It minimizes track height first, then total label distance from the rail. The adapted layout groups same-day events and can expand the final calendar year. [Upstream layout](https://github.com/nssmd/awesome-robot-use-agents/blob/14c547a5968c7c13f0136e6ac57223ca776cb590/scripts/make_figures.py#L513-L649)
- **Export checks.** Upstream rasterizes SVG via Chromium, writes a path SVG, and reports pixel differences between the exports. The local renderer rasterizes the same path SVG via PyMuPDF. For an upstream pixel comparison, use the original Chromium procedure. [Upstream renderer](https://github.com/nssmd/awesome-robot-use-agents/blob/14c547a5968c7c13f0136e6ac57223ca776cb590/scripts/figkit.py#L425)
- **Data boundaries.** Upstream keeps selected works, complete corpus counts, and benchmark data in separate inputs. Preserve these distinctions when adapting a figure and document each count's population. [Upstream data entry point](https://github.com/nssmd/awesome-robot-use-agents/blob/14c547a5968c7c13f0136e6ac57223ca776cb590/scripts/make_figures.py#L56-L73)

Use `fig_taxonomy` for hierarchical classifications, `fig_loop` for data and feedback flows, `fig_rua_grid` for two-axis matrices, and `fig_leaderboard` for paired metric comparisons under one evaluation protocol. [Upstream drawing functions](https://github.com/nssmd/awesome-robot-use-agents/blob/14c547a5968c7c13f0136e6ac57223ca776cb590/scripts/make_figures.py)

| Upstream function | Structure to reuse |
| --- | --- |
| `fig_taxonomy` | Classification criteria, category definitions, and representative works |
| `fig_loop` | Components, forward data flow, and feedback |
| `fig_rua_grid` | Two independent classification axes |
| `fig_heatmap`, `fig_benchmarks`, `fig_timeline` | Counts with explicit populations, marginal totals, and date bins |
| `fig_leaderboard` | Matched metric pairs under one evaluation protocol |
| `fig_banner`, `fig_repos`, `fig_weights` | Dated snapshots, ranked project lists, and asset inventories |
