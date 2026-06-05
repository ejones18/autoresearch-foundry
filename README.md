# AutoResearch Foundry Template

An autonomous AI research agent that iteratively improves ML training scripts. Built on Azure AI Foundry's Hosted Agent platform with a background worker architecture.

## How It Works

1. **You say "start"** — the agent spawns an autonomous background worker
2. **Worker reads your training code** from GitHub (`training/train.py`)
3. **LLM plans an experiment** — proposes changes to improve `val_accuracy`
4. **Creates a branch** on GitHub with the modified code
5. **Submits an Azure ML job** that runs the training script
6. **Polls for completion**, collects metrics
7. **Accepts (merges) or rejects (deletes)** the branch based on results
8. **Repeats** up to 5 experiments per session

Ask for **status** at any time. Say **stop** to pause.

## Architecture

```
┌─────────────────────────────────┐
│   Foundry Hosted Agent (8088)   │
│                                 │
│  app.py ─── keyword router      │  ← HTTP handler (fast, <2s)
│     │                           │
│     └── worker.py               │  ← background asyncio task
│           │                     │
│           ├── LLM (plan)        │
│           ├── GitHub (branch)   │
│           ├── AML (train job)   │
│           └── eval & merge      │
└─────────────────────────────────┘
```

## Prerequisites

- **Azure AI Foundry** project with a hosted agent slot
- **Azure ML workspace** with a compute cluster and registered environment
- **Azure Container Registry** to host the agent image
- **GitHub repo** with a `training/` folder containing `train.py` and `pyproject.toml`
- **Managed Identity** with access to AML, ACR, and the Foundry project

## Quick Start

### 1. Set up your training repo

Your target GitHub repo needs this structure:

```
training/
├── train.py          # Script to optimize (logs val_accuracy via mlflow)
└── pyproject.toml    # Dependencies (uv-based)
```

The training script must log metrics that the agent can read:
```python
import mlflow
mlflow.log_metric("val_accuracy", score)
mlflow.log_metric("train_accuracy", train_score)
mlflow.log_metric("training_seconds", elapsed)
```

### 2. Build and push the container

```bash
docker build -t <your-acr>.azurecr.io/autoresearch-agent:latest .
docker push <your-acr>.azurecr.io/autoresearch-agent:latest
```

### 3. Configure environment variables

The agent needs these env vars (set in `deploy_version.py` or via Foundry portal):

| Variable | Description |
|----------|-------------|
| `AZURE_CLIENT_ID` | Managed identity client ID |
| `AZURE_OPENAI_ENDPOINT` | Foundry project endpoint |
| `AZURE_OPENAI_DEPLOYMENT` | Model deployment name (e.g. `gpt-4o`) |
| `AZURE_SUBSCRIPTION_ID` | Azure subscription |
| `AZURE_RESOURCE_GROUP` | Resource group containing AML workspace |
| `AML_WORKSPACE_NAME` | Azure ML workspace name |
| `AML_COMPUTE_NAME` | Compute cluster for training jobs |
| `AML_ENVIRONMENT_NAME` | Registered AML environment name |
| `GITHUB_TOKEN` | PAT with repo access (set in Dockerfile or at runtime) |
| `GITHUB_REPO` | `owner/repo` format |

### 4. Deploy to Foundry

Update `deploy_version.py` with your values, then:

```bash
az login
python deploy_version.py
```

### 5. Talk to your agent

- **"start"** / **"improve val_accuracy"** — begins autonomous research
- **"status"** — current progress
- **"stop"** — pause after current step
- **"resume"** — continue from where it stopped
- **"accept"** / **"reject"** — manually merge or discard the best experiment
- **"reset"** — clear all state for a new session

## Project Structure

```
├── Dockerfile
├── requirements.txt
├── deploy_version.py         # Script to deploy new versions to Foundry
├── agent/
│   ├── app.py                # HTTP handler (keyword router)
│   ├── worker.py             # Background research loop
│   ├── state.py              # Shared state between handler and worker
│   ├── config.py             # Environment variable loading
│   └── tools/
│       ├── aml_tools.py      # Azure ML job submission & metrics
│       └── git_tools.py      # GitHub branching & merging
```

## Key Design Decisions

- **No LLM in the handler** — keyword classification ensures <2s response times, avoiding Foundry's ~60s gateway timeout
- **Background worker via asyncio** — heavy operations (LLM calls, job polling) run outside the request path
- **ManagedIdentityCredential** — `DefaultAzureCredential` doesn't work reliably in Foundry containers
- **Single experiment at a time** — simpler to reason about, easier to attribute improvements

## License

MIT
