"""
Background research worker — runs autonomously with no timeout pressure.

Reads code → plans changes via LLM → creates branches → submits jobs →
polls for completion → evaluates → decides next step → repeats.
"""

import asyncio
import json
import logging
import os

from azure.ai.projects import AIProjectClient
from azure.identity import ManagedIdentityCredential

from state import SharedState, WorkerStatus, Experiment
from tools.aml_tools import AMLTools
from tools.git_tools import GitTools

logger = logging.getLogger(__name__)

MAX_EXPERIMENTS = 5
POLL_INTERVAL = 30  # seconds between job status checks

SYSTEM_PROMPT = """\
You are an autonomous AI research agent optimizing a training script (train.py) \
to maximize validation accuracy (val_accuracy). Training must complete in 60s on CPU.

You will be given:
- The current train.py code
- The current pyproject.toml (dependencies)
- Results of all previous experiments

Your task: output a JSON object with your next action. Respond ONLY with valid JSON, no markdown.

If this is the FIRST experiment (no history yet), run the baseline:
{
  "action": "baseline",
  "reasoning": "Establishing baseline metrics from current main branch"
}

If you want to run a new experiment with code changes:
{
  "action": "experiment",
  "description": "Short description of the change",
  "train_py": "<the COMPLETE modified train.py as raw Python - NO markdown fences, NO ```python, just the code>",
  "pyproject_toml": null,
  "reasoning": "Why this change should improve val_accuracy"
}
Set pyproject_toml to the full file content ONLY if you are adding new dependencies. Otherwise null.

IMPORTANT: The train_py field must contain ONLY valid Python source code. Do NOT wrap it in markdown.
Do NOT include ```python or ``` markers. Just raw .py file content.

If you want to stop (no more ideas or target reached):
{
  "action": "stop",
  "reasoning": "Why stopping"
}

## Constraints:
- Allowed packages: xgboost, scikit-learn, numpy, pandas, scipy, lightgbm, optuna, catboost.
- NO deep learning (PyTorch, TensorFlow, Keras, JAX) — must finish in 60s on CPU.
- Always preserve the "# ── MLflow Logging (DO NOT REMOVE)" section at the end of train.py.
- Make ONE change at a time so you can attribute improvements.
- Be systematic: hyperparameters first, then feature engineering, then model variants.
"""


def _get_llm_client():
    """Get OpenAI client via AIProjectClient."""
    endpoint = os.environ["AZURE_OPENAI_ENDPOINT"]
    client_id = os.environ.get("AZURE_CLIENT_ID")
    credential = ManagedIdentityCredential(client_id=client_id)
    project = AIProjectClient(endpoint=endpoint, credential=credential)
    return project.get_openai_client()


def _sanitize_code(code: str) -> str:
    """Strip markdown fences if the LLM accidentally wrapped the code."""
    code = code.strip()
    if code.startswith("```python"):
        code = code[len("```python"):]
    elif code.startswith("```"):
        code = code[3:]
    if code.endswith("```"):
        code = code[:-3]
    return code.strip()


def _build_prompt(code: str, pyproject: str, experiments: list[Experiment]) -> str:
    """Build the user message with current state."""
    parts = []

    parts.append("## Current train.py (raw source):\n" + code)
    parts.append("\n## Current pyproject.toml (raw source):\n" + pyproject)

    if experiments:
        parts.append("\n## Experiment History:")
        for i, exp in enumerate(experiments, 1):
            status = f"val_accuracy={exp.val_accuracy:.4f}" if exp.val_accuracy else f"status={exp.status}"
            parts.append(f"  {i}. {exp.description} [{status}]")
    else:
        parts.append("\n## No experiments run yet. Start with a baseline from main.")

    parts.append("\n## What is your next experiment? Respond with JSON only.")
    return "\n".join(parts)


async def run_research(state: SharedState, git: GitTools, aml: AMLTools):
    """
    Main autonomous research loop. Runs in the background with no timeout.
    Modifies shared state as it progresses.
    """
    client = _get_llm_client()
    deployment = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

    state.status = WorkerStatus.RUNNING
    state.log("Research started")

    try:
        for exp_num in range(1, MAX_EXPERIMENTS + 1):
            if state._stop_event.is_set():
                state.log("Stopped by user")
                break

            state.current_step = f"Planning experiment {exp_num}/{MAX_EXPERIMENTS}"
            state.log(f"Planning experiment {exp_num}...")

            # 1. Read current code from main
            try:
                code = await asyncio.to_thread(git.read_file, "training/train.py", "main")
                pyproject = await asyncio.to_thread(git.read_file, "training/pyproject.toml", "main")
            except Exception as e:
                state.error = f"Failed to read code: {e}"
                state.log(f"Error reading code: {e}")
                break

            # 2. Ask LLM what to do next
            user_msg = _build_prompt(code, pyproject, state.experiments)
            try:
                response = await asyncio.to_thread(
                    client.chat.completions.create,
                    model=deployment,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                    ],
                    response_format={"type": "json_object"},
                )
                plan = json.loads(response.choices[0].message.content)
            except Exception as e:
                state.error = f"LLM planning failed: {e}"
                state.log(f"Error from LLM: {e}")
                break

            # 3. Handle stop decision
            if plan.get("action") == "stop":
                state.log(f"Agent decided to stop: {plan.get('reasoning', 'no reason')}")
                break

            # 3b. Handle baseline (first run from main, no branch)
            if plan.get("action") == "baseline":
                branch_name = "main"
                description = "baseline (no changes)"
                state.log("Submitting baseline from main")
                train_py = None
                pyproject_new = None
            else:
                # 4. Create experiment branch
                description = plan.get("description", f"experiment {exp_num}")
                train_py = plan.get("train_py")
                pyproject_new = plan.get("pyproject_toml")

            if not train_py and plan.get("action") != "baseline":
                state.log("LLM returned empty train_py, skipping")
                continue

            if train_py:
                # Sanitize and create branch
                train_py = _sanitize_code(train_py)
                state.current_step = f"Creating branch for: {description}"
                try:
                    branch_name = await asyncio.to_thread(
                        git.create_experiment_branch,
                        train_py, description, pyproject_new
                    )
                    state.log(f"Created branch: {branch_name}")
                except Exception as e:
                    state.error = f"Failed to create branch: {e}"
                    state.log(f"Error creating branch: {e}")
                    break

            # 5. Submit AML job
            state.current_step = f"Submitting job for: {description}"
            try:
                result = await asyncio.to_thread(aml.submit_job, branch_name)
                if isinstance(result, str):
                    state.error = result
                    state.log(f"Submit failed: {result}")
                    break
                job_name = result["job_name"]
            except Exception as e:
                state.error = f"Failed to submit job: {e}"
                state.log(f"Error submitting: {e}")
                break

            # Track experiment
            experiment = Experiment(
                branch=branch_name,
                description=description,
                job_name=job_name,
                status="running",
            )
            state.experiments.append(experiment)
            state.log(f"Job submitted: {job_name}")

            # 6. Poll for completion
            state.current_step = f"Waiting for job {job_name}..."
            completed = await _poll_job(state, aml, job_name)

            if not completed:
                experiment.status = "failed"
                state.log(f"Job {job_name} failed or timed out")
                continue

            # 7. Collect metrics
            metrics = await asyncio.to_thread(aml.get_job_result, job_name)
            experiment.status = "completed"
            experiment.val_accuracy = metrics.get("val_accuracy")
            experiment.train_accuracy = metrics.get("train_accuracy")
            experiment.training_seconds = metrics.get("training_seconds")
            state.log(
                f"Experiment complete: {description} → "
                f"val_accuracy={experiment.val_accuracy}"
            )

            # 8. Accept/reject based on best
            best = state.best_experiment
            if best and best == experiment and branch_name != "main":
                try:
                    await asyncio.to_thread(git.merge_branch, branch_name)
                    experiment.accepted = True
                    state.log(f"Merged {branch_name} (new best: {experiment.val_accuracy:.4f})")
                except Exception as e:
                    state.log(f"Merge failed (will continue): {e}")
                    experiment.accepted = None
            elif branch_name != "main":
                try:
                    await asyncio.to_thread(git.delete_branch, branch_name)
                    experiment.accepted = False
                    state.log(f"Rejected {branch_name} (no improvement)")
                except Exception:
                    pass

            await asyncio.sleep(2)

    except Exception as e:
        state.error = f"Unexpected error: {e}"
        state.log(f"Worker crashed: {e}")
        logger.exception("Worker crashed")

    state.status = WorkerStatus.IDLE
    state.current_step = ""
    state.log("Research session complete")


async def _poll_job(state: SharedState, aml: AMLTools, job_name: str) -> bool:
    """Poll until job completes or fails. Returns True if completed."""
    max_polls = 20  # 20 * 30s = 10 minutes max wait
    for i in range(max_polls):
        if state._stop_event.is_set():
            return False

        await asyncio.sleep(POLL_INTERVAL)

        try:
            result = await asyncio.to_thread(aml.get_job_result, job_name)
        except Exception:
            continue

        status = result.get("status", "")
        if status == "completed":
            return True
        elif status in ("Failed", "Canceled"):
            state.log(f"Job {job_name} ended with status: {status}")
            return False

        state.current_step = f"Waiting for {job_name}... ({(i+1)*POLL_INTERVAL}s elapsed)"

    state.log(f"Job {job_name} timed out after {max_polls * POLL_INTERVAL}s")
    return False
