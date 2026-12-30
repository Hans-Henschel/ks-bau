#!/usr/bin/env python3
"""vortest_hook - Kleber zwischen pre-commit (Stufe `manual`) und den bestehenden Pruefern (GL-5 Landung 3, E8).

Die Vortest-Pruefreihe ist die Liste der `repo: local`-Hooks in `.pre-commit-config.yaml` (Stufe `manual`;
ruff und Grossdatei zusaetzlich `pre-commit`). Aufruf: `pre-commit run --hook-stage manual --from-ref <A> --to-ref <B> -v`.
Dieses Skript baut KEINEN Pruefer nach: es rechnet nur den Bereich aus `PRE_COMMIT_FROM_REF` und
`PRE_COMMIT_TO_REF` (von pre-commit gesetzt) in die Argumente der vorhandenen Pruefer um und ruft sie.

  python scripts/vortest_hook.py <pruefung>

  secret        scripts/ks_gate.py --msg-bereich <Basis>..<Kopf>      (Secret-Datei-Schutz, Kern-Budget; liest den Index)
  schrumpf      scripts/schrumpf_pruefung.py --bereich ...             (liest den Index)
  fenster       scripts/fenster_pruefung.py --bereich ...              (liest den Index)
  testlisten    scripts/testgate_klassen.py check
  schwer        scripts/testgate_klassen.py schwer --gegen <FROM_REF>
  integritaet   integrity_check.py --check                             (laeuft auf beiden Wegen)
  sperren       scripts/sperren_abgleich.py                            (Verzeichnis gegen Durchsetzer; ks-gate
                faehrt im Pruefzweig die Kopie aus origin/main, hier laeuft die Fassung des Zweigs)
  docwacht      Docwacht (Moment abschluss) auf die geaenderten Baupläne
  papier-check  scripts/papier_check.py --gate auf die geaenderten Papiere unter docs/
  befund-schutz scripts/befunde_schutz.py --ohne-tests                 (Test-Anteil bleibt in ks-papier)
  gitleaks      gitleaks git --redact --log-opts=<Basis>..<Kopf> .
  testliste     Testlisten-Vergleich (E14): nur wenn der PR Tests entfernt/umbenennt, sonst "uebersprungen"
  kerntest      pytest <KERNTEST> -q -p no:cacheprovider      (nur wenn AGENTS.md im Bereich geaendert ist)
  bestand       Benutzerpfade/UTF-8 nur auf A/C/M/R im Bereich; danach ein serieller pytest-Lauf, -m bestand

Bestands-Tests (#5578): Wert | Quelle | Folge:
  Hook 22,06 s, ganze Reihe 52,85 s | gemessen in kalter-stern (22 markierte Tests), Lauf 51706816060
  auf eigenem Runner bei 58 % Last | ks-bau (11 Tests, 2026-12-28 lokal): Hook 16,8 s mit Start, davon
  pytest 9,6 s; ganze Reihe auf GitHub-Rechnern (Lauf 52275774747) Pruefschritte 8,2 und 14,7 s; mit
  bestand (Lauf 52280041075) 21,11 s, davon bestand 10,89 s. Seit #5809 12 Tests (Zaehler-Stand
  dazu): Hook lokal vorher 35 und 21 s, nachher 24 und 21 s. Grenze 60 s (Hans 2026-11-24, vortest_zeiten.GRENZE_S); ein
  neuer Bestands-Test muss das einhalten. Seriell, ein Prozess, kein -n; kein Laufzeit-Tor.
  In ks-bau ruft ks-vortest.yml die Vortest-Reihe an jedem Antrag aus diesem Repo auf. Von Hand: PRE_COMMIT_FROM_REF und PRE_COMMIT_TO_REF setzen, dann
  `python -X utf8 scripts/vortest_hook.py bestand`.
  Die zwei dateiweisen Suchen pruefen nur geaenderte/neue/umbenannte Dateien, keine zweite Suchlogik;
  danach immer -m bestand. Unveraenderte Altlasten und neue Regeln der Suchfunktionen prueft weiter
  die volle Warteschlange.
  --durations=15 | Bau-Auftrag #5578 | die 15 teuersten Testphasen sichtbar, keine Auswahlgrenze.
  Textsuche mark.bestand statt Collect der ganzen Reihe | Messung #5578 in kalter-stern: Collect rund 48 s | nur markierte
  Dateien aus testgate_klassen.bau_auswahl sammeln (Datei-Quarantaene gilt auch hier); die Auswahl
  liest nur Listen und Dateinamen, keine Testinhalte. Keine Datei oder pytest Exit 5 ist HookFehler,
  nie stilles Gruen.

Testlisten-Vergleich (GL-5 E14, Hans 2026-11-25 "ja"): Vorfilter `ci_testliste_vergleich.testliste_verdacht` (dieselbe
  Regel wie `ticket_sitzung._testliste_verdacht`: Status D/R unter tests/ oder entfernte Zeile `def test_`); ohne Verdacht
  "uebersprungen" + Exit 0. Mit Verdacht: Wegwerf-Baum der Basis (`git -c core.longpaths=true worktree add --detach`,
  Loesung aus ks-tests-pc.yml, Filename-too-long), je Seite Auswahl (`testgate_klassen.bau_auswahl`) und
  `pytest --collect-only -q --assert=plain` GLEICHZEITIG, dann `ci_testliste_vergleich.main` mit den `Test-entfernt:`-
  Trailern aus Basis..Kopf. Der Kopf-Stand ist der Arbeitsbaum (im Job: Index = Kopf nach `git reset --soft`).
  Wert | Quelle | Folge: (a) rot 63-155 s, (b) gruen 65,7 s, (c) uebersprungen 0,39 s | Klon-Messung 2026-11-25 | ueber 60 s
    nur bei Verdacht (wenige PRs), laut ausgewiesen; merge-base-, Vorfilter-, Baum- und Collect-Ausfaelle
    sowie Vergleichs-Code 3 warnen mit Exit 0. Leere Listen melden mit ::warning:::
    pytest Exit 5 auf einer Seite bleibt Exit 1, auch neben einem Sammel-Fehler der anderen Seite;
    ohne Node-IDs trotz erfolgreichem Sammeln endet der Vergleich mit Exit 2.
    Test ohne Abmeldung oder ungueltige Zeile bleibt Exit 1 mit ::warning::.
    Alle anderen Rueckgabecodes bleiben unveraendert; in ks-bau melden testliste und testlisten
    im weichen pre-commit-Schritt, ohne anzuhalten. `testgate_klassen.py auswahl` bleibt hart.

Kern-Test (Hans 2026-11-25, Chat #2683: "Wenn die agents.md geaendert wird, dann muss das in den Vortest rein."):
  Wert | Quelle | Folge
  Laufzeit 12 s | gemessen, 3 Laeufe 11,4-12,4 s (2026-11-25) | liegt unter der Aufnahme-Grenze von 60 s je Pruefschritt
  Ausloeser 25 von 346 PRs (7,2 %) | Auswertung der PRs, in denen AGENTS.md geaendert wurde | nur dann kostet der Schritt Zeit;
    der Hook hat `files` (Dateiname AGENTS.md) ohne `always_run`, pre-commit ueberspringt ihn sonst ("Skipped")
  Beleg | Anlass #789/U5-7 (AGENTS.md-Aenderung fuehrte ohne Kern-Test zu roten Laeufen) | die Ausnahme zur Regel
    "keine Testdatei in der Pruefreihe" gilt fuer diese Datei; #5578 nimmt schnelle Bestands-Tests zusaetzlich auf
  Pfad | `scripts/testgate_klassen.py` KERNTEST (nicht doppelt hartkodiert) | Umbenennung dort wirkt hier mit

Umgebung (Wert | Quelle | Folge):
  PRE_COMMIT_FROM_REF / PRE_COMMIT_TO_REF | pre-commit `run.py` (--from-ref/--to-ref) | fehlen sie:
    Hinweis-Pruefer warnen mit Exit 0, harte Pruefer enden mit Exit 1; kein stilles Gruen.
  KS_VORTEST_WEG=github | ks-vortest.yml in kalter-stern (Weg-Job) | wird von diesem Kleber NICHT mehr gelesen: Docwacht, papier_check
    und Befund-Schutz laufen auf beiden Wegen. Frueher meldeten sie hosted "uebersprungen: hosted" (Vermutung, dass
    `scripts/wurzeln.py` dort einen Laufwerks-Hauptordner verlangt); Messung E11 Phase B (Lauf 45504543941, hosted
    `windows-latest`, echte Papier-Aenderung): alle drei liefen wirklich und gruen, `wurzeln` scheiterte nicht.
  KS_GITLEAKS | ks-vortest.yml (Schritt "gitleaks laden") | Programmpfad; sonst `gitleaks` im PATH; fehlt es: Exit 1.

Index: Secret-Datei-Schutz, Schrumpf-Pruefung und Fenster-Verbot lesen den Index (`ks_gate.py staged_entries`,
`schrumpf_pruefung.py`, `fenster_pruefung.py lies_dateien`). Der Kleber prueft deshalb, dass HEAD die Abzweig-Basis
und der Index der Kopf (TO_REF) ist, sonst Ausfall mit dem Befehl `git reset --soft <Basis>`:
Secret und Schrumpf halten an, Fenster meldet den Ausfall als Warnung. Fenster-Funde bleiben hart.
Kleber-Ausfaelle der HINWEIS_PRUEFUNGEN warnen. Nur Code 3 von fenster, testlisten, schwer,
 testliste, secret, integritaet, docwacht, papier-check und befund-schutz wird zur Warnung mit Exit 0; jeder andere Kindprozess-Code
 bleibt unveraendert. Kleber-Ausfaelle von secret und integritaet bleiben hart.
Jede Ausfall-Warnung steht als Actions-Annotation und, wenn gesetzt, in GITHUB_STEP_SUMMARY.
Formfunde von docwacht (2), papier-check (2), befund-schutz (4): eine Annotation,
alle Ausgabezeilen im Summary; _lauf erhaelt den Pruefernamen ausdruecklich.
Funde von testliste/testlisten: eine Annotation mit Anzahl, alle Befund-Zeilen im Summary;
bei testliste zusaetzlich die Abmelde-Zeilen. Die vollstaendigen Details bleiben auch im Log.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKRIPTE = Path(__file__).resolve().parent
REPO = SKRIPTE.parent
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))

from ci_meldung import ausfall_warnung  # noqa: E402, F401

_IMPORT_FEHLER = None
try:
    from start_hilfe import verborgen_kwargs  # noqa: E402
except Exception as exc:
    # Auch ein Laufzeitfehler beim Laden gehoert an dieselbe Prozessgrenze in main().
    _IMPORT_FEHLER = exc

# Kleber-Ausfaelle dieser Pruefer melden; Kindprozess-Codes bleiben unveraendert.
# In ks-bau melden testlisten/schwer im weichen pre-commit-Schritt auch Funde.
HINWEIS_PRUEFUNGEN = ("fenster", "testlisten", "schwer", "docwacht", "papier-check", "befund-schutz")
# testliste: nur TestlistenAusfall wird hier Exit 0; andere Codes meldet der weiche CI-Schritt.
INDEX_PRUEFUNGEN = ("secret", "schrumpf", "fenster")
DOCWACHT_ABSCHNITT = """import sys
import traceback
sys.path.insert(0, 'scripts')
try:
    import docwacht_bauplan_waechter as w
    erg, zeilen = w.docwacht_tor(sys.argv[1:], 'abschluss', schreiben=False)
    print('\\n'.join(zeilen))
    code = {'weiter': 0, 'nicht_geprueft': 3}.get(erg, 1)
    if erg == 'weiter' and zeilen and zeilen[-1].startswith(w.MELDE_PRAEFIX):
        code = 2
except Exception:
    traceback.print_exc(file=sys.stderr)
    code = 3
sys.exit(code)
"""

# Eine gemeinsame Stelle fuer Fundmeldungen; keine zweite Pruefung/kein Prozess.
PAPIER_FUNDE = {"docwacht": 2, "papier-check": 2, "befund-schutz": 4}


class HookFehler(Exception):
    """Aufruf oder Umgebung unbrauchbar: Hinweis-Pruefer warnen, harte enden mit 1; nie still."""


class TestlistenAusfall(HookFehler):
    """Benannter Ausfall: nur testliste darf damit warnend weiterlaufen."""


def detail_ausgabe(text, *, file=None, end="\n"):
    """UTF-8-Details auch an Nicht-UTF-8-Konsolen unveraendert ausgeben."""
    stream = sys.stdout if file is None else file
    if hasattr(stream, "buffer"):
        stream.flush()
        stream.buffer.write((text + end).encode("utf-8"))
        stream.buffer.flush()
    else:
        # Text-Senken ohne Byte-Strom (z.B. StringIO) behalten Unicode direkt.
        print(text, file=stream, end=end, flush=True)


def _ausfall_code(name, rc, *, details=None):
    if rc == 3:
        if name == "secret":
            ausfall_warnung("secret: nur Kern-Budget-Pruefung ausgefallen; "
                            "Pruefung auf Zugangsdaten-Dateien gelaufen; haelt nicht an")
        else:
            ausfall_warnung("%s: Pruefung nicht pruefbar; haelt nicht an" % name,
                            details=details)
        return 0
    return rc


def _lauf(befehl, repo=REPO, *, pruefer=None):
    """Ein Kindprozess ohne Fenster; Ausgabe durchreichen, Papier-Ausfall 3 warnend zu 0.
    Fund-Codes und alle anderen Rueckgaben bleiben unveraendert."""
    p = subprocess.run(befehl, cwd=str(repo), stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", **verborgen_kwargs())
    if p.stdout:
        detail_ausgabe(p.stdout, end="")
    if p.stderr:
        detail_ausgabe(p.stderr, end="")
    sys.stdout.flush()
    # W13-C1b E5: vorhandene check-Ausgabe lesen, kein zweiter Prozess/Pruefer.
    if befehl[-2:] == ["scripts/testgate_klassen.py", "check"] and p.returncode == 2:
        zeilen = (p.stdout + p.stderr).splitlines()
        summe = next((z.removeprefix("Summe Befunde: ") for z in zeilen
                      if re.fullmatch(r"Summe Befunde: [0-9]+", z)), None)
        # Fataler Eingabe-Befund hat keine Summe; Code 2 bezeichnet dann einen Befund.
        ausfall_warnung("testlisten: %s Befund(e); Details in der Job-Zusammenfassung"
                        % (summe if summe is not None else "1"), details=zeilen)
    if pruefer is not None and p.returncode == PAPIER_FUNDE[pruefer]:
        ausfall_warnung("%s: Formfund; haelt nicht an; Details in der Job-Zusammenfassung" % pruefer,
                        details=(p.stdout + p.stderr).splitlines())
    if pruefer is not None:
        return _ausfall_code(pruefer, p.returncode, details=(p.stdout + p.stderr).splitlines())
    return p.returncode


def _git(*args):
    p = subprocess.run(["git", *args], cwd=str(REPO), stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", **verborgen_kwargs())
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def bereich():
    """(von, kopf, basis): FROM_REF, TO_REF und die Abzweig-Basis (git merge-base)."""
    von = os.environ.get("PRE_COMMIT_FROM_REF", "")
    kopf = os.environ.get("PRE_COMMIT_TO_REF", "")
    if not von or not kopf:
        raise HookFehler("PRE_COMMIT_FROM_REF/PRE_COMMIT_TO_REF fehlen: nur ueber `python -m pre_commit run "
                         "--hook-stage manual --from-ref <A> --to-ref <B>` aufrufen")
    try:
        rc, basis, fehler = _git("merge-base", von, kopf)
    except OSError as exc:
        raise TestlistenAusfall("Abzweig-Basis merge-base nicht bestimmbar: %s" % exc) from exc
    if rc != 0 or not basis:
        raise TestlistenAusfall("Abzweig-Basis merge-base(%s, %s) nicht bestimmbar: %s" % (von, kopf, fehler))
    return von, kopf, basis


def index_pruefen(kopf, basis):
    """HEAD muss die Basis, der Index der Kopf sein (wie `git reset --soft <Basis>` im Job ks-gate)."""
    rc, kopf_sha, fehler = _git("rev-parse", "--verify", "%s^{commit}" % kopf)
    if rc != 0:
        raise HookFehler("TO_REF %s nicht lesbar: %s" % (kopf, fehler))
    rc, head, fehler = _git("rev-parse", "--verify", "HEAD")
    if rc != 0:
        raise HookFehler("HEAD nicht lesbar: %s" % fehler)
    rc_diff, _, _ = _git("diff", "--cached", "--quiet", kopf_sha)
    if head != basis or rc_diff != 0:
        raise HookFehler(
            "Index nicht hergestellt: HEAD muss die Abzweig-Basis %s sein und der Index der Kopf %s "
            "(HEAD ist %s). Schrumpf-Pruefung, Fenster-Verbot und Secret-Datei-Schutz lesen den Index, "
            "ein leerer Index waere ein stilles Gruen. Abhilfe: `git reset --soft %s` (in einem Wegwerf-Ordner) "
            "und TO_REF als SHA %s uebergeben." % (basis, kopf_sha, head, basis, kopf_sha))


def geaenderte_dateien(basis, kopf):
    """(Status, neuer Pfad) fuer A/C/M/R im vorhandenen Bereich; Git-Fehler sind laut."""
    rc, aus, fehler = _git("--no-optional-locks", "-c", "core.quotePath=false", "diff", "--name-status", "-z",
                           "--find-renames=100%", "--diff-filter=ACMR", "%s..%s" % (basis, kopf))
    if rc != 0:
        raise HookFehler("Diff %s..%s nicht lesbar: %s" % (basis, kopf, fehler))
    felder = iter(aus.split("\0"))
    dateien = []
    for status in felder:
        if not status:
            continue
        pfad = next(felder)
        if status[0] in "CR":
            pfad = next(felder)
        dateien.append((status, pfad))
    return dateien


def geaenderte_papiere(basis, kopf):
    """(Baupläne, Papiere unter docs/) fuer A/C/M/R; inhaltsgleiche Verschiebung R100 ausgenommen."""
    import papier_pfade
    angefasst = [pfad for status, pfad in geaenderte_dateien(basis, kopf) if not status.startswith("R")]
    md = [z for z in angefasst if z.lower().endswith(".md")]
    plaene = [f for f in md if papier_pfade.ist_papier_bauplan(f.replace("\\", "/"))]
    docs = [f for f in md if f.startswith("docs/")]
    return plaene, docs


def _py(*args, pruefer=None):
    return _lauf([sys.executable, "-X", "utf8", *args], pruefer=pruefer)


def kerntest():
    """Kern-Test bei geaenderter AGENTS.md (Hans 2026-11-25); der Pfad kommt aus `testgate_klassen.KERNTEST`."""
    import testgate_klassen
    return _py("-m", "pytest", testgate_klassen.KERNTEST, "-q", "-p", "no:cacheprovider")


def bestand(repo=REPO):
    """Dateiweise Suchen nur auf Aenderungen, danach immer die markierten Tests (#5578)."""
    import testgate_klassen
    import worker_neuerungen

    repo = Path(repo)
    _von, kopf, basis = bereich()
    geaendert = [pfad for _status, pfad in geaenderte_dateien(basis, kopf)]
    funde = testgate_klassen.finde_benutzerpfade(repo, dateien=geaendert)
    funde.extend("%s: nicht UTF-8" % p for p in worker_neuerungen.nicht_utf8_dateien(repo, dateien=geaendert))
    for fund in funde:
        print(fund)
    try:
        dateien = [pfad for pfad in testgate_klassen.bau_auswahl(repo)
                   if "mark.bestand" in (repo / pfad).read_text(encoding="utf-8-sig")]
    except testgate_klassen.ListenFehler as exc:
        raise HookFehler("Bestands-Auswahl nicht bildbar: %s" % exc) from exc
    except (OSError, UnicodeError) as exc:
        raise HookFehler("Bestands-Auswahl nicht lesbar: %s" % exc) from exc
    if not dateien:
        raise HookFehler("keine Testdatei mit mark.bestand gefunden")
    rc = _lauf([sys.executable, "-X", "utf8", "-m", "pytest", *dateien, "-m", "bestand", "-q",
                "-p", "no:cacheprovider", "--durations=15"], repo=repo)
    if rc == 5:
        raise HookFehler("keine Bestands-Tests ausgewaehlt (pytest Exit 5); mark.bestand pruefen")
    return rc or int(bool(funde))


def testliste_vergleich(basis, kopf, repo=REPO):
    """E14: Vergleich `basis..kopf` nur bei Verdacht; leere Sammlung warnt bei gleichem Code.

    Andere Sammel-Fehler sind Ausfaelle. Git-Startfehler beim Aufraeumen warnen,
    ohne das vorherige Vergleichs-Ergebnis oder dessen Ausnahme zu verdecken.
    """
    import ci_testliste_vergleich
    import testgate_klassen
    try:
        verdacht, fehler = ci_testliste_vergleich.testliste_verdacht(_git, basis, kopf)
    except OSError as exc:
        raise TestlistenAusfall("Testlisten-Vorfilter: %s" % exc) from exc
    if fehler:
        raise TestlistenAusfall("Testlisten-Vorfilter: %s" % fehler)
    if not verdacht:
        print("uebersprungen: kein entfernter/umbenannter Test")
        return 0
    try:
        tmp = Path(tempfile.mkdtemp(prefix="ks-testliste-"))
    except OSError as exc:
        raise TestlistenAusfall("Wegwerf-Baum nicht anlegbar: %s" % exc) from exc
    baum = tmp / "basis"
    angelegt = False
    prozesse = []
    handles = []
    try:
        # core.longpaths nur fuer diesen Aufruf | ks-tests-pc.yml Schritt Testlisten-Vergleich (2026-10-27 gemessen:
        # `worktree add` brach unter langem Temp-Ordner mit "Filename too long" ab) | ohne: Schritt rot.
        try:
            rc, _, fehler = _git("-c", "core.longpaths=true", "worktree", "add", "--detach", str(baum), basis)
        except OSError as exc:
            raise TestlistenAusfall("Arbeitsbaum fuer die Basis nicht anlegbar: %s" % exc) from exc
        if rc != 0:
            raise TestlistenAusfall("Arbeitsbaum fuer die Basis nicht anlegbar: %s" % fehler)
        angelegt = True
        listen = {}
        for seite, ordner in (("basis", baum), ("kopf", Path(repo))):
            try:
                auswahl = testgate_klassen.bau_auswahl(ordner)
            except testgate_klassen.ListenFehler as exc:
                raise HookFehler("Auswahl %s nicht bildbar: %s" % (seite, exc))
            auswahl_datei = tmp / ("testauswahl_%s.txt" % seite)
            liste = tmp / ("testliste_%s.txt" % seite)
            fehler_datei = tmp / ("testliste_%s.err" % seite)
            # Beide Collect-Laeufe gleichzeitig (W-TESTBAU-LAUF-1); Auswahlfehler oben bleiben HookFehler.
            try:
                auswahl_datei.write_text("\n".join(auswahl) + "\n", encoding="utf-8")
                handles.append(open(liste, "wb"))
                handles.append(open(fehler_datei, "wb"))
                p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "pytest", "--collect-only", "-q",
                                      "--assert=plain", "-p", "no:cacheprovider", "@%s" % auswahl_datei],
                                     cwd=str(ordner), stdin=subprocess.DEVNULL, stdout=handles[-2],
                                     stderr=handles[-1], **verborgen_kwargs())
            except OSError as exc:
                raise TestlistenAusfall("Collect %s nicht startbar: %s" % (seite, exc)) from exc
            prozesse.append((p, seite, liste, fehler_datei))
            listen[seite] = liste
        gescheitert = []
        leer = []
        for p, seite, liste, fehler_datei in prozesse:
            try:
                p.wait()
                if p.returncode == 5:
                    leer.append(seite)
                elif p.returncode != 0:
                    for h in handles:
                        h.flush()
                    aus = (liste.read_text(encoding="utf-8", errors="replace")
                           + fehler_datei.read_text(encoding="utf-8", errors="replace")).splitlines()
                    print("Collect %s gescheitert (pytest Exit %s):\n%s" % (seite, p.returncode, "\n".join(aus[-30:])))
                    gescheitert.append(seite)
            except OSError as exc:
                raise TestlistenAusfall("Collect %s gescheitert: %s" % (seite, exc)) from exc
        if leer:
            text = "Testliste leer: Collect %s hat keine Tests gefunden (pytest Exit 5)" % ", ".join(leer)
            ausfall_warnung("testliste: 1 Eingabe-Fehler; " + text)
            raise HookFehler(text)
        if gescheitert:
            raise TestlistenAusfall("Collect %s gescheitert" % ", ".join(gescheitert))

        def ausfall_melden(text):
            # Bekannte Verluste bis in Annotation und Job-Zusammenfassung mitnehmen.
            raise TestlistenAusfall(text)

        return ci_testliste_vergleich.main(["--repo", str(repo), "--basis", basis, "--kopf", kopf,
                                            "--basis-liste", str(listen["basis"]),
                                            "--kopf-liste", str(listen["kopf"])],
                                           ausfall_melden=ausfall_melden)
    finally:
        for p, *_ in prozesse:
            if p.poll() is None:
                p.kill()
                p.wait()
        for h in handles:
            h.close()
        if angelegt:
            try:
                rc, _, fehler = _git("-c", "core.longpaths=true", "worktree", "remove", "--force", str(baum))
            except OSError as exc:
                ausfall_warnung("Wegwerf-Baum %s nicht entfernt: %s" % (baum, exc))
            else:
                if rc != 0:
                    ausfall_warnung("Wegwerf-Baum %s nicht entfernt: %s" % (baum, fehler))
        shutil.rmtree(tmp, ignore_errors=True)
        if angelegt:
            # wie ks-tests-pc.yml (Schritt Testlisten-Vergleich): verwaiste Eintraege auch im Fehlerpfad raeumen
            try:
                _git("worktree", "prune")
            except OSError as exc:
                ausfall_warnung("Wegwerf-Baum-Verzeichnis nicht bereinigt: %s" % exc)


def pruefe(name):
    """Pruefung `name`: benannte Ausfaelle warnend zu 0, andere Exit-Codes unveraendert."""
    if name == "testlisten":
        return _ausfall_code(name, _py("scripts/testgate_klassen.py", "check"))
    if name == "integritaet":
        return _ausfall_code(name, _py("integrity_check.py", "--check"))
    if name == "sperren":
        return _py("scripts/sperren_abgleich.py")
    if name == "kerntest":
        return kerntest()
    if name == "bestand":
        return bestand()
    von, kopf, basis = bereich()
    if name in INDEX_PRUEFUNGEN:
        index_pruefen(kopf, basis)
    text = "%s..%s" % (basis, kopf)
    if name == "secret":
        return _ausfall_code(name, _py("scripts/ks_gate.py", "--msg-bereich", text))
    if name == "schrumpf":
        return _py("scripts/schrumpf_pruefung.py", "--bereich", text)
    if name == "fenster":
        return _ausfall_code(name, _py("scripts/fenster_pruefung.py", "--bereich", text))
    if name == "schwer":
        return _ausfall_code(name, _py("scripts/testgate_klassen.py", "schwer", "--gegen", von, "--repo", str(REPO)))
    if name == "testliste":
        return _ausfall_code(name, testliste_vergleich(basis, kopf))
    if name == "gitleaks":
        programm = os.environ.get("KS_GITLEAKS") or shutil.which("gitleaks")
        if not programm:
            raise HookFehler("gitleaks fehlt (KS_GITLEAKS nicht gesetzt, nicht im PATH)")
        return _lauf([programm, "git", "--redact", "--no-banner", "--verbose", "--log-opts=%s" % text, "."])
    if name == "befund-schutz":
        return _ausfall_code(name, _py("scripts/befunde_schutz.py", "--basis", basis, "--kopf", kopf, "--ohne-tests", pruefer=name))
    plaene, docs = geaenderte_papiere(basis, kopf)
    if name == "docwacht":
        if not plaene:
            print("Kein geaenderter Bauplan - nichts zu pruefen.")
            return 0
        return _ausfall_code(name, _lauf([sys.executable, "-X", "utf8", "-c", DOCWACHT_ABSCHNITT, *plaene], pruefer=name))
    if name == "papier-check":
        if not docs:
            print("Kein geaendertes Papier unter docs/ - nichts zu pruefen.")
            return 0
        import pfadliste
        with pfadliste.temp_liste(docs) as liste:
            return _ausfall_code(name, _py("scripts/papier_check.py", "--gate", "--files-from", liste, pruefer=name))
    raise HookFehler("unbekannte Pruefung %r" % name)


PRUEFUNGEN = ("secret", "schrumpf", "fenster", "testlisten", "schwer", "integritaet", "sperren",
              "docwacht", "papier-check", "befund-schutz", "gitleaks", "kerntest", "testliste", "bestand")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 1 or argv[0] not in PRUEFUNGEN:
        print("Aufruf: vortest_hook.py <%s>" % "|".join(PRUEFUNGEN), file=sys.stderr)
        return 1
    try:
        if _IMPORT_FEHLER is not None:
            raise _IMPORT_FEHLER
        return pruefe(argv[0])
    except Exception as exc:
        # Prozessgrenze: alle Import-/Laufzeitfehler des Klebers, nicht SystemExit/KeyboardInterrupt
        # und nicht die Rueckgabecodes der gestarteten Pruefer.
        text = ("vortest_hook %s: %s" % (argv[0], exc)).encode("ascii", "backslashreplace").decode("ascii")
        if argv[0] in HINWEIS_PRUEFUNGEN or (argv[0] == "testliste" and isinstance(exc, TestlistenAusfall)):
            ausfall_warnung("%s; nicht gelaufen, haelt nicht an" % text)
            return 0
        print(text, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
