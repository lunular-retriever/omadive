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
