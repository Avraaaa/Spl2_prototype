# Hand-off: P8-T4 and P8-T5 (for Codex on the teammate's machine)

Both patches apply on top of commit `9ed12b9` (P8-T3). Check `git log --oneline -1 9ed12b9` exists in your checkout first.

| File | What it is |
|---|---|
| `P8-T5-9ed12b99.patch` | P8-T5 implementation (14 files, +937). Coder finished; first gate failure was `node scripts/dev.mjs lint`. |
| `P8-T4-9ed12b99.patch` | P8-T4 partial implementation (14 files, +847) — the coder run died before gates. Treat as unfinished. |
| `p8t4.log`, `p8t5.log` | Runner logs from the original runs. |
| `synthetic-manifest.json` | 790-request benchmark manifest -> copy to `.agent_runs/synthetic-manifest.json`. |
| `compare-790-p7t15.json` | Current baseline -> copy to `.agent_runs/`. |

## Steps
1. Copy `*.patch` to `.agent_runs/seeds/`, the two JSON files to `.agent_runs/`.
2. Fix the uv cache lock first (it made the lint gate exit 2 before Ruff ran): close other uv/python processes, or set `UV_CACHE_DIR` to a folder you own, then confirm `uv run --locked ruff check services` runs.
3. Run ONE task at a time through the runner (it needs Git write access in that session):
   `node scripts/agent-runner.mjs --task P8-T5 --seed-patch .agent_runs/seeds/P8-T5-9ed12b99.patch`
   then
   `node scripts/agent-runner.mjs --task P8-T4 --seed-patch .agent_runs/seeds/P8-T4-9ed12b99.patch`
   If master has moved past 9ed12b9, rebase the patch with `git apply --3way` in a temp worktree and re-export it.
4. Fusion alpha sweep (nothing else running, ~45 min):
   `node scripts/dev.mjs manage compare_features --manifest .agent_runs/synthetic-manifest.json --output .agent_runs/compare-790-fusion.json --fusion-alphas "0.5,0.6,0.7,0.8,0.85,0.9,0.95,1.0"`

Do not bypass failing gates. No AI co-author trailers in commits.
