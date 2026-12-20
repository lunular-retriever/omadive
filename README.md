# Omarchy Dive

A fully local desktop assistant for Omarchy, adapted from [Localdive](https://github.com/EschatiaLabs/localdive). It uses the existing authenticated Strata Qwen4 endpoint, native Wayland desktop tools, CPU Deixis visual grounding and CPU speech. The application is installed in this repository and runs as two user-scoped services.

## Launch and use

- **Super+Ctrl+Shift+D** toggles the floating assistant. The physical shortcut was confirmed on this machine.
- **Super+Ctrl+Escape** invokes cancellation. The Stop button and `omarchy-dive cancel` stop speech, cancel the current request and prevent later queued actions.
- Enter a text request and press Enter. Hold **Hold to talk**, speak, and release. The recognized text is sent and displayed. Enable **Speak replies** to hear generated replies. Settings selects English/German and microphone/output device names or indices. `omarchy-dive doctor --audio` lists devices.
- **Guidance** is the default. Ask “Highlight the Settings button” or “Describe the screen.” Guidance uses read-only tools and highlights targets.
- **Action** allows structured desktop control. For example, “Open Firefox,” “Switch to workspace 3,” or “Click the Save button.” Review each operation and explicitly approve it. A visual action highlights its target, shows the exact description and coordinates, and verifies the target appearance before clicking. Denied/cancelled or stale targets are not clicked. Screen data is untrusted.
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
| Speech | Sherpa-ONNX Whisper tiny multilingual int8 and Supertonic 3 multilingual int8, CPU 4 threads. On-demand load; microphone only while PTT held, max 30 seconds. |
| Desktop/UI | Native Hyprland IPC, grim, wtype, wlrctl virtual input, Qt Wayland, existing Omarchy colors. No uinput or root policy changes. |

Authentication is read from the existing private Strata credential file referenced by Pi. `OMARCHY_DIVE_API_KEY` can override it for a separately configured environment. No key is saved by the assistant. Images, audio and conversation history are in memory. Model files and runtime are locally pinned; setup downloads only missing artifacts and verifies checksums.

### Representative measured results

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

The repository is the application installation. Keep it at its current path. Prerequisites on Omarchy are `uv`, a C compiler, pkg-config, wayland-scanner/Wayland and xkbcommon development files, grim, wtype, Tesseract English data and a functioning authenticated Strata installation. No system-wide installation was required. Setup uses roughly 2 GiB including the environment, artifacts and cache. Check disk space before setup, especially on this machine.

```sh
cd ~/Documents/projects/omarchy-dive
./omarchy-dive setup
```

Setup is repeatable and backs up the Hyprland bindings before adding an owned block. It creates the service files, desktop launcher and `~/.local/bin/omarchy-dive` symlink, then starts the application. For an update of this repository, rerun setup and `systemctl --user restart omarchy-dive.service` afterward. Upstream version pins are in DECISIONS.md. No repository is published.

To remove desktop integration:

```sh
omarchy-dive uninstall
```

This stops and removes the two assistant services, launcher and desktop entry, and removes only the marked Hyprland block. It retains the repository, downloaded assets and settings for reinstallation. Strata, Pi, Paseo and the visual workbench are independent. If the integration needs manual recovery, the first pre-install backup is `~/.local/state/omarchy-dive/bindings-1797775296434418741.lua`; use it for comparison and merge any later user edits. Normal uninstall is the preferred rollback. Setup and uninstall were exercised; repeated setup restores exactly two shortcuts.

### Paths

- Project `~/Documents/projects/omarchy-dive`, `dive/` integration code, `upstream/` Localdive source, `native/wlrctl/`, `packaging/`, `tests/`.
- Settings `~/.config/omarchy-dive/settings.json` (created when settings are changed).
- Services `~/.config/systemd/user/omarchy-dive.service` and `omarchy-dive-grounding.service`.
- Shortcut config `~/.config/hypr/bindings.lua`, managed block `BEGIN OMARCHY DIVE` / `END OMARCHY DIVE`.
- Assets under `artifacts/` and dependencies under `.venv/` in this repository. These are ignored by Git.

## Troubleshooting and known limitations

- Run `omarchy-dive doctor` and `omarchy-dive status`. Use `journalctl --user -u omarchy-dive.service -n 30` for startup diagnostics. If Strata is unavailable, use its existing `strata status` / `strata start` commands. Avoid manually interrupting another user's inference request.
- Only the current IQ2 configuration was exercised live. IQ3 remains supported through the existing alias; operating both configurations concurrently is outside scope. CPU grounding is chosen because the measured VRAM headroom is small.
- Deixis is imperfect. Published Q4 click accuracy is about 42% on its benchmark subset. Verify the highlighted point before authorization. The current 2560×1440, scale-1 display is tested. Other monitor arrangements and scaling are implemented geometrically but unverified. Window capture is a visible composited region (covered parts are not recovered).
- No continuous microphone listening. Whisper currently produces a final transcript after PTT release rather than live partial text. The synthetic voice pipeline and real input/output devices passed; an actual human speaking through the PTT UI remains to be verified in everyday use. German synthetic transcription made one word substitution, so review speech before authorizing action. Press Stop or the stop shortcut during a reply, then hold PTT for a new request.
- The current shell has no compatible Qt system-tray host. The shortcut and launcher remain available. Native move-window, launch, scroll and drag implementations exist but have not all been exercised on live fixtures. The stop binding is registered; its physical-key activation was not separately tested. All write/input actions require confirmation.
- This project uses a repeatable user-scoped installer rather than an Arch PKGBUILD. No external API or cloud inference is configured.

## Attribution

Localdive 0.2.5 pinned at `f668bbe12e76e58ee689af8632a4c514271dd407` is preserved under `upstream/`, including its Apache-2.0 license and attribution. Native virtual-pointer support adapts MIT-licensed [wlrctl](https://git.sr.ht/~brocellous/wlrctl), pinned `c6bc60820bb8786c7509e651bcae9393a738f180`. The Deixis GGUF and upstream voice model licenses are described in DECISIONS.md and Localdive's voice registry. Deixis is Apache-2.0, Whisper MIT, Supertonic OpenRAIL-M.
