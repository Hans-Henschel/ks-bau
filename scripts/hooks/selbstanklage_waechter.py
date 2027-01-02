#!/usr/bin/env python3
"""Stop-Hook: erinnert einmal bei Selbstanklage oder unbelegtem Nachreden (#5409).

Bauplan SYS-FEHLER-STRUKTUR-01, archiviert (Ticket #1802, Etappe W2).
Liest die Hook-Eingabe von stdin, prueft den Antworttext (last_assistant_message,
Rueckfall: letzte Assistenten-Nachricht aus transcript_path) auf die Muster
unten und meldet hoechstens einmal je Antwort-Kette mit {"systemMessage":...}.
W13-B2: Treffer und eigene Fehler als Hinweis-JSON und stderr-Zeile, immer Exit 0.
Grenze (Plan "Risiken"): ein Erinnerer, kein Garant (anthropics/claude-code #107915).
"""

import datetime
import json
import os
import re
import sys

# Quelle: Plan W2 "Wertetabelle", Zeile 1 (Hans' Wortlaut im Anlass: "Fehler liegt bei mir").
# Konsequenz: diese Formen loesen im Schlusstext aus; Nachreden separat seit #5409.
# `\w*fehler` deckt auch Zusammensetzungen ("Kernfehler lag bei mir"); Luecke aus Beispiel 9.
# Audit Runde 2: "Fehler von mir?" (Frage) trifft nicht; Konsequenz: rhetorische Selbstfrage "War das ein Fehler von mir? Ja." wird nicht erkannt — bewusst.
# Ticket #1969: "Fehler von mir" (148 Vorkommen, Befund #1802); "von mir aus gesehen/betrachtet/beurteilt/gesagt" ist Redewendung, kein Treffer.
MUSTER = [
    re.compile(r"\b\w*fehler\s+(?:liegt|lag|war|ist)\s+(?:wohl\s+)?bei\s+mir\b(?!\s+(?:nicht|nie)\b(?!\s+(?:nur|allein|bloß|bloss)\b))", re.IGNORECASE),
    re.compile(r"\b\w*fehler\s+von\s+mir\b(?!\s+aus\s+(?:gesehen|betrachtet|beurteilt|gesagt)\b)(?!\s*\?)", re.IGNORECASE),
    re.compile(r"\bmein\s+fehler\b", re.IGNORECASE),
    re.compile(r"\bmeine\s+schuld\b", re.IGNORECASE),
]

# Quelle: _runtime/5409/muster.py, gemessene Endfassung #5409.
# Grenzen (60/80 Zeichen, hoechstens zwei Zwischenwoerter) unveraendert aus ANF:
# Umschreibungen ausserhalb dieser Formen bleiben unerkannt.
KOPF = re.compile(
    r"^(?:\s|#\d+:|[*_#>–—·\-]|"
    r"(?:ZWISCHENSTAND|FERTIG|BLOCKER|ENTSCHEIDUNG)\b[*_]*(?:[ \t]*#\d+)?(?:[:\s–—·-]|$))+"
)
ANF = re.compile(r"""^(?:
 (?:(?:ja|ok(?:ay)?|entschuldigung|sorry)[,.:!]?\s+)?(?:da(?:mit)?\s+)?(?:du\s+hast|hast\s+du)\s+(?:(?!nicht\b|nur\b|teilweise\b|kein)\w+\s+){0,2}recht\b(?=\s*[^\w\s]|\s*(?:$|\n)|\s+(?:mit|damit|dass|und|aber|da|hier)\b)
 |stimmt\b(?!\s+(?:nicht|nur|das|es|die|der|mit)\b)(?!\s*\?)
 |(?:das|beides|alles|(?:der|die|dein|deine)\s+(?:vorwurf|einwand|kritik|hinweis|punkt|beobachtung|vermutung))\s+stimmt\b(?!\s+(?:nicht|nur|so\s+nicht|mit|überein)\b)(?!\s*\?)
 |(?:sehr\s+)?(?:berechtigt|gut|richtig|fair)e[rs]?\s+(?:punkt|frage|einwand|hinweis|kritik|vorwurf)\b
 |(?:völlig|absolut|vollkommen)\s+(?:richtig|recht)\b
 |[^.!?\n]{0,60}\bkam\s+von\s+mir\b
 |[^.!?\n]{0,60}\b(?:lag\s+ich|ich\s+lag)\s+falsch\b
 |(?P<haette>[^.!?\n]{0,60}\bich\s+hätte\b[^.!?\n]{0,80}\b(?:sollen|müssen)\b)
)""", re.I | re.X)
# Zahlen mit Einheit sind bewusst kein Beleg: Sonst bliebe ein Teil der
# gemessenen Nachreden unbemerkt (#5409, Nachbesserung 2).
BELEG = re.compile(r"```|`[^`\n]+`|https?://|\]\(|\bbeleg(?:t|e)?\s*:|\bgemessen\s*:|\b[\w./\\-]+\.[a-z][a-z0-9]*:\d+\b", re.I)

# Quelle: Plan W2 Ablauf (4) und Wertetabelle Zeile 3. Konsequenz: eine echte
# Selbstanklage in Anfuehrungszeichen/Code wird nicht erkannt (bewusst).
_CODEBLOCK = re.compile(r"```.*?(?:```|\Z)", re.DOTALL)
_INLINE = re.compile(r"`[^`\n]*`")
_ZITATZEILE = re.compile(r"^[ \t]*>.*$", re.MULTILINE)
# Anfuehrungszeichen-Zitate duerfen ueber Zeilenumbrueche gehen (Audit Runde 1), aber
# hoechstens ZITAT_MAX Zeichen und nie ueber eine Leerzeile (Absatzende).
# Wert 300: ein Zitat von 2-4 Saetzen; Quelle: Schaetzung (BAUCH), kein Messwert.
# Konsequenz: ein ungepaartes Zeichen versteckt hoechstens 300 Zeichen, nie einen
# weiteren Absatz; ein laengeres Zitat wird nicht ausgenommen (Fehlalarm moeglich).
ZITAT_MAX = 300
_K = r"(?:(?!\n[ \t]*\n)%s){0,%d}"
_ANFUEHRUNG = [
    re.compile("„" + _K % ("[^“”\"]", ZITAT_MAX) + "[“”\"]"),
    re.compile("“" + _K % ("[^”“]", ZITAT_MAX) + "”"),
    re.compile('"' + _K % ('[^"]', ZITAT_MAX) + '"'),
    re.compile("»" + _K % ("[^«]", ZITAT_MAX) + "«"),
]
# Verneinung (Audit Runde 1): "nicht mein Fehler", "kein Fehler von mir" sind keine
# Selbstanklage und werden vor dem Muster entfernt; "lag bei mir nicht" per Lookahead.
# Quelle: Audit-Einwand; Konsequenz: "nicht nur mein Fehler" bleibt Anklage (Hinweis).
_VERNEINUNG = [
    re.compile(r"\b(?:nicht|nie|niemals)\s+(?:mein\s+fehler|meine\s+schuld)\b", re.IGNORECASE),
    # Quelle: Hans-Entscheid "schmale Fassung" 2026-11-13 (Audit Runde 3 + Freigabe). Konsequenz bewusst:
    # "keinen einzigen / keineswegs ein / nicht unbedingt ein Fehler von mir" melden (Fehlalarm hingenommen,
    # ein Erinnerer mit hoechstens einem Hinweis je Antwort erinnert lieber einmal zu oft); "nicht ein Fehler
    # von mir, sondern gleich drei" gilt als Verneinung und meldet nicht.
    re.compile(r"\bkein(?:e|en|er)?\s+\w*fehler\s+von\s+mir\b", re.IGNORECASE),
    re.compile(r"\b(?:nicht|nie|niemals)\s+(?:ein|einen|der)\s+\w*fehler\s+von\s+mir\b", re.IGNORECASE),
]

# Quelle: Antwort-Disziplin; W13-B2 R5: Bildschirm-Hinweise fuer Hans, keine Modellbefehle.
BEGRUENDUNG = (
    "Selbstanklage erkannt. Die Regel verlangt stattdessen den Dreisatz: was passiert ist · "
    "welche Regel oder welches Werkzeug es zugelassen hat · was sich ändert."
)

NACHREDEN_BEGRUENDUNG = (
    "Zustimmung oder Selbstkritik am Antwortanfang ohne Beleg erkannt. "
    "Die Regel verlangt einen Beleg für die Zustimmung oder einen belegten Widerspruch."
)

# Quelle: Plan W2 "Prüfpunkt End-Turn-Pfade": eine Zeile (Zeit, Sitzung) je Treffer.
# Log-Format und _log_block-Name bleiben fuer vorhandene Leser unveraendert.
# Ablageort: Plan nennt nur "dasselbe Hook-Log", keinen Pfad; gewaehlt wie ruhig_marke.py
# (%LOCALAPPDATA%/Temp/<ordner>), ausserhalb des Repos; Test-Naht KS_SELBSTANKLAGE_LOG.
LOG_UNTERORDNER = os.path.join("Temp", "ks_selbstanklage")
LOG_DATEI = "waechter.log"


def _hinweis(text):
    try:
        sys.stderr.write("selbstanklage_waechter: %s\n" % str(text).replace("\n", " "))
    except Exception:
        pass


def _melden(text):
    """Stop-Systemgrenze: kein decision/additionalContext, beide Ausgaben separat abgesichert."""
    try:
        sys.stdout.write(json.dumps({"systemMessage": text}, ensure_ascii=True) + "\n")
        sys.stdout.flush()
    except Exception:
        pass
    try:
        sys.stderr.buffer.write((text.replace("\n", " ") + "\n").encode("utf-8"))
        sys.stderr.buffer.flush()
    except Exception:
        pass


def _ausfall(grund):
    # Nur kontrollierte Gruende/Typnamen, keine Eingabe oder werfendes Exception.__str__.
    try:
        _melden("Selbstanklage-Wächter: Prüfung nicht gelaufen (%s)" % grund)
    except Exception:
        pass


def bereinigen(text):
    """Text ohne Zitate, Codebloecke, Inline-Code, Anfuehrungszeichen-Text, Verneinungen."""
    # Reihenfolge: Blockzitate zuerst, damit ein ungepaarter Codeblock-Marker im
    # Zitat nicht den Rest der Antwort schluckt (Audit Runde 1).
    text = _ZITATZEILE.sub(" ", text)
    text = _CODEBLOCK.sub(" ", text)
    text = _INLINE.sub(" ", text)
    for muster in _ANFUEHRUNG:
        text = muster.sub(" ", text)
    for muster in _VERNEINUNG:
        text = muster.sub(" ", text)
    return text


def trifft(text):
    rest = bereinigen(text)
    return any(m.search(rest) for m in MUSTER)


def nachreden(text):
    """Eigene Aussage pruefen; Belege weiter im ersten nicht zitierten Rohabsatz."""
    roh = re.sub(r"^[ \t]*>.*(?:\n|$)", "", text, flags=re.MULTILINE).lstrip()
    kopf = roh
    for muster in _ANFUEHRUNG:
        kopf = muster.sub(" ", kopf)
    kopf = KOPF.sub("", kopf)
    treffer = ANF.match(kopf)
    if not treffer:
        return False
    # Fragen und Verneinungen nur im ersten Teilsatz ausnehmen; die Selbstkritik
    # "ich haette ... sollen/muessen" bleibt auch mit "nicht" eine Selbstkritik.
    erster = re.split(r"[,.;:!\n–—()\-]|\bund\b", kopf, maxsplit=1, flags=re.I)[0]
    if not treffer.group("haette"):
        if "?" in erster or re.match(r"^(?:stimmt|kam)\s+\w[^.!?\n]*\?", kopf, re.I):
            return False
        if re.search(r"\b(?:nicht|nie|kein\w*|nichts|nur|teilweise)\b", erster, re.I):
            return False
    return not BELEG.search(KOPF.sub("", roh).split("\n\n")[0])


def _text_aus_transkript(pfad):
    """Text der letzten Assistenten-Nachricht aus einer jsonl-Transkriptdatei."""
    letzter = ""
    with open(pfad, encoding="utf-8") as datei:
        for zeile in datei:
            try:
                eintrag = json.loads(zeile)
            except ValueError:
                continue
            if not isinstance(eintrag, dict):
                continue
            nachricht = eintrag.get("message")
            if eintrag.get("type") != "assistant" or not isinstance(nachricht, dict):
                continue
            inhalt = nachricht.get("content")
            if isinstance(inhalt, str):
                text = inhalt
            elif isinstance(inhalt, list):
                text = "\n".join(
                    b.get("text", "") for b in inhalt
                    if isinstance(b, dict) and b.get("type") == "text"
                )
            else:
                continue
            if text.strip():
                letzter = text
    return letzter


def _log_pfad():
    eigen = os.environ.get("KS_SELBSTANKLAGE_LOG")
    if eigen:
        return eigen
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return None
    return os.path.join(local, LOG_UNTERORDNER, LOG_DATEI)


def _log_block(session_id, art):
    try:
        pfad = _log_pfad()
        if not pfad:
            return
        os.makedirs(os.path.dirname(pfad), exist_ok=True)
        zeit = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(pfad, "a", encoding="utf-8") as datei:
            datei.write("%s block session=%s art=%s\n" % (zeit, session_id, art))
    except Exception as fehler:
        _hinweis("Log nicht schreibbar: %s" % type(fehler).__name__)


def main():
    try:
        # Bytes + UTF-8: Claude Code sendet UTF-8, die Windows-Konsolen-Codepage darf nicht greifen.
        daten = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if not isinstance(daten, dict):
            raise ValueError("Eingabe ist kein JSON-Objekt")
        if daten.get("stop_hook_active") is True:
            return 0  # kein zweiter Hinweis (Plan W2, Schleifenschutz)
        text = daten.get("last_assistant_message")
        if not isinstance(text, str) or not text.strip():
            pfad = daten.get("transcript_path")
            if not isinstance(pfad, str) or not pfad:
                _ausfall("kein Text und kein Transkript")
                return 0
            text = _text_aus_transkript(pfad)
            if not text.strip():
                _ausfall("kein Antworttext im Transkript")
                return 0
        art = None
        if text:
            if trifft(text):
                art = "selbstanklage"
            # Bericht-Texte und stille Laeufe bleiben wie bisher von Nachreden ausgenommen.
            elif (os.environ.get("KS_SELBSTLAUF_STILL") != "1"
                  and not re.match(r"^[\s*_#>–—·-]*(?:FERTIG|BLOCKER|ENTSCHEIDUNG)\b", text)
                  and nachreden(text)):
                art = "nachreden"
        if art:
            _log_block(daten.get("session_id"), art)
            grund = BEGRUENDUNG if art == "selbstanklage" else NACHREDEN_BEGRUENDUNG
            _melden(grund)
    except Exception as fehler:
        _ausfall(type(fehler).__name__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
