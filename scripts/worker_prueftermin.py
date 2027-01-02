#!/usr/bin/env python3
"""SYS-PRUEFTERMIN-01: ueberfaellige Ziel-Karten lesen, nie Karten veraendern.

Der Starter legt `melden` als Faelle ab. Diese Routine liest nur, einschliesslich
Verlauf fuer die Messgroesse; keine Gemeldet-Marke und kein Kommentarversand.
"""
import argparse
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re

import gate_vorflug as gv
import hygiene_checks as hc
import papier_pfade
import worker_ablage as ablage

# Papier-Ort: None = `wurzeln.papier_basis()` (`KS_PAPIER_ROOT`, sonst Vorgabe), nie neben dieser Datei;
# ein gesetzter Wert (Test-Naht) gilt vor der Kette.
ROOT = None
ARCHIV_VORHABEN = "_archive/vorhaben"  # Vorgabewert, relativ zum Papier-Ort
ROUTINE = "prueftermin"
# 2026-11-29: Spec #3834, fruehester offener Termin (#571).
# Konsequenz: aeltere Termine nur zaehlen, keine alten Faelle zurueckholen.
AB_DATUM = date(2026, 11, 29)
# 7 Tage: Ziel-Karte #3834 / E1; aeltere oder geschlossene Vorlagen zaehlen als Luecke.
VORLAGE_TAGE = 7
# 80 Zeichen: Router-Entscheid #3834 Runde 2; nur der Wert in der Fallzeile
# wird sichtbar gekuerzt, mit Ellipse und Plan-Verweis. Volltext bleibt im Bericht.
FALL_WERT_ZEICHEN = 80


def papier_wurzel():
    """Papier-Ort der Plaene: gesetztes `ROOT` (Test-Naht), sonst `wurzeln.papier_basis()`."""
    if ROOT is not None:
        return Path(ROOT)
    import wurzeln
    import worker_tafel
    auftrag = worker_tafel.auftrag_ort_statt(Path(__file__).resolve().parents[1])
    return Path(wurzeln.papier_basis(workspace_root=str(auftrag)))


def plan_dateien_lesen():
    """Die EINE Lesemenge fuer Lauf und Marker: aktiv + Archiv, papier-relative Pfade."""
    dateien = set()
    wurzel = papier_wurzel()
    for muster in hc.C24_BAUPLAN_GLOBS:
        for p in wurzel.glob(muster):
            rel = p.relative_to(wurzel).as_posix()
            if p.is_file() and not p.name.endswith(".prev.md") and papier_pfade.ist_papier_bauplan(rel):
                dateien.add(rel)
    for p in (wurzel / ARCHIV_VORHABEN).rglob("BAUPLAN_*.md"):
        if p.is_file() and not p.name.endswith(".prev.md"):
            dateien.add(p.relative_to(wurzel).as_posix())
    return sorted(dateien)


def plan_termin_lesen(pfad):
    """Lesbares date oder None; Datei-/Lesefehler bleiben laut. Leser von Check 24."""
    p = Path(pfad)
    text = (p if p.is_absolute() else papier_wurzel() / p).read_text(encoding="utf-8")
    pt = hc.c24_prueftermin(text)
    return None if pt is None else pt["datum"]


def ticket_lesen(text, pfad):
    """Kopfzeile vor dem ersten Abschnitt, sonst Ticket-Ordner; keine Koerper-Treffer."""
    kopf = re.split(r"^##\s", text, maxsplit=1, flags=re.MULTILINE)[0]
    mt = re.search(r"\*\*Ticket:\*\*\s*#(\d+)\b", kopf)
    if mt:
        return int(mt.group(1))
    for teil in reversed(Path(pfad).parts[:-1]):
        mt = re.match(r"(\d+)-", teil)
        if mt:
            return int(mt.group(1))
    return None


def _kurz80(wert):
    """Zelltext fuer die Altplan-Liste: eine Zeile, hoechstens 80 Zeichen, Kuerzung mit Ellipse."""
    kurz = " ".join(str(wert).split())
    return kurz if len(kurz) <= 80 else kurz[:79] + "…"


def _zelle(text, feld):
    """Zellinhalt woertlich, keine Kuerzung; nur ausserhalb Code-Zaeunen."""
    block = hc._c24_ohne_zaun(text)
    mt = re.search(r"^\s*\|\s*\*\*" + re.escape(feld) + r"\*\*\s*\|\s*(.*?)\s*\|\s*$",
                   block, re.MULTILINE)
    return mt.group(1) if mt else "fehlt in der Karte"


def _vorgelegt(jetzt):
    """Offene Tafelzeilen mit letztem Bericht <=7 Tage alt. Keine DB ist kein Lauf."""
    if not Path(ablage.ablage_zustand.pfad("worker.sqlite")).exists():
        return set()
    with ablage._verbindung() as db:
        zeilen = db.execute("""SELECT f.schluessel, l.beendet FROM faelle f
            JOIN laeufe l ON l.id=f.zuletzt_lauf_id
            WHERE f.routine=? AND f.offen=1 AND l.art='bericht'""", (ROUTINE,)).fetchall()
    out = set()
    for z in zeilen:
        ende = datetime.fromisoformat(z["beendet"].replace("Z", "+00:00"))
        if ende.tzinfo is None:
            raise ValueError("Tafel: beendet ohne Zeitzone")
        if timedelta(0) <= jetzt - ende <= timedelta(days=VORLAGE_TAGE):
            out.add(tuple(json.loads(z["schluessel"])))
    return out


def lauf(nur_pruefen=False, *, heute=None, jetzt=None):
    heute = heute or date.today()
    jetzt = jetzt or datetime.now(timezone.utc)
    # Erstes Feld ist die Ziel-Messgroesse, auch im JSON des Starter-Trockenlaufs.
    b = {"messgroesse": None, "routine": ROUTINE, "nur_pruefen": bool(nur_pruefen),
         "melden": [], "uebersprungen": [], "warnungen": [], "eingeschraenkt": [],
         "bericht": [], "alt_liste": [], "kuenftig": 0, "aelter": 0, "alt_unlesbar": 0, "zaehlung": ""}
    try:
        vorgelegt = _vorgelegt(jetzt)
        for rel in plan_dateien_lesen():
            text = (papier_wurzel() / rel).read_text(encoding="utf-8")
            datum = plan_termin_lesen(rel)
            pt = hc.c24_prueftermin(text)
            if pt is None:
                continue
            if datum is None:
                # E4 erlaubt diesen ausdruecklichen Verzicht; keine offene Frist.
                if re.fullmatch(r"kein Termin — Grund:\s*\S.*", pt["roh"]):
                    continue
                # Router-Entscheid Runde 2: Archiv und belegter main-Bestand
                # nicht nachholen; unlesbare Alttermine bleiben bei Check 24.
                nr = next(i for i, z in enumerate(text.splitlines(), 1) if "**Prüftermin**" in z)
                if rel.startswith(ARCHIV_VORHABEN + "/") or gv.ist_altbestand(papier_wurzel() / rel)[0] is True:
                    b["alt_unlesbar"] += 1
                    b["alt_liste"].append(f"{rel}:{nr} — " + _kurz80(pt["roh"]))
                    continue
                grund = f"{rel}: Zeile {nr}: Prüftermin unlesbar: {pt['roh']}"
                b["warnungen"].append({"text": grund})
                # Die Tafel zeigt Einschraenkungen auch neben offenen Faellen;
                # ein reines Berichts-Warnfeld waere im Chef-Kurzblick unsichtbar.
                b["eingeschraenkt"].append({
                    "quelle": "Prüftermin-Leser", "grund": grund,
                    "auswirkung": "Termin nicht datierbar; nicht in Messgröße enthalten; Mensch entscheidet"})
                continue
            if datum < AB_DATUM:
                b["aelter"] += 1
                continue
            if datum >= heute:
                b["kuenftig"] += 1
                continue
            befund = hc.c24_termin_befund(text, heute)
            if befund is None:
                continue
            kennung = f"{rel} · {datum.isoformat()}"
            ziel = hc._c24_ziel_zeilen(text)
            wert = "; ".join(f"Zeile {nr}: {rest.strip()}" for nr, rest in ziel) if ziel else "fehlt"
            detail = {"kennung": kennung, "befund": befund[1], "wert": wert,
                      "messgroesse": _zelle(text, "Woran gemessen (eine Messgröße)"),
                      "ausgangswert": _zelle(text, "Ausgangswert"),
                      "vorlage": "**Ziel-Abnahme:** <ja|teilweise|nein> · nach ✅ "
                                 + str(hc.c24_bewerte(text)["haken"])
                                 + " · Beleg: <Messgröße = Wert; bei teilweise/nein Hans-Entscheid ergänzen>"}
            # Der Vollbericht gehoert nicht in die bei jeder Wache wiederholte Fallzeile.
            kurz = " ".join(wert.split())
            if len(kurz) > FALL_WERT_ZEICHEN:
                hinweis = "… (Volltext im Plan)"
                kurz = kurz[:FALL_WERT_ZEICHEN - len(hinweis)] + hinweis
            fall = {"kennung": kennung, "ticket": ticket_lesen(text, rel),
                    "termin": datum.isoformat(), "wert": kurz}
            if fall["ticket"] is None:
                fall["warnung"] = "keine Ticket-Zuordnung"
                b["warnungen"].append({"text": f"{rel}: Warnung: keine Ticket-Zuordnung"})
            b["melden"].append(fall)
            b["bericht"].append(detail)
        b["messgroesse"] = sum((f["kennung"], "", "") not in vorgelegt for f in b["melden"])
        b["zaehlung"] = (f"{len(b['melden'])} überfällige, nicht abgelesene Termine; "
                         f"{b['kuenftig']} Termine kommen noch; {b['aelter']} vor Fenster {AB_DATUM}; "
                         f"{b['alt_unlesbar']} Altpläne mit unlesbarem Prüftermin (nicht gemeldet, Check 24)")
        # Unter der Zaehlzeile: Datei und Zeile jedes unlesbaren Altplans; die Tafel zeigt nur die Zaehlzeile.
        b["zaehlung"] = "\n".join([b["zaehlung"], *b["alt_liste"]])
    except Exception as exc:  # Lauf-Grenze: Leser-Ausfall laut, NIE ein Teilbericht oder falsche Null.
        b["messgroesse"], b["melden"], b["warnungen"], b["bericht"] = None, [], [], []
        b["kuenftig"], b["aelter"], b["alt_unlesbar"], b["zaehlung"] = 0, 0, 0, "nicht vollständig lesbar"
        b["alt_liste"] = []
        b["eingeschraenkt"] = [{"quelle": "Prüftermin-Leser/Tafel", "grund": f"{type(exc).__name__}: {exc}",
                                 "auswirkung": "kein Teilbericht; Messgröße nicht messbar"}]
    return b


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--nur-pruefen", action="store_true")
    ap.add_argument("--stand", help="Starter-Vertrag; Meldelogik liest stets alle Karten neu")
    args = ap.parse_args(argv)
    print(json.dumps(lauf(args.nur_pruefen), ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
