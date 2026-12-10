# ADK Workflow and Gemini compatibility

**Decision (2026-12-10)**. Keep `SequentialAgent` on the existing lock for V1.6. Keep ADK and use `Workflow` as the first candidate for the V2 orchestration redesign. ADK 2.16.0 emits a deprecation warning for `SequentialAgent` and does not give a removal version in that warning. Google's documented gap for workflows nested inside an `LlmAgent` does not block this experiment because StudyGOAT uses a top-level orchestrator. [ADK Workflow guide for 2.16.0](https://github.com/google/adk-python/blob/v2.16.0/docs/guides/workflow/workflow/index.md) · [ADK deprecation discussion](https://github.com/google/adk-python/issues/5872)

## Reproduce the offline comparison

Use Python 3.14.3 and the repository's locked backend and test dependencies. The backend lock pins Google ADK 2.16.0 and `google-genai` 3.9.0. ADK 2.16.0 explicitly supports Gen AI SDK 3.x. [ADK 2.16.0 release notes](https://github.com/google/adk-python/releases/tag/v2.16.0)

```sh
python -m pip install --require-hashes -r backend/requirements.lock
python -m pip install -r requirements-test.txt
python -m pytest -q tests/test_adk_workflow_compat.py
```

The [test](../tests/test_adk_workflow_compat.py) runs the production sequence and a top-level Workflow built from clones of those four agents. Each run starts with a fresh in-memory ADK session and synthetic inputs. It uses the real scheduler, prompts, state interpolation, Tutor callback, and Search tool binding. It replaces Gemini's async generation method with canned text or a synthetic HTTP 429 before a provider request can be sent. The test runs in the existing offline CI suite and needs no credentials.

| Check | SequentialAgent | Workflow |
| --- | --- | --- |
| Stage order and session state | Mood → Planner → Tutor → Progress. Four text outputs are written to their expected state keys. | Same order and state keys. |
| Request context | Planner and Progress receive the original study request in the conversation history alongside upstream outputs. | Planner receives Mood's output as its sole message. Progress receives Tutor's output as its sole message. Both still get the configured state values in their system instructions. |
| Tutor privacy and Search binding | The Tutor callback sends only the study plan with the synthetic private phrase redacted. Tutor's Gemini request carries the native Google Search tool declaration. | Same request contents and tool declaration. |
| Successful events | The existing stage extractor reads all four text outputs. Each accepted event exposes the injected token usage. | Same stage extractor and token usage visibility in the stubbed run. |
| Planner provider failure | Mood completes. The runner raises the synthetic `ClientError` with code 429. Tutor and Progress are never called. | Same stopped execution and exception. Workflow emits a root error event before raising. The current extractor would treat that event as a stage failure, which could mask the existing provider-specific API response if the root were swapped directly. |

The Workflow graph is therefore viable on the pinned SDK, but the graph alone changes how the app supplies learning context. For example, a separate Mood summary can omit subjects, time budget, or learning preferences that the Planner currently sees in the original user message. Carry the required fields explicitly and keep private data out of the Search-enabled request.

## Gemini compatibility and release impact

- **SDK and request construction.** Both runners select `gemini-2.5-flash-lite` and construct Gemini requests with the locked SDK. The model card documents grounding with Google Search, and the offline test confirms Tutor constructs that tool binding. [Gemini 2.5 Flash-Lite model card](https://aistudio.google.com/docs/models/gemini-2.5-flash-lite)
- **Project access.** Google says access to `gemini-2.5-flash-lite` requires prior Gemini 2.5 usage and currently lists no shutdown date. A fresh contributor or deployment project may be unable to run generation with the configured model. Keep the current model for projects with access and treat fresh-project access as a separate release verification item. `gemini-3.5-flash-lite` is a candidate for a separate evaluation if project access blocks the release. [Gemini model deprecations](https://aistudio.google.com/docs/deprecations#gemini-2.5-flash-models)
- **Unverified.** The stub leaves real key/project eligibility, provider response quality, Search invocation and grounding metadata, transport retries, latency, and costs unverified. The in-memory experiment also leaves checkpoint and durable recovery behavior unverified. A later approved, budget-bounded smoke test should use synthetic study data to verify plain generation and grounded generation on the target project.

## V2 migration criteria

1. Define stage inputs explicitly. Pass the Planner the subjects, time budget, preferences, and validated pacing summary it needs. Pass the Tutor only the sanitized study plan. Give Progress explicit study inputs and learning history as those features become available.
2. Preserve the API's complete-or-fail persistence contract. Verify error mapping, cancellation and timeouts, missing or empty stage output, and failure events before switching the production runner.
3. Evaluate structured outputs, retry limits, and checkpoints separately. Add live Gemini verification only with approval and a fixed budget. Revisit the ADK upgrade in isolation if a future release removes `SequentialAgent` before the V2 runner is ready.
