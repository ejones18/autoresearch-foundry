"""
Azure ML tools — submit training jobs and retrieve results.

Each experiment is an AML command job sourcing code from a git branch.
"""

import os
import tempfile
import time

import requests
from azure.ai.ml import MLClient, command
from azure.ai.ml.constants import AssetTypes
from azure.identity import ManagedIdentityCredential


class AMLTools:
    def __init__(
        self,
        subscription_id: str,
        resource_group: str,
        workspace_name: str,
        compute_name: str,
        environment_name: str,
        github_token: str = "",
        github_repo: str = "",
    ):
        self._ml_client = MLClient(
            credential=ManagedIdentityCredential(client_id=os.environ.get("AZURE_CLIENT_ID")),
            subscription_id=subscription_id,
            resource_group_name=resource_group,
            workspace_name=workspace_name,
        )
        self._compute_name = compute_name
        self._environment_name = environment_name
        self._github_token = github_token
        self._github_repo = github_repo
        self._active_job: str | None = None

    def submit_job(self, branch_name: str, hyperparameters: dict | None = None) -> str | dict:
        """Submit a training job that sources code from the given git branch."""
        if self._active_job:
            existing = self._ml_client.jobs.get(self._active_job)
            if existing.status in ("Running", "Queued", "Preparing", "Starting"):
                return f"ERROR: Job '{self._active_job}' is still {existing.status}. Wait for it to finish."

        code_dir = self._download_training_code(branch_name)

        timestamp = int(time.time())
        job_name = f"autoresearch-{branch_name.replace('/', '-')}-{timestamp}"

        tags = {"branch": branch_name, "source": "foundry-agent"}
        if hyperparameters:
            for k, v in hyperparameters.items():
                tags[k] = str(v)

        job = command(
            name=job_name,
            display_name=job_name,
            experiment_name="autoresearch",
            code=code_dir,
            command="set -o pipefail && uv sync && uv run train.py",
            environment=f"{self._environment_name}@latest",
            compute=self._compute_name,
            tags=tags,
        )

        submitted = self._ml_client.jobs.create_or_update(job)
        self._active_job = submitted.name
        return {"job_name": submitted.name, "branch": branch_name, "status": "submitted"}

    def _download_training_code(self, branch_name: str) -> str:
        """Download the training/ folder from GitHub into a temp directory."""
        headers = {}
        if self._github_token:
            headers["Authorization"] = f"token {self._github_token}"

        api_url = f"https://api.github.com/repos/{self._github_repo}/contents/training?ref={branch_name}"
        resp = requests.get(api_url, headers=headers, timeout=30)
        resp.raise_for_status()

        tmp_dir = tempfile.mkdtemp(prefix="autoresearch_")
        for item in resp.json():
            if item["type"] == "file":
                file_resp = requests.get(item["download_url"], headers=headers, timeout=30)
                file_resp.raise_for_status()
                with open(os.path.join(tmp_dir, item["name"]), "w") as f:
                    f.write(file_resp.text)
        return tmp_dir

    def get_job_result(self, job_name: str) -> dict:
        """Check job status and return results if completed."""
        job = self._ml_client.jobs.get(job_name)

        if job.status in ("Running", "Queued", "Preparing", "Starting"):
            return {
                "status": job.status,
                "branch": job.tags.get("branch", "unknown"),
                "message": f"Job is still {job.status}.",
            }

        if job.status != "Completed":
            return {
                "status": job.status,
                "branch": job.tags.get("branch", "unknown"),
                "val_accuracy": None,
                "error": getattr(job, "error", None),
            }

        if self._active_job == job_name:
            self._active_job = None

        metrics = self._get_job_metrics(job_name)
        return {
            "status": "completed",
            "branch": job.tags.get("branch", "unknown"),
            "val_accuracy": metrics.get("val_accuracy"),
            "train_accuracy": metrics.get("train_accuracy"),
            "training_seconds": metrics.get("training_seconds"),
        }

    def get_all_experiment_metrics(self) -> list[dict]:
        """Get metrics from all autoresearch experiment jobs."""
        jobs = self._ml_client.jobs.list()
        results = []
        for job in jobs:
            if job.experiment_name != "autoresearch":
                continue
            if job.status == "Completed":
                metrics = self._get_job_metrics(job.name)
                results.append({
                    "job_name": job.name,
                    "branch": job.tags.get("branch", "unknown"),
                    "val_accuracy": metrics.get("val_accuracy"),
                    "train_accuracy": metrics.get("train_accuracy"),
                    "training_seconds": metrics.get("training_seconds"),
                    "display_name": job.display_name,
                    "created": str(job.creation_context.created_at),
                })
        return sorted(results, key=lambda x: x.get("val_accuracy") or 0, reverse=True)

    def _get_job_metrics(self, job_name: str) -> dict:
        """Retrieve metrics — tries mlflow first, falls back to stdout parsing."""
        try:
            import mlflow
            mlflow.set_tracking_uri(self._ml_client.workspaces.get(
                self._ml_client.workspace_name
            ).mlflow_tracking_uri)
            run = mlflow.get_run(job_name)
            if run and run.data.metrics:
                return dict(run.data.metrics)
        except Exception:
            pass

        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                self._ml_client.jobs.download(job_name, download_path=tmp_dir)
                log_path = os.path.join(tmp_dir, job_name, "user_logs", "std_log.txt")
                if not os.path.exists(log_path):
                    log_path = os.path.join(tmp_dir, "user_logs", "std_log.txt")
                if not os.path.exists(log_path):
                    return {}

                with open(log_path, "r") as f:
                    lines = f.readlines()

            metrics = {}
            for line in lines:
                line = line.strip()
                if line.startswith("val_accuracy:"):
                    metrics["val_accuracy"] = float(line.split()[1])
                elif line.startswith("train_accuracy:"):
                    metrics["train_accuracy"] = float(line.split()[1])
                elif line.startswith("training_seconds:"):
                    metrics["training_seconds"] = float(line.split()[1])
            return metrics
        except Exception:
            return {}
