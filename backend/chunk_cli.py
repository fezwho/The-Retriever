import sys
from collections import Counter
from pathlib import Path

from app.repo_walk import chunk_repo

chunks, _, stats = chunk_repo(Path(sys.argv[1]))
print(stats)
sizes = sorted(len(c.text) for c in chunks)
print(f"chunk chars: median {sizes[len(sizes) // 2]}, p95 {sizes[int(len(sizes) * 0.95)]}, max {sizes[-1]}")
print("kinds:", Counter(c.kind for c in chunks).most_common())
print("chunks containing [REDACTED:", sum("[REDACTED" in c.text for c in chunks))
for c in chunks[:: max(1, len(chunks) // 5)][:5]:
    print(f"\n--- {c.path}:{c.start_line}-{c.end_line} [{c.kind}] {c.symbol}\n{c.text[:200]}")
