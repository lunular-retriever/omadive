# Independent reliability and engineering improvement — Devin

Integration baseline `9e3ded7` includes M24 and the launcher rename. The cloud run used Ubuntu, Python 3.12 and the pinned dependencies. All 90 original tests passed before changes. The revised suite passed 98 tests plus a separate offscreen Qt lifecycle run. Follow-up cases cover retrying a failed workflow save and byte-exact CRLF rollback.

## Ranked findings and changes

| Priority | Evidence and impact | Change and cloud regression | Local acceptance |
|---|---|---|---|
| 1 | In `dive/planner.py`, changing focus during capture sent a scroll to a second editor. After approval, closing by name resolved a replacement editor. Pointer motion also separated the final check from the button press. | Planner and `dive/desktop.py` compare window identity, title and geometry across capture and dispatch. Close uses the approved address and rechecks the target. `tests/test_dispatch.py` records native commands, including a stable click, changed targets and cancellation mid-drag. | Test focus-follows-mouse, title changes and takeover on disposable windows. |
| 2 | In `dive/reasoning.py`, a valid first call dispatched even when the next call's JSON was incomplete. Invalid SSE data escaped the planner. | Check the batch's indices, names, IDs and argument objects before returning calls. Report malformed streams as blocked. `tests/test_m12.py` drives the real stream reader and planner over HTTPX MockTransport. | Check ordinary Strata text and fragmented tool replies with terminal finish reasons and zero-based contiguous indices. |
| 3 | In `dive/memory.py`, preferred focus moved a fixture off its requested workspace after final verification. The workflow still reported completion. | Verify placement, playback and exact preferred focus after the last mutation. `tests/test_m23.py` simulates stable and displaced focus and checks durable steps. | Run a multi-window workspace workflow twice and resume after interruption. |
| 4 | The worker passed a method that read the current GUI generation at confirmation time. A late request could adopt the replacement token. This was a code-level risk. | Bind the worker generation in `dive/ui.py` and check it through dialog settlement. `tests/m12_lifecycle.py` exercises obsolete callbacks, 24 approval cycles and capture. | Cancel a pending dialog and immediately redirect. |
| 5 | Atomic replacement in `packaging/install.py` detached a relative bindings symlink even on reload failure. | Write and roll back at the resolved target. `tests/test_m24.py` verifies link, content and mode through failure, repeated setup and removal. | On the next planned update check the target, backup and Hyprland config errors. |

## Cloud reproduction

From the checkout on Linux with Python 3.12 and Qt runtime libraries available, use a dedicated environment.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
bash tests/cloud.sh
```

The same entry point runs in GitHub Actions. It isolates XDG state, disconnects display variables and uses Qt offscreen. Native setup, models and credentials are unnecessary. The fixtures exercise specific transitions at existing adapter boundaries. Tool schemas, authorization and outcome checks still run per call. A runtime failure can leave earlier successful actions in effect.

## Remaining issues

- Compositor inspection and input are separate operations. A surface can intercept input after the final check. Already dispatched input cannot be recalled. More conservative checks may reject legitimate dynamic titles. Grounding accuracy and pointer timing need real applications.
- The GUI queue and serialized speech worker already address ownership and overlapping synthesis. Real microphone, echo, ONNX teardown and GPU behavior remain unmeasured. `dive/highlight.py` waits synchronously for child connection and acknowledgments. Measure stalls during a Quickshell restart before changing scheduling or capture ordering.
- The planner still interleaves observation, policy and verification. Keep the shared window comparison and existing bounded caches. Extract more logic only with behavioral tests. Traces use restricted metadata and workflow definitions use typed validation. Preserve explicit user intent and local storage when extending either.
- Installation has per-file backups. Failure after a successful compositor reload can still require manual restoration of service files. Preserve local approval edits and use the existing rollback procedure before switching revisions.

## Local Codex validation prompt

> Preserve local changes and approval settings. In an isolated checkout with existing local services, use disposable windows to check ordinary Strata text and tool streaming, one delegated toggle already in the desired state, focus or geometry changes during input, and cancel then redirect during approval. Verify actual events and no late input. Run a preferred-focus workflow twice and interrupt/resume it. Check bindings link and config errors only during an already planned update. Report observed outcomes and any skipped checks. Keep models, service defaults and personal data intact.
