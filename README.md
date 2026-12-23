# Omarchy Dive

A fully local desktop assistant for Omarchy, adapted from [Localdive](https://github.com/EschatiaLabs/localdive). It uses the existing authenticated Strata Qwen4 endpoint, native Wayland desktop tools, CPU Deixis visual grounding and CPU speech. The application is installed in this repository and runs as two user-scoped services.

See the [SVG architecture diagram](docs/architecture.svg) for the request, reasoning, authorization and desktop-control flow.

## Launch and use

- **Super+Ctrl+Shift+D** toggles the floating assistant. The physical shortcut was confirmed on this machine.
- **Super+Ctrl+Escape** invokes cancellation. The Stop button and `omarchy-dive cancel` stop speech, cancel the current request and prevent later queued actions.
- **Super+Ctrl+Alt+V** is global hold-to-talk. It is separate from Omarchy dictation on Alt+Space and the Omarchy Background switcher on Super+Ctrl+Space. Hold the chord while speaking, release to transcribe. The compact bar displays the recognized text and answer; ↗ expands the full conversation. The result remains for 12 seconds. The on-screen **Hold** button remains available. Settings selects English/German, microphone/output names or indices, automatic submission (default) or correction, and marker timeout. Enable **Speak replies** for audio answers. `omarchy-dive doctor --audio` lists devices.
- Releasing hold-to-talk closes the microphone. If a previous request is still cancelling, the pill shows that the microphone is off while it waits briefly for transcription. A missing release command is recovered through the Omarchy hold marker; the 30-second watchdog also remains active.
- **Guidance** is the default. Ask “Highlight the Settings button” or “Describe the screen.” Guidance uses read-only tools and click-through highlights. Markers expire after six seconds by default; the underlying application remains interactive.
- Guidance remains read-only until the user explicitly delegates a highlighted action or the remaining guided objective. The compact bar indicates the current authorization and activity.
- **Action** allows structured desktop control. For example, “Open Firefox,” “Switch to workspace 3,” “Type hello into the focused field,” or “Click the Save button.” App names resolve through installed desktop entries. Typing sends the exact requested ordinary text to the currently focused field; first focus or navigate to the intended application and field, and avoid using this for credentials or sensitive content. Ordinary native operations and reliably identified low-risk visual actions execute automatically. Consequential clicks require approval. For a Deixis-only target, Dive reconciles a focused crop with Qwen visual understanding and nearby OCR. A low-risk matched target can proceed automatically. If the target or state remains ambiguous, Dive observes again or requests clarification. Approval explains the consequence category. Visual actions check the active window and screenshot freshness. Denied/cancelled and stale targets are not clicked. Screen data is untrusted.
- Explicit Action-mode commands require an action tool call. If no tool runs or a tool fails, Dive reports that instead of claiming the task is complete.
- Hide closes the floating window while the services remain ready. Use the shortcut or launcher to bring it back. During active work, the compact bar provides pause, resume and stop controls.

```sh
omarchy-dive start       # start assistant and CPU grounding service
omarchy-dive toggle      # show/hide, starting the services if needed
omarchy-dive trace last  # latest bounded redacted execution trace
omarchy-dive cancel      # cancel current work, silence speech
omarchy-dive stop        # stop both assistant services independently of Strata
omarchy-dive status      # systemd status
omarchy-dive doctor      # local endpoint/model/device dependency checks
omarchy-dive doctor --audio
omarchy-dive text "Hello"          # optional streaming terminal interface
omarchy-dive text --desktop "List the open windows"
```

Start on demand is the default. To start the background assistant at each graphical login, run `systemctl --user enable omarchy-dive.service`. On the first reasoning request, the assistant starts the existing Strata service if it is inactive. It does not change or stop that service. `strata use iq2` and `strata use iq3` remain the existing manual, idle-aware controls. Both quantizations use `qwen4-35b-a3b`; the validation used IQ2.

## Configuration and resources

| Component | Configuration |
|---|---|
| Reasoning and native screenshot understanding | Existing authenticated Strata, `127.0.0.1:18281/v1`, alias `qwen4-35b-a3b`, IQ2 selected. 262,144 model context unchanged, bounded assistant conversation (~48k characters) and task text (~65k characters), estimated 16–32K-token working context; 1,024/4,096 output-token budgets, 4/18/26 model turns, up to 30 tool calls. Verified Strata reasoning effort none/low. |
| Grounding | Deixis 0.8B Q6_K + F16 projector, CPU llama.cpp b13547, loopback 18284, 4096 context, 6 threads, one slot, additional RAM prompt cache disabled. Unique AT-SPI/OCR before Deixis; one verified Qwen fallback for unresolved visual targets. |
| Speech | Sherpa-ONNX Whisper Small multilingual INT8 and Supertonic 3 multilingual int8, CPU 4 threads. On-demand load; microphone only while PTT held, max 30 seconds. |
| Desktop/UI | Native Hyprland IPC, grim, wtype, wlrctl virtual input, Qt Wayland compact/expanded interface, Quickshell layer-shell click-through markers, existing Omarchy colors. No uinput or root policy changes. |

Authentication is read from the existing private Strata credential file referenced by Pi. `OMARCHY_DIVE_API_KEY` can override it for a separately configured environment. No key is saved by the assistant. Images, audio and conversation history are in memory. Model files and runtime are locally pinned; setup downloads only missing artifacts and verifies checksums.

### Context-aware M8

- On activation Dive remembers the previously focused external window. Hyprland events invalidate the inexpensive desktop snapshot; window/workspace/monitor metadata is refreshed on demand and after actions. The assistant overlay is excluded. Installed applications, file metadata, accessibility, OCR, primary selection and images are acquired when relevant.
- Ask “What am I looking at?” for automatic focused-window vision. Qwen receives the image directly in its existing reasoning loop. Deixis is reserved for precise target location after accessibility and OCR. “Help me configure this application” uses interface-specific guidance; ask “Continue” after interacting with the highlighted control.
- Action mode can infer intermediate steps for requests such as “Find my most recently downloaded PDF and open it on workspace 4.” File discovery searches a specific non-hidden home directory with bounded traversal and returns newest-first modification times. Workspace, window and document observations are checked after actions. If a location opens without a matching window/title, Dive reports the outstanding verification.
- Task objectives, plans, recent outcomes, pending approvals and cancellation state stay in memory while the assistant is hidden. “Actually, use workspace 5 instead,” “Continue,” and “Undo that last change” use the prior task record; general undo still depends on the application's own reversible operations. Stop or PTT interruption prevents queued actions from running.
- Simple requests use reasoning effort none with a 45-second/4-turn ceiling; ordinary tasks use low effort with 180 seconds/18 turns; complex tasks use low effort with 300 seconds/26 turns. Total generated-token ceilings are 4,096/24,000/40,000; tool calls are capped at 30 and repeated operations are bounded. The local Strata provider and production context remain unchanged. Progress appears as tool activity, with the answer released after the tool loop has evaluated its results.
- Live checks covered verified workspace switching, PDF placement, contextual vision, guided progression, recovery, cancellation and a two-step autonomous settings fixture. M12 subsequently completed a Calculator arithmetic task and reached the Papers properties dialog without approval. Native accessibility support varies by app. See TESTS.md for the precise outcomes and remaining physical checks.

### M12 runtime, playback and diagnostics

- Say “Play music in Tidal” or “Pause music in Tidal.” Dive selects the installed named MPRIS player, reads current status, sends explicit Play/Pause only when necessary, and checks resulting status. When a named player is unavailable or ambiguous, the planner can launch/inspect the intended app or ask for clarification. Explicit toggle controls remain available for toggle requests.
- Visual and keyboard input distinguish delivery, observed screen change, and objective verification. Unique tool-call IDs are consumed once, partial streams cannot dispatch input, and repeated state-dependent actions require observable progress. A failed observation can be retried without repeating its input. The existing adaptive budget and independent consequence checks remain active.
- `omarchy-dive trace last` prints the latest compact JSON-lines trace. Up to 12 requests and 180 events per request are retained in `~/.local/state/omarchy-dive/traces/` (user-only files). Request text, typed text, filenames, window titles, free-form target labels, raw screenshots, audio and model reasoning are excluded. Common operation names, known safe arguments, tool call ordinals, coordinates, approval categories, timings, input/observation/verification results, cancellation and completion are retained. The trace reports model-based verification separately from native status checks.
- The latest native crash captured a worker releasing its approval Event while PySide was disconnecting the timer callback. Approval and capture notifications now stay on the GUI event pump, and approval dialogs complete asynchronously on the GUI thread. The actual crash was diagnosed from the core, and the affected lifecycle passed focused regression and live service interaction; long-term physical use remains the final stability check.

### M7 speech acceptance and measurements

Whisper Small INT8 uses only the quantized encoder/decoder (~359 MiB weights) and CPU execution. The physical shortcut and displaying the recognized text and answer were confirmed by the user. An official real human English sample (6.6 s) transcribed verbatim in 1.44 s warm with 2.56 s initial load. Synthetic short desktop commands took 0.84 s English and 1.01 s German (German was semantically correct, with inflection variation). With Qwen, Deixis and TTS active, memory available was 5.32 GiB before loading and about 4.58–4.65 GiB after requests; no swap-in occurred, approximately 143 MiB swap-out occurred over both cold loads/requests, PSI avg10 remained 0.16–0.32%. Actual microphone-command transcription quality still benefits from everyday user evaluation.

### Historical M0–M6 measurements (Whisper Tiny)

With Qwen IQ2, CPU Deixis and both speech models loaded, total GPU usage was 9,091/10,240 MiB and available system RAM was 5.50 GiB before and 5.37 GiB after a representative active request. Swap occupancy was about 4.0 GiB, with no change in `pswpin`/`pswpout` during the measured request and memory PSI avg10 0.00. The speech models were loaded in the voice test process while the production assistant and grounding services ran; ordinary UI operation loads them on demand.

| Test | Result |
|---|---:|
| Warm short reasoning response | 0.18 s |
| Qwen native vision fixture | 2.2 s |
| Deixis synthetic button / real screen target | 2.69 s / 4.77 s |
| OCR synthetic label | 0.47 s |
| English TTS / STT fixture | 0.59 s / 0.12 s |
| Synthetic voice request, reasoning and spoken playback | 3.18 s total, 0.55 s before playback |
| Native workspace dispatch | 0.004 s |
| Real visual action roundtrip (AT-SPI, freshness check, click) | 1.31 s excluding human approval |

A Deixis-grounded click was independently verified on a disposable native GUI fixture. The visible label changed from Unclicked to Clicked. See TESTS.md for exact coverage and known validation limits.

## Install, update and rollback

The repository is the application installation. Keep it at its current path. Prerequisites on Omarchy are `uv`, a C compiler, pkg-config, wayland-scanner/Wayland and xkbcommon development files, grim, wtype, Tesseract English data Quickshell and a functioning authenticated Strata installation. No system-wide installation was required. Allow at least 3 GiB disk space for setup, including temporary download space. Check disk space before setup, especially on this machine.

```sh
cd ~/Documents/projects/omarchy-dive
./omarchy-dive setup
```

Setup is repeatable and backs up the Hyprland bindings before adding an owned block. It creates the service files, desktop launcher and `~/.local/bin/omarchy-dive` symlink, then starts the application. For an update of this repository, rerun setup and `systemctl --user restart omarchy-dive.service` afterward. Upstream version pins are in DECISIONS.md. No repository is published.

To remove desktop integration:

```sh
omarchy-dive uninstall
```

This stops and removes the two assistant services, launcher and desktop entry, and removes only the marked Hyprland block. It retains the repository, downloaded assets and settings for reinstallation. Strata, Pi, Paseo and the visual workbench are independent. If the integration needs manual recovery, the first pre-install backup is `~/.local/state/omarchy-dive/bindings-1797775296434418741.lua`; use it for comparison and merge any later user edits. Normal uninstall is the preferred rollback. Setup and uninstall were exercised; repeated setup restores exactly four managed binding entries (toggle, cancel, press and release).

### Paths

- Project `~/Documents/projects/omarchy-dive`, `dive/` integration code, `upstream/` Localdive source, `native/wlrctl/`, `packaging/`, `tests/`.
- Settings `~/.config/omarchy-dive/settings.json` (created when settings are changed).
- Services `~/.config/systemd/user/omarchy-dive.service` and `omarchy-dive-grounding.service`.
- Shortcut config `~/.config/hypr/bindings.lua`, managed block `BEGIN OMARCHY DIVE` / `END OMARCHY DIVE`.
- Assets under `artifacts/` and dependencies under `.venv/` in this repository. These are ignored by Git.

## Continuous guidance

In Guidance mode, focus the application you want help with and say or type “Walk me through this” or “Help me configure the audio settings in this application.” Dive gives one interface-specific instruction, highlights a reliable target when available, and waits while you interact. After a meaningful, settled change it automatically observes the scoped application and reassesses the objective. Ordinary questions and one-off highlights remain on demand.

The compact bar shows the session status. Expand it for Repeat, Pause, Resume and End controls. You can also use hold-to-talk (Super+Ctrl+Alt+V) to ask follow-up questions, repeat, pause or continue. Say “Stop guiding me,” use End, or press Super+Ctrl+Escape to cancel immediately. If you switch to another application or workspace, observation pauses until you return to the guided application. Switching to Action mode ends the session; explicitly request any action you want Dive to perform.

Guided highlights use the existing click-through surface with a bounded 30-second lifetime. The lightweight observer keeps a small in-memory visual fingerprint and optionally checks the accessible target's state. It reacts to relevant Hyprland events and compares settled window samples with adaptive sampling while idle. Only meaningful changes trigger Strata. Continuous guidance is scoped to the original application/workspace and newly opened same-process windows and a unique same-process parent of a floating dialog; sensitive contexts and previously open unrelated windows are excluded. Tiny transient changes or permanently animated regions can be missed. If a necessary transition is missed, say “Continue” to request a fresh observation.

## Troubleshooting and known limitations

- Run `omarchy-dive doctor` and `omarchy-dive status`. Use `journalctl --user -u omarchy-dive.service -n 30` for startup diagnostics. If Strata is unavailable, use its existing `strata status` / `strata start` commands. Avoid manually interrupting another user's inference request.
- Only the current IQ2 configuration was exercised live. IQ3 remains supported through the existing alias; operating both configurations concurrently is outside scope. CPU grounding is chosen because the measured VRAM headroom is small.
- Deixis is imperfect. Published Q6 click accuracy is 45% on the same subset where Q4 scored 42%. The focused M16 comparison hit 9/12 real controls with Q6, 7/12 with Q4; see TESTS.md for limitations. Deixis-only targets are checked against Qwen vision and local surrounding evidence before ordinary autonomous clicks. Unresolved grounding remains a blocker. The current 2560×1440, scale-1 display is tested. Other monitor arrangements and scaling are implemented geometrically but unverified. Window capture is a visible composited region (covered parts are not recovered).
- No continuous microphone listening. Whisper currently produces a final transcript after PTT release rather than live partial text. Physical PTT with actual human input and visible transcript/answer was confirmed. German human speech accuracy remains to be rated. The waveform shows mic level; the recording hard limit is 30 seconds. Holding PTT during a response interrupts the old request and speech; the handler/watchdog/correction path was tested with an isolated simulated audio object.
- The current shell has no compatible Qt system-tray host. The shortcut and launcher remain available. Workspace switches, relative navigation, move active window, launch/focus, volume, GPU query and multi-step native tasks were verified through actual Strata. Other native controls (e.g. resize/arrange, media, monitor brightness and audio device switching) are implemented but not each live-tested. Direct drag and uncertain visual inputs remain conservative. The stop binding is registered; its physical-key activation was not separately tested.
- This project uses a repeatable user-scoped installer rather than an Arch PKGBUILD. No external API or cloud inference is configured.

## Attribution

Localdive 0.2.5 pinned at `f668bbe12e76e58ee689af8632a4c514271dd407` is preserved under `upstream/`, including its Apache-2.0 license and attribution. Native virtual-pointer support adapts MIT-licensed [wlrctl](https://git.sr.ht/~brocellous/wlrctl), pinned `c6bc60820bb8786c7509e651bcae9393a738f180`. The Deixis GGUF and upstream voice model licenses are described in DECISIONS.md and Localdive's voice registry. Deixis is Apache-2.0, Whisper MIT, Supertonic OpenRAIL-M.

## M14 hands-free conversation

Open Dive and select **Conversation**, or use the tray menu's Start / end conversation item. The compact bar stays visible during the explicitly active session. Conversation replies are spoken by default, with a separate saved **Speak replies** preference from ordinary PTT. Expand with ↗ for the full written answer, speech toggle and mode selection. Use **Mic** in the compact bar or **Mute mic** in the expanded panel to temporarily close microphone capture. Unmute to continue with the previous task and context. End from the expanded **End conversation** button, the tray, or say “Stop listening” / “Gespräch beenden”. Super+Ctrl+Escape remains the immediate emergency stop. The existing Super+Ctrl+Alt+V physical hold-to-talk shortcut remains available throughout a session and also works without a session. Its correction setting and 30s watchdog are unchanged. No new global binding was installed. For scriptable local control, use `omarchy-dive conversation-toggle` and `omarchy-dive conversation-mute`.

The microphone is opened only during an explicitly active, unmuted session or PTT. The bar and tray indicate open capture. CPU Silero VAD retains a 512 ms in-memory pre-roll and uses a configurable base silence duration of 800 ms. Short uninterrupted speech can finish sooner, while hesitations and longer speech receive extra time. A 30-second cap and stream heartbeat/queue-overrun checks bound conversation turns. Settings expose 400–1800 ms base silence and a 15–1800-second inactivity timeout (default 180 seconds). Whisper Small INT8 warms up on detected speech and re-decodes captured prefixes periodically. The bar labels these real offline recognition previews **Partial**. The full utterance is decoded independently for submission or review. Whisper’s current Sherpa model uses offline decoding. Idle listening never invokes Whisper or Strata. Capture closes during final transcription and playback, with a 350 ms guard after playback. Audio and transcripts remain in memory. Journal entries contain state and numeric latency.

Dive listens during reasoning and the preparation of verified speech, until the first synthesized audio is ready. Detected speech cancels the previous request and clears its highlight. Recording continues with pre-roll, then final transcription enters the existing serialized session. Already delivered actions may remain in effect. During audible playback, half-duplex turn-taking closes the microphone. Hold-to-talk interrupts playback and pending reasoning, and hands-free listening resumes after the new reply. A temporary WebRTC echo-cancellation route worked with digitally mixed synthetic audio. Physical echo rejection, background speech and speaker attribution still require acoustic acceptance. The test route was removed and existing audio devices and defaults are preserved. Use microphone mute when other people or media are speaking.

Guided sessions remain read-only and use the same scoped observer. Speech onset defers new guided observations, and interrupts an outstanding guided reasoning request before further instruction or action. Later questions and “Continue” retain the guided objective and reassess the interface. For a request to take over, switch explicitly to Action mode and restate the intended task. Consequential actions still require separate approval. An active conversation does not grant authorization. Verified replies are split into speakable sentence chunks and markup/code fences are omitted from speech. Longer details stay in the expanded response. The planner still buffers unverified tool results, so speech only begins once a reply is safe to deliver. Existing visual progress is available during longer tasks. Proactive spoken progress messages are outside the current half-duplex playback handoff.

### Human acceptance

1. Start a conversation in Guidance mode with an installed app focused. Ask two short questions without touching the microphone controls and verify the answers are contextual and capture reopens after each spoken reply.
2. Ask for a guided walkthrough, then ask a question while Dive is thinking. Verify the prior reasoning stops, the question is heard and the guided objective is retained. Say “Continue”, perform a step, and wait for the next instruction.
3. While Dive speaks, physically hold Super+Ctrl+Alt+V, interrupt with “Wait, what do you mean?”, and release. Verify speech stops promptly, a new turn is understood, and capture resumes. Hands-free acoustic interruption during playback is currently unavailable.
4. Check ordinary background sound and media at your actual listening volume. Mute the microphone when needed. Verify Dive's own playback does not produce a new transcript.
5. Mute/unmute, say “Stop listening”, start again, press Super+Ctrl+Escape, and verify microphone indication and capture close. Try a short inactivity timeout in Settings. Then verify ordinary hidden hold-to-talk still works with the session ended.

## M15 daily-use acceptance

The assistant can inspect an unfocused visible application in Guidance mode. Try “What files are visible in the file browser on the right?”, “Compare these two windows”, or “What is happening on my screen?” A partially overlapped window may have uncertain regions masked, and an invisible or entirely occluded window cannot be read. Focus remains where it was for observation.

- In Action mode, try “Play music in Tidal”, a Calculator calculation, and opening an explicit URL in Firefox. Named installed apps and native URL navigation are preferred.
- In Guidance mode with **Speak replies** unchecked, try “Walk me through calculating 7 plus 5 in Calculator.” Follow the readable bubble near the highlighted control. Use repeat, pause/resume, or the stop control, and Super+Ctrl+Escape to cancel.
- Ordinary short answers appear in a click-through desktop bubble, and longer answers remain in the expanded conversation. The compact bar includes the expand control.
- On actual test runs, the EasyEffects menu benefited from accessibility recovery and the Style row from enlarged OCR. Some small visual/state controls remain difficult, especially when an application exposes incomplete accessibility context. One EasyEffects reverse-toggle request still stalled and the original saved setting was restored directly. The new implementation has not received fresh human usability ratings.

See TESTS.md for measured real-app outcomes, resource observations and the remaining physical/multi-monitor acceptance checks. Synthetic-text live desktop previews are under the ignored `artifacts/screenshots/m15/` directory.

## M16 visual grounding and resource usage

Dive uses the unique physical accessibility control within a named settings row when available, including its checked state. For explicit enable/disable requests, it checks that state before input, verifies the result, and skips an already-satisfied setting. If a visual target is absent or rejected, Dive can ask Qwen for one coordinate proposal and check it in a marked detail image. Full-window context is kept by default; narrow regions are useful when the relevant panel is known. A stale or uncertain target stops input. Guidance uses the same localization checks and fresh marker geometry, with no actuation.

Voice models are released after approximately five idle minutes outside active turns and conversations, then loaded again when needed. No optional Strata profile was introduced. The previous Q4_K_M grounder remains an available rollback on this installation. To temporarily roll back, stop Dive, change `Deixis-0.8B-Q6_K.gguf` to `Deixis-0.8B-Q4_K_M.gguf` in `~/.config/systemd/user/omarchy-dive-grounding.service`, run `systemctl --user daemon-reload`, then `omarchy-dive start` and `omarchy-dive doctor` after the model loads. To restore Q6, reverse the filename substitution and repeat the same stop/reload/start sequence. Only the Dive service is switched; use the existing Strata commands for its own idle-aware model selection.

M17 latency diagnostics are available through `omarchy-dive trace`. The bounded local trace includes inference first-delta time, reported prompt/cache token counts, payload size, capture/localization and post-action verification durations. Trace contents remain redacted. Explicit native commands use compact first-turn inference and exact checked-state controls use native verification where available.

## M18 — Personalization and reusable workflows

Dive remembers only explicitly requested preferences. Say “Remember that I prefer Zen as my browser”, “Remember that my research projects are in /home/myuser/research”, or “From now on, use shorter replies.” Ask “What do you remember about my preferences?”, “Change my browser preference to Firefox”, or “Forget my browser preference.” Response style and answer language are remembered defaults. Microphone, speech output, recognition language and approval settings remain in the existing Settings dialog. No automatic memory suggestions or passive learning run.

Create a workflow with “Create a workflow called Study Setup that opens Calculator on workspace 2 and Papers on workspace 3, then focuses workspace 2.” Use “Run Study Setup” or “Prepare my Study Setup” in Action mode. Explicitly say “preferred browser” or refer to a named saved application/directory preference for dynamic resolution at execution time. App and directory steps may omit workspace placement. Ask “Show me my saved workflows”, “What does Study Setup do?”, “Change Study Setup so Papers opens on workspace 4”, “Rename Study Setup to Reading Setup”, or “Delete Reading Setup.” After a completed native task, say “Save what we just did as my study setup.” Dive saves verified durable native intentions. If the task includes unsupported actions, it asks for an explicit definition of the reusable portion. Workflows support installed applications, directories, documents, newest matching files, workspace placement/focus, tiled or floating windows, preferred focus, and named media play/pause. See M23 below for parameters, optional steps, fallbacks and exact location verification. Generic clicks, keyboard input, shell commands and arbitrary application settings remain outside the workflow schema.

The local SQLite store is `$XDG_DATA_HOME/omarchy-dive/memory.sqlite3` (default `~/.local/share/omarchy-dive/memory.sqlite3`), mode 0600. It is independent of chat and execution diagnostics. It contains only explicit preference values and workflow definitions. Current instructions override stored defaults. Use `omarchy-dive memory list`, `omarchy-dive memory list workflow`, `omarchy-dive memory delete preference browser`, `omarchy-dive memory clear preference`, or `omarchy-dive memory clear workflow`. “Clear persistent memory” removes both categories. To export locally, run `(umask 077; omarchy-dive memory export > ~/dive-memory.json)`. The CLI also accepts `memory put preference '<JSON object>'` and `memory put workflow '<JSON object>'` with the same validated schema as the export. Keep backups private. Workflows use the current mode, cancellation and authorization policy each time they are explicitly invoked; there is no scheduler or stored approval.

## Interactive sessions (M19)

- Use the text field while Dive is busy. Opening the expanded assistant during autonomous work pauses its input, and submitting a correction supersedes the active turn. Push-to-talk and hands-free speech during reasoning use the same handoff. Speech playback remains half-duplex.
- In a guided session, say “Click that for me”, “Enable this option”, or “Do the remaining steps for me”. A referenced highlighted control authorizes one attempted action in its observed window; the latter delegates the current walkthrough in its application. Consequential actions follow your existing approval preference. After a delegated turn, the guide remains available for explanations, corrections and Continue. To explicitly leave the current objective, start with “New task” followed by the new request.
- Pause stops further desktop input and retains the task. Resume or say “Continue” to reassess the actual current state. My control switches to Guidance and keeps the unfinished objective for subsequent assistance. Stop ends the task; the existing emergency stop shortcut remains available. The tray and `omarchy-dive pause`, `omarchy-dive resume`, `omarchy-dive takeover` provide explicit controls from the desktop. Physical input does not automatically pause Dive on this Hyprland installation.
- Run a saved workflow with a temporary adjustment, for example “Prepare my Study Setup, but use workspace 4 instead of workspace 2 today” or “Open my Study Setup, but omit the browser”. You can pause, correct and resume the effective arrangement. An unrecognized or ambiguous adjustment asks for clarification. Explicitly edit the saved workflow to change subsequent runs.

### Visual assistance

Dive's compact bar and floating visual instructions use a persistent native Wayland presentation. The bar offers context-specific Repeat, Pause/Resume, My control, Open and Stop actions. Open retains the full conversation and text entry. Visual guidance uses target-relative bubbles, rings and observed control bounds. Action-mode clicks can display an assistant pointer and delivery indicator. Turn off **Show assistant pointer** in Settings if you prefer less visual feedback. All essential feedback is available with spoken replies disabled.


## M23 — Generalized workflows and application integration

- Create a named workflow using ordinary language, with parameters of type directory, file, application, workspace or text. Give required parameters, optional parameters and explicit defaults. For example, “Create a workflow called Reading Setup with a required directory parameter called course and a workspace parameter defaulting to 4. Open that course directory and its newest PDF on the selected workspace.” Ask “Show my saved workflows” to review the resulting definition.
- Invoke with “Run Reading Setup with course /absolute/course folder and workspace 6”, or “Prepare Reading Setup for Solid State Physics” when the named directory preference exists. Remember that specific location explicitly first. Quote paths containing argument separators. Current arguments override defaults for this invocation. “Use workspace 4 instead of workspace 2 today”, “Omit the browser”, and “Skip step 2” adapt the active workflow. Save or edit explicitly to change the persistent version. Missing required arguments prompt a clarification. Reply with “Actually with <parameter> <value>” or repeat the named invocation.
- “Save this desktop arrangement as my coding setup” captures supported windows on the current workspace. To include other workspaces explicitly say “Save this desktop arrangement on workspaces 2 and 4 as my coding setup.” Exact Folio directories and Papers PDFs, installed application identities, workspace relationships, tiled/floating state and preferred focus are saved where observable. Dive reports unsupported app contents and omitted ambiguous windows. Hyprland manages the precise tiling geometry. Restoring leaves unrelated windows alone.
- Native location checks use the installed Folio process's current working directory corroborated by its visible title, and the Papers process's unique open PDF path corroborated by the document window. Both require a unique same-user process/window association. Opening an already verified location reuses its window. Other applications can open files via installed MIME associations, but some require visual verification and cannot reliably restore the precise document. Browser URLs and known settings destinations still use the existing native opening route.
- File discovery searches a specific explicitly supplied or remembered ordinary folder, or an observed current Folio folder when referred to explicitly. Search by name and exact extension, optionally in subdirectories. Results are ordered by modification time. Searches exclude hidden paths and symlinks, and are bounded by elapsed time and entry count. Dive cannot claim the newest file if that traversal was incomplete.
- The execution loop resolves prerequisites before delivery. A declared optional step can skip an unavailable prerequisite, and an app step can specify a fallback installed app. Remaining steps reconcile fresh desktop state after a pause or correction, keeping satisfied outcomes. Current authorization, mode, scoped delegation and cancellation apply; temporary parameter bindings and unfinished tasks stay in RAM.
