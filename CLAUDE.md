# The Retriever v2: context engine for codebases

Read `docs/ROADMAP.md` before planning any phase. Read `docs/DECISIONS.md` before changing a design decision.

## Goal
Connect a public GitHub repo and make it explorable, searchable and answerable, for people (React UI) and for coding agents (MCP server). Answers carry line-level citations (file:start-end) that are verified, and the system refuses when it cannot ground an answer.

This repo is also the owner's flagship portfolio project for full stack AI engineer interviews (React + Python), shown on LinkedIn and GitHub. So every claim must be measured, every limitation stated, and every design decision defensible out loud. A feature that cannot be explained or measured does not belong here.

## First tasks (do these before Phase 0, then delete this section)
1. Install the project helpers from `docs/claude-setup/`: copy `defend.md` and `checkpoint.md` into `.claude/commands/`, and `settings.json` into `.claude/settings.json` (it blocks reading `.env` files). This gives the owner two commands: `/checkpoint <phase number>` and `/defend`.
2. Read `docs/ROADMAP.md` and `docs/DECISIONS.md`, run the git checks listed under Current status, then start Phase 0.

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
docker compose up -d postgres qdrant
cd backend
uvicorn app.main:app --reload --reload-dir app
python -m app.worker
python -m pytest tests -q --ignore=tests\test_units.py
alembic revision --autogenerate -m "message"
alembic upgrade head
```
Tests use database `retriever_test` and Qdrant collection `code_chunks_test` (set in `tests/conftest.py`). Create the database once with `docker compose exec postgres psql -U retriever -c "CREATE DATABASE retriever_test"`.

## Architecture (as built)
- API `app/api/`: `/health/live`, `/health/ready`, `/jobs`, `/repos`, `/repos/{id}/search`. No auth yet, so keep the server on localhost.
- Queue: Postgres table `jobs`, claimed with `FOR UPDATE SKIP LOCKED` (at-least-once, so handlers must be idempotent). Handlers in `app/worker.py`: `noop`, `ingest_repo`.
- Ingest `app/ingest.py`: allowlisted GitHub URL, `git clone --depth 1`, `app/repo_walk.py` skips symlinks, binaries, lockfiles and key files, redacts secrets BEFORE chunking (`app/secretscan.py`), tree-sitter symbol chunks (`app/chunking.py`, python/js/ts/tsx), then dense (jina code model) and BM25 sparse vectors into Qdrant collection `code_chunks`.
- Retrieval `app/codeindex.py`: `RepoIndex(repo_id).search(query, mode, k)` with modes dense, bm25, hybrid (server-side RRF).
- LLM `app/gateway.py`: own router over Groq, Gemini and OpenRouter (OpenAI-compatible), per-provider exponential cooldown, failover only before the first streamed token. Model IDs live in `backend/.env`.
- Embeddings and reranking run locally (fastembed, cache in `data/models`).
- Data: Postgres tables `jobs`, `repos` (Alembic migrations in `backend/migrations`).

## Legacy v1 code (delete as it gets replaced)
`app/agent.py`, `app/embeddings.py`, `app/ingestion.py`, `app/lexical.py`, `app/llm.py`, `app/rag.py`, `app/retrieval.py`, `app/vectorstore.py`, `app/legacy_main.py`, `tests/test_units.py`, and the root scripts in `backend/` (`answer_eval.py`, `run_eval.py`, `gate_check.py`, `latency_*.py`, `*_test.py` and similar). `app/rerank.py` is reusable. The frontend is still the v1 PDF chat UI and gets rebuilt in Phase 3.

## Current status (verified from disk on 2026-12-31, confirm with git)
- The git branch is `master`, not `v2`. Most v2 work is probably uncommitted. First task: `git status`, `git log --oneline -8`, `git tag`, confirm `v1.0` exists and is pushed, create branch `v2` from the current state, commit a checkpoint. Do not rewrite history.
- Working and tested (21 tests passed at last run): gateway failover, job queue with two workers, repos and jobs API, chunking, secret redaction, hybrid search, tenant-isolation test, repo registration with a job in one transaction.
- Ingest of `encode/httpx` took about 22 minutes (1244 chunks). Cause unknown (suspects: model cache not used, CPU-bound batching). Instrument and fix it in Phase 1.
- Not yet applied: ingest timing instrumentation, length-sorted batches, storing the commit SHA, `build_code_eval.py`, `run_code_eval.py` (specs in the roadmap, Phase 1).
- Known gaps: `docker-compose.yml` backend uses `postgresql://` but the app needs `postgresql+asyncpg://`; compose has no worker service; `backend/Dockerfile` uses python 3.12 while the venv is 3.13; `.env.example` is missing; stray `body.json` in the repo root; root `README.md` still describes v1.
- TypeScript chunking is only covered by a unit test. Run it on a real TS repo before trusting it.

## Interview prep track
The owner is preparing for interviews while building. After each phase run `/defend`. Topics still to drill: React depth, system design (scaling this to 100k users, multi-tenancy), LLMOps and tracing, security (prompt injection, tenant isolation), fine-tuning trade-offs, Python backend, agents and MCP.
