"""The Baseten Loops adapter, over an injected fake of the SDK's ``ServiceClient``.

The fake stands in for the network: it records each call and returns what
Loops' SDK returns (a training client directly, futures of a response with
``path`` or ``metrics``). ``Datum``, ``AdamParams``, ``SamplingParams`` and
``SampleResponse`` are the SDK's own. Building the default ``ServiceClient``
opens a Loops session, which a local HTTP server answers.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import baseten.loops as loops
import pytest

from introspection_transform.trainer import (
    BasetenAdapter,
    ProviderRefs,
    render_example,
    sample,
    train,
)

from .fakes import (
    TRAINING_ID,
    FakeTokenizer,
    FakeTrainingClient,
    assert_datums,
    row,
)

GLM = "zai-org/GLM-5.3-Flash"


class FakeLoopsTrainingClient(FakeTrainingClient):
    run_id = "run-1"

    def __init__(self, fail: str | None = None) -> None:
        super().__init__()
        self.fail = fail

    def forward_backward(self, data: list[Any], loss_fn: str) -> Any:
        if self.fail == "step":
            raise RuntimeError("the trainer failed the step")
        return super().forward_backward(data, loss_fn)

    def deactivate(self) -> None:
        self.calls.append(("deactivate", None, None))
        if self.fail == "deactivate":
            raise RuntimeError("the deactivate request failed")

    def close(self) -> None:
        self.calls.append(("close", None, None))


class FakeLoopsSampler:
    def __init__(self) -> None:
        self.calls: list[Any] = []

    def sample(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return loops.SampleResponse(
            sequences=[loops.SampledSequence(tokens=[ord("o"), ord("k"), 0])]
        )

    def deactivate(self) -> None:
        self.calls.append("deactivate")

    def close(self) -> None:
        self.calls.append("close")


class FakeLoopsService:
    session_id = "sess-1"

    def __init__(self, fail: str | None = None) -> None:
        self.client = FakeLoopsTrainingClient(fail)
        self.sampler = FakeLoopsSampler()
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def create_lora_training_client(self, **kwargs: Any) -> Any:
        self.calls.append(("create_lora_training_client", kwargs))
        return self.client

    def create_sampling_client(self, **kwargs: Any) -> Any:
        self.calls.append(("create_sampling_client", kwargs))
        return self.sampler


def run(adapter: BasetenAdapter, rows: list[dict[str, Any]]) -> Any:
    return train(
        rows,
        adapter,
        FakeTokenizer(),
        base_model=GLM,
        training_id=TRAINING_ID,
        lora_rank=16,
        learning_rate=2e-5,
    )


def test_a_run_on_baseten() -> None:
    service = FakeLoopsService()
    rows = [row("hi", "ok"), row("yo", "no")]
    outcome = run(BasetenAdapter(service, scope="serverless"), rows)
    assert service.calls == [
        (
            "create_lora_training_client",
            {
                "base_model": GLM,
                "rank": 16,
                "name": f"introspection {TRAINING_ID}",
                "scope": "serverless",
            },
        )
    ]
    backward, optim, saved, deactivate, close = service.client.calls
    assert backward[2] == "cross_entropy"
    assert all(isinstance(datum, loops.Datum) for datum in backward[1])
    assert_datums(backward[1], rows)
    targets = backward[1][0].loss_fn_inputs["target_tokens"]
    weights = backward[1][0].loss_fn_inputs["weights"]
    assert (targets.dtype, weights.dtype) == ("int64", "float32")
    assert targets.shape == weights.shape == [len(targets.data)]
    assert optim[1] == loops.AdamParams(learning_rate=2e-5)
    assert saved == ("save_weights_for_sampler", "final", {})
    assert (deactivate[0], close[0]) == ("deactivate", "close")
    assert outcome.path == "sampler://final"
    assert outcome.metrics == [{"loss:sum": 6.0}]
    assert outcome.refs == ProviderRefs(
        session="sess-1", run_id="run-1", checkpoint="sampler://final"
    )


def test_a_failed_run_still_deactivates_then_closes() -> None:
    service = FakeLoopsService(fail="step")
    with pytest.raises(RuntimeError, match="failed the step"):
        run(BasetenAdapter(service), [row("hi", "ok")])
    assert [call[0] for call in service.client.calls] == [
        "deactivate",
        "close",
    ]
    assert service.calls[0][1]["scope"] is None


def test_a_failed_deactivate_still_closes() -> None:
    service = FakeLoopsService(fail="deactivate")
    adapter = BasetenAdapter(service)
    session = adapter.open(GLM, 8, TRAINING_ID)
    with pytest.raises(RuntimeError, match="deactivate request failed"):
        adapter.close(session, True)
    assert [call[0] for call in service.client.calls] == [
        "deactivate",
        "close",
    ]


def test_evaluate_is_a_forward_pass_only() -> None:
    service = FakeLoopsService()
    adapter = BasetenAdapter(service)
    session = adapter.open(GLM, 8, TRAINING_ID)
    examples = [render_example(row("hi", "ok"), FakeTokenizer())]
    assert adapter.evaluate(session, examples) == {"loss:sum": 2.0}
    assert [call[0] for call in service.client.calls] == ["forward"]


def test_sampling_a_trained_checkpoint_on_baseten() -> None:
    service = FakeLoopsService()
    path = "bt://loops:run-1/sampler_weights/final"
    (prediction,) = sample(
        [row("hi", "ok")],
        BasetenAdapter(service, scope="dedicated"),
        FakeTokenizer(),
        base_model=GLM,
        model=path,
        training_id=TRAINING_ID,
        stop_tokens=[0],
        max_tokens=32,
    )
    assert service.calls == [
        (
            "create_sampling_client",
            {"base_model": None, "model_path": path, "scope": "dedicated"},
        )
    ]
    call, *closed = service.sampler.calls
    assert isinstance(call["prompt"], loops.ModelInput)
    assert call["sampling_params"] == loops.SamplingParams(
        max_tokens=32, temperature=0.0, stop=[0]
    )
    assert call["num_samples"] == 1
    assert closed == ["deactivate", "close"]
    assert (prediction.text, prediction.clean) == ("ok", True)


def test_sampling_the_base_model_on_baseten() -> None:
    service = FakeLoopsService()
    adapter = BasetenAdapter(service)
    adapter.close_sampler(adapter.open_sampler(GLM, None, 8, TRAINING_ID))
    assert service.calls[0] == (
        "create_sampling_client",
        {"base_model": GLM, "model_path": None, "scope": None},
    )


class SessionHandler(BaseHTTPRequestHandler):
    """Answers ``POST /v1/loops/sessions`` as Loops does."""

    requests: list[tuple[str, str | None]] = []

    def do_POST(self) -> None:
        self.requests.append((self.path, self.headers["Authorization"]))
        body = json.dumps({"session": {"id": "sess-local"}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def loops_api(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Any]]:
    server = HTTPServer(("127.0.0.1", 0), SessionHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setenv(
        "LOOPS_BASE_URL", f"http://127.0.0.1:{server.server_port}"
    )
    monkeypatch.setenv("BASETEN_API_KEY", "test-key")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    for name in (
        "LOOPS_TEAM",
        "LOOPS_REUSE_FROM_RUN_ID",
        "LOOPS_REUSE_FROM_SESSION_ID",
    ):
        monkeypatch.delenv(name, raising=False)
    SessionHandler.requests = []
    yield SessionHandler.requests
    server.shutdown()
    server.server_close()


def test_without_a_service_one_is_built_once(loops_api: list[Any]) -> None:
    adapter = BasetenAdapter()
    service = adapter.service()
    assert isinstance(service, loops.ServiceClient)
    assert service.session_id == "sess-local"
    assert adapter.service() is service
    assert loops_api == [("/v1/loops/sessions", "Api-Key test-key")]
