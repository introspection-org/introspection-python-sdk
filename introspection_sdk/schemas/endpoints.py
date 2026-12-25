"""Pydantic mirrors of CP ``/v1/endpoints``: the upstream hosts a project's
runtimes reach, an MCP server's binding and a deployed checkpoint among them.

Wire fields are snake_case verbatim and unknown fields are tolerated
via ``extra="allow"`` so CP additions don't break the SDK.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EndpointKind(StrEnum):
    """An endpoint's role.

    - ``llm``: a model provider; counts toward a BYOK runtime's pool.
    - ``api``: a plain upstream HTTP API.
    - ``mcp``: an MCP server's binding (``metadata.mcp_server_id``).
    - ``training``: a model-training provider's key; no runtime session
      binds it.
    - ``inference``: a training run's checkpoint deployed on an inference
      backend (``Endpoint.inference``); sessions bind it once it is
      ``active``.
    - ``browser``: a hosted browser provider's key.
    """

    LLM = "llm"
    API = "api"
    MCP = "mcp"
    TRAINING = "training"
    INFERENCE = "inference"
    BROWSER = "browser"


class InferenceBackend(StrEnum):
    """Where an inference endpoint's checkpoint is deployed."""

    BASETEN = "baseten"
    FIREWORKS = "fireworks"
    KUBERNETES = "kubernetes"
    """Not deployable yet: a create answers 501
    ``inference_not_implemented``."""


class InferenceStatus(StrEnum):
    """Where an inference endpoint's deployment stands. The server's worker
    owns it past ``deploying``; the endpoint binds into sessions only while
    ``active``."""

    DEPLOYING = "deploying"
    ACTIVE = "active"
    FAILED = "failed"
    """``failure_reason`` says why; delete the endpoint to deploy again."""
    DELETING = "deleting"
    """Being undeployed; the endpoint goes once the backend has deleted the
    model."""
    DISABLED = "disabled"
    """Scaled to no replicas on purpose: the deployment is kept and costs
    nothing; enabling it scales it back up."""


OpenInferenceBackend = Annotated[
    InferenceBackend | str, Field(union_mode="left_to_right")
]
OpenInferenceStatus = Annotated[
    InferenceStatus | str, Field(union_mode="left_to_right")
]


class EndpointMetadata(BaseModel):
    """An endpoint's non-secret metadata; the MCP fields are set only for
    ``kind="mcp"``."""

    model_config = ConfigDict(extra="allow")

    mcp_server_id: str | None = None
    connector_id: UUID | None = None
    """The connector whose stored connection authenticates the MCP server."""
    integration_id: UUID | None = None
    """The organization integration whose task member's own connection
    authenticates the endpoint, in a project that allows its type; exclusive
    with ``connector_id``."""
    provider_app: str | None = None
    extra_hosts: list[str] = Field(default_factory=list)
    auth_audience: str | None = None


class EndpointMcpCheck(BaseModel):
    """The last check of an MCP endpoint: whether its server answers."""

    model_config = ConfigDict(extra="allow")

    check_id: UUID
    """Identifies one requested check; a result lands only on its own
    check."""
    status: str
    """``pending``, ``ok``, ``failed`` or ``skipped``."""
    requested_at: datetime
    requested_by_member_id: UUID | None = None
    """The member whose connection authenticates a connector-backed binding
    during the check."""
    checked_at: datetime | None = None
    server_name: str | None = None
    """``serverInfo.name`` the server reported. Display only."""
    tools: list[str] | None = None
    """Tool names the server listed; ``None`` until a check succeeds."""
    error_message: str | None = None
    """Why the check failed or was skipped."""


class EndpointInferenceSpec(BaseModel):
    """What an inference endpoint deploys: a training run's checkpoint, on
    the backend's hardware. The ``inference`` block of a create."""

    backend: InferenceBackend | str
    training_task_id: UUID | None = None
    """The training run whose checkpoint it serves; shown and linked, not
    read by the server."""
    checkpoint: str
    """The backend's checkpoint path, such as
    ``bt://loops:{run}/sampler_weights/final`` on Baseten or
    ``accounts/{account}/models/{model}`` on Fireworks."""
    base_model: str
    """The checkpoint's base model."""
    instance_type: str
    """The backend's name for the hardware, such as ``RTX-PRO-6000:8`` on
    Baseten or a deployment shape on Fireworks."""
    min_replicas: int = 0
    """``0`` lets an idle model scale to zero."""
    max_replicas: int = 1
    hf_secret_name: str | None = None
    """Baseten: an existing workspace secret that supplies ``HF_TOKEN`` for
    the base weights. A Baseten deploy names this or ``hf_endpoint_id``."""
    hf_endpoint_id: UUID | None = None
    """Baseten: the project's Hugging Face key (an endpoint on
    ``router.huggingface.co``). The deploy copies its token into the
    owner's Baseten workspace as the secret Baseten downloads the base
    weights with."""


class EndpointInference(BaseModel):
    """A ``kind="inference"`` endpoint's deployment: what was asked for and
    the server's progress on it."""

    model_config = ConfigDict(extra="allow")

    backend: OpenInferenceBackend
    training_task_id: UUID | None = None
    """The training run whose checkpoint it serves."""
    checkpoint: str
    """The backend's checkpoint path."""
    base_model: str
    instance_type: str
    """The backend's name for the hardware."""
    min_replicas: int = 0
    max_replicas: int = 1
    hf_secret_name: str | None = None
    hf_endpoint_id: UUID | None = None
    """The project's Hugging Face key the deploy copies into the backend."""
    deploy_id: UUID
    """Identifies one deploy; a worker's write lands only on its own."""
    status: OpenInferenceStatus
    failure_reason: str | None = None
    base_url: str | None = None
    """Where the deployed model answers (OpenAI-compatible); ``None`` until
    ``active``."""
    model: str | None = None
    """The ``model`` a request names on ``base_url``; ``None`` until
    ``active``."""
    backend_ref: dict[str, str] = Field(default_factory=dict)
    """The backend's own ids for the deployment, such as Baseten's
    ``model_id``."""
    requested_at: datetime
    updated_at: datetime


class EndpointInferenceReplicas(BaseModel):
    """The part of an inference endpoint a ``PATCH`` may change, besides
    ``name``: its replica range (both bounds together) and ``enabled``
    (``False`` scales a deployed endpoint to no replicas and keeps it;
    ``True`` scales a disabled one back up)."""

    min_replicas: int | None = None
    max_replicas: int | None = None
    enabled: bool | None = None


class EndpointBrowser(BaseModel):
    """The browser a ``kind="browser"`` endpoint chooses."""

    model_config = ConfigDict(extra="allow")

    provider: str
    """``introspection``, ``browserbase`` or ``kernel``."""


class Endpoint(BaseModel):
    """An upstream host a project's runtimes reach, scoped to a runtime
    group, a runtime and an environment where those are set (``None``
    means every one)."""

    model_config = ConfigDict(extra="allow")

    id: UUID
    org_id: UUID
    project_id: UUID
    name: str
    host: str
    base_url: str | None = None
    kind: EndpointKind | str = EndpointKind.LLM
    metadata: EndpointMetadata = Field(default_factory=EndpointMetadata)
    assertion_claims: dict[str, Any] | None = None
    runtime_id: UUID | None = None
    runtime_group_id: UUID | None = None
    environment: str | None = None
    verify_path: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    """Configured header values, credential references left unresolved."""
    header_names: list[str] = Field(default_factory=list)
    credential_refs: list[str] = Field(default_factory=list)
    """The credential names header values reference as ``${NAME}``."""
    last_verified_at: datetime | None = None
    authorized_application_id: UUID | None = None
    mcp_check: EndpointMcpCheck | None = None
    """The last MCP check, on a ``kind="mcp"`` endpoint that has had one."""
    training_provider: str | None = None
    """The training provider an endpoint on a provider's host trains on
    (``fireworks``, ``tinker`` or ``baseten``), derived from its host;
    ``None`` unless it is a ``training`` or ``llm`` endpoint on such a
    host."""
    inference: EndpointInference | None = None
    """A ``kind="inference"`` endpoint's deployment; ``None`` for other
    kinds."""
    browser: EndpointBrowser | None = None
    """The browser a ``kind="browser"`` endpoint chooses; ``None`` for
    other kinds."""
    created_by_member_id: UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None


class EndpointCreate(BaseModel):
    """Body of ``POST /v1/endpoints``, which upserts by the project, host,
    runtime scope and environment."""

    name: str
    host: str
    """Canonical hostname: no scheme, path or port."""
    headers: dict[str, str] = Field(default_factory=dict)
    """Header values; ``${NAME}`` references a project credential."""
    base_url: str | None = None
    kind: EndpointKind | None = None
    metadata: EndpointMetadata | None = None
    assertion_claims: dict[str, str] | None = None
    runtime_id: UUID | None = None
    runtime_group_id: UUID | None = None
    environment: str | None = None
    verify_path: str | None = None
    """When set, the save waits for a 2xx ``GET`` of this path."""
    authorized_application_id: UUID | None = None
    inference: EndpointInferenceSpec | None = None
    """What a ``kind="inference"`` endpoint deploys. Its ``host`` is the
    backend's API host and its ``headers`` the backend key's one credential
    reference (Baseten: ``Authorization: Api-Key ${NAME}``)."""


class EndpointUpdate(BaseModel):
    """Body of ``PATCH /v1/endpoints/{id}``; an unset field is left as is."""

    name: str | None = None
    host: str | None = None
    base_url: str | None = None
    headers: dict[str, str] | None = None
    kind: EndpointKind | None = None
    metadata: EndpointMetadata | None = None
    assertion_claims: dict[str, Any] | None = None
    runtime_id: UUID | None = None
    runtime_group_id: UUID | None = None
    environment: str | None = None
    verify_path: str | None = None
    authorized_application_id: UUID | None = None
    inference: EndpointInferenceReplicas | None = None
    """A ``kind="inference"`` endpoint's replica range or ``enabled``; only
    ``name`` and this may change on one."""


__all__ = [
    "Endpoint",
    "EndpointBrowser",
    "EndpointCreate",
    "EndpointInference",
    "EndpointInferenceReplicas",
    "EndpointInferenceSpec",
    "EndpointKind",
    "EndpointMetadata",
    "EndpointUpdate",
    "InferenceBackend",
    "InferenceStatus",
    "OpenInferenceBackend",
    "OpenInferenceStatus",
]
