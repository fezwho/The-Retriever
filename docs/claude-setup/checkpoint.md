---
description: Close out a phase with tests, docs, commit and tag
---
1. Run the backend test suite (python -m pytest tests -q --ignore=tests\test_units.py) and any eval gate that exists. Stop and report if something fails.
2. Update the Status section of CLAUDE.md and add any new decisions to docs/DECISIONS.md (decision, alternatives, evidence, limits).
3. Run git status. Make sure no .env, key, data folder, model cache or cloned repo is staged.
4. Commit with a clear message and tag phase-$ARGUMENTS (ask me for the number if it is empty).
5. Tell me in three lines what changed, what is measured, and the one next step.
