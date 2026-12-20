# Omarchy Dive

A fully local desktop assistant for Omarchy, adapted from [Localdive](https://github.com/EschatiaLabs/localdive). It uses the existing authenticated Strata Qwen4 endpoint, native Wayland desktop tools, CPU Deixis visual grounding and CPU speech. The application is installed in this repository and runs as two user-scoped services.

See the [SVG architecture diagram](docs/architecture.svg) for the request, reasoning, authorization and desktop-control flow.

## Launch and use

- **Super+Ctrl+Shift+D** toggles the floating assistant. The physical shortcut was confirmed on this machine.
- **Super+Ctrl+Escape** invokes cancellation. The Stop button and `omarchy-dive cancel` stop speech, cancel the current request and prevent later queued actions.
- **Super+Ctrl+Alt+V** is global hold-to-talk. It is separate from Omarchy dictation on Alt+Space and the Omarchy Background switcher on Super+Ctrl+Space. Hold the chord while speaking, release to transcribe. The compact bar displays the recognized text and answer; ↗ expands the full conversation. The result remains for 12 seconds. The on-screen **Hold** button remains available. Settings selects English/German, microphone/output names or indices, automatic submission (default) or correction, and marker timeout. Enable **Speak replies** for audio answers. `omarchy-dive doctor --audio` lists devices.
- **Guidance** is the default. Ask “Highlight the Settings button” or “Describe the screen.” Guidance uses read-only tools and click-through highlights. Markers expire after six seconds by default; the underlying application remains interactive.
- Guidance does not perform imperative desktop requests. It says to switch to Action mode rather than silently replying “Done.” The compact bar includes the current mode.
- **Action** allows structured desktop control. For example, “Open Firefox,” “Switch to workspace 3,” “Type hello into the focused field,” or “Click the Save button.” App names resolve through installed desktop entries. Typing sends the exact requested ordinary text to the currently focused field; first focus or navigate to the intended application and field, and avoid using this for credentials or sensitive content. Ordinary native operations and reliably identified low-risk visual actions execute automatically. Consequential clicks require approval. A click may also ask when only Deixis visual grounding found the target and accessibility/OCR could not verify it; the dialog now explains that reason. Visual actions check the active window and screenshot freshness. Denied/cancelled and stale targets are not clicked. Screen data is untrusted.
- Explicit Action-mode commands require an action tool call. If no tool runs or a tool fails, Dive reports that instead of claiming the task is complete.
- Hide closes the floating window while the services remain ready. Use the shortcut or launcher to bring it back. A request may continue in the background. Press Stop to interrupt it.

```sh
omarchy-dive start       # start assistant and CPU grounding service
omarchy-dive toggle      # show/hide, starting the services if needed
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
| Reasoning and native screenshot understanding | Existing authenticated Strata, `127.0.0.1:18281/v1`, alias `qwen4-35b-a3b`, IQ2 selected. 262,144 model context unchanged, bounded assistant history (~24k characters), 512-token default request output, 5 tool iterations. |
| Grounding | Deixis 0.8B Q4_K_M + F16 projector, CPU llama.cpp b13547, loopback 18284, 4096 context, 6 threads. Screenshots captured in memory; unique AT-SPI/OCR target before Deixis. |
| Speech | Sherpa-ONNX Whisper Small multilingual INT8 and Supertonic 3 multilingual int8, CPU 4 threads. On-demand load; microphone only while PTT held, max 30 seconds. |
| Desktop/UI | Native Hyprland IPC, grim, wtype, wlrctl virtual input, Qt Wayland compact/expanded interface, Quickshell layer-shell click-through markers, existing Omarchy colors. No uinput or root policy changes. |

Authentication is read from the existing private Strata credential file referenced by Pi. `OMARCHY_DIVE_API_KEY` can override it for a separately configured environment. No key is saved by the assistant. Images, audio and conversation history are in memory. Model files and runtime are locally pinned; setup downloads only missing artifacts and verifies checksums.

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

## Troubleshooting and known limitations

- Run `omarchy-dive doctor` and `omarchy-dive status`. Use `journalctl --user -u omarchy-dive.service -n 30` for startup diagnostics. If Strata is unavailable, use its existing `strata status` / `strata start` commands. Avoid manually interrupting another user's inference request.
- Only the current IQ2 configuration was exercised live. IQ3 remains supported through the existing alias; operating both configurations concurrently is outside scope. CPU grounding is chosen because the measured VRAM headroom is small.
- Deixis is imperfect. Published Q4 click accuracy is about 42% on its benchmark subset. Deixis-only targets without corroborating evidence require review; unique accessibility and OCR matches can be automatic. The current 2560×1440, scale-1 display is tested. Other monitor arrangements and scaling are implemented geometrically but unverified. Window capture is a visible composited region (covered parts are not recovered).
- No continuous microphone listening. Whisper currently produces a final transcript after PTT release rather than live partial text. Physical PTT with actual human input and visible transcript/answer was confirmed. German human speech accuracy remains to be rated. The waveform shows mic level; the recording hard limit is 30 seconds. Holding PTT during a response interrupts the old request and speech; the handler/watchdog/correction path was tested with an isolated simulated audio object.
- The current shell has no compatible Qt system-tray host. The shortcut and launcher remain available. Workspace switches, relative navigation, move active window, launch/focus, volume, GPU query and multi-step native tasks were verified through actual Strata. Other native controls (e.g. resize/arrange, media, monitor brightness and audio device switching) are implemented but not each live-tested. Direct drag and uncertain visual inputs remain conservative. The stop binding is registered; its physical-key activation was not separately tested.
- This project uses a repeatable user-scoped installer rather than an Arch PKGBUILD. No external API or cloud inference is configured.

## Attribution

Localdive 0.2.5 pinned at `f668bbe12e76e58ee689af8632a4c514271dd407` is preserved under `upstream/`, including its Apache-2.0 license and attribution. Native virtual-pointer support adapts MIT-licensed [wlrctl](https://git.sr.ht/~brocellous/wlrctl), pinned `c6bc60820bb8786c7509e651bcae9393a738f180`. The Deixis GGUF and upstream voice model licenses are described in DECISIONS.md and Localdive's voice registry. Deixis is Apache-2.0, Whisper MIT, Supertonic OpenRAIL-M.
