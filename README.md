# The Retriever

A local-first, citation-grounded hybrid RAG application built with **FastAPI**, **Qdrant**, **BM25**, **FastEmbed cross-encoder reranking**, **Ollama (`qwen3.5:4b`)**, and **React (SSE streaming)**—fully containerized with Docker Compose. Every design decision (`top_k=3`, `qwen3.5:4b`, `rerank_gate=-6.5`, and dropping the tool-calling agent from the default path) is backed by measured evaluations on a frozen golden set.

> **Demo video:** _[Link to 2–3 min demo recording]_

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
Quick Start (Windows)Prerequisites: Docker Desktop (WSL2 backend) and Ollama installed on the Windows host.PowerShell# 1. Pull the local chat and embedding models on the host
ollama pull qwen3.5:4b
ollama pull nomic-embed-text

# 2. Build and start Qdrant, FastAPI backend, and nginx frontend
docker compose up --build -d
docker compose ps
Open http://localhost:8080, upload PDFs in the UI, and ask questions. To swap models or chunk limits without changing code, override CHAT_MODEL or TOP_K in docker-compose.yml (defaults: qwen3.5:4b, TOP_K=3).(Note: On Windows Docker Desktop, backend reaches host Ollama via host.docker.internal:11434 with extra_hosts: ["host.docker.internal:host-gateway"].)Design DecisionsDecisionAlternatives ConsideredEvidenceHybrid (Dense + BM25) + RerankDense-only, hybrid without reranker0.97 strict recall@3, 1.00 page-level recall@3, 0.91 strict MRR (n=31)top_k = 3top_k = 5Identical strict recall@3 (0.97) and correct (15/17); reduces mean context across all 31 questions by 33.7% (971 -> 644 tokens) and cuts 4B median latency by 29.3% (41.0s -> 29.0s)qwen3.5:4b defaultqwen3.5:2bSame correct (15/17), better refusal formatting (9/9 vs 6/9 exact, 9/9 vs 8/9 soft, 0 vs 1 mixed) at the cost of +8.9s median time (29.0s vs 20.1s on CPU)Drop tool-calling agent as defaultagent.py (search_documents + AST calculate)Regressed correct (15/17 -> 13/17), broke refusals (9/9 -> 4/9, 6 mixed replies), and increased mean latency (54.0s)Ollama on Windows hostContainerized OllamaAvoids duplicating model memory and re-downloading weights on a 16 GB CPU-only machineQdrant server (Docker volume)Local on-disk QdrantEliminates file-lock conflicts so tests and evals run while the app is live; persists across docker compose down / upEvaluationAll benchmarks run on a frozen golden set in backend/evals/golden.jsonl (31 retrieval questions; 17 answerable + 9 unanswerable) across the 9-PDF corpus (temperature=0, seed=0, rerank_gate=-6.5).Golden-set validation: Every label was audited directly against the source PDFs (catching and fixing mislabeled items such as B. F. Skinner vs Ritzer and a cohort breakdown question).Strict vs. page-level retrieval (ALL, n=31):Moderecall@1recall@3recall@5mrrpage-rerank0.941.001.000.97strict-rerank (evidence phrase in chunk)0.870.970.970.91Only 1 strict miss: What mobile learning activities did students do outside of formal classes? (rank=None).Corpus-wide context size (context_size.py, n=31):k=3: mean 2.71 chunks, ~644 tokens, cap reached on 24/31 questionsk=5: mean 4.10 chunks, ~971 tokens, cap reached on 21/31 questionsControlled latency benchmark (latency_bench.py, interleaved, Ollama counters):Model & top_kPrompt TokensPrefill SpeedAnswer TokensDecode SpeedMedian prefill+decodeqwen3.5:2b, k=377859 tok/s608.5 tok/s20.1sqwen3.5:2b, k=5116759 tok/s588.6 tok/s26.8sqwen3.5:4b, k=3 (default)77844 tok/s515.7 tok/s29.0sqwen3.5:4b, k=5116744 tok/s605.8 tok/s41.0sWarm UI SSE timing (v1.0, qwen3.5:4b, k=3): sources in 1.70s, first token (TTFT) in 14.54s.Answer quality & negative result (pre-registered decision rule):Rule written before running: Keep the tool-calling agent as default only if it improves correct without regressing other questions while keeping refusal_ok >= 8/9, mixed <= 1, and mean latency within 2x of single-shot RAG. Otherwise, drop it.Revised afterward: For k=3 vs k=5, the initial rule required a 25% prefill drop on the single cohort probe (which failed because rerank_gate capped that query at 2 chunks); the rule was rewritten before running the controlled interleaved latency_bench.py and context_size.py checks across the corpus.Runcorrectrefusal_ok (strict)refusal_soft_ok (soft)mixedqwen3.5:4b, k=3 (default)15/179/99/90qwen3.5:2b, k=315/176/98/91qwen3.5:4b tool-calling agent (dropped)13/174/94/96Known LimitationsGeneration failures despite correct retrieval: The two remaining 4B misses—PONS dictionary (p.7 chunk=30 at rank [1]) and summing the three student cohorts (7+5+5=17 females, 3 males, all inside p.4 chunk=18 at rank [1])—are small-model extraction/arithmetic limits, not retrieval failures.Small eval set: With n=17 answerable and n=9 unanswerable questions, a 1-question swing can be phrasing noise; results are directional rather than statistically significant.Single-process in-memory BM25: The BM25 index rebuilds in-process from Qdrant on startup and is not shared across multiple backend workers.No auth / multi-tenancy: All uploaded PDFs live in a single shared Qdrant collection with no per-user isolation or login.CPU latency: Local CPU inference produces 14.54s warm TTFT (~29.0s median total generation time) at k=3.No OCR: Scanned image-only PDFs are not extracted by PyMuPDF.Prompt-injection exposure: Retrieved PDF text is passed directly into the prompt context as untrusted data (mitigated in the optional agent mode by read-only tools, a whitelisted AST calculator, and MAX_STEPS=4).What I'd Do NextStructured JSON output with an explicit answerable: bool field so refusal behavior doesn't rely on prose templates.Streaming agent UI with real-time step progress and better tool-call prompting on a larger model.Observability & tracing (OpenTelemetry / Langfuse) for per-stage retrieval, rerank, prefill, and decode latency.Authentication & multi-tenancy (per-user Qdrant collections/filters and upload ACLs).GPU serving (vLLM) to drop TTFT from ~14.5s on CPU to sub-second latency.
```
