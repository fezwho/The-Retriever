# Decision log

Append new entries at the top of the relevant section: decision, alternatives, evidence, limits. Numbers below come from the planning phase and should be re-verified before they go in the README.

## Domain and models
- **Codebase context engine** chosen over contract review, a research-paper workspace, SEC filings and a MedGemma health assistant. It has free objective labels (git history), a strong React showcase, and real security problems. MedGemma was dropped for license, runtime and medical-validation risk.
- **Docling dropped** for this domain: repos hold Markdown and code, not PDFs, and it adds heavy dependencies and ingest time.
- **Hosted free LLMs through a self-built gateway** (Groq, Gemini, OpenRouter) instead of local Ollama: local generation on a 16 GB CPU machine took 15 to 30 s per answer. Caveat: free limits change often, so evals pin provider and model, and CI never calls them. Private repos stay on the local provider.

## Retrieval (v1 evidence, PDF corpus of 9 papers, n about 30, noisy)
- Hybrid (dense + BM25 with RRF) raised rank-1 hits from 22/30 to 26/30 over dense alone, but only once the corpus grew. On the small corpus the eval was saturated and could not separate the modes.
- The cross-encoder reranker did not improve ordering (26/30 vs 26/30). It was kept as a relevance gate: noise topped out at -10.5, the lowest correct chunk was -1.63, gate set at -6.5. In-domain unanswerable questions scored up to +2.56, so a score gate cannot catch them. The prompt and answer checks must.
- A fixed dense cosine threshold stopped working when the corpus changed (off-topic top score rose from 0.52 to 0.61). Gates need an automated check (`gate_check.py`).
- Top-k 3 vs 5: prompt tokens 1167 to 778 (-33%), median latency -29% on the 4B local model, strict recall@3 equal to recall@5 (0.97). Across the golden set the context shrank 33.7%.
- Three label errors were found in the golden set (wrong page, a mislabeled unanswerable question, a wrong answer string). Validators now check labels against the indexed text. Lesson: never compare runs across a label change.

## Generation and agents (v1 evidence)
- At temperature 0 with a fixed seed, runs are identical, so differences mean something. Sampling noise had been moving scores by 1 to 2 questions.
- 2B vs 4B local models tied on correctness (15/17). 4B gave exact-template refusals 9/9 vs 6/9 and no mixed answer-plus-refusal replies, at about +9 s per answer. Wrong answers on arithmetic and entity confusion happened with the right passage in the prompt, so they are generation failures, not retrieval failures.
- A hand-written tool-calling agent on the 4B model was worse than the single-shot pipeline: correct 15/17 to 13/17, clean refusals 9/9 to 4/9, 6 mixed replies, latency 37 s to 54 s. Dropped as default. Revisit with a stronger hosted model as a measured bake-off (Phase 7).

## React explorer
- **The browser shows a draft as a draft.** Streamed text is grey and labelled unchecked until `done` arrives. A refusal, an error or a cut connection replaces it, so unverified text never stays on screen as an answer.
- **Gold means evidence, nothing else** (citation chips and the lines they point to). That is why the editor's gold bracket coloring is off.
- **The open file and lines live in the address**, so a citation can be shared and Back works. Conversations live in memory only and are lost on reload.
- **Model output is untrusted**: react-markdown renders no HTML, and links and images written by the model are dropped, since an image address can leak data.
- **The file viewer opens only paths recorded by the index** and redacts them again, so a request cannot reach `.env`, `.git` or a parent folder.
- **Monaco is loaded only on the workspace page** (858 kB gzipped, the home page needs 99 kB). Alternative: CodeMirror or static highlighting, both much smaller, without the same built-in sticky scope, folding and find. Not measured on a slow phone.
- **No shadcn/ui**, although the roadmap listed it: native `dialog`, `select` and `details` covered what was needed.
- **Unit tests use Node's own runner**, so no test framework is added. Licenses: monaco-editor, @xyflow/react, TanStack Query and Virtual, zustand, react-router, react-markdown, tailwindcss are MIT, lucide-react ISC, Geist fonts OFL-1.1.

## Import graph
- **Computed on request from the clone and cached per index**, not stored: httpx takes 0.1 s (60 files, 122 edges). A table would need a migration and a re-index for every parser fix. Not measured on a repo with thousands of files.
- **An import that could mean two files gives no edge.** Limits: `from httpx import Client` points at `httpx/__init__.py`, not at the file defining `Client`. JavaScript aliases (`@/x`) and workspace package names are not resolved, and dynamic imports only when the path is a literal.
- **Overview layout: files that use others on the left, files others rely on to the right.** Ordering by import depth was tried first and failed: httpx files import each other in circles, which stretched it into one line. The overview draws the 80 most connected files at most.

## Impact view
- **Search only, no language model**: about 0.3 s, free, and the text of an issue never leaves the machine.
- **Files are ranked by their best chunk in hybrid search.** Rule set beforehand: switch only for a net gain of 10 of 120 queries at hit@3. Source files only, httpx commits: hybrid best chunk 106, hybrid with summed ranks 104, dense best 103, dense summed 101. Moving files named in the text to the top changed hit@3 by 0 (hit@1 73 to 75), so they are labelled instead of promoted. `run_code_eval.py` now reports this ranking as `impact` (run `phase-3`: hit@1 75, hit@3 106). Its hybrid row moved by 1 to 2 queries against the first baseline although the content is the same, so differences that small are index noise.
- Limits of those numbers: the labels contain only source files, the queries are commit messages rather than issues, and it is one repo. They must not be quoted as accuracy on real issues.
- **Tests, docs and config are listed apart**, since a changelog matches almost any issue text.
- **Reviewer marks are stored with the text and the commit**, so they can become a real eval set later.

## Smoke test
- **Playwright answers the API calls itself**, so it needs no database, model or network. It proves the interface, not the backend, which has its own tests. Locally it uses the installed Edge, in CI it needs `npx playwright install chromium`. License Apache-2.0.

## Ask endpoint
- **Citations are verified by code, not by a model.** An answer is replaced by a refusal when it has no citation, cites a passage that does not exist, or quotes a code block that is not verbatim in a cited passage (indentation aside). Inline names found in no passage are only a warning, because models write harmless variants. Limit: this proves the source exists and the quote is real, not that the sentence describes it correctly. Only an answer eval can measure that.
- **Tokens stream as a draft** and `done` carries the verdict, because verification needs the full text. Alternative: hold the answer until it is checked, which gives up streaming.
- **Citation styles are normalized.** gpt-oss-120b cites as fullwidth brackets, so correct answers were refused as uncited until live testing showed it. Any new model needs a live check.
- **Relevance gate stays at -6.5 for code** (spot check, 25 questions on httpx): 12 answerable ones scored -0.74 or higher, 7 of 8 off-topic ones below -9, one at 0.77. 2 of 5 plausible but unanswerable ones scored below it. The prompt and the checks must catch the rest. Reranking 20 chunks takes about 2.4 s, the largest share of a 3 to 6 s answer. The reranker is trained on prose and prefers docs over code.

## Answer quality
- **No cutoff on the reranker's score (2026-12-31).** The old cutoff of -6.5 came from the v1 PDF corpus. On a small code fixture it rejected 5 of 12 answerable questions before the model saw anything. No other value works either: answerable questions score as low as -10.3, and questions about things httpx does not have range from -10.7 to +0.7. The order of the passages is good (the right one was in the first 4 for all 12), only the absolute score says nothing. Rule, written before the run: drop it if all 12 unanswerable questions are still refused and at least 20 of 30 answers stay correct. Result (run `ask-no-gate`, which also includes the chunking fix below): 12 of 12, and 21 of 30, which is a tie with 20. Cost: a question about something else now uses one model call.
- **Baseline on httpx** (`run_answer_eval.py`, run `ask-baseline`, groq `openai/gpt-oss-120b`, temperature 0): 20 of 30 answerable questions correct, 4 wrong or incomplete, 6 refused although the repo has the answer. All 12 questions about features httpx does not have were refused (7 by the relevance gate, 5 by the model). Nothing was tuned on this set first.
- **How it is graded:** by patterns for the required facts, plus a full read of the saved answers. Each label holds a quote that the runner checks against the source. The first automatic score was 19: one pattern demanded `default_encoding` where the answer said "default encoding", so the label was fixed and the saved answers scored again.
- **The misses:** 7 of 10 did not have the needed passage among the 6 shown to the model. Tests and docs often take those places. The other 3 were right answers thrown away by the quote check, because the model shortened the code it quoted or dropped a shell prompt.
- **One answer was plainly false with a valid citation** (which proxy pattern wins: it said the first registered, but patterns are sorted by how specific they are). This is the known limit of checking citations in code.
- **Rule, written before the run:** work on retrieval next if more misses lack the evidence passage than have it. 7 against 3, so retrieval is next.
- **Limits:** one repo, n=30 and 12, one run. The questions and labels were written by the assistant from the source and are not yet reviewed by the owner. They favour facts found in one place. The model is not fully repeatable: one question was refused in an aborted first run and answered correctly on the second, and the second counts here. `evidence_in_passages` (17 of 30) is a lower bound, because docs or tests can support the same fact. Trick questions name absent technology, which is easier than asking about a function that almost exists.

## Code retrieval
- **Finding the passage, measured on its own** (`run_find_eval.py`): is a passage that holds the answer among the 6 the model sees? `find-httpx-dev` (30) is for tuning, `find-httpx-test` (30, of which 10 are answered by docs and 5 by tests or contributor docs) and `find-zod` (30) are only for confirming. Labels are quotes, checked against the source before each run. Written by the assistant, not yet reviewed by the owner.
- **Reranking one passage at a time** takes 1.05 to 1.1 s instead of 2.6 s for 20 passages, with identical scores. A batch is padded to its longest text. Running several at once gave nothing more.
- **Other reranker, rejected:** `jina-reranker-v1-turbo-en` (Apache 2.0) found 20 of 30 on the tuning set against 21, and 23 against 25 when passages carry their file name. It is also slower.
- **Baseline on httpx (2026-12-31, commit e347fb5e93b9, n=120 commit subjects, file level).** Run `code-baseline`. One standard error is up to 4.6 points.

  | mode | hit@1 | hit@3 | hit@10 | MRR@10 |
  |---|---|---|---|---|
  | dense | 0.408 | 0.742 | 0.917 | 0.582 |
  | bm25 | 0.133 | 0.475 | 0.783 | 0.334 |
  | hybrid | 0.358 | 0.633 | 0.933 | 0.537 |
  | popular (ignores the query) | 0.317 | 0.567 | 0.850 | 0.483 |

  "popular" always returns the files that are most often the answer. httpx is concentrated: `_client.py` or `_models.py` is part of most answers. BM25 loses to it and hybrid is within noise of it, so raw hit rates on this repo say little without that line.
- **Error analysis.** `CHANGELOG.md` is the top BM25 hit for 68 of 120 queries, because it repeats the commit subjects. That is label leakage in the eval, not only a ranking fault. Counting source files only, hit@1 becomes dense 71, bm25 59, hybrid 76, popular 38 of 120.
  Limit: this must not be reported as a gain from a file-type prior. Labels contain source files only, so ignoring docs and tests wins partly by construction. A prior needs the hand-verified set, including questions whose right answer is a test or a doc.

## Code ingestion
- **Every line is indexed (2026-12-31).** The chunker kept only definitions and what came before the first one. Constants, top-level calls and class docstrings after that were never searchable: 2.7% of the Python lines in httpx, but 27% of the TypeScript lines in zod, where most tests are top-level calls. What is left between definitions now becomes its own chunks, class headers keep their docstring and attributes, and a comment directly above a definition stays with it. Only closing brackets are left out, and a test checks this for every line. httpx went from 1,244 to 1,280 chunks. It did not change the search scores on httpx (21 of 30 and 23 of 30 before and after): it makes answers possible that were impossible, it does not rank them higher. `.mdx` files are now indexed too.
- **One text per core (2026-12-31).** Embedding 8 texts at once, each on one core with one shared model, instead of one padded batch over all cores: 22 s against 39 s on a sample of 80 real chunks, twice, with the same vectors (cosine 1.0). Full httpx runs in Docker: 5m33s, against 9m16s before (dense 312 s against 475 s), and 5m48s with 1,280 chunks. Both ran next to other work on the laptop. The worker used 1.8 GB. The 5-minute target is still missed by about half a minute.
- **Length-sorted batches, full run (2026-12-31).** httpx took 10m14s in total: clone 134 s, chunk 1.3 s, dense 474 s, sparse 1.3 s, upsert 2.8 s. Before: 22m40s and 24m57s. Limits: one run, on a laptop doing other light work, with a slow connection that explains the clone. The 5-minute target is not met.
- **Threads do not matter here.** On real batches, 8 threads averaged 7.8 s (n=4) vs 8.6 s for the default (n=2), within noise. This corrects the 1.4x below, which came from one artificial shape.
- **Incremental re-index by content hash.** Hashes of completely indexed files are kept in Postgres, dropped before any vector changes, and written in the same transaction as the ready status. Alternative: the hash in the Qdrant payload, rejected because a file's chunks are spread over many batches, so a crash could leave a partial file that looks complete. The hash covers the redacted text, the model and `INDEX_VERSION`, so changing any of them re-indexes. Line endings are normalized first: git on Windows checks out CRLF, so the first re-index inside Docker embedded the whole repo again. Limits: a crash loses the progress of that run, and the repo is not searchable while it re-indexes.
- **Where ingest time goes (measured 2026-12-31, httpx, 1244 chunks, 4-core laptop CPU).** Dense embedding is about 99%: chunking 0.3 s, sparse 0.3 s, Qdrant upsert 1.0 s, dense about 17 min extrapolated. Main cause: batches are formed in file order and padded to their longest chunk, so the model processes 535,612 tokens for 231,512 real ones, and wide batches also cost more per token (908 tokens/s at 16x64, 483 at 16x512). Extrapolated from real batches: file order 16.7 min (4 of 78 batches), globally sorted by length 7.5 min (8 of 78). Vectors are unchanged (cosine above 0.99999). Using 8 threads instead of the default was about 1.4x faster on one shape (3 runs each).
  Limits: these are samples from throwaway scripts, not full runs. The two real ingests took 22m40s and 24m57s, so the sample underestimates a long run (heat or other load, not separated). CPU speed drifted about 25% between runs. Clone time was not measured. Each ingest now stores `stats.timings` and `stats.commit`, so the full-run numbers will come from there.
- Chunk by symbol with tree-sitter (whole functions and methods, big classes split per method, a header chunk, an imports preamble, oversized bodies windowed). Fixed windows cut definitions and lose names and exact line ranges. Downside: tiny preamble chunks add some index noise.
- Secrets are redacted before chunking, preserving line counts so citations stay correct. The scanner is small (common formats plus entropy-checked assignments); a bake-off against gitleaks is a possible later experiment.
- Untrusted repo handling: allowlisted GitHub URL pattern, argument-list git clone with a timeout and size cap, symlink, binary, lockfile and key-file skips, file count and size caps.
- Identifier splitting before BM25 so "async client" can match `AsyncClient`.

## Platform
- **One active ingest per repo.** Registering a repo that is already queued or indexing returns the current job instead of adding another, because two ingests would share one clone folder. The repo row is locked while deciding, so simultaneous requests take turns (tested with 8 at once). Alternative: a partial unique index on active jobs, which would need the repo id as a real column on `jobs`. Limit: a commit pushed during an ingest needs a new request after it ends.
- **Dead last attempts are closed by the next claim**, which marks the job and its repo failed (alternative: a separate janitor process). Limit: it only happens while some worker is running.
- **Renewed job lease with an ownership check** replaces the fixed 10-minute reclaim, which was shorter than a 22-minute ingest. A worker holds a job for 120 s and renews every 30 s. Every write names its attempt number (a fencing token), so a worker that lost its job is cancelled and cannot overwrite the new owner. Alternatives: a longer timeout (slow recovery, and still a guess), or holding the row lock during the job (a transaction open for 20 minutes, which blocks vacuum). Evidence: removing either the renewal or the ownership check fails 2 of the 5 lease tests; with two real processes and a 4 s lease, the second worker took over 5.1 s after the first was killed (n=1). Limits: the check protects the job row, not Qdrant, so a worker cut off from Postgres for over 120 s can still write vectors until it reconnects. Delivery stays at-least-once.
- **127.0.0.1 instead of localhost** for Postgres. On Windows `localhost` tries IPv6 first while the container listens only on IPv4: a new connection took 2050 to 2073 ms vs 9 to 11 ms (n=5 each). The 14 API tests went from 33 s to 2.4 s. Limit: an old `backend/.env` that sets `localhost` keeps the penalty.
- **Compose layout**: one image for API and worker, a one-shot `migrate` service that both wait for (alternative: migrate on API startup, which races once there are replicas), a shared volume for model weights (alternative: bake about 600 MB into the image). Limit: the first start needs a download.
- **Worker healthcheck is a heartbeat file** written by a separate asyncio task (alternative: an HTTP port in the worker). It proves the event loop is alive, not that a job is making progress.
- **Ports bind to 127.0.0.1** until auth exists (Phase 4). Qdrant was previously reachable from the local network.
- **Docker build context is an allowlist**, so `.env`, data and evals cannot reach the image by accident.
- **ruff** (MIT) for lint and format, **pre-commit** (MIT) to run it. v1 files are excluded, not cleaned, because they get deleted. Limit: `requirements.txt` is a hand-maintained pin list without hashes.
- **Postgres job queue** with `FOR UPDATE SKIP LOCKED`: no extra service, enqueue in the same transaction as the data, at-least-once delivery. Verified with two workers: every job claimed once, a failing job retried 3 times. Limits: polling latency, no retry backoff yet.
- **Tenant-safe vector access**: all Qdrant calls go through `RepoIndex`, which cannot be built without a repo_id, plus a test that fails if any other module calls `query_points`, plus a two-repo leakage test.
- Qdrant native sparse vectors with server-side RRF replace the in-memory BM25 index, which broke with more than one replica.
