"""Contract tests for ``client.repositories`` (CP) and its contents,
commits and merges (DP)."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import httpx2 as httpx
import pytest

from introspection_sdk._errors import (
    ConflictError,
    IntrospectionAPIError,
    NotFoundError,
    SandboxUnavailableError,
)
from introspection_sdk.resources.repositories import (
    AsyncRepositories,
    Repositories,
)
from introspection_sdk.schemas.repositories import (
    RepositoryCommit,
    RepositoryCommitDetail,
    RepositoryDirectory,
    RepositoryEntry,
    RepositoryFile,
    RepositoryMerge,
)

from .conftest import PROJECT_ID, REPOSITORY_ID, FakeAPI

CONTENTS = f"/v1/repositories/{REPOSITORY_ID}/contents"
COMMITS = f"/v1/repositories/{REPOSITORY_ID}/commits"
COMMIT = "c0ffee"
MERGES = f"/v1/repositories/{REPOSITORY_ID}/merges"
HEAD_SHA = "a" * 40


def repository(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": REPOSITORY_ID,
        "project_id": PROJECT_ID,
        "integration_id": None,
        "url": "https://git.example/acme/support.git",
        "name": "support",
        "slug": "support",
        "provider": "hosted",
        "default_branch": "main",
        "provisioning_status": "ready",
        "seed_template": "template-starter",
        "created_at": "2026-09-01T00:00:00Z",
        "pushed_at": None,
        "head_commit_sha": COMMIT,
        "is_recipe_source": True,
    }
    body.update(over)
    return body


def entry(name: str, type_: str = "file") -> dict[str, Any]:
    return {"name": name, "path": name, "type": type_, "size": 1, "sha": "s"}


def directory(
    records: list[dict[str, Any]], next: str | None
) -> dict[str, Any]:
    return {
        "type": "dir",
        "path": "",
        "commit_sha": COMMIT,
        "records": records,
        "count": len(records),
        "next": next,
    }


def file_body(path: str = "agents/agent.yaml") -> dict[str, Any]:
    return {
        "type": "file",
        "name": path.rsplit("/", 1)[-1],
        "path": path,
        "size": 12,
        "sha": "f",
        "commit_sha": COMMIT,
        "encoding": "utf-8",
        "content": "name: agent\n",
        "truncated": False,
    }


def person(name: str = "Ada") -> dict[str, Any]:
    return {"name": name, "email": None, "date": "2026-09-01T00:00:00Z"}


def commit_body(sha: str) -> dict[str, Any]:
    return {
        "sha": sha,
        "parents": ["p0"],
        "message": f"commit {sha}\n",
        "author": person(),
        "committer": person("Bot"),
    }


def commit_detail(sha: str = COMMIT) -> dict[str, Any]:
    return {
        **commit_body(sha),
        "files": [
            {
                "filename": "agents/agent.yaml",
                "status": "modified",
                "additions": 1,
                "deletions": 1,
                "changes": 2,
            }
        ],
        "patch": "diff --git a/agents/agent.yaml b/agents/agent.yaml\n",
    }


def merge_body(**over: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "sha": "m" * 40,
        "base": "main",
        "head": "feature",
        "head_sha": HEAD_SHA,
        "parents": [COMMIT, HEAD_SHA],
    }
    body.update(over)
    return body


def paged_commits(fake_api: FakeAPI) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("cursor") == "page-2":
            body = {"records": [commit_body("c2")], "count": 1, "next": None}
        else:
            body = {
                "records": [commit_body("c1")],
                "count": 1,
                "next": "page-2",
            }
        return httpx.Response(200, json=body)

    fake_api.add_handler("GET", COMMITS, handler)


def paged_directory(fake_api: FakeAPI) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("cursor") == "page-2":
            return httpx.Response(
                200, json=directory([entry("b.md")], next=None)
            )
        return httpx.Response(
            200, json=directory([entry("a", "dir")], next="page-2")
        )

    fake_api.add_handler("GET", CONTENTS, handler)


def repositories(fake_api: FakeAPI) -> Repositories:
    return Repositories(fake_api.client(), fake_api.client())


def async_repositories(fake_api: FakeAPI) -> AsyncRepositories:
    return AsyncRepositories(fake_api.async_client(), fake_api.async_client())


# --- control plane ----------------------------------------------------


def test_list_filters_by_project_and_slug(fake_api: FakeAPI) -> None:
    fake_api.add("GET", "/v1/repositories", json_body=[repository()])
    repos = repositories(fake_api).list(project="acme", slug="support")
    assert [r.id for r in repos] == [UUID(REPOSITORY_ID)]
    assert repos[0].provider == "hosted"
    assert dict(fake_api.last_request.params) == {
        "project": "acme",
        "slug": "support",
    }


def test_list_omits_unset_filters(fake_api: FakeAPI) -> None:
    fake_api.add("GET", "/v1/repositories", json_body=[])
    assert repositories(fake_api).list() == []
    assert dict(fake_api.last_request.params) == {}


def test_get_by_id(fake_api: FakeAPI) -> None:
    fake_api.add(
        "GET", f"/v1/repositories/{REPOSITORY_ID}", json_body=repository()
    )
    repo = repositories(fake_api).get(UUID(REPOSITORY_ID), project=PROJECT_ID)
    assert repo.head_commit_sha == COMMIT
    assert fake_api.last_request.params["project"] == PROJECT_ID


def test_get_missing_raises_not_found(fake_api: FakeAPI) -> None:
    with pytest.raises(NotFoundError):
        repositories(fake_api).get(UUID(REPOSITORY_ID))


# --- data plane contents ----------------------------------------------


def test_contents_pages_across_cursor(fake_api: FakeAPI) -> None:
    paged_directory(fake_api)
    entries = list(
        repositories(fake_api).contents(REPOSITORY_ID, ref="main", limit=1)
    )
    assert [e.name for e in entries] == ["a", "b.md"]
    assert all(isinstance(e, RepositoryEntry) for e in entries)
    first, second = fake_api.requests
    assert first.path == CONTENTS
    assert dict(first.params) == {"ref": "main", "limit": "1"}
    assert dict(second.params) == {
        "ref": "main",
        "limit": "1",
        "cursor": "page-2",
    }


def test_contents_page_keeps_directory_envelope(fake_api: FakeAPI) -> None:
    paged_directory(fake_api)
    page = repositories(fake_api).contents(REPOSITORY_ID).page()
    assert isinstance(page, RepositoryDirectory)
    assert page.commit_sha == COMMIT
    assert page.next == "page-2"


def test_contents_of_a_file_raises(fake_api: FakeAPI) -> None:
    fake_api.add(
        "GET", f"{CONTENTS}/README.md", json_body=file_body("README.md")
    )
    with pytest.raises(ValueError, match="is a file"):
        list(repositories(fake_api).contents(REPOSITORY_ID, "README.md"))


def test_get_file(fake_api: FakeAPI) -> None:
    fake_api.add("GET", f"{CONTENTS}/agents/agent.yaml", json_body=file_body())
    content = repositories(fake_api).contents.get(
        UUID(REPOSITORY_ID), "agents/agent.yaml", ref="v1"
    )
    assert isinstance(content, RepositoryFile)
    assert content.content == "name: agent\n"
    assert dict(fake_api.last_request.params) == {"ref": "v1"}


def test_get_root_directory(fake_api: FakeAPI) -> None:
    fake_api.add("GET", CONTENTS, json_body=directory([entry("a")], None))
    content = repositories(fake_api).contents.get(REPOSITORY_ID)
    assert isinstance(content, RepositoryDirectory)
    assert fake_api.last_request.path == CONTENTS


def test_path_is_encoded_per_segment(fake_api: FakeAPI) -> None:
    fake_api.add_handler(
        "GET",
        f"{CONTENTS}/docs/a b/50% #1?.md",
        lambda _r: httpx.Response(200, json=file_body("docs/a b/50% #1?.md")),
    )
    repositories(fake_api).contents.get(REPOSITORY_ID, "/docs/a b/50% #1?.md")
    assert fake_api.last_request.url.raw_path == (
        f"{CONTENTS}/docs/a%20b/50%25%20%231%3F.md".encode()
    )


def test_missing_path_raises_not_found(fake_api: FakeAPI) -> None:
    with pytest.raises(NotFoundError):
        repositories(fake_api).contents.get(REPOSITORY_ID, "nope")


# --- data plane commits -----------------------------------------------


def test_commits_page_across_cursor(fake_api: FakeAPI) -> None:
    paged_commits(fake_api)
    commits = list(
        repositories(fake_api).commits(
            REPOSITORY_ID, sha="main", path="agents", limit=1
        )
    )
    assert [c.sha for c in commits] == ["c1", "c2"]
    assert all(isinstance(c, RepositoryCommit) for c in commits)
    assert commits[0].committer.name == "Bot"
    first, second = fake_api.requests
    assert first.path == COMMITS
    assert dict(first.params) == {
        "sha": "main",
        "path": "agents",
        "limit": "1",
    }
    assert dict(second.params) == {
        "sha": "main",
        "path": "agents",
        "limit": "1",
        "cursor": "page-2",
    }


def test_commits_omit_unset_filters(fake_api: FakeAPI) -> None:
    paged_commits(fake_api)
    page = repositories(fake_api).commits(UUID(REPOSITORY_ID)).page()
    assert page.next == "page-2"
    assert dict(fake_api.last_request.params) == {}


def test_commit_detail(fake_api: FakeAPI) -> None:
    fake_api.add("GET", f"{COMMITS}/{COMMIT}", json_body=commit_detail())
    detail = repositories(fake_api).commit(UUID(REPOSITORY_ID), COMMIT)
    assert isinstance(detail, RepositoryCommitDetail)
    assert detail.parents == ["p0"]
    assert detail.files[0].status == "modified"
    assert detail.patch.startswith("diff --git")


def test_commit_ref_is_encoded(fake_api: FakeAPI) -> None:
    fake_api.add_handler(
        "GET",
        f"{COMMITS}/feat/x",
        lambda _r: httpx.Response(200, json=commit_detail()),
    )
    repositories(fake_api).commit(REPOSITORY_ID, "feat/x")
    assert fake_api.last_request.url.raw_path == f"{COMMITS}/feat%2Fx".encode()


def test_missing_commit_raises_not_found(fake_api: FakeAPI) -> None:
    with pytest.raises(NotFoundError):
        repositories(fake_api).commit(REPOSITORY_ID, "deadbeef")


# --- data plane merges ------------------------------------------------


def test_merge_returns_merge_commit(fake_api: FakeAPI) -> None:
    fake_api.add("POST", MERGES, status=201, json_body=merge_body())
    merge = repositories(fake_api).merges.create(
        UUID(REPOSITORY_ID), "main", "feature", commit_message="Ship it"
    )
    assert isinstance(merge, RepositoryMerge)
    assert merge.head_sha == HEAD_SHA
    assert merge.parents == [COMMIT, HEAD_SHA]
    request = fake_api.last_request
    assert request.method == "POST"
    assert request.path == MERGES
    assert json.loads(request.content) == {
        "base": "main",
        "head": "feature",
        "commit_message": "Ship it",
    }


def test_merge_omits_unset_commit_message(fake_api: FakeAPI) -> None:
    fake_api.add(
        "POST",
        MERGES,
        status=201,
        json_body=merge_body(head=HEAD_SHA, sha=HEAD_SHA, parents=[HEAD_SHA]),
    )
    merge = repositories(fake_api).merges.create(
        REPOSITORY_ID, "main", HEAD_SHA
    )
    assert merge is not None
    assert merge.sha == merge.head_sha
    assert json.loads(fake_api.last_request.content) == {
        "base": "main",
        "head": HEAD_SHA,
    }


def test_merge_already_contained_returns_none(fake_api: FakeAPI) -> None:
    fake_api.add("POST", MERGES, status=204)
    assert (
        repositories(fake_api).merges.create(REPOSITORY_ID, "main", "x")
        is None
    )


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (404, NotFoundError),
        (409, ConflictError),
        (502, IntrospectionAPIError),
        (504, SandboxUnavailableError),
    ],
)
def test_merge_failures_raise_typed_errors(
    fake_api: FakeAPI, status: int, error: type[IntrospectionAPIError]
) -> None:
    fake_api.add(
        "POST", MERGES, status=status, json_body={"detail": "merge failed"}
    )
    with pytest.raises(error) as exc_info:
        repositories(fake_api).merges.create(REPOSITORY_ID, "main", "feature")
    assert exc_info.value.status_code == status
    assert len(fake_api.requests) == 1


# --- async twins --------------------------------------------------------


async def test_async_list_and_get(fake_api: FakeAPI) -> None:
    fake_api.add("GET", "/v1/repositories", json_body=[repository()])
    fake_api.add(
        "GET", f"/v1/repositories/{REPOSITORY_ID}", json_body=repository()
    )
    repos = async_repositories(fake_api)
    listed = await repos.list(slug="support")
    assert listed[0].slug == "support"
    assert fake_api.last_request.params["slug"] == "support"
    repo = await repos.get(REPOSITORY_ID, project="acme")
    assert repo.id == UUID(REPOSITORY_ID)
    assert fake_api.last_request.params["project"] == "acme"


async def test_async_contents_pages_across_cursor(fake_api: FakeAPI) -> None:
    paged_directory(fake_api)
    pager = async_repositories(fake_api).contents(REPOSITORY_ID)
    first = await pager
    assert first.next == "page-2"
    names = [e.name async for e in pager]
    assert names == ["a", "b.md"]
    assert fake_api.last_request.params["cursor"] == "page-2"


async def test_async_contents_of_a_file_raises(fake_api: FakeAPI) -> None:
    fake_api.add(
        "GET", f"{CONTENTS}/README.md", json_body=file_body("README.md")
    )
    with pytest.raises(ValueError, match="is a file"):
        await async_repositories(fake_api).contents(REPOSITORY_ID, "README.md")


async def test_async_get_file_encodes_path(fake_api: FakeAPI) -> None:
    fake_api.add_handler(
        "GET",
        f"{CONTENTS}/a b.md",
        lambda _r: httpx.Response(200, json=file_body("a b.md")),
    )
    content = await async_repositories(fake_api).contents.get(
        REPOSITORY_ID, "a b.md"
    )
    assert isinstance(content, RepositoryFile)
    assert (
        fake_api.last_request.url.raw_path == f"{CONTENTS}/a%20b.md".encode()
    )


async def test_async_commits_page_across_cursor(fake_api: FakeAPI) -> None:
    paged_commits(fake_api)
    pager = async_repositories(fake_api).commits(REPOSITORY_ID, sha="v1")
    first = await pager
    assert first.next == "page-2"
    shas = [c.sha async for c in pager]
    assert shas == ["c1", "c2"]
    assert dict(fake_api.last_request.params) == {
        "sha": "v1",
        "cursor": "page-2",
    }


async def test_async_commit_detail(fake_api: FakeAPI) -> None:
    fake_api.add("GET", f"{COMMITS}/{COMMIT}", json_body=commit_detail())
    detail = await async_repositories(fake_api).commit(REPOSITORY_ID, COMMIT)
    assert detail.sha == COMMIT
    assert detail.files[0].changes == 2


async def test_async_merge(fake_api: FakeAPI) -> None:
    fake_api.add("POST", MERGES, status=201, json_body=merge_body())
    merges = async_repositories(fake_api).merges
    merge = await merges.create(REPOSITORY_ID, "main", "feature")
    assert merge is not None
    assert merge.sha == "m" * 40
    assert json.loads(fake_api.last_request.content) == {
        "base": "main",
        "head": "feature",
    }


async def test_async_merge_already_contained_returns_none(
    fake_api: FakeAPI,
) -> None:
    fake_api.add("POST", MERGES, status=204)
    merges = async_repositories(fake_api).merges
    assert await merges.create(REPOSITORY_ID, "main", "feature") is None


async def test_async_merge_conflict_raises(fake_api: FakeAPI) -> None:
    fake_api.add("POST", MERGES, status=409, json_body={"detail": "conflict"})
    with pytest.raises(ConflictError):
        await async_repositories(fake_api).merges.create(
            REPOSITORY_ID, "main", "feature"
        )


BRANCHES = f"/v1/repositories/{REPOSITORY_ID}/branches"


def test_create_a_hosted_repository(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        "/v1/repositories",
        status=201,
        json_body=repository(provisioning_status="pending"),
    )
    created = repositories(fake_api).create(
        "support", project=PROJECT_ID, default_branch="main"
    )
    assert created.provisioning_status == "pending"
    assert fake_api.last_request.params.get("project") == PROJECT_ID
    assert fake_api.last_request.json() == {
        "provider": "hosted",
        "slug": "support",
        "default_branch": "main",
    }


def test_delete_a_repository(fake_api: FakeAPI):
    fake_api.add("DELETE", f"/v1/repositories/{REPOSITORY_ID}", status=204)
    repos = repositories(fake_api)
    repos.delete(UUID(REPOSITORY_ID), project=PROJECT_ID)
    assert fake_api.last_request.params.get("project") == PROJECT_ID
    with pytest.raises(NotFoundError):
        repos.delete(PROJECT_ID)


def test_branches_page_by_cursor(fake_api: FakeAPI):
    pages = iter(
        [
            {
                "records": [{"name": "main", "sha": HEAD_SHA}],
                "count": 1,
                "next": "c1",
            },
            {
                "records": [
                    {
                        "name": "walk",
                        "sha": HEAD_SHA,
                        "committed_at": "2026-09-01T00:00:00Z",
                    }
                ],
                "count": 1,
                "next": None,
            },
        ]
    )
    fake_api.add_handler(
        "GET", BRANCHES, lambda _request: httpx.Response(200, json=next(pages))
    )
    branches = list(
        repositories(fake_api).branches(REPOSITORY_ID, sort="recent")
    )
    assert [b.name for b in branches] == ["main", "walk"]
    assert branches[1].committed_at is not None
    assert fake_api.last_request.params.get("cursor") == "c1"
    assert fake_api.last_request.params.get("sort") == "recent"


async def test_async_repository_writes(fake_api: FakeAPI):
    fake_api.add(
        "POST", "/v1/repositories", status=201, json_body=repository()
    )
    fake_api.add("DELETE", f"/v1/repositories/{REPOSITORY_ID}", status=204)
    fake_api.add(
        "GET",
        BRANCHES,
        json_body={
            "records": [{"name": "main", "sha": HEAD_SHA}],
            "count": 1,
            "next": None,
        },
    )
    repos = async_repositories(fake_api)
    await repos.create("support", seed_template="template-starter")
    assert fake_api.last_request.json()["seed_template"] == "template-starter"
    page = await repos.branches(REPOSITORY_ID, q="ma", limit=10)
    assert page.records[0].name == "main"
    assert fake_api.last_request.params.get("q") == "ma"
    await repos.delete(REPOSITORY_ID)
    assert fake_api.last_request.method == "DELETE"


ACCESS_TOKEN = f"/v1/repositories/{REPOSITORY_ID}/access-token"


def test_access_token_mints_a_grant(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        ACCESS_TOKEN,
        json_body={
            "provider": "github",
            "token": "ghs_secret",
            "expires_at": "2026-10-30T13:00:00Z",
            "repository": "acme/support",
        },
    )
    grant = repositories(fake_api).access_token(
        REPOSITORY_ID, permissions={"contents": "read"}
    )
    assert (grant.provider, grant.repository) == ("github", "acme/support")
    assert grant.token.get_secret_value() == "ghs_secret"
    assert "ghs_secret" not in repr(grant)
    assert fake_api.last_request.json() == {
        "permissions": {"contents": "read"}
    }


async def test_access_token_refused_without_a_runtime(fake_api: FakeAPI):
    fake_api.add(
        "POST",
        ACCESS_TOKEN,
        status=403,
        json_body={"detail": "runtime claim required"},
    )
    with pytest.raises(IntrospectionAPIError) as caught:
        await async_repositories(fake_api).access_token(REPOSITORY_ID)
    assert caught.value.status_code == 403
    assert fake_api.last_request.json() == {"permissions": {}}
