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
docker compose up -d                    # whole stack, API on http://localhost:8000/docs
docker compose up -d postgres qdrant    # only the services, to run the code below by hand
pre-commit install                      # once per clone
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --reload-dir app
python -m app.worker
python -m pytest tests -q --ignore=tests\test_units.py
ruff check . ; ruff format .
alembic revision --autogenerate -m "message"
alembic upgrade head
```
Tests use database `retriever_test` and Qdrant collection `code_chunks_test` (set in `tests/conftest.py`). Create the database once with `docker compose exec postgres psql -U retriever -c "CREATE DATABASE retriever_test"`.

## Architecture (as built)
- API `app/api/`: `/health/live`, `/health/ready`, `/jobs`, `/repos`, `/repos/{id}/search`. No auth yet, so keep the server on localhost.
- Queue: Postgres table `jobs`, claimed with `FOR UPDATE SKIP LOCKED` and held by a renewed lease (at-least-once, so handlers must be idempotent). Handlers in `app/worker.py`: `noop`, `ingest_repo`.
- Ingest `app/ingest.py`: allowlisted GitHub URL, `git clone --depth 1`, `app/repo_walk.py` skips symlinks, binaries, lockfiles and key files, redacts secrets BEFORE chunking (`app/secretscan.py`), tree-sitter symbol chunks (`app/chunking.py`, python/js/ts/tsx), then dense (jina code model) and BM25 sparse vectors into Qdrant collection `code_chunks`.
- Retrieval `app/codeindex.py`: `RepoIndex(repo_id).search(query, mode, k)` with modes dense, bm25, hybrid (server-side RRF).
- LLM `app/gateway.py`: own router over Groq, Gemini and OpenRouter (OpenAI-compatible), per-provider exponential cooldown, failover only before the first streamed token. Model IDs live in `backend/.env`.
- Embeddings and reranking run locally (fastembed, cache in `data/models`).
- Data: Postgres tables `jobs`, `repos` (Alembic migrations in `backend/migrations`).

## Legacy v1 code (delete as it gets replaced)
`app/agent.py`, `app/embeddings.py`, `app/ingestion.py`, `app/lexical.py`, `app/llm.py`, `app/rag.py`, `app/retrieval.py`, `app/vectorstore.py`, `app/legacy_main.py`, `tests/test_units.py`, and the root scripts in `backend/` (`answer_eval.py`, `run_eval.py`, `gate_check.py`, `latency_*.py`, `*_test.py` and similar). `app/rerank.py` is reusable. The frontend is still the v1 PDF chat UI and gets rebuilt in Phase 3.

## Current status (2026-12-31, confirm with git)
- Phase 0 is written on branch `v2` but NOT closed: helpers in `.claude/`, compose stack with worker and one-shot migrations, ruff and pre-commit config, `.env.example`. 29 tests pass and API plus worker run by hand. Still open: build the image, see `docker compose up` come up healthy, run ruff once, install the hook, tag `phase-0`.
- Phase 1 item 0 (job lease) is done and tested with two workers. Ingest stores `stats.timings` and `stats.commit`. Next: sort chunks by length before batching, then tune threads.
- Ingest of `encode/httpx` took 22m40s, then 24m57s with a warm model cache (1244 chunks). Cause measured: dense embedding is about 99%, and over half of its tokens are padding (see `docs/DECISIONS.md`).
- Not yet applied: length-sorted batches, `build_code_eval.py`, `run_code_eval.py` (specs in the roadmap, Phase 1).
- Known gaps: registering a repo twice can run two ingests at once, and a worker dying on the last attempt leaves the job `running` (roadmap, Phase 1 item 0); the v1 frontend is behind the compose profile `v1-ui` and cannot talk to the v2 API; root `README.md` still describes v1; model caches exist twice (`data/models` and `backend/data/models`, because paths are relative to where Python runs).
- TypeScript chunking is only covered by a unit test. Run it on a real TS repo before trusting it.

## Interview prep track
The owner is preparing for interviews while building. After each phase run `/defend`. Topics still to drill: React depth, system design (scaling this to 100k users, multi-tenancy), LLMOps and tracing, security (prompt injection, tenant isolation), fine-tuning trade-offs, Python backend, agents and MCP.
