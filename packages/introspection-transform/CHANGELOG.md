# Changelog

## [0.9.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.8.0...introspection-transform-v0.9.0) (2026-12-20)


### Features

* **transform:** train_stages runs SFT then DPO in one session ([#374](https://github.com/introspection-org/introspection-python-sdk/issues/374)) ([e8cb5f2](https://github.com/introspection-org/introspection-python-sdk/commit/e8cb5f23de9c7643a62557053c4f49fade19f4d8))

## [0.8.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.7.2...introspection-transform-v0.8.0) (2026-12-03)


### Features

* **transform:** DPO on preference rows through the same LoRA calls as SFT ([#354](https://github.com/introspection-org/introspection-python-sdk/issues/354)) ([1d807cf](https://github.com/introspection-org/introspection-python-sdk/commit/1d807cff1b1cea569181743ecbb1e4eee2ed1de8))

## [0.7.2](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.7.1...introspection-transform-v0.7.2) (2026-12-03)


### Bug Fixes

* **transform:** a training step the provider never runs fails within its session's expiry ([#352](https://github.com/introspection-org/introspection-python-sdk/issues/352)) ([21c93aa](https://github.com/introspection-org/introspection-python-sdk/commit/21c93aafcb3d9f2275034224fe29896bf2519181))

## [0.7.1](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.7.0...introspection-transform-v0.7.1) (2026-12-01)


### Bug Fixes

* **transform:** a training step's loss:sum comes from its logprobs when unreported ([#348](https://github.com/introspection-org/introspection-python-sdk/issues/348)) ([069b142](https://github.com/introspection-org/introspection-python-sdk/commit/069b1423e9a0952499a637c9fe9a95023d3fe12f))

## [0.7.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.6.0...introspection-transform-v0.7.0) (2026-11-30)


### Features

* **transform:** a training row as the chat span it came from ([#341](https://github.com/introspection-org/introspection-python-sdk/issues/341)) ([f1566d1](https://github.com/introspection-org/introspection-python-sdk/commit/f1566d18c5dda3b24a053d738a8ecbbcc4c3efac))
* **transform:** add a Baseten Loops training adapter ([#342](https://github.com/introspection-org/introspection-python-sdk/issues/342)) ([c8355af](https://github.com/introspection-org/introspection-python-sdk/commit/c8355afa811fad4e14f5dfa6f1d596d6d6cacd87))

## [0.6.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.5.0...introspection-transform-v0.6.0) (2026-11-30)


### Features

* **transform:** report the provider's ids on every training step ([#340](https://github.com/introspection-org/introspection-python-sdk/issues/340)) ([01e1c99](https://github.com/introspection-org/introspection-python-sdk/commit/01e1c99a4a4598e9a32797dd3dccc722d782b6df))


### Bug Fixes

* **transform:** compute the held-out loss from logprobs when forward reports none ([#338](https://github.com/introspection-org/introspection-python-sdk/issues/338)) ([cff33e6](https://github.com/introspection-org/introspection-python-sdk/commit/cff33e6625582db714109959b25960ef5561a357))

## [0.5.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.4.0...introspection-transform-v0.5.0) (2026-11-30)


### Features

* **transform:** score held-out rows during training and report provider ids ([#336](https://github.com/introspection-org/introspection-python-sdk/issues/336)) ([0e36b63](https://github.com/introspection-org/introspection-python-sdk/commit/0e36b63dbe6d6da4c0bd1f789a854cee849c81ae))

## [0.4.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.3.0...introspection-transform-v0.4.0) (2026-11-30)


### Features

* **transform:** train for max_steps, report each step, render content parts ([#334](https://github.com/introspection-org/introspection-python-sdk/issues/334)) ([27f7ae0](https://github.com/introspection-org/introspection-python-sdk/commit/27f7ae002baf58c3bd5303d413735681dc874bc7))

## [0.3.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.2.0...introspection-transform-v0.3.0) (2026-11-30)


### Features

* **transform:** add a Fireworks and Tinker LoRA SFT loop behind extras ([#331](https://github.com/introspection-org/introspection-python-sdk/issues/331)) ([05dbcd4](https://github.com/introspection-org/introspection-python-sdk/commit/05dbcd49403409155b7b75a9744f100a21b65a6f))


### Bug Fixes

* **transform:** both extras install transformers and jinja2 ([#333](https://github.com/introspection-org/introspection-python-sdk/issues/333)) ([1c41594](https://github.com/introspection-org/introspection-python-sdk/commit/1c41594b69a3606430149ac07908bd9e569cc43e))

## [0.2.0](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.51.2...introspection-transform-v0.2.0) (2026-11-29)


### Bug Fixes

* **transform:** describe the training format in the package metadata ([#328](https://github.com/introspection-org/introspection-python-sdk/issues/328)) ([7c6d8e0](https://github.com/introspection-org/introspection-python-sdk/commit/7c6d8e021ad7296f88c849cc83c56085862f1304))

## [0.51.2](https://github.com/introspection-org/introspection-python-sdk/compare/introspection-transform-v0.1.0...introspection-transform-v0.51.2) (2026-11-29)


### ⚠ BREAKING CHANGES

* install introspection-transform and import introspection_transform; introspection-atif receives no further releases.

### Features

* rename introspection-atif to introspection-transform, with the training format ([#323](https://github.com/introspection-org/introspection-python-sdk/issues/323)) ([a62ddc1](https://github.com/introspection-org/introspection-python-sdk/commit/a62ddc15f113d3e10b924948a19ab6ed0d8f4659))


### Miscellaneous Chores

* release 0.51.2 with the cloud 0.87 walk snapshots ([#304](https://github.com/introspection-org/introspection-python-sdk/issues/304)) ([3a55b81](https://github.com/introspection-org/introspection-python-sdk/commit/3a55b81cb28723286875443465bd6d649802bde2))

## 0.1.0 (2026-11-24)


### Features

* introspection-atif, the GenAI-spans → ATIF projection as its own package ([#315](https://github.com/introspection-org/introspection-python-sdk/issues/315)) ([4941b01](https://github.com/introspection-org/introspection-python-sdk/commit/4941b01f6df2e3e33db45f27f6f46f1fe576731b))


### Miscellaneous Chores

* release 0.51.2 with the cloud 0.87 walk snapshots ([#304](https://github.com/introspection-org/introspection-python-sdk/issues/304)) ([3a55b81](https://github.com/introspection-org/introspection-python-sdk/commit/3a55b81cb28723286875443465bd6d649802bde2))

## Changelog
