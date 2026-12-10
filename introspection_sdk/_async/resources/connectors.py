"""Re-exported by :mod:`introspection_sdk.resources.connectors`."""

from __future__ import annotations

import builtins
from typing import Any
from uuid import UUID

from introspection_sdk._async.resources._crud import (
    _AsyncResource,
    _body,
    _project,
    _segment,
)
from introspection_sdk._http import _AsyncHttpClient
from introspection_sdk._strict_schema import decode
from introspection_sdk.pagination import (
    AsyncPager,
    async_cursor_paginate,
)
from introspection_sdk.schemas.connectors import (
    ConnectionAuthorizationPending,
    ConnectionBrokerSubjectType,
    ConnectionMissionConstraints,
    ConnectionToken,
    ConnectionTokenRequest,
    ConnectionTokenResult,
    Connector,
    ConnectorApp,
    ConnectorAppList,
    ConnectorAuthMode,
    ConnectorAuthorization,
    ConnectorAuthorizeBinding,
    ConnectorAuthorizeRequest,
    ConnectorCreateRequest,
    ConnectorOAuthDiscoveryRequest,
    ConnectorOAuthDiscoveryResponse,
    ConnectorStatus,
    ConnectorUpdateRequest,
    PolicyEntity,
    WebhookSecret,
    WebhookSecretCreated,
    WebhookSecretCreateRequest,
    WebhookSecretType,
)
from introspection_sdk.schemas.pagination import Paginated
from introspection_sdk.schemas.runner import RunnerIdentity


def _create_body(
    *,
    name: str,
    provider: str,
    auth_mode: ConnectorAuthMode | str,
    slug: str | None,
    environment: str | None,
    agent_member_id: UUID | None,
    authorization_endpoint: str | None,
    token_endpoint: str | None,
    scopes: list[str] | None,
    api_hosts: list[str] | None,
    client_id: str | None,
    client_secret: str | None,
    signing_secret: str | None,
    metadata: dict[str, Any] | None,
    issuer: str | None,
    person_server_url: str | None,
    application_id: UUID | None,
    assertion_audience: str | None,
    assertion_algorithm: str | None,
    policy_entities: list[PolicyEntity | dict[str, Any]] | None,
    webhook_url: str | None,
) -> dict[str, Any]:
    # Loose public inputs (plain str) are coerced by validation:
    # str -> ConnectorAuthMode. Secrets ride the body as-is; the API
    # stores them encrypted and never returns them.
    return ConnectorCreateRequest.model_validate(
        {
            "name": name,
            "provider": provider,
            "auth_mode": auth_mode,
            "slug": slug,
            "environment": environment,
            "agent_member_id": agent_member_id,
            "authorization_endpoint": authorization_endpoint,
            "token_endpoint": token_endpoint,
            "scopes": scopes,
            "api_hosts": api_hosts,
            "client_id": client_id,
            "client_secret": client_secret,
            "signing_secret": signing_secret,
            "metadata": metadata,
            "issuer": issuer,
            "person_server_url": person_server_url,
            "application_id": application_id,
            "assertion_audience": assertion_audience,
            "assertion_algorithm": assertion_algorithm,
            "policy_entities": policy_entities,
            "webhook_url": webhook_url,
        }
    ).model_dump(mode="json", exclude_none=True)


def _update_body(
    *,
    name: str | None,
    agent_member_id: UUID | None,
    scopes: list[str] | None,
    api_hosts: list[str] | None,
    status: ConnectorStatus | str | None,
    metadata: dict[str, Any] | None,
    webhook_url: str | None,
    policy_entities: list[PolicyEntity | dict[str, Any]] | None,
    assertion_algorithm: str | None,
    client_secret: str | None,
    signing_secret: str | None,
) -> dict[str, Any]:
    # `exclude_none` is the "omitted = unchanged" contract: a secret
    # left as None never reaches the wire, so it cannot be cleared.
    return ConnectorUpdateRequest.model_validate(
        {
            "name": name,
            "agent_member_id": agent_member_id,
            "scopes": scopes,
            "api_hosts": api_hosts,
            "status": status,
            "metadata": metadata,
            "webhook_url": webhook_url,
            "policy_entities": policy_entities,
            "assertion_algorithm": assertion_algorithm,
            "client_secret": client_secret,
            "signing_secret": signing_secret,
        }
    ).model_dump(mode="json", exclude_none=True)


def _authorize_body(
    *,
    connector_id: UUID | None,
    integration_id: UUID | None,
    runtime: str | UUID | None,
    subject: ConnectionBrokerSubjectType | str | None,
    return_url: str | None,
    expires_in: int | None,
    identity: RunnerIdentity | dict[str, Any] | None,
    app: str | None,
    allow_progressive_scopes: bool,
    binding: ConnectorAuthorizeBinding | dict[str, Any] | None,
) -> dict[str, Any]:
    return ConnectorAuthorizeRequest.model_validate(
        {
            "connector_id": connector_id,
            "integration_id": integration_id,
            "runtime": str(runtime) if runtime is not None else None,
            "subject": subject,
            "return_url": return_url,
            "expires_in": expires_in,
            "identity": identity,
            "app": app,
            "allow_progressive_scopes": allow_progressive_scopes,
            "binding": binding,
        }
    ).model_dump(mode="json", exclude_none=True, exclude_defaults=True)


def _token_body(
    *,
    connector_id: UUID,
    subject: ConnectionBrokerSubjectType | str | None,
    action: str | None,
    requested_permissions: ConnectionMissionConstraints
    | dict[str, Any]
    | None,
) -> dict[str, Any]:
    return ConnectionTokenRequest.model_validate(
        {
            "connector_id": connector_id,
            "subject": subject,
            "action": action,
            "requested_permissions": requested_permissions,
        }
    ).model_dump(mode="json", exclude_none=True, exclude_defaults=True)


def _token_result(payload: Any) -> ConnectionTokenResult:
    if (
        isinstance(payload, dict)
        and payload.get("status") == "authorization_pending"
    ):
        return decode(ConnectionAuthorizationPending, payload)
    return decode(ConnectionToken, payload)


class AsyncConnectorSecrets(_AsyncResource):
    """CP ``/v1/connectors/{id}/secrets``: a ``webhook`` connector's
    secrets.

    At most two are live, both of one type. The newest is current; the
    older is previous and still verifies, so senders can switch over
    before it is deleted. Any other connector answers 404.
    """

    def list(
        self,
        connector_id: UUID,
        *,
        limit: int | None = None,
        next: str | None = None,
    ) -> AsyncPager[WebhookSecret, Paginated[WebhookSecret]]:
        """List the live secrets, current first, never their plaintext."""
        return self._paginate(
            f"/v1/connectors/{connector_id}/secrets",
            Paginated[WebhookSecret],
            {"limit": limit, "next": next},
        )

    async def create(
        self,
        connector_id: UUID,
        *,
        type: WebhookSecretType | str | None = None,
    ) -> WebhookSecretCreated:
        """Issue a secret. Its plaintext is
        :attr:`WebhookSecretCreated.secret` on this response only.

        ``type`` is needed for the first secret; omitted, the new secret
        keeps the live secret's type (a rotation), and with none live the
        server answers 422. With two live, or a ``type`` other than the
        live secrets', it answers 409: delete one first, or every one to
        change type."""
        return await self._call(
            "POST",
            f"/v1/connectors/{connector_id}/secrets",
            WebhookSecretCreated,
            json=_body(WebhookSecretCreateRequest, {"type": type}),
        )

    async def delete(self, connector_id: UUID, secret_id: str) -> None:
        """Stop accepting a secret now (``secret_id`` is its kid). The
        current one only once no previous one is live (409); deleting the
        last leaves the endpoint refusing every call."""
        await self._delete(
            f"/v1/connectors/{connector_id}/secrets/{_segment(secret_id)}"
        )


class AsyncConnectors:
    """CP ``/v1/connectors`` namespace.

    Connector CRUD uses the project carried by the authenticated
    credential; :meth:`list` and :meth:`delete` take ``project`` for a
    credential that names none (an owner's session). ``authorize`` and
    ``get_token`` are addressed by connector id alone. A connector's
    connections are read and deleted through the data plane's
    ``connections`` namespace (``client.connections``). A ``webhook``
    connector's secrets are :attr:`secrets`.
    """

    def __init__(self, http: _AsyncHttpClient) -> None:
        self._http = http
        self.secrets = AsyncConnectorSecrets(http)

    def list(
        self,
        *,
        project: str | UUID | None = None,
        limit: int | None = None,
        next: str | None = None,
    ) -> AsyncPager[Connector, Paginated[Connector]]:
        """List connectors. The returned pager streams every connector across
        pages; ``.page()`` reads the first page only. ``project`` (slug or
        id) is needed only when the credential does not name one."""

        async def fetch(cursor: str | None) -> Paginated[Connector]:
            params: dict[str, Any] = {
                **_project(project),
                "limit": limit,
                "next": cursor,
            }
            payload = await self._http.request(
                "GET", "/v1/connectors", params=params
            )
            return decode(Paginated[Connector], payload)

        return async_cursor_paginate(fetch, start=next)

    async def create(
        self,
        *,
        name: str,
        provider: str,
        auth_mode: ConnectorAuthMode | str,
        slug: str | None = None,
        environment: str | None = None,
        agent_member_id: UUID | None = None,
        authorization_endpoint: str | None = None,
        token_endpoint: str | None = None,
        scopes: builtins.list[str] | None = None,
        api_hosts: builtins.list[str] | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
        signing_secret: str | None = None,
        metadata: dict[str, Any] | None = None,
        issuer: str | None = None,
        person_server_url: str | None = None,
        application_id: UUID | None = None,
        assertion_audience: str | None = None,
        assertion_algorithm: str | None = None,
        policy_entities: builtins.list[PolicyEntity | dict[str, Any]]
        | None = None,
        webhook_url: str | None = None,
    ) -> Connector:
        """Create a connector, or replace one with the same ``slug``.

        ``slug`` is unique per project. A repeat create with a live slug
        replaces that connector's configuration (name, environment,
        endpoints, scopes, api hosts, client id, metadata, ...) and keeps
        its ``provider``, ``auth_mode`` and stored secrets, so re-running
        a create never duplicates the connector.

        ``client_secret`` / ``signing_secret`` are write-only — never
        returned on any read. Pass ``issuer`` to have the server resolve
        the OAuth endpoints from ``.well-known`` discovery and, where the
        provider supports it, register an OAuth client on its own. A
        ``pipedream`` connector requires ``metadata["provider_workspace_id"]``
        — its Pipedream Connect project id (``proj_...``). An ``aauth``
        connector requires ``person_server_url`` and ``application_id``;
        ``policy_entities`` are the Cedar entities the egress policy gate
        adds to its requests. A ``workload_grant`` connector names the
        provider authorization server's issuer as ``assertion_audience``;
        ``assertion_algorithm`` pins the algorithm its assertions are
        signed with (``ES256``, ``ES384``, ``ES512`` or ``ML-DSA-65``).

        A ``webhook`` connector (``provider="webhook"``,
        ``auth_mode="static"``) is inbound only: the customer's systems
        call the control plane's ``/v1/webhooks/connectors/{id}``, and a
        routine's ``connector`` trigger runs on those calls. It is
        created without a secret, so the endpoint refuses every call until
        ``secrets.create(connector_id, type=...)`` issues one; send no
        secret, hosts, scopes or endpoints.
        """
        payload = await self._http.request(
            "POST",
            "/v1/connectors",
            json=_create_body(
                name=name,
                provider=provider,
                auth_mode=auth_mode,
                slug=slug,
                environment=environment,
                agent_member_id=agent_member_id,
                authorization_endpoint=authorization_endpoint,
                token_endpoint=token_endpoint,
                scopes=scopes,
                api_hosts=api_hosts,
                client_id=client_id,
                client_secret=client_secret,
                signing_secret=signing_secret,
                metadata=metadata,
                issuer=issuer,
                person_server_url=person_server_url,
                application_id=application_id,
                assertion_audience=assertion_audience,
                assertion_algorithm=assertion_algorithm,
                policy_entities=policy_entities,
                webhook_url=webhook_url,
            ),
        )
        return decode(Connector, payload)

    async def list_apps(
        self,
        connector_id: UUID,
        *,
        query: str | None = None,
        limit: int | None = None,
    ) -> builtins.list[ConnectorApp]:
        """Search a connector's provider application catalogue."""
        payload = await self._http.request(
            "GET",
            f"/v1/connectors/{connector_id}/apps",
            params={"q": query, "limit": limit},
        )
        return decode(ConnectorAppList, payload).data

    async def search_custom_apps(
        self,
        query: str,
        *,
        limit: int | None = None,
    ) -> builtins.list[ConnectorApp]:
        """Search the open MCP registry — the catalogue a custom connector
        picks from (``GET /v1/connectors/custom/apps``).

        Takes no connector and no project: it is read before any
        connector exists. ``query`` is 2–100 characters; ``limit`` is
        1–50 (server default 20). A listing's ``mcp_url`` is what to pass
        to :meth:`discover_oauth` and ``create(issuer=...)``.
        """
        payload = await self._http.request(
            "GET",
            "/v1/connectors/custom/apps",
            params={"q": query, "limit": limit},
        )
        return decode(ConnectorAppList, payload).data

    async def discover_oauth(
        self, issuer: str
    ) -> ConnectorOAuthDiscoveryResponse:
        """Resolve a provider's OAuth metadata before creating a connector
        (``POST /v1/connectors/discover-oauth``).

        ``issuer`` is an authorization-server issuer URL or an MCP server
        URL. Discovery may REGISTER an OAuth client with the provider
        (dynamic registration) and return its ``client_id`` /
        ``client_secret`` — pass those to :meth:`create` so a second
        client is not registered. ``create`` with only ``issuer`` also
        discovers and registers on its own. Raises
        :class:`~introspection_sdk.ValidationError` (400) when discovery
        fails.
        """
        payload = await self._http.request(
            "POST",
            "/v1/connectors/discover-oauth",
            json=ConnectorOAuthDiscoveryRequest(issuer=issuer).model_dump(
                mode="json"
            ),
        )
        return decode(ConnectorOAuthDiscoveryResponse, payload)

    async def get(self, connector_id: UUID) -> Connector:
        payload = await self._http.request(
            "GET",
            f"/v1/connectors/{connector_id}",
        )
        return decode(Connector, payload)

    async def update(
        self,
        connector_id: UUID,
        *,
        name: str | None = None,
        agent_member_id: UUID | None = None,
        scopes: builtins.list[str] | None = None,
        api_hosts: builtins.list[str] | None = None,
        status: ConnectorStatus | str | None = None,
        metadata: dict[str, Any] | None = None,
        webhook_url: str | None = None,
        policy_entities: builtins.list[PolicyEntity | dict[str, Any]]
        | None = None,
        assertion_algorithm: str | None = None,
        client_secret: str | None = None,
        signing_secret: str | None = None,
    ) -> Connector:
        """Update a connector. Only provided fields change; an omitted
        ``client_secret`` / ``signing_secret`` stays as it is (write-only
        rotation, never a clear). ``policy_entities`` replaces the
        connector's Cedar entities. A ``webhook`` connector takes neither
        secret (422): its secrets are :attr:`secrets`."""

        payload = await self._http.request(
            "PATCH",
            f"/v1/connectors/{connector_id}",
            json=_update_body(
                name=name,
                agent_member_id=agent_member_id,
                scopes=scopes,
                api_hosts=api_hosts,
                status=status,
                metadata=metadata,
                webhook_url=webhook_url,
                policy_entities=policy_entities,
                assertion_algorithm=assertion_algorithm,
                client_secret=client_secret,
                signing_secret=signing_secret,
            ),
        )
        return decode(Connector, payload)

    async def delete(
        self, connector_id: UUID, *, project: str | UUID | None = None
    ) -> None:
        """Soft-delete a connector; its connections are revoked."""
        await self._http.request(
            "DELETE",
            f"/v1/connectors/{connector_id}",
            params=_project(project),
            expect="empty",
        )

    async def authorize(
        self,
        connector_id: UUID | None,
        *,
        integration_id: UUID | None = None,
        runtime: str | UUID | None = None,
        subject: ConnectionBrokerSubjectType | str | None = None,
        return_url: str | None = None,
        expires_in: int | None = None,
        identity: RunnerIdentity | dict[str, Any] | None = None,
        app: str | None = None,
        allow_progressive_scopes: bool = False,
        binding: ConnectorAuthorizeBinding | dict[str, Any] | None = None,
    ) -> ConnectorAuthorization:
        """Mint a consent URL for the connector
        (``POST /v1/oauth/connections/authorize``).

        Each call writes a fresh single-use ``state``: two calls give
        two different URLs, and the response must never be cached. The
        URL stays valid for ``expires_in`` seconds (60–86400, default
        600) — raise it when handing the link to someone else to open. A
        connector with ``requires_runtime=True`` 422s unless ``runtime``
        (slug or runtime group id) names the agent that replies.

        ``identity`` asserts the end customer the grant is for: its
        ``user_id`` resolves a ``customer`` member recorded as the
        connection's ``created_by_member_id``, so a partner can associate
        the connection with their own caller rather than the agent member
        that made the API call. Omit to attribute the grant to the
        authenticated principal. Asserting one mints a ``customer``
        member, so it can raise
        :class:`~introspection_sdk.ConflictError` (409) when the org has
        reached its member limit — a plan conflict, not back-pressure.

        ``binding`` names the MCP endpoint (environment, Recipe MCP
        server id, https URL) the grant completes into. It requires
        ``runtime``; on a successful grant the control plane writes the
        endpoint binding in the same transaction as the connection, so
        the runtime is never authorized-but-unbound.

        ``integration_id`` installs an organization integration (Google
        Workspace, Microsoft 365) instead of a connector: pass ``None`` as
        ``connector_id``. It needs the ``integrations:write`` scope.
        """
        payload = await self._http.request(
            "POST",
            "/v1/oauth/connections/authorize",
            json=_authorize_body(
                connector_id=connector_id,
                integration_id=integration_id,
                runtime=runtime,
                subject=subject,
                return_url=return_url,
                expires_in=expires_in,
                identity=identity,
                app=app,
                allow_progressive_scopes=allow_progressive_scopes,
                binding=binding,
            ),
        )
        return decode(ConnectorAuthorization, payload)

    async def get_token(
        self,
        connector_id: UUID,
        *,
        subject: ConnectionBrokerSubjectType | str | None = None,
        action: str | None = None,
        requested_permissions: ConnectionMissionConstraints
        | dict[str, Any]
        | None = None,
    ) -> ConnectionTokenResult:
        """Resolve a provider token, or a pending human-approval mission
        (``POST /v1/oauth/connections/token``)."""
        payload = await self._http.request(
            "POST",
            "/v1/oauth/connections/token",
            json=_token_body(
                connector_id=connector_id,
                subject=subject,
                action=action,
                requested_permissions=requested_permissions,
            ),
        )
        return _token_result(payload)
