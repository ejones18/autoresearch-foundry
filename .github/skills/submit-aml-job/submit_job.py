"""Submit a training job to Azure ML."""

import os
import sys
import time

from azure.ai.ml import MLClient, command
from azure.identity import DefaultAzureCredential

subscription_id = os.environ["AZURE_SUBSCRIPTION_ID"]
resource_group = os.environ["AZURE_RESOURCE_GROUP"]
workspace_name = os.environ["AML_WORKSPACE_NAME"]
compute_name = os.environ.get("AML_COMPUTE_NAME", "cpu-cluster")
environment_name = os.environ.get("AML_ENVIRONMENT_NAME", "autoresearch-train")

ml_client = MLClient(
    credential=DefaultAzureCredential(),
    subscription_id=subscription_id,
    resource_group_name=resource_group,
    workspace_name=workspace_name,
)

timestamp = int(time.time())
job_name = f"autoresearch-{timestamp}"

job = command(
    name=job_name,
    display_name=job_name,
    experiment_name="autoresearch",
    code="./training",
    command="set -o pipefail && uv sync && uv run train.py",
    environment=f"{environment_name}@latest",
    compute=compute_name,
    tags={"source": "copilot-cloud-agent"},
)

try:
    submitted = ml_client.jobs.create_or_update(job)
    print(f"JOB_NAME={submitted.name}")
except Exception as e:
    print(f"ERROR: {e}", file=sys.stderr)
    sys.exit(1)
