"""Pydantic mirrors of DP `/v1/tasks` request/response models.

Extra fields are tolerated so API additions don't break the SDK.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from ag_ui.core import Message
from pydantic import BaseModel, ConfigDict, Field

from introspection_sdk.schemas.agui import ResumeEntry

__all__ = [
    "AgentInfo",
    "Browser",
    "OpenTaskKind",
    "OpenTaskStatus",
    "Task",
    "TaskCancelMode",
    "TaskCancelRequest",
    "TaskCancelResponse",
    "TaskCreateRequest",
    "TaskCreateResponse",
    "TaskFileRef",
    "TaskKind",
    "TaskPrompt",
    "TaskRepoRequest",
    "TaskRun",
    "TaskRunCreateRequest",
    "TaskRunKind",
    "TaskRunResponse",
    "TaskRunResumeRequest",
    "TaskStatus",
]


class ApiModel(BaseModel):
    """Extra fields are tolerated so API additions don't break the SDK."""

    model_config = ConfigDict(extra="allow")


class TaskKind(StrEnum):
    """The execution shape of a task.

    ``AGENT`` boots the runtime-agent image and runs an interactive LLM agent;
    ``EVAL`` is the same shape run as an evaluation trial, admitted and
    governed apart from production conversations; ``SIMULATE`` is the same
    shape run against a simulated user, admitted like ``EVAL`` and kept out
    of observations and patterns; ``PROCESS`` runs a one-shot baked script and reports through the same
    completion path. This replaced the retired ``TaskMode``: there are no task
    modes any more — every agent task is a conversation, and the recipe agent
    is selected by ``agent_name``.
    """

    AGENT = "agent"
    EVAL = "eval"
    SIMULATE = "simulate"
    PROCESS = "process"


class TaskStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    AWAITING_USER = "awaiting_user"
    IDLE = "idle"
    COMPLETED = "completed"
    FAILED = "failed"
    FINISHING = "finishing"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"


OpenTaskStatus = Annotated[TaskStatus | str, Field(union_mode="left_to_right")]
OpenTaskKind = Annotated[TaskKind | str, Field(union_mode="left_to_right")]


class AgentInfo(ApiModel):
    sandbox_status: str | None = None
    session_id: str | None = None


class Task(ApiModel):
    id: UUID
    org_id: UUID
    project_id: UUID
    created_at: datetime
    updated_at: datetime
    title: str | None = None
    display_index: int | None = None
    kind: OpenTaskKind = TaskKind.AGENT
    status: OpenTaskStatus = TaskStatus.PENDING
    member_id: UUID | None = None
    routine_id: UUID | None = None
    runtime_id: UUID | None = None
    runtime_group_id: UUID | None = None
    is_archived: bool = False
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_user_message_at: datetime | None = None
    metadata: dict[str, Any] | None = None
    conversation_metadata: dict[str, str] | None = None
    agent: AgentInfo | None = None
    tags: list[str] = []
    """``key:value`` grouping tags stamped on this task."""
    parent_task_id: UUID | None = None
    """The agent's task that started this one, for a ``browser`` task."""


class Browser(ApiModel):
    """A browser opened for one person to sign in to a website with."""

    id: UUID
    live_view_url: str = Field(repr=False)
    """A page to show that person in a frame. Whoever holds the URL can use
    the browser: give it to them alone, and keep it out of logs."""
    expires_at: datetime
    """When the page stops opening."""


class TaskFileRef(ApiModel):
    """A reference to an already-uploaded file, attached to a task.

    Bytes go through ``POST /v1/files`` first (``runner.files.upload`` /
    ``create_text``); a task only ever carries the reference.

    ``name`` is optional — omit it and the file is mounted under its own name.
    Supply it only to override: rename, or nest it in a subdirectory
    (``"specs/senior-jd.pdf"``). When supplied it must be relative and must not
    traverse outside the task's files directory.
    """

    id: str
    name: str | None = None
    size_bytes: int | None = None


class TaskRepoRequest(ApiModel):
    """One ``repositories[]`` entry: a repository plus the state to clone it at.

    The recipe's ``runtime.github.repositories`` grant decides what a runtime
    MAY clone; this decides what a task DOES clone, and at what ref. An entry
    outside the grant is dropped by the server, never a launch failure.
    """

    repo: str = Field(description='Registered repository slug, "owner/name".')
    ref: str | None = Field(
        default=None,
        description=(
            "Branch, tag, or full 40-character commit sha to check out. Omitted "
            "uses the repository's default branch — the clone takes the remote's "
            "HEAD, so nothing is stored or has to be kept in sync. An abbreviated sha "
            "is read as a branch name, so the clone fails and the repo is dropped."
        ),
    )
    depth: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Shallow-clone depth; 0 clones full history. Omitted uses the "
            "platform default."
        ),
    )


class TaskCreateRequest(ApiModel):
    # Task creation through a Runner gets its Runtime authority from the
    # Runner credential. Keep response models forward-compatible, but do not
    # forward undeclared create fields such as the browser-only `runtime_id`.
    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    prompt: str | None = None
    agent_name: str | None = Field(
        default=None,
        description=(
            "Recipe agent to run; omit for the recipe default "
            "(agents/agent.yaml)."
        ),
    )
    repositories: list[TaskRepoRequest] | None = Field(
        default=None,
        description=(
            "Workspace repositories to clone into the sandbox's "
            "workspace/repos/ before the first turn. No count limit — the "
            "server refuses a statically wrong list (duplicate slugs, folder "
            "collisions), not a long one."
        ),
    )
    metadata: dict[str, Any] | None = None
    conversation_metadata: dict[str, str] | None = Field(
        default=None,
        description=(
            "Immutable, filter-only metadata stamped onto every span in the "
            "conversation. Keys and values are validated by the server."
        ),
    )
    files: list[TaskFileRef] | None = Field(
        default=None,
        description=(
            "Files to attach to this task. Materialized into the agent's "
            "workspace and announced to it before the first turn runs. "
            "Equivalent to setting metadata.conversation_files.uploads, which "
            "stays supported; prefer this field."
        ),
    )
    idle_timeout_seconds: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Override the interactive idle window (seconds) before the "
            "sandbox is torn down. 0 tears down as soon as it's provisioned; "
            "omit to use the deployment default. Clamped to the task timeout."
        ),
    )
    kind: TaskKind | None = Field(
        default=None,
        description=(
            "Execution shape: omit for an agent conversation, or `eval` to "
            "run the task as an evaluation trial. `process` is rejected."
        ),
    )
    commands: bool | None = Field(
        default=None,
        description=(
            "Accept commands (exec, upload, download) on "
            "/v1/tasks/{id}/commands for this evaluation trial. Requires "
            "`kind: eval`."
        ),
    )
    fork_share_id: str | None = Field(
        default=None,
        description=(
            "Fork from a shared conversation: the /v1/shares grant id for the "
            "source conversation. Its presence makes this create a fork — the "
            "server seeds the new task with that conversation's history, read via "
            "the share (the permissions boundary). A share with "
            "visible_from set cannot seed a fork (409)."
        ),
    )


class TaskPrompt(ApiModel):
    text: str = Field(min_length=1)
    images: list[str] | None = None


class TaskRunKind(StrEnum):
    PROMPT = "prompt"
    STEER = "steer"


class TaskRunCreateRequest(ApiModel):
    prompt: TaskPrompt | None = None
    kind: TaskRunKind | None = None
    metadata: dict[str, Any] | None = None
    files: list[TaskFileRef] | None = Field(
        default=None,
        description=(
            "Files to attach to this turn — the way to add a file "
            "mid-conversation. The agent's workspace is built once when its "
            "sandbox starts, so a file attached on a later turn is "
            "materialized into the running sandbox before that turn executes, "
            "and joins the task's set so a restart replays it. Re-sending a "
            "file the task already carries is a no-op. Not accepted alongside "
            "resume."
        ),
    )
    messages: list[Message] | None = Field(
        default=None,
        description=(
            "AG-UI messages that open the conversation, in place of `prompt`. "
            "Every message but the last is loaded into the session without a "
            "model call; the last, which must be a user message, runs as this "
            "turn's prompt. Only accepted while the task's conversation is "
            "empty."
        ),
    )


class TaskRunResumeRequest(ApiModel):
    resume: list[ResumeEntry]


class TaskRun(ApiModel):
    id: str
    task_id: UUID
    status: OpenTaskStatus
    error: str | None = None
    """Why the run failed; set only on a failed run."""
    completion_reason: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TaskCreateResponse(ApiModel):
    task: Task
    run: TaskRun
    browser: Browser | None = None
    """The page to sign in on, for a website sign-in alone."""


class TaskRunResponse(ApiModel):
    run: TaskRun


class TaskCancelResponse(ApiModel):
    id: str


class TaskCancelMode(StrEnum):
    ABORT = "abort"
    DRAIN = "drain"


class TaskCancelRequest(ApiModel):
    mode: TaskCancelMode = TaskCancelMode.ABORT
    drain_within_seconds: int | None = Field(default=None, ge=0)
