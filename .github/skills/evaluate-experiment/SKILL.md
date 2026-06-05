---
name: evaluate-experiment
description: >
  Guidance for evaluating experiment results and deciding whether to keep
  or revert changes. Use this after checking job status to make accept/reject
  decisions.
---

## Evaluating an Experiment

After retrieving metrics from a completed job, follow this decision process:

### Accept (keep the change)
- `val_accuracy` improved over the previous best result
- Commit the change with: `experiment: <short description of what changed>`

### Reject (revert the change)
- `val_accuracy` did not improve, or the job failed
- Revert `training/train.py` to its previous state
- Log what you tried so you don't repeat it

### Tracking
Keep a mental record of:
- Baseline val_accuracy (first run, no changes)
- Best val_accuracy achieved so far
- What changes worked and what didn't

### When to stop
- You've run 5 experiments
- val_accuracy exceeds 0.95 (diminishing returns)
- 3 consecutive experiments show no improvement (you've likely plateaued)
