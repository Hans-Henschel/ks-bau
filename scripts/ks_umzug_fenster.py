"""Der Umzug beider Projektordner im ruhigen Fenster, in einem Aufruf (W-KSBAU-6 B'8.2b).

Laien-Ebene: Hans startet das allein in PowerShell. Das Skript zeigt, was noch stoert, fragt einmal,
haelt Herzschlag und Sammler an, zieht beide Projektordner um und schaltet alles wieder ein. Bricht es
ab, fuehrt derselbe Aufruf weiter und `--zurueck` den ganzen Weg zurueck. Nichts wird geloescht.

Technik: duenne Folge vorhandener Befehle (Kindprozesse). Alle Zugriffe nach aussen stehen in `Naht`.
Alle Importe stehen hier oben: nach dem Umzug wird nichts mehr aus einer Grundkopie geladen.
Exit 0 fertig, 1 angehalten (etwas ist schon veraendert), 2 nichts veraendert.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.dont_write_bytecode = True
_SKRIPTE = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)

import psutil  # noqa: E402

import herzschlag_umstellen as hu  # noqa: E402
import ks_ort_git as og  # noqa: E402
import ks_struktur_migration as sm  # noqa: E402
import link_fuer_hans as link  # noqa: E402
import orca_ticket as ot  # noqa: E402
import wurzeln  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

CODE, PAPIER = wurzeln.CODE_ORDNERNAME, wurzeln.PAPIER_ORDNERNAME
# 15 s | Plan B'8, Schritt 6 (so gemessen auf razer): OpenCode startet mit Orca neu | danach ein
# zweiter Versuch, dann Halt.
OPENCODE_PAUSE_S = 15
# 100000 | Plan B'8, Schritt 2 | eine abgeschnittene Liste gilt als Fehler, nie still gekuerzt.
LISTEN_GRENZE = "100000"
# 0,2 s | eigene Wahl | so oft schaut der Hauptthread nach Strg+C, waehrend ein Programm laeuft.
TAKT_S = 0.2
SHELLS = ("cmd.exe", "powershell.exe", "pwsh.exe", "bash.exe")
_TICKET = re.compile(r"(?:worktrees|ks-bau|kalter-stern)/(\d+)(?![\w.-])")
_HALTER = re.compile(r"^(?:Prozess haelt |Befehlszeile nennt ).*\bPID (\d+)")
_PID = re.compile(r"\bPID (\d+)")
# Alles, was an den Systemgrenzen scheitern kann.
FEHLER = sm.MESSFEHLER + hu.FEHLER + (subprocess.SubprocessError, psutil.Error, EOFError)


class Halt(Exception):
    """Ein Schritt ist nicht gelungen; der Text ist der Satz an Hans."""


def _beende_baum(pid):
    """Beendet das Programm samt allen Unterprogrammen und wartet ihr Ende ab."""
    try:
        wurzel = psutil.Process(pid)
        wurzel.suspend()                    # startet waehrenddessen nichts Neues
        baum = [*wurzel.children(recursive=True), wurzel]
    except psutil.NoSuchProcess:
        return
    for prozess in baum:
        try:
            prozess.kill()
        except psutil.Error:                # schon weg; das Warten darunter ist der Beleg
            pass
    psutil.wait_procs(baum)


class Naht:
    """Alle Zugriffe nach aussen. Tests ersetzen die Methoden."""

    def __init__(self):
        self.skripte, self.aussen = _SKRIPTE, hu.Aussen()
        self.sm = sm.Lokal(ot.Naht())

    def cwd(self):
        return os.getcwd()

    def git(self, *args, cwd):
        return self.sm.git(*args, cwd=cwd)

    def orca(self, *args):
        return self.sm.orca(*args)

    def messe(self, umzug, bekannt):
        """Die Gruende der vorhandenen Messung von `umbenennen` (nur lesend)."""
        return sm.messe_umzug(self.sm, umzug, bekannt, True)[0]

    def lage(self, projekt):
        """Das Wort, das `pruefen` fuer den Schalter neuer Ticket-Ordner nennt (nur lesend)."""
        try:
            return sm.lies_lage(projekt, self.sm).zustand
        except sm.FEHLER:
            return "nicht messbar"

    def ordner(self, haupt):
        return og.eigene_gesunde_ordner(haupt)

    def sammler_pid(self, haupt):
        """Die Nummer aus der PID-Datei des Sammlers (`otel_collector.py`) oder None."""
        try:
            return int((Path(wurzeln.runtime_pfad(Path(haupt), "temp_reports")) / "otelcol.pid")
                       .read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            return None

    def prozesse(self):
        """[(PID, Name, Eltern-PID)] dieses Rechners."""
        return [(p.info["pid"], (p.info["name"] or "").lower(), p.info["ppid"])
                for p in psutil.process_iter(["pid", "name", "ppid"])]

    def gesperrt(self):
        return hu.dauer.ist_gesperrt()

    def eingabe(self, frage):
        return input(frage)

    def pause(self, sekunden):
        self.aussen.schlaf(sekunden)

    def kind(self, argv, sag, frei=False, abbrechbar=False):
        """(Exit, Ausgabe). `frei`: das Programm erbt die Konsole. Sonst liest ein Thread die Zeilen, und der
        Hauptthread wartet in kurzen Abstaenden (Windows unterbricht ein wartendes Lesen nicht). Strg+C
        beendet nur ein `abbrechbar`es Programm samt Unterprogrammen; jedes andere laeuft erst zu Ende (ein
        halb beendeter Umzug liesse Orca zu)."""
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        ort = tempfile.gettempdir()             # Arbeitsordner ausserhalb beider Projektordner
        if frei:
            # Nicht `subprocess.run`: das beendet das Kind bei Strg+C, mitten in seinem Aufraeumen.
            with subprocess.Popen(argv, cwd=ort, env=env) as p:
                abgebrochen = False
                while True:
                    try:
                        p.wait()
                        break
                    except KeyboardInterrupt:
                        abgebrochen = True
            if abgebrochen:
                raise KeyboardInterrupt
            return p.returncode, ""
        env["PYTHONIOENCODING"] = "utf-8:backslashreplace"
        zeilen, abgebrochen = [], False
        with subprocess.Popen(argv, cwd=ort, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, **verborgen_kwargs()) as p:
            eingang = queue.Queue()

            def lies():
                for roh in p.stdout:
                    eingang.put(roh)
                eingang.put(None)

            threading.Thread(target=lies, daemon=True).start()
            while True:
                try:
                    try:
                        roh = eingang.get(timeout=TAKT_S)
                    except queue.Empty:
                        continue
                    if roh is None:
                        break
                    zeilen.append(roh.decode("utf-8", errors="replace").rstrip("\r\n"))
                    sag("    " + zeilen[-1])
                except KeyboardInterrupt:
                    if abbrechbar:
                        _beende_baum(p.pid)
                        raise
                    abgebrochen = True
                    sag("Bitte warten: dieser Schritt läuft erst zu Ende, dann halte ich an.")
        if abgebrochen:
            raise KeyboardInterrupt
        return p.returncode, "\n".join(zeilen)


def _satz(grund):
    """Ein Grund der Messung als Satz fuer Hans; der Wortlaut folgt in Klammern."""
    flach = grund.replace("\\", "/")
    nummer = _TICKET.search(flach)
    wo = " im Ticket #%s" % nummer[1] if nummer else ""
    pid = _PID.search(grund)
    if grund.startswith("erreichbare Sitzung"):
        was = "Ein Chat ist noch offen%s. Bitte schließen." % wo
    elif _HALTER.search(grund):
        was = "Ein Programm läuft noch%s (Nummer %s). Bitte beenden." % (wo, pid[1])
    elif grund.startswith("eine Landung"):
        was = "Gerade wird etwas übernommen (Programm-Nummer %s). Bitte warten." % (pid[1] if pid else "?")
    elif "Bau-Graph" in grund:
        was = "Ein Bau ist noch nicht fertig%s." % wo
    elif grund.startswith("Pull-Request"):
        was = "Eine Änderung wartet noch auf Übernahme."
    else:
        was = "Etwas steht noch im Weg%s." % wo
    return "%s (Genau: %s)" % (was, grund)


class Fenster:
    def __init__(self, naht, zurueck):
        self.n, self.zurueck = naht, zurueck
        self.nach = "alt" if zurueck else "neu"
        self.geaendert = False
        sicherung = Path(sm.neuer_ort("_sicherung"))
        self.vorzustand_datei = sicherung / "umzug_fenster.json"
        self.orca_datei = sicherung / "orca_vor_umzug.json"
        self.protokoll = sm.Protokoll(str(sicherung / "umzug_fenster.log"))
        self.vor = None
        self.herz = "unverändert"           # Ergebnis fuer die Schlussmeldung; "an" nur nach Exit 0

    def sag(self, text):
        self.protokoll.zeile(text)
        sm.sag(text)

    def frage(self, text):
        self.sag(text)
        try:
            antwort = self.n.eingabe("> ").strip().lower()
        except EOFError:
            antwort = "nein"
        self.protokoll.zeile("Antwort: %s" % antwort)
        return antwort

    # --- Lage ---
    def paar(self, projekt):
        return sm.grundkopie_paar(projekt)

    def steht(self, projekt):
        alt, neu = self.paar(projekt)
        da = [p for p in (alt, neu) if wurzeln.pfad_steht(p)]
        if len(da) != 1:
            raise Halt("Der Projektordner %s ist nicht eindeutig zu finden (%s / %s). Bitte in der Sitzung "
                       "melden." % (projekt, alt, neu))
        return da[0]

    def umzug(self, projekt):
        alt, neu = self.paar(projekt)
        return sm.Umzug(projekt, self.nach, alt, neu, self.steht(projekt), sm.lies_journal(projekt))

    def skript(self, name, *args):
        """Aufruf eines Skripts aus dem Projektordner ks-bau, dort wo er jetzt steht."""
        return [sys.executable, str(Path(self.steht(CODE)) / "scripts" / name), *args]

    def lauf(self, argv, **kw):
        return self.n.kind(argv, self.sag, **kw)

    def muss(self, argv, was, **kw):
        if self.lauf(argv, **kw)[0] != 0:
            raise Halt(was)

    def herzschlag(self):
        """(Werkzeug des Herzschlags, Aufgaben-Beschreibung oder None)."""
        werkzeug = hu.Umstellung(self.n.aussen, self.steht(CODE))
        return werkzeug, werkzeug.aufgabe()

    def sammler(self):
        return [pid for pid, name, _ in self.n.prozesse() if name.startswith("otelcol")]

    def codex(self):
        return [pid for pid, name, _ in self.n.prozesse() if name.startswith("codex")]

    def abfrage(self, *args):
        rc, aus, fehl = self.n.aussen.schtasks("/query", *args)
        if rc != 0:
            raise Halt("Die Aufgabenliste von Windows ist nicht lesbar: %s" % fehl[:200])
        return aus

    def linkdienst(self):
        """"keine", "an" oder "aus"."""
        if '"\\%s"' % link.AUTOSTART_NAME not in self.abfrage("/fo", "csv", "/nh").decode("latin-1"):
            return "keine"
        xml = hu._dekodieren(self.abfrage("/tn", link.AUTOSTART_NAME, "/xml"))
        return "an" if hu._aktiv(hu._baum(xml)) else "aus"

    def schalte(self, aufgabe, an):
        rc, _, fehl = self.n.aussen.schtasks("/change", "/tn", aufgabe, "/enable" if an else "/disable")
        if rc != 0:
            raise Halt("Die Windows-Aufgabe %s ließ sich nicht %s (%s). Nicht bestätigt."
                       % (aufgabe, "einschalten" if an else "ausschalten", fehl[:200]))

    def eigene_pids(self):
        """Herzschlag (samt Nachzug und Terminal) und Sammler: sie haelt das Skript selbst an."""
        pids = set(self.sammler())
        eintraege = {pid: (name, eltern) for pid, name, eltern in self.n.prozesse()}
        for pid, _, befehl in self.n.aussen.prozesse()[0]:
            if not (hu._herzschlag_art(befehl) or hu._ist_nachzug(befehl)):
                continue
            pids.add(pid)
            eltern = eintraege.get(pid, ("", None))[1]
            while eltern in eintraege and eintraege[eltern][0] in SHELLS and eltern not in pids:
                pids.add(eltern)
                eltern = eintraege[eltern][1]
        return pids

    def bekannt(self):
        return [str(Path(sm.alter_ort(CODE)) / "_schaufenster"),
                str(Path(sm.alter_ort(PAPIER)) / PAPIER / "docs")]

    # --- Schritt 1 ---
    def standort_ok(self):
        for projekt in (CODE, PAPIER):
            for ort in self.paar(projekt):
                if ot.im_orca_ordner(self.n.skripte, ort) or ot.im_orca_ordner(self.n.cwd(), ort):
                    self.sag("Nichts verändert: Dieses Skript oder dein Fenster liegt im Projektordner %s, der "
                             "umziehen soll. Bitte in C:\\ wechseln und das Skript aus dem Ticket-Ordner 4611 "
                             "starten." % ort)
                    return False
        return True

    def pruefen(self):
        """True: nichts steht im Weg. Aendert nichts."""
        self.sag("Schritt 1: Ich prüfe, ob etwas im Weg steht. Noch wird nichts verändert.")
        ort = os.environ.get("KS_SYSTEM_ORT", "").strip()
        dauerhaft = (self.n.aussen.dauerhaft("KS_SYSTEM_ORT") or "").strip()
        liste = []
        if not dauerhaft or not hu._gleich(dauerhaft, ort):
            liste.append("Die Einstellung KS_SYSTEM_ORT ist in diesem Fenster anders als dauerhaft gespeichert.")
        haupt = self.steht(CODE)
        if self.n.git("symbolic-ref", "--short", "HEAD", cwd=haupt).stdout.strip() != "main":
            liste.append("Der Projektordner ks-bau steht nicht auf dem Hauptstand (main).")
        if self.n.git("--no-optional-locks", "status", "--porcelain", cwd=haupt).stdout.strip():
            liste.append("Im Projektordner ks-bau liegen ungesicherte Änderungen.")
        eigene, gruende = self.eigene_pids(), []
        for projekt in (CODE, PAPIER):
            u = self.umzug(projekt)
            # Der Schalter sagt nur, wo NEUE Ticket-Ordner entstehen: der Rueckweg braucht ihn nicht.
            wort = "neu" if self.zurueck else self.n.lage(projekt)
            if wort != "neu":
                liste.append('Der Schalter für neue Ticket-Ordner von %s steht auf "%s" statt "neu". Zuerst: '
                             'python "%s" umstellen --projekt %s --ja-echt'
                             % (projekt, wort, Path(self.n.skripte) / "ks_struktur_migration.py", projekt))
            if u.steht != u.quelle or u.baeume_offen:
                continue                    # schon am Ziel oder halb: `umbenennen` setzt selbst fort
            gruende += self.n.messe(u, self.bekannt())
        eigene |= self.eigene_pids()        # die Messung dauert; ein neuer Takt ist auch "eigen"
        for grund in dict.fromkeys(gruende):
            halter = _HALTER.search(grund)
            if not (halter and int(halter[1]) in eigene):
                liste.append(_satz(grund))
        datei = self.n.sammler_pid(haupt)
        liste += ["Ein Sammler läuft, den dieses Skript nicht anhalten kann (Nummer %d). Bitte beenden." % pid
                  for pid in self.sammler() if pid != datei]
        liste += ["Codex läuft noch (Nummer %d). Bitte beenden." % pid for pid in self.codex()]
        if not os.environ.get("LF_BASIC", "").strip() and (self.sammler() or self.vorzustand().get("sammler")):
            self.sag("ACHTUNG: Die Einstellung LF_BASIC fehlt in diesem Fenster. Der Sammler lässt sich ohne "
                     "sie nicht wieder einschalten.")
        if liste:
            self.sag("Das steht noch im Weg. Ich habe nichts verändert:")
            for zeile in liste:
                self.sag("  - " + zeile)
            return False
        return True

    # --- Schritte 2 bis 4 ---
    def vorzustand(self):
        """Der gesicherte Vorzustand eines noch offenen Laufs, sonst leer."""
        if not self.vorzustand_datei.exists():
            return {}
        return json.loads(self.vorzustand_datei.read_text(encoding="utf-8"))

    def sichern(self):
        self.sag("Schritt 2: Ich speichere die Liste aus Orca und den jetzigen Zustand.")
        if not self.orca_datei.exists():
            daten = self.n.orca("worktree", "list", "--limit", LISTEN_GRENZE)
            if daten.get("truncated") is not False:
                raise Halt("Orca hat die Liste nicht vollständig geliefert.")
            sm.schreib_json(str(self.orca_datei), daten, "orca_vor_umzug")
        json.loads(self.orca_datei.read_text(encoding="utf-8"))
        if not self.vorzustand_datei.exists():
            werkzeug, xml = self.herzschlag()
            stand = {"aufgabe": "keine" if xml is None else "an" if hu._aktiv(hu._baum(xml)) else "aus",
                     "gesperrt": self.n.gesperrt(), "laeuft": bool(werkzeug.herzschlag_prozesse()[0]),
                     "sammler": bool(self.sammler()), "linkdienst": self.linkdienst()}
            sm.schreib_json(str(self.vorzustand_datei), stand, "umzug_fenster")
        self.vor = self.vorzustand()

    def herzschlag_aus(self):
        werkzeug, xml = self.herzschlag()
        if xml is None and not werkzeug.herzschlag_prozesse()[0]:
            self.sag("Schritt 3: Auf diesem Rechner gibt es keinen Herzschlag. Übersprungen.")
            return
        self.sag("Schritt 3: Ich schalte den Herzschlag aus und warte, bis er fertig ist.")
        self.geaendert = True
        self.herz = "nicht bestätigt"
        if xml is not None:
            werkzeug._aufgabe_anhalten(xml)         # schaltet aus und wartet den laufenden Takt ab
        self.muss(self.skript("herzschlag_dauer.py", "sperre", "an"), "Der Herzschlag ließ sich nicht sperren.")
        werkzeug.prozesse_beenden()
        if xml is not None:
            werkzeug.terminals_schliessen(hu._orca_aus(hu._baum(xml)))
        self.herz = "AUS"

    def sammler_aus(self):
        if self.sammler():
            self.sag("Schritt 4: Ich halte den Sammler an.")
            self.geaendert = True
            self.muss(self.skript("otel_collector.py", "stop"), "Der Sammler ließ sich nicht anhalten.")
            if self.sammler():
                raise Halt("Der Sammler läuft noch.")
        else:
            self.sag("Schritt 4: Der Sammler läuft nicht. Übersprungen.")
        if self.codex():
            raise Halt("Codex läuft noch. Bitte Codex beenden.")

    # --- Schritte 5 und 6 ---
    def umziehen(self):
        reihe = (PAPIER, CODE) if self.zurueck else (CODE, PAPIER)
        for nummer, projekt in zip((5, 6), reihe):
            u = self.umzug(projekt)
            if u.fertig or (u.journal is None and u.steht == u.ziel):
                self.sag("Schritt %d: Der Projektordner %s steht schon richtig. Nichts zu tun." % (nummer, projekt))
                continue
            self.sag("Schritt %d: Ich ziehe den Projektordner %s um. Orca geht dabei kurz zu." % (nummer, projekt))
            self.geaendert = True
            argv = [sys.executable, str(Path(self.n.skripte) / "ks_struktur_migration.py"), "umbenennen",
                    "--projekt", projekt, "--nach", self.nach, "--bekannt", *self.bekannt(),
                    "--orca-schliessen", "--ja-echt"]
            rc, aus = self.lauf(argv)
            if rc != 0 and nummer == 6 and "OpenCode" in aus:
                self.sag("OpenCode ist mit Orca neu gestartet. Ich warte kurz und versuche es noch einmal.")
                self.n.pause(OPENCODE_PAUSE_S)
                rc, aus = self.lauf(argv)
            if rc != 0:
                raise Halt("Der Projektordner %s ist nicht fertig umgezogen. Oben steht der Grund." % projekt)
        if self.zurueck:                    # Massstab sind Platte und Journal, nicht der Schalter
            if not all(self.umzug(p).fertig for p in reihe):
                raise Halt("Nicht beide Projektordner stehen fertig am alten Ort.")
            return
        rc, aus = self.lauf([sys.executable, str(Path(self.n.skripte) / "ks_struktur_migration.py"), "pruefen"])
        if rc != 0 or not all(re.search(r"^%s: neu\b" % p, aus, re.M) for p in (CODE, PAPIER)):
            raise Halt('Die Prüfung nach dem Umzug ist nicht in Ordnung: für beide Projekte muss "neu" stehen.')

    # --- Schritte 7 bis 11 ---
    def codex_haken(self):
        self.sag("Schritt 7: Ich stelle die Codex-Einstellungen auf den Ordner um.")
        if self.codex():
            raise Halt("Codex läuft. Bitte Codex beenden.")
        self.muss(self.skript("codex_haken_einrichten.py", "--schreiben"),
                  "Die Codex-Einstellungen ließen sich nicht umstellen.")

    def probe(self):
        """Ueberspringbar: rot, uebersprungen oder abgebrochen haelt Schritt 9 nie auf."""
        self.sag("Schritt 8: Der Umzug ist fertig. Jetzt käme eine Probe, die 10 bis 30 Minuten dauert "
                 "(geschätzt). Bitte öffne solange nichts. Schließt du das Fenster währenddessen, bleibt der "
                 "Herzschlag aus, bis du dieses Skript wieder startest.")
        self.protokoll.offen = False        # waehrend der Probe wird nichts unter <Ort> geschrieben
        try:
            if self.frage("Enter = Probe starten, \"nein\" = überspringen. Strg+C bricht nur die Probe ab.") \
                    not in ("", "ja"):
                self.sag("Probe übersprungen. Nur der nächste Ausbau-Schritt bleibt gesperrt.")
                return
            haupt = self.paar(PAPIER)[1]
            eigen = Path(self.n.skripte).parent
            ordner = [o for o in self.n.ordner(haupt) if Path(o).name != eigen.name][:2]
            if len(ordner) < 2:
                self.sag("Probe übersprungen: es gibt keine zwei passenden Arbeitsordner. Nur der nächste "
                         "Ausbau-Schritt bleibt gesperrt.")
                return
            argv = self.skript("ks_umzugs_probe.py", "probe", "--wegwerf-ort",
                               tempfile.mkdtemp(prefix="ks_umzugsprobe_"), "--quelle-haupt", haupt)
            for o in ordner:
                argv += ["--arbeitsordner", o]
            rc = self.lauf([*argv, "--ks-bau-ticket", str(eigen)], abbrechbar=True)[0]
            self.sag("Die Probe ist in Ordnung." if rc == 0 else
                     "Die Probe ist NICHT in Ordnung. Nur der nächste Ausbau-Schritt bleibt gesperrt.")
        except KeyboardInterrupt:
            self.sag("Probe abgebrochen. Ich mache weiter.")
        except Exception as exc:  # noqa: BLE001 - die Probe darf den Herzschlag nie aus lassen
            self.sag("Die Probe konnte nicht laufen: %s. Ich mache weiter." % exc)
        finally:
            self.protokoll.beginne()

    def herzschlag_an(self):
        """Umgestellt wird nur, was vorher lief (Aufgabe an, Sperre frei); "an" heisst nur Exit 0 von
        `herzschlag_umstellen.py`. Jeder andere Vorzustand wird nur wiederhergestellt."""
        aufgabe, gesperrt = self.vor["aufgabe"], self.vor["gesperrt"]
        if aufgabe == "keine" and not self.vor["laeuft"]:
            self.sag("Schritt 9: Auf diesem Rechner gibt es keinen Herzschlag. Übersprungen.")
            self.herz = "nicht eingerichtet"
            return
        umstellen = aufgabe == "an" and not gesperrt
        self.sag("Schritt 9: Ich %s." % ("schalte den Herzschlag wieder ein" if umstellen
                                         else "stelle den Herzschlag so ein wie vorher"))
        self.herz = "nicht bestätigt"
        self.muss(self.skript("herzschlag_dauer.py", "sperre", "an" if gesperrt else "aus"),
                  "Die Sperre des Herzschlags ließ sich nicht zurückstellen. Nicht bestätigt.")
        if umstellen:
            self.schalte(hu.AUFGABE, True)
            fertig = False
            try:
                self.muss(self.skript("herzschlag_umstellen.py"), "Der Herzschlag ist nicht bestätigt.", frei=True)
                fertig = True
            finally:
                if not fertig:
                    self.schalte(hu.AUFGABE, False)
                    self.herz = ("AUS (die Windows-Aufgabe ist jetzt ausgeschaltet; was die Ausgabe darüber zu "
                                 "ihr sagt, ist überholt)")
            self.herz = "an"
            return
        if aufgabe != "keine":
            self.schalte(hu.AUFGABE, aufgabe == "an")
        self.herz = ('wie vorher (Aufgabe %s, Sperre %s)%s. Vor dem nächsten Einschalten: python "%s"'
                     % ("nicht eingerichtet" if aufgabe == "keine" else aufgabe, "an" if gesperrt else "aus",
                        "; der laufende Herzschlag wurde beendet" if self.vor["laeuft"] else "",
                        self.skript("herzschlag_umstellen.py")[1]))
        self.sag("Herzschlag: %s" % self.herz)

    def dienste(self):
        """Sammler und Link-Dienst unabhaengig voneinander; was scheitert, wird am Ende gemeinsam gemeldet."""
        fehler = []
        if not self.vor["sammler"]:
            self.sag("Schritt 10: Der Sammler lief vorher nicht. Übersprungen.")
        else:
            self.sag("Schritt 10: Ich starte den Sammler wieder.")
            if self.lauf(self.skript("otel_collector.py", "abgleichen"))[0] != 0:
                fehler.append("Der Sammler läuft NICHT wieder. Der Grund steht weiter oben.")
        dienst = self.vor["linkdienst"]
        if dienst == "keine":
            self.sag("Auf diesem Rechner gibt es keinen Link-Dienst. Übersprungen.")
        elif self.lauf(self.skript("link_fuer_hans.py", "dienst", "einrichten", "--ja"))[0] != 0:
            fehler.append("Der Link-Dienst ließ sich nicht neu einrichten.")
        else:
            if dienst == "aus":             # `einrichten` schaltet ein
                self.schalte(link.AUTOSTART_NAME, False)
            self.sag("Der Link-Dienst nutzt den %s Ordner erst nach seinem nächsten Neustart%s."
                     % ("alten" if self.zurueck else "neuen",
                        "; er bleibt wie vorher ausgeschaltet" if dienst == "aus" else ""))
        if fehler:
            raise Halt(" ".join(fehler))

    def schluss(self):
        ort = os.environ.get("KS_SYSTEM_ORT", "").strip()
        self.sag("Schritt 11: Letzte Prüfung. Was sie nennt, ist nur ein Hinweis.")
        self.lauf(self.skript("ks_ort_abgleich.py", "pruefen", "--ort", ort))
        self.sag("Noch von Hand anzusehen: Windows-Aufgaben, die die Prüfung oben nennt, und der Bau-Dienst "
                 "(Einstellung KS_RUNNER_SPERRPFAD), falls es ihn auf diesem Rechner gibt.")
        self.sag("Fertig. Öffne als Erstes #4611. Das alte Orca-Projekt bleibt eingetragen. In #4611 danach "
                 "an einem Ticket mit offenem Chat prüfen: orca_ticket.py ende --ticket <Nummer> --pruefen "
                 "muss den Chat nennen.")

    # --- Ablauf ---
    def lauf_alles(self):
        if not self.standort_ok():
            return 2
        if not self.pruefen():
            self.sag("Bitte erledigen und denselben Befehl noch einmal eingeben.")
            return 2
        richtung = "zurück an den alten Ort" if self.zurueck else "an den neuen Ort"
        if self.frage("Alles frei. Soll ich beide Projektordner jetzt %s ziehen? Nur \"ja\" startet." % richtung) \
                != "ja":
            self.sag("Nicht gestartet. Alles bleibt, wie es war.")
            return 2
        self.protokoll.beginne()
        self.sichern()
        self.herzschlag_aus()
        self.sammler_aus()
        self.umziehen()
        self.codex_haken()
        if not self.zurueck:
            self.probe()
        self.herzschlag_an()
        self.dienste()
        self.schluss()
        # Nach ganzem Lauf nimmt der naechste neu auf; die alte Datei bleibt mit Zeitstempel liegen.
        self.vorzustand_datei.rename(self.vorzustand_datei.with_name(
            "umzug_fenster_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
        return 0

    def befehl(self, zurueck):
        return 'python "%s"%s' % (Path(self.n.skripte) / "ks_umzug_fenster.py", " --zurueck" if zurueck else "")

    def zustand(self):
        """Das Ergebnis des Herzschlags und ob der Sammler laeuft. Hat dieser Lauf den Herzschlag nicht
        angefasst, liegt aber ein offener Vorzustand, wird wirklich gelesen."""
        try:
            sammler = "an" if self.sammler() else "AUS"
        except Exception:  # noqa: BLE001 - die Schlussmeldung darf nicht scheitern
            sammler = "unbekannt"
        herz, offen = self.herz, ""
        if herz == "unverändert" and self.vorzustand_datei.exists():
            try:
                xml = self.herzschlag()[1]
                aufgabe = "nicht eingerichtet" if xml is None else "an" if hu._aktiv(hu._baum(xml)) else "AUS"
                herz = "Aufgabe %s, Sperre %s" % (aufgabe, "AN" if self.n.gesperrt() else "aus")
            except Exception:  # noqa: BLE001 - die Schlussmeldung darf nicht scheitern
                herz = "nicht lesbar"
            offen = (" Ein Lauf wurde abgebrochen: Was vorher lief und jetzt aus oder gesperrt ist, ist es noch "
                     "von ihm. Weiter: %s" % self.befehl(self.zurueck))
        return "Herzschlag: %s. Sammler: %s.%s" % (herz, sammler, offen)

    def halt_melden(self, grund):
        self.sag("ANGEHALTEN: %s" % grund)
        for projekt in (CODE, PAPIER):
            try:
                wo = "am neuen Ort" if self.steht(projekt) == self.paar(projekt)[1] else "am alten Ort"
            except Exception:  # noqa: BLE001 - die Schlussmeldung darf nicht scheitern
                wo = "unklar"
            self.sag("Projektordner %s: %s." % (projekt, wo))
        self.sag("Weiter:  %s" % self.befehl(self.zurueck))
        self.sag("Zurück:  %s" % self.befehl(not self.zurueck))


def main(argv=None, naht=None) -> int:
    ap = argparse.ArgumentParser(description="Beide Projektordner umziehen (ruhiges Fenster).")
    ap.add_argument("--zurueck", action="store_true", help="den ganzen Weg zurück")
    a = ap.parse_args(argv)
    try:
        f = Fenster(Naht() if naht is None else naht, a.zurueck)
    except FEHLER as exc:
        sm.sag("ANGEHALTEN, nichts verändert: %s" % exc)
        return 2
    try:
        return f.lauf_alles()
    except KeyboardInterrupt:
        f.halt_melden("Du hast mit Strg+C abgebrochen.")
    except Halt as exc:
        f.halt_melden(str(exc))
    except Exception as exc:  # noqa: BLE001 - Hans braucht auch dann Stand und Befehle
        f.halt_melden("Unerwarteter Fehler: %s: %s" % (type(exc).__name__, exc))
    finally:
        f.sag(f.zustand())
    return 1 if f.geaendert else 2


if __name__ == "__main__":
    sys.exit(main())
