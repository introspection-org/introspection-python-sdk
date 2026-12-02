"""Re-exported by :mod:`introspection_sdk.resources.endpoints`."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from introspection_sdk._async.resources._crud import (
    _AsyncResource,
    _body,
    _project,
)
from introspection_sdk.pagination import AsyncPager
from introspection_sdk.schemas.endpoints import (
    Endpoint,
    EndpointCreate,
    EndpointInferenceReplicas,
    EndpointInferenceSpec,
    EndpointKind,
    EndpointMetadata,
    EndpointUpdate,
)
from introspection_sdk.schemas.pagination import Paginated

logger = logging.getLogger(__name__)


class AsyncEndpoints(_AsyncResource):
    """CP ``/v1/endpoints`` namespace: the upstream hosts a project's
    runtimes reach. An MCP server's endpoint is made by the connection that
    binds it (:meth:`Connectors.authorize`); this namespace creates the
    others, a deployed checkpoint (``kind="inference"``) among them, and
    reads, edits and removes every one."""

    def list(
        self,
        *,
        project: str | UUID | None = None,
        kind: EndpointKind | str | None = None,
        runtime_id: UUID | str | None = None,
        runtime: str | None = None,
        environment: str | None = None,
        mcp_server_id: str | None = None,
        limit: int | None = None,
        next: str | None = None,
    ) -> AsyncPager[Endpoint, Paginated[Endpoint]]:
        """List the project's endpoints. The returned pager streams every
        endpoint; ``.page()`` reads the first page only.

        Filters AND together: ``kind``, the runtime they are pinned to (by
        ``runtime_id``, or ``runtime`` as a slug or group id), the
        ``environment``, and ``mcp_server_id`` for an MCP binding."""
        return self._paginate(
            "/v1/endpoints",
            Paginated[Endpoint],
            {
                **_project(project),
                "kind": str(kind) if kind is not None else None,
                "runtime_id": str(runtime_id) if runtime_id else None,
                "runtime": runtime,
                "environment": environment,
                "mcp_server_id": mcp_server_id,
                "limit": limit,
                "next": next,
            },
        )

    async def create(
        self,
        *,
        name: str,
        host: str,
        project: str | UUID | None = None,
        headers: dict[str, str] | None = None,
        base_url: str | None = None,
        kind: EndpointKind | str | None = None,
        metadata: EndpointMetadata | dict[str, Any] | None = None,
        assertion_claims: dict[str, str] | None = None,
        runtime_id: UUID | str | None = None,
        runtime_group_id: UUID | str | None = None,
        environment: str | None = None,
        verify_path: str | None = None,
        authorized_application_id: UUID | str | None = None,
        inference: EndpointInferenceSpec | dict[str, Any] | None = None,
    ) -> Endpoint:
        """Create an endpoint, or update the one at the same host, runtime
        scope and environment. ``kind`` defaults to ``llm`` on the server;
        with ``verify_path`` set, the save fails (``ValidationError``)
        unless a ``GET`` of it answers 2xx.

        A ``kind="inference"`` endpoint takes ``inference``, the checkpoint
        to deploy, with the backend's API host and its key as ``headers``.
        The server answers at once with ``inference.status`` ``deploying``;
        read the endpoint until it is ``active`` or ``failed``."""
        body = _body(
            EndpointCreate,
            {
                "name": name,
                "host": host,
                "headers": headers or {},
                "base_url": base_url,
                "kind": kind,
                "metadata": metadata,
                "assertion_claims": assertion_claims,
                "runtime_id": runtime_id,
                "runtime_group_id": runtime_group_id,
                "environment": environment,
                "verify_path": verify_path,
                "authorized_application_id": authorized_application_id,
                "inference": inference,
            },
        )
        endpoint = await self._call(
            "POST",
            "/v1/endpoints",
            Endpoint,
            params=_project(project),
            json=body,
        )
        logger.debug(
            "endpoint created",
            extra={
                "endpoint_id": str(endpoint.id),
                "kind": str(endpoint.kind),
            },
        )
        return endpoint

    async def get(
        self, endpoint_id: UUID | str, *, project: str | UUID | None = None
    ) -> Endpoint:
        return await self._call(
            "GET",
            f"/v1/endpoints/{endpoint_id}",
            Endpoint,
            params=_project(project),
        )

    async def update(
        self,
        endpoint_id: UUID | str,
        *,
        project: str | UUID | None = None,
        name: str | None = None,
        host: str | None = None,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
        kind: EndpointKind | str | None = None,
        metadata: EndpointMetadata | dict[str, Any] | None = None,
        assertion_claims: dict[str, Any] | None = None,
        runtime_id: UUID | str | None = None,
        runtime_group_id: UUID | str | None = None,
        environment: str | None = None,
        verify_path: str | None = None,
        authorized_application_id: UUID | str | None = None,
        inference: EndpointInferenceReplicas | dict[str, Any] | None = None,
    ) -> Endpoint:
        """Update an endpoint; only the fields given are sent.

        On a ``kind="inference"`` endpoint only ``name`` and ``inference``
        may change: the replica range (both bounds together), or
        ``enabled=False`` to scale it to no replicas and keep the
        deployment (``True`` scales it back up)."""
        body = _body(
            EndpointUpdate,
            {
                "name": name,
                "host": host,
                "base_url": base_url,
                "headers": headers,
                "kind": kind,
                "metadata": metadata,
                "assertion_claims": assertion_claims,
                "runtime_id": runtime_id,
                "runtime_group_id": runtime_group_id,
                "environment": environment,
                "verify_path": verify_path,
                "authorized_application_id": authorized_application_id,
                "inference": inference,
            },
        )
        endpoint = await self._call(
            "PATCH",
            f"/v1/endpoints/{endpoint_id}",
            Endpoint,
            params=_project(project),
            json=body,
        )
        logger.debug(
            "endpoint updated",
            extra={"endpoint_id": str(endpoint_id), "fields": sorted(body)},
        )
        return endpoint

    async def delete(
        self, endpoint_id: UUID | str, *, project: str | UUID | None = None
    ) -> None:
        """Delete an endpoint. An inference endpoint is undeployed first:
        the server answers 202 and the endpoint reads ``deleting`` until the
        backend has removed the model."""
        await self._delete(f"/v1/endpoints/{endpoint_id}", _project(project))
        logger.debug(
            "endpoint deleted", extra={"endpoint_id": str(endpoint_id)}
        )
