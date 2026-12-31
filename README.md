# The Retriever

Ask a codebase a question and get an answer that points to the exact lines, or an honest "I could not find this".

Paste a public GitHub repository. The Retriever indexes it on your machine, then lets you explore the code, search it by meaning, and ask questions. Every citation is checked by code before an answer counts. If a citation or a quoted code block does not hold up, the answer is thrown away.

![An answer about digest authentication, with its citation opened on the cited lines](docs/images/ask.png)

> Work in progress on the `v2` branch. Indexing, search, Ask, the import graph and the impact view work today. Accounts, the MCP server for coding agents, tracing and CI are next, see the [roadmap](docs/ROADMAP.md). Version 1, a local PDF chat, is at tag `v1.0`.

## What it does

- **Ask**: answers stream in marked as a draft. They become final only after every citation is verified. Clicking a citation opens the file on those lines.
- **Explore**: file tree, code viewer with symbols, and one search box (Ctrl+K) for file names and code.
- **Graph**: which file imports which, for Python, JavaScript and TypeScript. Click a file to see its neighbours.
- **Impact**: paste an issue or a traceback and get the files and functions it most likely concerns. No language model involved.

| Import graph | Impact view |
| --- | --- |
| ![Import graph around one file](docs/images/graph.png) | ![Likely files for a pasted issue](docs/images/impact.png) |

## Quick start

You need Docker Desktop with about 6 GB of memory for containers. On Windows PowerShell:

```powershell
git clone -b v2 https://github.com/fezwho/The-Retriever.git
cd The-Retriever
Copy-Item backend\.env.example backend\.env
docker compose up -d
```

Open http://localhost:8080. The first build and the first index are slow, because they download packages and about 700 MB of models.

Exploring, search, the graph and the impact view work without any key. **Ask** needs one free key: put a Groq, Gemini or OpenRouter key and a model name in `backend/.env`, then run `docker compose up -d` again. With several keys it switches provider when one is rate limited.

## How it works

```mermaid
flowchart LR
    UI[React UI] --> API[FastAPI]
    API -->|enqueue| PG[(Postgres: jobs, repos, files)]
    PG -->|claim with a lease| W[Worker]
    W -->|clone, redact secrets, split by symbol, embed| Q[(Qdrant: dense + BM25)]
    API -->|hybrid search| Q
    API --> R[Rerank]
    R -->|numbered passages| G[LLM gateway: Groq, Gemini, OpenRouter]
    G -->|draft| V{Citations verified in code}
    V -->|holds up| A[Answer]
    V -->|does not| N[Refusal]
```

Design choices worth knowing. The full log, with alternatives and failed attempts, is in [docs/DECISIONS.md](docs/DECISIONS.md).

- **Postgres is the job queue.** Workers claim jobs with `FOR UPDATE SKIP LOCKED` and hold them with a renewed lease, so a job survives a crashed worker without a separate broker.
- **One door to the vectors.** Every query goes through a class that cannot be built without a repository id, and a test fails if other code queries Qdrant directly.
- **Secrets are redacted before anything is split, embedded or shown.**
- **Embeddings and reranking run locally.** Only the question and the few passages found for it go to a hosted model.
- **Re-indexing embeds only files that changed.**

## Measured results

Search quality on [encode/httpx](https://github.com/encode/httpx) at `e347fb5`. The 120 queries are commit messages, and a result counts when the search returns a file that commit changed.

| Ranking | Top 1 | Top 3 | Top 5 | MRR@10 |
| --- | --- | --- | --- | --- |
| Always guess the most-changed files | 32% | 57% | 68% | 0.48 |
| BM25 (keywords) | 13% | 48% | 62% | 0.33 |
| Dense (code embeddings) | 41% | 72% | 81% | 0.58 |
| Hybrid (used for Ask, before reranking) | 34% | 64% | 82% | 0.53 |
| Hybrid, source files only (Impact view) | 62% | 88% | 94% | 0.75 |

How to read this:

- One standard error is up to 4.6 points, so small gaps are ties. **On this test plain dense search is ahead of hybrid** at top 1 and top 3 (by 8 and 10 of 120 queries) and level at top 5. A likely reason is the changelog, which repeats commit messages and draws in keyword search. A cleaner, hand-checked question set is the next step before changing the ranking.
- The last row leaves out tests and docs, and the labels contain only source files. Part of its lead comes from that. Compare it with the first row, not with the others.
- Commit messages are not user questions, and this is one Python repository.

Reproduce it after indexing httpx (the script stops if the indexed commit differs from the labelled one):

```powershell
cd backend
python run_code_eval.py <repo_id> evals\code-httpx.jsonl my-run
```

Answer quality on the same repository, with `openai/gpt-oss-120b` on Groq:

| Questions | Result |
| --- | --- |
| 30 that the code answers | 20 correct, 4 wrong or incomplete, 6 refused |
| 12 about features httpx does not have | 12 refused |

Most misses happen because search did not bring up the right passage, so that is the next thing to improve. This is one run on a small set. The questions were drafted with an AI assistant and checked against quotes from the source, but not yet reviewed by a person.

```powershell
python run_answer_eval.py <repo_id> evals\ask-httpx.jsonl my-run
```

Speed on a 4-core laptop without a GPU: indexing httpx (99 files, 1,280 passages) takes 5.5 to 6 minutes, nearly all of it embedding. An answer takes about 2 seconds (median 1.9 over 26 answers, longest 5.7), of which reranking is about 1.1.

## Limitations

- **A checked citation proves the source exists and the quote is real.** It does not prove the sentence describes it correctly. The test above contains one such false answer.
- Indexing is slow on a CPU. The target is under 5 minutes for httpx, and it is not met.
- There are no accounts yet, so all ports listen on your own machine only. Do not expose it to a network.
- Symbols are extracted for Python, JavaScript and TypeScript. Other languages are split by lines. TypeScript has only been tested on small examples.
- The graph does not follow JavaScript path aliases such as `@/utils`.
- Conversations are lost on reload, and each question is answered on its own.

## Development

Backend: Python 3.13, run from `backend`. Tests need Postgres and Qdrant, never a hosted model.

```powershell
docker compose up -d postgres qdrant
docker compose exec postgres psql -U retriever -c "CREATE DATABASE retriever_test"
cd backend
pip install -r requirements-dev.txt
python -m pytest tests -q --ignore=tests\test_units.py
```

Frontend: Node 22, run from `frontend`.

```powershell
npm ci
npm run dev
npm test
npm run e2e
```
