# Hardware notes (4 GB RAM, no GPU)

Design choices: one backend process, one frontend process; no LLM, no deep learning, no pandas/numpy/scikit-learn (the forecast is pure Python); aggregation in SQL; every list is paginated (max 200 rows); reports cap at 20,000 rows; SQLite in WAL mode.

Observed in this build: the seeder (about 1,565 sales, about 3,400 ledger rows) ran in about 5 s; see [performance.md](performance.md) for measured latencies and memory (measured on a 16 GB development PC, not on a 4 GB machine, so no guarantee for your laptop). `next build` succeeds; the Next.js build is the heaviest step on 4 GB, so close other apps or use `npm run dev`.
