# RL-ED-001 | Resource Logics

Constraint-Verified Industrial Energy Dispatch Under Numerical Stress. Version 1.0.0, 2026-12-05. Read [manuscript.md](manuscript.md) or the preprint PDF. Research verification only; see [RIGHTS.md](RIGHTS.md). No production controls.

## Reproduce the synthetic experiments
Python 3.13.5; create an isolated environment, install pinned requirements, and work in a scratch copy to preserve the original receipts. Set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1.

```sh
python -m pip install -r requirements.txt
python dispatch.py
python dispatch_stage2.py
```

216 synthetic runs (144 LP and 72 MILP); compare status, validator acceptance and LP certificate flags. The hybrid 72-run replay requires an authorized ERCOT profile snapshot, which is not distributed; see the report for provenance and limits. The original synthetic receipts are in the full archival package. No private Frontier history or source telemetry is included.
