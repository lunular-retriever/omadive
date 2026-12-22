"""Consequence policy independent of model-supplied safety assertions."""

import re

RISK = re.compile(
    r"\b(delete|erase|wipe|remove|trash|format|overwrite|discard|purchase|buy|pay|checkout|transfer|send|submit|publish|post|install|uninstall|password|credential|secret|token|security|factory reset|reset account|revoke|grant access|löschen|senden|bezahlen|kaufen|passwort|installieren)\b",
    re.I,
)
SENSITIVE_APP = re.compile(
    r"terminal|foot|kitty|alacritty|ghostty|password|keepass|bitwarden|bank|mail|signal|whatsapp|telegram|discord|polkit|checkout|payment|purchase|transfer|security|credential",
    re.I,
)
SAFE_NAV = re.compile(r"^(inbox|drafts|sent|archive|home|back|search|menu|help|view|preferences|settings|cancel)$", re.I)
HIGH_CONSEQUENCE_CONTEXT = re.compile(r"password|keepass|bitwarden|bank|polkit|checkout|payment|purchase|transfer|security|credential", re.I)
CONFIRM_CONTROL = {'ok', 'yes', 'confirm', 'accept', 'agree', 'continue', 'allow', 'authorize'}
NATIVE = {
    'workspace', 'focus', 'move_window', 'launch', 'open_location', 'window_state',
    'arrange_window', 'audio', 'audio_output', 'media', 'brightness', 'lock', 'close_window',
}
SAFE_KEYS = {
    'ctrl+l', 'ctrl+t', 'ctrl+tab', 'ctrl+shift+tab', 'ctrl+a', 'ctrl+c',
    'ctrl+f', 'ctrl+z', 'ctrl+shift+z', 'ctrl+shift+t', 'alt+left', 'alt+right',
    'tab', 'shift+tab', 'escape', 'up', 'down', 'left', 'right', 'pageup',
    'pagedown', 'home', 'end', 'f5', 'f11', 'alt+f', 'alt+e', 'ctrl+comma', 'f10', 'menu',
}


def confirmation_reason(name, args, window=None, point=None, request='', evidence=None):
    """Return a consequence category, independent of grounding confidence."""
    context = ' '.join(str((window or {}).get(k, '')) for k in ('class', 'title'))
    if name in NATIVE:
        if name == 'close_window' and re.search(r'unsaved|modified|\*', context, re.I):
            return 'unsaved_work'
        return None
    if name == 'scroll':
        return None
    # Risk-bearing objectives and actual observed labels cannot be overruled by
    # a model's description of an operation as harmless.
    if RISK.search(request):
        return 'consequential_request'
    if name in ('write_text', 'shortcut') and (window or {}).get('sensitive_input'):
        return 'sensitive_field'
    if name == 'shortcut':
        if SENSITIVE_APP.search(context):
            return 'sensitive_application'
        keys = str(args.get('keys', '')).lower()
        # Installed Papers registers Alt+Return for read-only Document Properties.
        if (window or {}).get('class', '').casefold() == 'org.gnome.papers' and keys == 'alt+return':
            return None
        # Calculator keyboard entry is local arithmetic. Keep global shortcuts,
        # clipboard operations outside the ordinary allowlist, and terminals gated.
        if re.search(r"^(?:omacalc|calculator|org\.gnome\.calculator|kcalc)$", str((window or {}).get("class", "")), re.I) and re.fullmatch(
                r"(?:[0-9a-f]|return|enter|equal|plus|minus|asterisk|slash|period|decimal|backspace|delete|kp_[a-z0-9]+|ctrl\+(?:r|h|m|backspace))", keys):
            return None
        app = str((window or {}).get("class", "")).casefold()
        if 'libreoffice' in app and keys == 'ctrl+f10':
            return None  # Writer formatting marks
        if re.search(r"firefox|chromium|chrome|zen", app) and keys in {"ctrl+shift+b", "ctrl+shift+o", "alt+d"}:
            return None
        if keys in {"return", "enter", "kp_enter"}:
            if RISK.search(context) or HIGH_CONSEQUENCE_CONTEXT.search(context):
                return "sensitive_application"
            if evidence and (RISK.search(evidence.get("nearby", "")) or HIGH_CONSEQUENCE_CONTEXT.search(evidence.get("nearby", ""))):
                return "potential_consequence"
            if evidence and evidence.get("effect") == "ordinary_dialog":
                return None
            return "confirmation_control"
        if keys not in SAFE_KEYS:
            return 'unrecognized_shortcut'
        return None
    if name == 'write_text':
        text = str(args.get('text', ''))
        if SENSITIVE_APP.search(context):
            return 'sensitive_application'
        if '\n' in text or '\r' in text or re.search(r'(?i)bearer\s+|-----BEGIN|(?:sk-|ghp_)[\w-]{10,}', text):
            return 'sensitive_or_multiline_text'
        return None
    if name == 'click_target':
        target = str(args.get('target', '')).strip()
        labels = [target, getattr(point, 'label', '') or '', str(args.get('observed_label', ''))]
        if evidence:
            labels.extend([evidence.get('label', ''), evidence.get('nearby', '')])
        if any(RISK.search(label) for label in labels):
            return 'consequential_target'
        if HIGH_CONSEQUENCE_CONTEXT.search(context):
            return 'sensitive_application'
        if SENSITIVE_APP.search(context) and not SAFE_NAV.fullmatch(target):
            return 'sensitive_application'
        if evidence and evidence.get('effect') in {'consequential', 'unknown'}:
            return 'potential_consequence'
        if any(label.strip().casefold() in CONFIRM_CONTROL for label in labels):
            # Generic dialog buttons need actual context. A verified ordinary
            # navigation/settings dialog can proceed when independent evidence
            # contains no risk terms.
            if evidence and evidence.get('effect') == 'ordinary_dialog':
                return None
            # A visibly verified Continue/OK navigation step can be routine,
            # but permission, agreement and authorization controls stay gated.
            generic_labels = {label.strip().casefold() for label in labels} & CONFIRM_CONTROL
            if (evidence and evidence.get('matches') is True
                    and evidence.get('effect') == 'navigation'
                    and generic_labels <= {'continue', 'ok'}
                    and target.casefold() in generic_labels
                    and evidence.get('label', '').strip().casefold() == target.casefold()
                    and re.search(r'\b(navigate|open|go to|visit|browse|continue|next page)\b', request, re.I)
                    and re.search(r'\b' + re.escape(target) + r'\b', evidence.get('nearby', ''), re.I)
                    and not HIGH_CONSEQUENCE_CONTEXT.search(evidence.get('nearby', ''))
                    and not (window or {}).get('sensitive_input')):
                return None
            return 'confirmation_control'
        return None
    return 'unclassified_operation'


def requires_confirmation(name, args, window=None, point=None, request='', evidence=None):
    return confirmation_reason(name, args, window, point, request, evidence) is not None
