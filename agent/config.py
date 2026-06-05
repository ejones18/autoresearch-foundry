"""Configuration loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    github_token: str
    github_repo: str
    subscription_id: str
    resource_group: str
    aml_workspace_name: str
    aml_compute_name: str
    aml_environment_name: str


def get_settings() -> Settings:
    return Settings(
        github_token=os.environ["GITHUB_TOKEN"],
        github_repo=os.environ["GITHUB_REPO"],
        subscription_id=os.environ["AZURE_SUBSCRIPTION_ID"],
        resource_group=os.environ["AZURE_RESOURCE_GROUP"],
        aml_workspace_name=os.environ["AML_WORKSPACE_NAME"],
        aml_compute_name=os.environ.get("AML_COMPUTE_NAME", "cpu-cluster"),
        aml_environment_name=os.environ.get("AML_ENVIRONMENT_NAME", "autoresearch-train"),
    )
