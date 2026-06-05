---
applyTo: "**"
---

# AutoResearch Repository

This repository contains an XGBoost training script (`training/train.py`) that
the autoresearch custom agent iteratively optimizes.

## Key paths
- `training/train.py` — the training script to optimize
- `training/pyproject.toml` — Python dependencies (uv-managed)
- `.github/skills/` — skill scripts for Azure ML integration
- `.github/agents/autoresearch.agent.md` — the custom agent definition

## Azure ML
- Training jobs run on a remote AML compute cluster
- The environment uses `ghcr.io/astral-sh/uv:python3.11-bookworm`
- Metrics are logged via MLflow (captured automatically by AML)
- The job command is: `uv sync && uv run train.py`

## Conventions
- One experiment change at a time
- Always preserve the MLflow logging section in train.py
- Commit accepted experiments with `experiment: <description>`
