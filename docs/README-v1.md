> This is the README of version 1, a local PDF chat. The code is at tag `v1.0`. For the current project see the [main README](../README.md).

# The Retriever

A local-first, citation-grounded hybrid RAG application built with **FastAPI**, **Qdrant**, **BM25**, **FastEmbed cross-encoder reranking**, **Ollama (`qwen3.5:4b`)**, and **React (SSE streaming)**—fully containerized with Docker Compose. Every design decision (`top_k=3`, `qwen3.5:4b`, `rerank_gate=-6.5`, and dropping the tool-calling agent from the default path) is backed by measured evaluations on a frozen golden set.



---

## Architecture

```mermaid
flowchart LR
    U[User / Browser] -->|PDF upload| NG[nginx :8080]
    U -->|Question / SSE stream| NG
    NG -->|/api/*| BE[FastAPI Backend :8000]

    subgraph Ingestion
        BE -->|PyMuPDF| CH[Overlapping Chunker]
        CH -->|nomic-embed-text| QD[(Qdrant :6333)]
        CH --> BM[In-Memory BM25 Index]
    end

    subgraph Query Pipeline
        BE -->|Hybrid RRF| QD
        BE -->|Lexical match| BM
        QD & BM --> RR[Cross-Encoder Reranker]
        RR -->|rerank_gate = -6.5, top_k = 3| PR[Prompt Builder]
        PR -->|temperature=0, stream| OL[Ollama Host :11434\nqwen3.5:4b]
        OL -->|SSE tokens + sources| NG
    end

```

---

## Quick Start (Windows)

**Prerequisites:** Docker Desktop (WSL2 backend) and Ollama installed on the Windows host.

```powershell
# 1. Pull the local chat and embedding models on the host
ollama pull qwen3.5:4b
ollama pull nomic-embed-text

# 2. Build and start Qdrant, FastAPI backend, and nginx frontend
docker compose up --build -d
docker compose ps

```

Open **http://localhost:8080**, upload PDFs in the UI, and ask questions. To swap models or chunk limits without changing code, override `CHAT_MODEL` or `TOP_K` in `docker-compose.yml` (defaults: `qwen3.5:4b`, `TOP_K=3`).

*(Note: On Windows Docker Desktop, `backend` reaches host Ollama via `host.docker.internal:11434` with `extra_hosts: ["host.docker.internal:host-gateway"]`.)*

---

## Design Decisions

| Decision | Alternatives Considered | Evidence |
| --- | --- | --- |
| **Hybrid (Dense + BM25) + Rerank** | Dense-only, hybrid without reranker | `0.97` strict `recall@3`, `1.00` page-level `recall@3`, `0.91` strict `MRR` (`n=31`) |
| **`top_k = 3`** | `top_k = 5` | Identical strict `recall@3` (`0.97`) and `correct` (`15/17`); reduces mean context across all 31 questions by **33.7%** (`971` -> `644` tokens) and cuts `4B` median latency by **29.3%** (`41.0s` -> `29.0s`) |
| **`qwen3.5:4b` default** | `qwen3.5:2b` | Same `correct` (`15/17`), better refusal formatting (`9/9` vs `6/9` exact, `9/9` vs `8/9` soft, `0` vs `1` mixed) at the cost of **`+8.9s`** median time (`29.0s` vs `20.1s` on CPU) |
| **Drop tool-calling agent as default** | `agent.py` (`search_documents` + AST `calculate`) | Regressed `correct` (`15/17` -> `13/17`), broke refusals (`9/9` -> `4/9`, `6` mixed replies), and increased mean latency (`54.0s`) |
| **Ollama on Windows host** | Containerized Ollama | Avoids duplicating model memory and re-downloading weights on a 16 GB CPU-only machine |
| **Qdrant server (Docker volume)** | Local on-disk Qdrant | Eliminates file-lock conflicts so tests and evals run while the app is live; persists across `docker compose down` / `up` |

---

## Evaluation

All benchmarks run on a frozen golden set in `backend/evals/golden.jsonl` (`31` retrieval questions; `17` answerable + `9` unanswerable) across the 9-PDF corpus (`temperature=0`, `seed=0`, `rerank_gate=-6.5`).

* **Golden-set validation:** Every label was audited directly against the source PDFs (catching and fixing mislabeled items such as `B. F. Skinner` vs `Ritzer` and a cohort breakdown question).
* **Strict vs. page-level retrieval (`ALL`, `n=31`):**

| Mode | `recall@1` | `recall@3` | `recall@5` | `mrr` |
| --- | --- | --- | --- | --- |
| `page-rerank` | `0.94` | `1.00` | `1.00` | `0.97` |
| `strict-rerank` (evidence phrase in chunk) | `0.87` | `0.97` | `0.97` | `0.91` |

Only 1 strict miss: *`What mobile learning activities did students do outside of formal classes?`* (`rank=None`).

* **Corpus-wide context size (`context_size.py`, `n=31`):**
* `k=3`: mean **`2.71` chunks**, **`~644` tokens**, cap reached on **`24/31`** questions
* `k=5`: mean **`4.10` chunks**, **`~971` tokens**, cap reached on **`21/31`** questions


* **Controlled latency benchmark (`latency_bench.py`, interleaved, Ollama counters):**

| Model & `top_k` | Prompt Tokens | Prefill Speed | Answer Tokens | Decode Speed | Median `prefill+decode` |
| --- | --- | --- | --- | --- | --- |
| `qwen3.5:2b`, `k=3` | `778` | `59 tok/s` | `60` | `8.5 tok/s` | `20.1s` |
| `qwen3.5:2b`, `k=5` | `1167` | `59 tok/s` | `58` | `8.6 tok/s` | `26.8s` |
| **`qwen3.5:4b`, `k=3` (default)** | **`778`** | **`44 tok/s`** | **`51`** | **`5.7 tok/s`** | **`29.0s`** |
| `qwen3.5:4b`, `k=5` | `1167` | `44 tok/s` | `60` | `5.8 tok/s` | `41.0s` |

* **Warm UI SSE timing (`v1.0`, `qwen3.5:4b`, `k=3`):** `sources` in **`1.70s`**, first `token` (TTFT) in **`14.54s`**.
* **Answer quality & negative result (pre-registered decision rule):**
* *Rule written before running:* Keep the tool-calling agent as default only if it improves `correct` without regressing other questions while keeping `refusal_ok >= 8/9`, `mixed <= 1`, and mean latency within `2x` of single-shot RAG. Otherwise, drop it.
* *Revised afterward:* For `k=3` vs `k=5`, the initial rule required a 25% prefill drop on the single cohort probe (which failed because `rerank_gate` capped that query at 2 chunks); the rule was rewritten before running the controlled interleaved `latency_bench.py` and `context_size.py` checks across the corpus.



| Run | `correct` | `refusal_ok` (strict) | `refusal_soft_ok` (soft) | `mixed` |
| --- | --- | --- | --- | --- |
| **`qwen3.5:4b`, `k=3` (default)** | **`15/17`** | **`9/9`** | **`9/9`** | **`0`** |
| `qwen3.5:2b`, `k=3` | `15/17` | `6/9` | `8/9` | `1` |
| `qwen3.5:4b` tool-calling agent (dropped) | `13/17` | `4/9` | `4/9` | `6` |

---

## Known Limitations

* **Generation failures despite correct retrieval:** The two remaining `4B` misses—`PONS` dictionary (`p.7 chunk=30` at rank `[1]`) and summing the three student cohorts (`7+5+5=17` females, `3` males, all inside `p.4 chunk=18` at rank `[1]`)—are small-model extraction/arithmetic limits, not retrieval failures.
* **Small eval set:** With `n=17` answerable and `n=9` unanswerable questions, a 1-question swing can be phrasing noise; results are directional rather than statistically significant.
* **Single-process in-memory BM25:** The BM25 index rebuilds in-process from Qdrant on startup and is not shared across multiple backend workers.
* **No auth / multi-tenancy:** All uploaded PDFs live in a single shared Qdrant collection with no per-user isolation or login.
* **CPU latency:** Local CPU inference produces `14.54s` warm TTFT (`~29.0s` median total generation time) at `k=3`.
* **No OCR:** Scanned image-only PDFs are not extracted by PyMuPDF.
* **Prompt-injection exposure:** Retrieved PDF text is passed directly into the prompt context as untrusted data (mitigated in the optional agent mode by read-only tools, a whitelisted AST calculator, and `MAX_STEPS=4`).

---

## What I'd Do Next

1. **Structured JSON output** with an explicit `answerable: bool` field so refusal behavior doesn't rely on prose templates.
2. **Streaming agent UI** with real-time step progress and better tool-call prompting on a larger model.
3. **Observability & tracing** (OpenTelemetry / Langfuse) for per-stage retrieval, rerank, prefill, and decode latency.
4. **Authentication & multi-tenancy** (per-user Qdrant collections/filters and upload ACLs).
5. **GPU serving (vLLM)** to drop TTFT from `~14.5s` on CPU to sub-second latency.
