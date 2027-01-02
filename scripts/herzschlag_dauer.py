#!/usr/bin/env python3
"""W9.3/4/5: Erkennung, Zustellung, Merkzettel und lokaler Lebenszeichen-Stempel.

Der Stempel tickt auch in der Abfragepause; ein blockierter Abruf laesst ihn altern.

`lauf --abgeschaltet-am <T_ab>` startet mit T_ab minus Umschalt-Puffer;
`--since <ISO>` ist die explizite Start-Naht. Ein vorhandener Merkzettel gewinnt.
`offene-laeufe` beweist vollstaendigen Leerstand (Exit 0), sonst Exit 1.
Zustellung (Direktweg plus oertlicher Planer-Zusatzweg #5448) und toleranter
Direktprotokoll-Leser benutzen den gemeinsamen Herzschlag-Kern. ERLEDIGT bewertet
nur den Direktweg; Planer-Reservierungen verhindern wiederholte Zusatzversuche.
`schleife` startet `lauf` nach jedem Ende neu; `lauf` endet nach einem Takt selbst,
sobald sich `scripts/` im Klon geaendert hat und der neue Stand startet (#5840); `sperre an|aus|zeigen` verwaltet
die lokale Freigabe (Vorgabe gesperrt).
Die Anmelde-Aufgabe (W9.8 (2)) startet `schleife` nur auf Rechnern, deren Sperre frei ist.
"""
import argparse
import datetime
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode, urlsplit

# Direkter Skript-Einstieg und Tests benutzen dieselben Bestandsmodule.
_SKRIPTE = Path(__file__).resolve().parent
if str(_SKRIPTE) not in sys.path:
    sys.path.insert(0, str(_SKRIPTE))
import ablage_zustand  # noqa: E402
import herzschlag as hz  # noqa: E402
from absender_vormerkung import HERZSCHLAG_REPO  # noqa: E402
import git_lesen  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

# Werte: Bauplan #3119, W9 Werte-Tabelle; Konsequenzen jeweils unten.
ABFRAGE_TAKT_S = 30  # Hans' Ja 7584318083: Pause nur nach vollstaendigem Abruf.
# 10 s: Bauplan W9.5 / Werte-Tabelle W9 / T8; dort Memo-Wert, weiterhin BAUCH.
# Eigener Schreibtakt in der Pause, keine Leser-Schwelle und kein Nebenfaden.
STEMPEL_TAKT_S = 10
STEMPEL_NAME = "lebenszeichen.json"  # W9.5: lokale Ablage, atomare Bestandshilfe.
PRO_SEITE = 100  # GitHub-Maximum: volle Seiten sofort weiter, kein Rueckstau-Limit.
AUSSETZER_LAUT_AB = 3  # Memo 5a: jeder Fehler ins Log, ab drei zusaetzlich stderr.
UMSCHALT_PUFFER_S = 120  # W9 R1 E2: T_ab minus 120 s, Uhr-Schiefe ungemessen.
MERKZETTEL_NAME = "herzschlag_dauer.json"  # W9: lokal, atomar via ablage_zustand.
PROTOKOLL_NAME = "herzschlag_dauer.jsonl"  # W9: Prozessbefunde, keine Zustellbehauptung.
# W9 Pipeline-Zeile Sperr-Zustand: je Rechner lokal, fehlt/defekt = gesperrt.
# Setzen ueberschreibt das Feld; Landen allein gibt den neuen Weg nicht frei.
SPERRE_NAME = "herzschlag_dauer_sperre.json"
# 10 s: Bauplan-Pipeline Wiederanlauf-Pause, gleich Runner PAUSE_VORGABE_S
# (dort BAUCH). Sofort sterbende Laeufe starten hoechstens alle 10 s neu;
# nach Absturz verzoegert sich Zustellung um diese Pause, since holt nach.
WIEDERANLAUF_PAUSE_S = 10
# #5840: Stand von scripts/, mit dem das Kind gestartet wurde (`schleife` setzt ihn).
STAND_ENV = "KS_HERZSCHLAG_STAND"
# #5840: Grenze der Startprobe, gleich ORCA_SEKUNDEN in herzschlag (BAUCH). Ein haengender
# Import hielte sonst die Zustellung an. Folge: Ergebnis unbekannt, der alte Lauf bleibt.
STARTPROBE_S = 60
# 60 s, gleich STARTPROBE_S (BAUCH). Ein haengendes git (Virenscanner, Laufwerk) hielte sonst
# die Zustellung still an, und `anmelden` hielte den Prozess fuer lebendig. Folge bei Ablauf:
# der Stand gilt als unlesbar, `lauf` stellt weiter zu und prueft im naechsten Takt erneut.
STAND_LESEN_S = 60
# 300 s bis zur Wiederholung einer unklaren Probe, gleich dem Aufgaben-Takt PT5M (BAUCH).
# Folge: eine haengende Probe haelt die Zustellung hoechstens 60 s je rund 6 min auf
# (mit 30 s Takt unter VERSPAETUNG_S 120 s); ein heiler Stand kommt bis 5 min spaeter.
PROBE_WIEDERHOLEN_S = 300
# Module aus scripts/, die der Takt-Weg erst spaeter importiert. `lauf` laedt sie beim
# Start: Ein weiterlaufender alter Prozess holt sie so nie aus einem kaputten neuen Stand.
SPAET_GELADEN = ("pruefer_rotation", "clean_child_env", "job_objekt", "job_messung",
                 "sitzung_rolle", "nachzug",  # Planer-Zusatzweg #5448
                 "weck_weiche", "weck_warten",  # #6007
                 "modellkarte", "modellkarte_tabellen", "model_registry",  # Weck-Weiche
                 "ereignis")  # Kind-Weg #5615
ERLEDIGT = frozenset({"gesendet", "eigen", "gefiltert", "keine_sitzung", "abgelegt"})
OFFEN = frozenset({"queued", "in_progress", "waiting", "requested", "pending"})


class GhFehler(hz.HerzschlagFehler):
    """Fehlgeschlagener oder nicht vollstaendiger API-Abruf; zaehlt als Aussetzer."""


def _protokoll(ereignis, **felder):
    pfad = Path(ablage_zustand.ordner()) / PROTOKOLL_NAME
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(zeit=hz._jetzt().isoformat(), ereignis=ereignis,
                               **felder), ensure_ascii=True) + "\n")


def _protokoll_laut(ereignis, **felder):
    """Dateisystem-Grenze: ein kaputtes Log beendet weder Lauf noch Wiederanlauf."""
    try:
        _protokoll(ereignis, **felder)
    except OSError as exc:
        print("%s: %s nicht geschrieben: %s" %
              (PROTOKOLL_NAME, ereignis, exc), file=sys.stderr, flush=True)


def ist_gesperrt(melder=None) -> bool:
    """Fehlend gesperrt; defekte Ablage oder Nicht-Bool laut gesperrt."""
    melder = ablage_zustand._melde_stderr if melder is None else melder
    vorhanden = Path(ablage_zustand.pfad(SPERRE_NAME)).exists()
    gemeldet = False

    def melden(text):
        nonlocal gemeldet
        gemeldet = True
        melder(text)

    zustand = ablage_zustand.lies(SPERRE_NAME, melder=melden)
    if type(zustand.get("gesperrt")) is bool:
        return zustand["gesperrt"]
    if vorhanden and not gemeldet:
        melden("%s: Feld gesperrt fehlt oder ist kein Wahrheitswert; gesperrt" % SPERRE_NAME)
    return True


def sperre_setzen(gesperrt) -> bool:
    """Ueberschreiben statt Loeschen; Schreibfehler auch bei False laut."""
    if type(gesperrt) is not bool:
        raise ValueError("gesperrt muss ein Wahrheitswert sein")
    erfolg = ablage_zustand.aendere(
        SPERRE_NAME, lambda alt: dict(alt, gesperrt=gesperrt))
    if not erfolg:
        print("%s: Sperre nicht geschrieben" % SPERRE_NAME, file=sys.stderr)
    return erfolg


def _warte(sekunden):
    time.sleep(sekunden)


def _stand_lesen():
    """Git-Tree von scripts/, hoechstens STAND_LESEN_S.

    Ausgabe in Dateien statt Rohre: Unter Windows wartete `run` an Rohren auch nach dem
    Abbruch, solange ein Enkel von git sie haelt. Auch ein Fehler an diesen Dateien
    (volle Platte, Temp-Ordner gesperrt) heisst nur: Stand nicht lesbar.
    """
    try:
        with tempfile.TemporaryFile() as aus, tempfile.TemporaryFile() as fehl:
            p = subprocess.run(["git", "rev-parse", "HEAD:scripts"], cwd=str(_SKRIPTE),
                               env=git_lesen.lese_umgebung(), stdin=subprocess.DEVNULL,
                               stdout=aus, stderr=fehl, timeout=STAND_LESEN_S,
                               **verborgen_kwargs())
            aus.seek(0)
            fehl.seek(0)
            if p.returncode:
                raise hz.HerzschlagFehler("Stand nicht lesbar: "
                                          + fehl.read().decode("utf-8", "replace").strip())
            return aus.read().decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise hz.HerzschlagFehler("Stand nicht lesbar: %s" % exc) from exc


def spaete_module_laden():
    for name in SPAET_GELADEN:
        importlib.import_module(name)


def _startprobe():
    """Startet der Stand auf der Platte? '' = ja, sonst die letzte Fehlerzeile.

    Nur ein Exit ungleich 0 heisst kaputt. Zeitablauf oder OSError sagen nichts ueber
    den Stand: HerzschlagFehler, der Aufrufer probt spaeter erneut.

    Eigener Interpreter mit nur Importen: kein Netz, keine Zustellung, keine Ablage,
    mit -B kein Bytecode. `getattr`: ein zurueckgenommener Stand hat die Liste nicht.
    """
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import herzschlag_dauer as d; "
            "getattr(d, 'spaete_module_laden', lambda: None)()")
    try:
        p = subprocess.run([sys.executable, "-B", "-c", code, str(_SKRIPTE)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=STARTPROBE_S,
                           **verborgen_kwargs())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise hz.HerzschlagFehler("%s: %s" % (type(exc).__name__, exc)) from exc
    if p.returncode:
        return (p.stderr.strip().splitlines() or ["exit %d" % p.returncode])[-1]
    return ""


def _starte_lauf():
    """Kind erbt die Terminal-Konsole, wie die unveraenderte Runner-Schleife.

    Der Stand wird VOR dem Kindstart gelesen: Faellt ein Nachzug in den Start,
    sieht das Kind den alten Stand und endet nach seinem ersten Takt erneut.
    """
    os.environ.pop(STAND_ENV, None)  # Nie einen geerbten alten Stand weiterreichen.
    try:
        os.environ[STAND_ENV] = _stand_lesen()  # Das Kind erbt die Umgebung.
    except hz.HerzschlagFehler as exc:
        # Das Kind liest dann selbst und protokolliert einen erneuten Fehlschlag.
        print(exc, file=sys.stderr, flush=True)
    try:
        return subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "lauf"]).returncode
    except OSError as exc:
        return "OSError: %s" % exc


def cmd_schleife(pause):
    """Jedes Ende laut vor Pause/Neustart; Strg+C beendet die Schleife."""
    if pause < 0:
        raise ValueError("Pause darf nicht negativ sein")
    _protokoll_laut("schleife_start")
    try:
        while True:
            exit_code = _starte_lauf()
            print("dauer_lauf_ende exit=%s" % exit_code, flush=True)
            _protokoll_laut("dauer_lauf_ende", exit=exit_code)
            _warte(pause)
    except KeyboardInterrupt:
        _protokoll_laut("schleife_ende")
        return 0


# Lebenszeichen-Rueckruf fuer den Kind-Weg (#5615); nur waehrend eines Takts von lauf_takte gesetzt.
_STEMPEL = None


def zustellen(kommentar):
    """Rohes GitHub-Objekt an beide Wege; nur der Direktweg bestimmt ERLEDIGT.

    Bearbeitet ist kein Empfangsbeweis beim Planer. Zusatzfehler stehen getrennt
    in herzschlag_planer.jsonl/stderr/lage, niemals als Erfolg im Direktprotokoll.
    """
    issue_pfad = urlsplit(kommentar.get("issue_url") or "").path
    nr = issue_pfad.rsplit("/", 1)[-1]
    if not nr.isascii() or not nr.isdecimal() or int(nr) <= 0:
        treffer = re.search(r"/issues/([0-9]+)(?:/|$)",
                            urlsplit(kommentar.get("html_url") or "").path)
        nr = treffer.group(1) if treffer else ""
    if not nr or int(nr) <= 0:
        raise hz.HerzschlagFehler("Kommentar ohne Ticketnummer in issue_url/html_url")
    _, ergebnis = hz.kommentar_zustellen(
        ticket=nr, kommentar_id=str(kommentar["id"]), url=kommentar["html_url"],
        erstellt=kommentar["created_at"], autor=kommentar["user"]["login"],
        text=kommentar["body"] or "", stempel=_STEMPEL)
    return ergebnis in ERLEDIGT


def protokoll_lesen():
    """Toleranter Bestandsleser; unlesbare Zeilen werden auf stderr gezaehlt."""
    return hz._protokoll_lesen()


def _erledigte_ids(leser):
    return {int(z["kommentar_id"]) for z in leser()
            if z.get("ergebnis") in ERLEDIGT and z.get("kommentar_id") is not None}


def _ablage_fehler(text):
    # Die allgemeine Ablage darf kaputt als leer liefern; ein Cursor darf das NICHT.
    raise hz.HerzschlagFehler("Merkzettel: " + text)


def _zeit(text):
    if not isinstance(text, str):
        raise hz.HerzschlagFehler("Zeitstempel ist kein Text")
    return hz._epoch(text, "since/updated_at")


def _api(url, etag=None):
    befehl = hz._bin_naht(hz.GH_BIN_ENV, "gh") + ["api", "--method", "GET", "-i", url]
    if etag:
        befehl += ["-H", "If-None-Match: " + etag]
    try:
        # _lauf startet verborgen (start_hilfe.verborgen_kwargs), mit hartem Baum-Abbruch.
        p = hz._lauf(befehl, hz.GH_SEKUNDEN, "gh api")
    except (hz.HerzschlagFehler, OSError) as exc:
        # gh api -i liefert bei 304 Exit 1. _lauf bewahrt dessen erste Fehler-
        # zeile in sendegrund (stderr, ersatzweise stdout), nicht die volle Antwort.
        # Nur diesen Exit-Vertrag akzeptieren, nie Timeout/Start-/Abbruchfehler
        # mit zufaellig erwaehnter 304. Bestand _lauf bleibt unveraendert.
        if (isinstance(exc, hz.HerzschlagFehler)
                and str(exc).startswith("gh api endet mit 1: ")
                and re.match(r"^(?:gh: HTTP 304|HTTP/\S+ 304)(?:\s|$)",
                             getattr(exc, "sendegrund", ""))):
            if not etag:
                raise GhFehler("Lesefehler gh api: 304 ohne bedingte Abfrage") from exc
            return None, etag
        # _lauf reicht OSError aus wait nach dem Baum-Aufraeumen weiter.
        # Nur hier an der gh-Grenze wiederholen, niemals Ablagefehler schlucken.
        raise GhFehler(str(exc)) from exc
    roh = p.stdout.replace("\r\n", "\n")
    kopf, trenn, koerper = roh.partition("\n\n")
    statuszeile = kopf.splitlines()[0] if kopf else ""
    teile = statuszeile.split()
    if not trenn or len(teile) < 2 or not teile[0].startswith("HTTP/"):
        raise GhFehler("Lesefehler gh api: " + (p.stderr.strip() or "HTTP-Kopf fehlt"))
    if p.returncode:
        raise GhFehler("Lesefehler gh api: " + (p.stderr.strip() or statuszeile))
    if teile[1] == "304":
        if not etag:
            raise GhFehler("Lesefehler gh api: 304 ohne bedingte Abfrage")
        return None, etag
    if teile[1] != "200":
        raise GhFehler("Lesefehler gh api: " + statuszeile)
    headers = dict(z.split(":", 1) for z in kopf.splitlines()[1:] if ":" in z)
    neu_etag = next((v.strip() for k, v in headers.items() if k.lower() == "etag"), None)
    try:
        return json.loads(koerper), neu_etag
    except ValueError as exc:
        raise GhFehler("Lesefehler gh api: JSON unlesbar") from exc


class Abfrager:
    """Ein Nachhol-Zyklus pro abfragen(); Zustand bleibt bei Fehlern rueckholbar.

    Volle Seiten schieben since vor. Ohne Zeit-Fortschritt beginnt eine feste
    Seitenfolge (page=2...), deren since bis zum Ende unveraendert bleibt.
    Ein ETag gilt nur fuer dieselbe URL und nie fuer einen mehrseitigen Abruf.
    """

    def __init__(self, since=None, zustellen=None, protokoll_leser=None):
        self.zustellen = zustellen if zustellen is not None else globals()["zustellen"]
        self.protokoll_leser = protokoll_leser or protokoll_lesen
        self.aussetzer = 0
        self.letzter_kommentar_id = None  # Nur seit Prozessstart ERLEDIGT, kein Merkzettel.
        vorhanden = Path(ablage_zustand.pfad(MERKZETTEL_NAME)).exists()
        self.zustand = ablage_zustand.lies(MERKZETTEL_NAME, melder=_ablage_fehler)
        if vorhanden:
            try:
                _zeit(self.zustand["since"])
                ids = self.zustand["bekannte_ids"]
                if (not isinstance(ids, list) or
                        any(type(x) is not int or x <= 0 for x in ids) or
                        not (self.zustand["etag"] is None or
                             isinstance(self.zustand["etag"], str))):
                    raise ValueError("falsche Felder")
            except (KeyError, ValueError, hz.HerzschlagFehler) as exc:
                raise hz.HerzschlagFehler("Merkzettel unlesbar: %s" % exc) from exc
        else:
            if since is None:
                raise hz.HerzschlagFehler(
                    "Merkzettel fehlt: --abgeschaltet-am oder --since erforderlich; kein Start auf jetzt")
            _zeit(since)
            self.zustand = dict(since=since, etag=None,
                                bekannte_ids=sorted(_erledigte_ids(self.protokoll_leser)))
            self._speichern(self.zustand)

    def _speichern(self, neu):
        if not ablage_zustand.aendere(MERKZETTEL_NAME, lambda alt: neu,
                                     melder=_ablage_fehler):
            raise hz.HerzschlagFehler("Merkzettel nicht geschrieben")
        self.zustand = neu

    def abfragen(self):
        start_since = since = self.zustand["since"]
        neu_since = since
        abrufe = 0
        bekannte = set(self.zustand["bekannte_ids"])
        gesehen = set()
        unzugestellt = False
        seite = 1
        while True:
            url = "repos/%s/issues/comments?%s" % (HERZSCHLAG_REPO, urlencode(dict(
                since=since, sort="updated", direction="asc", per_page=PRO_SEITE, page=seite)))
            daten, etag = _api(url, self.zustand["etag"] if abrufe == 0 else None)
            abrufe += 1
            if daten is None:
                return  # 304: weder Zustellung noch Merkzettel-Schreiben.
            if not isinstance(daten, list) or len(daten) > PRO_SEITE:
                raise GhFehler("Lesefehler Kommentare: keine gueltige Seite")
            try:
                for k in daten:
                    if (not isinstance(k, dict) or type(k["id"]) is not int or k["id"] <= 0
                            or not isinstance(k["body"], (str, type(None)))
                            or not isinstance(k["user"]["login"], str)
                            or not isinstance(k["html_url"], str)):
                        raise ValueError("Kommentar-Felder")
                    if _zeit(k["updated_at"]) < _zeit(neu_since):
                        raise ValueError("updated_at nicht aufsteigend")
                    neu_since = k["updated_at"]
                ids = {k["id"] for k in daten}
                if len(ids) != len(daten) or ids & gesehen:
                    raise ValueError("Seitenfortsetzung ohne Fortschritt (wiederholte IDs)")
                gesehen.update(ids)
            except (KeyError, TypeError, ValueError, hz.HerzschlagFehler) as exc:
                raise GhFehler("Lesefehler Kommentare: %s" % exc) from exc
            for k in daten:
                nr = k["id"]
                if nr in bekannte:
                    continue
                # Unmittelbar vor jedem Senden: auch spaet abgeschlossene Alt-Laeufe.
                if nr not in _erledigte_ids(self.protokoll_leser):
                    pr = "/pull/" in urlsplit(k["html_url"]).path
                    if pr or k["user"]["login"] == "mergify[bot]":
                        _protokoll("gefiltert", kommentar_id=nr)
                    else:
                        if not self.zustellen(k):
                            # Kein Cursor-Fortschritt ueber offene Kommentare; kein
                            # Retry-Limit (W9 Beispiel 10). Andere IDs weiter bearbeiten.
                            unzugestellt = True
                            continue
                bekannte.add(nr)
                self.letzter_kommentar_id = nr
                # IDs zuerst sichern, Cursor erst nach vollstaendigem Seitenlauf.
                self._speichern(dict(since=start_since, etag=None, bekannte_ids=sorted(bekannte)))
            if len(daten) < PRO_SEITE:
                # Nur gleiche URL darf den erhaltenen ETag wiederverwenden. Bei
                # mehreren Seiten kann Seite 1 gleich bleiben, Seite 2 aber wachsen.
                gueltiger_etag = (etag if not unzugestellt and abrufe == 1
                                   and neu_since == start_since else None)
                self._speichern(dict(since=start_since if unzugestellt else neu_since, etag=gueltiger_etag,
                                     bekannte_ids=sorted(bekannte)))
                return
            if seite == 1 and _zeit(neu_since) > _zeit(since):
                # Cursor statt Offset: Loeschung frueherer Kommentare verschiebt
                # sonst Seite 2 und laesst deren ersten Kommentar aus.
                since = neu_since
                gesehen.clear()  # inklusive since darf bekannte Rand-IDs wiederholen.
            else:
                # Kein Fortschritt oder schon in fester Folge: deren since bis
                # zum Ende einfrieren, auch wenn spaetere Seiten die Zeit erhoehen.
                seite += 1  # keine Pause, kein Alters-/Seiten-/ID-Limit.

    def takt(self):
        """Nur gh-/API-Aussetzer sind wiederholbar; Ablagefehler stoppen laut."""
        try:
            self.abfragen()
        except GhFehler as exc:
            self.aussetzer += 1
            _protokoll("gh_aussetzer", folge=self.aussetzer, grund=str(exc))
            if self.aussetzer >= AUSSETZER_LAUT_AB:
                text = "%d gh-Aussetzer in Folge: %s" % (self.aussetzer, exc)
                _protokoll("gh_dauerfehler", folge=self.aussetzer, grund=text)
                print(text, file=sys.stderr)
        else:
            self.aussetzer = 0


def _stempeln(abfrager):
    """Nur schreiben: aendere meldet Schreibfehler laut und liefert False.

    Zustellung geht vor Stempel: ein Fehlschlag beendet den Prozess nicht.
    Keine zusaetzlichen Log-Ereignisse; die Ablage meldet jeden Fehler auf stderr.
    """
    felder = dict(quelle="herzschlag_dauer", zeit=hz._jetzt().isoformat(),
                  pid=os.getpid(), letzter_kommentar_id=abfrager.letzter_kommentar_id)
    return ablage_zustand.aendere(STEMPEL_NAME, lambda alt: felder)


def _warteliste_takt():
    """#6007: nach dem Abruf die Warteliste; ihr Fehler beendet den Lauf nie.

    Ein gesetzter Stillstand haelt sie an; ist_gesperrt nur bei offenen Eintraegen.
    """
    try:
        import weck_warten
        weck_warten.takt(gesperrt=ist_gesperrt)
    except Exception as exc:
        _protokoll_laut("dauer_warteliste_fehler", grund="%s: %s" % (type(exc).__name__, exc))


def _kind_takt():
    """#5615: nach dem Abruf offene Kind-Wege nachholen; ihr Fehler beendet den Lauf nie.

    Ein gesetzter Stillstand haelt sie an; ist_gesperrt nur bei faelligen Eintraegen.
    """
    try:
        hz.kind_nachholen(gesperrt=ist_gesperrt, stempel=_STEMPEL)
    except Exception as exc:
        _protokoll_laut("dauer_kindweg_fehler", grund="%s: %s" % (type(exc).__name__, exc))


def lauf_takte(abfrager, *, uhr=None, schlaf=None):
    """Ein Faden: sofort stempeln, abrufen, volle Pause mit Stempel-Scheiben.

    Kehrt nach einem vollstaendigen Takt zurueck, wenn sich der Stand von scripts/
    geaendert hat und die Startprobe gelingt (`schleife` startet neu). Kaputter Stand
    oder unklare Probe: weiterlaufen, eine Zeile je Stand, nach PROBE_WIEDERHOLEN_S
    erneut. Unlesbarer Stand: kein Ende, eine Zeile. War schon der Ausgangsstand
    unlesbar, gilt der erste lesbare als neu (geladener Code unbekannt); der neue Lauf
    liest beim Start wieder einen Ausgangsstand, daher keine Dauerschleife.
    Uhr/Schlaf standardmaessig monotonic/sleep (zur Laufzeit fuer Test-Naehte).
    Ueberfaelliges einmal schreiben, nie nachholen. In takt() stempelt nur der Kind-Weg
    zwischen seinen Aufrufen, mit derselben Drossel.
    """
    global _STEMPEL
    uhr = time.monotonic if uhr is None else uhr
    schlaf = time.sleep if schlaf is None else schlaf
    unlesbar_gemeldet = False
    wartend, naechste_probe = None, 0  # Zuletzt nicht uebernommener Stand, Wiederholzeit.
    gemeldet = set()  # (Ereignis, Stand): je Stand nur eine Zeile.

    def stand_oder_nichts():
        nonlocal unlesbar_gemeldet
        try:
            return _stand_lesen()
        except hz.HerzschlagFehler as exc:
            if not unlesbar_gemeldet:
                _protokoll_laut("dauer_stand_unlesbar", grund=str(exc))
                unlesbar_gemeldet = True
            return None

    stand = os.environ.get(STAND_ENV) or stand_oder_nichts()
    _stempeln(abfrager)
    naechster_stempel = uhr() + STEMPEL_TAKT_S

    def stempeln_wenn_faellig():
        nonlocal naechster_stempel
        if uhr() >= naechster_stempel:
            _stempeln(abfrager)
            naechster_stempel = uhr() + STEMPEL_TAKT_S

    while True:
        _STEMPEL = stempeln_wenn_faellig
        try:
            abfrager.takt()
            _warteliste_takt()
            _kind_takt()
        finally:
            _STEMPEL = None
        neu = stand_oder_nichts()
        if neu not in (None, stand) and (neu != wartend or uhr() >= naechste_probe):
            ereignis = None
            try:
                grund = _startprobe()
            except hz.HerzschlagFehler as exc:
                ereignis, grund = "dauer_probe_unklar", str(exc)
            else:
                # Zog waehrend der Probe ein Nachzug, gilt ihr Ergebnis fuer keinen Stand.
                if stand_oder_nichts() == neu:
                    if not grund:
                        _protokoll_laut(
                            "dauer_code_neu", alt=stand, neu=neu,
                            grund="neuer Stand, starte neu" if stand is not None
                            else "Ausgangsstand unbekannt, starte neu")
                        return
                    ereignis = "dauer_code_kaputt"
            if ereignis:
                wartend, naechste_probe = neu, uhr() + PROBE_WIEDERHOLEN_S
                if (ereignis, neu) not in gemeldet:
                    gemeldet.add((ereignis, neu))
                    _protokoll_laut(ereignis, grund=grund, stand=neu)
                    print("Neuer Stand nicht uebernommen (%s), alter laeuft weiter: %s"
                          % (ereignis, grund), file=sys.stderr, flush=True)
        pause_bis = uhr() + ABFRAGE_TAKT_S
        while True:
            jetzt = uhr()
            if jetzt >= naechster_stempel:
                stempeln_wenn_faellig()
                continue
            if jetzt >= pause_bis:
                break
            schlaf(min(pause_bis, naechster_stempel) - jetzt)


def offene_laeufe():
    """Ungefilterte Liste bis total_count; Fehler ist niemals eine leere Liste."""
    alle = {}
    seite = 1
    gesamt = None
    while True:
        url = "repos/%s/actions/workflows/ks-herzschlag.yml/runs?%s" % (
            HERZSCHLAG_REPO, urlencode(dict(per_page=PRO_SEITE, page=seite)))
        daten, _ = _api(url)
        try:
            zahl = daten["total_count"]
            laeufe = daten["workflow_runs"]
            if type(zahl) is not int or zahl < 0 or not isinstance(laeufe, list):
                raise ValueError("Listenform")
            if gesamt is None:
                gesamt = zahl
            if gesamt != zahl:
                raise ValueError("total_count aendert sich beim Lesen; erneut lesen")
            if len(laeufe) > PRO_SEITE:
                raise ValueError("Seite groesser als per_page")
            vorher = len(alle)
            for lauf in laeufe:
                nr, status = lauf["id"], lauf["status"]
                if type(nr) is not int or nr <= 0 or status not in OFFEN | {"completed"}:
                    raise ValueError("Lauf-ID oder Status unbekannt")
                if nr in alle:
                    raise ValueError("wiederholte Lauf-ID; Liste unvollstaendig")
                alle[nr] = lauf
            if len(alle) > gesamt:
                raise ValueError("mehr Laeufe als total_count")
            if len(alle) == gesamt:
                return [lauf for lauf in alle.values() if lauf["status"] in OFFEN]
            if len(laeufe) < PRO_SEITE or len(alle) == vorher:
                raise ValueError("Liste unvollstaendig: %d von %d" % (len(alle), gesamt))
        except (KeyError, TypeError, ValueError) as exc:
            raise GhFehler("Lesefehler Workflow-Laeufe: %s" % exc) from exc
        seite += 1


class StartpunktFehler(ValueError):
    """Ungueltige Zeit oder nicht freigegebenes Zurueckdrehen: Exit 2."""


def startpunkt_setzen(since, erzwingen=False):
    """Router-Entscheid Erststart (W9.9 (1) T_ab): nur Merkzettel, kein Lauf.

    since wird unveraendert gespeichert; T_ab minus 120 s berechnet der
    Umschalt-Schritt vor dem Aufruf (UMSCHALT_PUFFER_S), nicht dieser Befehl.
    Vergleich und Schreiben unter demselben Ablage-Schloss.
    """
    try:
        zeit = datetime.datetime.fromisoformat(since)
    except ValueError as exc:
        raise StartpunktFehler("Startpunkt braucht ISO-Zeit mit Zeitzone") from exc
    if zeit.tzinfo is None or zeit.utcoffset() is None:
        raise StartpunktFehler("Startpunkt braucht eine Zeitzone")
    vorher = None

    def aendern(alt):
        nonlocal vorher
        if alt:
            if "since" not in alt or "bekannte_ids" not in alt or "etag" not in alt:
                raise hz.HerzschlagFehler("Merkzettel unlesbar: Pflichtfelder fehlen")
            vorher = alt["since"]
            if _zeit(vorher) > zeit.timestamp() and not erzwingen:
                raise StartpunktFehler("Merkzettel liegt spaeter; Zurueckdrehen nur mit --erzwingen")
            return dict(alt, since=since, etag=None)
        return dict(since=since, etag=None, bekannte_ids=[])

    if not ablage_zustand.aendere(MERKZETTEL_NAME, aendern, melder=_ablage_fehler):
        raise hz.HerzschlagFehler("Merkzettel nicht geschrieben")
    if erzwingen:
        _protokoll("startpunkt_erzwungen", vorher=vorher, since=since)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    lauf = sub.add_parser("lauf", help="Kommentare zustellen und lokalen Lebenszeichen-Stempel schreiben")
    start = lauf.add_mutually_exclusive_group()
    start.add_argument("--since", help="Expliziter Erststart-Cursor (ISO UTC)")
    start.add_argument("--abgeschaltet-am", help="T_ab; Erststart mit 120 s Puffer")
    punkt = sub.add_parser("startpunkt", help="Nur Merkzettel vorbereiten, startet nichts")
    punkt.add_argument("zeit", help="ISO-Zeit mit Zeitzone (bei Umschaltung T_ab minus 120 s)")
    punkt.add_argument("--erzwingen", action="store_true", help="Zurueckdrehen mit Protokollzeile")
    sub.add_parser("offene-laeufe", help="Vollstaendiger Leerstands-Nachweis")
    schleife = sub.add_parser("schleife", help="Abfrage-Lauf nach jedem Ende neu starten")
    schleife.add_argument("--pause", type=int, default=WIEDERANLAUF_PAUSE_S)
    sperre = sub.add_parser("sperre", help="Lokale Freigabe verwalten (Vorgabe gesperrt)")
    sperre.add_argument("zustand", choices=("an", "aus", "zeigen"))
    args = parser.parse_args(argv)
    try:
        if args.befehl == "startpunkt":
            return startpunkt_setzen(args.zeit, args.erzwingen)
        if args.befehl == "schleife":
            return cmd_schleife(args.pause)
        if args.befehl == "sperre":
            if args.zustand == "zeigen":
                print("gesperrt" if ist_gesperrt() else "frei")
                return 0
            return 0 if sperre_setzen(args.zustand == "an") else 1
        if args.befehl == "offene-laeufe":
            offen = offene_laeufe()
            print("%d offene Laeufe" % len(offen))
            for lauf in offen:
                print("%s: %s" % (lauf["id"], lauf["status"]))
            return 1 if offen else 0
        since = args.since
        if args.abgeschaltet_am:
            seit = _zeit(args.abgeschaltet_am) - UMSCHALT_PUFFER_S
            since = datetime.datetime.fromtimestamp(seit, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        spaete_module_laden()
        abfrager = Abfrager(since=since)
        lauf_takte(abfrager)
        return 0
    except KeyboardInterrupt:
        return 0
    except (hz.HerzschlagFehler, OSError, ValueError) as exc:
        text = "herzschlag_dauer: %s" % exc
        print(text, file=sys.stderr)
        try:
            _protokoll("fehler", grund=text)
        except OSError as log_exc:
            print("Protokoll nicht geschrieben: %s" % log_exc, file=sys.stderr)
        return 2 if isinstance(exc, StartpunktFehler) else 1


if __name__ == "__main__":
    raise SystemExit(main())
