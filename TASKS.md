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

| M7.1 | Click-through highlight and lifecycle | Completed | M6.1 |
| M7.2 | Consequence-based authorization | Completed | M7.1 |
| M7.2b | Native-first tool selection and execution | Completed | M7.2 |
| M7.3 | Global hold-to-talk | Completed | M7.2b |
| M7.4 | Capture and transcription quality | Completed | M7.3 |
| M7.5 | Interface redesign and visual refinement | Completed | M7.4 |
| M7.6 | Integrated validation and deployment | Completed | M7.5 |

M7 acceptance: user confirmed physical PTT and visible recognized text/answer; ordinary click and native sequence verified; final deployment active. Remaining noncritical coverage: actual German human-command accuracy, physical stop binding and speaking-time PTT interaction beyond handler tests, other monitor layouts and unexercised native controls.

| M8.1 | Route explicit app-opening and typing requests to native tools | Completed | M7.6 |
| M8.2 | Detach long-lived desktop app launch and verify observed result | Completed | M8.1 |
| M8.3 | Focused live app-launch and text-entry validation, deployment | Completed | M8.2 |

| M9.1 | Move hold-to-talk off Omarchy Alt+Space dictation chord; verify deployment | Completed | M8.3 |

| M10.1 | Explain visual approval reasons and isolate worker-to-Qt callbacks; validate and deploy | Completed | M9.1 |

| M11.1 | Prevent Action-mode no-op success claims and clarify Guidance mode | Completed | M10.1 |

## M8 — Context-aware autonomous desktop agent (new scope, following M11)
The earlier M8 IDs above refer to the already delivered app-launch hotfix.

| ID | Task | Status | Depends |
|---|---|---|---|
| M8.1 | Diagnose existing agent limitations and select architecture | Completed | M11.1 |
| M8.2 | Desktop context management | Completed | M8.1 |
| M8.3 | Goal-oriented execution and adaptive budgets | Completed | M8.1 |
| M8.4 | Task state, verification and recovery | Completed | M8.3 |
| M8.5 | Contextual vision and structured tools | Completed | M8.2 |
| M8.6 | Guided sessions and action-mode behavior | Completed | M8.4 |
| M8.7 | Progress, cancellation and continuity | Completed | M8.4 |
| M8.8 | Representative acceptance and deployment | Deployed; partial acceptance — installed-app visual completion/manual checks open | M8.7 |

## M12 — Runtime stability and reliable real-world autonomy

| ID | Task | Status | Depends |
|---|---|---|---|
| M12.1 | Diagnose and address the latest segmentation fault | Completed; lifecycle validated | M8.8 |
| M12.2 | Reduce unnecessary approvals through context-sensitive authorization | Completed | M12.1 |
| M12.3 | Correct duplicate and state-dependent action behavior | Completed | M12.1 |
| M12.4 | Improve real-world visual interaction reliability | Completed; limits documented | M12.2, M12.3 |
| M12.5 | Add bounded execution diagnostics where necessary | Completed | |
| M12.6 | Focused acceptance testing and deployment | Completed; deployed | M12.1–M12.5 |
| M12.7 | Fix stuck push-to-talk release and cancellation handoff | Completed; deployed | M12.6 |

## M13 — Continuous interactive guidance

| ID | Task | Status | Depends |
|---|---|---|---|
| M13.1 | Assess guided-session extension points | Completed | M12.7 |
| M13.2 | Implement guided-session state and lifecycle | Completed | M13.1 |
| M13.3 | Implement efficient event-driven observation | Completed | M13.2 |
| M13.4 | Implement automatic guidance progression and replanning | Completed | M13.3 |
| M13.5 | Integrate highlights, voice and interface controls | Completed | M13.4 |
| M13.6 | Focused real-world validation and deployment | Deployed; physical voice/shortcut acceptance remains | M13.5 |

## M14 — Natural voice interaction

| ID | Task | Status | Depends |
|---|---|---|---|
| M14.1 | Assess speech and audio capabilities | Completed | M13 |
| M14.2 | Optional hands-free session lifecycle | Completed | M14.1 |
| M14.3 | VAD and utterance endpointing | Completed | M14.1 |
| M14.4 | Interruption and echo-aware turn-taking | Completed (half-duplex fallback) | M14.2 |
| M14.5 | Speech output and perceived latency | Completed | M14.4 |
| M14.6 | Guidance, task coordination and UI controls | Completed | M14.2 |
| M14.7 | Focused testing and deployment | Deployed; physical acoustic acceptance remains | M14.6 |

## M15 — Real-world usability and agent quality

| ID | Task | Status | Depends |
|---|---|---|---|
| M15.1 | Diagnose actual user-reported failures | Completed (retained evidence) | M14 |
| M15.2 | Desktop-wide contextual observation | Completed; live scoped/compare/overview passed | M15.1 |
| M15.3 | Improve visual grounding and target recovery | Completed with small-control limitation; see TESTS | M15.2 |
| M15.4 | Improve task execution and budget management | Completed; real task validation | M15.1 |
| M15.5 | Installed application discovery and native navigation | Completed; live B/D passed | M15.1 |
| M15.6 | Correct excessive keyboard and visual approvals | Completed; live keyboard and approval tests passed | M15.1 |
| M15.7 | Implement readable floating response and guidance bubbles | Completed; visually inspected live | M15.2 |
| M15.8 | Improve response conciseness and guided interaction | Completed; live F passed | M15.7 |
| M15.9 | Real-world acceptance validation and deployment | Completed; deployed, human re-rating pending | M15.2–8 |

## M16 — Visual intelligence and resource optimization

| ID | Task | Status | Depends |
|---|---|---|---|
| M16.1 | Diagnose remaining visual failures | Completed | M15 |
| M16.2 | Establish a compact real-world grounding baseline | Completed (12 targets) | M16.1 |
| M16.3 | Improve visual representation and localization | Completed; live validation | M16.1 |
| M16.4 | Evaluate Qwen grounding and one stronger specialized configuration | Completed; Q6 selected | M16.2 |
| M16.5 | Optimize resource allocation and assess an optional desktop profile | Completed; no profile justified | M16.1 |
| M16.6 | Improve state-dependent visual execution | Completed; switch and reversal verified | M16.3 |
| M16.7 | Real-world validation and deployment | Completed; deployed, human re-rating pending | M16.3–M16.6 |

## M17 — Responsiveness and execution efficiency

| ID | Task | Status | Depends |
|---|---|---|---|
| M17.1 | Profile representative requests and identify bottlenecks | Measured native, visual and inference stages | M16 |
| M17.2 | Optimize simple native operations and context construction | Completed; paired workspace and corrected cold launch verification | M17.1 |
| M17.3 | Reduce redundant visual observations and localization work | Completed; real state change and already-satisfied objective verified | M17.1 |
| M17.4 | Improve multi-step execution and guided progression latency | Completed functional acceptance; Firefox graphical and visual-only success, correct guided progression measured 13.549s (latency limitation) | M17.3 |
| M17.5 | Improve voice and perceived responsiveness | Measured digital voice; synthesis cancellation fixed, human voice pending | M17.1 |
| M17.6 | Focused before-and-after validation and deployment | Completed, deployed and service/cancellation smoke verified; human voice deferred | M17.2–5 |

## M18 — Personalization, persistent memory and reusable workflows

| ID | Task | Status | Depends |
|---|---|---|---|
| M18.1 | Assess storage and integration requirements | Completed | M17 |
| M18.2 | Implement structured persistent memory | Completed | M18.1 |
| M18.3 | Integrate relevant retrieval and preference management | Completed, focused tests and live preference update | M18.2 |
| M18.4 | Implement named workflow creation and execution | Completed, real two-app placement and repeat verified | M18.2 |
| M18.5 | Implement workflow editing and user-facing management | Completed, natural language and local CLI | M18.4 |
| M18.6 | Integrate personalization, privacy and authorization | Completed, focused simulation; no automatic suggestions | M18.3–5 |
| M18.7 | Focused acceptance validation and deployment | Completed, native acceptance and deployment verified | M18.3–6 |

## M19 — Unified interactive sessions, live steering and user takeover

| ID | Task | Status | Depends |
|---|---|---|---|
| M19.1 | Assess interaction and session coordination | Completed | M18 |
| M19.2 | Unified state and scoped guidance/action transitions | Completed; live Calculator and Firefox setting/reversal verified | M19.1 |
| M19.3 | Live text and voice steering | Completed; live text and simulated voice handoff | M19.2 |
| M19.4 | Pause, takeover, resume and stale-action invalidation | Completed; live workflow pause/resume and focused cancellation regressions | M19.2–3 |
| M19.5 | Workflow adaptation and shared task continuity | Completed; live one-time workspace substitution and reassessment | M19.2–4 |
| M19.6 | UI controls and interaction feedback | Completed; Qt lifecycle tests | M19.2–4 |
| M19.7 | Focused acceptance validation and deployment | Completed; deployed, actual installed-app and synthetic voice/Qt acceptance passed; physical human testing pending | M19.2–6 |

## M20 — Persistent graphical overlay and interactive visual assistance

| ID | Task | Status | Depends |
|---|---|---|---|
| M20.1 | Assess presentation and design | Completed; short-lived process churn, fixed placement and scattered compact state identified | M19 |
| M20.2 | Persistent presentation and communication | Implemented; persistent private socket and sequence snapshots | M20.1 |
| M20.3 | Assistant bar and readable response presentation | Implemented; actual rendered states inspected | M20.2 |
| M20.4 | Assistant pointer and structured annotations | Implemented; live click feedback and bounded renderer | M20.2 |
| M20.5 | Integrate session status, steering and controls | Implemented; isolated M19 lifecycle passes | M20.3–4 |
| M20.6 | Input transparency and observation integrity | Implemented; actual click/keyboard and clean pixel capture passed | M20.2–5 |
| M20.7 | Visual refinement, focused acceptance and deployment | Completed; rendered refinement, full silent walkthrough, scoped delegation, pointer takeover and deployed steering/cancellation verified; human and physical multi-monitor acceptance pending | M20.2–6 |

## M21 — Continuous desktop awareness and efficient visual execution

| ID | Task | Status | Depends |
|---|---|---|---|
| M21.1 | Diagnose observation and visual execution bottlenecks | Retained traces and native capture probe measured | M20 |
| M21.2 | Implement shared observation management | Completed; generation, freshness, reuse and cross-stage regressions pass | M21.1 |
| M21.3 | Implement adaptive session-scoped capture and change detection | Completed; native sampling, compositor and scoped accessibility wakeups exercised | M21.2 |
| M21.4 | Integrate proactive preparation and efficient visual verification | Completed; PTT context prep, fresh visual verification and actual Firefox state reversal | M21.2 |
| M21.5 | Improve guided progression | Completed; Firefox menu to verified Settings instruction in 4.195s | M21.3–4 |
| M21.6 | Integrate overlay exclusion and cancellation | Completed; Wayland thumbnail integrity and real takeover verified | M21.3 |
| M21.7 | Focused before-and-after validation and deployment | Completed; deployed, browser and resources measured, comparable EasyEffects run unavailable | M21.2–6 |

## M22 — Streaming speech and natural conversational interruption

| ID | Task | Status | Depends |
|---|---|---|---|
| M22.1 | Assess existing audio architecture | Completed; installed Sherpa and PipeWire paths inspected | M21 |
| M22.2 | Implement or evaluate incremental transcription | Implemented; bounded Whisper partial re-decodes, true streaming unavailable with current model | M22.1 |
| M22.3 | Improve adaptive endpointing | Implemented; duration, hesitation and provisional incomplete-phrase handling | M22.1–2 |
| M22.4 | Integrate proactive desktop context preparation | Implemented; generation-cancellable shared metadata preparation | M22.1 |
| M22.5 | Evaluate echo-aware interruption and full-duplex operation | Digital WebRTC routing evaluated; physical acceptance pending; safe half-duplex retained | M22.1 |
| M22.6 | Improve speech output responsiveness | Completed; first-audio gate, guided synthesis preparation, bounded spoken replies and real digital playback stop | M22.1 |
| M22.7 | Integrate session coordination and persistent overlay | Completed; provisional/final text and unified interruption, focused lifecycle checks pass | M22.2–6 |
| M22.8 | Focused acceptance validation and deployment | Completed; deployed, digital voice, live guided/action, lifecycle and resource checks passed. Physical acoustic and human acceptance pending | M22.2–7 |

## M23 — Generalized workflows and application integration

| Task | Scope | Status | Depends on |
|---|---|---|---|
| M23.1 | Assess workflow and application-tool gaps | Completed: existing schemas, dispatcher, session and installed interfaces inspected | M22 |
| M23.2 | Parameterized and goal-oriented workflows | Completed; live one-time parameters, latest-PDF goals, optional prerequisites and defaults | M23.1 |
| M23.3 | Desktop arrangement capture and restoration | Completed; live Folio/Papers capture, relocation, layout and focus restored | M23.2, M23.4 |
| M23.4 | Filesystem and directory operations/verification | Completed; bounded extension search, exact path evidence, equal-basename directories tested | M23.1 |
| M23.5 | Selected native application integrations | Completed; Folio/Papers exact location checks, MIME handlers and open-document inspection | M23.4 |
| M23.6 | Adaptation and task continuity | Completed; live cancellation between steps, temporary skip and re-observation; isolated Qt handoff passed | M23.2 |
| M23.7 | Focused acceptance and deployment | Completed; live A–H, 86 regressions, steering/approval lifecycle, deployment and cancellation passed | M23.2–6 |

## M24 — Release readiness, reliability and maintenance

| Task | Scope | Status |
|---|---|---|
| M24.1 | Release baseline and unresolved defects | Completed; baseline and defect list recorded |
| M24.2 | Focused stability and failure handling | Completed; settings/error settlement and delegated click evidence corrected, lifecycle tests passed |
| M24.3 | Lifecycle and configuration compatibility | Completed; startup/stop and overlay recovery verified; settings compatible |
| M24.4 | Installation, maintenance, backup and rollback | Completed; real rerun, isolated install/remove test, backup and rollback guide |
| M24.5 | Privacy and authorization review | Completed focused review; existing scoped protections and approval preference preserved |
| M24.6 | Consolidated automated acceptance and resources | Completed compact smoke; 90 regressions, live A–G/J and isolated H/I, synthetic speech; physical and sustained daily use pending |
| M24.7 | User documentation and manual acceptance | Completed; guide and 25-minute checklist |
| M24.8 | Final deployment and release checkpoint | Completed; implementation `8182119` deployed, healthy; human acceptance pending |

| Naming | Rename public project and launcher to `omadive` | Completed in source; existing deployment compatible |
| Review | [Independent reliability and engineering improvement — Devin](docs/reliability-review.md) | Cloud validation passed, local acceptance pending | M24, Naming |
| Integration | [Scripted agent pipeline and Qt steering](docs/cloud-agent.md) | Cloud validation passed, local acceptance pending | Review |
