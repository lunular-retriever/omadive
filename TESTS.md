# Validation ledger
| Check | Result | Retest |
|---|---|---|
| Supplied infrastructure document and live config | IQ2 model selected, loopback 18281 | After user switch if resource measurements needed |
| Monitor geometry | HDMI-A-2, 2560x1440, scale 1 | On geometry changes |
| Idle resources | 808 MiB VRAM, 22 GiB available RAM, 3.2 GiB swap, 39 GiB disk; Qwen unloaded | Loaded and complete configuration pending |
| Upstream source | Pinned Apache-2.0, provider/voice/overlay/decider/safety inspected | On upstream update |
| Existing IQ2 startup | Existing service ready at 262,144 context; 8,900 MiB total VRAM, 7.3 GiB available RAM, 3.6 GiB swap after load | Complete configuration |
| Authenticated streamed text | Exact requested reply, 0.2 s warm request | Provider changes |
| Native OpenAI tool call | list_windows, empty arguments returned | Tool integration changes |
| Tool result roundtrip and stream cancellation | Tool result acknowledged; close after first chunk, follow-up OK | UI cancellation and queued actions pending |
| Wayland capture and virtual pointer | grim 2560x1440; wlrctl no-op pointer succeeds without uinput | Native action validation pending |
| Native geometry and pointer | Center maps (1280,720) logical; cursor moved 8px and restored | Geometry implementation changes |
| Structured actions | Focus current window and workspace confirmed through Hyprland IPC; read-only assistant lists 5 windows | Native backend changes |
| Authorization/coordinate regression tests | 4 passed; guidance denial, cancelled confirmation, denied confirmation, scaled negative monitor offset and bounds | Changes to gate/mapping |
| CPU Deixis Q4_K_M F16 projector | Generated Save button target within rectangle, 2.69s; OCR 0.47s | Real GUI fixture pending |
| Grounding process coexistence | 5.8 GiB available RAM after CPU server launch, 3.6 GiB swap; PSI avg10 0.29% immediately after load | Complete configuration pending |
| Native Qwen vision | Generated blue Save button correctly described in 2.2s | Image integration changes |
| Streamed native tool deltas | Tool result roundtrip, incremental 80 text chunks | Provider changes |
| Sherpa CPU voice fixture | Supertonic 0.59s synthesis for 2.84s audio; Whisper 0.12s transcription, exact English text | Device and German validation pending |
| German synthetic voice | Supertonic 0.57s; Whisper 0.16s, one word substituted (Assistent → System) | Human German speech pending |
| Microphone and speaker | 5,632 in-memory mic samples captured in 0.4s; playback stopped and joined after 1.3s | Device changes |
| Voice pipeline | Synthetic "Say ready" → Whisper → Strata "Ready" → actual speaker, 0.55s before speech, 3.18s complete including playback | Human PTT utterance pending |
| Real-screen Deixis | 1280px screenshot Settings button found inside expected area in 4.77s | Grounder changes |
| Real GUI action | Confirmed Deixis target on disposable fixture, independent label visibly changed to Clicked | Action/backend changes |
| Accessibility/window capture | AT-SPI found fixture point at (1926,1406), capture visible window 1244x1416; first bus query needed warmup | Accessibility/geometry changes |
| Timed native/visual | Actual current workspace dispatch 0.004s; confirmed fixture visual tool roundtrip with freshness recheck 1.31s, excluding human approval | Relevant backend changes |
| Full configuration resource check | Qwen + Deixis + both CPU voice models loaded: 9091/10240 MiB VRAM, 5.50 GiB RAM available, 4.01 GiB swap used; active 5.37 GiB RAM available; pswpin/pswpout unchanged, PSI avg10 0.00; short Qwen response 0.18s | Model/configuration changes |
| Wayland overlay | Native 540x370 floating window at [1984,1028], Omarchy colors, real guidance highlight at [0,0] 2560x1440; screenshot verified | Theme/overlay changes |
| Text UI and cancellation | Real text input streamed exact reply; stop command showed Cancelled, subsequent OK request succeeded | UI/cancellation changes |
| Shortcut | User confirmed physical Super+Ctrl+Shift+D toggles; Super+Ctrl+Escape registered; stop command separately tested | Binding changes |
| Uninstall/reinstall | Stopped both assistant units, existing Strata/Paseo stayed active; uninstall removed 2 bindings; repeated setup restored exactly 2, original unrelated bindings unchanged; checksums verified | Installer changes |
| Regression suite | 7 passed, geometry, invalid point/freshness, auth/cancellation, credential override, managed bindings | Relevant changes |
| M7.1 interactive highlight | Visible Quickshell layer-shell ring over Qt fixture button; native pointer click and subsequent keyboard input both received while marker still alive, 6s expiry and cancellation passed. Baseline test needed event-loop time between click and Tab. |
| M7.2b before changes | Actual Strata `Switch to workspace 3` selected workspace(number=3), required confirmation; denied and no action occurred. |
| M7 native pipeline | Actual Strata: workspace 3 and next 4 verified, moved disposable active window to 3, opened Calculator (window observed but assistant repeated launch until step limit), named fixture focused, volume 30% observed, GPU memory report, multi-step switch/focus verified, no confirmations/screenshots. Restored workspace, volume, fixture/Calculator. Launch result now observes actual matching window and identical action retry blocked; retest launch. |
| M7.4 Small INT8 | Official English human recording (6.6s) transcribed verbatim, 1.44s warm, 2.56s load. Synthetic English desktop command exact in 0.84s, German semantically correct with inflection variation in 1.01s. Available RAM 5.32 GiB before, 4.58 GiB after English, 4.65 GiB after German. No swap-in; ~143 MiB swap-out across load + two requests, memory PSI avg10 0.16–0.32%, no observed prolonged pressure. Human microphone speech acceptance pending. |
| M7 native launch retest | Calculator launched and matching window observed, assistant accurately reported open/focused; no repeat/approval/screenshot. Closed only newly opened calculator. |
| M7 visual policy | Actual Strata click on fixture ValidationButton executed automatically, independent fixture click signal observed. Simulated Delete test item selected, required approval, denied and no click occurred. |
| M7 PTT | User physically confirmed new chord starts listening; actual hidden socket press/release verified compact surface retained underlying keyboard focus; cancel removed pill. First user test did not show result, so compact now displays recognized text + answer for 12s; retest requested. |
| M7 UI | Live expanded and listening windows inspected; rendered actual Qt widgets in isolated synthetic states including thinking, acting, long response, confirmation and compact answer. No private captures committed. |
| M7 physical voice acceptance | User confirmed physical global hold shortcut works; after compact preview fix user confirmed recognized text and answer both appear. Human-command accuracy was not separately rated. |
| M7 PTT watchdog/correction | Isolated actual Qt handler with fake audio: PTT interrupted prior busy request, repeated press did not restart, accelerated 30s timer handler closed mic and queued transcription; correction mode populated input, cancel closed recording. Real physical PTT separately confirmed by user. |
| M7 final action retest | Actual ordinary fixture click reported visible state changed; simulated consequential Delete was denied and no action sent; assistant reported denial without soliciting a second approval. |
| M7 final deployment | Repeatable setup verified Small weight checksums and exactly four managed binding entries, configerrors empty. Final assistant + grounding, Strata + Paseo active, both endpoints HTTP 200 after normal grounding startup. 8 regression tests passed; PSI avg10 0.00 after final restart. |
| M8 app launch and typing | Actual Strata pipeline selected launch for “Open Calculator” and reported Calculator open; detached desktop launch resolved installed `omacalc.desktop` and observed its Hyprland window. Actual Strata pipeline selected `write_text` for an exact text request, with no confirmation in a focused ordinary field; exact final field value `hello from Dive` verified in disposable Qt fixture. Typing into a focused terminal was denied by the existing sensitive-app policy. Fixture and test Calculator cleaned up. |
| M8 regression suite | 10 focused unit tests pass, including explicit request routing to `launch` and `write_text`. |
| M9 shortcut collision | Live Omarchy dictation uses Alt+Space; prior Dive PTT was Super+Ctrl+Alt+Space. New Super+Ctrl+Alt+V was unused. Repeatable setup/reload installed Dive press and release handlers on V; live `hyprctl binds` confirms both while Alt+Space remains Omarchy dictation. Config errors empty; Dive/grounding, Strata and Paseo active. Physical user test of the new chord is pending. |
| M10 approval crash | Captured core at 16:38:18 showed SIGSEGV in Qt `QMetaObject::Connection` destruction while unwinding a Python worker thread, not a Python exception. Replaced worker-thread PySide signal emissions with a Python queue drained on the GUI thread. Ten synthetic offscreen approval dialogs completed without a crash. Updated service restarted; assistant, grounding, Strata and Paseo active and doctor endpoints 200. Physical live approval after the fix was not separately exercised. |
| M11 no-op prevention | 13 focused unit tests pass. An explicit “Could you open Firefox?” cannot finish with “Done” unless an action tool runs, and a failed native tool cannot be followed by a success claim. Guidance-mode open request returns an explicit read-only explanation. Actual Strata Action-mode request “Could you open Calculator?” launched and observed `omacalc`; only the test Calculator was closed afterward. Service restart left assistant, grounding, Strata and Paseo active; doctor endpoints returned 200. |

## Context-aware M8 baseline
- Actual authenticated Strata `respond` calls with actions intentionally blocked and capture deliberately unavailable: “What am I looking at?” requested screen twice, then exhausted five turns; recent PDF request attempted open/location/launch, lacked file discovery and exhausted five turns. This is a bounded diagnostic with injected blockers, not a live desktop completion test.
- Direct Strata 128-token arithmetic probes: `reasoning_effort=none` and `low` both HTTP 200, correct answer, `low` returned reasoning content and `none` did not. No configuration edits.

## Context-aware M8 live acceptance

Actual authenticated Strata requests using the production Python planner and Hyprland tools. Disposable files/windows were cleaned up and the original workspace restored after each run. No capture was saved.

| Task | Actual outcome |
|---|---|
| A “Switch to workspace 3.” | Passed, native tool selected, actual workspace 3, capture/confirmation absent. |
| B “Find my most recently downloaded PDF and open it on workspace 4.” | Passed with harmless newest Downloads fixture; file discovery, Papers opening and window move were inferred; actual matching PDF window on workspace 4. Active workspace remained 3 in this run. |
| C “What am I looking at, and what can I do here?” | Initial full-monitor observation described adjacent terminal; after active-window cropping, accurately identified disposable fixture, status and visible controls. |
| D “Make this application easier to read by enabling its large text setting. Do the necessary steps yourself.” | Passed actual disposable two-stage UI after exact-label grounding correction. Opened Settings, observed new checkbox, enabled it automatically; checked state true and fixture emitted “Large text enabled”. Installed Calculator arithmetic and Papers document properties attempts both stopped at Deixis-only approval (denied). Papers accessibility returned no labels. Installed-app visual completion is still a limitation. |
| E “Help me enable large text in this application. Guide me one step at a time and highlight the next control.” / “Continue.” | Actual live marker on Settings; simulated user click revealed unchecked Large text control; next request highlighted it, no automated guidance input. Existing M7 click-through test plus this live interaction substantiate marker behavior. |
| F unavailable calculator name / fallback to installed Calculator | Passed, actual Calculator window opened using alternative. |
| G “Switch to workspace 8, then open Calculator.” / “Actually, use workspace 7 instead. Just switch to that workspace.” | Cancellation triggered at the launch progress callback, no Calculator appeared; resumed/follow-up actual workspace 7 and no replay. |

- 17 focused unit tests pass (13 existing + 4 contextual regression tests). Isolated offscreen Qt PTT interruption, repeated press, watchdog release, correction and cancel pass with temporary control socket.
- Manual remaining checks: use real overlay/voice to ask “What am I looking at?”, guide through an installed app setting, physically click a marker and ask “Continue”; interrupt a longer task with Super+Ctrl+Escape or hold-to-talk. Verify consequential or Deixis-only approval remains explicit. Arbitrary visual app tasks depend on accessible labels/grounding, and physical microphone/keyboard interaction was not exercised in this milestone.

- Final live smoke with activation metadata delivered through the tool protocol: workspace 3 verified, two-stage settings fixture again checked Large text successfully after observing intermediate state.
- Additional installed Papers test permitted only the initial harmless Deixis-only menu target through a test callback; the subsequent uncertain “More options” click required review and was denied. Properties completion was not observed. This preserves application authorization behavior.
- Deployment: existing Dive user service restarted; user control socket present, service running with no restarts, Strata and Deixis readiness HTTP 200. Deixis was briefly 503 during startup and reached 200. Existing inference settings untouched.
