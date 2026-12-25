# Changelog

## [0.60.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.59.1...v0.60.0) (2026-12-25)


### Features

* model the website login fields ([#382](https://github.com/introspection-org/introspection-python-sdk/issues/382)) ([a0e7e22](https://github.com/introspection-org/introspection-python-sdk/commit/a0e7e222d6d0c014bd22930be583c553ee094fe4))

## [0.59.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.59.0...v0.59.1) (2026-12-25)


### Bug Fixes

* read a task whose kind this SDK does not know ([#380](https://github.com/introspection-org/introspection-python-sdk/issues/380)) ([e05df0e](https://github.com/introspection-org/introspection-python-sdk/commit/e05df0e9ff2670eba6003ceaf7b7a710af198fea))

## [0.59.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.58.1...v0.59.0) (2026-12-11)


### Features

* model the Workload Authorization Grant fields ([#368](https://github.com/introspection-org/introspection-python-sdk/issues/368)) ([5dda786](https://github.com/introspection-org/introspection-python-sdk/commit/5dda786a0ee0fce6df9cdf98f93a58c9395b53c4))

## [0.58.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.58.0...v0.58.1) (2026-12-06)


### Miscellaneous Chores

* release 0.58.1 with the walk that adds its own signing key ([#362](https://github.com/introspection-org/introspection-python-sdk/issues/362)) ([1f3ca26](https://github.com/introspection-org/introspection-python-sdk/commit/1f3ca26071fe9c165adf492e7fa6f1ece7e531a3))

## [0.58.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.57.1...v0.58.0) (2026-12-06)


### Features

* **aauth:** sign and verify with ML-DSA-65 beside Ed25519 ([#359](https://github.com/introspection-org/introspection-python-sdk/issues/359)) ([389b5d8](https://github.com/introspection-org/introspection-python-sdk/commit/389b5d8134da80e9f4a5d4d4add5b232c7e968bd))

## [0.57.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.57.0...v0.57.1) (2026-12-05)


### Bug Fixes

* **walk:** expect the template-starter seed ([#356](https://github.com/introspection-org/introspection-python-sdk/issues/356)) ([2a08ef3](https://github.com/introspection-org/introspection-python-sdk/commit/2a08ef35cd655007cca5f0cf33bb2a9e9d880f17))

## [0.57.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.56.0...v0.57.0) (2026-12-02)


### Features

* model inference endpoints (kind inference) and their deployment ([#350](https://github.com/introspection-org/introspection-python-sdk/issues/350)) ([9a9ceda](https://github.com/introspection-org/introspection-python-sdk/commit/9a9ceda272a6b96ab6db991299c3fae456cf07ab))

## [0.56.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.55.0...v0.56.0) (2026-11-30)


### Features

* model an endpoint's training provider and the training kind ([#346](https://github.com/introspection-org/introspection-python-sdk/issues/346)) ([bd101b5](https://github.com/introspection-org/introspection-python-sdk/commit/bd101b555a32d74a0e4b7b85172ea10416fa6985))

## [0.55.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.54.0...v0.55.0) (2026-11-30)


### Features

* model the training specs a Recipe defines ([#345](https://github.com/introspection-org/introspection-python-sdk/issues/345)) ([2c243cf](https://github.com/introspection-org/introspection-python-sdk/commit/2c243cf21c6734aa8851b0b0269a22a537d08fcb))
* **transform:** add a Baseten Loops training adapter ([#342](https://github.com/introspection-org/introspection-python-sdk/issues/342)) ([c8355af](https://github.com/introspection-org/introspection-python-sdk/commit/c8355afa811fad4e14f5dfa6f1d596d6d6cacd87))

## [0.54.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.53.1...v0.54.0) (2026-11-29)


### ⚠ BREAKING CHANGES

* install introspection-transform and import introspection_transform; introspection-atif receives no further releases.

### Features

* rename introspection-atif to introspection-transform, with the training format ([#323](https://github.com/introspection-org/introspection-python-sdk/issues/323)) ([a62ddc1](https://github.com/introspection-org/introspection-python-sdk/commit/a62ddc15f113d3e10b924948a19ab6ed0d8f4659))

## [0.53.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.53.0...v0.53.1) (2026-11-25)


### Bug Fixes

* **tasks:** decode the finishing status and any status yet to come ([#320](https://github.com/introspection-org/introspection-python-sdk/issues/320)) ([866df50](https://github.com/introspection-org/introspection-python-sdk/commit/866df504a6c0dbec29de2c31fc8222237434966b))

## [0.53.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.52.0...v0.53.0) (2026-11-24)


### Features

* introspection-atif, the GenAI-spans → ATIF projection as its own package ([#315](https://github.com/introspection-org/introspection-python-sdk/issues/315)) ([4941b01](https://github.com/introspection-org/introspection-python-sdk/commit/4941b01f6df2e3e33db45f27f6f46f1fe576731b))

## [0.52.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.51.1...v0.52.0) (2026-11-20)


### Features

* **issues:** make task_id optional on issue creation ([#308](https://github.com/introspection-org/introspection-python-sdk/issues/308)) ([d0f2e08](https://github.com/introspection-org/introspection-python-sdk/commit/d0f2e08a65ecf1209b6955913895c10d2c79132f))


### Bug Fixes

* **streaming:** split SSE lines only at CRLF, LF or CR ([#307](https://github.com/introspection-org/introspection-python-sdk/issues/307)) ([63f74b8](https://github.com/introspection-org/introspection-python-sdk/commit/63f74b81322ae303d2515bd81db2050e6860265e))

## [0.51.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.51.0...v0.51.1) (2026-11-19)


### Bug Fixes

* **api:** model cloud 0.87's project previous_slugs and slug rename, simulate tasks, judgement scores and routine skip member ([#301](https://github.com/introspection-org/introspection-python-sdk/issues/301)) ([07ac40c](https://github.com/introspection-org/introspection-python-sdk/commit/07ac40cf3abcc082c203fd90ff8d504607dbb184))

## [0.51.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.50.0...v0.51.0) (2026-11-19)


### ⚠ BREAKING CHANGES

* **issues:** `Issue`, `IssueCreate`, `IssueUpdate` and `IssueEvidence` no longer have `links`, `files`, `events` or `spans`, and `issues.create` no longer takes them. Read `Issue.attachments`; write `attachments` on create and `add_attachments` / `remove_attachments` on update.

### Features

* **issues:** attachments discriminated on kind, with add_attachments and remove_attachments ([#287](https://github.com/introspection-org/introspection-python-sdk/issues/287)) ([fe04022](https://github.com/introspection-org/introspection-python-sdk/commit/fe04022e2f0640306bd746f66564d7b3412f4a11))
* **tasks:** open a run from AG-UI messages and load ATIF trajectories ([#284](https://github.com/introspection-org/introspection-python-sdk/issues/284)) ([a843a5c](https://github.com/introspection-org/introspection-python-sdk/commit/a843a5c8c9f844d28e8290f65db10d7eccb32f2f))

## [0.50.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.49.0...v0.50.0) (2026-11-19)


### Features

* **otel:** bring back traced OpenAI embeddings, name gen_ai keys on Attr, and set dependency floors only ([#285](https://github.com/introspection-org/introspection-python-sdk/issues/285)) ([74637ea](https://github.com/introspection-org/introspection-python-sdk/commit/74637eabe3460e3ea05f026410db6542a41ccd1b))

## [0.49.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.48.0...v0.49.0) (2026-11-17)


### Features

* **files:** ttl_seconds on files.upload ([#280](https://github.com/introspection-org/introspection-python-sdk/issues/280)) ([3d7774f](https://github.com/introspection-org/introspection-python-sdk/commit/3d7774fde4d3909be70eff4dd71ce3bc69de979c))

## [0.48.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.47.0...v0.48.0) (2026-11-17)


### Features

* **events:** run_id on the routines.triggered payload ([#278](https://github.com/introspection-org/introspection-python-sdk/issues/278)) ([64473f1](https://github.com/introspection-org/introspection-python-sdk/commit/64473f13e88507c0cba221d263b030cf4ac59fe6))

## [0.47.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.46.0...v0.47.0) (2026-11-16)


### Features

* **routines:** a schedule trigger's member_idle_seconds and the member_idle skip reason ([#276](https://github.com/introspection-org/introspection-python-sdk/issues/276)) ([3a758b9](https://github.com/introspection-org/introspection-python-sdk/commit/3a758b99c8141ad70d218efac86fd0bc1dc2acd4))

## [0.46.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.45.0...v0.46.0) (2026-11-16)


### ⚠ BREAKING CHANGES

* routine triggers as one union discriminated on type; schedules are triggers ([#274](https://github.com/introspection-org/introspection-python-sdk/issues/274))

### Features

* **conversations:** resume an export oldest-first and order items ([#266](https://github.com/introspection-org/introspection-python-sdk/issues/266)) ([e33ae7a](https://github.com/introspection-org/introspection-python-sdk/commit/e33ae7a38b69c30a4b5327280aaf8984863cb613))
* routine triggers as one union discriminated on type; schedules are triggers ([#274](https://github.com/introspection-org/introspection-python-sdk/issues/274)) ([4016033](https://github.com/introspection-org/introspection-python-sdk/commit/40160336b497de4a938ba2f43e288b3d13cc4918))

## [0.45.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.44.0...v0.45.0) (2026-11-16)


### Features

* model a routine's budget_exhausted ([#273](https://github.com/introspection-org/introspection-python-sdk/issues/273)) ([4833349](https://github.com/introspection-org/introspection-python-sdk/commit/48333498a5c9fc643f44253cd83c8cac42078acf))
* model a runtime's enabled and disabled_at ([#271](https://github.com/introspection-org/introspection-python-sdk/issues/271)) ([69655f4](https://github.com/introspection-org/introspection-python-sdk/commit/69655f416632557143a8ea1050390acdd8c73f47))

## [0.44.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.43.0...v0.44.0) (2026-11-15)


### ⚠ BREAKING CHANGES

* webhook connector secrets are a sub-resource (connectors.secrets) ([#268](https://github.com/introspection-org/introspection-python-sdk/issues/268))
* ApiKeys.acknowledge() and ApiKeyAcknowledgement are removed; the server route is being retired.
* `client.automations` / `runner.automations` is now `client.routines` / `runner.routines` (`Automations` / `AsyncAutomations` are `Routines` / `AsyncRoutines`), and `introspection_sdk.schemas.automations` is `introspection_sdk.schemas.routines` with every `Automation*` type renamed `Routine*` (`Routine`, `RoutineCreateRequest`, `RoutineUpdateRequest`, `RoutineKind`, `RoutineTriggerType`, `RoutineTriggerResponse`, ...). `AutomationTriggeredEvent` / `AutomationSkippedEvent` (and payloads) are `RoutineTriggeredEvent` / `RoutineSkippedEvent`, with event names `introspection.routines.triggered` / `introspection.routines.skipped`. The `automation_id` filters and fields are `routine_id` (`tasks.list(require_routine_id=...)`, `events.list(routine_id=...)`, `Task.routine_id`, `RoutineTriggerResponse.routine_id`); skip reasons are `routine_deleted` and `no_live_task_for_routine`. No aliases are kept. This release requires a data plane serving /v1/routines (introspection-cloud#4051).

### Features

* remove api_keys.acknowledge ([#269](https://github.com/introspection-org/introspection-python-sdk/issues/269)) ([94a0a15](https://github.com/introspection-org/introspection-python-sdk/commit/94a0a15409a44ea7232a9c6da43bba2821d55b2e))
* rename automations to routines; webhook secrets per type; trigger with parameters files ([#265](https://github.com/introspection-org/introspection-python-sdk/issues/265)) ([1a44502](https://github.com/introspection-org/introspection-python-sdk/commit/1a44502f774629d94802d8607afede4d4281989f))
* webhook connector secrets are a sub-resource (connectors.secrets) ([#268](https://github.com/introspection-org/introspection-python-sdk/issues/268)) ([2a16438](https://github.com/introspection-org/introspection-python-sdk/commit/2a164388c078ac017059ec966a19a7625e50f466))

## [0.43.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.42.0...v0.43.0) (2026-11-13)


### ⚠ BREAKING CHANGES

* `connectors.connections` (`Connections`, `AsyncConnections`) is removed, with `schemas.connectors.Connection`, `ConnectionCreateRequest` and `ConnectionCreateSubjectType`. Read and delete connections with `client.connections` (`get`, `list(connector_id=...)`, `delete`); registering a caller-supplied token has no replacement. `connectors.connections.get_token(...)` moves to `connectors.get_token(...)`.

### Features

* drop connectors.connections and model introspection-cloud's connection integrations ([#260](https://github.com/introspection-org/introspection-python-sdk/issues/260)) ([c96450c](https://github.com/introspection-org/introspection-python-sdk/commit/c96450cf10079a353c612f42bc8d686ebf6ff9d4))


### Bug Fixes

* model the automation trigger's new fields and hold an API key's requested scopes ([#263](https://github.com/introspection-org/introspection-python-sdk/issues/263)) ([636f6a2](https://github.com/introspection-org/introspection-python-sdk/commit/636f6a2a769256d1ff293498d7c9d7494581a55e))

## [0.42.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.41.0...v0.42.0) (2026-11-12)


### Features

* **tags:** model a tag's archived_at, replaced_by and archived_names; rename and list archived tags ([#255](https://github.com/introspection-org/introspection-python-sdk/issues/255)) ([49e036c](https://github.com/introspection-org/introspection-python-sdk/commit/49e036c6f99eb3a2fedbd490af498e8453dcc9fa))

## [0.41.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.40.0...v0.41.0) (2026-11-10)


### ⚠ BREAKING CHANGES

* drop annotations.navigation; GET /v1/annotations/navigation is gone ([#253](https://github.com/introspection-org/introspection-python-sdk/issues/253))

### Bug Fixes

* drop annotations.navigation; GET /v1/annotations/navigation is gone ([#253](https://github.com/introspection-org/introspection-python-sdk/issues/253)) ([e2bf8a7](https://github.com/introspection-org/introspection-python-sdk/commit/e2bf8a7a161a4d138b6e2400b9863e511854fd59))

## [0.40.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.39.0...v0.40.0) (2026-11-10)


### ⚠ BREAKING CHANGES

* **annotations:** `AnnotationState` no longer has `annotator_member_ids`, `has_comment`, `latest_comment`, `latest_comment_member_id` or `updated_by_member_id`.
* an AG-UI event the SDK does not model streams through as an UnknownEvent ([#249](https://github.com/introspection-org/introspection-python-sdk/issues/249))

### Features

* **annotations:** follow the narrowed annotation row; read comments with include; add the JSON-lines conversation export ([#248](https://github.com/introspection-org/introspection-python-sdk/issues/248)) ([a27c644](https://github.com/introspection-org/introspection-python-sdk/commit/a27c644d57fcc3187ce483cbc5aed679ce7833ce))


### Bug Fixes

* an AG-UI event the SDK does not model streams through as an UnknownEvent ([#249](https://github.com/introspection-org/introspection-python-sdk/issues/249)) ([34f2966](https://github.com/introspection-org/introspection-python-sdk/commit/34f2966e184c4fdf60f0329b3daf302807525ae8))
* every response model keeps the fields the API adds (extra="allow") ([#246](https://github.com/introspection-org/introspection-python-sdk/issues/246)) ([8162155](https://github.com/introspection-org/introspection-python-sdk/commit/8162155b4af6a86db53c78ca2401c02323043630))
* text() reads a snapshot, delta or run error it could not model instead of returning partial text ([#250](https://github.com/introspection-org/introspection-python-sdk/issues/250)) ([4e4e781](https://github.com/introspection-org/introspection-python-sdk/commit/4e4e781a7dcf1902c35a576d73d427c7a067077c))

## [0.39.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.38.0...v0.39.0) (2026-11-10)


### ⚠ BREAKING CHANGES

* model the project git_origin ([#240](https://github.com/introspection-org/introspection-python-sdk/issues/240))

### Reverts

* model the project git_origin ([#240](https://github.com/introspection-org/introspection-python-sdk/issues/240)) ([924ff16](https://github.com/introspection-org/introspection-python-sdk/commit/924ff16d3b997b6806b8da0a81dcf529ed747f36))

## [0.38.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.37.0...v0.38.0) (2026-11-09)


### Features

* **projects:** model the project git_origin ([#239](https://github.com/introspection-org/introspection-python-sdk/issues/239)) ([6567227](https://github.com/introspection-org/introspection-python-sdk/commit/6567227c29bf5ac316a39386b3e0a94f1c1d56ad))
* **schemas:** add opt-in strict decoding of responses ([#237](https://github.com/introspection-org/introspection-python-sdk/issues/237)) ([6a1536d](https://github.com/introspection-org/introspection-python-sdk/commit/6a1536ddeeb1fe27f255c145aac7752b75bed58b))

## [0.37.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.36.0...v0.37.0) (2026-11-05)


### Features

* **integrations:** add integration access tokens and repositories ([#235](https://github.com/introspection-org/introspection-python-sdk/issues/235)) ([92122f4](https://github.com/introspection-org/introspection-python-sdk/commit/92122f461b938e2a52ef6e9ca3c919bf87b29941))
* **issues:** add the Data Plane issues client ([#236](https://github.com/introspection-org/introspection-python-sdk/issues/236)) ([74398f2](https://github.com/introspection-org/introspection-python-sdk/commit/74398f296964ad6db0ff93c5e78ce13b4ac018a2))


### Bug Fixes

* **walk:** record through introspection-cloud's SDK Walks workflow ([#232](https://github.com/introspection-org/introspection-python-sdk/issues/232)) ([f543775](https://github.com/introspection-org/introspection-python-sdk/commit/f543775c0c39c372004b1084952b52fc9cd719e2))

## [0.36.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.35.0...v0.36.0) (2026-11-02)


### ⚠ BREAKING CHANGES

* **walk:** schemas.connections.Connection.member_id is UUID | None; it is None for a project-owned connection.

### Features

* **walk:** call every platform route through a typed SDK method ([#228](https://github.com/introspection-org/introspection-python-sdk/issues/228)) ([8f0fd99](https://github.com/introspection-org/introspection-python-sdk/commit/8f0fd99febed09bad7ecc8ef0d4dfbc6f37efa35))

## [0.35.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.34.0...v0.35.0) (2026-10-30)


### Features

* **atif:** keep tool span results on observation results ([#226](https://github.com/introspection-org/introspection-python-sdk/issues/226)) ([fc714d9](https://github.com/introspection-org/introspection-python-sdk/commit/fc714d90c2a8080fb0cf4f25fb21ca5b90a3aca9))

## [0.34.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.33.0...v0.34.0) (2026-10-28)


### Features

* read runtime peerings ([#224](https://github.com/introspection-org/introspection-python-sdk/issues/224)) ([e92a6b8](https://github.com/introspection-org/introspection-python-sdk/commit/e92a6b867ddfd5880d88a206abb5d8488043ed9d))
* **walk:** call every walk route through a typed SDK method ([#222](https://github.com/introspection-org/introspection-python-sdk/issues/222)) ([7f8776f](https://github.com/introspection-org/introspection-python-sdk/commit/7f8776fa56073aa5c8bc1efc9ce36a34ae1f4d74))

## [0.33.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.32.1...v0.33.0) (2026-10-27)


### Features

* **runtimes:** model the runtime's group and image source fields ([#218](https://github.com/introspection-org/introspection-python-sdk/issues/218)) ([f4353e5](https://github.com/introspection-org/introspection-python-sdk/commit/f4353e56f67f63e40f48d167205c63a8bb3194a9))
* **tasks:** send compose, recipe_git_commit_sha and runtime_id on a task create ([#220](https://github.com/introspection-org/introspection-python-sdk/issues/220)) ([e3c2683](https://github.com/introspection-org/introspection-python-sdk/commit/e3c26830b5afea8fcba9e6502782f0cee6486686))

## [0.32.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.32.0...v0.32.1) (2026-10-24)


### Bug Fixes

* **walk:** a poll reads a 404 as not yet ([#211](https://github.com/introspection-org/introspection-python-sdk/issues/211)) ([60350f9](https://github.com/introspection-org/introspection-python-sdk/commit/60350f98ccfe43911509ef38b0deb88b9387d42e))
* **walk:** concurrent walks never sweep each other's project ([#212](https://github.com/introspection-org/introspection-python-sdk/issues/212)) ([2872a16](https://github.com/introspection-org/introspection-python-sdk/commit/2872a165143017aeb185924aef268b9b6e8e19d7))

## [0.32.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.31.0...v0.32.0) (2026-10-23)


### Features

* add the project administration and eval resources the CLI calls ([#192](https://github.com/introspection-org/introspection-python-sdk/issues/192)) ([0f58dd9](https://github.com/introspection-org/introspection-python-sdk/commit/0f58dd976a3050e9ea3f37998e0ab44388ba941b))

## [0.31.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.30.1...v0.31.0) (2026-10-23)


### ⚠ BREAKING CHANGES

* **conversations:** `IntrospectionContent` is replaced by `IntrospectionContains` and `IntrospectionAttributes.content` by `.contains`; the `content` keyword is now `contains`.

### Features

* **conversations:** filter items with contains and drop operation_name ([#191](https://github.com/introspection-org/introspection-python-sdk/issues/191)) ([16ce9ad](https://github.com/introspection-org/introspection-python-sdk/commit/16ce9ad1e72e778f994f12092b115215c6564cef))

## [0.30.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.30.0...v0.30.1) (2026-10-22)


### Bug Fixes

* **aauth:** accept the Person Server's own auth token as the presented token; release 0.1.0 ([#197](https://github.com/introspection-org/introspection-python-sdk/issues/197)) ([8446faa](https://github.com/introspection-org/introspection-python-sdk/commit/8446faa2f62da422c906b62d991878ac0030f60b))

## [0.30.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.29.1...v0.30.0) (2026-10-22)


### ⚠ BREAKING CHANGES

* **aauth:** Store.put_approval is insert_approval, and the Access Server's Store.put_pending is insert_pending.

### Features

* **aauth:** introspection-aauth, a Person Server and Access Server library ([#193](https://github.com/introspection-org/introspection-python-sdk/issues/193)) ([46f26e8](https://github.com/introspection-org/introspection-python-sdk/commit/46f26e869417bf8e8df88687958266b25ece38c9))

## [0.29.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.29.0...v0.29.1) (2026-10-21)


### Bug Fixes

* **examples:** show the helpers each docs region calls ([#187](https://github.com/introspection-org/introspection-python-sdk/issues/187)) ([be3ed3d](https://github.com/introspection-org/introspection-python-sdk/commit/be3ed3d0396d245bb5883bf4ab28025192138ab3))

## [0.29.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.28.0...v0.29.0) (2026-10-20)


### Features

* **examples:** docs reference snippet regions and a CI examples check ([#177](https://github.com/introspection-org/introspection-python-sdk/issues/177)) ([ea195ed](https://github.com/introspection-org/introspection-python-sdk/commit/ea195ed774e983c04d1339c76bc4f2169e9b7bc9))
* **examples:** Python snippet regions for the docs' pattern pages ([#176](https://github.com/introspection-org/introspection-python-sdk/issues/176)) ([7d43ad7](https://github.com/introspection-org/introspection-python-sdk/commit/7d43ad75b6dfa424eb33d47274166ab0a73ea3bf))

## [0.28.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.27.0...v0.28.0) (2026-10-15)


### ⚠ BREAKING CHANGES

* **tags:** `client.project_labels` is now `client.tags`, `ProjectLabels`/`AsyncProjectLabels` are `Tags`/`AsyncTags`, and `ProjectLabel{,Create,Update}` are replaced by `Tag`, `TagCreate` and `TagUpdate`, which take a `TagKind`.

### Features

* **tags:** the tag catalogue, keyed by access or annotation ([#173](https://github.com/introspection-org/introspection-python-sdk/issues/173)) ([5169979](https://github.com/introspection-org/introspection-python-sdk/commit/51699792d4d95f8a2e04263ec4fa654ba6c25f72))

## [0.27.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.26.0...v0.27.0) (2026-10-14)


### ⚠ BREAKING CHANGES

* **connectors:** `approval_policy` and `person_server_mode` are removed from Connector, ConnectorCreateRequest and `connectors.create()`, along with the ConnectorApprovalPolicy and ConnectorPersonServerMode enums. The control plane no longer accepts or returns either field; AAuth policy (Cedar entities and member attributes) replaces them.

### Features

* **connectors:** AAuth connectors with Cedar policy entities, and member policy attributes ([#171](https://github.com/introspection-org/introspection-python-sdk/issues/171)) ([f2c0510](https://github.com/introspection-org/introspection-python-sdk/commit/f2c05102a3867cafaecffc6fb163ae91d173db48))
* **proxy:** route proxy-native sessions through the standard env proxy ([#169](https://github.com/introspection-org/introspection-python-sdk/issues/169)) ([ad84db7](https://github.com/introspection-org/introspection-python-sdk/commit/ad84db740a04b461fe1eeb8a62bd2b5136a5f281))

## [0.26.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.25.0...v0.26.0) (2026-10-12)


### Features

* project a conversation's GenAI spans onto a Harbor ATIF trajectory ([#164](https://github.com/introspection-org/introspection-python-sdk/issues/164)) ([74c6cf8](https://github.com/introspection-org/introspection-python-sdk/commit/74c6cf8ddc3633bb7f37a8b779bb40511797b784))

## [0.25.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.24.0...v0.25.0) (2026-10-10)


### ⚠ BREAKING CHANGES

* **conversations:** the conversation reads no longer accept share_id; passing it raises TypeError. Drop the argument — shared conversations appear in ordinary reads, and the API ignored the value.

### Code Refactoring

* **conversations:** drop the share_id read parameter ([#167](https://github.com/introspection-org/introspection-python-sdk/issues/167)) ([4de5520](https://github.com/introspection-org/introspection-python-sdk/commit/4de5520cfd20fabb9b0b12784a070af86135d229))

## [0.24.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.23.0...v0.24.0) (2026-10-10)


### Features

* **shares:** tag shares, visible_from update, and ambient reads ([#165](https://github.com/introspection-org/introspection-python-sdk/issues/165)) ([755f129](https://github.com/introspection-org/introspection-python-sdk/commit/755f129ac4c31e5e3e78e2c6369f1cbbd2a5ce87))

## [0.23.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.22.0...v0.23.0) (2026-10-07)


### Features

* open a runner by Runtime slug without listing; library-specific User-Agent ([#162](https://github.com/introspection-org/introspection-python-sdk/issues/162)) ([5d3f3ad](https://github.com/introspection-org/introspection-python-sdk/commit/5d3f3ada417268080e8a170dbcb2bc68fbe88ed4))

## [0.22.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.21.0...v0.22.0) (2026-10-06)


### Features

* **automations:** add automations resource ([#159](https://github.com/introspection-org/introspection-python-sdk/issues/159)) ([bd1438e](https://github.com/introspection-org/introspection-python-sdk/commit/bd1438ee2af8f464975c06f8c986057ee14fcba1))
* **dataplane:** share one Protocol between client and Runner, add connections ([#161](https://github.com/introspection-org/introspection-python-sdk/issues/161)) ([ed6514a](https://github.com/introspection-org/introspection-python-sdk/commit/ed6514ae58706b8e67bda07ed34a6486ea10ec9f))
* **files:** accept tags and metadata on file create ([#151](https://github.com/introspection-org/introspection-python-sdk/issues/151)) ([b8de857](https://github.com/introspection-org/introspection-python-sdk/commit/b8de857370eed633f4836a0fd93f792ed5eeed7f))
* **files:** filter file lists by metadata ([#154](https://github.com/introspection-org/introspection-python-sdk/issues/154)) ([bc7306b](https://github.com/introspection-org/introspection-python-sdk/commit/bc7306b66ca22849aa9f69a0a832a2877cc36fbc))
* **members:** add client.members with tags and metadata ([#158](https://github.com/introspection-org/introspection-python-sdk/issues/158)) ([d0e4e75](https://github.com/introspection-org/introspection-python-sdk/commit/d0e4e754a59584a4fd87adfb50dcb47b745df22f))
* native email-code sign-in, pluggable credentials and OAuth error mapping ([#157](https://github.com/introspection-org/introspection-python-sdk/issues/157)) ([6674ddd](https://github.com/introspection-org/introspection-python-sdk/commit/6674ddd85790b48e378cb908cc27649bb8829db0))
* **otel:** add log_event for custom events; track delegates to it ([#160](https://github.com/introspection-org/introspection-python-sdk/issues/160)) ([cc22e75](https://github.com/introspection-org/introspection-python-sdk/commit/cc22e7508fdb1c8411e3701b62d245aadf5ae169))


### Bug Fixes

* **streaming:** reject incomplete output and resume nonterminal closes ([#153](https://github.com/introspection-org/introspection-python-sdk/issues/153)) ([bafb412](https://github.com/introspection-org/introspection-python-sdk/commit/bafb41294e1290e07b6c51a005517cb040b8ba84))

## [0.21.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.20.0...v0.21.0) (2026-09-29)


### Features

* add repository merges ([#149](https://github.com/introspection-org/introspection-python-sdk/issues/149)) ([3104ba6](https://github.com/introspection-org/introspection-python-sdk/commit/3104ba6fb7a9af754a0243d129f153e6a82d9aff))
* **connectors:** add custom app search, OAuth discovery and authorize binding ([#148](https://github.com/introspection-org/introspection-python-sdk/issues/148)) ([66c05bf](https://github.com/introspection-org/introspection-python-sdk/commit/66c05bf464daa7eb1c5e49d1a27bf67ca6571415))

## [0.20.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.19.0...v0.20.0) (2026-09-24)


### Features

* add repository commits ([#147](https://github.com/introspection-org/introspection-python-sdk/issues/147)) ([3ed44b4](https://github.com/introspection-org/introspection-python-sdk/commit/3ed44b4ef50b96db12ce9aeadee49f80258ed09e))
* add repository contents ([#145](https://github.com/introspection-org/introspection-python-sdk/issues/145)) ([540eb79](https://github.com/introspection-org/introspection-python-sdk/commit/540eb7993fa73a77a781dd6d89e18a566217ac54))

## [0.19.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.18.0...v0.19.0) (2026-09-02)


### Features

* **connectors:** support Pipedream applications ([#141](https://github.com/introspection-org/introspection-python-sdk/issues/141)) ([e77538c](https://github.com/introspection-org/introspection-python-sdk/commit/e77538c74474a817b6e0ce8df80c53e1385325c5))


### Bug Fixes

* **proxy:** route scoped egress through development relay ([#143](https://github.com/introspection-org/introspection-python-sdk/issues/143)) ([4b149d6](https://github.com/introspection-org/introspection-python-sdk/commit/4b149d682263667f080d7531c0555709be89d4eb))

## [0.18.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.17.0...v0.18.0) (2026-08-31)


### Features

* **proxy:** add selectable httpx2 and httpx transports ([#139](https://github.com/introspection-org/introspection-python-sdk/issues/139)) ([3e0e32c](https://github.com/introspection-org/introspection-python-sdk/commit/3e0e32c5a2904f3c9aa92c062f49d95f5ec02feb))

## [0.17.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.16.0...v0.17.0) (2026-08-27)


### ⚠ BREAKING CHANGES

* the public `transport=` argument on IntrospectionClient, AsyncIntrospectionClient and the auth helpers now needs an httpx2 transport; an `httpx` one raises TypeError. The same applies to responses and errors the SDK re-raises (`httpx2.Response`, `httpx2.HTTPError`) and to tests pinning requests with `httpx2.MockTransport`. Plain values (float timeouts, base URLs) are unaffected. httpx2 also verifies TLS against the OS trust store rather than a bundled certifi copy; set SSL_CERT_FILE / SSL_CERT_DIR or pass your own ssl.SSLContext where that matters.

### Features

* Add span annotations and project labels client ([#137](https://github.com/introspection-org/introspection-python-sdk/issues/137)) ([0a76427](https://github.com/introspection-org/introspection-python-sdk/commit/0a76427db201fc1c0f62ab39d1e0a3d29382ef18))
* build the SDK on httpx2 instead of httpx ([#138](https://github.com/introspection-org/introspection-python-sdk/issues/138)) ([5ceed8d](https://github.com/introspection-org/introspection-python-sdk/commit/5ceed8d7bf5df644a2df4c015e0e7e015815101a))
* **conversations:** add conversation metadata ([#136](https://github.com/introspection-org/introspection-python-sdk/issues/136)) ([e91e3f4](https://github.com/introspection-org/introspection-python-sdk/commit/e91e3f4b4eda124f3d82a0038ccbd141f0fb02a2))


### Bug Fixes

* expose conversation task titles ([2144e6c](https://github.com/introspection-org/introspection-python-sdk/commit/2144e6ce07fa7eba928ea5a7b672177bacfd0cd1))

## [0.16.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.15.1...v0.16.0) (2026-08-13)


### Features

* **connectors:** add connectors, connections, and the install link ([#129](https://github.com/introspection-org/introspection-python-sdk/issues/129)) ([dd62d31](https://github.com/introspection-org/introspection-python-sdk/commit/dd62d31bcdb0b4746021bd61da6aac2026f9bf22))


### Bug Fixes

* drop the client-side ten-repository cap; correct the `ref` field doc ([#131](https://github.com/introspection-org/introspection-python-sdk/issues/131)) ([d54f5dc](https://github.com/introspection-org/introspection-python-sdk/commit/d54f5dc97196ce2ea1c87e60f97c4fe4594438a6))
* stop start() drifting from create(), expose file tags, and drop identity_key ([#133](https://github.com/introspection-org/introspection-python-sdk/issues/133)) ([c6840ca](https://github.com/introspection-org/introspection-python-sdk/commit/c6840cadb717ee0ce745e686391789ab9458c7c2))

## [0.15.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.15.0...v0.15.1) (2026-08-10)


### Bug Fixes

* **ci:** remove competing release tagger ([#127](https://github.com/introspection-org/introspection-python-sdk/issues/127)) ([18aa376](https://github.com/introspection-org/introspection-python-sdk/commit/18aa376666102f3c52c1b527a769ac7e8bc06b4d))

## [0.15.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.14.0...v0.15.0) (2026-08-10)


### ⚠ BREAKING CHANGES

* AnthropicInstrumentor, GeminiInstrumentor, IntrospectionTracingProcessor, IntrospectionCallbackHandler, IntrospectionConversationsSession, traced_embeddings_create, async_traced_embeddings_create, REDACTED_THINKING_CONTENT, and the convert_responses_* converters are removed, along with the per-framework install extras for those SDKs.
* experiments.create/update/delete and recipes.create/update/delete are removed. Use the CLI to author definitions.

### Features

* add complete conversation export parity ([#121](https://github.com/introspection-org/introspection-python-sdk/issues/121)) ([990760b](https://github.com/introspection-org/introspection-python-sdk/commit/990760be3db9a112856ba8316ad64dc6a9494f62))
* align the SDK with the current API and the runner-plane boundary ([#116](https://github.com/introspection-org/introspection-python-sdk/issues/116)) ([490c92d](https://github.com/introspection-org/introspection-python-sdk/commit/490c92d99a4fc4bb6b48c06af1af41645ebb132c))


### Bug Fixes

* stop resolve() depending on a filter the API never had ([#119](https://github.com/introspection-org/introspection-python-sdk/issues/119)) ([8c3e900](https://github.com/introspection-org/introspection-python-sdk/commit/8c3e90078e86f29782894af333d3a0103c8d1dd2))


### Code Refactoring

* minimal REST + OTel surface, and the defect pass over it ([#120](https://github.com/introspection-org/introspection-python-sdk/issues/120)) ([4569eb1](https://github.com/introspection-org/introspection-python-sdk/commit/4569eb1b28113132157a6523310aeccb2ccdeb88))

## [0.14.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.13.0...v0.14.0) (2026-08-08)


### Features

* **conversations:** add summary resources and agent selection ([#113](https://github.com/introspection-org/introspection-python-sdk/issues/113)) ([053a6a8](https://github.com/introspection-org/introspection-python-sdk/commit/053a6a8a17fc3612c0a572a526defffb836c76eb))

## [0.13.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.12.0...v0.13.0) (2026-08-06)


### Features

* **tasks:** add `files` to task and task-run create ([#111](https://github.com/introspection-org/introspection-python-sdk/issues/111)) ([5aa45e1](https://github.com/introspection-org/introspection-python-sdk/commit/5aa45e15a279fb92231d28f580c127dc14d1b3dc))

## [0.12.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.11.0...v0.12.0) (2026-08-05)


### ⚠ BREAKING CHANGES

* **conversations:** `ConversationItem`, `ConversationItemList`, `ConversationSummary`, `ConversationResponse`, `IntrospectionMetadata` and `SpanEvent` are removed. Both conversation reads now return `GenAiSpan`.

### Features

* **conversations:** replace the flat conversation models with GenAiSpan ([#108](https://github.com/introspection-org/introspection-python-sdk/issues/108)) ([38877ae](https://github.com/introspection-org/introspection-python-sdk/commit/38877aeaf1975221f9d517375d46489e1f988bb7))

## [0.11.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.10.0...v0.11.0) (2026-07-29)


### Features

* **otel:** trace embedding usage metadata ([#96](https://github.com/introspection-org/introspection-python-sdk/issues/96)) ([925ca8a](https://github.com/introspection-org/introspection-python-sdk/commit/925ca8a70be4d53066ee098835d5bf4d123d2121))
* paginate conversation items with opaque cursors ([#100](https://github.com/introspection-org/introspection-python-sdk/issues/100)) ([d6624c2](https://github.com/introspection-org/introspection-python-sdk/commit/d6624c23680dbca52fe9c02ba4bb722bd9424420))

## [0.10.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.9.0...v0.10.0) (2026-07-29)


### Features

* route tasks to a named dev server via INTROSPECTION_DEV_TARGET ([#98](https://github.com/introspection-org/introspection-python-sdk/issues/98)) ([3497ef9](https://github.com/introspection-org/introspection-python-sdk/commit/3497ef9a55c69214ffc3ef1149bc1c9f5beab190))


### Bug Fixes

* drop CLEAR from TaskRunKind ([#92](https://github.com/introspection-org/introspection-python-sdk/issues/92)) ([4d132ca](https://github.com/introspection-org/introspection-python-sdk/commit/4d132ca5a9b8f4f7067b9d141faeb74dd7cffb03))

## [0.9.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.8.0...v0.9.0) (2026-07-24)


### ⚠ BREAKING CHANGES

* **experiments:** ExperimentCreate requires runtime_group_id, arms, and goal_json; ExperimentHandle.end()/AsyncExperimentHandle.end() no longer accept winning_arm_label/notes.
* RuntimeResolutionMode is removed from introspection_sdk.schemas.

### Features

* add environment_ref to Runtime; drop RuntimeResolutionMode ([#88](https://github.com/introspection-org/introspection-python-sdk/issues/88)) ([b3e8d06](https://github.com/introspection-org/introspection-python-sdk/commit/b3e8d061795268cc0155b36dd553ad623b5eb89b))


### Bug Fixes

* **experiments:** align the experiments contract with the CP API ([#87](https://github.com/introspection-org/introspection-python-sdk/issues/87)) ([d476b36](https://github.com/introspection-org/introspection-python-sdk/commit/d476b360c93243902e7914f3b8d89da2dbd226f5))

## [0.8.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.7.1...v0.8.0) (2026-07-18)


### ⚠ BREAKING CHANGES

* runner.events.list()/iterate() now take a required event_name (exactly one of the six IntrospectionEventName families) and return the discriminated Event union (common envelope + nested typed payload). RawEvent, LensObservation, PatternGrainEvent, EventRecord, EventGrain, and EventInclude are deleted, along with the grain, include, event_name_prefix, q, and q_regex params. Family-scoped filters (observation: conversation_ids/lens/pattern_id/include_superseded/ severities/runtime_group_unattributed; pattern: lens/status) pass through and are server-validated. Rows with an event_name outside the known family set are skipped client-side (counted + debug-logged), never raised. Arrow decode handles the new envelope-columns + payload-struct wire shape, and a new columnar accessor (runner.events.arrow() / runner.conversations.arrow()) yields one pyarrow.Table per page with a read_all() concatenation convenience ([arrow] extra, lazy import).

### Features

* runner events/metrics reads — typed six-family events, Arrow decode + columnar arrow() ([#80](https://github.com/introspection-org/introspection-python-sdk/issues/80)) ([69a5313](https://github.com/introspection-org/introspection-python-sdk/commit/69a53139721509609e909b19fd9ce9b178523b8a))


### Bug Fixes

* align SDK execution contracts ([#85](https://github.com/introspection-org/introspection-python-sdk/issues/85)) ([4e22329](https://github.com/introspection-org/introspection-python-sdk/commit/4e2232905fc8ae33706760947813b78750526f0e))
* keep runtime SDK surface read and run only ([#86](https://github.com/introspection-org/introspection-python-sdk/issues/86)) ([4758764](https://github.com/introspection-org/introspection-python-sdk/commit/4758764755ea34690b8ea95369718a28f2f6afdb))

## [0.7.1](https://github.com/introspection-org/introspection-python-sdk/compare/v0.7.0...v0.7.1) (2026-07-15)


### Bug Fixes

* align conversations API with server contract ([#78](https://github.com/introspection-org/introspection-python-sdk/issues/78)) ([6dbba77](https://github.com/introspection-org/introspection-python-sdk/commit/6dbba77a8a846942c73619ceac80b38fd31a26b2))

## [0.7.0](https://github.com/introspection-org/introspection-python-sdk/compare/v0.6.5...v0.7.0) (2026-07-05)


### Features

* **ci:** adopt release-please for versioning; rename VERSION to version.txt ([#74](https://github.com/introspection-org/introspection-python-sdk/issues/74)) ([b478fba](https://github.com/introspection-org/introspection-python-sdk/commit/b478fbacbb1e7f0d86f7b268375f64fe3a5917a4))
* **ci:** release-please cuts the tag on release-PR merge ([#76](https://github.com/introspection-org/introspection-python-sdk/issues/76)) ([f0e95bf](https://github.com/introspection-org/introspection-python-sdk/commit/f0e95bf67c3f5fa3a225302a1490161420ec303e))
