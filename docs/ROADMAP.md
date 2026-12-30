# Roadmap: The Retriever v2

Target: about 3 weeks of focused work. Each phase ends demoable, tested, tagged (`phase-N`) and defended (`/defend`). Order matters: the UI comes early so the owner has something presentable to show and can start applying while later phases land.

## Definition of done (LinkedIn ready)
- `docker compose up` runs the whole stack from a clean clone, with a documented fallback when no free LLM key is set.
- CI is green: lint, unit and integration tests, tenant-leakage tests, red-team tests, retrieval eval gate, frontend build and Playwright smoke test.
- README has an architecture diagram, an evaluation table, a limitations section, decision summaries, and a 2 to 3 minute demo video.
- Every number in the README is reproducible with a command in the repo.

## Decisions already made (do not relitigate without new evidence)
- Domain: codebase context engine. Contract review, MedGemma and Docling were considered and rejected (reasons in `docs/DECISIONS.md`).
- Generation uses free hosted LLMs through the self-built gateway. Embeddings and reranker stay local. Private repos use the local provider only.
- Postgres is the job queue (no extra broker). Qdrant holds vectors with native sparse BM25 and server-side fusion.
- Orchestration: plain Python for the main path. LangGraph only for the review workflow, with a measured bake-off against the plain pipeline.
- Observability: OpenTelemetry into Jaeger. Langfuse and Phoenix are out (heavy or not open source).
- Auth: Keycloak (OIDC with PKCE).

## Phase 0: Repo hygiene (half a day)
- `git status`, create branch `v2`, commit a checkpoint, verify tag `v1.0`.
- Delete `body.json`. Extend `.gitignore` (`*.pyc`, `.pytest_cache`, `.venv-spike`, `frontend/node_modules`, `data/`). Add `backend/.env.example` listing every setting without values.
- Fix `docker-compose.yml`: asyncpg URL, a `worker` service, healthchecks, Python version aligned with the Dockerfile.
- Add ruff and a pre-commit hook.
- Done when: clean `git status`, `docker compose up` brings up postgres, qdrant, backend, worker.

## Phase 1: Ingest speed and a real retrieval eval (2 to 3 days)
0. Done: job lease, so a long ingest is not claimed by a second worker (see `docs/DECISIONS.md`). Two related queue gaps remain, fix them with the incremental re-index:
   - Registering the same repo twice queues two ingest jobs, which two workers can run at the same time on the same clone folder.
   - A worker that dies on the third and last attempt leaves its job `running` and its repo `indexing` forever.
1. Instrument ingest: time clone, chunk, dense, sparse, upsert; store `stats.timings` and `stats.commit` on the repo row. Sort chunks by length before batching. The model download is not the main cause: a second httpx run with a warm cache took 24m57s vs 22m40s. Look at CPU-bound batching first, and tune ONNX threads. Target: httpx under 5 minutes.
2. Incremental re-index: hash each file, re-embed only files whose hash changed, delete vectors of removed files.
3. Eval from git history, no hand labels:
   - `build_code_eval.py <repo_dir> <out.jsonl>`: from `git log --no-merges -n 4000 --name-only`, keep commits with a subject of 25+ characters that is not a bump, release or merge, that changed 1 to 6 non-test, non-doc source files which still exist, with at most 15 files changed overall. Sample 120 with a fixed seed. Store the commit SHA, and flag queries that contain an identifier.
   - `run_code_eval.py <repo_id> <eval.jsonl> <label>`: file-level hit@1, 3, 5, 10 and MRR@10 for dense, bm25, hybrid, split by identifier and plain-text queries. Save per-query ranks to `evals/runs/` and add `compare_runs.py` to list the questions where two runs differ.
   - Pin the eval clone to the SHA that was indexed. n=120 gives about 4 to 5 points of noise, so treat smaller gaps as ties. Labels are noisy (PR title to files), so add a hand-verified set of 30 queries.
4. Verify TypeScript on a real repo (for example `colinhacks/zod`) and build its eval too.
5. Improve retrieval only where the numbers point. Candidates, in this order: error analysis of the misses; reranker bake-off (the ms-marco MiniLM currently in `rerank.py`, `BAAI/bge-reranker-base`, a code-aware reranker if its license allows) with the gate recalibrated; file-type prior (down-weight docs, tests, changelogs unless the query asks for them); weighted fusion; hosted-LLM query rewrite for the BM25 side with caching; chunk headers with class and docstring context. Write the decision rule before each comparison.
- Done when: baseline and improved numbers are recorded in `docs/DECISIONS.md`, a CI-sized fixture eval passes.

## Phase 2: Ask endpoint with verified citations (2 days)
- `POST /repos/{id}/ask` streams SSE events: `provider`, `sources`, `token`, `citations`, `done`, `error`. Retrieve, rerank, gate, then generate through the gateway with a grounded prompt that cites passages as `[n]`.
- Verify citations in code: every `[n]` is in range and its file:start-end exists in the retrieved set; any quoted code must appear verbatim in the cited chunk. Refuse with a fixed message when nothing passes the gate or verification fails.
- Answer eval: about 30 hand-verified questions on httpx plus unanswerable ones (functions that do not exist). Metrics: correct, citation valid, correct refusal. Temperature 0, pin provider and model per run and record them in the run file.
- Done when: eval numbers are recorded, streaming works end to end, tests pass with a fake gateway.

## Phase 3: React explorer (4 to 5 days, the main showcase)
Stack: Vite, React, TypeScript, Tailwind with shadcn/ui, TanStack Query, Zustand, Monaco editor, React Flow, Playwright. Dark mode, keyboard shortcuts, loading and error states, accessible components.
- Repo list with live ingestion progress (job polling or SSE).
- Explore: virtualized file tree and a Monaco viewer with symbol outline.
- Ask: streaming answer, citation chips that open the file and highlight the exact lines, retrieved passages panel, provider and latency shown.
- Graph: import graph per repo (built from tree-sitter), clickable nodes, focus on a file's neighbors.
- Impact view: paste an issue or PR text and see the likely files and symbols with scores. Reviewer can mark files relevant or not.
- Playwright smoke test of the main flow. Record the first demo after this phase and start applying.
- Done when: the UI looks presentable on a fresh clone and the main flow works end to end.

## Phase 4: Auth, tenancy, data residency (3 days)
- Keycloak in compose with a committed realm export. FastAPI validates JWTs against the JWKS. React uses OIDC with PKCE.
- Organizations, memberships, roles (owner, member, viewer), repo visibility (public or private). Tenant filter in `RepoIndex` (org_id and repo_id). Authorization is enforced in the retrieval filter, not only in the UI.
- Policy: private repos can only be answered by the local Ollama provider. Test that the gateway refuses hosted providers for them.
- Audit log table (who asked what on which repo, which provider answered). Rate limiting per user.
- Tests: two organizations, every endpoint and search mode, cross-tenant reads must fail.
- Stretch: private repo cloning with a fine-grained token, stored encrypted and never logged.

## Phase 5: Guardrails and red team (2 days)
- Input limits and sanitization. Retrieved chunks are delimited and treated as data. Scan chunks for instruction-like injection and add a defensive prompt.
- Secret redaction already exists; add tests that planted keys never reach the index, prompts or logs. PII redaction (Presidio) only if it earns its place.
- Output checks: citation verification (Phase 2), refusal when ungrounded.
- Red-team suite, run in CI: injection planted in code comments, README text and issue text; attempts to exfiltrate the system prompt; requests for other tenants' data; oversized and malformed inputs. Report the pass rate in the README.

## Phase 6: Observability (1 to 2 days)
- OpenTelemetry for FastAPI and the worker, with manual spans for retrieve, rerank, prefill and generate using the GenAI semantic-convention attributes. Jaeger all-in-one in compose.
- Metrics: latency histograms, provider fallback counts, token counts. Structured logs carry the trace id.
- Done when: one question shows a full trace across API, worker and gateway, and a screenshot of it is in the README.

## Phase 7: MCP server and LangGraph review workflow (3 days)
- MCP server (Python MCP SDK) exposing `search_code`, `get_symbol`, `find_related_files` and `explain_impact`, scoped by a per-user token, read-only. Verify it from Claude Code or Cursor on this very repo.
- LangGraph workflow for impact review: retrieve, plan, analyze, verify citations, human approval (interrupt), report. Checkpoints in Postgres. The review queue in the UI drives it.
- Bake-off against the plain pipeline on the eval. Write the decision rule first (for example: keep only if correct improves by a margin without raising the refusal-failure rate or doubling latency). Keep the result even if it loses.

## Phase 8: CI, docs, demo (2 days)
- GitHub Actions: ruff, pytest with Postgres and Qdrant services, frontend build and tests, Playwright, tenant-leakage and red-team tests, retrieval eval on a small fixture repo, `gate_check`.
- README rewrite: pitch, architecture (Mermaid), quick start for Windows, evaluation table, limitations, what is next.
- Demo video of 2 to 3 minutes. LinkedIn posts: first demo after Phase 3, tenant isolation after Phase 4, final v2.

## After v2 (ideas for v3)
GitHub App that reviews pull requests, webhook-driven incremental indexing, org-wide multi-repo search, call graph and symbol cross-references, eval dashboards, hosted deployment.

## Standing risks
- Free LLM tiers change often. Pin provider and model in every eval run, never depend on them in CI, keep the local provider as the fallback of last resort.
- Small n in every eval. State it next to every number.
- Scope creep. If a task is not in the current phase, write it down and move on.
