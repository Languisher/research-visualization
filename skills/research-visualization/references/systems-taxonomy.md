# Build a taxonomy for systems papers

Encode each taxonomy and its evidence in the [review database](review-workflow.md#classification-experiments-and-exports).

## Define the boundary

State the research question, reference system, execution stage, and resources included in the comparison. Identify the reference object and its format, such as the original BF16 KV for the same model and sequence, or the INT4 codes entering a lossless codec. Account for work across devices and stages separately.

Classify a method or an independently evaluated mechanism. Use a stable paper ID to join the records. Choose an axis that answers the research question. Memory usage may call for a split between weights, state, and activations. Scheduling may call for a split by controlled resource, with fairness, throughput, and deadlines as comparison axes. State what your main axis distinguishes and which dimensions it leaves to the comparison table.

## Apply one criterion at each split

1. Give each parent one question. Children inherit the parent's conditions. Define the entry criterion for each leaf. Use two sourced methods to show where it differs from its nearest neighbor.
2. Follow the same state through the operation. Deletion frees capacity, migration changes residency, and skipping a read reduces I/O or compute for that step. They can all use the same importance score. Measure their effects separately. [KV cache optimization taxonomy, Appendix B](https://aclanthology.org/2026.findings-acl.1916.pdf#page=19)
3. Keep composable properties on separate axes. Record object, action, granularity, signal or budget, timing, representation, precision, residency, execution device, recovery, overhead, and evaluation conditions. PTQ is preparation, INT4 is a representation, and per-channel is granularity. Distinguish an unreported combination from one the backend cannot support. [Quantization survey, sections 2–4](https://arxiv.org/html/2103.13630v3)
4. Record each action in a hybrid method. Distinguish primary contributions, secondary mechanisms, adopted configurations, baselines, and evaluation roles. For joint optimization, identify the shared budget, control variables, and coupling. For sequential composition, map each action to its own leaf. A timeline may show one primary placement per paper while retaining secondary categories in the comparison table. Count unique IDs for paper counts and state the counting rule for mechanism counts.

## Classify compression by its recovery contract

Ask whether the new representation and the accounted side information can reconstruct the stated reference exactly. Account for recomputation and full backup copies separately. Migration can make original data accessible again. Lossless coding also requires a smaller representation. Assess each step of a multistage scheme separately. BF16 to INT4 is lossy, and a subsequent entropy codec can preserve the INT4 stream exactly. A wider decode type, similar task accuracy, and output within a tolerance are different kinds of evidence.

- **Lossless.** The stated input is exactly recoverable. Subdivide by the verified technique, such as reordering followed by coding or byte-stream entropy coding. For shared state, check whether all logical instances can be reconstructed and account for indexing.
- **Lossy.** The representation cannot reconstruct all of the stated input.
  - **Lower numerical precision for retained components.** State which components use fixed precision, which can vary, and whether outliers or recent or critical state keep a high-precision copy. For precision upgrades, identify where bit planes, residuals, or original copies come from and account for their cost.
  - **Fewer retained components or degrees of freedom.** Distinguish deletion, merging into a shared representative, and low-rank or shared-basis approximation. Record the precision of the retained components, their number, and whether original components can be recovered. Record reconstruction or retraining costs separately.
- **Pending evidence.** Keep methods with an unreported reference, recovery condition, or execution path pending until you can locate the relevant evidence.

## Design a fair comparison

Hold the model version, workload, execution stage, and hardware constant. Match the budget relevant to the question. For quantization versus deletion, match resident bytes including scales, indices, and copies. For migration versus skipping reads, hold total retained state constant and report link bytes and per-step reads. For model quality, state the error metric, task, and success criterion. Separate measured results, analytical estimates, and proposed experiments.

Deliver the indented tree, leaf criteria, and comparison table. Test each important boundary on a mixed method and an out-of-scope counterexample. Generate the taxonomy and timeline from the same classification. Keep gaps in evidence in the table.
