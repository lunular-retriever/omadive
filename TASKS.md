# Milestones
| ID | Task | Status | Depends |
|---|---|---|---|
| M0.1 | Read technical reference and inspect live configuration/resources | Completed | |
| M0.2 | Audit upstream and pin source | Completed | |
| M0.3 | Project tracking and architecture | Completed | M0.2 |
| M1.1 | Install minimal dependencies and configure authenticated provider | Completed | M0.3 |
| M1.2 | Stream text, tools and cancellation against Strata | Completed | M1.1 |
| M2.1 | Native capture, geometry, input and structured Hyprland tools | Completed | M1.2 |
| M2.2 | Validate desktop actions and authorization | Completed | M2.1 |
| M3.1 | Verify Deixis artifacts and runtime, test coexistence | Completed | M2.2 |
| M3.2 | OCR, grounding, Qwen vision and guidance | Completed | M3.1 |
| M4.1 | CPU speech recognition and synthesis, PTT and cancellation | Completed | M3.2 |
| M5.1 | Overlay, modes, theme, shortcuts and service | Completed | M4.1 |
| M6.1 | Setup, rollback, lifecycle, end-to-end tests, measured resources | Completed | M5.1 |

Known validation limits: actual human PTT utterance, physical stop shortcut, IQ3 live run, multi-monitor/scaling beyond current monitor, and drag/scroll/window-move/launch representative action coverage remain untested. See README and TESTS.
