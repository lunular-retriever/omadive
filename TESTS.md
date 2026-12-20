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
