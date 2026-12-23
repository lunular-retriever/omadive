# Manual acceptance (25 minutes)

Use a disposable document or browser profile, record pass/fail and a brief observation for each item. Restore changed settings and delete disposable workflows afterward. These checks are pending physical human validation.

| Minutes | Check | Expected outcome |
|---|---|---|
| 4 | PTT in English and German; ask a short follow-up in each | Final transcript is accurate enough for the request, context retained, mic closes at release |
| 4 | Start conversation, speak with natural pauses, play background music briefly | Speech is segmented naturally, no unwanted commands, visible mic status accurate |
| 3 | Enable spoken replies, interrupt playback via PTT, then cancel hands-free session | Playback stops, newer instruction takes over, microphone closes on cancel |
| 4 | Disable speech, ask for a settings walkthrough and try several small controls | Readable annotations, no focus steal, correct highlighted controls, progresses after actual interface change |
| 4 | In Action mode perform a harmless multi-step settings or application task; redirect halfway | Actual desired state is verified, previous action ceases on redirection |
| 3 | Pause, resume, choose My control, delegate one guided step | No queued input after takeover, scope respected, resume rechecks state |
| 3 | Save a parameterized workflow, restart Dive and run with a different value | Stored workflow and preferences survive, actual target and placement verified |
| Optional | Repeat annotation and a harmless action on another monitor / fractional scale | Correct monitor, bounds, and input coordinates |

Use Super+Ctrl+Escape if any unexpected behavior occurs. Capture observations about latency, speech naturalness and grounding accuracy. Audible interruption currently uses half-duplex playback and PTT; full-duplex acoustic reliability is unvalidated.
