"""Contract tests for the Workload Authorization Grant fields: an
Application's ``assertion_profile``, a WAG identity provider registration
and a ``workload_grant`` connector's ``assertion_algorithm``.

Every response decodes in strict mode, so a field the SDK does not model
fails here as it would in the walk.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from introspection_sdk._strict_schema import STRICT_SCHEMA_ENV
from introspection_sdk.resources import Applications
from introspection_sdk.resources.connectors import Connectors
from introspection_sdk.schemas.applications import (
    ApplicationIdpGrantProfile,
    AssertionProfile,
)
from introspection_sdk.schemas.connectors import ConnectorAuthMode

from .conftest import (
    CONNECTOR_ID,
    MEMBER_ID,
    ORG_ID,
    PROJECT_ID,
    FakeAPI,
    connector_payload,
    to_jsonable,
)

NOW = "2026-12-10T12:00:00Z"
APP_ID = "0199a1b2-0000-7000-8000-0000000000b2"
IDP_ID = "0199a1b2-0000-7000-8000-0000000000b3"
APP_PATH = f"/v1/applications/{APP_ID}"
IDPS_PATH = f"{APP_PATH}/idps"
CONNECTOR_PATH = f"/v1/connectors/{CONNECTOR_ID}"
ISSUER = "https://workloads.example.com"
WAG_FIELDS: dict[str, Any] = {
    "grant_profile": "wag",
    "tenant_claim": "tenant",
    "tenant_value": "acme",
    "required_claims": {"env": "production"},
}


@pytest.fixture(autouse=True)
def strict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(STRICT_SCHEMA_ENV, "1")


def application_payload(**over: Any) -> dict[str, Any]:
    return {
        "id": APP_ID,
        "org_id": ORG_ID,
        "project_id": PROJECT_ID,
        "created_at": NOW,
        "updated_at": NOW,
        "name": "workloads",
        "application_type": "jwks",
        "environment": "production",
        "client_id": "intro_app_workloads",
        "allowed_grants": [],
        "created_by_member_id": MEMBER_ID,
        **over,
    }


def idp_payload(**over: Any) -> dict[str, Any]:
    return {
        "id": IDP_ID,
        "org_id": ORG_ID,
        "application_id": APP_ID,
        "created_at": NOW,
        "updated_at": NOW,
        "idp_provider": "generic",
        "issuer": ISSUER,
        "client_id": "workload-client",
        "status": "active",
        "is_active": True,
        **over,
    }


def test_application_decodes_a_typed_assertion_profile(fake_api: FakeAPI):
    fake_api.add(
        "GET",
        APP_PATH,
        json_body=application_payload(assertion_profile="typed"),
    )

    application = Applications(fake_api.client()).get(UUID(APP_ID))

    assert application.assertion_profile is AssertionProfile.TYPED


def test_application_without_an_assertion_profile_is_untyped(
    fake_api: FakeAPI,
):
    fake_api.add("GET", APP_PATH, json_body=application_payload())

    application = Applications(fake_api.client()).get(UUID(APP_ID))

    assert application.assertion_profile is None


def test_application_tolerates_an_unknown_assertion_profile(
    fake_api: FakeAPI,
):
    fake_api.add(
        "GET",
        APP_PATH,
        json_body=application_payload(assertion_profile="typed_v2"),
    )

    application = Applications(fake_api.client()).get(UUID(APP_ID))

    assert application.assertion_profile == "typed_v2"


def test_application_update_opts_into_typed_assertions(fake_api: FakeAPI):
    fake_api.add(
        "PATCH",
        APP_PATH,
        json_body=application_payload(assertion_profile="typed"),
    )

    updated = Applications(fake_api.client()).update(
        UUID(APP_ID), assertion_profile=AssertionProfile.TYPED
    )

    assert fake_api.last_request.json() == {"assertion_profile": "typed"}
    assert updated.assertion_profile is AssertionProfile.TYPED


def test_application_update_omits_an_unset_assertion_profile(
    fake_api: FakeAPI,
):
    fake_api.add("PATCH", APP_PATH, json_body=application_payload())

    Applications(fake_api.client()).update(UUID(APP_ID), name="workloads")

    assert fake_api.last_request.json() == {"name": "workloads"}


def test_idp_create_registers_a_wag_issuer(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        IDPS_PATH,
        status=201,
        json_body=idp_payload(audience_client_id="aud", **WAG_FIELDS),
    )

    created = Applications(fake_api.client()).idps.create(
        UUID(APP_ID),
        issuer=ISSUER,
        client_id="workload-client",
        audience_client_id="aud",
        grant_profile=ApplicationIdpGrantProfile.WAG,
        tenant_claim="tenant",
        tenant_value="acme",
        required_claims={"env": "production"},
    )

    assert fake_api.last_request.json() == {
        "issuer": ISSUER,
        "client_id": "workload-client",
        "audience_client_id": "aud",
        **WAG_FIELDS,
    }
    assert created.grant_profile is ApplicationIdpGrantProfile.WAG
    assert created.tenant_claim == "tenant"
    assert created.tenant_value == "acme"
    assert created.required_claims == {"env": "production"}


def test_idp_without_wag_fields_is_end_user_federation(fake_api: FakeAPI):
    fake_api.add("POST", IDPS_PATH, status=201, json_body=idp_payload())

    created = Applications(fake_api.client()).idps.create(
        UUID(APP_ID), issuer=ISSUER, client_id="workload-client"
    )

    assert fake_api.last_request.json() == {
        "issuer": ISSUER,
        "client_id": "workload-client",
    }
    assert created.grant_profile is None
    assert created.tenant_claim is None
    assert created.tenant_value is None
    assert created.required_claims is None


def test_connector_decodes_a_workload_grant(fake_api: FakeAPI):
    fake_api.add(
        "GET",
        CONNECTOR_PATH,
        json_body={
            **to_jsonable(connector_payload()),
            "auth_mode": "workload_grant",
            "assertion_audience": "https://as.example.com",
            "assertion_algorithm": "ML-DSA-65",
        },
    )

    connector = Connectors(fake_api.client()).get(UUID(CONNECTOR_ID))

    assert connector.auth_mode is ConnectorAuthMode.WORKLOAD_GRANT
    assert connector.assertion_audience == "https://as.example.com"
    assert connector.assertion_algorithm == "ML-DSA-65"


def test_connector_without_an_assertion_algorithm_is_none(fake_api: FakeAPI):
    fake_api.add(
        "GET", CONNECTOR_PATH, json_body=to_jsonable(connector_payload())
    )

    connector = Connectors(fake_api.client()).get(UUID(CONNECTOR_ID))

    assert connector.assertion_algorithm is None


def test_connector_create_sends_the_assertion_algorithm(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        "/v1/connectors",
        json_body=connector_payload(
            auth_mode="workload_grant", assertion_algorithm="ES384"
        ),
    )

    Connectors(fake_api.client()).create(
        name="Provider",
        provider="provider",
        auth_mode=ConnectorAuthMode.WORKLOAD_GRANT,
        application_id=UUID(APP_ID),
        assertion_audience="https://as.example.com",
        assertion_algorithm="ES384",
        api_hosts=["api.example.com"],
    )

    assert fake_api.last_request.json() == {
        "name": "Provider",
        "provider": "provider",
        "auth_mode": "workload_grant",
        "application_id": APP_ID,
        "assertion_audience": "https://as.example.com",
        "assertion_algorithm": "ES384",
        "api_hosts": ["api.example.com"],
    }


def test_connector_update_sends_only_the_assertion_algorithm(
    fake_api: FakeAPI,
):
    fake_api.add("PATCH", CONNECTOR_PATH, json_body=connector_payload())

    Connectors(fake_api.client()).update(
        UUID(CONNECTOR_ID), assertion_algorithm="ES512"
    )

    assert fake_api.last_request.json() == {"assertion_algorithm": "ES512"}
