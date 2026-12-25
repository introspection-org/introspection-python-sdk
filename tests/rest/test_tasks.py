"""Tests for ``runner.tasks`` (:mod:`introspection_sdk.runner_resources.tasks`)."""

from __future__ import annotations

import pytest

from introspection_sdk import RunFailedError
from introspection_sdk.runner_resources.tasks import RunHandle, Tasks
from introspection_sdk.schemas.agui import ResumeEntry
from introspection_sdk.schemas.tasks import (
    TaskCreateResponse,
    TaskFileRef,
    TaskKind,
    TaskPrompt,
    TaskRepoRequest,
    TaskRunKind,
    TaskStatus,
)

from .conftest import (
    TASK_ID,
    FakeAPI,
    paginated,
    task_cancel_response,
    task_create_response,
    task_payload,
    task_run_payload,
    task_run_response,
    to_jsonable,
)


def _tasks(fake_api: FakeAPI) -> Tasks:
    return Tasks(fake_api.client())


def test_list_with_filters(fake_api: FakeAPI):
    fake_api.add("GET", "/v1/tasks", json_body=paginated([task_payload()]))
    page = _tasks(fake_api).list(statuses=["pending"])
    assert str(page.records[0].id) == TASK_ID
    params = fake_api.last_request.params
    assert params.get_list("statuses") == ["pending"]
    # `GET /v1/tasks` has no `modes` filter — task modes are retired.
    assert params.get("modes") is None


def test_iter(fake_api: FakeAPI):
    fake_api.add("GET", "/v1/tasks", json_body=paginated([task_payload()]))
    assert len(list(_tasks(fake_api).list())) == 1


def test_create_sends_agent_name_and_conversation_metadata(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    res = _tasks(fake_api).create(
        prompt="hello",
        agent_name="reviewer",
        metadata=None,
        conversation_metadata={"flow": "checkout", "tenant": "acme"},
    )
    assert str(res.task.id) == TASK_ID
    body = fake_api.last_request.json()
    assert body["agent_name"] == "reviewer"
    assert "metadata" not in body  # None dropped
    assert body["conversation_metadata"] == {
        "flow": "checkout",
        "tenant": "acme",
    }


def test_create_preserves_explicit_empty_conversation_metadata(
    fake_api: FakeAPI,
):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(prompt="hello", conversation_metadata={})
    assert fake_api.last_request.json()["conversation_metadata"] == {}


def test_create_sends_repositories_and_omits_platform_defaults(
    fake_api: FakeAPI,
):
    # `ref` and `depth` default to the repository's registered branch and a
    # shallow clone server-side, so an unset one must be absent, not null.
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(
        prompt="hello",
        repositories=[
            TaskRepoRequest(repo="acme/api-service"),
            TaskRepoRequest(repo="acme/web", ref="main", depth=0),
            {"repo": "acme/docs", "ref": "v1.2.0"},
        ],
    )
    assert fake_api.last_request.json()["repositories"] == [
        {"repo": "acme/api-service"},
        {"repo": "acme/web", "ref": "main", "depth": 0},
        {"repo": "acme/docs", "ref": "v1.2.0"},
    ]


def test_create_sends_no_retired_task_mode_fields(fake_api: FakeAPI):
    # `TaskCreate` is extra="forbid" server-side, so a `mode` or `system_id`
    # left in the payload is a 422 on every create, not a field the server
    # ignores. This pins that neither comes back.
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(prompt="hello")
    body = fake_api.last_request.json()
    assert "mode" not in body
    assert "system_id" not in body


def test_create_sends_a_simulate_kind_and_reads_it_back(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        "/v1/tasks",
        json_body=TaskCreateResponse(
            task=task_payload(kind="simulate"), run=task_run_payload()
        ),
    )
    res = _tasks(fake_api).create(prompt="hello", kind=TaskKind.SIMULATE)
    assert fake_api.last_request.json()["kind"] == "simulate"
    assert res.task.kind is TaskKind.SIMULATE


def test_a_kind_this_sdk_does_not_know_still_lists(fake_api: FakeAPI):
    fake_api.add(
        "GET",
        "/v1/tasks",
        json_body=paginated([task_payload(kind="browser"), task_payload()]),
    )
    page = _tasks(fake_api).list()
    assert [task.kind for task in page.records] == ["browser", TaskKind.AGENT]


def test_create_reads_the_sign_in_page_and_the_parent_task(fake_api: FakeAPI):
    body = to_jsonable(task_create_response())
    body["task"] |= {"kind": "browser", "parent_task_id": TASK_ID}
    body["browser"] = {
        "id": TASK_ID,
        "live_view_url": "https://dp.test/login#ticket",
        "expires_at": "2026-12-24T00:15:00Z",
    }
    fake_api.add("POST", "/v1/tasks", json_body=body)

    res = _tasks(fake_api).create(prompt="hello")

    assert str(res.task.parent_task_id) == TASK_ID
    assert res.browser is not None
    assert res.browser.live_view_url == "https://dp.test/login#ticket"
    assert "ticket" not in repr(res)


def test_create_sends_idle_timeout_and_fork_share_id(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(
        prompt="hello",
        idle_timeout_seconds=0,
        fork_share_id="share-123",
    )
    body = fake_api.last_request.json()
    assert body["idle_timeout_seconds"] == 0  # 0 is meaningful, not dropped
    assert body["fork_share_id"] == "share-123"


def test_start_forwards_idle_timeout(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).start(prompt="go", idle_timeout_seconds=120)
    body = fake_api.last_request.json()
    assert body["idle_timeout_seconds"] == 120
    assert "visibility" not in body


def test_get(fake_api: FakeAPI):
    fake_api.add("GET", f"/v1/tasks/{TASK_ID}", json_body=task_payload())
    task = _tasks(fake_api).get(TASK_ID)
    assert task.title == "Summarize repo"


def test_update(fake_api: FakeAPI):
    fake_api.add(
        "PATCH",
        f"/v1/tasks/{TASK_ID}",
        json_body=task_payload(title="renamed", is_archived=True),
    )
    task = _tasks(fake_api).update(
        TASK_ID, title="renamed", is_archived=True, metadata={"k": "v"}
    )
    assert task.title == "renamed"
    body = fake_api.last_request.json()
    assert body == {
        "title": "renamed",
        "is_archived": True,
        "metadata": {"k": "v"},
    }


def test_delete_archive_unarchive(fake_api: FakeAPI):
    fake_api.add("DELETE", f"/v1/tasks/{TASK_ID}", status=204)
    fake_api.add("POST", f"/v1/tasks/{TASK_ID}/archive", status=204)
    fake_api.add("POST", f"/v1/tasks/{TASK_ID}/unarchive", status=204)
    tasks = _tasks(fake_api)
    assert tasks.delete(TASK_ID) is None
    assert tasks.archive(TASK_ID) is None
    assert tasks.unarchive(TASK_ID) is None


def test_start_returns_run_handle(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    handle = _tasks(fake_api).start(prompt="go")
    assert isinstance(handle, RunHandle)
    assert handle.run.id == "run-1"
    assert handle.task is not None


def test_runs_create_with_prompt_model(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    handle = _tasks(fake_api).runs.create(
        TASK_ID, prompt=TaskPrompt(text="hi")
    )
    assert handle.task is None
    assert fake_api.last_request.json()["prompt"] == {"text": "hi"}


def test_runs_create_with_prompt(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    _tasks(fake_api).runs.create(TASK_ID, prompt={"text": "ping"})
    assert fake_api.last_request.json() == {"prompt": {"text": "ping"}}


def test_runs_create_with_kind_and_metadata(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    _tasks(fake_api).runs.create(
        TASK_ID,
        prompt={"text": "revise"},
        kind=TaskRunKind.STEER,
        metadata={"source": "test"},
    )
    assert fake_api.last_request.json() == {
        "prompt": {"text": "revise"},
        "kind": "steer",
        "metadata": {"source": "test"},
    }


def test_create_sends_attached_files(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(
        prompt="summarize the spec",
        files=[TaskFileRef(id="file-1", name="spec.md", size_bytes=12)],
    )
    assert fake_api.last_request.json()["files"] == [
        {"id": "file-1", "name": "spec.md", "size_bytes": 12}
    ]


def test_create_accepts_plain_dict_file_refs(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(
        prompt="summarize", files=[{"id": "file-1", "name": "spec.md"}]
    )
    assert fake_api.last_request.json()["files"] == [
        {"id": "file-1", "name": "spec.md"}
    ]


def test_create_sends_a_bare_id_when_no_name_is_given(fake_api: FakeAPI):
    # The name is optional: the server mounts the file under its own name.
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(
        prompt="summarize", files=[TaskFileRef(id="file-1")]
    )
    assert fake_api.last_request.json()["files"] == [{"id": "file-1"}]


def test_create_omits_files_when_none_attached(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).create(prompt="hello")
    assert "files" not in fake_api.last_request.json()


def test_start_forwards_attached_files(fake_api: FakeAPI):
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).start(
        prompt="summarize", files=[{"id": "file-1", "name": "spec.md"}]
    )
    assert fake_api.last_request.json()["files"] == [
        {"id": "file-1", "name": "spec.md"}
    ]


def test_runs_create_attaches_files_mid_conversation(fake_api: FakeAPI):
    # The workspace is built when the sandbox starts, so a file attached on a
    # later turn has to ride the run that references it.
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    _tasks(fake_api).runs.create(
        TASK_ID,
        prompt={"text": "now compare it to this"},
        files=[TaskFileRef(id="file-2", name="jd.md")],
    )
    assert fake_api.last_request.json() == {
        "prompt": {"text": "now compare it to this"},
        "files": [{"id": "file-2", "name": "jd.md"}],
    }


def test_runs_resume_posts_ag_ui_resume_entries(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    handle = _tasks(fake_api).runs.resume(
        TASK_ID,
        resume=[
            ResumeEntry(interrupt_id="interrupt-1", status="resolved"),
            {
                "interruptId": "interrupt-2",
                "status": "cancelled",
                "payload": {"reason": "skip"},
            },
        ],
    )
    assert handle.run.id == "run-1"
    assert fake_api.last_request.json() == {
        "resume": [
            {"interruptId": "interrupt-1", "status": "resolved"},
            {
                "interruptId": "interrupt-2",
                "status": "cancelled",
                "payload": {"reason": "skip"},
            },
        ]
    }


def test_tasks_does_not_expose_resume(fake_api: FakeAPI):
    assert not hasattr(_tasks(fake_api), "resume")


def test_runs_get(fake_api: FakeAPI):
    fake_api.add(
        "GET",
        f"/v1/tasks/{TASK_ID}/runs/run-1",
        json_body=task_run_payload(status="completed"),
    )
    run = _tasks(fake_api).runs.get(TASK_ID, "run-1")
    assert run.status is TaskStatus.COMPLETED


def test_run_handle_cancel(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs/run-1/cancel",
        json_body=task_cancel_response("run-1"),
    )
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    handle = _tasks(fake_api).runs.create(TASK_ID, prompt={"text": "x"})
    assert handle.cancel().id == "run-1"
    assert fake_api.last_request.json() is None


def test_run_handle_abort_and_drain(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs/run-1/cancel",
        json_body=task_cancel_response("run-1"),
    )
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    handle = _tasks(fake_api).runs.create(TASK_ID, prompt={"text": "x"})

    assert handle.cancel({"mode": "drain"}).id == "run-1"
    assert fake_api.last_request.json() == {"mode": "drain"}

    assert handle.cancel({"mode": "abort"}).id == "run-1"
    assert fake_api.last_request.json() == {"mode": "abort"}

    assert (
        handle.cancel({"mode": "drain", "drain_within_seconds": 60}).id
        == "run-1"
    )
    assert fake_api.last_request.json() == {
        "mode": "drain",
        "drain_within_seconds": 60,
    }


def test_run_handle_stream_and_text(fake_api: FakeAPI):
    sse = (
        'event: ag_ui\ndata: {"type":"TEXT_MESSAGE_CONTENT",'
        '"messageId":"msg-1","delta":"hel"}\n\n'
        'event: ag_ui\ndata: {"type":"TEXT_MESSAGE_CHUNK",'
        '"messageId":"msg-1","delta":"lo"}\n\n'
        'event: ag_ui\ndata: {"type":"RUN_FINISHED","threadId":"t","runId":"run-1"}\n\n'
    )
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    fake_api.add(
        "GET",
        f"/v1/tasks/{TASK_ID}/runs/run-1/stream",
        content=sse.encode(),
    )
    handle = _tasks(fake_api).runs.create(TASK_ID, prompt={"text": "x"})
    events = list(handle.stream())
    assert [
        e.model_dump(exclude_none=True, by_alias=True)["delta"]
        for e in events
        if hasattr(e, "delta")
    ] == ["hel", "lo"]
    # text() re-streams and concatenates AG-UI text deltas.
    assert handle.text() == "hello"


def _text_of(fake_api: FakeAPI, frames: list[str]) -> str:
    sse = "".join(f"event: ag_ui\ndata: {f}\n\n" for f in frames)
    fake_api.add(
        "POST",
        f"/v1/tasks/{TASK_ID}/runs",
        json_body=task_run_response(),
    )
    fake_api.add(
        "GET",
        f"/v1/tasks/{TASK_ID}/runs/run-1/stream",
        content=sse.encode(),
    )
    return _tasks(fake_api).runs.create(TASK_ID, prompt={"text": "x"}).text()


_DONE = '{"type":"RUN_FINISHED","threadId":"t","runId":"run-1"}'


def test_text_reads_a_snapshot_holding_a_role_the_sdk_does_not_model(
    fake_api: FakeAPI,
):
    snapshot = (
        '{"type":"MESSAGES_SNAPSHOT","messages":['
        '{"id":"n","role":"narrator","content":"aside"},'
        '{"id":"a","role":"assistant","content":"complete answer"}]}'
    )
    partial = (
        '{"type":"TEXT_MESSAGE_CONTENT","messageId":"a","delta":"partial"}'
    )
    assert _text_of(fake_api, [partial, snapshot, _DONE]) == "complete answer"


def test_text_reads_a_delta_the_sdk_could_not_model(fake_api: FakeAPI):
    delta = '{"type":"TEXT_MESSAGE_CONTENT","messageId":7,"delta":"hi"}'
    assert _text_of(fake_api, [delta, _DONE]) == "hi"


def test_text_raises_on_a_run_error_the_sdk_could_not_model(fake_api: FakeAPI):
    error = '{"type":"RUN_ERROR","message":"boom","code":7}'
    with pytest.raises(RunFailedError):
        _text_of(fake_api, [error])


def test_create_forwards_grouping_tags(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        "/v1/tasks",
        json_body=task_create_response(),
    )
    Tasks(fake_api.client()).create(
        prompt="go", tags=["customer:acme", "env:prod"]
    )

    assert fake_api.last_request.json()["tags"] == [
        "customer:acme",
        "env:prod",
    ]


def test_list_sends_the_tag_filter(fake_api: FakeAPI):
    fake_api.add("GET", "/v1/tasks", json_body=paginated([task_payload()]))
    Tasks(fake_api.client()).list(tag="customer:acme").page()

    assert fake_api.last_request.params["tag"] == "customer:acme"


def test_update_clears_tags_with_an_explicit_empty_list(fake_api: FakeAPI):
    fake_api.add(
        "PATCH",
        f"/v1/tasks/{TASK_ID}",
        json_body=to_jsonable(task_payload()),
    )
    Tasks(fake_api.client()).update(TASK_ID, tags=[])

    # Replaces wholesale, so [] must reach the wire rather than be dropped.
    assert fake_api.last_request.json() == {"tags": []}


def test_start_accepts_every_create_field(fake_api: FakeAPI):
    """``start`` must not drift from ``create``.

    ``start`` used to restate ``create``'s parameters, so each field added to
    ``create`` afterwards became silently unreachable through it —
    ``fork_share_id`` and ``tags`` both were. Forwarding ``**kwargs`` fixes
    that; this pins it by driving every optional ``create`` field through
    ``start`` and asserting each one reaches the wire.
    """
    fake_api.add("POST", "/v1/tasks", json_body=task_create_response())
    _tasks(fake_api).start(
        prompt="go",
        title="titled",
        agent_name="reviewer",
        repositories=[TaskRepoRequest(repo="acme/api")],
        metadata={"k": "v"},
        idle_timeout_seconds=0,
        fork_share_id="share-123",
        files=[TaskFileRef(id="file-1")],
        tags=["customer:acme"],
    )

    body = fake_api.last_request.json()
    assert body["title"] == "titled"
    assert body["agent_name"] == "reviewer"
    assert body["metadata"] == {"k": "v"}
    assert body["idle_timeout_seconds"] == 0  # 0 is meaningful, not dropped
    assert body["fork_share_id"] == "share-123"
    assert body["tags"] == ["customer:acme"]
    assert body["files"][0]["id"] == "file-1"
    assert body["repositories"][0]["repo"] == "acme/api"


def test_start_signature_stays_a_superset_of_create(fake_api: FakeAPI):
    """The structural half of the guard above.

    A future field added to ``create`` needs no new assertion here: as long as
    ``start`` forwards ``**kwargs``, it carries the field automatically. This
    fails if someone restates the parameters again.
    """
    import inspect

    start_params = inspect.signature(Tasks.start).parameters
    assert any(
        param.kind is inspect.Parameter.VAR_KEYWORD
        for param in start_params.values()
    ), (
        "Tasks.start must forward **kwargs to create, not restate its parameters"
    )


def test_task_decodes_finishing(fake_api: FakeAPI):
    fake_api.add(
        "GET",
        f"/v1/tasks/{TASK_ID}",
        json_body=task_payload(status="finishing"),
    )

    assert _tasks(fake_api).get(TASK_ID).status is TaskStatus.FINISHING


def test_task_decodes_an_unknown_status(fake_api: FakeAPI):
    fake_api.add(
        "GET",
        f"/v1/tasks/{TASK_ID}",
        json_body=task_payload(status="hibernating"),
    )

    assert _tasks(fake_api).get(TASK_ID).status == "hibernating"
