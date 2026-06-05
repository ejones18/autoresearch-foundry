# AutoResearch — Copilot Cloud Agent

An autonomous ML research agent powered by GitHub Copilot Cloud Agent. It iteratively
improves an XGBoost training script by submitting Azure ML jobs, evaluating metrics,
and keeping or reverting changes — all without custom infrastructure.

## How It Works

1. **Assign the `autoresearch` agent to an issue** (e.g. "Improve val_accuracy on the training script")
2. Copilot Cloud Agent spins up in a GitHub Actions environment
3. It reads `training/train.py`, plans a change, edits the file
4. Runs `submit_job.py` to submit an AML training job
5. Polls with `check_job.py` until complete, reads metrics
6. Keeps the change if `val_accuracy` improved, reverts if not
7. Repeats up to 5 experiments, then opens a PR with results

## Architecture

```
┌─────────────────────────────────────────────────┐
│           GitHub Copilot Cloud Agent            │
│         (runs in GitHub Actions, ≤59 min)       │
│                                                 │
│  ┌─────────┐   ┌──────────┐   ┌─────────────┐ │
│  │ Read &  │──→│  Edit    │──→│ Submit AML  │ │
│  │ Plan    │   │ train.py │   │ Job (skill) │ │
│  └─────────┘   └──────────┘   └──────┬──────┘ │
│       ↑                               │        │
│       │         ┌──────────┐          ↓        │
│       └─────────│ Evaluate │←── Poll & Get  │  │
│                 │ (accept/ │    Metrics      │  │
│                 │  revert) │    (skill)      │  │
│                 └──────────┘                    │
└─────────────────────────────────────────────────┘
                        │
                        ↓
              ┌───────────────────┐
              │   Azure ML        │
              │   Compute Cluster │
              │   (runs train.py) │
              └───────────────────┘
```

## No Custom Infrastructure

Unlike the Foundry version, this approach requires **zero** custom containers,
deployments, or hosting. Everything is declarative config in the repo:

| What | Where |
|------|-------|
| Agent behavior | `.github/agents/autoresearch.agent.md` |
| Skills (AML integration) | `.github/skills/submit-aml-job/`, `check-job-status/` |
| Environment setup | `.github/workflows/copilot-setup-steps.yml` |
| Repo context | `.github/copilot-instructions.md` |
| Training script | `training/train.py` |

## Prerequisites

- **GitHub Copilot** (Pro, Pro+, Business, or Enterprise plan)
- **Copilot Cloud Agent** enabled for the repo/org
- **Azure ML workspace** with a compute cluster and registered environment
- **Azure Service Principal** with Contributor on the AML workspace

## Setup

### 1. Configure Agents secrets

Go to **Repo Settings → Secrets and variables → Agents** and add:

| Secret | Value |
|--------|-------|
| `AZURE_SUBSCRIPTION_ID` | Your Azure subscription ID |
| `AZURE_RESOURCE_GROUP` | Resource group containing AML workspace |
| `AML_WORKSPACE_NAME` | Azure ML workspace name |
| `AML_COMPUTE_NAME` | Compute cluster name |
| `AML_ENVIRONMENT_NAME` | Registered AML environment name |
| `AZURE_TENANT_ID` | Azure AD tenant ID |
| `AZURE_CLIENT_ID` | Service principal app/client ID |
| `AZURE_CLIENT_SECRET` | Service principal secret |

### 2. Register the AML environment

The training jobs expect an environment with `uv` pre-installed:

```bash
az ml environment create --file infra/environment.yml \
  --resource-group <rg> --workspace-name <ws>
```

Or use the provided definition:
```yaml
$schema: https://azuremlschemas.azureedge.net/latest/environment.schema.json
name: autoresearch-train
version: "1"
image: ghcr.io/astral-sh/uv:python3.11-bookworm
os_type: linux
```

### 3. Use the agent

- **From an issue:** Assign the `autoresearch` agent to any issue asking to improve the training script
- **From the Agents panel:** Select `autoresearch` from the dropdown and give it a prompt
- **From VS Code:** Use the cloud agent with the `autoresearch` custom agent

## Project Structure

```
├── .github/
│   ├── agents/
│   │   └── autoresearch.agent.md       # Custom agent definition
│   ├── skills/
│   │   ├── submit-aml-job/
│   │   │   ├── SKILL.md
│   │   │   └── submit_job.py
│   │   ├── check-job-status/
│   │   │   ├── SKILL.md
│   │   │   └── check_job.py
│   │   └── evaluate-experiment/
│   │       └── SKILL.md
│   ├── workflows/
│   │   └── copilot-setup-steps.yml     # Pre-install Python, az cli, deps
│   └── copilot-instructions.md         # Repo context for Copilot
├── training/
│   ├── train.py                         # The script being optimized
│   └── pyproject.toml                   # Dependencies
└── README.md
```

## Governance Benefits

- **Model governance:** Org admins control which LLMs are available via Copilot policies
- **No secrets in code:** All credentials live in GitHub's Agents secrets store
- **Audit trail:** Every action is visible in Copilot session logs
- **Org-level control:** Admins can enable/disable the agent, set runner types, configure firewall rules

## License

MIT
