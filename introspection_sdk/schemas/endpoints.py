"""Pydantic mirrors of CP ``/v1/endpoints``: the upstream hosts a project's
runtimes reach, an MCP server's binding among them.

Wire fields are snake_case verbatim and unknown fields are tolerated
via ``extra="allow"`` so CP additions don't break the SDK.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EndpointKind(StrEnum):
    """An endpoint's role.

    - ``llm``: a model provider; counts toward a BYOK runtime's pool.
    - ``api``: a plain upstream HTTP API.
    - ``mcp``: an MCP server's binding (``metadata.mcp_server_id``).
    - ``training``: a model-training provider's key; no runtime session
      binds it.
    """

    LLM = "llm"
    API = "api"
    MCP = "mcp"
    TRAINING = "training"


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
    (``fireworks`` or ``tinker``), derived from its host; ``None`` unless it
    is a ``training`` or ``llm`` endpoint on such a host."""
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


__all__ = [
    "Endpoint",
    "EndpointCreate",
    "EndpointKind",
    "EndpointMetadata",
    "EndpointUpdate",
]
