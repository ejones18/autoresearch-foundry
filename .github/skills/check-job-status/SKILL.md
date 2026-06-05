---
name: check-job-status
description: >
  Check the status and metrics of an Azure ML training job. Use this skill
  to poll a running job until it completes and retrieve val_accuracy metrics.
allowed-tools: shell
---

Check an Azure ML job status by running:

```
python .github/skills/check-job-status/check_job.py <job_name>
```

The script checks the job status and returns metrics when complete.

**Output format on completion:**
```
STATUS=Completed
val_accuracy=0.8542
train_accuracy=0.8901
training_seconds=45.2
```

**Output when still running:**
```
STATUS=Running
```

**Polling strategy:**
If the job is still running, wait 30 seconds and check again. Repeat until
the job completes or fails (up to 10 minutes).
