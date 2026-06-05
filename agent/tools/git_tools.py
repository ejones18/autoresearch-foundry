"""
Git tools — interact with GitHub via the REST API (PyGithub).

Handles branching, committing modified train.py, merging, and cleanup.
"""

import time
from github import Github, GithubException


class GitTools:
    def __init__(self, token: str, repo_name: str):
        self._gh = Github(token)
        self._repo = self._gh.get_repo(repo_name)

    def read_file(self, path: str, branch: str = "main") -> str:
        """Read a file from the repo at a given branch."""
        contents = self._repo.get_contents(path, ref=branch)
        return contents.decoded_content.decode("utf-8")

    def create_experiment_branch(
        self, train_py_content: str, description: str, pyproject_toml_content: str | None = None
    ) -> str:
        """Create a new branch with a modified train.py (and optionally pyproject.toml)."""
        branch_name = f"experiment/{int(time.time())}"

        main_ref = self._repo.get_git_ref("heads/main")
        self._repo.create_git_ref(
            ref=f"refs/heads/{branch_name}",
            sha=main_ref.object.sha,
        )

        contents = self._repo.get_contents("training/train.py", ref=branch_name)
        self._repo.update_file(
            path="training/train.py",
            message=f"experiment: {description}",
            content=train_py_content,
            sha=contents.sha,
            branch=branch_name,
        )

        if pyproject_toml_content:
            pyproject = self._repo.get_contents("training/pyproject.toml", ref=branch_name)
            self._repo.update_file(
                path="training/pyproject.toml",
                message=f"deps: {description}",
                content=pyproject_toml_content,
                sha=pyproject.sha,
                branch=branch_name,
            )

        return branch_name

    def merge_branch(self, branch_name: str) -> None:
        """Squash-merge an experiment branch into main."""
        pr = self._repo.create_pull(
            title=f"Accept: {branch_name}",
            head=branch_name,
            base="main",
            body="Automated merge — experiment improved val_accuracy.",
        )
        pr.merge(merge_method="squash")

    def delete_branch(self, branch_name: str) -> None:
        """Delete a rejected experiment branch."""
        try:
            self._repo.get_git_ref(f"heads/{branch_name}").delete()
        except GithubException:
            pass

    def list_experiment_branches(self) -> list[str]:
        """List all open experiment branches."""
        branches = self._repo.get_branches()
        return [b.name for b in branches if b.name.startswith("experiment/")]
