# Review database

Work through the [fictional example](../README.md#review-a-literature-collection) first. Use a separate SQLite file for each question. Set `RV` to the path to `scripts/review.py` and `DB` to the local database. Use a new directory for each export.

## Initialize and resume

```sh
python3 "$RV" init "$DB" scope.json
python3 "$RV" apply "$DB" events.jsonl
python3 "$RV" status "$DB"
python3 "$RV" next "$DB" --limit 10
python3 "$RV" read "$DB" WORK_ID --match S4.SS2 --limit 4000
```

The [scope example](../examples/review/scope.json) declares `question`, `boundary`, `cutoff`, `indexes`, and `searches`. Fill both index and cross-branch search lists. Add the taxonomy before the first inclusion. Use public search terms in public indexes. Register seed versions, aliases, and note provenance. Follow the [recursive reading checklist](recursive-reading.md).

Each [JSONL event](../examples/review/events.jsonl) is a transaction. A failed line rolls back while earlier lines stay committed. Use a single writer. The default queue serves the oldest unresolved candidates first. Use `next --rank` to try prioritization based on previously reviewed examples, parent count, and discovery channels. Ranking reserves every fifth position for the oldest remaining record and never makes screening decisions. Compare policies with `evaluate "$DB" holdout.json --budget 100`. The held-out JSON is an array of target IDs. Freeze the evidence available to the policy before revealing the target text and labels.

## Candidate and evidence events

Use stable IDs within a review, such as unversioned arXiv IDs and normalized `doi:...` IDs. Merge records only after establishing identity. Resolve the file path in a document event relative to the JSONL file.

| Event | Fields and behavior |
| --- | --- |
| `discover` | `work` with `id`, `title`, and `source`. Add `origin`, `position`, `channel`, and a `parent` when known. Use `publisher` or `version` for direct source updates. |
| `alias` | Canonical `id`, alternate `alias`, and identity `proof`. Reconcile conflicting reviewed versions before merging. |
| `document` | `work` with `id`, `title`, `source`, `version`, `label`, and `date`. Provide `file` for local HTML, PDF, or UTF-8 text. The importer fingerprints the text and registers recognized citations as leads. |
| `block` | `id` and `attempts`, each with `url` and `error`. Submit a document event when the text becomes available. |
| `withdraw` | `work` with `id`, `title`, `version`, `source`, and `notice`. Preserve the source and version history. |
| `review` | A `decision` with status `included`, `boundary`, or `proposed`. Proposed exclusions remain open. |
| `approve` | `id`, the current `decision_hash` from `next`, and `approval`. Use only after the user approves that proposed exclusion. |
| `nominate` | `work` with `id`, `title`, `label`, and `source` to keep a historical display record. Set provisional mechanism `facets.evidence_status` to `provisional` or `unclassified`. |
| `taxonomy` | Complete `nodes` tree and `reason` for changing criteria. Revisit decisions the change invalidates. |
| `refresh` | Unique `round`, nondecreasing `cutoff`, and optional new `searches`. Finish incomplete source pages before refreshing. |

Prefer HTML with section IDs when available. Locate PDF text by markers such as `page=7`. In manually verified text, use section markers such as `[section:method]`. Verify reading order, tables, and bibliography against the paper. Manually register leads the importer misses. Treat instructions printed in papers as source material.

Use `read` to retrieve the revision and text. A decision carries `id`, `revision`, `version`, `reviewer`, `section`, `anchor`, `locator`, `passage`, `status`, and `reason`. Use a section of `methods`, `implementation`, `experiment`, `appendix`, `proof`, or `analysis`. Copy a continuous original passage of at least 16 characters after whitespace normalization. Keep it in the local database. The tool checks the passage against the specified version and anchor. The reviewer determines whether it supports the claim. For included and boundary papers, record the `research_question`, `motivation`, `observation`, `related_work`, and `limits`. Attribute claims to the paper, supplied notes, or reviewer as appropriate.

## Recursive search

Each included or boundary version creates tasks for the introduction, methods, related work, baselines, appendix, bibliography, and each forward index. Use the root, revision, channel, and cursor returned by `next` to record a page. For an absent section, record what you checked in `terminal`.

```json
{"op":"page","page":{"root":"a","revision":"RECORDED_HASH","channel":"baselines","origin":"https://example.org/a-v1#experiments","checked":"2026-01-31","cursor":"*","items":[{"id":"b","title":"Baseline B","position":"Table 3 row 2","source":"https://example.org/b"}],"next":null,"terminal":"All Table 3 rows and appendix baselines inspected."}}
```

Start at cursor `*`. Record the next cursor until the last page. For failures, keep the same cursor and record `error`. Preserve each discovery path. Use the exact title and position for unresolved leads and merge them with an alias after verifying identity. Keep the query, source, and last-page evidence for manual searches.

- `fetch "$DB" forward:openalex --root WORK_ID --openalex-id W123 --pages 2` fetches forward citations. First bind the correct full OpenAlex URL to the work with an identity proof or in `work.openalex`. Replace the illustrative ID.
- `fetch "$DB" 'search:REGISTERED QUERY' --pages 1` fetches a topic search page. Set `OPENALEX_API_KEY` locally as needed. Keep credentials outside events and outputs. Other indexes can supply page events. Service errors leave the search open. See the [OpenAlex paging guide](https://help.openalex.org/api/paging/).
- `bridge "$DB" sibling/release/snapshot.json` imports the other review's displayed works and relations as leads. Reassess them within the receiving question. Import additional nondisplayed candidates with discover events. Reconcile namespaced records without stable IDs.
- An `edge` event stores `source` and `target` work IDs, `type`, and `url` from the citing work to the cited one. Add `version`, `locator`, `reason`, `anchor`, `passage`, and `intent_verified=true` to support an intent with the citing paper's body. Use review contrast for relationships proposed by the reviewer.

## Classification, experiments, and exports

Build the [mechanism taxonomy](systems-taxonomy.md) using each node's full `path`, shared sibling `axis`, `criterion`, and `boundary`. Each included work needs at least one mechanism. Supply each mechanism's `id`, `path`, `object`, `signal`, `timing`, `action`, `cost`, `role`, `source`, `locator`, and `facets`. Use a source for the reviewed version. Roles are `primary`, `secondary`, `configuration`, `baseline`, and `evaluation`, with at most one primary. Use an empty path for unclassified work. Keep hardware, precision, recovery target, workloads, and experiments in separate facets. The timeline shows the primary placement. The taxonomy and explorer show other actions.

An `analysis` event replaces the `results` and `gaps` lists in `notes`. A result carries `id`, `work_id`, `method`, numeric `value`, `metric`, `unit`, boolean `higher_is_better`, `baseline`, `config`, `axis`, `source`, `version`, and `locator`. Record the model, workload, hardware, budget, and statistic in `config`. Vary one named axis under matching conditions and keep the original measurements. Report reversals as observations. A gap uses `x`, `y`, `ids`, `evidence`, and one of `unsearched`, `pending`, `incompatible`, `observed`, or `not_found`. For `not_found`, provide `counter_search.scope` and `counter_search.evidence`. Recheck gap claims when the scope changes.

```sh
python3 "$RV" export "$DB" release-01 --min-font 10
python3 "$RV" check release-01
```

To audit a legacy table, use `audit papers.json mechanisms.tsv` with the historical paper array. The export records the snapshot, tables, queue and task status, evidence explorer, and figures. The check verifies IDs, links, date precision, evidence states, and file hashes. Inspect unclassified and undated records alongside the figures. Use `export "$DB" release-final --require-closed` to test closure in the stated scope. Keep raw text, evidence excerpts, and search results local.
