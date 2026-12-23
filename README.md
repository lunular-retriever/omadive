# Omarchy Dive

A fully local desktop assistant for Omarchy, adapted from [Localdive](https://github.com/EschatiaLabs/localdive). It uses the existing authenticated Strata Qwen4 endpoint, native Wayland desktop tools, CPU Deixis visual grounding and CPU speech. The application is installed in this repository and runs as two user-scoped services.

See the [SVG architecture diagram](docs/architecture.svg) for the request, reasoning, authorization and desktop-control flow.

## Quick start and daily use

- **Super+Ctrl+Shift+D** toggles the floating assistant. The physical shortcut was confirmed on this machine.
- **Super+Ctrl+Escape** invokes cancellation. The Stop button and `omarchy-dive cancel` stop speech, cancel the current request and prevent later queued actions.
- **Super+Ctrl+Alt+V** is global hold-to-talk. It is separate from Omarchy dictation on Alt+Space and the Omarchy Background switcher on Super+Ctrl+Space. Hold the chord while speaking, release to transcribe. The compact bar displays the recognized text and answer; ↗ expands the full conversation. The result remains for 12 seconds. The on-screen **Hold** button remains available. Settings selects English/German, microphone/output names or indices, automatic submission (default) or correction, and marker timeout. Enable **Speak replies** for audio answers. `omarchy-dive doctor --audio` lists devices.
- Releasing hold-to-talk closes the microphone. If a previous request is still cancelling, the pill shows that the microphone is off while it waits briefly for transcription. A missing release command is recovered through the Omarchy hold marker; the 30-second watchdog also remains active.
- **Guidance** is the default. Ask “Highlight the Settings button” or “Describe the screen.” Guidance uses read-only tools and click-through highlights. Markers expire after six seconds by default; the underlying application remains interactive.
- Guidance remains read-only until the user explicitly delegates a highlighted action or the remaining guided objective. The compact bar indicates the current authorization and activity.
- **Action** allows structured desktop control. For example, “Open Firefox,” “Switch to workspace 3,” “Type hello into the focused field,” or “Click the Save button.” App names resolve through installed desktop entries. Typing sends the exact requested ordinary text to the currently focused field; first focus or navigate to the intended application and field, and avoid using this for credentials or sensitive content. Ordinary native operations and reliably identified low-risk visual actions execute automatically. By default consequential clicks require approval. For a Deixis-only target, Dive reconciles a focused crop with Qwen visual understanding and nearby OCR. A low-risk matched target can proceed automatically. If the target or state remains ambiguous, Dive observes again or requests clarification. Approval explains the consequence category. Visual actions check the active window and screenshot freshness. Denied/cancelled and stale targets are not clicked. Screen data is untrusted.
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
| Speech | Sherpa-ONNX Whisper Small multilingual INT8 and Supertonic 3 multilingual int8, CPU 4 threads. On-demand load; microphone during explicit PTT or hands-free sessions; PTT max 30 seconds. |
| Desktop/UI | Native Hyprland IPC, grim, wtype, wlrctl virtual input, Qt Wayland compact/expanded interface, Quickshell layer-shell click-through markers, existing Omarchy colors. No uinput or root policy changes. |

Authentication is read from the existing private Strata credential file referenced by Pi. `OMARCHY_DIVE_API_KEY` can override it for a separately configured environment. No key is saved by the assistant. Images, audio and conversation history are in memory. Model files and runtime are locally pinned; setup downloads only missing artifacts and verifies checksums.

Dive identifies the previously active external window and can inspect visible unfocused windows. Structured native operations precede accessibility, OCR and semantic visual grounding. Tasks have bounded time, tool and reasoning budgets. The local execution trace records redacted outcomes and timings. See TESTS.md for milestone-specific evidence.

## Install, update and rollback

The repository is the application installation. Keep it at its current path, without spaces in the path. Omarchy with its Lua Hyprland configuration and a native Wayland graphical session is supported. Strata must expose the authenticated loopback alias; the default credential lookup uses Pi’s provider configuration and the Strata state directory. Prerequisites on Omarchy are `uv`, a C compiler, pkg-config, wayland-scanner/Wayland and xkbcommon development files, grim, wtype, Tesseract English data Quickshell and a functioning authenticated Strata installation. No system-wide installation was required. Allow at least 3 GiB disk space for setup, including temporary download space. Check disk space before setup, especially on this machine.

```sh
cd ~/Documents/projects/omarchy-dive
./omarchy-dive setup
```

Setup checks prerequisites, reuses pinned compatible dependencies and artifacts, and backs up existing managed bindings, service definitions and desktop entry in a private timestamped integration directory before changes. It creates the service files, desktop launcher and `~/.local/bin/omarchy-dive` symlink, then starts the application. For an update of this repository, rerun setup and `systemctl --user restart omarchy-dive.service` afterward. Upstream version pins are in DECISIONS.md. No repository is published.

To remove desktop integration:

```sh
omarchy-dive uninstall
```

This stops and removes the two assistant services, launcher and desktop entry, and removes only the marked Hyprland block. It retains the repository, downloaded assets and settings for reinstallation. Strata, Pi, Paseo and the visual workbench are independent. If the integration needs manual recovery, the first pre-install backup is `~/.local/state/omarchy-dive/bindings-1797775296434418741.lua`; use it for comparison and merge any later user edits. Use uninstall to remove integration; use code rollback to restore an earlier application version. Setup and uninstall were exercised; repeated setup restores exactly four managed binding entries (toggle, cancel, press and release).

### Paths

- Project `~/Documents/projects/omarchy-dive`, `dive/` integration code, `upstream/` Localdive source, `native/wlrctl/`, `packaging/`, `tests/`.
- Settings `~/.config/omarchy-dive/settings.json` (created when settings are changed).
- Services `~/.config/systemd/user/omarchy-dive.service` and `omarchy-dive-grounding.service`.
- Shortcut config `~/.config/hypr/bindings.lua`, managed block `BEGIN OMARCHY DIVE` / `END OMARCHY DIVE`.
- Assets under `artifacts/` and dependencies under `.venv/` in this repository. These are ignored by Git.

## Continuous guidance

In Guidance mode, focus the application you want help with and say or type “Walk me through this” or “Help me configure the audio settings in this application.” Dive gives one interface-specific instruction, highlights a reliable target when available, and waits while you interact. After a meaningful, settled change it automatically observes the scoped application and reassesses the objective. Ordinary questions and one-off highlights remain on demand.

The compact bar shows the session status. Expand it for Repeat, Pause, Resume and End controls. You can also use hold-to-talk (Super+Ctrl+Alt+V) to ask follow-up questions, repeat, pause or continue. Say “Stop guiding me,” use End, or press Super+Ctrl+Escape to cancel immediately. If you switch to another application or workspace, observation pauses until you return to the guided application. Switching to Action mode ends the session; explicitly request any action you want Dive to perform.

Guided highlights use the existing click-through surface with bounded expiry and are cleared on cancellation. The lightweight observer keeps a small in-memory visual fingerprint and optionally checks the accessible target's state. It reacts to relevant Hyprland events and compares settled window samples with adaptive sampling while idle. Only meaningful changes trigger Strata. Continuous guidance is scoped to the original application/workspace and newly opened same-process windows and a unique same-process parent of a floating dialog; sensitive contexts and previously open unrelated windows are excluded. Tiny transient changes or permanently animated regions can be missed. If a necessary transition is missed, say “Continue” to request a fresh observation.

## Troubleshooting and known limitations

- Run `omarchy-dive doctor` and `omarchy-dive status`. Use `journalctl --user -u omarchy-dive.service -n 30` for startup diagnostics. If Strata is unavailable, use its existing `strata status` / `strata start` commands. Avoid manually interrupting another user's inference request.
- Only the current IQ2 configuration was exercised live. IQ3 remains supported through the existing alias; operating both configurations concurrently is outside scope. CPU grounding is chosen because the measured VRAM headroom is small.
- Deixis is imperfect. Published Q6 click accuracy is 45% on the same subset where Q4 scored 42%. The focused M16 comparison hit 9/12 real controls with Q6, 7/12 with Q4; see TESTS.md for limitations. Deixis-only targets are checked against Qwen vision and local surrounding evidence before ordinary autonomous clicks. Unresolved grounding remains a blocker. The current 2560×1440, scale-1 display is tested. Other monitor arrangements and scaling are implemented geometrically but unverified. Window capture is a visible composited region (covered parts are not recovered).
- Microphone capture is explicitly session-scoped. Whisper decodes provisional offline prefixes when time permits and independently decodes the final utterance. Physical PTT with actual human input and visible transcript/answer was confirmed. German human speech accuracy remains to be rated. The waveform shows mic level; the recording hard limit is 30 seconds. Holding PTT during a response interrupts the old request and speech; the handler/watchdog/correction path was tested with an isolated simulated audio object.
- The current shell has no compatible Qt system-tray host. The shortcut and launcher remain available. Workspace switches, relative navigation, move active window, launch/focus, volume, GPU query and multi-step native tasks were verified through actual Strata. Other native controls (e.g. resize/arrange, media, monitor brightness and audio device switching) are implemented but not each live-tested. Direct drag and uncertain visual inputs remain conservative. The stop binding is registered; its physical-key activation was not separately tested.
- This project uses a repeatable user-scoped installer rather than an Arch PKGBUILD. No external API or cloud inference is configured.

## Attribution

Localdive 0.2.5 pinned at `f668bbe12e76e58ee689af8632a4c514271dd407` is preserved under `upstream/`, including its Apache-2.0 license and attribution. Native virtual-pointer support adapts MIT-licensed [wlrctl](https://git.sr.ht/~brocellous/wlrctl), pinned `c6bc60820bb8786c7509e651bcae9393a738f180`. The Deixis GGUF and upstream voice model licenses are described in DECISIONS.md and Localdive's voice registry. Deixis is Apache-2.0, Whisper MIT, Supertonic OpenRAIL-M.

## Hands-free conversation

Open Dive and select **Conversation**, or use the tray menu's Start / end conversation item. The compact bar stays visible during the explicitly active session. Conversation replies are spoken by default, with a separate saved **Speak replies** preference from ordinary PTT. Expand with ↗ for the full written answer, speech toggle and mode selection. Use **Mic** in the compact bar or **Mute mic** in the expanded panel to temporarily close microphone capture. Unmute to continue with the previous task and context. End from the expanded **End conversation** button, the tray, or say “Stop listening” / “Gespräch beenden”. Super+Ctrl+Escape remains the immediate emergency stop. The existing Super+Ctrl+Alt+V physical hold-to-talk shortcut remains available throughout a session and also works without a session. Its correction setting and 30s watchdog are unchanged. No new global binding was installed. For scriptable local control, use `omarchy-dive conversation-toggle` and `omarchy-dive conversation-mute`.

The microphone is opened only during an explicitly active, unmuted session or PTT. The bar and tray indicate open capture. CPU Silero VAD retains a 512 ms in-memory pre-roll and uses a configurable base silence duration of 800 ms. Short uninterrupted speech can finish sooner, while hesitations and longer speech receive extra time. A 30-second cap and stream heartbeat/queue-overrun checks bound conversation turns. Settings expose 400–1800 ms base silence and a 15–1800-second inactivity timeout (default 180 seconds). Whisper Small INT8 warms up on detected speech and re-decodes captured prefixes periodically. The bar labels these real offline recognition previews **Partial**. The full utterance is decoded independently for submission or review. Whisper’s current Sherpa model uses offline decoding. Idle listening never invokes Whisper or Strata. Capture closes during final transcription and playback, with a 350 ms guard after playback. Audio and transcripts remain in memory. Journal entries contain state and numeric latency.

Dive listens during reasoning and the preparation of verified speech, until the first synthesized audio is ready. Detected speech cancels the previous request and clears its highlight. Recording continues with pre-roll, then final transcription enters the existing serialized session. Already delivered actions may remain in effect. During audible playback, half-duplex turn-taking closes the microphone. Hold-to-talk interrupts playback and pending reasoning, and hands-free listening resumes after the new reply. A temporary WebRTC echo-cancellation route worked with digitally mixed synthetic audio. Physical echo rejection, background speech and speaker attribution still require acoustic acceptance. The test route was removed and existing audio devices and defaults are preserved. Use microphone mute when other people or media are speaking.

Guided sessions remain read-only and use the same scoped observer. Speech onset defers new guided observations, and interrupts an outstanding guided reasoning request before further instruction or action. Later questions and “Continue” retain the guided objective and reassess the interface. For a request to take over, use the scoped delegation controls or explicitly select Action mode and restate the intended task. Consequential actions follow the current approval preference. An active conversation does not grant authorization. Verified replies are split into speakable sentence chunks and markup/code fences are omitted from speech. Longer details stay in the expanded response. The planner still buffers unverified tool results, so speech only begins once a reply is safe to deliver. Existing visual progress is available during longer tasks. Proactive spoken progress messages are outside the current half-duplex playback handoff.

Physical speech and daily-use acceptance remain pending. See [the manual checklist](docs/manual-acceptance.md).

## Personalization and reusable workflows

Dive remembers only explicitly requested preferences. Say “Remember that I prefer Zen as my browser”, “Remember that my research projects are in /home/myuser/research”, or “From now on, use shorter replies.” Ask “What do you remember about my preferences?”, “Change my browser preference to Firefox”, or “Forget my browser preference.” Response style and answer language are remembered defaults. Microphone, speech output, recognition language and approval settings remain in the existing Settings dialog. No automatic memory suggestions or passive learning run.

Create a workflow with “Create a workflow called Study Setup that opens Calculator on workspace 2 and Papers on workspace 3, then focuses workspace 2.” Use “Run Study Setup” or “Prepare my Study Setup” in Action mode. Explicitly say “preferred browser” or refer to a named saved application/directory preference for dynamic resolution at execution time. App and directory steps may omit workspace placement. Ask “Show me my saved workflows”, “What does Study Setup do?”, “Change Study Setup so Papers opens on workspace 4”, “Rename Study Setup to Reading Setup”, or “Delete Reading Setup.” After a completed native task, say “Save what we just did as my study setup.” Dive saves verified durable native intentions. If the task includes unsupported actions, it asks for an explicit definition of the reusable portion. Workflows support installed applications, directories, documents, newest matching files, workspace placement/focus, tiled or floating windows, preferred focus, and named media play/pause. See Parameterized workflows below for parameters, optional steps, fallbacks and exact location verification. Generic clicks, keyboard input, shell commands and arbitrary application settings remain outside the workflow schema.

The local SQLite store is `$XDG_DATA_HOME/omarchy-dive/memory.sqlite3` (default `~/.local/share/omarchy-dive/memory.sqlite3`), mode 0600. It is independent of chat and execution diagnostics. It contains only explicit preference values and workflow definitions. Current instructions override stored defaults. Use `omarchy-dive memory list`, `omarchy-dive memory list workflow`, `omarchy-dive memory delete preference browser`, `omarchy-dive memory clear preference`, or `omarchy-dive memory clear workflow`. “Clear persistent memory” removes both categories. To export locally, run `(umask 077; omarchy-dive memory export > ~/dive-memory.json)`. The CLI also accepts `memory put preference '<JSON object>'` and `memory put workflow '<JSON object>'` with the same validated schema as the export. Keep backups private. Workflows use the current mode, cancellation and authorization policy each time they are explicitly invoked; there is no scheduler or stored approval.

## Interactive sessions

- Use the text field while Dive is busy. Opening the expanded assistant during autonomous work pauses its input, and submitting a correction supersedes the active turn. Push-to-talk and hands-free speech during reasoning use the same handoff. Speech playback remains half-duplex.
- In a guided session, say “Click that for me”, “Enable this option”, or “Do the remaining steps for me”. A referenced highlighted control authorizes one attempted action in its observed window; the latter delegates the current walkthrough in its application. Consequential actions follow your existing approval preference. After a delegated turn, the guide remains available for explanations, corrections and Continue. To explicitly leave the current objective, start with “New task” followed by the new request.
- Pause stops further desktop input and retains the task. Resume or say “Continue” to reassess the actual current state. My control switches to Guidance and keeps the unfinished objective for subsequent assistance. Stop ends the task; the existing emergency stop shortcut remains available. The tray and `omarchy-dive pause`, `omarchy-dive resume`, `omarchy-dive takeover` provide explicit controls from the desktop. Physical input does not automatically pause Dive on this Hyprland installation.
- Run a saved workflow with a temporary adjustment, for example “Prepare my Study Setup, but use workspace 4 instead of workspace 2 today” or “Open my Study Setup, but omit the browser”. You can pause, correct and resume the effective arrangement. An unrecognized or ambiguous adjustment asks for clarification. Explicitly edit the saved workflow to change subsequent runs.

### Visual assistance

Dive's compact bar and floating visual instructions use a persistent native Wayland presentation. The bar offers context-specific Repeat, Pause/Resume, My control, Open and Stop actions. Open retains the full conversation and text entry. Visual guidance uses target-relative bubbles, rings and observed control bounds. Action-mode clicks can display an assistant pointer and delivery indicator. Turn off **Show assistant pointer** in Settings if you prefer less visual feedback. All essential feedback is available with spoken replies disabled.


## Parameterized workflows and application integration

- Create a named workflow using ordinary language, with parameters of type directory, file, application, workspace or text. Give required parameters, optional parameters and explicit defaults. For example, “Create a workflow called Reading Setup with a required directory parameter called course and a workspace parameter defaulting to 4. Open that course directory and its newest PDF on the selected workspace.” Ask “Show my saved workflows” to review the resulting definition.
- Invoke with “Run Reading Setup with course /absolute/course folder and workspace 6”, or “Prepare Reading Setup for Solid State Physics” when the named directory preference exists. Remember that specific location explicitly first. Quote paths containing argument separators. Current arguments override defaults for this invocation. “Use workspace 4 instead of workspace 2 today”, “Omit the browser”, and “Skip step 2” adapt the active workflow. Save or edit explicitly to change the persistent version. Missing required arguments prompt a clarification. Reply with “Actually with <parameter> <value>” or repeat the named invocation.
- “Save this desktop arrangement as my coding setup” captures supported windows on the current workspace. To include other workspaces explicitly say “Save this desktop arrangement on workspaces 2 and 4 as my coding setup.” Exact Folio directories and Papers PDFs, installed application identities, workspace relationships, tiled/floating state and preferred focus are saved where observable. Dive reports unsupported app contents and omitted ambiguous windows. Hyprland manages the precise tiling geometry. Restoring leaves unrelated windows alone.
- Native location checks use the installed Folio process's current working directory corroborated by its visible title, and the Papers process's unique open PDF path corroborated by the document window. Both require a unique same-user process/window association. Opening an already verified location reuses its window. Other applications can open files via installed MIME associations, but some require visual verification and cannot reliably restore the precise document. Browser URLs and known settings destinations still use the existing native opening route.
- File discovery searches a specific explicitly supplied or remembered ordinary folder, or an observed current Folio folder when referred to explicitly. Search by name and exact extension, optionally in subdirectories. Results are ordered by modification time. Searches exclude hidden paths and symlinks, and are bounded by elapsed time and entry count. Dive cannot claim the newest file if that traversal was incomplete.
- The execution loop resolves prerequisites before delivery. A declared optional step can skip an unavailable prerequisite, and an app step can specify a fallback installed app. Remaining steps reconcile fresh desktop state after a pause or correction, keeping satisfied outcomes. Current authorization, mode, scoped delegation and cancellation apply; temporary parameter bindings and unfinished tasks stay in RAM.

## Backup and recovery

Stop Dive first and make a private backup of any existing files below. The SQLite database includes preferences and saved workflows. Copy the complete database while Dive and any memory CLI are idle. Keep a separate backup before an update or restore.

```sh
omarchy-dive stop
umask 077
backup="$HOME/dive-backup-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup/config" "$backup/data"
config="${XDG_CONFIG_HOME:-$HOME/.config}"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
[ ! -d "$config/omarchy-dive" ] || cp -a "$config/omarchy-dive/." "$backup/config/"
[ ! -d "$data/omarchy-dive" ] || cp -a "$data/omarchy-dive/." "$backup/data/"
omarchy-dive start
```

The settings file contains UI and authorization preferences. The data directory contains personal memory and workflows. Runtime sockets are under `$XDG_RUNTIME_DIR/omarchy-dive`; bounded redacted execution traces and integration backups are in `${XDG_STATE_HOME:-$HOME/.local/state}/omarchy-dive`. Models and Python dependencies remain in the project. Integration backups may contain unrelated desktop configuration, so keep them private.

For a failed update inspect `omarchy-dive doctor`, `systemctl --user status omarchy-dive.service omarchy-dive-grounding.service` and `journalctl --user -u omarchy-dive.service -n 40`. Repair missing prerequisites and rerun setup. If presentation is broken, stop and start Dive to recreate the child. If repeated failures hit the service start limit, fix the error then use `systemctl --user reset-failed omarchy-dive.service omarchy-dive-grounding.service` before starting. Tasks interrupted by restart must be requested again.

For application rollback retain a copy of local modifications (including approval settings changes), stop Dive, and restore the previously validated **code** revision in the existing checkout after reviewing `git status`. M23's implementation is `f1926a3` and deployment checkpoint is `2862925`. Rerun setup and start Dive. Personal state and artifacts live outside tracked source. Newer workflow definitions may need newer code to interpret them. Keep the newer database backup even when testing older code, and restore a personal-state backup only with Dive stopped and after backing up the current state separately. The uninstall command removes the managed integration and retains personal state and models.

A delegated ordinary click can be intercepted by overlapping desktop surfaces. Dive rechecks accessible geometry before clicking and requires corroborating application-content or scoped-window change before declaring a delegated click complete. When confirmation is unavailable, inspect the control yourself or reposition the window and explicitly request the action again.
