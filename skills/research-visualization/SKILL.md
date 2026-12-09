---
name: research-visualization
description: Trace research from seed papers through citations and mechanism comparisons, then build source-linked literature maps, multi-track timelines, taxonomies, and count heatmaps. Also use to render a figure from a supplied reading list, structured data, or meeting materials.
---

## Establish the scope

Identify the research question and the deliverables. When the request is to trace a field, check coverage, refine a taxonomy, or follow a seed paper, use the [recursive reading workflow](references/recursive-reading.md). Start from the provided papers, notes, or figures. If given a topic alone, find primary papers via mechanism names and synonyms, selecting seeds from distinct approaches. Keep paper cards, evidence for links, and screening decisions before drawing from that same dataset.

**Require body evidence for relevance decisions.** Locate the relevant method, implementation, experiment, or appendix before including, excluding, or classifying a candidate. Use titles, keywords, abstracts, snippets, index tags, and surveys for discovery and prioritization. Keep candidates with missing evidence in the queue.

For systems papers, follow the [mechanism taxonomy guide](references/systems-taxonomy.md). Record the reference system, runtime stage, and resource boundary. Define one split per parent and an inclusion rule for every leaf. For compression, use the stated recovery contract to distinguish lossless and lossy actions.

If the user limits the request to a supplied collection, visualize that collection and label its scope. For meeting figures, use the named agenda, notes, or materials. Preserve the precision of source dates.

## Choose a figure

| Reader's question | Figure |
| --- | --- |
| When did each line of work develop? | Multi-track timeline. Use one classification rule per track. State any change in time scale. |
| What approaches or options are available? | Taxonomy. Use `children` for subcategories and `items` for representative works at the leaves. Record secondary categories in the comparison table. |
| Which combinations are common, rare, or unknown? | Count heatmap. State the population and counting rule. Distinguish zero from missing data. |
| How does a decision trigger an action and subsequent feedback? | Loop diagram. Label what is passed along each connection and show where it is consumed. |
| How do approaches differ on two axes or under one evaluation protocol? | Paradigm matrix or paired metric chart. Use the local Fig primitives and the relevant [upstream example](references/upstream.md) to implement the layout. |

## Render and verify

Use the [timeline](examples/timeline.json), [grouped survey timeline](examples/survey-timeline-grouped.json), [taxonomy](examples/taxonomy.json), [nested taxonomy](examples/taxonomy-tree.json), or [heatmap](examples/heatmap.json) example as an input template. Those datasets are fictional. The [rendering guide](README.md) describes the input and command. Locate scripts relative to this skill and write figures to the task's output directory.

For a literature timeline with the upstream visual style, set `type: survey-timeline` and an integer `expanded_year` with no custom ticks. Each track has a hue and can have an icon. Historical years and the expanded calendar year each take half the date axis. Put a source URL in each event to link its SVG label. A supplied `code_url` gives a filled label, and an empty label style means no code link was recorded. A track with `kind: benchmark` uses diamond markers. The bottom histogram counts the plotted records.

When a taxonomy has parent categories and leaves, derive `survey-timeline.groups` from that tree. Give each parent a heading and each leaf an indented date rail. Place each paper in its leaf. Inspect the exported figure and trace at least two paper labels along their rails to both category levels.

Keep same-day events on the same anchor and nearby dates distinct. For crowded tracks, shorten verified labels, widen the canvas, or split the track. Mark records whose precision is only a month or year and explain their placement.

Deliver SVG, PNG, and the inputs that regenerate them. Include scripts for custom layouts. Inspect the result at its intended display size, check representative source links, and reconcile counts with the underlying records. Label selected subsets as such. Follow the [upstream rendering notes](references/upstream.md) if pixel comparisons against upstream output are required.
