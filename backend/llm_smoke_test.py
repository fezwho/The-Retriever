import time
import httpx

payload = {
    "model": "qwen3.5:2b",
    "messages": [{"role": "user", "content": "Explain RAG in two sentences."}],
    "stream": False,   # wait for the full answer instead of token-by-token
    "think": False,    # skip the reasoning phase to save CPU time
}

start = time.perf_counter()
response = httpx.post("http://localhost:11434/api/chat", json=payload, timeout=120)
response.raise_for_status()  # fail loudly on HTTP errors
data = response.json()
elapsed = time.perf_counter() - start

print(data["message"]["content"])
tokens_per_sec = data["eval_count"] / (data["eval_duration"] / 1e9)
print(f"\ntotal: {elapsed:.1f}s | generation speed: {tokens_per_sec:.1f} tokens/sec")