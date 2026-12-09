# Trace a literature map from seed papers

## Set the scope

Write a research question specific enough to screen an article against. Record seed titles, versions, sources, search cutoff, available full texts, and citation indexes. Keep author statements, user notes, and your inferences distinct. Resolve name collisions by checking titles, authors, and stable identifiers. Record which claims come only from an unverified draft or summary. Treat the taxonomy in a reading list as a hypothesis.

The question determines which edges to follow. For example, eviction belongs in a broad survey of ways to reduce KV-cache occupancy. In a review of how to restore KV precision, it may serve as a comparison for irreversible operations.

## Process each paper

1. Read the introduction for the research question and the setting in which prior work fails. Describe what fails, when, and with what consequence. Identify whether the question comes from the authors or your synthesis.
2. Follow a concrete object through the method. Record signals, when decisions are made, the unit of intervention, the action, its reversibility, and costs. Read the experiments, ablations, and limitations for evidence and conditions. Leave untested benefits as hypotheses.
3. Check related work, motivation, reused methods, and baselines. Open relevant primary sources and queue them or record why they are outside scope. Use a canonical ID for different publications of the same work and retain which version you used. If a paper recurs, keep its new relation to the citing paper.
4. Screen forward citations and search for new mechanism names, aliases, and sparse areas of the taxonomy. Record the index, query, date, pages screened, and differences between an empty result and an inaccessible index. If only an abstract or snippet is available, try the authors' page, an open version, or a provided attachment and record the evidence level.
5. Persist the queue, screening outcomes, and discovery trail so that a later pass can resume from any pending item.

## Keep the evidence

| Record | Content |
| --- | --- |
| Paper card | Canonical ID, title, aliases, version, primary source, date precision, question, motivation, mechanism, evidence, and limits. Cite a section, page, figure, table, or stable anchor for key details. |
| Relationship | Source and target ID, direction, relationship type, who makes the claim, source location, and a short explanation. Distinguish citation, baseline, reuse, a response to a limitation, and a comparison made in this review. |
| Candidate queue | How each candidate was found, status, reason, canonical ID for duplicates, and alternate sources tried for blocked items. |
| Search record | Source or index, query, date, hits and pages screened, new IDs, and gaps. |

## Compare mechanisms

Start with two easily confused methods. Give them the same input and budget and explain when they would act differently. Cite the original sources, use the distinction to define the category, then test it against other papers. State each category's inclusion rule, closest alternative, and two works that illustrate the boundary. Flag categories with only one supported instance and revise earlier labels if new evidence changes the taxonomy.

For KV management, useful dimensions include the decision unit, observation, timing, action, and requirements for recovering discarded state. Choose one main classification for the timeline and retain secondary axes and unknowns in the comparison table.

## Review coverage and deliver

At the end of each pass, reconcile the queue with the evidence and search records. Treat duplicates and off-topic citations as reasons to stop those branches. Continue through relevant unresolved candidates until the requested scope is covered or a source gap blocks progress. Counts, citation depth, and the space available in a figure are insufficient stopping criteria.

Report closure only against the defined scope, sources, and cutoff. When full texts, pagination, or paper identity remain unresolved, mark coverage partial and record which conclusions they affect and how to resume.

Deliver the paper cards, edge table, classification rules and comparisons, queue, and coverage note. Generate the timeline and network from the same paper IDs. Use English labels unless the user requests another language. Explain edge direction and type. For large graphs, use panels or a readable overview alongside the full network. For a selected display, state the selection rule and counts and make the complete data accessible.

## Example of following a lead

[PM-KVQ](https://arxiv.org/html/2505.18610v1) lists KIVI, MiKV, and RotateKV in its comparisons. If a seed list already includes KIVI, add the new comparison relation to its existing card. Open RotateKV if it is in scope. [KIVI](https://arxiv.org/html/2402.02750v2) discusses H2O, Scissorhands, and StreamingLLM. Follow these as a separate branch if retention and eviction are in scope. The discussion of combining eviction and quantization supports a mechanism comparison.
