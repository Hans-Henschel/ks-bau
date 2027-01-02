"""Lokales Prüf-Runden-Buch (W-HAERTE-B); keine Spuren-/Netz-Abhängigkeit.

WG-2/8: keine Uhr-Grenze, Rotation oder Parallel-Sperre. Getrennte Dateien
verhindern Schreibkonflikte, nicht gleichzeitiges Zulassen neuer Fassungen.
"""
from contextlib import redirect_stdout
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import sys
import tempfile
import time

# Direkte Skript-Aufrufe haben nur scripts/ im Suchpfad; utils liegt in der Wurzel.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils import atomic_write_json, is_backup_sibling
from pruef_stufe import PRUEFER_ZAHL

# WG-1, Regel 9 (regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_dreizehn_regeln_2026-11-15_ticket-1978.md):
# Erstprüfung + zwei Überarbeitungen werden gezählt; K1 (#1981): jede weitere
# neue geprüfte Fassung löst nur noch eine laute Warnung aus (`warntext`), keine Sperre mehr.
FREIE_RUNDEN = 3
ARTEN = ("plan", "kontra", "treue")  # Audit/Smoke bleiben außerhalb der Warnung.
MESS_ARTEN = ARTEN + ("audit",)
MESS_ERKLAERUNG = (
    "Runden (Ziel-Karte) = Überarbeitungsrunden einer Prüf-Kette; "
    "Läufe (Buch) = jeder einzelne Prüfaufruf. "
    "Die Messgröße Z5 zählt Prüfläufe Plan-Gegencheck + Audit.")


def git_orte(start=None):
    """WG-6: .git/commondir lesen; explizite Projektwurzel ohne Elternsuche."""
    cwd = Path.cwd().resolve() if start is None else Path(start).resolve()
    for repo in ((cwd, *cwd.parents) if start is None else (cwd,)):
        marker = repo / ".git"
        if marker.is_dir():
            gitdir = marker
        elif marker.is_file():
            inhalt = marker.read_text(encoding="utf-8").strip()
            if not inhalt.startswith("gitdir: ") or not inhalt[8:].strip():
                raise ValueError("Ungültige .git-Datei: %s" % marker)
            gitdir = (repo / inhalt[8:].strip()).resolve()
        else:
            continue
        common = gitdir / "commondir"
        if common.is_file():
            ziel = common.read_text(encoding="utf-8").strip()
            if not ziel:
                raise ValueError("Leeres commondir: %s" % common)
            gitdir = (gitdir / ziel).resolve()
        if not gitdir.is_dir():
            raise FileNotFoundError("Git-Verzeichnis fehlt: %s" % gitdir)
        return repo, gitdir / "ks_pruef_runden"
    raise FileNotFoundError("Kein .git-Verzeichnis oberhalb von %s" % cwd)


def normalisiere(pfad, repo):
    p = Path(pfad).resolve()
    wurzel = Path(repo).resolve()
    # Graph-Audits reichen Temp-Kopien von C: an das Repo auf G: weiter
    # (graph_prototype_w_graph2.py:2184). Laufwerksuebergreifend existiert
    # kein relativer Pfad; dort bleibt die eindeutige absolute Identitaet.
    if p.drive.casefold() != wurzel.drive.casefold():
        return p.as_posix()
    return Path(os.path.relpath(p, wurzel)).as_posix()


def kette_bilden(art, pfade, repo):
    return {"art": art, "papiere": sorted({normalisiere(p, repo) for p in pfade})}


def fassungs_hash(pfade, repo):
    """WG-5: CRLF/LF gleich; ausschließlich Prüf-Tabellenzeilen ausnehmen.

    Messung: eine angehängte Prüf-Zeile verändert sha256 des Rohtexts, nicht
    diesen Hash (Unit-Test). Fachinhalt und Tabellenkopf bleiben im Hash.
    """
    daten = []
    # Wert: genau 5 Zellen; Lauf beginnt mit Zeit-ID, 12-stelliger Hex-ID
    # (auch in Backticks), Lauf <n>, Graph oder `kontra.py treue` gegen.
    # Quelle: Messung bauplaene/ (Audit R3): HAERTE, DECISION-LAYER W-RG-5,
    # GRAPH-PFLEGE FGH, HELFER-FREIGABE, PAPERCLIP-AQ W6REST.
    # Konsequenz: Prüf-Nachträge ändern die Fassung nicht; fachliche Zeilen
    # und Platzhalter ohne Lauf-Beleg (steht aus/entfällt) bleiben im Hash.
    pruefzeile = re.compile(
        r"\s*\|\s*(?:Plan-Gegencheck|Kontra|Treue|Audit)(?:\s*\([^|()]*\))?\s*"
        r"\|\s*(?:`?\d{8}T\d{6}\b|`?[0-9a-f]{12}\b|Lauf\s+\d+\b|Graph\b|"
        r"`kontra\.py treue`\s+gegen\b)[^|]*\|[^|]*\|[^|]*\|[^|]*\|\s*")
    for p in sorted({Path(p).resolve() for p in pfade}):
        text = p.read_text(encoding="utf-8")
        text = "\n".join(z for z in text.splitlines()
                         if not pruefzeile.fullmatch(z))
        daten.append([normalisiere(p, repo), text])
    return hashlib.sha256(json.dumps(daten, ensure_ascii=False).encode("utf-8")).hexdigest()


def _wertbar(lauf):
    return bool(lauf["ende"] and lauf["exit"] != 3 and lauf["plaetze"])


def stand(laeufe, kette, plan_doc, stufe=None, ticket=None):
    """Gezählte und markierte Fassungen; mit Ticket nur dessen eigene Läufe.

    Ticketlose Alt-Einträge zählen nur im Hand-Lauf ohne Ticket. Der Filter
    greift auch vor dem GO-Reset, nicht erst vor der Rundenzählung.
    """
    if kette["art"] not in ARTEN:
        return {"hashes": set(), "laeufe": [], "markiert": set()}
    laeufe = [l for l in laeufe if l["kette"]["art"] in ARTEN
              and (ticket is None or l.get("ticket") == ticket)]
    reset_kette = (kette if kette["art"] == "plan" else
                   {"art": "plan", "papiere": [plan_doc]})
    sortiert = sorted(laeufe, key=lambda l: (l["start"], l["pruefung_id"]))
    gruppen = {}
    for l in sortiert:
        if l["kette"] != reset_kette or not _wertbar(l):
            continue
        g = gruppen.setdefault(l["hash"], {"plaetze": set(), "alle_go": True, "ende": ""})
        # Zwei verschiedene Slots, nicht zwei Modelle desselben Slots.
        g["plaetze"].update(p["slot"] for p in l["plaetze"])
        g["alle_go"] = g["alle_go"] and l["alle_go"]
        g["ende"] = max(g["ende"], l["ende"])
    # WG-5/PG-3: erst ALLE Versuche derselben Fassung zusammenführen.
    # Ein späteres NO-GO widerruft auch eine zuvor mögliche Freigabe.
    erwartete_plaetze = PRUEFER_ZAHL[stufe or "schwer"] if kette["art"] == "plan" else 2
    reset = max((g["ende"] for g in gruppen.values()
                 if len(g["plaetze"]) >= erwartete_plaetze and g["alle_go"]), default="")
    aktuell = [l for l in sortiert if l["kette"] == kette and l["start"] > reset]
    gezaehlt = [l for l in aktuell if _wertbar(l)]
    return {"hashes": {l["hash"] for l in gezaehlt}, "laeufe": gezaehlt,
            "markiert": {l["hash"] for l in aktuell if l["hans_go"].strip()}}


def darf_laufen(zustand, hashwert, hans_go):
    return (len(zustand["hashes"]) < FREIE_RUNDEN or bool(hans_go.strip())
            or hashwert in zustand["hashes"] or hashwert in zustand["markiert"])


def ausfall(exc):
    # WG-7/E-3: einzige Rückfallebene ist die lokale Dateisystem-/Git-Grenze.
    sys.stderr.write("[PRUEFRUNDE] ⚠ Zählung nicht möglich (%s) — Lauf läuft, Runde unbekannt\n" % exc)


def _lauf_lesen(pfad):
    """B1-Dateigrenze: ungültige JSON-Feldtypen sind ein Buch-Ausfall.

    Kein Überspringen einzelner Dateien: sonst könnte eine unvollständige
    Historie fälschlich sperren oder freigeben. Der Aufrufer meldet ValueError
    laut und lässt den Prüflauf mit unbekannter Runde weiterlaufen (WG-7).
    """
    lauf = json.loads(pfad.read_text(encoding="utf-8"))

    def typ(wert, erwartet, feld):
        if type(wert) is not erwartet:
            raise ValueError("Buchdatei %s: %s muss %s sein" %
                             (pfad, feld, erwartet.__name__))

    typ(lauf, dict, "Lauf")
    try:
        for feld in ("pruefung_id", "art", "hash", "plan_doc", "start", "ende", "hans_go"):
            typ(lauf[feld], str, feld)
        typ(lauf["kette"], dict, "kette")
        typ(lauf["kette"]["art"], str, "kette.art")
        typ(lauf["kette"]["papiere"], list, "kette.papiere")
        for papier in lauf["kette"]["papiere"]:
            typ(papier, str, "kette.papiere[]")
        typ(lauf["alle_go"], bool, "alle_go")
        if lauf["exit"] is not None:
            typ(lauf["exit"], int, "exit")
        typ(lauf["plaetze"], list, "plaetze")
        for platz in lauf["plaetze"]:
            typ(platz, dict, "plaetze[]")
            typ(platz["slot"], str, "plaetze[].slot")
            typ(platz["model"], str, "plaetze[].model")
        # W4: ausdrücklich optionale Schema-Erweiterung, auch für alte Dateien.
        for feld in ("ticket", "stufe", "klassen"):
            lauf.setdefault(feld, None)
        for feld in ("ticket", "stufe"):
            if lauf[feld] is not None:
                typ(lauf[feld], str, feld)
        if lauf["ticket"] is not None and not re.fullmatch(r"ticket-[0-9]+", lauf["ticket"]):
            raise ValueError("Buchdatei %s: ungültiges ticket" % pfad)
        if lauf["klassen"] is not None:
            typ(lauf["klassen"], dict, "klassen")
            for klasse in ("EINWAND", "HINWEIS"):
                typ(lauf["klassen"][klasse], int, "klassen." + klasse)
                if lauf["klassen"][klasse] < 0:
                    raise ValueError("Buchdatei %s: negative Klassen-Zahl" % pfad)
    except KeyError as exc:
        raise ValueError("Buchdatei %s: Pflichtfeld fehlt: %s" % (pfad, exc)) from exc
    return lauf


# W13: W12-Muster _atomar() in scripts/startkoordination.py; Bestandswerte
# (BAUCH, keine gemessene Buch-Sperrdauer). Pause hoechstens bis zur Restfrist;
# nach 10 s kein neuer Ersetzversuch, Originalfehler zum bestehenden Ausfallpfad.
_ERSETZ_PAUSE_S = 0.02
_ERSETZ_KAPPE_S = 10.0


class Buch:
    def __init__(self, art, pfade, plan_doc, pruefung_id, hans_go, *, orte=None, uhr=None,
                 fassungs_papiere=None, ticket=None, stufe=None):
        if ticket is not None and (not isinstance(ticket, str) or
                                   not re.fullmatch(r"ticket-[0-9]+", ticket)):
            raise ValueError("ticket muss ticket-<nr> oder None sein")
        self.repo, self.ordner = git_orte() if orte is None else orte
        self.uhr = uhr if uhr is not None else lambda: datetime.now(timezone.utc).isoformat()
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.laeufe = [_lauf_lesen(p)
                       for p in self.ordner.glob("*.json") if not is_backup_sibling(p)]
        self.kette = kette_bilden(art, pfade, self.repo)
        self.hash = fassungs_hash(pfade if fassungs_papiere is None else fassungs_papiere,
                                 self.repo)
        self.plan_doc = normalisiere(plan_doc, self.repo)
        self.zustand = stand(self.laeufe, self.kette, self.plan_doc,
                              stufe if art == "plan" else None, ticket=ticket)
        self.eintrag = {"pruefung_id": pruefung_id, "kette": self.kette,
                        "art": art, "hash": self.hash, "plan_doc": self.plan_doc,
                        "start": self.uhr(), "ende": "", "plaetze": [],
                        "alle_go": False, "exit": None, "hans_go": hans_go,
                        "ticket": ticket, "stufe": stufe, "klassen": None}
        self.pfad = self.ordner / (pruefung_id + ".json")

    def erlaubt(self):
        if self.eintrag["art"] == "audit":
            return True
        return darf_laufen(self.zustand, self.hash, self.eintrag["hans_go"])

    def schreibbarkeit_pruefen(self):
        # WG-7 / WORKFLOW_BUILD §2.3 Punkt 6: eine echte Schreibprobe im
        # Buch-Ordner vor jeder Sperr-Entscheidung; scheitert sie, ist die
        # Sperre aus. Keine zusätzliche Lauf-Datei bei einer Weigerung.
        with tempfile.TemporaryFile(dir=self.ordner) as probe:
            probe.write(b"PRUEFRUNDE\n")
            probe.flush()

    def sperrtext(self):
        liste = "; ".join("%s (%s, Urteile: %s)" %
                          (l["pruefung_id"], l["start"], l["plaetze"])
                          for l in self.zustand["laeufe"])
        return "[PRUEFRUNDE] ⛔ dritte Überarbeitungs-Runde ohne Hans-Go — gezählte Läufe: " + liste

    def warntext(self):
        # K1 (#1981): statt Sperre eine laute Warnung; Gewicht (Halt 5) entscheidet, nicht die Rundenzahl.
        liste = "; ".join("%s (%s, Urteile: %s)" %
                          (l["pruefung_id"], l["start"], l["plaetze"])
                          for l in self.zustand["laeufe"])
        return ("[PRUEFRUNDE] ⚠ weitere Überarbeitungs-Runde (Fassung %s): die Rundenzahl hält keinen Lauf an; "
                "ein gebundener Einwand geht nur bei Ziel-Änderung oder Nicht-Rückholbarem an Hans (Halt 5), jeder "
                "andere wird korrigiert oder mit belegter Gegenposition in die Bilanz ausgewiesen — gezählte Läufe: %s"
                % (self.runde, liste))

    @property
    def runde(self):
        if self.eintrag["art"] == "audit":
            return "nicht angewandt"
        return str(len(self.zustand["hashes"]) + (self.hash not in self.zustand["hashes"]))

    def schreiben(self):
        import time

        # B1/WG-2: genau eine JSON-Datei je Lauf, keine Snapshot-Rotation.
        # Über einen nicht als Buch lesbaren Übergabepfad schreiben: der Helper
        # legt sonst beim Beenden eine zweite *.prev.json für denselben Lauf an.
        # Auch alte Snapshot-Geschwister werden oben nicht als Läufe gelesen.
        uebergabe = self.pfad.with_suffix(".writing")
        # atomic_write_json meldet auf stdout; gegencheck.stdout bleibt JSON.
        with redirect_stdout(sys.stderr):
            atomic_write_json(uebergabe, self.eintrag, label="PRUEFRUNDE")
        beginn = time.monotonic()
        versuch = 0
        while True:
            versuch += 1
            try:
                os.replace(uebergabe, self.pfad)
                break
            except PermissionError as exc:
                dauer = time.monotonic() - beginn
                print(f"[PRUEFRUNDE] Ersetzen {self.pfad}: Konflikt (Versuch {versuch}, "
                      f"{exc}), {dauer:.2f} s.", file=sys.stderr)
                rest = _ERSETZ_KAPPE_S - dauer
                if rest > 0:
                    time.sleep(min(_ERSETZ_PAUSE_S, rest))
                dauer = time.monotonic() - beginn
                if dauer >= _ERSETZ_KAPPE_S:
                    print(f"[PRUEFRUNDE] Ersetzen {self.pfad}: Kappe {_ERSETZ_KAPPE_S} s erreicht "
                          f"(Versuch {versuch}, {exc}), {dauer:.2f} s -- gebe auf.",
                          file=sys.stderr)
                    raise
        if versuch > 1:
            print(f"[PRUEFRUNDE] Ersetzen {self.pfad}: gelang nach {versuch} Versuchen, "
                  f"{time.monotonic() - beginn:.2f} s.", file=sys.stderr)

    def beenden(self, code, findings):
        # Die wörtlichen Zeilen-Marken aus gegencheck.PROMPT_AUDIT_EINWAND_BLOCK.
        # raw_output ist in älteren Bibliotheks-Aufrufern optional. Keine Marke
        # bedeutet unbekannt, nicht ein behauptetes fundfreies Ergebnis.
        # gegencheck._judge kennzeichnet abgeschnittene Antworten ausdrücklich.
        # Schon ein gekürzter Prüfertext macht die Gesamtzählung unbekannt;
        # die erhaltenen Marken wären nur eine nicht ausgewiesene Untergrenze.
        gekuerzt = any(f.get("raw_output_truncated", False) for f in findings)
        marken = [m for f in findings for m in re.findall(
            r"(?m)^\s*(?:[-*+]\s+|\d+[.)]\s+)?[*_`]*(EINWAND|HINWEIS)[*_`]*:",
            f.get("raw_output", ""))]
        wertbar = [(i, f) for i, f in enumerate(findings)
                   if f["adapter_exit"] == 0 and f["returncode"] == 0
                    and f["verdict"] in ("GO", "NO-GO")]
        # Ausfall/ungueltiges Urteil eines Pruefers macht erhaltene Marken
        # ebenfalls zur Untergrenze, nicht zu einer bekannten Gesamtzahl.
        self.eintrag["klassen"] = ({k: marken.count(k) for k in ("EINWAND", "HINWEIS")}
                                   if marken and not gekuerzt
                                   and len(wertbar) == len(findings) else None)
        self.eintrag.update(ende=self.uhr(), exit=code,
                            plaetze=[{"slot": str(i), "model": f["model"]} for i, f in wertbar],
                            alle_go=bool(wertbar) and all(
                                f["verdict"] == "GO" or (f.get("bindend") is False
                                                        and bool(f.get("unter_schwelle")))
                                for _, f in wertbar))
        self.schreiben()


def _test_eintrag(lauf):
    # Beide Pfadtrenner: das gemeinsame Buch kann Windows-/POSIX-Pfade tragen.
    return any(p.startswith("pytest-of-") for p in re.split(r"[/\\]", lauf["plan_doc"]))


# W13 E8a-1: BAUCH-Werte aus dem Bauplan: 30 s Quellenfrist minus
# Reserve = 20 s Lesen; alle 5 s Fortschritt sichern. Kein Teilstand als Zahl.
RUNDEN_LESEZEIT_S = 20
RUNDEN_SICHERN_S = 5
RUNDEN_SPEICHER_FORM = 1  # Eigenes, abgeleitetes Kompaktformat W13 E8a.
_RUNDEN_FELDER = ('pruefung_id', 'ticket', 'plan_doc', 'art', 'hash', 'start',
                  'ende', 'exit', 'plaetze', 'alle_go', 'stufe')


class BuchWirdEingelesen(Exception):
    def __init__(self, gelesen, gesamt):
        super().__init__(f'Buch wird eingelesen: {gelesen} von {gesamt}')


def _runden_speicher_lesen(pfad):
    """Nur abgeleitete Daten duerfen bei unlesbarer/fremder Form wegfallen."""
    try:
        roh = json.loads(pfad.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return {}, True
    if (type(roh) is not dict or type(roh.get('form')) is not int
            or roh['form'] != RUNDEN_SPEICHER_FORM or type(roh.get('dateien')) is not dict):
        return {}, True
    for name, e in roh['dateien'].items():
        if (type(e) is not list or len(e) != 4
                or type(e[0]) is not int or type(e[1]) is not int
                or type(e[2]) is not str):
            return {}, True
        lauf = e[3]
        if lauf is None:
            continue
        if type(lauf) is not dict or set(lauf) != set(_RUNDEN_FELDER):
            return {}, True
        if (any(type(lauf[f]) is not str for f in
                ('pruefung_id', 'ticket', 'plan_doc', 'art', 'hash', 'start', 'ende'))
                or lauf['start'] != e[2] or lauf['art'] != 'plan'
                or not re.fullmatch(r'ticket-[0-9]+', lauf['ticket'])
                or type(lauf['alle_go']) is not bool
                or (lauf['exit'] is not None and type(lauf['exit']) is not int)
                or (lauf['stufe'] is not None and type(lauf['stufe']) is not str)
                or type(lauf['plaetze']) is not list
                or any(type(p) is not dict or set(p) != {'slot'} or type(p['slot']) is not str
                       for p in lauf['plaetze'])):
            return {}, True
    return roh['dateien'], False


def _runden_speicher_schreiben(pfad, dateien):
    # Eigene Zwischendatei je Schreiber, kein Schloss: spaete Speicher koennen
    # mehrere Takte kosten, aber jede Zahl verlangt erneut den ganzen Abgleich.
    zwischen = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=pfad.parent,
                                         prefix=pfad.stem + '-', suffix='.writing',
                                         delete=False) as strom:
            zwischen = Path(strom.name)
            json.dump({'form': RUNDEN_SPEICHER_FORM, 'dateien': dateien}, strom,
                      ensure_ascii=True, separators=(',', ':'))
        os.replace(zwischen, pfad)
        return True
    except OSError as exc:
        print(f'[PRUEFRUNDE] Runden-Speicher nicht geschrieben: {exc}', file=sys.stderr)
        return False
    finally:
        if zwischen is not None and zwischen.exists():
            try:
                zwischen.unlink()
            except OSError as exc:
                print(f'[PRUEFRUNDE] Runden-Zwischendatei nicht entfernt: {exc}', file=sys.stderr)


def _runden_verdichtet(ordner, lesezeit_s=None):
    beginn = time.monotonic()
    lesezeit_s = RUNDEN_LESEZEIT_S if lesezeit_s is None else min(RUNDEN_LESEZEIT_S, lesezeit_s)
    zuletzt = beginn
    pfad = ordner.with_name('ks_pruef_runden_verdichtet.json')
    dateien, geaendert = _runden_speicher_lesen(pfad)
    bestand = [p for p in ordner.glob('*.json') if not is_backup_sibling(p)]
    namen = {p.name for p in bestand}
    entfernt = set(dateien) - namen
    for name in entfernt:
        del dateien[name]
    geaendert = geaendert or bool(entfernt)
    try:
        for zahl, p in enumerate(bestand):
            # Auch der Abgleich unveraenderter Eintraege verbraucht Lesezeit.
            if time.monotonic() - beginn >= lesezeit_s:
                raise BuchWirdEingelesen(zahl, len(bestand))
            # Vor Oeffnen: ein os.replace danach bleibt im Folgeaufruf sichtbar.
            stat = p.stat()
            merkmal = [stat.st_size, stat.st_mtime_ns]
            if p.name not in dateien or dateien[p.name][:2] != merkmal:
                if time.monotonic() - beginn >= lesezeit_s:
                    raise BuchWirdEingelesen(zahl, len(bestand))
                # Ein ungueltiger/geaenderter Eintrag darf nicht im Speicher bleiben.
                dateien.pop(p.name, None)
                geaendert = True
                lauf = _lauf_lesen(p)  # Buch-Fehler bleiben laut, auch FileNotFoundError.
                plan = None
                if lauf['art'] == 'plan' and lauf['ticket'] is not None and not _test_eintrag(lauf):
                    plan = {f: lauf[f] for f in _RUNDEN_FELDER}
                    plan['plaetze'] = [{'slot': s['slot']} for s in lauf['plaetze']]
                dateien[p.name] = [*merkmal, lauf['start'], plan]
            if geaendert and time.monotonic() - zuletzt >= RUNDEN_SICHERN_S:
                geaendert = not _runden_speicher_schreiben(pfad, dateien)
                zuletzt = time.monotonic()
    finally:
        if geaendert:
            _runden_speicher_schreiben(pfad, dateien)
    return dateien


def runden_je_plan(*, lesezeit_s=None, projekte=None):
    """W10 H2: lesend Fassungen je Freigabekette, keine Audit-Ersatzzahl.

    Platz-/GO-Regel wie stand(); wiederholte Läufe derselben Fassung werden
    vor dem Urteil vereinigt. Fehlendes Buch ist keine gemessene Null.
    """
    if projekte is None:
        _, ordner = git_orte()
        ordner_liste = [ordner]
    else:
        ordner_liste = []
        for root in projekte:
            if not (Path(root) / '.git').exists():
                continue  # Projekt noch nicht eingerichtet: anderes Buch zaehlt.
            _, ordner = git_orte(root)
            if ordner.is_dir() and ordner not in ordner_liste:
                ordner_liste.append(ordner)
    if not ordner_liste or not all(p.is_dir() for p in ordner_liste):
        raise FileNotFoundError('Prüf-Runden-Buch fehlt')
    start = time.monotonic()
    ergebnisse = []
    for ordner in ordner_liste:
        # Dasselbe Gesamtbudget fuer alle Buecher, kein zweiter voller Zeitdeckel.
        rest = None if lesezeit_s is None else max(0, lesezeit_s - (time.monotonic() - start))
        dateien = _runden_verdichtet(ordner, lesezeit_s=rest)
        echt = [e[3] for e in dateien.values() if e[3] is not None]
        # Gleichnamige Tickets/Plaene zweier Projekte bilden KEINE Freigabekette.
        ergebnisse.append(_runden_rechnen(echt, min((e[2] for e in dateien.values()), default=None)))
    runden = [r for e in ergebnisse for r in e['runden']]
    return dict(runden=runden, freigegeben=len(runden), offen=sum(e['offen'] for e in ergebnisse),
                mittel=statistics.mean(runden) if runden else None,
                median=statistics.median(runden) if runden else None,
                beginn=min((e['beginn'] for e in ergebnisse if e['beginn'] is not None), default=None))


def _runden_rechnen(echt, beginn):
    """Unveraenderte Rechnung; Voll-Lesen und kompakte Projektion vergleichbar."""
    gruppen = {}
    for l in sorted(echt, key=lambda l: (l['start'], l['pruefung_id'])):
        if l['art'] != 'plan' or not _wertbar(l):
            continue
        # W10 H-6: Plan-Papier ist die Identität; Begleitpapiere können wechseln.
        papier = (l['ticket'], l['plan_doc'])
        fassungen = gruppen.setdefault(papier, {})
        g = fassungen.setdefault(l['hash'], {'plaetze': set(), 'go': True, 'stufe': set()})
        g['plaetze'].update(p['slot'] for p in l['plaetze'])
        g['go'] = g['go'] and l['alle_go']
        # stufe ist laut _lauf_lesen optional; Alt-Buch gilt als schwer (Plan H6).
        g['stufe'].add(l['stufe'] if l['stufe'] is not None else 'schwer')
    runden, offen = [], 0
    for fassungen in gruppen.values():
        zahl = 0
        for g in fassungen.values():
            zahl += 1
            benoetigt = max(PRUEFER_ZAHL[s] for s in g['stufe'])
            if g['go'] and len(g['plaetze']) >= benoetigt:
                runden.append(zahl)
                zahl = 0
        offen += int(zahl > 0)
    return dict(runden=runden, freigegeben=len(runden), offen=offen,
                mittel=statistics.mean(runden) if runden else None,
                median=statistics.median(runden) if runden else None,
                # W10 H-6: Buch-Beginn, nicht Beginn der gezählten Ticket-Pläne.
                beginn=beginn)


def messen(ticket):
    """Nur lesend; Buch bleibt Zählquelle, Spuren sind unabhängige Gegenprobe."""
    kennung = "ticket-" + str(ticket)
    luecken = [
        "Buch-Beginn 2026-11-12: Läufe davor nicht im Buch.",
        "Nicht erfasste Läufe: Beispiel, Smoke, Go-Läufe (einschließlich go_sichtung).",
    ]
    laeufe = []
    buch_fehler = None
    try:
        _, ordner = git_orte()
        # Ein fehlendes Buch ist keine gemessene Null.
        if not ordner.is_dir():
            raise FileNotFoundError("Buch-Ordner fehlt: %s" % ordner)
        laeufe = [_lauf_lesen(p) for p in sorted(ordner.glob("*.json"))
                  if not is_backup_sibling(p)]
    except (OSError, ValueError) as exc:
        buch_fehler = str(exc)
        luecken.append("Buch nicht gemessen: " + buch_fehler)
    tests = [l for l in laeufe if _test_eintrag(l)]
    echt = [l for l in laeufe if not _test_eintrag(l)]
    test_zahl = len(tests) if buch_fehler is None else None
    luecken.append("Ausgeblendete Test-Einträge (gesamtes Buch): %s" % (
        test_zahl if buch_fehler is None else "nicht gemessen: " + buch_fehler))

    # Lazy: Importieren/Schreiben des Buchs braucht weder Netz noch Langfuse.
    import spuren_backend as sb
    huellen = []
    spuren_fehler = None
    abgeschnitten = False
    try:
        # Wert 1000, Quelle sb.LANGFUSE_MAX_LAUFE (API-Maximum, E0 F1).
        # Konsequenz: bei Abschneiden keine vollständige Sollzahl behaupten;
        # auch sb.MAX_SEITEN=10 und HTTP_TIMEOUT_S=10 gelten unverändert.
        huellen, abgeschnitten = sb.laeufe_der_welle(kennung, limit=sb.LANGFUSE_MAX_LAUFE)
    except sb.SpurenBackendFehler as exc:
        spuren_fehler = str(exc)
    if abgeschnitten:
        spuren_fehler = "Abruf abgeschnitten (Mengenlimit %d oder Seitengrenze %d)" % (
            sb.LANGFUSE_MAX_LAUFE, sb.MAX_SEITEN)
    if spuren_fehler:
        luecken.append("Langfuse nicht gemessen: " + spuren_fehler)
    meta = [h["extra"]["metadata"] for h in huellen]
    spuren_ids = {a: {m["pruefung_id"] for m in meta
                     if m.get("pruef_art") == a and m.get("pruefung_id")}
                  for a in MESS_ARTEN}
    alle_ids = {m["pruefung_id"] for m in meta if m.get("pruefung_id")}
    zugeordnet = []
    for lauf in echt:
        if lauf["ticket"] == kennung:
            weg = "ticket"
        elif lauf["ticket"] is None and lauf["pruefung_id"] in alle_ids:
            weg = "Langfuse.pruefung_id"
        else:
            continue
        zugeordnet.append(dict(lauf, zuordnung=weg))
    unzugeordnet = [l["pruefung_id"] for l in echt
                    if l["ticket"] is None and l["pruefung_id"] not in alle_ids]
    luecken.append("Alte Einträge ohne Ticket, diesem Ticket nicht zuordenbar "
                   "(gesamtes Buch, Zugehörigkeit unbekannt): %d" % len(unzugeordnet))
    for feld, beschreibung in (("ende", "Läufe ohne Ende"), ("stufe", "Fehlende Stufe"),
                               ("klassen", "Fehlende Klassen")):
        ids = sorted({l["pruefung_id"] for l in zugeordnet if not l[feld]})
        luecken.append("%s: %d%s" % (beschreibung, len(ids),
                                    " (" + ", ".join(ids) + ")" if ids else ""))
    arten = {}
    for art in MESS_ARTEN:
        buch_ids = {l["pruefung_id"] for l in zugeordnet if l["art"] == art}
        lf_ids = spuren_ids[art]
        nur_buch, nur_lf = sorted(buch_ids - lf_ids), sorted(lf_ids - buch_ids)
        arten[art] = {"buch": len(buch_ids) if buch_fehler is None else None,
                      "langfuse": len(lf_ids) if spuren_fehler is None else None,
                      "huellen": sum(m.get("pruef_art") == art for m in meta),
                      "buch_ids": sorted(buch_ids), "langfuse_ids": sorted(lf_ids),
                      "nur_buch": nur_buch, "nur_langfuse": nur_lf}
        if buch_fehler is None and spuren_fehler is None and (nur_buch or nur_lf):
            luecken.append("Abweichung Buch gegen Langfuse %s: Buch %d, Langfuse %d; "
                           "nur Buch: %s; nur Langfuse: %s" % (
                               art, len(buch_ids), len(lf_ids), nur_buch, nur_lf))
    # #6477 E14: derselbe Pruefer am selben Platz davor = Wiederholung, kein Ersatz.
    stelle = ("pruefung_id", "pruef_runde", "pruef_platz")
    lief = {(*map(m.get, stelle), str(m.get("pruef_versuch"))): (m.get("cli"), m["model"])
            for m in meta if m.get("model")}

    def ersatz(m):
        versuch = str(m.get("pruef_versuch", ""))
        davor = versuch.isdigit() and lief.get((*map(m.get, stelle), str(int(versuch) - 1)))
        return versuch not in ("", "0") and davor != (m.get("cli"), m.get("model"))

    neben = {"rohe_huellen": len(huellen),
             "ohne_pruefung_id": sum(not m.get("pruefung_id") for m in meta),
             # scripts/cli_adapter.py:656 schreibt bei fehlender Art "unbekannt".
             "ohne_art": sum(not m.get("pruef_art") or m["pruef_art"] == "unbekannt"
                             for m in meta),
             "go_sichtung": sum(m.get("pruef_art") == "go_sichtung" for m in meta),
             # Versuch ab 0; ab 1 Ersatz, ausser derselbe Pruefer lief davor.
             "ersatz_versuche": sum(ersatz(m) for m in meta),
             "sonstige_arten": sorted({m["pruef_art"] for m in meta
                                       if m.get("pruef_art") and m["pruef_art"] not in MESS_ARTEN})}
    for feld in ("ohne_pruefung_id", "ohne_art"):
        if neben[feld]:
            luecken.append("Langfuse-Hüllen %s: %d (keine Sollzahl)" % (feld, neben[feld]))
    return {"ticket": kennung, "erklaerung": MESS_ERKLAERUNG, "arten": arten,
            "messgroesse_z5": (arten["plan"]["buch"] + arten["audit"]["buch"]
                               if buch_fehler is None else None),
            "buch_fehler": buch_fehler, "langfuse_fehler": spuren_fehler,
            "abgeschnitten": abgeschnitten, "nebenzahlen": neben,
            "ausgeblendete_tests": test_zahl, "eintraege": zugeordnet, "luecken": luecken}


def _mess_text(ergebnis):
    print(ergebnis["erklaerung"])
    print(ergebnis["ticket"] + " · Prüfungen = verschiedene pruefung_id je Art")
    print("Buch-Zahlen zählen nur zugeordnete Einträge; nicht zuordenbare Alt-Läufe "
          "bleiben unbekannt (siehe Lücken), auch bei einer angezeigten 0.")
    print("Prüf-Art · Buch · Langfuse · rohe Hüllen (Nebenzahl)")
    for art, zahlen in ergebnis["arten"].items():
        buch = zahlen["buch"] if ergebnis["buch_fehler"] is None else (
            "nicht gemessen: " + ergebnis["buch_fehler"])
        lf = zahlen["langfuse"] if ergebnis["langfuse_fehler"] is None else (
            "nicht gemessen: " + ergebnis["langfuse_fehler"])
        print("%s · %s · %s · %s" % (art, buch, lf, zahlen["huellen"]))
    print("Messgröße Z5: plan + audit = %s" % ergebnis["messgroesse_z5"])
    print("Nebenzahlen (nie Sollzahl; bei Ausfall/Abschneiden unvollständig): " +
          json.dumps(ergebnis["nebenzahlen"], ensure_ascii=False))
    for lauf in ergebnis["eintraege"]:
        print("Zuordnung %s (%s): %s" % (lauf["pruefung_id"], lauf["art"], lauf["zuordnung"]))
    for luecke in ergebnis["luecken"]:
        print("Lücke: " + luecke)


def _ticket_nummer(text):
    if not re.fullmatch(r"[0-9]+", text):
        raise argparse.ArgumentTypeError("Ticket muss eine Nummer sein")
    # set_schalter._ticket_kennung_aus_pfadrest behaelt fuehrende Nullen.
    return text


def main(argv=None):
    # cp1252-Konsole: UnicodeEncodeError gemessen am 2026-11-19.
    # Ersatzzeichen nur an der Konsolen-Ausgabegrenze, nicht in den Messdaten.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    me = sub.add_parser("messen", help="Buch mit Langfuse je Ticket abgleichen (nur lesend)")
    me.add_argument("--ticket", type=_ticket_nummer, required=True)
    me.add_argument("--json", action="store_true")
    aus = sub.add_parser("ausgangswert", help="Ausgangswert einer übergebenen Ticket-Liste")
    aus.add_argument("--tickets", required=True)
    aus.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.befehl == "messen":
        ergebnis = messen(args.ticket)
        if args.json:
            print(json.dumps(ergebnis, ensure_ascii=False))
        else:
            _mess_text(ergebnis)
    else:
        try:
            tickets = list(dict.fromkeys(_ticket_nummer(t.strip()) for t in args.tickets.split(",")))
        except argparse.ArgumentTypeError as exc:
            parser.error(str(exc))
        messungen = [messen(t) for t in tickets]
        werte = [m["messgroesse_z5"] for m in messungen]
        # Kein Median aus still ausgesonderten, nicht gemessenen Tickets.
        voll = all(w is not None for w in werte)
        ergebnis = {"tickets": tickets, "ticket_zahl": len(tickets),
                    "quelle": "vom Aufrufer übergeben", "messungen": messungen,
                    "median": statistics.median(werte) if voll else None,
                    "maximum": max(werte) if voll else None}
        if args.json:
            print(json.dumps(ergebnis, ensure_ascii=False))
        else:
            print(MESS_ERKLAERUNG)
            print("Ticket-Liste: %s · Ticket-Zahl: %d · Quelle: %s" % (
                ",".join(tickets), len(tickets), ergebnis["quelle"]))
            print("Ticket · plan · audit · Messgröße Z5 · Lücken-Zahl")
            for m in messungen:
                print("%s · %s · %s · %s · %d" % (m["ticket"], m["arten"]["plan"]["buch"],
                      m["arten"]["audit"]["buch"], m["messgroesse_z5"], len(m["luecken"])))
                for luecke in m["luecken"]:
                    print("  Lücke: " + luecke)
            print("Median: %s · Maximum: %s (Buch-Zählung; Lücken oben beachten)" % (
                ergebnis["median"], ergebnis["maximum"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
