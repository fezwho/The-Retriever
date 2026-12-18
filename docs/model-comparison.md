# Model Comparison (`temperature=0`, `seed=0`)

Evaluated on frozen `backend/evals/golden.jsonl` (17 answerable, 9 unanswerable) across the 9-PDF corpus (`hybrid+rerank`, `rerank_gate=-6.5`).

| Metric | `qwen3.5:2b` (`t0-2b-a`) | `qwen3.5:4b` (`t0-4b`) | Notes |
| :--- | :---: | :---: | :--- |
| `correct` | `15/17` | `15/17` | Both miss `PONS` dictionary and `7 + 5 + 5 = 17` cohort sum |
| `refusal_ok` | `6/9` | **`9/9`** | `2B` deviated from exact refusal prefix on 2 rows + 1 mixed reply |
| `mixed` replies | `1` | **`0`** | `4B` eliminated all answer+refusal hybrids |
| `cite_in_range` | `17/17` | `17/17` | 100% valid citation indices |
| `quotes_supported` | `17/17` | `17/17` | 0 fabricated quotes |
| Generation speed | `7.9 tok/s` | `5.2 tok/s` | Local CPU inference |
| Warm UI timing (`sources` / TTFT) | — | `2.03s` / `26.58s` | Measured on `/api/ask/stream` SSE events |

**Decision:** `qwen3.5:4b` is the default model because `9/9` clean refusals and `0` mixed replies prevent false-refusal artifacts in live demos.
