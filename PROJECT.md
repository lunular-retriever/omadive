# omadive specification
A fully local Omarchy assistant with text, push-to-talk, streamed replies, guidance/highlights, authorized desktop actions and immediate cancellation. Action mode includes ordinary text entry into the currently focused application field and launch/focus of installed desktop applications. Reuse Localdive 0.2.5 where practical (Apache-2.0), existing Strata Qwen4 alias, CPU speech, a lightweight separate grounding model, native Hyprland capture/input and theme integration.

## Acceptance
- Floating overlay, shortcut, visible mode and activity, settings, background lifecycle.
- Explain consequential approval prompts; resolve uncertain visual grounding through additional observation or clarification. Keep worker-to-Qt updates and deferred Event notification on the GUI thread.
- In Action mode, explicit desktop commands must report the executed tool outcome; never present a no-call or failed tool as complete.
- Authenticated reasoning against either existing quantization, bounded history/output and serialized requests. Preserve production context and native vision.
- Native screenshot and window geometry, reliable coordinate mapping, OCR/accessibility before grounding, structured desktop operations; confirmation for consequential actions; guidance is read-only except for an explicitly delegated scoped action.
- Local English/German speech where practical, push-to-talk, incremental output and interruption.
- Measure actual resource usage and representative latencies, CPU fallback for grounding; preserve existing pressure safeguards.
- Repeatable user-scoped setup, start/stop/status/doctor and rollback, focused tests and documentation.

Non-goals: duplicate Qwen weights/runtime, cloud inference, arbitrary shell/root tools, continuous listening by default, exhaustive benchmarks, replacing Omarchy components or changing Pi/Paseo.

## Implemented architecture
The pinned Localdive provider, Deixis prompt, AT-SPI adapter, Sherpa audio/speech and Qt pointer layer are reused by the `dive/` integration. A bounded streaming tool planner provides mode-aware read/write access with explicit confirmation and visual freshness checks. `dive/desktop.py` uses Hyprland IPC, grim, wtype and the project-built MIT wlrctl virtual pointer. `dive/ui.py` wraps a native floating Qt window and local user-only control socket. The grounder runs on CPU as a separate user service and the existing Strata model stays independent. The user-scoped setup installs only the assistant's launcher, bindings and services; models, runtime and Python dependencies stay under the project.

## M7 daily-use criteria
Guidance marker is a non-focused, empty-input-region layer-shell overlay with configurable expiry. Action mode authorizes ordinary native and reliably identified GUI operations in an explicit request; consequence gate guards risky operations, with separate semantic grounding checks, fresh target/window checks and state-aware duplicate safeguards. Structured native tools precede accessibility, OCR, grounding and generic vision. Global native press/release PTT works while hidden, has hard 30s limit, and supports auto-submit or correction. Compact themed voice/activity bar and expandable conversation panel. CPU multilingual Whisper Small INT8 improves recognition while preserving production inference and TTS.

## Context-aware M8 architecture

Dive retains its existing Python runtime and one authenticated Strata reasoning loop. DesktopContext remembers the activation window, invalidates inexpensive metadata on Hyprland events, and observes current state on demand. TaskState holds the current objective, retained plan, bounded recent outcomes, approval and completion state in memory. Native calls are validated and observed; direct active-window or region images, OCR and AT-SPI support contextual reasoning and Deixis remains the coordinate grounder. The action loop applies verified adaptive output/reasoning budgets, bounded recovery and cancellation-aware subprocess execution. The existing Qt UI reports progress and delegates guidance highlights to the click-through layer surface. No new model runtime or unrestricted tool was introduced.

Acceptance requires actual natural-language goal completion, including verified desktop state; a model answer or successful fixture alone does not establish general installed-app visual automation.

M12 acceptance adds named media status verification, desired-state operations, complete and unique tool-call dispatch, and a bounded local redacted execution trace. Visual input delivery, screen changes and final objective verification are distinct outcomes.

## M13 continuous guidance

Explicit walkthrough requests start an in-memory guided session within the existing Guidance runtime. The user performs the actions. Scoped, debounced desktop observations trigger the next instruction only after actual interface changes. The session tracks expected progress, completed observations and completion criteria, supports conversational follow-ups and pause/resume/end, and clears the marker on cancellation or completion. A different application or workspace pauses observation until the user returns.

## M14 natural voice interaction

Explicit optional hands-free sessions reuse the single Qt controller and contextual planner. Local Silero VAD provides bounded in-memory utterance endpointing and Whisper Small handles accepted speech. The microphone listens while idle or reasoning, closes during transcription and verified reply playback, and reopens automatically. Speech onset during reasoning cancels further actions and retains task context. PTT interrupts spoken playback. Half-duplex operation is the safe fallback until acoustic echo rejection is demonstrated. Session indicators, mute, separate spoken-reply preference, timeout, cancellation and scoped guidance coordination preserve existing desktop authorization and privacy behavior.

## M15 real-world agent quality

Acceptance requires successful real desktop tasks and readable guidance with speech disabled. Targeted visible-window crops and monitor observations use native-resolution capture and compositor geometry; overlap is masked conservatively and invisible workspaces reported. Exact actionable accessibility controls and OCR precede semantic-checked grounding, with bounded region refinement and recovery. The planner distinguishes stalled, cancelled, failed and unverified states and extends execution only on meaningful intermediate progress. Explicit URL navigation and installed app/media discovery use narrow native mechanisms. Low-risk keyboard navigation is authorized in context; independent consequence gating remains. The click-through layer surface presents readable target-relative instructions and ordinary response bubbles, while the expanded conversation retains detailed answers. Real-world limitations and acceptance evidence are recorded in TESTS.md.

## M16 visual intelligence

The CPU grounder is Deixis 0.8B Q6_K with its pinned F16 projector. Exact structured control identity, unique physical switch geometry and checked state take priority. Visual targets from Deixis or a bounded Qwen fallback require semantic verification, fresh geometry and appearance; independent authorization and objective verification remain. Original-resolution observations and non-focused-window scope are preserved. Idle speech-model release bounds resource residency across long inactive periods. See TESTS.md for the compact installed-application comparison and acceptance limits.

## M17 responsiveness

Existing native routing uses compact first-call inference for explicit workspace, application, audio and media operations. Full contextual recovery and adaptive budgets remain available. Grounding reuses observations within a single localization and uses checked-state evidence for reliable native controls. Redacted execution traces include inference input size, token/cache counts, first-delta latency, capture, localization and verification times. Guidance confirms meaningful changes on the next observation tick while retaining scope and stability checks.

## M18 personalization

Store explicit preferences and named, structured native desired states in a small user-only SQLite database outside the repository. The active task retains verified reusable intentions in RAM independently of conversation and redacted diagnostics. Explicit management uses an isolated local interpretation request without desktop observations; execution resolves saved targets against current desktop state and uses the existing authorization-aware native dispatcher. Relevant preferences are deterministically filtered into ordinary and guided requests, including the compact native route. No background memory extraction, suggestion service, scheduled workflow or additional model.

## M19 interactive sessions

One Qt interaction coordinator owns pending input, temporary authorization, pause/takeover and asynchronous handoff. The single serial reasoning loop continues to use TaskState and GuidedSession, including bounded prior results, revised directives, fresh desktop observations and effective workflow steps. Text, PTT and half-duplex conversation can redirect a live turn; cancellation invalidates old reasoning, approvals, grounding, actions and speech before a new worker starts. Guidance can temporarily delegate one previously highlighted control in its observed window or the remaining scoped walkthrough, preserving independent consequential checks and verified outcomes. Explicit takeover switches to user-controlled guidance; pause/resume use fresh desktop state. Workflow overrides are validated ephemeral copies. No second runtime, privileged input monitor or continuous visual inference.

## M20 persistent graphical presentation

A single managed Quickshell child renders the interactive compact assistant bar and click-through annotation/response layer. The Python Qt controller owns session state and forwards sequence-numbered bounded snapshots over an ephemeral private local socket. Native click delivery and verification remain in the existing planner and desktop backend. Visual capture temporarily clears both surfaces, including during scoped guidance observations; the Qt conversation, settings and shortcut handling remain available.

## M22 conversational speech

Whisper Small remains the authoritative local bilingual recognizer. Bounded offline decoding of real in-progress audio provides provisional overlay text and early model warmup; complete-utterance recognition alone enters the interaction coordinator. Adaptive Silero endpointing accounts for short speech and pauses, and confirmed speech prepares inexpensive generation-scoped desktop metadata. Verified responses synthesize while capture remains active until the first audio block is ready. Playback remains half-duplex with PTT interruption; speech onset can supersede earlier reasoning or pending input, including during synthesis preparation. Scoped WebRTC digital routing was assessed, with physical echo handling still requiring acceptance.


## M23 generalized workflows and application integration

Extend the existing local workflow schema with bounded typed parameters, explicit defaults, optional prerequisites, fallback applications, exact document and directory goals, newest-file resolution, placement and preferred focus. Invoke with explicit or remembered values, retain one-time bindings in RAM, and reconcile fresh native state on resume. Save user-requested desktop arrangements as supported durable app/location/placement intentions, reporting omissions. Verify Folio navigation and Papers PDFs through unique same-user process/window metadata. Preserve metadata-only bounded search, native-first opening, local SQLite, existing authorization and guided visual fallback. No additional inference service or background filesystem index.
