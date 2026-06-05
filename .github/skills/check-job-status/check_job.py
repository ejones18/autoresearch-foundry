"""Check Azure ML job status and retrieve metrics."""

import os
import sys
import tempfile

from azure.ai.ml import MLClient
from azure.identity import DefaultAzureCredential

if len(sys.argv) < 2:
    print("Usage: check_job.py <job_name>", file=sys.stderr)
    sys.exit(1)

job_name = sys.argv[1]

subscription_id = os.environ["AZURE_SUBSCRIPTION_ID"]
resource_group = os.environ["AZURE_RESOURCE_GROUP"]
workspace_name = os.environ["AML_WORKSPACE_NAME"]

ml_client = MLClient(
    credential=DefaultAzureCredential(),
    subscription_id=subscription_id,
    resource_group_name=resource_group,
    workspace_name=workspace_name,
)

job = ml_client.jobs.get(job_name)

if job.status in ("Running", "Queued", "Preparing", "Starting"):
    print(f"STATUS={job.status}")
    sys.exit(0)

if job.status != "Completed":
    print(f"STATUS={job.status}")
    if hasattr(job, "error") and job.error:
        print(f"ERROR={job.error}")
    sys.exit(1)

# Job completed — get metrics
print("STATUS=Completed")

# Try mlflow first
try:
    import mlflow

    mlflow.set_tracking_uri(
        ml_client.workspaces.get(workspace_name).mlflow_tracking_uri
    )
    run = mlflow.get_run(job_name)
    if run and run.data.metrics:
        for key, value in run.data.metrics.items():
            print(f"{key}={value}")
        sys.exit(0)
except Exception:
    pass

# Fallback: parse stdout logs
try:
    with tempfile.TemporaryDirectory() as tmp_dir:
        ml_client.jobs.download(job_name, download_path=tmp_dir)
        log_path = os.path.join(tmp_dir, job_name, "user_logs", "std_log.txt")
        if not os.path.exists(log_path):
            log_path = os.path.join(tmp_dir, "user_logs", "std_log.txt")
        if not os.path.exists(log_path):
            print("WARNING=No logs found")
            sys.exit(0)

        with open(log_path, "r") as f:
            for line in f:
                line = line.strip()
                if any(
                    line.startswith(k)
                    for k in ("val_accuracy:", "train_accuracy:", "training_seconds:")
                ):
                    key, val = line.split(":", 1)
                    print(f"{key.strip()}={val.strip()}")
except Exception as e:
    print(f"WARNING=Could not retrieve metrics: {e}")
