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
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
_SKRIPTE = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)

import psutil  # noqa: E402

import herzschlag_umstellen as hu  # noqa: E402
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
# 0,2 s | eigene Wahl | so oft schaut das Skript nach Strg+C, waehrend ein Programm laeuft.
TAKT_S = 0.2
# 20 s | Auftrag P-B'8-9 Runde 4 | so oft meldet sich ein laufender Befehl; er wird nie abgebrochen.
MELDE_S = 20
# 15 | Auftrag P-B'8-9 Runde 4 | so viele letzte Zeilen eines gescheiterten Befehls stehen auf dem
# Schirm; alle stehen im Protokoll.
FEHLER_ZEILEN = 15
# 5 und die Arten | Auftrag P-B'8-9 Runde 5 | scheitert `umbenennen` ohne "Grund:"-Zeile, stehen so viele
# letzte Zeilen auf dem Schirm, ohne seine eigenen Befehle und Merkzettel.
UMZUG_ZEILEN = 5
UMZUG_STUMM = ("weiter:", "zurueck:", "Aussen-Handgriff:", "Hinweis")
SHELLS = ("cmd.exe", "powershell.exe", "pwsh.exe", "bash.exe")
_TICKET = re.compile(r"(?:worktrees|ks-bau|kalter-stern)/(\d+)(?![\w.-])")
_HALTER = re.compile(r"^(?:Prozess haelt |Befehlszeile nennt ).*\bPID (\d+)")
_PID = re.compile(r"\bPID (\d+)")
_SITZUNG = re.compile(r"^erreichbare Sitzung (\S+) in ")
_ELTERN = re.compile(r"^Eltern-Prozess (\d+) steht in ")
# Der Reparatur-Befehl von `umbenennen`, vor dem Umbenennen angekuendigt oder beim Fehler wiederholt.
_NOTFALL = re.compile(r"^Notfall(?:-Befehl, falls .*?kaputt bleiben)?: (git .*)$")
_VERLOREN = re.compile(r"Eintrag (.*) nicht mehr; verloren: (.*)$")
# Alles, was an den Systemgrenzen scheitern kann.
FEHLER = sm.MESSFEHLER + hu.FEHLER + (subprocess.SubprocessError, psutil.Error, EOFError)


class Halt(Exception):
    """Ein Schritt ist nicht gelungen; der Text ist der Satz an Hans."""


class Naht:
    """Alle Zugriffe nach aussen. Tests ersetzen die Methoden."""

    abgebrochen = False         # Strg+C kam waehrend eines Befehls; gesetzt von `Fenster.lauf`

    def __init__(self):
        self.skripte, self.aussen = _SKRIPTE, hu.Aussen()
        self.sm = sm.Lokal(ot.Naht())
        # Die Messung fragt Orca und die Prozesse je Ordner: dort merkt sich das Skript die Chats (keine
        # zweite Abfrage) und meldet sich, ohne eigenen Faden.
        self._chats, self._sag, self._gemeldet = {}, None, time.monotonic()
        orca, halter = self.sm.orca, self.sm.halter_prozesse

        def orca_mit(*args):
            self._lebt()
            daten = orca(*args)
            if args[:2] == ("agent", "list") and isinstance(daten, dict) and isinstance(daten.get("agents"), list):
                self._chats.update({a["orcaSessionId"]: a for a in daten["agents"]
                                    if isinstance(a, dict) and a.get("orcaSessionId")})
            return daten

        def halter_mit(*args):
            self._lebt()
            return halter(*args)

        self.sm.orca, self.sm.halter_prozesse = orca_mit, halter_mit

    def _lebt(self):
        if self._sag and time.monotonic() - self._gemeldet >= MELDE_S:
            self._gemeldet = time.monotonic()
            self._sag("  läuft noch ...")

    def sitzungen(self):
        """{Orca-Kennung: Eintrag aus `orca agent list`}, so wie die Messung sie gesehen hat."""
        return dict(self._chats)

    def cwd(self):
        return os.getcwd()

    def git(self, *args, cwd):
        return self.sm.git(*args, cwd=cwd)

    def orca(self, *args):
        return self.sm.orca(*args)

    def messe(self, umzug, bekannt, sag):
        """Die Gruende der vorhandenen Messung von `umbenennen` (nur lesend)."""
        self._sag = sag
        try:
            return sm.messe_umzug(self.sm, umzug, bekannt, True)[0]
        finally:
            self._sag = None

    def lage(self, projekt):
        """Das Wort, das `pruefen` fuer den Schalter neuer Ticket-Ordner nennt (nur lesend)."""
        try:
            return sm.lies_lage(projekt, self.sm).zustand
        except sm.FEHLER:
            return "nicht messbar"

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

    def kind(self, argv, sag, merke):
        """(Exit, Ausgabe). Die Ausgabe geht in eine Datei statt auf den Schirm und danach an `merke`; kein
        aufgerufener Befehl liest eine Eingabe. Strg+C beendet das Programm nie (ein halb beendeter Umzug
        liesse Orca zu): es setzt nur `abgebrochen`, und das Programm laeuft zu Ende. Ungepuffert, damit
        Ausgabe und Fehlerkanal in der Reihenfolge stehen, in der sie entstanden."""
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8:backslashreplace",
               "PYTHONUNBUFFERED": "1"}
        with tempfile.TemporaryFile() as ausgabe:
            # Arbeitsordner ausserhalb beider Projektordner.
            with subprocess.Popen(argv, cwd=tempfile.gettempdir(), env=env, stdin=subprocess.DEVNULL,
                                  stdout=ausgabe, stderr=subprocess.STDOUT, **verborgen_kwargs()) as p:
                gemeldet, gewarnt = time.monotonic(), False
                while p.returncode is None:
                    try:
                        p.wait(TAKT_S)
                    except subprocess.TimeoutExpired:
                        if time.monotonic() - gemeldet >= MELDE_S:
                            gemeldet = time.monotonic()
                            sag("  läuft noch ...")
                    if self.abgebrochen and not gewarnt:
                        gewarnt = True
                        sag("Bitte warten: dieser Schritt läuft erst zu Ende, dann halte ich an.")
            ausgabe.seek(0)
            text = ausgabe.read().decode("utf-8", errors="replace")
        merke(text)
        return p.returncode, text


def _ticket(grund):
    """Die Ticket-Nummer aus dem Pfad eines Grundes oder None."""
    nummer = _TICKET.search(grund.replace("\\", "/"))
    return int(nummer[1]) if nummer else None


def _satz(grund):
    """Ein Grund der Messung als Satz fuer Hans; der Wortlaut folgt in Klammern."""
    nummer = _TICKET.search(grund.replace("\\", "/"))
    wo =" im Ticket #%s" % nummer[1] if nummer else ""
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
    elif grund.startswith("Arbeitsbaum ist locked"):
        was = "Ein Ordner%s ist gesperrt: Dort wird gerade ein Ticket angelegt oder geprüft, kurz warten." % wo
    else:
        was = "Etwas steht noch im Weg%s." % wo
    return "%s (%s)" % (was, grund)


def _tickets(nummern):
    return ", ".join("#%d" % n for n in sorted(nummern))


def _in_tickets(nummern):
    return "in %d Ticket%s" % (len(nummern), "" if len(nummern) == 1 else "s")


def _zusammenfassung(gruende, sitzungen):
    """(Zeilen je Art, einzeln bleibende Zeilen). Je Art steht jedes Ticket nur einmal. Programme, Eltern-Prozesse
    und geladene OpenCode-Ordner eines Tickets mit offenem Chat oder laufendem Bau werden nicht genannt."""
    arbeiten, ruhen, offen, bauten, uebrige = set(), set(), set(), set(), []
    for grund in gruende:
        nr, sitzung = _ticket(grund), _SITZUNG.search(grund)
        if nr is not None and sitzung:
            zustand = sitzungen.get(sitzung[1], {}).get("state")
            # Ohne bekannten Zustand weder "arbeitet" noch "ruht" behaupten.
            (arbeiten if zustand in ot.ERREICHBARE_ZUSTAENDE else ruhen if zustand == "done" else offen).add(nr)
        elif nr is not None and grund.startswith("Bau-Graph laeuft"):
            bauten.add(nr)
        else:
            uebrige.append(grund)
    belegt, programme, einzeln, verdeckt = arbeiten | ruhen | offen | bauten, {}, [], False
    for grund in uebrige:
        nr, prozess = _ticket(grund), _HALTER.search(grund) or _ELTERN.search(grund)
        if nr in belegt and (prozess or grund.startswith("OpenCode hat ")):
            verdeckt = True
        elif nr is not None and prozess:
            programme.setdefault(nr, set()).add(int(prozess[1]))
        else:
            einzeln.append(_satz(grund))
    ruhen -= arbeiten
    offen -= arbeiten | ruhen
    arten = []
    if arbeiten:
        arten.append("Chats, die noch arbeiten, bitte warten: %s" % _tickets(arbeiten))
    if ruhen:
        arten.append("Chats, die ruhen und zu sein müssen, %s: %s" % (_in_tickets(ruhen), _tickets(ruhen)))
    if offen:
        arten.append("Offene Chats, die zu sein müssen, %s: %s" % (_in_tickets(offen), _tickets(offen)))
    if bauten:
        arten.append("Laufende Bauten %s, bitte warten: %s" % (_in_tickets(bauten), _tickets(bauten)))
    if programme:
        arten.append("Programme in Tickets ohne offenen Chat, bitte beenden: %s" % ", ".join(
            "#%d (Nummer %s)" % (nr, ", ".join(str(p) for p in sorted(programme[nr]))) for nr in sorted(programme)))
    if verdeckt:
        arten.append("Weitere Programme in Tickets mit offenem Chat oder laufendem Bau enden mit ihm; der nächste "
                     "Start sieht neu nach.")
    return arten, einzeln


class Fenster:
    def __init__(self, naht, zurueck):
        self.n, self.zurueck = naht, zurueck
        self.nach = "alt" if zurueck else "neu"
        self.geaendert = False
        sicherung = self.sicherung = Path(sm.neuer_ort("_sicherung"))
        self.vorzustand_datei = sicherung / "umzug_fenster.json"
        self.orca_datei = sicherung / "orca_vor_umzug.json"
        self.protokoll = sm.Protokoll(str(sicherung / "umzug_fenster.log"))
        self.vor = None
        self.herz = "unverändert"           # Ergebnis fuer die Schlussmeldung; "an" nur nach Exit 0
        self.codex_offen = None             # Warnung am Ende, wenn Schritt 7 gescheitert ist
        self.rc = None                      # Exit des letzten Befehls, auch wenn danach Strg+C anhaelt
        self.notfall = None                 # (Projekt, Reparatur-Befehl) eines gescheiterten `umbenennen`
        self.abweichung = None              # dessen Befehl mit `--abweichung-bestaetigt`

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
            raise Halt("Ich finde den Projektordner %s nicht eindeutig. Bitte in der Sitzung melden (%s / %s)."
                       % (projekt, alt, neu))
        return da[0]

    def umzug(self, projekt):
        alt, neu = self.paar(projekt)
        return sm.Umzug(projekt, self.nach, alt, neu, self.steht(projekt), sm.lies_journal(projekt))

    def skript(self, name, *args):
        """Aufruf eines Skripts aus dem Projektordner ks-bau, dort wo er jetzt steht."""
        return [sys.executable, str(Path(self.steht(CODE)) / "scripts" / name), *args]

    def lauf(self, argv):
        """(Exit, Ausgabe) eines Befehls. Die Ausgabe steht im Protokoll; nur wenn er scheitert, stehen
        ihre letzten Zeilen (bei `umbenennen` Fehler und Gruende) auch auf dem Schirm. Strg+C setzt
        solange nur einen Merker; angehalten wird erst nach dieser Auswertung."""
        def merke(text):
            for zeile in text.splitlines():
                self.protokoll.zeile("    " + zeile)

        def strg_c(*_):
            self.n.abgebrochen = True

        self.rc, self.n.abgebrochen = None, False
        vorher = signal.signal(signal.SIGINT, strg_c)
        try:
            rc, text = self.n.kind(argv, self.sag, merke)
            self.rc = rc
            zeilen = text.splitlines()
            if "umbenennen" in argv:
                self.merke_wege(argv, rc, zeilen)
            if rc != 0:
                self.zeige_fehler(argv, zeilen)
        finally:
            signal.signal(signal.SIGINT, vorher)
        if self.n.abgebrochen:
            raise KeyboardInterrupt
        return rc, text

    def zeige_fehler(self, argv, zeilen):
        self.sag("Ein Befehl ist gescheitert. Das steht dazu:")
        letzte = zeilen[-FEHLER_ZEILEN:]
        if "umbenennen" in argv:
            wichtig = {i for i, z in enumerate(zeilen) if z.startswith(("FEHLER", "ABBRUCH"))}
            gruende = [z.partition(": Grund: ")[2] for z in zeilen if ": Grund: " in z]
            if gruende:
                arten, einzeln = _zusammenfassung(gruende, self.n.sitzungen())
                letzte = [zeilen[i] for i in sorted(wichtig)] + arten + einzeln
            else:
                ende = [i for i, z in enumerate(zeilen) if not z.startswith(UMZUG_STUMM)][-UMZUG_ZEILEN:]
                letzte = [zeilen[i] for i in sorted(wichtig.union(ende))]
        for zeile in letzte:
            sm.sag("    " + zeile)          # steht schon im Protokoll
        self.sag("Alles steht im Protokoll: %s" % self.protokoll.pfad)

    def merke_wege(self, argv, rc, zeilen):
        """Was Hans nach einem gescheiterten `umbenennen` vor "Weiter" eingeben muss."""
        if rc == 0:
            self.notfall = self.abweichung = None
            return
        for zeile in zeilen:
            treffer = _NOTFALL.match(zeile)
            if treffer and "--projekt" in argv:
                self.notfall = (argv[argv.index("--projekt") + 1], treffer[1])
            if "--abweichung-bestaetigt" in zeile and sm.AUFRUF in zeile:
                skript = 'python "%s"' % (Path(self.n.skripte) / "ks_struktur_migration.py")
                self.abweichung = skript + zeile[zeile.index(sm.AUFRUF) + len(sm.AUFRUF):]

    def verweise_fertig(self, projekt):
        try:
            journal = sm.lies_journal(projekt)
            return journal["nach"] == self.nach and journal["schritte"]["verweise"] == sm.FERTIG[self.nach]
        except Exception:  # noqa: BLE001 - ohne lesbares Journal gilt: nicht fertig
            return False

    def muss(self, argv, was):
        if self.lauf(argv)[0] != 0:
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
            raise Halt("Die Aufgabenliste von Windows ist nicht lesbar (%s)." % fehl[:200])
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
        """Herzschlag (samt Nachzug und Terminal) und Sammler: sie haelt das Skript selbst an. Ohne
        Windows-Aufgabe kennt es das Terminal nicht und kann es nicht schliessen: dann zaehlt es als Hindernis."""
        mit_aufgabe = self.herzschlag()[1] is not None
        pids = set(self.sammler())
        eintraege = {pid: (name, eltern) for pid, name, eltern in self.n.prozesse()}
        for pid, _, befehl in self.n.aussen.prozesse()[0]:
            if not (hu._herzschlag_art(befehl) or hu._ist_nachzug(befehl)):
                continue
            pids.add(pid)
            eltern = eintraege.get(pid, ("", None))[1]
            while mit_aufgabe and eltern in eintraege and eintraege[eltern][0] in SHELLS and eltern not in pids:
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
        self.sag("Bei vielen Ordnern dauert das etwa zwei Minuten.")
        ort = os.environ.get("KS_SYSTEM_ORT", "").strip()
        dauerhaft = (self.n.aussen.dauerhaft("KS_SYSTEM_ORT") or "").strip()
        liste = []
        if not dauerhaft or not hu._gleich(dauerhaft, ort):
            liste.append("In diesem Fenster gilt ein anderer Hauptordner als der gespeicherte. Bitte ein neues "
                         "Fenster öffnen (KS_SYSTEM_ORT).")
        haupt = self.steht(CODE)
        if self.n.git("symbolic-ref", "--short", "HEAD", cwd=haupt).stdout.strip() != "main":
            liste.append("Der Projektordner ks-bau steht nicht auf dem Hauptstand (main).")
        if self.n.git("--no-optional-locks", "status", "--porcelain", cwd=haupt).stdout.strip():
            liste.append("Im Projektordner ks-bau liegen ungesicherte Änderungen.")
        eigene, gruende = self.eigene_pids(), []
        for projekt in (CODE, PAPIER):
            u = self.umzug(projekt)
            # Der Schalter sagt nur, wo NEUE Ticket-Ordner entstehen: der Rueckweg braucht ihn nicht. Bei
            # halbem Umzug ist er nicht verlaesslich messbar; `umziehen` verlangt danach "neu".
            halb = u.journal is not None and sm.umzug_halb(projekt, u.journal["nach"])
            wort = "neu" if self.zurueck or halb else self.n.lage(projekt)
            if wort != "neu":
                liste.append('Der Schalter für neue Ticket-Ordner von %s steht auf "%s" statt "neu". Zuerst '
                             'diesen Befehl eingeben: python "%s" umstellen --projekt %s --ja-echt'
                             % (projekt, wort, Path(self.n.skripte) / "ks_struktur_migration.py", projekt))
            if u.steht != u.quelle or u.baeume_offen:
                continue                    # schon am Ziel oder halb: `umbenennen` setzt selbst fort
            gruende += self.n.messe(u, self.bekannt(), self.sag)
        eigene |= self.eigene_pids()        # die Messung dauert; ein neuer Takt ist auch "eigen"
        offen = []
        for grund in dict.fromkeys(gruende):
            halter = _HALTER.search(grund)
            if not (halter and int(halter[1]) in eigene):
                offen.append(grund)
        sitzungen = self.n.sitzungen()
        arten, einzeln = _zusammenfassung(offen, sitzungen)
        liste = arten + liste + einzeln
        datei = self.n.sammler_pid(haupt)
        liste += ["Ein Sammler läuft, den dieses Skript nicht anhalten kann (Nummer %d). Bitte beenden." % pid
                  for pid in self.sammler() if pid != datei]
        liste += ["Codex läuft noch (Nummer %d). Bitte beenden." % pid for pid in self.codex()]
        if not os.environ.get("LF_BASIC", "").strip() and (self.sammler() or self.vorzustand().get("sammler")):
            self.sag("ACHTUNG: In diesem Fenster fehlt eine Einstellung, ohne die sich der Sammler nicht wieder "
                     "einschalten lässt (LF_BASIC).")
        if liste:
            # Vor dem "ja" schreibt das Skript nur dieses Protokoll und die Liste der offenen Chats.
            self.protokoll.beginne()
            for grund in offen:
                self.protokoll.zeile("Grund: " + grund)
            self.sag("Das steht noch im Weg. Ich habe nichts verändert:")
            for zeile in liste:
                self.sag("  - " + zeile)
            chats = self.chatliste(offen, sitzungen)
            if chats:
                self.sag("Welche Chats offen sind (zum Wiederöffnen), steht in: %s" % chats)
            self.sag("Alles Technische steht im Protokoll: %s" % self.protokoll.pfad)
            return False
        return True

    def chatliste(self, gruende, sitzungen):
        """Schreibt die offenen Chats, je Zeile einer, nach Ticket sortiert; der Pfad oder None."""
        chats = []
        for grund in gruende:
            treffer = _SITZUNG.search(grund)
            if treffer:
                chat = sitzungen.get(treffer[1], {})
                nr = _ticket(grund)
                titel = " ".join(str(chat.get("title") or "ohne Titel").split())
                chats.append(((nr is None, nr or 0, treffer[1]), "\t".join(
                    ("ohne Ticket" if nr is None else "#%d" % nr, titel, treffer[1],
                     chat.get("state") or "Zustand unbekannt"))))
        if not chats:
            return None
        ziel = self.sicherung / ("offene_chats_%s.txt" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text("".join(zeile + "\n" for _, zeile in sorted(chats)), encoding="utf-8")
        return ziel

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
            # Ab hier liest Schritt 10, was `umbenennen` offen gelassen hat, auch ueber einen zweiten Start.
            stand["protokoll_ab"] = os.path.getsize(self.protokoll.pfad) if os.path.exists(self.protokoll.pfad) else 0
            sm.schreib_json(str(self.vorzustand_datei), stand, "umzug_fenster")
        self.vor = self.vorzustand()

    def herzschlag_aus(self, kopf="Schritt 3: Ich schalte den Herzschlag aus und warte, bis er fertig ist."):
        werkzeug, xml = self.herzschlag()
        if xml is None and not werkzeug.herzschlag_prozesse()[0]:
            self.sag("Schritt 3: Auf diesem Rechner gibt es keinen Herzschlag. Übersprungen.")
            return
        self.sag(kopf)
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
                raise Halt("Der Projektordner %s ist nicht fertig umgezogen. Die Zeilen darüber nennen den Grund."
                           % projekt)
        if self.zurueck:                    # Massstab sind Platte und Journal, nicht der Schalter
            if not all(self.umzug(p).fertig for p in reihe):
                raise Halt("Nicht beide Projektordner stehen fertig am alten Ort.")
            return
        rc, aus = self.lauf([sys.executable, str(Path(self.n.skripte) / "ks_struktur_migration.py"), "pruefen"])
        if rc != 0 or not all(re.search(r"^%s: neu\b" % p, aus, re.M) for p in (CODE, PAPIER)):
            raise Halt('Nach dem Umzug steht nicht für beide Projekte "neu". Bitte in der Sitzung melden.')

    # --- Schritte 7 bis 10 ---
    def codex_haken(self):
        self.sag("Schritt 7: Ich stelle die Codex-Einstellungen auf den Ordner um.")
        if self.codex():
            raise Halt("Codex läuft. Bitte Codex beenden.")
        self.muss(self.skript("codex_haken_einrichten.py", "--schreiben"),
                  "Die Codex-Einstellungen ließen sich nicht umstellen.")

    def herzschlag_an(self):
        """Umgestellt wird nur, was vorher lief (Aufgabe an, Sperre frei); "an" heisst nur Exit 0 von
        `herzschlag_umstellen.py`, auch wenn dabei Strg+C kam; sonst geht er wieder ganz aus. Jeder andere
        Vorzustand wird nur wiederhergestellt."""
        aufgabe, gesperrt = self.vor["aufgabe"], self.vor["gesperrt"]
        if aufgabe == "keine" and not self.vor["laeuft"]:
            self.sag("Schritt 8: Auf diesem Rechner gibt es keinen Herzschlag. Übersprungen.")
            self.herz = "nicht eingerichtet"
            return
        umstellen = aufgabe == "an" and not gesperrt
        self.sag("Schritt 8: Ich %s." % ("schalte den Herzschlag wieder ein" if umstellen
                                         else "stelle den Herzschlag so ein wie vorher"))
        self.herz = "nicht bestätigt"
        self.muss(self.skript("herzschlag_dauer.py", "sperre", "an" if gesperrt else "aus"),
                  "Die Sperre des Herzschlags ließ sich nicht zurückstellen. Nicht bestätigt.")
        if umstellen:
            self.schalte(hu.AUFGABE, True)
            self.rc, bestaetigt = None, False
            try:
                self.lauf(self.skript("herzschlag_umstellen.py"))
            finally:                                # auch bei Strg+C zaehlt der Exit des Befehls
                bestaetigt = self.rc == 0
                if bestaetigt:
                    self.herz = "an"
                else:
                    self.herzschlag_aus("Der Herzschlag ist nicht bestätigt. Ich schalte ihn wieder aus.")
                    self.herz = ("AUS (Windows-Aufgabe ausgeschaltet, Sperre gesetzt; was die Zeilen darüber dazu "
                                 "sagen, ist überholt)")
            if not bestaetigt:
                raise Halt("Der Herzschlag ist nicht bestätigt.")
            return
        if aufgabe != "keine":
            self.schalte(hu.AUFGABE, aufgabe == "an")
        self.herz = ('wie vorher (Aufgabe %s, Sperre %s)%s. Bevor du ihn einschaltest, diesen Befehl eingeben: '
                     'python "%s"'
                     % ("nicht eingerichtet" if aufgabe == "keine" else aufgabe, "an" if gesperrt else "aus",
                        "; der laufende Herzschlag wurde beendet" if self.vor["laeuft"] else "",
                        self.skript("herzschlag_umstellen.py")[1]))
        self.sag("Herzschlag: %s" % self.herz)

    def dienste(self):
        """Sammler und Link-Dienst unabhaengig voneinander; was scheitert, wird am Ende gemeinsam gemeldet."""
        fehler = []
        if not self.vor["sammler"]:
            self.sag("Schritt 9: Der Sammler lief vorher nicht. Übersprungen.")
        else:
            self.sag("Schritt 9: Ich starte den Sammler wieder.")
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
        try:                                # Herzschlag und Dienste haengen nicht an Codex
            self.codex_haken()
        except Halt as exc:
            self.sag("%s Ich mache mit den übrigen Schritten weiter." % exc)
            self.codex_offen = ('ACHTUNG: Codex noch NICHT starten. Zuerst diesen Befehl eingeben (fehlt das Recht: '
                                'in einem Fenster "Als Administrator ausführen"): python "%s" --schreiben'
                                % self.skript("codex_haken_einrichten.py")[1])
        self.herzschlag_an()
        self.dienste()
        self.sag("Schritt 10: Fertig%s. Öffne als Erstes #4611." % (", bis auf Codex" if self.codex_offen else ""))
        self.handarbeit()
        listen = sorted(self.sicherung.glob("offene_chats_*.txt"))
        if listen:
            self.sag("Welche Chats beim letzten Fund offen waren, steht in: %s (ältere Listen liegen daneben)."
                     % listen[-1])
        # Nach ganzem Lauf nimmt der naechste neu auf; die alte Datei bleibt mit Zeitstempel liegen.
        self.vorzustand_datei.rename(self.vorzustand_datei.with_name(
            "umzug_fenster_%s.json" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
        return 1 if self.codex_offen else 0

    def handarbeit(self):
        """Was `umbenennen` seit Beginn dieses Umzugs an Handarbeit und Verlusten genannt hat."""
        try:
            with open(self.protokoll.pfad, "rb") as fh:
                fh.seek(self.vor.get("protokoll_ab", 0))
                zeilen = fh.read().decode("utf-8", errors="replace").splitlines()
        except OSError as exc:
            self.sag("Das Protokoll ließ sich nicht lesen (%s): %s" % (exc, self.protokoll.pfad))
            return
        kinder = [z.partition("     ")[2] for z in zeilen]          # Zeit, dann die eingerueckte Ausgabe
        punkte = []
        gesetzt = os.environ.get("KS_RUNNER_SPERRPFAD") or self.n.aussen.dauerhaft("KS_RUNNER_SPERRPFAD")
        if gesetzt and any("KS_RUNNER_SPERRPFAD" in z for z in kinder):
            punkte.append("Die Rechner-Einstellung KS_RUNNER_SPERRPFAD ist gesetzt. Zeigt sie noch auf den alten "
                          "Ordner, muss sie samt Schreibsperre umgestellt werden.")
        for treffer in filter(None, map(_VERLOREN.search, kinder)):
            punkte.append("Orca hat den Eintrag %s vergessen. Verloren: %s" % (treffer[1], treffer[2]))
        if not punkte:
            return
        self.sag("Das ist noch offen:")
        for punkt in dict.fromkeys(punkte):
            self.sag("  - " + punkt)
        self.sag("Die Sitzung #4611 zieht das nach. Alles dazu steht im Protokoll: %s" % self.protokoll.pfad)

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
        if self.notfall and not self.verweise_fertig(self.notfall[0]):
            self.sag("Die Git-Verweise können kaputt sein. Zuerst diesen Befehl eingeben, erst danach Weiter oder "
                     "Zurück: %s" % self.notfall[1])
        if self.abweichung:
            self.sag("Weiter:  zuerst %s" % self.abweichung)
            self.sag("         danach %s" % self.befehl(self.zurueck))
        else:
            self.sag("Weiter:  %s" % self.befehl(self.zurueck))
        self.sag("Zurück:  %s" % self.befehl(not self.zurueck))


def main(argv=None, naht=None) -> int:
    ap = argparse.ArgumentParser(description="Beide Projektordner umziehen (ruhiges Fenster).")
    ap.add_argument("--zurueck", action="store_true", help="den ganzen Weg zurück")
    a = ap.parse_args(argv)
    try:
        f = Fenster(Naht() if naht is None else naht, a.zurueck)
    except FEHLER as exc:
        sm.sag("ANGEHALTEN, nichts verändert. Bitte in der Sitzung melden (%s)." % exc)
        return 2
    try:
        return f.lauf_alles()
    except KeyboardInterrupt:
        f.halt_melden("Du hast mit Strg+C abgebrochen.")
    except Halt as exc:
        f.halt_melden(str(exc))
    except Exception as exc:  # noqa: BLE001 - Hans braucht auch dann Stand und Befehle
        f.halt_melden("Unerwarteter Fehler. Bitte in der Sitzung melden (%s: %s)." % (type(exc).__name__, exc))
    finally:
        f.sag(f.zustand())
        if f.codex_offen:
            f.sag(f.codex_offen)
    return 1 if f.geaendert else 2


if __name__ == "__main__":
    sys.exit(main())
