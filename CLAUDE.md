# The Retriever v2: context engine for codebases

Read `docs/ROADMAP.md` before planning any phase. Read `docs/DECISIONS.md` before changing a design decision.

## Goal
Connect a public GitHub repo and make it explorable, searchable and answerable, for people (React UI) and for coding agents (MCP server). Answers carry line-level citations (file:start-end) that are verified, and the system refuses when it cannot ground an answer.

This repo is also the owner's flagship portfolio project for full stack AI engineer interviews (React + Python), shown on LinkedIn and GitHub. So every claim must be measured, every limitation stated, and every design decision defensible out loud. A feature that cannot be explained or measured does not belong here.

## Hard rules
- Never read, print, log or commit `backend/.env` or any API key. Never log request headers.
- Only public repos may go to hosted LLMs. Private repos may only use the local provider (enforced in Phase 4).
- All vector store access goes through `codeindex.RepoIndex`, which requires a repo_id filter. A test fails if anything else calls `query_points`.
- Repo contents, URLs, tool arguments and LLM output are untrusted input.
- Everything must be free and open source. Hosted free-tier LLM APIs are the one exception, and only behind `app/gateway.py`. Check a dependency's license before adding it and record it in `docs/DECISIONS.md`.
- CI and tests must never depend on a hosted LLM or a network service beyond Postgres and Qdrant.
- This file is committed to a possibly public repo. Put no secrets or personal details in it.

## Working agreements
- Windows with PowerShell. Python 3.13 in `.venv`. Run backend commands from `backend\`.
- Measure before optimizing. Write the decision rule before running a comparison. Report noise (small n). Keep negative results. Say what was verified and what was assumed.
- Explain the why in a sentence or two when you make a non-obvious change. Log each real decision in `docs/DECISIONS.md` (decision, alternatives, evidence, limits).
- Work on branch `v2`. Small commits. Each phase ends with tests green, `/checkpoint`, and a tag. Then `/defend` so the owner can explain it in an interview.
- Stay inside the current phase. Ask before adding a dependency over 200 MB or changing the architecture.
- Be concise. The owner watches token usage.

## Commands (PowerShell)
```
docker compose up -d                    # whole stack, UI on http://localhost:8080, API on :8000/docs
docker compose up -d postgres qdrant    # only the services, to run the code below by hand
pre-commit install                      # once per clone
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --reload-dir app
python -m app.worker
npm --prefix ..\frontend run dev         # UI on http://127.0.0.1:5173, also: run test, run e2e, run lint, run demo, run build
python -m pytest tests -q --ignore=tests\test_units.py
ruff check . ; ruff format .
python build_code_eval.py data\eval\httpx evals\code-httpx.jsonl <commit>
python run_code_eval.py <repo_id> evals\code-httpx.jsonl <label>
python run_answer_eval.py <repo_id> evals\ask-httpx.jsonl <label>   # calls a hosted LLM, about 15 minutes
python run_find_eval.py <repo_id> evals\find-httpx-dev.jsonl <label>   # tune on -dev only, no hosted LLM
python compare_runs.py <label_a> <label_b> hybrid
alembic revision --autogenerate -m "message"
alembic upgrade head
```
Tests use database `retriever_test` and Qdrant collection `code_chunks_test` (set in `tests/conftest.py`). Create the database once with `docker compose exec postgres psql -U retriever -c "CREATE DATABASE retriever_test"`.

## Architecture (as built)
- API `app/api/`: `/health/live`, `/health/ready`, `/jobs`, `/repos`, `/repos/{id}/search`, `/repos/{id}/ask` (SSE), `/repos/{id}/files`, `/repos/{id}/graph`, `/repos/{id}/impact`. No auth yet, so keep the server on localhost.
- Queue: Postgres table `jobs`, claimed with `FOR UPDATE SKIP LOCKED` and held by a renewed lease (at-least-once, so handlers must be idempotent). Handlers in `app/worker.py`: `noop`, `ingest_repo`.
- Ingest `app/ingest.py`: allowlisted GitHub URL, `git clone --depth 1`, `app/repo_walk.py` skips symlinks, binaries, lockfiles and key files, redacts secrets BEFORE chunking (`app/secretscan.py`), tree-sitter symbol chunks (`app/chunking.py`, python/js/ts/tsx), then dense (jina code model) and BM25 sparse vectors into Qdrant collection `code_chunks`.
- Retrieval `app/codeindex.py`: `RepoIndex(repo_id).search(query, mode, k)` with modes dense, bm25, hybrid (server-side RRF).
- Ask `app/ask.py`: hybrid search, rerank (no score cutoff, see DECISIONS), grounded prompt, then `app/citations.py` verifies every citation and quoted block or the answer becomes a refusal.
- LLM `app/gateway.py`: own router over Groq, Gemini and OpenRouter (OpenAI-compatible), per-provider exponential cooldown, failover only before the first streamed token. Model IDs live in `backend/.env`.
- Embeddings and reranking run locally (fastembed, cache in `data/models`).
- Graph `app/imports.py`: tree-sitter imports resolved to files of the repo. Impact `app/impact.py`: hybrid search grouped by file, no LLM.
- Data: Postgres tables `jobs`, `repos`, `repo_files`, `impact_reviews` (Alembic migrations in `backend/migrations`).

## Legacy v1 code (delete as it gets replaced)
`app/agent.py`, `app/embeddings.py`, `app/ingestion.py`, `app/lexical.py`, `app/llm.py`, `app/rag.py`, `app/retrieval.py`, `app/vectorstore.py`, `app/legacy_main.py`, `tests/test_units.py`, and the root scripts in `backend/` (`answer_eval.py`, `run_eval.py`, `gate_check.py`, `latency_*.py`, `*_test.py` and similar). `app/rerank.py` is reusable.

## Current status (2026-12-31, confirm with git)
- Phase 0 done (tag `phase-0`): `docker compose up -d` brings up postgres, qdrant, a one-shot migration, the API and the worker, all healthy. The Phase 2 ask endpoint works live, inside Docker too.
- Phase 1 done: job lease, one active ingest per repo, incremental re-index, every line indexed, evals on httpx and zod (`run_find_eval.py`, `run_code_eval.py`), a search test on a fixture repo for CI. Answer eval: 21 of 30 correct, 12 of 12 unanswerable refused. Search is weak on zod (15 of 30), misses not analysed yet.
- Ingest of `encode/httpx`: 5m09s (was 22m40s), target under 5 minutes. zod: 40 minutes with other load. An answer takes about 1.9 s with Groq (free limit: 100 requests a day, one answer eval uses 42 or more), 2.3 to 4.0 s when Gemini takes over.
- Phase 3 done (tag `phase-3`): repo list, file explorer, Monaco viewer, streaming Ask with citation chips, search palette (Ctrl+K), import graph, impact view, Playwright smoke test. README rewritten with measured numbers. Demo video: `npm run demo` writes `status/demo/the-retriever-demo.mp4` (gitignored); record on an idle machine with Groq quota left. Do not run `npm run build` during `npm run e2e`, both use `dist`.
- Known gaps: model caches exist twice (`data/models` and `backend/data/models`, because paths are relative to where Python runs).
- `status/index.html` is the owner's private status page (gitignored): update it at the end of every step. Per feature: plan, tests, build, verify in the app. Next is Phase 4, after the owner approves its plan.

## Interview prep track
The owner is preparing for interviews while building. After each phase run `/defend`. Topics still to drill: React depth, system design (scaling this to 100k users, multi-tenancy), LLMOps and tracing, security (prompt injection, tenant isolation), fine-tuning trade-offs, Python backend, agents and MCP.
