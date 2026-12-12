---
name: research-visualization
description: Trace research from seed papers through citations and mechanism comparisons, then build source-linked literature maps, multi-track timelines, taxonomies, and count heatmaps. Also use to render a figure from a supplied reading list, structured data, or meeting materials.
---

## Choose the workflow

For a supplied dataset or meeting materials, go to the figure guide below. For literature research, use the [recursive reading checklist](references/recursive-reading.md) and [review database](references/review-workflow.md). Run `scripts/review.py` with a separate SQLite database for each research question. Resume with `status` and `next`. Keep source inputs and prior releases. Use English labels for research figures unless the user requests another language.

1. Record the question, system boundary, cutoff, seed identity, and version. Search independent indexes, mechanism synonyms, and adjacent branches. Use `bridge` to import discovery paths from related reviews. Register every plausible candidate. Use titles, abstracts, keywords, and ranking scores to order reading.
2. Open the source and import the body with `document`. Use `read` for a versioned text window. Read the methods, research question, motivation, observations, related work, experiments, and counterexamples. Attribute any claims from notes to their original source. Leave insufficient evidence as pending. Record failed retrieval attempts as blocked. Propose exclusions only with body evidence and wait for explicit user approval.
3. Follow the [systems taxonomy guide](references/systems-taxonomy.md). Define the research question and unit of classification. Give siblings a common axis, each leaf a testable criterion, and each adjacent pair a boundary. A paper can have several mechanisms. Distinguish the primary contribution, secondary actions, adopted configurations, and baselines. For compression, identify the object being reconstructed before assigning a recovery class. Update the tree and revisit affected decisions when new evidence changes a criterion.
4. For each included or boundary work, review the introduction, methods, related work, baselines, appendix, complete bibliography, and each forward citation source. Register new candidates, preserve every path, and repeat. Keep pagination cursors, unresolved identities, and evidence for the last page. Review versions, withdrawals, isolated nodes, and cross-branch citations.
5. Export cards, mechanism and relation tables, a searchable explorer, and hierarchical figures from the same snapshot with `export`. Verify with `check`, then inspect visible labels, source links, category paths, and experiment denominators. Compare measurements under matching conditions. Search for counterexamples before claiming a gap. Distinguish unsearched, pending, incompatible, and not found within a specified search.
6. Report closure within the stated scope only after all tasks and decisions are resolved and `export --require-closed` succeeds. Report pending, proposed, blocked, stale, and incomplete index results with their impact and next steps.

## Choose a figure

| Reader's question | Figure |
| --- | --- |
| When did each line of work develop? | Multi-track timeline. Use one classification rule per track. Show the expanded period through year and month ticks. |
| What approaches or options are available? | Taxonomy. Use `children` for subcategories and `items` for examples at the leaves. Record secondary categories in the comparison table. |
| Which combinations are common, rare, or unknown? | Count heatmap. Define the population and counting rule. Distinguish zero from missing data. |
| How does a decision trigger an action and subsequent feedback? | Loop diagram. Label what crosses each connection and show where it is consumed. |
| How do approaches differ on two axes or under one evaluation protocol? | Paradigm matrix or paired metric chart. Use the local Fig primitives and the relevant [upstream example](references/upstream.md). |

## Render and verify

Start from a fictional input in [examples](examples/). The [rendering guide](README.md) describes the input and command. Locate scripts relative to this skill and write figures to the task's output directory.

Keep the timeline canvas free of explanatory fine print, including in custom layouts and paginated output. Omit subtitles, page numbers, the summary under the monthly histogram, and explanatory text below the axis. Keep the title, legend, category and paper labels, counts, and year and month ticks. Put scope, review status, and counting rules in the accompanying notes.

For a literature timeline, set `type: survey-timeline` and optionally an integer `expanded_year`. Use `axis: equal` to give the historical and expanded panels equal width. Use `groups` to give each parent its own heading and each leaf an indented date rail. Keep the four English legend items in order: code released, no code link, work, benchmark. A `code_url` fills the label. A lane with `kind: benchmark` uses diamond markers. The event's `source` makes its SVG label clickable.

Keep same-day events on the same anchor. For crowded tracks, shorten verified labels, widen the canvas, or split the track. Preserve source date precision. Put year-only work in its own row and count it separately from monthly totals.

Deliver SVG, PNG, and the inputs that regenerate them. Include scripts for custom layouts. Inspect the exported figure at its intended size. Trace representative labels to both category levels and to their sources. Check the counts against the input. Follow the [upstream rendering notes](references/upstream.md) when comparing against upstream screenshots.
