# Data workspace

All datasets are generated locally by `code/run_pipeline.py`. No real or synthetic observations are versioned in this repository.

- `demo/`: deterministic synthetic fixtures and derived tables; not market evidence.
- `live/`: real provider responses and derived tables after an explicit live run.
- Each run has its own ID, manifest, log and Bronze/Silver/Gold folders (if those stages succeed).
- `latest.json` identifies the latest successful run in each mode.

Generated files are excluded by `.gitignore`. Preserve approved raw snapshots outside Git if they are needed for long-term reproducibility.

- `collector/live/history.sqlite`: cumulative accepted observations and collected-day checkpoints.
- `collector/demo/history.sqlite`: isolated synthetic history.
- `collector/runs/`: daily Bronze/Silver/Gold snapshots and audit records.
