"""Contract tests for ``client.endpoints`` (CP ``/v1/endpoints``)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from introspection_sdk._errors import NotFoundError, ValidationError
from introspection_sdk.resources import AsyncEndpoints, Endpoints
from introspection_sdk.schemas.endpoints import (
    Endpoint,
    EndpointInferenceReplicas,
    EndpointInferenceSpec,
    EndpointKind,
    EndpointMetadata,
    InferenceBackend,
    InferenceStatus,
)

from .conftest import (
    CONNECTOR_ID,
    MEMBER_ID,
    ORG_ID,
    PROJECT_ID,
    RUNTIME_GROUP_ID,
    FakeAPI,
)

ENDPOINT_ID = "0199a1b2-0000-7000-8000-0000000000e1"
PATH = f"/v1/endpoints/{ENDPOINT_ID}"


def endpoint(**over: Any) -> dict[str, Any]:
    return {
        "id": ENDPOINT_ID,
        "org_id": ORG_ID,
        "project_id": PROJECT_ID,
        "name": "hello-mcp",
        "host": "example-server.modelcontextprotocol.io",
        "base_url": "https://example-server.modelcontextprotocol.io/mcp",
        "kind": "mcp",
        "metadata": {
            "mcp_server_id": "hello-mcp",
            "connector_id": CONNECTOR_ID,
            "provider_app": None,
            "extra_hosts": [],
            "auth_audience": None,
        },
        "assertion_claims": None,
        "runtime_id": None,
        "runtime_group_id": RUNTIME_GROUP_ID,
        "environment": "production",
        "verify_path": None,
        "headers": {},
        "header_names": [],
        "credential_refs": [],
        "last_verified_at": None,
        "authorized_application_id": None,
        "created_by_member_id": MEMBER_ID,
        "created_at": "2026-10-21T12:00:00Z",
        "updated_at": "2026-10-21T12:00:00Z",
        **over,
    }


def page(*records: dict[str, Any]) -> dict[str, Any]:
    return {"records": list(records), "count": len(records), "next": None}


def test_list_filters_an_mcp_binding(fake_api: FakeAPI):
    fake_api.add("GET", "/v1/endpoints", json_body=page(endpoint()))
    found = (
        Endpoints(fake_api.client())
        .list(
            project=UUID(PROJECT_ID),
            kind=EndpointKind.MCP,
            mcp_server_id="hello-mcp",
        )
        .page()
    )
    assert found.records[0].kind == EndpointKind.MCP
    assert str(found.records[0].metadata.connector_id) == CONNECTOR_ID
    params = fake_api.last_request.params
    assert params.get("project") == PROJECT_ID
    assert params.get("kind") == "mcp"
    assert params.get("mcp_server_id") == "hello-mcp"
    assert "runtime" not in params


def test_a_kind_the_api_adds_still_reads(fake_api: FakeAPI):
    fake_api.add("GET", PATH, json_body=endpoint(kind="queue"))
    assert Endpoints(fake_api.client()).get(ENDPOINT_ID).kind == "queue"


def test_update_and_delete(fake_api: FakeAPI):
    fake_api.add("PATCH", PATH, json_body=endpoint(name="renamed"))
    fake_api.add("DELETE", PATH, status=204)
    endpoints = Endpoints(fake_api.client())
    renamed = endpoints.update(
        ENDPOINT_ID,
        project=PROJECT_ID,
        name="renamed",
        metadata=EndpointMetadata(mcp_server_id="hello-mcp"),
    )
    assert renamed.name == "renamed"
    assert fake_api.last_request.json() == {
        "name": "renamed",
        "metadata": {"mcp_server_id": "hello-mcp", "extra_hosts": []},
    }
    endpoints.delete(ENDPOINT_ID, project=PROJECT_ID)
    assert fake_api.last_request.params.get("project") == PROJECT_ID


def test_a_missing_endpoint(fake_api: FakeAPI):
    with pytest.raises(NotFoundError):
        Endpoints(fake_api.client()).get(ENDPOINT_ID)


async def test_async_endpoints(fake_api: FakeAPI):
    fake_api.add("GET", "/v1/endpoints", json_body=page(endpoint()))
    fake_api.add("GET", PATH, json_body=endpoint())
    fake_api.add("PATCH", PATH, json_body=endpoint(verify_path="/health"))
    fake_api.add("DELETE", PATH, status=204)
    endpoints = AsyncEndpoints(fake_api.async_client())
    listed = [e async for e in endpoints.list(runtime="hello-mcp")]
    assert len(listed) == 1
    assert fake_api.last_request.params.get("runtime") == "hello-mcp"
    assert (await endpoints.get(ENDPOINT_ID)).name == "hello-mcp"
    updated = await endpoints.update(ENDPOINT_ID, verify_path="/health")
    assert updated.verify_path == "/health"
    assert fake_api.last_request.json() == {"verify_path": "/health"}
    await endpoints.delete(ENDPOINT_ID)
    assert fake_api.last_request.method == "DELETE"


def test_create_an_api_endpoint(fake_api: FakeAPI):
    created = endpoint(
        name="walk-api",
        host="walk.example.com",
        base_url=None,
        kind="api",
        metadata={"extra_hosts": []},
        runtime_group_id=None,
        environment=None,
        headers={"X-Walk": "${WALK_SECRET}"},
        header_names=["X-Walk"],
        credential_refs=["WALK_SECRET"],
        # A field the API adds later reads through.
        mcp_check=None,
    )
    fake_api.add("POST", "/v1/endpoints", status=201, json_body=created)
    made = Endpoints(fake_api.client()).create(
        project=PROJECT_ID,
        name="walk-api",
        host="walk.example.com",
        kind=EndpointKind.API,
        headers={"X-Walk": "${WALK_SECRET}"},
    )
    assert (made.kind, made.credential_refs) == ("api", ["WALK_SECRET"])
    assert made.model_dump(mode="json")["mcp_check"] is None
    request = fake_api.last_request
    assert (request.method, request.path) == ("POST", "/v1/endpoints")
    assert request.params.get("project") == PROJECT_ID
    assert request.json() == {
        "name": "walk-api",
        "host": "walk.example.com",
        "kind": "api",
        "headers": {"X-Walk": "${WALK_SECRET}"},
    }


def test_create_sends_empty_headers_and_reports_a_failed_verify(
    fake_api: FakeAPI,
):
    fake_api.add(
        "POST",
        "/v1/endpoints",
        status=422,
        json_body={"detail": {"code": "endpoint_verify_failed"}},
    )
    with pytest.raises(ValidationError):
        Endpoints(fake_api.client()).create(
            name="llm", host="llm.example.com", verify_path="/v1/models"
        )
    assert fake_api.last_request.json() == {
        "name": "llm",
        "host": "llm.example.com",
        "headers": {},
        "verify_path": "/v1/models",
    }


async def test_async_create(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/endpoints", json_body=endpoint())
    made = await AsyncEndpoints(fake_api.async_client()).create(
        name="hello-mcp",
        host="example-server.modelcontextprotocol.io",
        runtime_group_id=UUID(RUNTIME_GROUP_ID),
    )
    assert made.kind == EndpointKind.MCP
    assert fake_api.last_request.json()["runtime_group_id"] == RUNTIME_GROUP_ID


def test_an_integration_backed_binding_names_its_integration(
    fake_api: FakeAPI,
):
    integration_id = "0199a1b2-0000-7000-8000-0000000000f1"
    fake_api.add(
        "GET",
        PATH,
        json_body=endpoint(
            metadata={
                "mcp_server_id": "gmail",
                "connector_id": None,
                "integration_id": integration_id,
                "extra_hosts": [],
            }
        ),
    )
    metadata = Endpoints(fake_api.client()).get(ENDPOINT_ID).metadata
    assert metadata.integration_id == UUID(integration_id)
    assert metadata.connector_id is None
    # A server that predates integrations omits the field.
    assert EndpointMetadata().integration_id is None


HF_ENDPOINT_ID = "44444444-4444-4444-4444-444444444444"


def inference_endpoint(status: str) -> dict[str, Any]:
    return endpoint(
        kind="inference",
        name="prompt-router-tuned",
        host="model-abc123.api.baseten.co",
        base_url=None,
        metadata={},
        runtime_group_id=None,
        environment=None,
        headers={"Authorization": "Api-Key ${BASETEN_API_KEY}"},
        header_names=["Authorization"],
        credential_refs=["BASETEN_API_KEY"],
        inference={
            "backend": "baseten",
            "training_task_id": "01a232ce-ecfd-7686-a105-bdc2b67d9862",
            "checkpoint": "bt://loops:qzkmg8q/sampler_weights/final",
            "base_model": "zai-org/GLM-5.3-Flash",
            "instance_type": "RTX-PRO-6000:8",
            "min_replicas": 0,
            "max_replicas": 1,
            "hf_secret_name": None,
            "hf_endpoint_id": HF_ENDPOINT_ID,
            "deploy_id": "33333333-3333-3333-3333-333333333333",
            "status": status,
            "failure_reason": None,
            "base_url": (
                "https://model-abc123.api.baseten.co"
                "/environments/production/sync/v1"
            ),
            "model": "abc123",
            "backend_ref": {"model_id": "abc123", "deployment_id": "dep1"},
            "requested_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-01T00:05:00Z",
        },
    )


def test_an_inference_endpoint_reads_its_deployment(fake_api: FakeAPI):
    fake_api.add("GET", PATH, json_body=inference_endpoint("active"))
    found = Endpoints(fake_api.client()).get(ENDPOINT_ID)
    assert found.kind == EndpointKind.INFERENCE
    assert found.inference is not None
    assert found.inference.backend is InferenceBackend.BASETEN
    assert found.inference.status is InferenceStatus.ACTIVE
    assert found.inference.model == "abc123"
    assert found.inference.backend_ref["model_id"] == "abc123"
    assert found.inference.hf_endpoint_id == UUID(HF_ENDPOINT_ID)


def test_an_endpoint_of_another_kind_has_no_deployment(fake_api: FakeAPI):
    fake_api.add("GET", PATH, json_body=endpoint())
    assert Endpoints(fake_api.client()).get(ENDPOINT_ID).inference is None


def test_an_inference_status_or_backend_the_api_adds_still_reads():
    payload = inference_endpoint("draining")
    payload["inference"]["backend"] = "modal"
    inference = Endpoint.model_validate(payload).inference
    assert inference is not None
    assert inference.status == "draining"
    assert not isinstance(inference.status, InferenceStatus)
    assert inference.backend == "modal"


def test_a_baseten_training_key_names_its_provider():
    training = endpoint(
        kind="training",
        host="api.baseten.co",
        base_url=None,
        metadata={},
        training_provider="baseten",
    )
    found = Endpoint.model_validate(training)
    assert (found.kind, found.training_provider) == (
        EndpointKind.TRAINING,
        "baseten",
    )


def test_creating_an_inference_endpoint_sends_its_deployment(
    fake_api: FakeAPI,
):
    fake_api.add(
        "POST",
        "/v1/endpoints",
        status=202,
        json_body=inference_endpoint("deploying"),
    )
    made = Endpoints(fake_api.client()).create(
        project=PROJECT_ID,
        name="prompt-router-tuned",
        host="api.baseten.co",
        kind=EndpointKind.INFERENCE,
        headers={"Authorization": "Api-Key ${BASETEN_API_KEY}"},
        inference=EndpointInferenceSpec(
            backend=InferenceBackend.BASETEN,
            checkpoint="bt://loops:qzkmg8q/sampler_weights/final",
            base_model="zai-org/GLM-5.3-Flash",
            instance_type="RTX-PRO-6000:8",
            hf_endpoint_id=UUID(HF_ENDPOINT_ID),
        ),
    )
    assert made.inference is not None
    assert made.inference.status is InferenceStatus.DEPLOYING
    assert fake_api.last_request.json() == {
        "name": "prompt-router-tuned",
        "host": "api.baseten.co",
        "kind": "inference",
        "headers": {"Authorization": "Api-Key ${BASETEN_API_KEY}"},
        "inference": {
            "backend": "baseten",
            "checkpoint": "bt://loops:qzkmg8q/sampler_weights/final",
            "base_model": "zai-org/GLM-5.3-Flash",
            "instance_type": "RTX-PRO-6000:8",
            "min_replicas": 0,
            "max_replicas": 1,
            "hf_endpoint_id": HF_ENDPOINT_ID,
        },
    }


def test_disabling_an_inference_endpoint_sends_only_enabled(
    fake_api: FakeAPI,
):
    fake_api.add("PATCH", PATH, json_body=inference_endpoint("disabled"))
    disabled = Endpoints(fake_api.client()).update(
        ENDPOINT_ID, inference=EndpointInferenceReplicas(enabled=False)
    )
    assert fake_api.last_request.json() == {"inference": {"enabled": False}}
    assert disabled.inference is not None
    assert disabled.inference.status is InferenceStatus.DISABLED


async def test_async_inference_endpoint_resizes_and_undeploys(
    fake_api: FakeAPI,
):
    fake_api.add("PATCH", PATH, json_body=inference_endpoint("active"))
    fake_api.add("DELETE", PATH, status=202)
    endpoints = AsyncEndpoints(fake_api.async_client())
    await endpoints.update(
        ENDPOINT_ID, inference={"min_replicas": 1, "max_replicas": 2}
    )
    assert fake_api.last_request.json() == {
        "inference": {"min_replicas": 1, "max_replicas": 2}
    }
    await endpoints.delete(ENDPOINT_ID)
    assert fake_api.last_request.method == "DELETE"


def test_a_refused_inference_deploy(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        "/v1/endpoints",
        status=422,
        json_body={"detail": "inference endpoints on baseten name one of"},
    )
    with pytest.raises(ValidationError):
        Endpoints(fake_api.client()).create(
            name="tuned",
            host="api.baseten.co",
            kind=EndpointKind.INFERENCE,
            inference={
                "backend": "baseten",
                "checkpoint": "bt://loops:r/sampler_weights/final",
                "base_model": "m",
                "instance_type": "H100:1",
            },
        )
