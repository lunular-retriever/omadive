"""Consequence policy independent of model-supplied safety assertions."""

import re

RISK = re.compile(
    r"\b(delete|erase|wipe|remove|trash|format|overwrite|discard|purchase|buy|pay|checkout|transfer|send|submit|publish|install|uninstall|password|credential|secret|token|security|factory reset|löschen|senden|bezahlen|kaufen|passwort|installieren)\b",
    re.I,
)
SENSITIVE_APP = re.compile(
    r"terminal|foot|kitty|alacritty|ghostty|password|keepass|bitwarden|bank|mail|signal|whatsapp|telegram|discord|polkit|checkout|payment|purchase|transfer|security|credential",
    re.I,
)
SAFE_NAV = re.compile(r"^(inbox|drafts|sent|archive|home|back|search|menu|help|view|preferences|settings|cancel)$",re.I)
HIGH_CONSEQUENCE_CONTEXT = re.compile(r"password|keepass|bitwarden|bank|polkit|checkout|payment|purchase|transfer|security|credential",re.I)
NATIVE = {
    "workspace",
    "focus",
    "move_window",
    "launch",
    "open_location",
    "window_state",
    "arrange_window",
    "audio",
    "audio_output",
    "media",
    "brightness",
    "lock",
    "close_window",
}


def requires_confirmation(name, args, window=None, point=None, request=""):
    """Use actual operation, request and observed context; unknown input is conservative."""
    context = " ".join(str((window or {}).get(k, "")) for k in ("class", "title"))
    if name in NATIVE:
        return name == "close_window" and bool(
            re.search(r"unsaved|modified|\*", context, re.I)
        )
    if RISK.search(request) or RISK.search(" ".join(str(v) for v in args.values())):
        return True
    if name == "scroll":
        return False
    if name in ("write_text", "shortcut") and (window or {}).get("sensitive_input"):
        return True
    if name == "shortcut":
        keys = str(args.get("keys", "")).lower()
        return bool(SENSITIVE_APP.search(context)) or keys not in {
            "ctrl+l",
            "ctrl+t",
            "ctrl+tab",
            "ctrl+shift+tab",
            "ctrl+a",
            "ctrl+c",
            "ctrl+f",
            "ctrl+z",
            "ctrl+shift+z",
            "ctrl+shift+t",
            "alt+left",
            "alt+right",
            "tab",
            "shift+tab",
            "escape",
            "up",
            "down",
            "left",
            "right",
            "pageup",
            "pagedown",
            "home",
            "end",
            "f5",
            "f11",
        }
    if name == "write_text":
        text = str(args.get("text", ""))
        return bool(
            SENSITIVE_APP.search(context)
            or "\n" in text
            or "\r" in text
            or re.search(r"(?i)bearer\s+|-----BEGIN|(?:sk-|ghp_)[\w-]{10,}", text)
        )
    if name == "click_target":
        # A matched accessibility or OCR label is evidence; the model's target alone is not.
        return (
            bool(HIGH_CONSEQUENCE_CONTEXT.search(context))
            or (bool(SENSITIVE_APP.search(context)) and not SAFE_NAV.fullmatch(str(args.get("target", "")).strip()))
            or str(args.get("target", "")).strip().casefold()
            in {
                "ok",
                "yes",
                "confirm",
                "accept",
                "agree",
                "continue",
                "allow",
                "authorize",
            }
            or not point
            or point.source not in {"AT-SPI", "OCR"}
        )
    return True
