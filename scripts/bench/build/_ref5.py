# Referenz = realer KS-Persona-Schutz-Kern (persona.py:36-128, 1:1)
CUT_THRESHOLD = 0.5


def has_yaml_header(text):
    if text is None:
        return False
    if text.startswith("﻿"):
        text = text[1:]
    lines = text.splitlines()
    i = 0
    while i < len(lines) and lines[i].strip() == "":
        i += 1
    if i >= len(lines) or lines[i].strip() != "---":
        return False
    for j in range(i + 1, len(lines)):
        if lines[j].strip() == "---":
            return True
    return False


def reconstruct(tool_name, tool_input, prior_text):
    if tool_name == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    if tool_name == "Edit":
        if prior_text is None:
            return None
        old = tool_input.get("old_string")
        new = tool_input.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or old == "":
            return None
        if old not in prior_text:
            return None
        if tool_input.get("replace_all"):
            return prior_text.replace(old, new)
        return prior_text.replace(old, new, 1)
    if tool_name == "MultiEdit":
        if prior_text is None:
            return None
        edits = tool_input.get("edits")
        if not isinstance(edits, list) or not edits:
            return None
        text = prior_text
        for e in edits:
            if not isinstance(e, dict):
                return None
            old = e.get("old_string")
            new = e.get("new_string")
            if not isinstance(old, str) or not isinstance(new, str) or old == "":
                return None
            if old not in text:
                return None
            if e.get("replace_all"):
                text = text.replace(old, new)
            else:
                text = text.replace(old, new, 1)
        return text
    return None


def evaluate(tool_name, tool_input, prior_text):
    new_text = reconstruct(tool_name, tool_input, prior_text)
    if new_text is None:
        return True, "nicht rekonstruierbar -> fail-closed"
    prior_had_header = prior_text is not None and has_yaml_header(prior_text)
    if prior_had_header and not has_yaml_header(new_text):
        return True, "Header-Zerstoerung"
    if prior_text is not None:
        old_l, new_l = len(prior_text.splitlines()), len(new_text.splitlines())
        old_c, new_c = len(prior_text), len(new_text)
        if old_l > 0 and new_l < CUT_THRESHOLD * old_l:
            return True, "Zeilen-Cut >50%"
        if old_c > 0 and new_c < CUT_THRESHOLD * old_c:
            return True, "Zeichen-Cut >50%"
    return False, ""
