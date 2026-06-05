"""
Foundry Hosted Agent — AutoResearch (Background Worker Architecture).

Thin HTTP handler that routes user messages to a background research worker.
All heavy lifting (LLM calls, job submission, polling) happens in the worker
with no timeout pressure.
"""

import asyncio
import logging
import os

from azure.ai.agentserver.responses import (
    CreateResponse,
    ResponseContext,
    ResponsesAgentServerHost,
    TextResponse,
)

from config import get_settings
from state import SharedState, WorkerStatus
from tools.aml_tools import AMLTools
from tools.git_tools import GitTools
from worker import run_research

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _build_store():
    """Use InMemoryResponseProvider to avoid Foundry storage auth issues."""
    from azure.ai.agentserver.responses.store._memory import InMemoryResponseProvider
    return InMemoryResponseProvider()


app = ResponsesAgentServerHost(store=_build_store())

# Shared state — lives for the lifetime of the container
state = SharedState()

# Background task reference
_worker_task: asyncio.Task | None = None

# Lazy tool initialization
_git: GitTools | None = None
_aml: AMLTools | None = None


def _get_tools():
    global _git, _aml
    if _git is None:
        settings = get_settings()
        _git = GitTools(settings.github_token, settings.github_repo)
        _aml = AMLTools(
            settings.subscription_id,
            settings.resource_group,
            settings.aml_workspace_name,
            settings.aml_compute_name,
            settings.aml_environment_name,
            settings.github_token,
            settings.github_repo,
        )
    return _git, _aml


# ── Intent Classification (simple keyword matching) ───────────────

def classify_intent(text: str) -> str:
    """Classify user message into an action. No LLM needed."""
    t = text.lower().strip()

    if any(kw in t for kw in ["start", "improve", "optimize", "run experiment", "begin", "go"]):
        if state.status == WorkerStatus.RUNNING:
            return "already_running"
        return "start"

    if any(kw in t for kw in ["status", "progress", "what's happening", "update", "how"]):
        return "status"

    if any(kw in t for kw in ["result", "history", "experiment", "best", "check"]):
        return "results"

    if any(kw in t for kw in ["stop", "pause", "halt", "cancel"]):
        return "stop"

    if any(kw in t for kw in ["resume", "continue"]):
        return "resume"

    if "accept" in t or "merge" in t:
        return "accept"

    if "reject" in t or "discard" in t:
        return "reject"

    if "reset" in t or "clear" in t or "new session" in t:
        return "reset"

    if t == "ping":
        return "ping"

    if state.status == WorkerStatus.RUNNING:
        return "status"
    return "start"


# ── Handler ───────────────────────────────────────────────────────

@app.response_handler
async def handler(
    request: CreateResponse,
    context: ResponseContext,
    _cancellation_signal: asyncio.Event,
):
    """Handle incoming requests — fast routing, no LLM calls."""
    global _worker_task

    try:
        user_input = None
        try:
            user_input = await context.get_input_text()
        except Exception:
            if hasattr(request, 'input') and request.input:
                if isinstance(request.input, str):
                    user_input = request.input
                elif isinstance(request.input, list):
                    for item in request.input:
                        if hasattr(item, 'content'):
                            user_input = str(item.content)
                            break

        if not user_input:
            user_input = "start"

        logger.info(f"Handler got: {user_input[:100]}")
        intent = classify_intent(user_input)
        logger.info(f"Intent: {intent}")

        match intent:
            case "ping":
                reply = "pong — agent is alive"

            case "start":
                git, aml = _get_tools()
                state.reset()
                state.goal = user_input
                _worker_task = asyncio.create_task(run_research(state, git, aml))
                reply = (
                    "Research started. I'll autonomously run experiments to improve val_accuracy.\n\n"
                    "Ask me for **status** at any time, or say **stop** to pause.\n\n"
                    "I'll try up to 5 experiments, accepting improvements and rejecting regressions automatically."
                )

            case "already_running":
                reply = f"Research is already running.\n\n{state.summary()}"

            case "status":
                reply = state.summary()

            case "results":
                if not state.experiments:
                    reply = "No experiments have been run yet. Say **start** to begin research."
                else:
                    reply = state.summary()

            case "stop":
                if state.status == WorkerStatus.RUNNING:
                    state._stop_event.set()
                    state.status = WorkerStatus.PAUSED
                    reply = "Stopping after current step completes.\n\n" + state.summary()
                else:
                    reply = "No research is currently running."

            case "resume":
                if state.status == WorkerStatus.PAUSED and state.experiments:
                    git, aml = _get_tools()
                    state._stop_event.clear()
                    _worker_task = asyncio.create_task(run_research(state, git, aml))
                    reply = "Resuming research..."
                else:
                    reply = "Nothing to resume. Say **start** to begin a new research session."

            case "accept":
                best = state.best_experiment
                if best and best.accepted is None and best.branch != "main":
                    git, _ = _get_tools()
                    try:
                        git.merge_branch(best.branch)
                        best.accepted = True
                        reply = f"Merged `{best.branch}` (val_accuracy={best.val_accuracy:.4f}) into main."
                    except Exception as e:
                        reply = f"Failed to merge: {e}"
                else:
                    reply = "No pending experiment to accept."

            case "reject":
                pending = [e for e in state.experiments if e.accepted is None and e.branch != "main"]
                if pending:
                    exp = pending[-1]
                    git, _ = _get_tools()
                    git.delete_branch(exp.branch)
                    exp.accepted = False
                    reply = f"Rejected `{exp.branch}`."
                else:
                    reply = "No pending experiment to reject."

            case "reset":
                if state.status == WorkerStatus.RUNNING:
                    state._stop_event.set()
                state.reset()
                reply = "Session cleared. Say **start** to begin new research."

            case _:
                reply = state.summary() if state.experiments else "Say **start** to begin research."

    except Exception as e:
        logger.exception("Handler error")
        reply = f"Error: {type(e).__name__}: {e}"

    return TextResponse(context, request, text=reply)


# ── Entrypoint ────────────────────────────────────────────────────

app.run()
