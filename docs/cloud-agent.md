# Replaying an agent scenario

The cloud-agent-integration branch builds on [#1](https://github.com/lunular-retriever/omadive/pull/1) for streamed call validation, dispatch checks, generation-bound approvals and the isolated cloud runner. Check out the upper branch to test both together.

## Linux cloud run

Use Python 3.12. On Ubuntu 24.04 install libegl1, libgl1, libxkbcommon0 and libfontconfig1 for Qt. From the repository root run

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
bash tests/cloud.sh
```

GitHub Actions uses the same entry point. It isolates XDG storage, unsets compositor and display variables, runs unittest discovery and starts each Qt lifecycle script in a separate offscreen process. For one regression in the activated environment run

```sh
PYTHONPATH=upstream/src:tests python -m unittest test_agent_pipeline.AgentPipeline.test_launch_observe_move
```

Individual pipeline scenarios also put their trace and SQLite workflow files in temporary storage.

## Building a scenario

Start with tests/test_agent_pipeline.py. Keep all names and data synthetic.

1. Seed AgentFixture with windows, workspace IDs, players or checked states. Create disposable files under the test's temporary directory. SQLite workflows and metadata searches use the real storage code.
2. Queue one stream per planning turn. Supply tuples of function name and arguments, text, or a raw httpx.Response for malformed or failed requests. Increment turn for fresh call IDs. Reuse an ID to exercise duplicate suppression. The HTTP transport feeds the real StrataBrain stream parser.
3. Change the simulated state at a specific boundary. For example, set on_click to ignore input, toggle a different control or open a dialog. Use on_snapshot to move the window during grounding. The adapter returns Hyprland JSON, synthetic frame bytes and AT-SPI elements. The planner performs authorization, dispatch and verification.
4. Assert the ordered input log, resulting state, TaskState and user reply independently. Inspect sim.requests in memory for feedback sent into the next turn. Existing redacted traces help locate a failed phase. Replay uses the synthetic fixture because traces omit the underlying observations. Keep recorded desktop content and credentials out of fixtures and logs.

The direct workspace regressions originally dispatched workspace 7 for a request for 3 and launched an unrelated app before switching. Direct switches now derive their destination from the request and keep the workspace tool restriction through retries. The planner checks each call against that turn's offered schemas. Earlier authorized actions can persist after a later error.

Existing milestone tests cover malformed batches, guidance progression, scoped actions, speech coordination and presentation lifecycle individually. tests/agent_steering.py exercises the Qt submission queue and real inference worker together. An event holds the second response after launch. Redirection or takeover cancels it, then the transport returns an obsolete move during teardown. The test checks the final workspace, retained launch and rejection of late overlay events. The approval lifecycle script separately exercises stale handshakes.

## Native acceptance

The simulator models selected commands, a single monitor and simple controls. It cannot establish actual frame timing, input interception, AT-SPI coverage, Deixis accuracy, Qwen decisions, GPU performance or physical audio behavior. The steering test disables speech and replaces Quickshell publication. Real service startup, overlay restart, audio teardown and installer integration require local checks.

### Local Codex prompt

> Use an isolated checkout of the follow-up stacked on [#1](https://github.com/lunular-retriever/omadive/pull/1). Preserve local changes, bindings, approval preferences and model/service settings. Run bash tests/cloud.sh. With existing local services and disposable windows, check Strata launch and placement, redirect mid-turn, take over during grounding and cancel an unsaved-close approval. Verify actual focus, workspace, toggle state, absence of late input or highlights, and workflow resume after moving a window. Check Deixis, Quickshell restart, speech interruption and clean shutdown. During any planned install check linked bindings and compositor errors. Report observed outcomes, failures and skipped checks without saving personal content.
