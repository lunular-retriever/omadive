# Omarchy Dive
Build a local native Wayland desktop assistant using the existing Strata instance. Read STATUS.md, TASKS.md, PROJECT.md and DECISIONS.md on resumption. TECHNICAL.md is the private supplied infrastructure reference.
- Keep upstream Localdive attribution and license; adapt only relevant components.
- Never change Strata, Pi or Paseo defaults, weights, memory safeguards or context. Use the authenticated loopback alias and idle-aware manual quantization switching.
- Keep inference, voice and screenshots local; use narrow desktop tools, explicit action authorization, cancellation and no persistent sensitive content.
- Use targeted tests, bounded output and minimal dependencies. Avoid broad benchmarks and speculative optimization.
- Update STATUS.md and TESTS.md at meaningful checkpoints, TASKS.md on status changes, and commit coherent milestones. Never commit secrets, model files or private data.
- `upstream/` contains pinned Localdive source. Keep integration code and install files in the project root or dedicated subdirectories.
