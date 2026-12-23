"""User-originated steering and bounded, in-memory authorization for a turn."""

from dataclasses import dataclass
import re


def command(text):
    value = ' '.join(re.findall(r"\w+", text.casefold()))
    value = re.sub(r'^(?:(?:actually|please) )+', '', value)
    if value in {'continue', 'resume', 'continue from here', 'continue the setup', 'continue the workflow', 'continue the task', 'continue the task we were working on', 'continue what we were doing', 'resume the setup', 'resume the workflow', 'resume the task', 'weiter', 'weitermachen'}:
        return 'resume'
    if value in {'pause', 'pause guidance', 'wait', 'warte'} or re.match(r'^pause (?:the )?(?:task|setup|workflow|execution)\b', value):
        return 'pause'
    if re.match(r"^(?:stop (?:clicking|typing|moving the mouse|acting|using the mouse)|don t click anymore|do not click anymore|let me (?:handle|do)|i ll do|i will do|my control|switch to guidance|take over manually|ich übernehme)\b", value):
        return 'takeover'
    if value in {'stop', 'cancel', 'stop doing that', 'cancel the task', 'stop the task', 'end guidance', 'stop guiding me', 'end the task', 'please stop', 'that s enough', 'that is enough', 'stopp', 'abbrechen', 'das reicht'}:
        return 'end'
    return None


def correction(text):
    return bool(re.match(r"\s*(?:actually|instead|continue|resume|skip|don['’]t|do not|use .+ instead|omit|leave|wait[, ]|ändere|stattdessen)\b", text, re.I))


def informational(request):
    """Clear questions authorize observation, even with Action mode selected."""
    text = re.sub(r"^(?:wait[, ]+|please\s+|can you\s+|could you\s+|would you\s+)+", "", request.strip().casefold())
    question = re.match(r"^(?:what|why|which|where|how (?:do|can|should|does|is|to)|explain|describe|tell me|show me where|compare|is|are|does|did|should i|can i|could i|would it|will it|was|warum|welche[rns]?|wo|wie|beschreibe|erkläre|vergleiche)\b", text)
    instructed_action = re.search(r"(?:[.!?]\s*|\bthen\s+|\band\s+)(?:please\s+)?(?:open|launch|switch|move|click|change|set|enable|disable|close|send|type|write|arrange)\b", text)
    return bool(question and not instructed_action)


def question(text):
    reference = " ".join(re.findall(r"\w+", text.casefold()))
    return reference in {"that one", "this one", "das da", "den da"} or informational(text) or bool(re.match(r"\s*(?:wait[, ]+)?(?:explain|what|why|which|where|how|was|warum|wie|wo|erkläre)\b", text, re.I))


@dataclass(frozen=True)
class Delegation:
    """One highlighted control, or remaining work within a guided app/objective."""
    guide: object
    target: str = ''
    desired: bool | None = None
    remaining: bool = False
    window_address: str = ''

    def __post_init__(self):
        object.__setattr__(self, 'window_address', self.guide.last_target_window or self.guide.window.get('address', ''))

    def permits(self, window):
        return self.guide.relevant(window) and (self.remaining or window.get('address') == self.window_address)

    def objective(self, text):
        if self.remaining:
            return text
        verb = 'click' if self.desired is None else 'enable' if self.desired else 'disable'
        return f'{verb.capitalize()} {self.target}'


def delegation(text, guide):
    if not guide or question(text):
        return None
    value = re.sub(r"^(?:actually[, ]+|please\s+|can you\s+|could you\s+|would you\s+)+", '', text.strip().casefold()).rstrip('.!?')
    if re.fullmatch(r"(?:do|complete|finish|perform) (?:the )?(?:remaining steps|rest)(?: (?:of (?:this|the) (?:task|objective)|for me))*", value):
        return Delegation(guide, remaining=True)
    label = guide.last_highlighted_control
    if not label:
        return None
    if re.fullmatch(r"(?:click|tap|press) (?:that|this|it|(?:the )?highlighted (?:control|button)|(?:the )?" + re.escape(label.casefold()) + r")(?: for me)?|(?:you can )?do (?:it|this|that|(?:this|that|the current) step)(?: for me)?", value):
        # The user may have asked how to establish a named state, then
        # delegated the highlighted control. Keep that state if still relevant.
        pattern = r"\b(enable|disable|turn on|turn off|check|uncheck)\s+(?:the\s+)?" + re.escape(label) + r"\b"
        named_state = next((match for text in reversed([guide.objective, *guide.directives]) if (match := re.search(pattern, text, re.I))), None)
        desired = named_state[1].casefold() in {'enable', 'turn on', 'check'} if named_state else None
        return Delegation(guide, label, desired)
    match = re.fullmatch(r"(enable|disable|turn on|turn off|check|uncheck) (?:this|that|it|(?:this|that|the highlighted) (?:option|setting|switch|control)|(?:the )?" + re.escape(label.casefold()) + r")(?: for me)?", value)
    if match:
        return Delegation(guide, label, match[1] in {'enable', 'turn on', 'check'})
    match = re.fullmatch(r"(?:leave|turn|set) (?:it|this|that) (on|off)", value)
    if match:
        return Delegation(guide, label, match[1] == 'on')
    return None


@dataclass
class Interaction:
    """GUI-owned handoff. A worker retains its cancellation event until settlement."""
    pending: str | None = None
    paused: bool = False
    autonomous: bool = False
    delegated: Delegation | None = None
    takeover: bool = False
    last_highlight: object = None
