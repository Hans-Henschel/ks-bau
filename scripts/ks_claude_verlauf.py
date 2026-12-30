"""Claude-Verlauf-Umzug (W-KSBAU-8, Etappe 8.8, Ticket #3608).

Laien-Ebene: Claude merkt sich den Gespraechs-Verlauf je Arbeitsordner in einem Ordner, dessen
Name aus dem Pfad des Arbeitsordners gebildet ist. Zieht das System an einen anderen Ort, haengt
der Verlauf am alten Namen und waere nach dem Umzug "weg" (`claude --continue` findet nichts).
Dieses Skript legt die Verlaeufe unter dem NEUEN Namen als KOPIE an; der alte Verlauf bleibt
unveraendert liegen (nichts wird verschoben oder geloescht).

Technik: Name = Arbeits-Pfad, jedes Zeichen ausser A-Z, a-z, 0-9 wird `-` (Messung 8.0 (e),
Ticket-Kommentar #3608; Bestand heute 730 Ordner). `pruefen` zeigt die Liste alt -> neu und die
Zahl (nur lesend); `kopieren` kopiert je Ordner `<alt>` nach `<neu>` im selben Projekte-Ordner
(`shutil.copytree`, ueber einen Zwischen-Ordner `<neu>.ks-kopie-tmp` und Umbenennen, damit nie ein
halber Ordner unter dem echten Namen liegt). Ein vorhandenes Ziel wird NIE ueberschrieben
(laut gemeldet, Exit 1). Geschrieben wird nur direkt unter `--projekte`. Projekte-Ordner:
`ks_paths.claude_projects_dir()` (KS_CLAUDE_PROJECTS_DIR > `$CLAUDE_CONFIG_DIR/projects` >
`~/.claude/projects`). `kopieren` am echten Projekte-Ordner nur mit `--ja-echt` (echter Umzug:
#3517). Grenze: Die Namens-Kodierung ist verlustbehaftet (`_`, `.`, `:` und `\\` werden alle `-`);
der Ort-Praefix wird daher am Namensanfang mit Wort-Grenze (`-` oder Ende) gesucht, der Rest des
Namens bleibt unveraendert. Der Inhalt der Verlaeufe (alte Pfade in den Sitzungs-Dateien) bleibt
unveraendert; Claude findet sie ueber den Ordnernamen.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys

try:
    from scripts import ks_paths
except ImportError:  # Aufruf als `python scripts/ks_claude_verlauf.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from scripts import ks_paths

_NICHT_ALNUM = re.compile(r"[^A-Za-z0-9]")
ZWISCHEN_ENDUNG = ".ks-kopie-tmp"


class VerlaufFehler(RuntimeError):
    """Laut benannter Abbruch."""


def kodiere(pfad: str) -> str:
    """Ordnername, den Claude aus einem Arbeits-Pfad bildet (Messung 8.0 (e))."""
    return _NICHT_ALNUM.sub("-", pfad.strip())


def neuer_name(name: str, alt_kodiert: str, neu_kodiert: str):
    """Neuer Ordnername oder None, wenn `name` nicht unter dem alten Ort liegt. Windows-Ordnernamen
    sind gross/klein-gleich: der Praefix wird so verglichen, der Rest bleibt unveraendert."""
    if not alt_kodiert:
        return None
    n, a = name.lower(), alt_kodiert.lower()
    if n == a or n.startswith(a + "-"):
        return neu_kodiert + name[len(alt_kodiert):]
    return None


def projekte_vorgabe() -> str:
    return os.path.normpath(ks_paths.claude_projects_dir())


def ist_echt(projekte: str) -> bool:
    """Der Ordner, den Claude heute benutzt (gleiche Aufloesung wie die Vorgabe)."""
    a = os.path.normcase(os.path.realpath(projekte))
    b = os.path.normcase(os.path.realpath(projekte_vorgabe()))
    return a == b


def plan(projekte: str, alt_ort: str, neu_ort: str, *, genau: bool = False) -> list:
    """[{alt, neu, ziel_vorhanden}] je betroffenem Ordner; nur lesend. `genau`: nur der Ordner
    genau dieses Arbeits-Pfads (Grundkopie: ihr Name ist Anfang der Namen von `.worktrees`/`.fremd`)."""
    if not os.path.isdir(projekte):
        raise VerlaufFehler("Projekte-Ordner nicht vorhanden: %s" % projekte)
    alt_k, neu_k = kodiere(alt_ort), kodiere(neu_ort)
    if not alt_k or not neu_k:
        raise VerlaufFehler("--alt-ort und --neu-ort duerfen nicht leer sein")
    if alt_k.lower() == neu_k.lower():
        raise VerlaufFehler("alter und neuer Ort ergeben denselben Ordnernamen (%s): nichts zu tun" % alt_k)
    if not genau and neu_k.lower().startswith(alt_k.lower() + "-"):
        # Konsequenz: die Kopien trugen selbst den alten Praefix und wuerden bei jedem Lauf erneut erfasst.
        raise VerlaufFehler("neuer Ort liegt im alten Ort (%s in %s): Namen waeren nicht eindeutig, abgebrochen" % (neu_k, alt_k))
    erg = []
    vorhanden = {n.lower() for n in os.listdir(projekte)}
    for name in sorted(os.listdir(projekte)):
        if not os.path.isdir(os.path.join(projekte, name)) or name.endswith(ZWISCHEN_ENDUNG):
            continue
        neu = neuer_name(name, alt_k, neu_k)
        if neu is None or (genau and name.lower() != alt_k.lower()):
            continue
        erg.append({"alt": name, "neu": neu, "ziel_vorhanden": neu.lower() in vorhanden})
    return erg


def _groesse(ordner: str) -> tuple:
    n = b = 0
    for wurzel, _d, dateien in os.walk(ordner):
        for d in dateien:
            n += 1
            try:
                b += os.path.getsize(os.path.join(wurzel, d))
            except OSError:
                pass
    return n, b


def _direkt_unter(projekte: str, name: str) -> str:
    """Zielpfad; verweigert alles, was nicht direkt unter `projekte` liegt."""
    ziel = os.path.join(projekte, name)
    if os.path.basename(name) != name or name in ("", ".", ".."):
        raise VerlaufFehler("Ordnername ausserhalb des Projekte-Ordners verweigert: %r" % name)
    if os.path.dirname(os.path.realpath(ziel)) != os.path.realpath(projekte):
        raise VerlaufFehler("Ziel liegt nicht direkt unter dem Projekte-Ordner: %s" % ziel)
    return ziel


def kopiere(projekte: str, eintraege: list) -> list:
    """Kopiert je Eintrag alt -> neu; Rueckgabe [{alt, neu, status, dateien, bytes}]. Quelle bleibt unveraendert."""
    erg = []
    for e in eintraege:
        quelle = os.path.join(projekte, e["alt"])
        ziel = _direkt_unter(projekte, e["neu"])
        zwischen = _direkt_unter(projekte, e["neu"] + ZWISCHEN_ENDUNG)
        if os.path.lexists(ziel):
            erg.append(dict(e, status="Ziel vorhanden, NICHT ueberschrieben", dateien=None, bytes=None))
            continue
        if os.path.lexists(zwischen):
            erg.append(dict(e, status="Rest einer frueheren Kopie (%s) liegt da, NICHT angefasst: von Hand pruefen"
                            % os.path.basename(zwischen), dateien=None, bytes=None))
            continue
        try:
            shutil.copytree(quelle, zwischen)
            if _groesse(quelle) != _groesse(zwischen):
                raise OSError("Kopie weicht in Dateizahl/Bytes von der Quelle ab")
            os.rename(zwischen, ziel)
        except OSError as exc:
            erg.append(dict(e, status="FEHLER beim Kopieren (%s); Zwischen-Ordner %s bleibt zur Pruefung liegen"
                            % (exc, os.path.basename(zwischen)), dateien=None, bytes=None))
            continue
        n, b = _groesse(ziel)
        erg.append(dict(e, status="kopiert", dateien=n, bytes=b))
    return erg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("modus", choices=("pruefen", "kopieren"))
    ap.add_argument("--alt-ort", required=True, help="alter Ort (Elternordner des Hauptordners)")
    ap.add_argument("--neu-ort", required=True, help="neuer Ort")
    ap.add_argument("--projekte", default=None,
                    help="Claude-Projekte-Ordner; Vorgabe: KS_CLAUDE_PROJECTS_DIR, sonst $CLAUDE_CONFIG_DIR/projects, sonst ~/.claude/projects")
    ap.add_argument("--genau", action="store_true",
                    help="nur der Verlauf genau dieses Ordners, ohne Ordner mit gleichem Namens-Anfang")
    ap.add_argument("--ja-echt", action="store_true", help="kopieren auch am echten Projekte-Ordner (echter Umzug: #3517)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        projekte = os.path.normpath(a.projekte) if a.projekte else projekte_vorgabe()
        if a.modus == "kopieren" and ist_echt(projekte) and not a.ja_echt:
            raise VerlaufFehler("kopieren am echten Projekte-Ordner nur mit --ja-echt (echter Umzug: #3517): %s" % projekte)
        eintraege = plan(projekte, a.alt_ort, a.neu_ort, genau=a.genau)
        ergebnis = {"modus": a.modus, "projekte": projekte, "zahl": len(eintraege),
                    "ziel_schon_vorhanden": sum(1 for e in eintraege if e["ziel_vorhanden"]), "eintraege": eintraege}
        code = 0
        if a.modus == "kopieren":
            ergebnis["ergebnis"] = kopiere(projekte, eintraege)
            ergebnis["kopiert"] = sum(1 for r in ergebnis["ergebnis"] if r["status"] == "kopiert")
            code = 0 if ergebnis["kopiert"] == len(eintraege) else 1
    except (VerlaufFehler, OSError) as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(ergebnis, ensure_ascii=True, indent=1))
    else:
        print("Claude-Verlauf Modus=%s Projekte=%s" % (a.modus, projekte))
        for r in ergebnis.get("ergebnis", eintraege):
            print("  %s -> %s  %s" % (r["alt"], r["neu"], r.get("status", "Ziel vorhanden" if r.get("ziel_vorhanden") else "")))
        print("Ordner betroffen: %d (Ziel schon vorhanden: %d)" % (ergebnis["zahl"], ergebnis["ziel_schon_vorhanden"]))
        if a.modus == "kopieren":
            print("kopiert: %d von %d" % (ergebnis["kopiert"], ergebnis["zahl"]))
    return code


if __name__ == "__main__":
    sys.exit(main())
