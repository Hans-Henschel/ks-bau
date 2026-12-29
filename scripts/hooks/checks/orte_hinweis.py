# -*- coding: utf-8 -*-
"""W-B (#5428) - Orts-Hinweis im Durchlass-Pfad des Hauptordner-Waechters (und Direktstart).

Reine Stdlib. Dieses Modul haelt NICHTS an: es liefert nur einen Hinweistext (oder None) und
schreibt je geregeltem Treffer eine Protokoll-Zeile; allgemeine Grundregel-Treffer
bleiben ohne Merkzettel, damit der Tagesbericht keine neuen Warnungen zaehlt. Der Aufrufer (mainfolder_protect_block.py) gibt ihn
als `additionalContext` aus, Exit 0. Kein deny, kein ask, kein systemMessage, kein updatedInput.

Urteil:
  - Ziele nur aus `orte.angelegte_ziele(werkzeug, eingabe, basis)` (nur was angelegt wird).
  - Liste und Zonen werden je Aufruf genau einmal geladen; `orte.beurteile(pfad, liste=...)`
    bekommt die geladene Liste und nimmt die darin gemerkten Zonen wieder. Ist `<Ort>` nicht
    bestimmbar (`OrteFehler`), wird das je Aufruf genau einmal als `fehler` vermerkt und die
    Pruefung endet still.
  - Je Ziel `orte.beurteile(pfad, liste=...)`: Hinweis nur bei neuem, nicht gelistetem Eintrag
    ganz oben (`gelistet` False und `existiert` False) -> regel "oben-neu". Bestehendes, Lesen
    und alles tiefer bleibt still.
  - Alle Fehlformen aus `orte.form_stellen(befehl, werkzeug, basis)` (Bash|PowerShell, je
    Ziel aufgeloest wie in `angelegte_ziele()`; bei Programm-Code gegen das Laufwerk des cwd)
    -> "schraegstrich-verloren" | "laufwerk-als-ordner" mit genau dem beanstandeten Pfad.
    Jede `laufwerk-als-ordner`-Stelle wird ueber `orte.beurteile(oben)` beurteilt: gelistet,
    vorhanden oder None -> diese Stelle entfaellt, die uebrigen bleiben;
    ohne passende Zone gilt die Grundregel, ihr Treffer traegt `allgemein`.
    `oben` None -> melden. Traegt ein `oben-neu`-Ziel denselben Pfad, bleibt es bei einem Hinweis
    mit der Fehlform als `regel`; andere Ziele behalten "oben-neu". Der erste Satz nennt den
    Fehler, der Rest ab "Vorgesehen:" bleibt gleich.
  - Je geregeltem Pfad eine Protokoll-Zeile `warnung` mit den Feldern des Plans, ohne Befehlstext.
    `allgemein` bei Ziel oder Laufwerks-Fehlform: Nutzer-Ort ist ausdruecklich in Ordnung,
    kein `aufgehalten`-Befehl und keine Protokoll-Zeile (auch nicht als fehlend gezaehlt).
    `schraegstrich-verloren` am selben Pfad behaelt bisherigen Text und Protokoll-Zeile.
  - Scheitert das Schreiben einer Zeile (`protokoll_schreiben()` gibt False zurueck oder wirft),
    zaehlt sie im Hinweistext als nicht vermerkt; None aus einem Ersatz-Modul gilt als geschrieben.
  - Enthaelt der Pfad nicht aufgeloeste Teile (`$`, `{`, `}`, Backtick), steht im vorgeschlagenen
    `grund`-Befehl der Eintrag `oben` statt des Pfads; der erste Satz nennt weiter den Pfad.
  - "Vorgesehen: <zweck-orte>": Zwecke ueber `orte.zweck_ordner(zweck, anlegen=False)`, Orte
    auf fehlendem Laufwerk (OrteFehler) werden weggelassen; erst geholt, wenn es einen Treffer gibt.
  - Die gemeinsame Zeitgrenze von 0,5 s misst nur die Zeit, die `protokoll_schreiben` selbst
    verbraucht (Summe ueber alle Zeilen eines Aufrufs, auch `fehler`), nicht Laden und Auswerten;
    die erste Zeile wird damit immer versucht.

Direktstart: Hook-JSON als UTF-8-Bytes auf stdin, reiner Hinweistext (UTF-8-Bytes mit
Zeilenende) oder nichts auf stdout, immer Exit 0. `scripts/` steht vorn im Suchpfad.
(PretoolUse-JSON mit `additionalContext` gibt allein der Aufrufer in
`mainfolder_protect_block.py` aus.)

Grenzen: Schreiben durch ein gestartetes Programm und NotebookEdit sieht der Hook nicht; ob das
Modell den Hinweis befolgt, ist ungemessen. Jeder eigene Fehler laesst durch und wird ueber
`orte.protokoll_schreiben("fehler", ...)` vermerkt, soweit das selbst geht.
"""
import json
import os
import re
import sys
import time

_HIER = os.path.dirname(os.path.abspath(__file__))
_HOOKS = os.path.dirname(_HIER)
_SKRIPTE = os.path.dirname(_HOOKS)
for _ordner in (_HOOKS, _SKRIPTE):
    if _ordner not in sys.path:
        sys.path.insert(0, _ordner)

SHELL_WERKZEUGE = ("Bash", "PowerShell")
DATEI_WERKZEUGE = ("Edit", "Write", "MultiEdit")
ZWECKE = ("temp", "test", "mess", "sicherung", "erzeugt")
# Wert 0,5 s · Quelle: Schloss-Wartezeit im Plan, „Gemeinsame Schnittstellen“ (BAUCH) · Folge: alle
# Protokoll-Zeilen eines Aufrufs teilen sich diese Grenze; danach werden die restlichen nicht mehr
# geschrieben und der Hinweistext nennt ihre Zahl am Ende (der Hinweis selbst bleibt vollstaendig).
_PROTOKOLL_S = 0.5

# Bisheriger Text fuer geregelte Treffer; allgemeine Grundregel-Treffer stehen separat.
_KOPF = {
    "oben-neu": "Orts-Hinweis: %s w\u00e4re ein neuer Eintrag ganz oben und steht nicht in der Orts-Liste.",
    "schraegstrich-verloren": (
        "Orts-Hinweis: Die R\u00fcckw\u00e4rts-Schr\u00e4gstriche gehen verloren, der Befehl arbeitet mit "
        "einem zusammengeklebten Namen: %s. Abhilfe: Pfad in Anf\u00fchrungszeichen setzen oder "
        "Vorw\u00e4rts-Schr\u00e4gstriche nehmen."),
    "laufwerk-als-ordner": (
        "Orts-Hinweis: %s legt einen Ordner an, der nur wie ein Laufwerksbuchstabe hei\u00dft. "
        "Abhilfe: das Laufwerk als D:/\u2026 schreiben."),
}
_REST = (
    ' Vorgesehen: %s. Grund nachreichen: python scripts/orte.py grund %s "<Grund>" \u2014 '
    'oder an den vorgesehenen Ort umziehen. Hat die Ordnung Dich aufgehalten: '
    'python scripts/orte.py aufgehalten "<was>".')


_GRUNDREGEL_KOPF = (
    "Orts-Hinweis: %s w\u00e4re ein neuer Eintrag ganz oben. F\u00fcr diesen Ort gibt es keine "
    "eigenen Regeln, darum gilt die Grundregel: ganz oben nichts Neues.")
_GRUNDREGEL_REST = (
    ' Vorgesehen: %s. Hat der Nutzer diesen Ort ausdr\u00fccklich genannt, ist er in Ordnung; '
    'sonst an den vorgesehenen Ort umziehen oder den Grund nachreichen: '
    'python scripts/orte.py grund %s "<Grund>".')


_VERLOREN = ("$", "{", "}", "`")      # nicht aufgeloeste Teile im Pfad


def _oberster(pfad):
    """Oberster Eintrag als woertlicher Pfad (Laufwerk plus erster Ordner) oder None."""
    if not isinstance(pfad, str):
        return None
    m = re.match(r"^([A-Za-z]):/(.*)$", pfad.replace("\\", "/"))
    if not m:
        return None
    erster = m.group(2).lstrip("/").split("/", 1)[0]
    return "%s:/%s" % (m.group(1), erster) if erster else None


def _grund_pfad(pfad, oben):
    """Pfad im vorgeschlagenen `grund`-Befehl: bei nicht aufgeloesten Teilen der oberste Eintrag,
    sonst der Pfad selbst."""
    if any(z in pfad for z in _VERLOREN) and isinstance(oben, str) and oben.strip():
        return oben
    return pfad


def _zitat(pfad, werkzeug):
    """Anfuehrungszeichen im `grund`-Befehl: enthaelt der eingesetzte Pfad `$` oder einen Backtick,
    einfache statt doppelter (die Shell wuerde sie sonst auswerten). Ein Apostroph darin wird
    passend zur Shell maskiert: PowerShell verdoppelt es, Bash schliesst die einfache Anführung,
    setzt Rueckstrich und Apostroph und oeffnet sie wieder."""
    if "$" in pfad or "`" in pfad:
        if "'" in pfad:
            if werkzeug == "PowerShell":
                return "'%s'" % pfad.replace("'", "''")
            return "'%s'" % pfad.replace("'", "'\\''")
        return "'%s'" % pfad
    return '"%s"' % pfad


def _zweck_orte(orte):
    """Vorgesehene Zweck-Orte als ein Satz; fehlendes Laufwerk (OrteFehler) wird weggelassen."""
    ortefehler = getattr(orte, "OrteFehler", None)
    teile = []
    for zweck in ZWECKE:
        try:
            pfad = orte.zweck_ordner(zweck, anlegen=False)
        except Exception as exc:
            if ortefehler is not None and isinstance(exc, ortefehler):
                continue
            raise
        if isinstance(pfad, str) and pfad.strip():
            teile.append("%s: %s" % (zweck, pfad))
    if not teile:
        return "kein Ort auf diesem Rechner"
    return "; ".join(teile)


def hinweis(werkzeug, eingabe, basis, session_id=None, agent_id=None):
    """Hinweistext fuer diesen Aufruf oder None. Wirft nie (jeder Fehler laesst durch)."""
    budget = {"verbraucht": 0.0}
    try:
        return _hinweis(werkzeug, eingabe, basis, session_id, agent_id, budget)
    except BaseException as exc:
        _fehler_protokoll(werkzeug, basis, session_id, agent_id, exc, budget)
        return None


def _hinweis(werkzeug, eingabe, basis, session_id, agent_id, budget):
    if werkzeug not in SHELL_WERKZEUGE and werkzeug not in DATEI_WERKZEUGE:
        return None
    if not isinstance(eingabe, dict):
        return None
    import orte

    if werkzeug in SHELL_WERKZEUGE:
        befehl = eingabe.get("command") or ""
    else:
        befehl = eingabe.get("file_path") or ""
    if not isinstance(befehl, str) or not befehl.strip():
        return None
    ziele = orte.angelegte_ziele(werkzeug, eingabe, basis) or []
    ziele = [z for z in ziele if isinstance(z, str) and z.strip()]
    stellen = orte.form_stellen(befehl, werkzeug, basis) or []
    if not ziele and not stellen:
        return None
    liste = orte.laden()
    ortefehler = getattr(orte, "OrteFehler", Exception)
    try:
        orte.zonen(liste)                # loest `<Ort>` je Aufruf einmal auf (Cache in `liste`)
    except ortefehler as exc:
        _fehler_protokoll(werkzeug, basis, session_id, agent_id, exc, budget)
        return None

    treffer = {}  # Schluessel -> {"pfad", "regel", "oben", "allgemein"}, Reihenfolge erhalten

    def merke(pfad, regel, oben=None, allgemein=False):
        if not (isinstance(pfad, str) and pfad.strip()):
            pfad = "(Pfad nicht lesbar)"
        schluessel = os.path.normcase(os.path.normpath(pfad.replace("\\", "/")))
        if schluessel in treffer:
            if allgemein and treffer[schluessel]["regel"] == "schraegstrich-verloren":
                return
            treffer[schluessel]["pfad"] = pfad
            treffer[schluessel]["regel"] = regel
            treffer[schluessel]["allgemein"] = allgemein
            if isinstance(oben, str) and oben.strip():
                treffer[schluessel]["oben"] = oben
        else:
            treffer[schluessel] = {"pfad": pfad, "regel": regel, "oben": oben, "allgemein": allgemein}

    for ziel in ziele:
        urteil = orte.beurteile(ziel, liste=liste)
        if urteil is not None and not urteil["gelistet"] and not urteil["existiert"]:
            oben = None
            if isinstance(urteil, dict):
                zone, name = urteil.get("zone"), urteil.get("name")
                if isinstance(zone, str) and isinstance(name, str) and zone and name:
                    oben = zone.rstrip("/\\") + "/" + name
            merke(ziel, "oben-neu", oben or _oberster(ziel), urteil.get("allgemein", False))

    for stelle in stellen:
        if not isinstance(stelle, dict):
            continue
        pfad = stelle.get("pfad")
        if not (isinstance(pfad, str) and pfad.strip()):
            pfad = "(Pfad nicht lesbar)"
        regel = stelle.get("regel") or "oben-neu"
        oben = stelle.get("oben")
        allgemein = False
        if regel == "laufwerk-als-ordner":
            if oben is not None:
                urteil = orte.beurteile(oben, liste=liste)
                if urteil is None or urteil["gelistet"] or urteil["existiert"]:
                    continue                # gelistet, vorhanden oder frei: still
                allgemein = urteil.get("allgemein", False)
        merke(pfad, regel, oben if isinstance(oben, str) and oben.strip() else _oberster(pfad), allgemein)

    if not treffer:
        return None

    zweck_orte = _zweck_orte(orte)
    eintraege = list(treffer.values())
    texte = []
    for eintrag in eintraege:
        pfad, regel = eintrag["pfad"], eintrag["regel"]
        kopf = _KOPF.get(regel, _KOPF["oben-neu"])
        rest = _REST
        if eintrag["allgemein"]:
            if regel == "oben-neu":
                kopf = _GRUNDREGEL_KOPF
            rest = _GRUNDREGEL_REST
        grund_pfad = _grund_pfad(pfad, eintrag.get("oben"))
        texte.append(kopf % pfad + rest % (zweck_orte, _zitat(grund_pfad, werkzeug)))
    eintraege = [e for e in eintraege if not e["allgemein"]]
    nicht_vermerkt = 0
    zeitgrenze = False
    schreibfehler = False
    for nummer, eintrag in enumerate(eintraege):
        lage = _protokoll_zeile(
            orte, budget, "warnung", eintrag["pfad"], werkzeug=werkzeug, sitzung=session_id,
            helfer=agent_id, cwd=basis, regel=eintrag["regel"], grund=None)
        if lage is None:
            zeitgrenze = True
            nicht_vermerkt += len(eintraege) - nummer
            break
        if not lage:
            schreibfehler = True
            nicht_vermerkt += 1
    text = "\n".join(texte)
    if nicht_vermerkt:
        gruende = []
        if zeitgrenze:
            gruende.append("Zeitgrenze erreicht")
        if schreibfehler:
            gruende.append("Schreiben fehlgeschlagen")
        text += ("\nNicht im Merkzettel vermerkt: %d von %d Protokoll-Zeilen (%s)."
                 % (nicht_vermerkt, len(eintraege), ", ".join(gruende)))
    return text


def _protokoll_zeile(orte, budget, art, pfad, **felder):
    """Schreibt eine Protokoll-Zeile und addiert nur die Zeit, die `protokoll_schreiben` selbst
    braucht, auf das gemeinsame Budget. True = vermerkt (auch None), False = gescheitert,
    None = Zeitgrenze vor dem Versuch erreicht."""
    if budget["verbraucht"] >= _PROTOKOLL_S:
        return None
    beginn = time.monotonic()
    try:
        ergebnis = orte.protokoll_schreiben(art, pfad, **felder)
    except BaseException:
        ergebnis = False
    finally:
        budget["verbraucht"] += time.monotonic() - beginn
    return ergebnis is not False


def _fehler_protokoll(werkzeug, basis, session_id, agent_id, exc, budget):
    """Fehler-Zeile, soweit das selbst geht; auch dieser Weg wirft nie. Die gemeinsame Zeitgrenze
    gilt auch fuer Fehler-Zeilen."""
    try:
        import orte
        _protokoll_zeile(
            orte, budget, "fehler", None, werkzeug=werkzeug, sitzung=session_id,
            helfer=agent_id, cwd=basis, regel=None, grund=type(exc).__name__)
    except BaseException:
        pass


def _ausgabe(text):
    """Direktstart: reiner Hinweistext als UTF-8-Bytes mit Zeilenende (kein JSON)."""
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _verarbeite():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    if not isinstance(data, dict):
        return 0
    werkzeug = data.get("tool_name") or ""
    eingabe = data.get("tool_input")
    if not isinstance(eingabe, dict):
        return 0
    basis = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    if not isinstance(basis, str) or not basis.strip():
        basis = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    text = hinweis(werkzeug, eingabe, basis,
                   session_id=data.get("session_id"), agent_id=data.get("agent_id"))
    if text:
        _ausgabe(text)
    return 0


def main():
    try:
        return _verarbeite()
    except BaseException:
        return 0


if __name__ == "__main__":
    sys.exit(main())
