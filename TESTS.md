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
