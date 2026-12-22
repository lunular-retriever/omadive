"""Bounded, ephemeral task continuity and execution budgets."""

from dataclasses import dataclass, field
import json
import re
import time
from dive.session import correction


@dataclass(frozen=True)
class Budget:
    turns: int
    tokens: int
    effort: str
    seconds: int
    total_tokens: int


SIMPLE = Budget(4, 1024, 'none', 45, 4096)
ORDINARY = Budget(18, 4096, 'low', 180, 24000)
COMPLEX = Budget(26, 4096, 'low', 300, 40000)


@dataclass
class TaskState:
    objective: str = ''
    root_objective: str = ''
    mode: str = ''
    status: str = 'idle'
    plan: list = field(default_factory=list)
    results: list = field(default_factory=list)
    pending: str = ''
    summary: str = ''
    started: float = 0
    last_managed: dict | None = None
    durable_steps: list = field(default_factory=list)
    unsupported_steps: bool = False
    guidance: object = None
    guidance_update: dict | None = None
    workflow: dict | None = None
    workflow_index: int | None = None
    directives: list = field(default_factory=list)
    delegation: object = None
    continuation: bool = False

    def begin(self, objective, action):
        previous = self.context() if self.objective else None
        continuation = bool(previous and (self.continuation or correction(objective)))
        self.continuation = False
        if self.guidance:
            continuation = bool(continuation or (previous and self.root_objective == self.guidance.objective))
            self.root_objective = self.guidance.objective
        else:
            self.root_objective = self.root_objective if continuation else objective
        if continuation and not self.guidance:
            self.directives = (self.directives + [objective])[-8:]
        elif not continuation:
            self.directives = []
            self.workflow = None
            self.workflow_index = None
        self.objective = objective
        self.mode = 'Action' if action else 'Guidance'
        self.status = 'running'
        if not continuation:
            self.plan = []
            self.results = []
            self.durable_steps = []
            self.unsupported_steps = False
        self.pending = ''
        self.summary = ''
        self.started = time.monotonic()
        return previous

    def record(self, name, args, result):
        # Store compact outcomes and identifiers only; never raw image or text input.
        safe_args = {k: v for k, v in args.items() if k not in ('text', 'question', 'query')}
        if name in ('inspect_screen', 'inspect_window', 'inspect_desktop', 'compare_windows', 'inspect_region', 'read_selection', 'accessibility', 'ocr_screen'):
            result = {'observed': not isinstance(result, dict) or not result.get('error')}
        entry = {'tool': name, 'arguments': safe_args, 'result': compact(result, 800)}
        self.results.append(entry)
        self.results = self.results[-20:]

    def context(self):
        return {'objective': self.objective, 'root_objective': self.root_objective, 'mode': self.mode, 'status': self.status,
                'plan': self.plan, 'recent_results': self.results[-10:],
                'pending': self.pending, 'summary': self.summary[:1200], 'directives': self.directives,
                **({'workflow': self.workflow, 'workflow_index': self.workflow_index} if self.workflow else {}),
                **({'guidance': self.guidance.context()} if self.guidance else {})}


def compact(value, limit=6000):
    serialized = json.dumps(value, ensure_ascii=False)
    if len(serialized) <= limit:
        return value
    return {'truncated': serialized[:limit]}


def history_window(messages, chars=48000):
    """Keep whole recent conversation turns; no images or partial tool exchanges."""
    recent = []
    size = 0
    for message in reversed(messages[1:]):
        length = len(json.dumps(message, ensure_ascii=False))
        if recent and size + length > chars:
            break
        recent.append(message)
        size += length
    recent.reverse()
    while recent and recent[0]['role'] != 'user':
        recent.pop(0)
    return messages[:1] + recent


def budget_for(request, selected):
    if selected in {'workspace', 'workspace_info', 'focus', 'launch', 'audio', 'system_info', 'write_text'}:
        return SIMPLE
    if re.search(r'\b(organize|prepare|configure|troubleshoot|multiple|study session|continue)\b', request, re.I):
        return COMPLEX
    return ORDINARY
