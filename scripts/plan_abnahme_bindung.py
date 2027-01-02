"""Bind only the displayed example acceptance, never unrelated plan edits.

The reader owns block recognition; the ordinary fingerprint and release gate
remain unchanged. Rest values retain every other character, including comments.
"""
import hashlib
import re
from pathlib import Path

import gate_vorflug as gate
import plan_fingerprint as plan


FELDER = ("menschlich_bestaetigter_plan_fp", "freigegebener_plan_fp",
          "erwarteter_plan_fp")


def _lesetext(text):
    """Keep original character offsets while applying the reader's removals."""
    positionen = list(range(len(text)))
    sauber = text
    for muster in (re.compile(r"```.*?```", re.DOTALL), gate._HTML_KOMMENTAR_RE):
        teile, orte, start = [], [], 0
        for treffer in muster.finditer(sauber):
            teile.append(sauber[start:treffer.start()])
            orte.extend(positionen[start:treffer.start()])
            start = treffer.end()
        teile.append(sauber[start:])
        orte.extend(positionen[start:])
        sauber, positionen = "".join(teile), orte
    # Fail closed if the reader ever changes its sanitizing contract.
    if sauber != gate._HTML_KOMMENTAR_RE.sub("", gate._text_ohne_code_fences(text)):
        return None
    return sauber, positionen


def _rest_text(text, block):
    gelesen = _lesetext(text)
    if gelesen is None:
        return None
    sauber, positionen = gelesen
    zeilen = sauber.split(chr(10))
    start = block["start_zeile"]
    ende = start + 1
    while ende < len(zeilen):
        z = zeilen[ende]
        if gate._BEISPIEL_UEBERSCHRIFT_ANFANG_RE.match(z):
            break
        if block["art"] == "feld" and (
                gate._BEISPIEL_TRENNLINIE_RE.match(z)
                or (gate._BEISPIEL_FETTFELD_RE.match(z)
                    and gate._beispiel_zeilen_art(z) is None)):
            break
        ende += 1
    # Delete only full, reader-recognized original lines. Hidden text on a
    # recognized line remains significant rather than disappearing with it.
    streichen = set()
    offset = 0
    rohzeilen = text.splitlines(keepends=True)
    rohstart = {}
    for i, z in enumerate(rohzeilen):
        rohstart[offset] = i
        offset += len(z)
    offset = 0
    for i, z in enumerate(zeilen):
        if start < i < ende and (not z.strip() or gate._beispiel_zeilen_art(z)):
            if offset < len(positionen):
                original = positionen[offset]
                idx = rohstart.get(original)
                if idx is not None and rohzeilen[idx].rstrip(chr(10)) == z:
                    streichen.add(idx)
        offset += len(z) + 1
    return "".join(z for i, z in enumerate(rohzeilen) if i not in streichen)


def plan_rest(wurzel, docs, basis, beispiele, block_leser, welle_id):
    """Return (all-paper rest value, unique matching reader block), or None."""
    fp, _, _ = plan.plan_fingerprint(str(wurzel), docs)
    if fp is None:
        return None
    paare, passend = {}, []
    try:
        for doc in docs:
            key, voll, _ = plan._plan_doc_kanonisch(str(wurzel), doc)
            text = Path(voll).read_bytes().decode("utf-8")
            text = text.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
            bloecke = [b for _, b in block_leser(
                wurzel, [doc], welle_id, basis_ordner=basis, texte={str(doc): text})]
            eigene = [b for b in bloecke if b["beispiele"] == beispiele]
            passend.extend(eigene)
            if eigene:
                text = _rest_text(text, eigene[0])
                if text is None:
                    return None
            # Only the optional final newline is insignificant, not blank lines.
            text = text.removesuffix(chr(10))
            paare[key] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    except (OSError, UnicodeError):
        return None
    nachher, _, _ = plan.plan_fingerprint(str(wurzel), docs)
    if nachher != fp or len(passend) != 1:
        return None
    return paare, passend[0]


def vorlage_rest(wurzel, docs, basis, beispiele, gebunden, block_leser, welle_id):
    """Capture only the bound on-disk version, not an already changed plan."""
    fp, _, _ = plan.plan_fingerprint(str(wurzel), docs)
    if not gebunden or fp != gebunden:
        return None
    rest = plan_rest(wurzel, docs, basis, beispiele, block_leser, welle_id)
    nachher, _, _ = plan.plan_fingerprint(str(wurzel), docs)
    if rest is None or nachher != fp:
        return None
    return {"plan_fp": fp, "rest": rest[0], "beispiele": beispiele}


def neu_bindung(state, wurzel, basis, block_leser):
    """Pure state delta; empty on missing/ambiguous/changed/invalid acceptance."""
    alt = state.get("beispiel_plan_rest")
    if not alt:
        return {}
    docs = state.get("plan_docs") or []
    vorher, _, _ = plan.plan_fingerprint(str(wurzel), docs)
    if vorher is None:
        return {}
    rest = plan_rest(wurzel, docs, basis, alt["beispiele"], block_leser, state.get("welle_id"))
    if rest is None or rest[0] != alt["rest"]:
        return {}
    block = rest[1]
    if (gate.beispiel_block_klassifizieren(block) != "gueltig"
            or block["abnahme_ziffer"] != state.get("beispiel_abnahme_ziffer")):
        return {}
    abnahme = block["abnahme"]
    if abnahme.get("sitzung"):
        stellung = state.get("halte_beispiele", "an")
        if (stellung not in ("semi", "aus")
                or not abnahme["wortlaut"].startswith(
                    "Halte-Tafel beispiele=%s · Zeile " % stellung)):
            return {}
    fp, _, _ = plan.plan_fingerprint(str(wurzel), docs)
    if fp is None or fp != vorher:
        return {}
    return {feld: fp for feld in FELDER if state.get(feld) == alt["plan_fp"]}
