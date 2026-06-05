---
name: submit-aml-job
description: >
  Submit a training job to Azure ML. Use this skill when you need to run
  the training script on remote compute after making changes to train.py.
allowed-tools: shell
---

Submit an Azure ML training job by running:

```
python .github/skills/submit-aml-job/submit_job.py
```

The script submits `training/` as the code directory to the configured AML
compute cluster. It prints the job name on success, which you should capture
for use with the check-job-status skill.

The script reads configuration from environment variables:
- `AZURE_SUBSCRIPTION_ID`
- `AZURE_RESOURCE_GROUP`
- `AML_WORKSPACE_NAME`
- `AML_COMPUTE_NAME`

On success, the script prints: `JOB_NAME=<name>`
On failure, it prints an error message and exits with code 1.
