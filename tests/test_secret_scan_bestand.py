"""SYS-REPO-RUNTIME-01 V4 — Abnahme des Bestands-Modus (secret_scan.py bestand).

Deckt die Abnahme-Tabelle S7 des Bauplans ab. Jeder Test haengt an genau einem
Gegencheck-Einwand oder an einer Plan-Zeile — der Bezug steht im Docstring, damit
spaeter nachvollziehbar bleibt, WARUM der Test existiert.

Kein Zugriff auf echte Worktrees: jeder Test baut sich ein eigenes Mini-Repo.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird secret_scan.py als echter Kindprozess gegen je ein eigenes Mini-Git-Repo (git-Aufrufe ueber die Prozessgrenze)",
    zustaendig="SYS-REPO-RUNTIME-01",
)

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKRIPT = os.path.join(WURZEL, "scripts", "secret_scan.py")
sys.path.insert(0, os.path.join(WURZEL, "scripts"))

import secret_scan  # noqa: E402

# Erfundener Schluessel im Format aws-access-key. Bewusst KEIN echtes Geheimnis.
TESTSCHLUESSEL = "AKIA" + "TESTONLY" + "ABCD1234"  # pragma: allowlist secret
PRAEFIX = "plan/temp_reports"


def _git(args, cwd):
    res = subprocess.run(["git"] + args, cwd=cwd, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 0, "git %s -> %s" % (" ".join(args), res.stderr)
    return res.stdout


def _repo(pfad, dateien):
    """Mini-Repo mit Startcommit. dateien: {relpfad: bytes|str}."""
    os.makedirs(pfad, exist_ok=True)
    _git(["init", "-q"], pfad)
    _git(["config", "user.email", "t@t"], pfad)
    _git(["config", "user.name", "t"], pfad)
    for rel, inhalt in dateien.items():
        voll = os.path.join(pfad, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(voll), exist_ok=True)
        modus = "wb" if isinstance(inhalt, bytes) else "w"
        with open(voll, modus, **({} if isinstance(inhalt, bytes)
                                  else {"encoding": "utf-8", "newline": "\n"})) as fh:
            fh.write(inhalt)
    _git(["add", "-A"], pfad)
    _git(["commit", "-qm", "start"], pfad)
    return pfad


def _lauf(tmp, bereiche, **extra):
    liste = os.path.join(str(tmp), "bereiche.txt")
    with open(liste, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(b.replace("\\", "/") for b in bereiche) + "\n")
    bericht = extra.pop("out", os.path.join(str(tmp), "bericht.tsv"))
    argv = ["bestand", "--bereiche", liste, "--out", bericht,
            "--pfad-praefix", extra.pop("praefix", PRAEFIX)]
    for k, v in extra.items():
        argv += ["--" + k.replace("_", "-"), v]
    res = subprocess.run([sys.executable, SKRIPT] + argv, cwd=bereiche[0],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    return res, bericht


def _lies(pfad):
    with open(pfad, encoding="utf-8") as fh:
        return fh.read()


# --------------------------------------------------------------------------
# S7 — praeparierte Testdatei wird gefunden, Wert taucht nirgends auf
# --------------------------------------------------------------------------

def test_praeparierte_datei_wird_gefunden_und_wert_bleibt_draussen(tmp_path):
    """Plan-Vorgabe: 'eine bewusst praeparierte Testdatei wird gefunden; die
    Ausgabe enthaelt den Wert NICHT'."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "harmlos\nAWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    res, bericht = _lauf(tmp_path, [repo])

    assert res.returncode == 2, res.stderr
    inhalt = _lies(bericht)
    assert "a.md" in inhalt
    assert "aws-access-key" in inhalt
    # Wert weder ganz noch maskiert (mask() gaebe 'AKIA...1234')
    assert TESTSCHLUESSEL not in inhalt
    assert TESTSCHLUESSEL[:4] + "..." not in inhalt
    assert TESTSCHLUESSEL not in res.stderr
    assert TESTSCHLUESSEL not in res.stdout


def test_fehlerweg_meldet_keinen_fundwert(tmp_path):
    """Gegencheck Runde 2 (gpt-5.6-sol): 'die Abnahme prueft nicht, dass auch
    Fehler- und Ausnahmeausgaben niemals Funddaten wiedergeben'."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    # Triage-Datei fehlt -> Abbruch NACH dem Einlesen der Bereiche
    res, _ = _lauf(tmp_path, [repo], triage=os.path.join(str(tmp_path), "gibt_es_nicht.tsv"))

    assert res.returncode == 1
    assert "ABBRUCH" in res.stderr
    assert TESTSCHLUESSEL not in res.stderr
    assert TESTSCHLUESSEL not in res.stdout


# --------------------------------------------------------------------------
# S6c — kein 'gruen, weil nichts geprueft wurde'
# --------------------------------------------------------------------------

def test_falsch_geschriebenes_praefix_bricht_ab(tmp_path):
    """Gegencheck Runde 2, selbst nachgemessen: `git ls-files -- <unsinn>` liefert
    0 Eintraege mit Erfolgs-Code. Ohne Riegel waere ein Tippfehler ein gruener Lauf."""
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/a.md": "harmlos\n"})
    res, _ = _lauf(tmp_path, [repo], praefix="plan/temp_reprots")

    assert res.returncode == 1
    assert "0 Eintraege" in res.stderr
    assert "0 Funde" not in res.stderr


def test_bereich_ohne_eintraege_bricht_ab(tmp_path):
    """Ein Bereich DESSELBEN Repos, der den Pruefbereich nicht hat, wird NICHT
    still uebersprungen. Bewusst ein echter Worktree — sonst greift schon die
    --git-common-dir-Pruefung und der 0-Eintraege-Riegel wuerde gar nicht getestet."""
    voll = _repo(str(tmp_path / "voll"), {PRAEFIX + "/a.md": "harmlos\n"})
    _git(["checkout", "-q", "-b", "ohne"], voll)
    _git(["rm", "-rq", PRAEFIX], voll)
    _git(["commit", "-qm", "ohne pruefbereich"], voll)
    _git(["checkout", "-q", "-"], voll)
    leer = str(tmp_path / "leer")
    _git(["worktree", "add", "-q", leer, "ohne"], voll)

    res, _ = _lauf(tmp_path, [voll, leer])

    assert res.returncode == 1
    assert "0 Eintraege" in res.stderr
    assert "0 Funde" not in res.stderr


def test_fremdes_repo_wird_abgewiesen(tmp_path):
    """S6a: die --git-common-dir-Pruefung belegt je Lauf, dass ein Bereich
    wirklich Arbeitskopie DESSELBEN Repos ist. Der Blob-Ansatz traegt sonst nicht."""
    eigen = _repo(str(tmp_path / "eigen"), {PRAEFIX + "/a.md": "harmlos\n"})
    fremd = _repo(str(tmp_path / "fremd"), {PRAEFIX + "/b.md": "harmlos\n"})
    res, _ = _lauf(tmp_path, [eigen, fremd])

    assert res.returncode == 1
    assert "ANDEREN Repo" in res.stderr


def test_kein_git_arbeitsbaum_bricht_ab(tmp_path):
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/a.md": "harmlos\n"})
    kein = tmp_path / "kein_repo"
    kein.mkdir()
    res, _ = _lauf(tmp_path, [repo, str(kein)])

    assert res.returncode == 1
    assert "kein Git-Arbeitsbaum" in res.stderr


# --------------------------------------------------------------------------
# S3 — immer_fenster: ein Fehlalarm darf keinen zerrissenen Treffer verdecken
# --------------------------------------------------------------------------

def test_scan_text_default_unveraendert():
    """Rueckwaerts-Vertraeglichkeit: ohne den neuen Schalter verhaelt sich
    scan_text() exakt wie bisher — der Fenster-Pass laeuft nur ohne Treffer."""
    text = "AWS_ACCESS_KEY_ID = %s\nAKIA\nTESTONLYABCD1234\n" % TESTSCHLUESSEL
    ohne = secret_scan.scan_text(text)
    assert all(not n.endswith("-split") for _, _, n, _ in ohne)


def test_immer_fenster_findet_zerrissenen_treffer_trotz_erstem_fund():
    """Gegencheck Runde 3 (gpt-5.6-sol), am Code bestaetigt (secret_scan.py:159
    'if not findings:'): ein Blob mit einem sichtbaren Fehlalarm uebersprang die
    Fenster-Pruefung komplett — nach Triage des Fehlalarms waere er gruen
    durchgelaufen, obwohl ein zerrissenes echtes Secret drinstand."""
    # Zeile 2 endet mit AKIA + 7 Zeichen, Zeile 3 liefert die fehlenden 9 —
    # zusammen genau die 16, die das Muster verlangt, mit Wortgrenze danach.
    text = ("AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL      # Zeilen-Treffer
            + "vorspann AKIA" + "SPLITON\n"                   # zerrissen ...
            + "ABCDEFGHI nachspann\n")                        # ... hier weiter
    ohne = secret_scan.scan_text(text)
    mit = secret_scan.scan_text(text, immer_fenster=True)

    assert not [n for _, _, n, _ in ohne if n.endswith("-split")]
    assert [n for _, _, n, _ in mit if n.endswith("-split")], \
        "immer_fenster=True muss den zerrissenen Treffer melden"


# --------------------------------------------------------------------------
# S4a — Binaerdateien
# --------------------------------------------------------------------------

def test_binaerdatei_wird_mitgeprueft_und_gezaehlt(tmp_path):
    """Gegencheck Runde 3: Modus 100644 beweist 'normale Datei', nicht Text.
    Gemessen: 42 PNG-Eintraege im echten Pruefbereich. Nicht ueberspringen,
    nicht abbrechen — mitpruefen und die Zahl sichtbar machen."""
    png = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
           b"tEXtComment\x00AWS_ACCESS_KEY_ID=" + TESTSCHLUESSEL.encode() + b"\x00\xff\xfe")
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/bild.png": png})
    res, bericht = _lauf(tmp_path, [repo])

    inhalt = _lies(bericht)
    assert "bild.png" in inhalt
    assert "# binaer_gelesen\t1" in inhalt
    assert TESTSCHLUESSEL not in inhalt


# --------------------------------------------------------------------------
# S6d / V4-E2 — Triage wird BELEGT, nicht behauptet
# --------------------------------------------------------------------------

def _triage(pfad, zeilen):
    with open(pfad, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\t".join(secret_scan.TRIAGE_SPALTEN) + "\n")
        for z in zeilen:
            fh.write("\t".join(z) + "\n")
    return pfad


def _erster_fund(bericht):
    for zeile in _lies(bericht).split("\n"):
        if zeile.startswith("#") or not zeile.strip() or zeile.startswith("bereich\t"):
            continue
        _b, _p, nr, klasse, blob = zeile.split("\t")
        return blob, nr, klasse
    raise AssertionError("kein Fund im Bericht")


def test_fehlalarm_mit_begruendung_gibt_gruen(tmp_path):
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    res, bericht = _lauf(tmp_path, [repo])
    assert res.returncode == 2
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "fehlalarm", "", "", "erfundener Testwert")])
    res2, bericht2 = _lauf(tmp_path, [repo], triage=t,
                           out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 0, res2.stderr
    assert "a.md" in _lies(bericht2), "Fund bleibt im Bericht, er blockiert nur nicht"


def test_fehlalarm_ohne_begruendung_bricht_ab(tmp_path):
    """S6d: eine Zeile ohne Grund ist ungueltig — sie gilt NICHT trotzdem."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "fehlalarm", "", "", "")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 1
    assert "Begruendung fehlt" in res2.stderr


def test_echt_ohne_aufloesung_bricht_ab(tmp_path):
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "", "", "ist echt")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 1
    assert "aufloesung" in res2.stderr


def test_geschwaerzt_ohne_beleg_bricht_ab(tmp_path):
    """V4-E2 (Hans 2026-08-05) gegen den Runde-4-Einwand: 'Ein Textfeld kann
    "erledigt" behaupten und die Archivierung freigeben'."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "geschwaerzt", "", "ist geschwaerzt")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 1
    assert "Behauptung, kein Nachweis" in res2.stderr


def test_geschwaerzt_mit_unsauberem_beleg_bleibt_rot(tmp_path):
    """Der Beleg muss existieren UND selbst fundfrei sein — sonst wandert das
    Geheimnis nur in die Ersatzfassung."""
    repo = _repo(str(tmp_path / "r"), {
        PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL,
        PRAEFIX + "/ersatz.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL,
    })
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    ersatz = _git(["rev-parse", "HEAD:" + PRAEFIX + "/ersatz.md"], repo).strip()

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "geschwaerzt", ersatz, "angeblich geschwaerzt")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 2
    assert "nicht fundfrei" in res2.stderr


def test_fremder_sauberer_blob_ist_kein_beleg(tmp_path):
    """Gegencheck-Runde 1 auf den CODE (gpt-5.6-sol), Blocker 1 — der schwerste:
    bis dahin genuegte IRGENDEIN existierender, fundfreier Blob als 'Beleg'. Die
    belastete Datei blieb unveraendert, der Lauf wurde trotzdem gruen. Der frueher
    hier stehende Gruen-Test schrieb genau diesen Fehler fest; er ist jetzt der
    Rot-Test."""
    repo = _repo(str(tmp_path / "r"), {
        PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL,
        PRAEFIX + "/irgendwas_sauberes.md": "voellig harmlos\n",
    })
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    fremd = _git(["rev-parse", "HEAD:" + PRAEFIX + "/irgendwas_sauberes.md"], repo).strip()

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "geschwaerzt", fremd, "angeblich erledigt")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 2, res2.stderr
    assert "ganz ersetzt statt geschwaerzt" in res2.stderr


def test_einzeiler_kann_nicht_durch_fremdtext_belegt_werden(tmp_path):
    """Eigener Fund beim Testlauf: der zeilenweise Abgleich allein liess bei einer
    EINZEILIGEN Datei jeden beliebigen Fremdtext durch (gleiche Zeilenzahl, die
    einzige abweichende Zeile ist zufaellig die Fundzeile). Deshalb wird die
    Fundzeile selbst gebunden."""
    repo, t = _mit_ersatz(tmp_path,
                          "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL,
                          "voellig harmlos\n")
    res, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 2
    assert "ganz ersetzt statt geschwaerzt" in res.stderr


def test_einzeiler_mit_echter_schwaerzung_wird_gruen(tmp_path):
    """Gegenprobe zum Test darueber — Gruen muss erreichbar bleiben."""
    repo, t = _mit_ersatz(tmp_path,
                          "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL,
                          "AWS_ACCESS_KEY_ID = <geschwaerzt>\n")
    res, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 0, res.stderr


def _mit_ersatz(tmp_path, original, ersatz_text, begruendung="Wert entfernt"):
    """Baut ein Repo mit belasteter Datei, legt eine Ersatzfassung als Blob an
    (ohne die belastete Datei anzufassen — sie bleibt auf der Loeschliste, genau
    wie der Bauplan es fuer 'geschwaerzt' vorsieht) und triagiert sie."""
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/a.md": original})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    ersatz = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=repo,
                            input=ersatz_text.encode("utf-8"),
                            capture_output=True).stdout.decode().strip()
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "geschwaerzt", ersatz, begruendung)])
    return repo, t


def test_geschwaerzte_ersatzfassung_wird_gruen(tmp_path):
    """Code-Gegencheck Runde 2 deckte auf, dass der erste Fix ein TOTES Gruen
    baute: er verlangte, dass die Fundstelle im Baum schon ersetzt ist — dann
    gibt es aber gar keinen Fund mehr, und die Regel greift nie. Ein
    unerreichbarer Gruen-Zustand ist derselbe Fehler wie ein falsches Gruen.
    Der Bauplan (1094-1099) meint: die Datei BLEIBT auf der Loeschliste, ins
    Archiv wandert eine bereinigte Fassung."""
    repo, t = _mit_ersatz(tmp_path,
                          "kopf\nAWS_ACCESS_KEY_ID = %s\nfuss\n" % TESTSCHLUESSEL,
                          "kopf\nAWS_ACCESS_KEY_ID = <geschwaerzt>\nfuss\n")
    res, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 0, res.stderr


def test_ersatz_der_fremde_zeilen_aendert_bleibt_rot(tmp_path):
    """Eine Schwaerzung fasst NUR die Fundstellen an. Alles andere ist ein
    anderer Text, der sich als Schwaerzung ausgibt."""
    repo, t = _mit_ersatz(tmp_path,
                          "kopf\nAWS_ACCESS_KEY_ID = %s\nfuss\n" % TESTSCHLUESSEL,
                          "GANZ ANDERS\nAWS_ACCESS_KEY_ID = <geschwaerzt>\nfuss\n")
    res, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 2
    assert "ohne Fund" in res.stderr


def test_ersatz_mit_anderer_zeilenzahl_bleibt_rot(tmp_path):
    repo, t = _mit_ersatz(tmp_path,
                          "kopf\nAWS_ACCESS_KEY_ID = %s\nfuss\n" % TESTSCHLUESSEL,
                          "AWS_ACCESS_KEY_ID = <geschwaerzt>\n")
    res, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 2
    assert "Zeilen statt" in res.stderr


def test_fremder_sauberer_text_gleicher_laenge_bleibt_rot(tmp_path):
    """Gegencheck-Runde 1, Blocker 1 in seiner schaerfsten Form: ein voellig
    fremder, sauberer Text mit zufaellig passender Zeilenzahl."""
    repo, t = _mit_ersatz(tmp_path,
                          "kopf\nAWS_ACCESS_KEY_ID = %s\nfuss\n" % TESTSCHLUESSEL,
                          "eins\nzwei\ndrei\n")
    res, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 2
    assert "ohne Fund" in res.stderr


def test_geschwaerzt_mit_erfundenem_beleg_bleibt_rot(tmp_path):
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "geschwaerzt", "0" * 40, "gibt es nicht")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 2
    assert "existiert nicht" in res2.stderr


def test_streichung_ohne_klassifikationsliste_bricht_ab(tmp_path):
    """Ohne die A0-Liste ist 'von_loeschliste_gestrichen' nicht belegbar —
    'gilt trotzdem' gibt es hier nicht."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "von_loeschliste_gestrichen", "", "bleibt drin")])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 1
    assert "nicht belegbar" in res2.stderr


def test_klassifikation_mit_unbekannter_klasse_bricht_ab(tmp_path):
    """Code-Gegencheck Runde 2, von BEIDEN Pruefern gefunden: die Liste wurde
    fail-OPEN gelesen. 'wegwerf' klein oder eine erfundene Klasse galten als
    'nicht mehr WEGWERF' und machten die Streichung gruen."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "von_loeschliste_gestrichen", "", "Hans")])

    for inhalt, erwartet in (
            ("pfad\tklasse\n%s/a.md\twegwerf\n" % PRAEFIX, "unbekannte Klasse"),
            ("pfad\tklasse\n%s/a.md\tIRGENDWAS\n" % PRAEFIX, "unbekannte Klasse"),
            ("pfad\tklasse\n%s/a.md\n" % PRAEFIX, "weniger als 2 Spalten")):
        k = os.path.join(str(tmp_path), "k.tsv")
        with open(k, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(inhalt)
        res, _ = _lauf(tmp_path, [repo], triage=t, klassifikation=k,
                       out=os.path.join(str(tmp_path), "b2.tsv"))
        assert res.returncode == 1, (inhalt, res.stderr)
        assert erwartet in res.stderr, (inhalt, res.stderr)


def test_doppelte_triage_zeile_bricht_ab(tmp_path):
    """Code-Gegencheck Runde 3 (gpt-5.6-sol), als einziger der drei Punkte
    gebaut — die anderen zwei sind mit Messung verworfen (PROT §8).
    Die Triage-Liste schreibt ein Mensch von Hand durch ~900 Berichtszeilen;
    eine versehentlich kopierte Zeile ist Alltag. Ein spaeteres 'fehlalarm'
    haette ein frueheres 'echt' lautlos freigegeben."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)

    t = _triage(os.path.join(str(tmp_path), "t.tsv"), [
        (blob, nr, klasse, "echt", "von_loeschliste_gestrichen", "", "ist echt"),
        (blob, nr, klasse, "fehlalarm", "", "", "versehentlich kopiert"),
    ])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 1, res2.stderr
    assert "steht schon in Zeile" in res2.stderr


def test_widerspruechliche_klassifikationszeile_bricht_ab(tmp_path):
    """Derselbe Pfad zweimal mit verschiedener Klasse — welche gilt, wird nicht
    geraten. Identische Wiederholung ist dagegen harmlos und erlaubt."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "von_loeschliste_gestrichen", "", "Hans")])

    k = os.path.join(str(tmp_path), "k.tsv")
    with open(k, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("pfad\tklasse\n%s/a.md\tWEGWERF\n%s/a.md\tBLEIBT\n" % (PRAEFIX, PRAEFIX))
    res2, _ = _lauf(tmp_path, [repo], triage=t, klassifikation=k,
                    out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res2.returncode == 1
    assert "steht schon mit Klasse" in res2.stderr

    with open(k, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("pfad\tklasse\n%s/a.md\tBLEIBT\n%s/a.md\tBLEIBT\n" % (PRAEFIX, PRAEFIX))
    res3, _ = _lauf(tmp_path, [repo], triage=t, klassifikation=k,
                    out=os.path.join(str(tmp_path), "b3.tsv"))
    assert res3.returncode == 0, res3.stderr


def test_pfad_fehlt_in_klassifikation_ist_kein_beleg(tmp_path):
    """Unbekannt ist nicht dasselbe wie gestrichen — fail-closed in beide
    Richtungen."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "von_loeschliste_gestrichen", "", "Hans")])
    k = os.path.join(str(tmp_path), "k.tsv")
    with open(k, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("pfad\tklasse\n%s/andere.md\tBLEIBT\n" % PRAEFIX)

    res, _ = _lauf(tmp_path, [repo], triage=t, klassifikation=k,
                   out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res.returncode == 2
    assert "gar nicht in der Klassifikation" in res.stderr


def test_streichung_greift_erst_wenn_pfad_nicht_mehr_wegwerf(tmp_path):
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "echt", "von_loeschliste_gestrichen", "", "Hans behaelt sie")])

    noch_wegwerf = os.path.join(str(tmp_path), "k1.tsv")
    with open(noch_wegwerf, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("pfad\tklasse\n%s/a.md\tWEGWERF\n" % PRAEFIX)
    res_rot, _ = _lauf(tmp_path, [repo], triage=t, klassifikation=noch_wegwerf,
                       out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res_rot.returncode == 2
    assert "weiter als WEGWERF" in res_rot.stderr

    gestrichen = os.path.join(str(tmp_path), "k2.tsv")
    with open(gestrichen, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("pfad\tklasse\n%s/a.md\tBLEIBT\n" % PRAEFIX)
    res_gruen, _ = _lauf(tmp_path, [repo], triage=t, klassifikation=gestrichen,
                         out=os.path.join(str(tmp_path), "b3.tsv"))
    assert res_gruen.returncode == 0, res_gruen.stderr


def test_geaenderter_inhalt_laesst_den_fund_zurueckkommen(tmp_path):
    """S6d: die Triage haengt am Blob-Fingerabdruck, nicht am Pfad. Aendert sich
    der Inhalt, ist es ein neuer Blob — der alte Freibrief traegt nicht mehr."""
    repo = _repo(str(tmp_path / "r"),
                 {PRAEFIX + "/a.md": "AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL})
    _res, bericht = _lauf(tmp_path, [repo])
    blob, nr, klasse = _erster_fund(bericht)
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(blob, nr, klasse, "fehlalarm", "", "", "Testwert")])
    res_gruen, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))
    assert res_gruen.returncode == 0

    with open(os.path.join(repo, PRAEFIX, "a.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("zusatz\nAWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL)
    _git(["add", "-A"], repo)
    _git(["commit", "-qm", "geaendert"], repo)

    res_rot, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b3.tsv"))
    assert res_rot.returncode == 2
    assert "nicht triagiert" in res_rot.stderr


# --------------------------------------------------------------------------
# S5 / S8.1b — Rueckabbildung und Arbeitsbaum
# --------------------------------------------------------------------------

def test_arbeitsbaum_fassung_wird_mitgeprueft(tmp_path):
    """Gegencheck Runde 1 (kimi-k3): der Objektspeicher kennt nur die
    eingetragene Fassung. Gemessen: genau 1 solche Datei im echten Pruefbereich."""
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/a.md": "harmlos\n"})
    with open(os.path.join(repo, PRAEFIX, "a.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("harmlos\nAWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL)

    res, bericht = _lauf(tmp_path, [repo])

    assert res.returncode == 2
    assert "@arbeitsbaum" in _lies(bericht)
    assert TESTSCHLUESSEL not in _lies(bericht)


def test_arbeitsbaum_funde_haben_eigene_fingerabdruecke(tmp_path):
    """Gegencheck-Runde 1 auf den CODE (gpt-5.6-sol), Blocker 2: alle
    Arbeitsbaum-Funde trugen den Platzhalter '-'. EINE fehlalarm-Zeile haette
    damit gleiche Zeile+Fundklasse in BELIEBIGEN anderen geaenderten Dateien
    mitfreigegeben."""
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/a.md": "harmlos\n",
                                       PRAEFIX + "/b.md": "harmlos\n"})
    # Zwei VERSCHIEDENE Werte, beide formgueltig (AKIA + genau 16 Zeichen) —
    # sonst greift das Muster nicht und der Test prueft nichts.
    for name, wert in (("a.md", TESTSCHLUESSEL),
                       ("b.md", TESTSCHLUESSEL[:-1] + "9")):
        with open(os.path.join(repo, PRAEFIX, name), "w", encoding="utf-8",
                  newline="\n") as fh:
            fh.write("AWS_ACCESS_KEY_ID = %s\n" % wert)

    _res, bericht = _lauf(tmp_path, [repo])
    blobs = set()
    for zeile in _lies(bericht).split("\n"):
        if "@arbeitsbaum" in zeile:
            blobs.add(zeile.split("\t")[4])
    assert len(blobs) == 2, "zwei verschiedene Dateien, zwei Fingerabdruecke"
    assert "-" not in blobs

    # Freigabe der einen Datei darf die andere NICHT mitfreigeben
    eine = sorted(blobs)[0]
    zeilen = [z.split("\t") for z in _lies(bericht).split("\n")
              if "@arbeitsbaum" in z and z.split("\t")[4] == eine]
    t = _triage(os.path.join(str(tmp_path), "t.tsv"),
                [(eine, z[2], z[3], "fehlalarm", "", "", "Testwert") for z in zeilen])
    res2, _ = _lauf(tmp_path, [repo], triage=t, out=os.path.join(str(tmp_path), "b2.tsv"))

    assert res2.returncode == 2
    assert "nicht triagiert" in res2.stderr


def test_pfad_mit_sonderzeichen_wird_nicht_still_uebersprungen(tmp_path):
    """Gegencheck-Runde 1 auf den CODE (gpt-5.6-sol), Blocker 3: `git status
    --porcelain` quotet Nicht-ASCII-Pfade im C-Stil. Ohne -z waere so eine
    geaenderte Datei als nicht existent behandelt und STILL uebersprungen
    worden — bei weiterhin moeglichem Exit 0."""
    name = "äöü datei.md"
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/" + name: "harmlos\n"})
    with open(os.path.join(repo, PRAEFIX, name), "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write("AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL)

    res, bericht = _lauf(tmp_path, [repo])

    assert res.returncode == 2, res.stderr
    assert "@arbeitsbaum" in _lies(bericht)
    assert TESTSCHLUESSEL not in _lies(bericht)


def test_bericht_kopf_traegt_die_bindung_an_den_stand(tmp_path):
    """S4b: der Summen-Fingerabdruck bindet den Bericht an genau die geprueften
    Fassungen. T2 vergleicht die archivierte Menge dagegen."""
    repo = _repo(str(tmp_path / "r"), {PRAEFIX + "/a.md": "harmlos\n"})
    res, bericht = _lauf(tmp_path, [repo])

    assert res.returncode == 0, res.stderr
    inhalt = _lies(bericht)
    for feld in ("# bereiche\t1", "# eindeutige_blobs\t1", "# blob_summe\t",
                 "# funde\t0", "# offen\t0"):
        assert feld in inhalt, feld


# --------------------------------------------------------------------------
# Rueckwaerts-Vertraeglichkeit des Commit-Riegels
# --------------------------------------------------------------------------

def test_ohne_argument_bleibt_der_commit_riegel(tmp_path):
    """Der Pre-Commit-Hook ruft secret_scan.py ARGUMENTLOS auf
    (scripts/githooks/pre-commit:33). Dieser Pfad darf sich nicht bewegen."""
    repo = _repo(str(tmp_path / "r"), {"a.md": "harmlos\n"})
    with open(os.path.join(repo, "b.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("AWS_ACCESS_KEY_ID = %s\n" % TESTSCHLUESSEL)
    _git(["add", "b.md"], repo)

    res = subprocess.run([sys.executable, SKRIPT], cwd=repo, capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    assert res.returncode == 1
    assert "BLOCKIERT" in res.stderr


def test_unbekannter_unterbefehl_wird_abgewiesen(tmp_path):
    repo = _repo(str(tmp_path / "r"), {"a.md": "harmlos\n"})
    res = subprocess.run([sys.executable, SKRIPT, "quatsch"], cwd=repo,
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    assert res.returncode == 1
    assert "unbekannter Unterbefehl" in res.stderr


# --------------------------------------------------------------------------
# GitHub-Token: neues zustandsloses Format ghs_APPID_JWT (~520 Zeichen)
# Test-Tokens werden zur Laufzeit zusammengesetzt, nie als Literal.
# --------------------------------------------------------------------------

def _gh_namen(token):
    return [n for _, _, n, _ in secret_scan.scan_text("x = " + token + "\n")]


def test_ghs_langes_token_520_wird_erkannt():
    token = "ghs" + "_" + "A1b2C3d4E5" * 51 + "Zz"  # 4 + 512 = 516+ Zeichen
    assert len(token) >= 516
    assert "github-token" in _gh_namen(token)


def test_ghs_altes_format_36_weiter_erkannt():
    assert "github-token" in _gh_namen("ghs" + "_" + "a1B2" * 9)
    assert "github-token" in _gh_namen("ghp" + "_" + "a1B2" * 9)


def test_ghs_token_mit_sonderzeichen_und_bindestrich_am_ende():
    jwt = "eyJhbGciOiJSUzI1NiJ9" + "." + "eyJpc3MiOiIxMjM0NSJ9" + "." + "ab-cd_ef" * 10 + "-"
    assert "github-token" in _gh_namen("ghs" + "_" + "12345" + "_" + jwt)


def test_ghs_zu_kurz_loest_nicht_aus():
    assert "github-token" not in _gh_namen("ghs" + "_" + "x")
    assert "github-token" not in _gh_namen("ghs" + "_" + "a" * 35)


def test_scanner_laedt_ohne_skript_ordner_im_suchpfad(monkeypatch):
    """Faengt: ein Aufrufer, der den Scanner als `scripts.secret_scan` laedt, scheitert an
    `import papier_pfade` (ModuleNotFoundError)."""
    skripte = Path(WURZEL, "scripts").resolve()
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p or ".").resolve() != skripte])
    monkeypatch.delitem(sys.modules, "papier_pfade", raising=False)
    spec = importlib.util.spec_from_file_location("_probe_secret_scan", skripte / "secret_scan.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert any(p.endswith("/_codex/sys03a_secret_scan_spec.md") for p in modul.ALLOWLIST_PATHS)
