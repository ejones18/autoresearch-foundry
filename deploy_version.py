"""
Deploy a new agent version to Foundry.

Usage:
    1. Build and push your container image to ACR.
    2. Update IMAGE_DIGEST below with the new image reference.
    3. Run: python deploy_version.py

Prerequisites:
    - Azure CLI logged in (`az login`)
    - Access to the Foundry project
"""

import json
import subprocess

# ── Configuration (update these for your environment) ─────────────
AI_SERVICES_ENDPOINT = "https://<your-ai-account>.services.ai.azure.com"
PROJECT_NAME = "<your-project-name>"
AGENT_NAME = "<your-agent-name>"
ACR_IMAGE = "<your-acr>.azurecr.io/<your-image>@sha256:<digest>"

ENVIRONMENT_VARIABLES = {
    "AML_COMPUTE_NAME": "<your-compute>",
    "AML_WORKSPACE_NAME": "<your-aml-workspace>",
    "AZURE_CLIENT_ID": "<managed-identity-client-id>",
    "AZURE_OPENAI_DEPLOYMENT": "gpt-4o",
    "AZURE_OPENAI_ENDPOINT": f"{AI_SERVICES_ENDPOINT}/api/projects/{PROJECT_NAME}",
    "AZURE_RESOURCE_GROUP": "<your-resource-group>",
    "AZURE_SUBSCRIPTION_ID": "<your-subscription-id>",
    "GITHUB_REPO": "<owner>/<repo>",
}
# ──────────────────────────────────────────────────────────────────

body = json.dumps({
    "definition": {
        "kind": "hosted",
        "container_protocol_versions": [{"protocol": "responses", "version": "1.0.0"}],
        "image": ACR_IMAGE,
        "cpu": "1.0",
        "memory": "2Gi",
        "environment_variables": ENVIRONMENT_VARIABLES,
    }
})

url = f"{AI_SERVICES_ENDPOINT}/api/projects/{PROJECT_NAME}/agents/{AGENT_NAME}/versions?api-version=2025-05-15-preview"

r = subprocess.run(
    ["cmd", "/c", "az", "rest", "--method", "POST",
     "--url", url,
     "--headers", "Content-Type=application/json",
     "--body", body,
     "--resource", "https://ai.azure.com"],
    capture_output=True, text=True
)

if r.stdout:
    d = json.loads(r.stdout)
    print(f"Version: {d.get('version')}, Status: {d.get('status')}")
else:
    print(f"Error: {r.stderr[:500]}")
