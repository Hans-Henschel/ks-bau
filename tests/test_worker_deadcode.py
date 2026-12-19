# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W9-E1/E1b: Tests fuer scripts/worker_deadcode.py (ohne Kindprozess, ohne echte Werkzeuge).

vulture, dead, radon und git kommen als eingespritzte Funktion `prozess` herein; die Ausgaben sind
aufgezeichnet (gekuerzt) unter tests/fixtures/worker_deadcode/. Beispiele 1-16 des Bauplans W9; Beispiel 17
(Probelauf am echten Repo) laeuft von Hand."""
import json
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_deadcode as wd  # noqa: E402
import worker_start as ws  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

FIX = _REPO / "tests" / "fixtures" / "worker_deadcode"
SHA = "c6bb3858c007457a80d17e3d7f7c447402133850"
BS = chr(92)
INSTALL = "python -m pip install -r requirements-worker.txt"


def fix(name):
    return (FIX / name).read_text(encoding="utf-8")


class Welt:
    """Eingespritzte `prozess`-Funktion: antwortet je Werkzeug mit aufgezeichneten Ausgaben und merkt sich alle Aufrufe."""

    def __init__(self, v1=None, v2=None, dead=None, radon=None, greps=None, head=SHA, origin=SHA,
                 rc_v=3, err_v="", rc_dead=1, err_dead="", rc_radon=0, err_radon=""):
        self.v1 = fix("vulture_scripts.txt") if v1 is None else v1
        self.v2 = fix("vulture_scripts_tests.txt") if v2 is None else v2
        self.dead = fix("dead.txt") if dead is None else dead
        self.radon = fix("radon.txt") if radon is None else radon
        self.greps = {"sperre_zustand": fix("git_grep_sperre_zustand.txt"),
                      "writes_protected_shell": fix("git_grep_writes_protected_shell.txt")} if greps is None else greps
        self.head, self.origin = head, origin
        self.rc_v, self.err_v = rc_v, err_v
        self.rc_dead, self.err_dead = rc_dead, err_dead
        self.rc_radon, self.err_radon = rc_radon, err_radon
        self.aufrufe = []

    def __call__(self, argv, cwd):
        self.aufrufe.append(list(argv))
        if argv[0] == "git":
            if argv[1] == "rev-parse":
                wert = self.head if argv[2] == "HEAD" else self.origin
                return (0, wert + "\n", "") if wert else (128, "", "fatal: unknown revision")
            assert argv[1] == "grep"
            name = argv[argv.index("-e") + 1]
            treffer = [z for z in self.greps.get(name, "").splitlines() if not self._ausgenommen(z, argv)]
            return (0, "\n".join(treffer) + "\n", "") if treffer else (1, "", "")
        modul =argv[argv.index("-m") + 1]
        if modul == "vulture":
            return self.rc_v, (self.v2 if "tests/" in argv else self.v1), self.err_v
        if modul == "dead":
            return self.rc_dead, self.dead, self.err_dead
        assert modul == "radon"
        return self.rc_radon, self.radon, self.err_radon

    @staticmethod
    def _ausgenommen(zeile, argv):
        """Bildet die Ausnahme-Pfadangaben von `git grep` nach (nur die vier, die das Skript benutzt)."""
        pfad = zeile.split(":", 1)[0]
        for a in argv:
            if a.startswith(f":(exclude,glob)**/{_ARCHIV}/**") and (f"/{_ARCHIV}/" in "/" + pfad or pfad.startswith(f"{_ARCHIV}/")):
                return True
            if a.startswith(":(exclude)") and (pfad == a[10:] or pfad.startswith(a[10:] + "/")):
                return True
        return False

    def vulture_aufrufe(self):
        return [a for a in self.aufrufe if "vulture" in a]


def lauf(welt=None, **kw):
    return wd.lauf(_REPO, welt or Welt(), **kw)


def melden_nach_detail(b, grund=None):
    return {e["detail"]: e for e in b["melden"] if grund is None or e["grund"] == grund}


# ---------------------------------------------------------------- Beispiele 1 bis 3
def test_b1_liste_a_ein_eintrag():
    zeile = "scripts\\main_read.py:283: unused function 'list_main_docs' (60% confidence)\n"
    dead = "list_main_docs is never read, defined in scripts/main_read.py:283\n"
    b = lauf(Welt(v1=zeile, v2=zeile, dead=dead, radon="", greps={}))
    assert b["melden"] == [{"nr": 0, "grund": "toter-code", "detail": "scripts/main_read.py::list_main_docs",
                            "zeile": 283, "vertrauen": 60, "art": "function", "stimmen": 2, "stufe": "bestaetigt"}]
    assert b["uebersprungen"] == [] and b["geraeumt"] == []


def test_b1_exit_null_und_json_auf_stdout(capsys):
    assert wd.main(["--json", "--nur-pruefen", "--root", str(_REPO)], Welt()) == 0
    b = json.loads(capsys.readouterr().out)
    assert b["routine"] == "deadcode" and b["nur_pruefen"] is True and b["stand"] == SHA[:9]
    assert "scripts/main_read.py::list_main_docs" in melden_nach_detail(b, "toter-code")


def test_b2_liste_b_fall_1326_und_abschrift_zaehlt_nicht():
    welt = Welt(greps={"schreibe_tor_prom": fix("git_grep_schreibe_tor_prom_ohne_ausnahme.txt")})
    b = lauf(welt)
    aufruf = next(a for a in welt.aufrufe if a[:2] == ["git", "grep"] and a[a.index("-e") + 1] == "schreibe_tor_prom")
    for ausnahme in (":(exclude)tests/fixtures", ":(exclude)plan", ":(exclude)docs", f":(exclude,glob)**/{_ARCHIV}/**"):
        assert ausnahme in aufruf
    assert "-w" in aufruf and "-I" in aufruf and "--" in aufruf
    # Treffer nur in tests/fixtures/zaehlung_tickets.json: kein Fremdaufruf, der Fund bleibt in melden
    assert "scripts/tor_metrik.py::schreibe_tor_prom" in melden_nach_detail(b, "name-in-tests")
    assert "scripts/tor_metrik.py::schreibe_tor_prom" not in {e["detail"] for e in b["uebersprungen"]}
    # Gegenprobe der Gegenprobe: ein Treffer ausserhalb der Ausnahmen (Workflow) macht ihn zum Fremdaufruf
    mit = lauf(Welt(greps={"schreibe_tor_prom": ".github/workflows/x.yml:3: run schreibe_tor_prom\n"}))
    assert "scripts/tor_metrik.py::schreibe_tor_prom" in {e["detail"] for e in mit["uebersprungen"]}


def test_b2_liste_b_eintrag_mit_hinweis_und_ohne_liste_b():
    b = lauf()
    e = melden_nach_detail(b)["scripts/tor_metrik.py::schreibe_tor_prom"]
    assert e["grund"] == "name-in-tests" and e["hinweis"] == "Name nur in Tests gefunden, Aufruf nicht geprüft"
    assert "von Tests gerufen" not in json.dumps(e, ensure_ascii=False)
    ohne = lauf(liste_b=False)
    assert "scripts/tor_metrik.py::schreibe_tor_prom" not in melden_nach_detail(ohne)
    assert ohne["zaehlung"]["liste_b"] == b["zaehlung"]["liste_b"] >= 1
    assert all(e["grund"] != "name-in-tests" for e in ohne["melden"])


def test_b3_fremdaufruf_aus_workflow_und_shell():
    b = lauf()
    ue = {e["detail"]: e for e in b["uebersprungen"]}
    s = ue["scripts/ci_testweg.py::sperre_zustand"]
    assert s == {"nr": 0, "grund": "fremdaufruf", "detail": "scripts/ci_testweg.py::sperre_zustand",
                 "fundstelle": ".github/workflows/ks-tests-pc.yml:397"}
    assert ue["scripts/hooks/_shell_write_scan.py::writes_protected_shell"]["fundstelle"] == \
        "scripts/hooks/tests/test_shell_write_scan.sh:26"
    assert b["zaehlung"]["fremdaufruf"] == 2
    gemeldet = melden_nach_detail(b)
    assert "scripts/ci_testweg.py::sperre_zustand" not in gemeldet
    assert "scripts/tor_metrik.py::schreibe_tor_prom" in gemeldet       # Abschrift zaehlt nicht
    # nur die Gegenprobe-Dateiarten und .claude/ werden durchsucht
    welt = Welt()
    lauf(welt)
    g = next(a for a in welt.aufrufe if a[:2] == ["git", "grep"])
    for muster in ("*.yml", "*.yaml", "*.sh", "*.cmd", "*.ps1", "*.json", "*.xml", "*.toml", ".claude/"):
        assert muster in g


def test_b3_definitionszeile_zaehlt_nicht():
    zeile = "scripts\\x.py:5: unused function 'f' (60% confidence)\n"
    nur_def = {"f": "scripts/x.py:5:def f():\n"}
    b = lauf(Welt(v1=zeile, v2=zeile, dead="f is never read, defined in scripts/x.py:5\n", radon="", greps=nur_def))
    assert [e["detail"] for e in b["melden"]] == ["scripts/x.py::f"] and b["uebersprungen"] == []


# ---------------------------------------------------------------- Beispiel 4
def test_b4_ignorier_regeln_gehen_an_vulture():
    welt = Welt()
    lauf(welt)
    assert len(welt.vulture_aufrufe()) == 2
    for a in welt.vulture_aufrufe():
        assert a[a.index("--ignore-names") + 1] == "visit_*,test_*"
        assert a[a.index("--ignore-decorators") + 1] == "@field_validator,@validator,@property"
        assert a[a.index("--min-confidence") + 1] == "60"
    ziele = [[x for x in a[a.index("vulture") + 1:] if not x.startswith("-") and "," not in x and x != "60"]
             for a in welt.vulture_aufrufe()]
    assert ziele == [["scripts/"], ["scripts/", "tests/"]]
    assert not any("shell" in str(a).lower() and "True" in str(a) for a in welt.aufrufe)


# ---------------------------------------------------------------- Beispiel 5
def test_b5_ausgeschlossene_ordner_gezaehlt_nicht_gemeldet():
    b = lauf()
    assert not any("target_review" in e["detail"] for e in b["melden"])
    assert b["zaehlung"]["ausgeschlossen"] >= 1
    assert "mit_sub_marke" not in json.dumps(b)          # Aufrufer in scripts/bench: vulture meldet ihn gar nicht


def test_b5_ausgeschlossen_zaehlt_genau():
    zeilen = ("scripts\\bench\\review\\target_review.py:6: unused function 'summe_positionen' (60% confidence)\n"
              "scripts\\_archive\\a.py:1: unused function 'a' (60% confidence)\n"
              "scripts\\po_auszaehlung\\b.py:1: unused function 'b' (60% confidence)\n")
    b = lauf(Welt(v1=zeilen, v2=zeilen, dead="", rc_dead=0, radon="", greps={}))
    assert b["melden"] == [] and b["zaehlung"]["ausgeschlossen"] == 3 and b["zaehlung"]["roh"] == 3


# ---------------------------------------------------------------- Beispiel 6
def test_b6_variablen_und_attribute_nur_gezaehlt():
    b = lauf()
    namen = json.dumps(b["melden"])
    assert "ist_go" not in namen and "dwFlags" not in namen and "EX_EMPTY" not in namen
    assert b["zaehlung"]["variablen"] == 1          # ist_go (live); EX_EMPTY steht in _archive
    assert b["zaehlung"]["attribute"] == 1          # dwFlags in testlast_erfassung (live)
    assert b["warnungen"] == []


# ---------------------------------------------------------------- Beispiel 7 und 16 (Starter-Naht)
class _AblageBericht:
    def __init__(self, body):
        self.aussen = ws.Aussen(_REPO)
        self.aussen.bericht_ablegen("deadcode", "bericht", body, [], False)

    def berichte(self, routine):
        return self.aussen.berichte(routine)


def test_b7_bekannter_fund_ist_nicht_neu():
    kopf = "deadcode · Lauf 2026-11-01 · vorheriger Lauf keiner · Modell x · geräumt 0 · übersprungen 0 · melden 1 · Warnungen 0"
    # Der Starter schreibt den Routinen-Namen (`deadcode`) ins Merkmal; der Plan-Text von Beispiel 7 nennt dort `toter-code`
    # (Schreibweise im Beispiel, nicht die Mechanik; im Bau-Bericht benannt).
    merkmal = '<!-- worker-faelle: deadcode [[0,"toter-code","scripts/main_read.py::list_main_docs"]] -->'
    _datum, bekannte = ws.letzter_bericht(_AblageBericht(kopf + "\n\ntext\n\n" + merkmal), "deadcode")
    assert bekannte == {("0", "toter-code", "scripts/main_read.py::list_main_docs")}
    b = lauf(Welt(greps={}))
    neue = ws.neue_faelle(b["melden"], bekannte)
    assert "scripts/main_read.py::list_main_docs" not in [e["detail"] for e in neue]
    assert len(neue) == len(b["melden"]) - 1
    # ein zweiter, unbekannter Fund ist allein neu
    zwei = ws.neue_faelle([{"nr": 0, "grund": "toter-code", "detail": "scripts/main_read.py::list_main_docs"},
                           {"nr": 0, "grund": "toter-code", "detail": "scripts/andere.py::f"}], bekannte)
    assert [e["detail"] for e in zwei] == ["scripts/andere.py::f"]


def test_b16_refactor_schluessel_ohne_zahl():
    b = lauf()
    cmd_run = melden_nach_detail(b, "refactor")["scripts/cli_adapter.py::cmd_run"]
    bekannte = {("0", "refactor", "scripts/cli_adapter.py::cmd_run")}
    assert cmd_run["zahl"] == 150
    assert ws.neue_faelle([dict(cmd_run, zahl=148)], bekannte) == []
    assert ws.neue_faelle([dict(cmd_run, zahl=148, detail="scripts/cli_adapter.py::cmd_run2")], bekannte) != []


def test_b16_rang_schwelle_und_aufstieg():
    radon = "scripts\\a.py\n    F 1:0 f_d - D (24)\n    F 9:0 f_e - E (31)\n"
    unten = lauf(Welt(radon=radon, v1="", v2="", dead="", rc_dead=0, greps={}))
    assert [e["detail"] for e in unten["melden"]] == ["scripts/a.py::f_e"]
    assert unten["zaehlung"]["refactor_rang_d"] == 1
    oben = lauf(Welt(radon=radon, v1="", v2="", dead="", rc_dead=0, greps={}), rang="D")
    assert {e["detail"] for e in oben["melden"]} == {"scripts/a.py::f_d", "scripts/a.py::f_e"}


# ---------------------------------------------------------------- Beispiel 8, 16: laute Abbrueche
@pytest.mark.parametrize("modul,welt_args", [
    ("vulture", {"rc_v": 1, "err_v": "C:\\py\\python.exe: No module named vulture"}),
    ("dead", {"rc_dead": 1, "err_dead": "C:\\py\\python.exe: No module named dead"}),
    ("radon", {"rc_radon": 1, "err_radon": "C:\\py\\python.exe: No module named radon"}),
])
def test_b8_werkzeug_fehlt_laut(capsys, modul, welt_args):
    assert wd.main(["--json", "--root", str(_REPO)], Welt(**welt_args)) == 1
    aus = capsys.readouterr()
    assert aus.out == ""
    assert aus.err.strip() == "ABBRUCH: %s nicht installiert. Installation: %s" % (modul, INSTALL)


def test_b8_kein_zweiter_versuch():
    welt = Welt(rc_v=1, err_v="No module named vulture")
    with pytest.raises(wd.Abbruch):
        lauf(welt)
    assert len(welt.vulture_aufrufe()) == 1


# ---------------------------------------------------------------- Beispiel 9
def test_b9_unlesbare_zeile_wird_warnung_lauf_geht_weiter(capsys):
    syntax = fix("vulture_syntaxfehler.txt").strip()
    welt = Welt(err_v=syntax + "\n")
    assert wd.main(["--json", "--root", str(_REPO)], welt) == 0
    b = json.loads(capsys.readouterr().out)
    assert {"text": syntax} in b["warnungen"]
    assert b["warnungen"].count({"text": syntax}) == 1          # beide Laeufe sehen sie, sie steht einmal
    assert b["melden"]


@pytest.mark.parametrize("rc", [1, 2, 4])
def test_b9_vulture_exit_ausser_0_und_3_laut(capsys, rc):
    assert wd.main(["--json", "--root", str(_REPO)], Welt(rc_v=rc, err_v='kaputt.py:1: invalid syntax at "def x(:"')) == 1
    assert "ABBRUCH: vulture endete mit Exit %d" % rc in capsys.readouterr().err


def test_b9_exit_0_ohne_funde_ist_normal():
    b = lauf(Welt(rc_v=0, v1="", v2="", dead="", rc_dead=0, radon="", greps={}))
    assert b["melden"] == []


def test_vulture_andere_pruefungen_werden_gezaehlt_nicht_gewarnt():
    zeile = "scripts\\x.py:3: unreachable code after 'return' (100% confidence)\n"
    b = lauf(Welt(v1=zeile, v2=zeile, dead="", rc_dead=0, radon="", greps={}))
    assert b["zaehlung"]["sonstige"] == 1 and b["warnungen"] == []


# ---------------------------------------------------------------- Beispiel 10 und 11
def test_b10_keine_funde():
    b = lauf(Welt(v1="", v2="", dead="", rc_dead=0, radon="", greps={}, rc_v=0))
    assert b["melden"] == [] and b["uebersprungen"] == []
    assert ws.neue_faelle(b["melden"], set()) == []             # keine Marke noetig
    ws.pruefe_ergebnis(b)


def test_b11_stand_hinter_origin_main():
    b = lauf(Welt(head="c6bb3858c00", origin="96ac29e6b00"))
    assert {"text": "Stand c6bb3858c \u2260 origin/main 96ac29e6b"} in b["warnungen"]
    assert b["stand"] == "c6bb3858c" and b["melden"]
    assert lauf()["warnungen"] == []


def test_b11_origin_main_unlesbar_ist_warnung():
    b = lauf(Welt(origin=""))
    assert any("origin/main nicht lesbar" in w["text"] for w in b["warnungen"])


# ---------------------------------------------------------------- Beispiel 12
def test_b12_lauf_aendert_nichts(tmp_path, capsys):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "a.py").write_text("def f():\n    pass\n", encoding="utf-8")
    vorher = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*"))
    assert wd.main(["--json", "--root", str(tmp_path)], Welt()) == 0
    capsys.readouterr()
    assert sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*")) == vorher


def test_b12_nur_lesende_aufrufe_und_quelle_ohne_schreibbefehle():
    welt = Welt()
    lauf(welt)
    for a in welt.aufrufe:
        if a[0] == "git":
            assert a[1] in ("rev-parse", "grep")
        else:
            assert a[1] == "-m" and a[2] in ("vulture", "dead", "radon")
    quelle = (_REPO / "scripts" / "worker_deadcode.py").read_text(encoding="utf-8")
    for verboten in (r"git commit", r"git push", r"\brm\b", r"unlink", r"rmtree", r"shell\s*=\s*True",
                     r"make-whitelist", r"\.write_text", r"open\(", r"os\.remove"):
        assert not re.search(verboten, quelle), verboten


# ---------------------------------------------------------------- Beispiel 13 und 14
def test_b13_bestaetigt_nach_datei_und_name_nicht_nach_zeile():
    zeile = "scripts\\main_read.py:283: unused function 'list_main_docs' (60% confidence)\n"
    b = lauf(Welt(v1=zeile, v2=zeile, dead="list_main_docs is never read, defined in scripts/main_read.py:999\n",
                  radon="", greps={}))
    assert (b["melden"][0]["stimmen"], b["melden"][0]["stufe"]) == (2, "bestaetigt")


def test_b13_einzeln_wenn_dead_schweigt():
    b = lauf()
    e = melden_nach_detail(b)["scripts/startkoordination.py::einlass"]       # dead liest den Namen als Text
    assert (e["stimmen"], e["stufe"]) == (1, "einzeln")
    assert melden_nach_detail(b)["scripts/main_read.py::list_main_docs"]["stufe"] == "bestaetigt"
    assert melden_nach_detail(b)["scripts/tor_metrik.py::schreibe_tor_prom"]["stimmen"] == 2   # "only referenced in tests"


def test_b14_dead_zusatz_getrennt_und_niedriger():
    b = lauf()
    zusatz = {(e["datei"], e["name"], e["zeile"]) for e in b["dead_zusatz"]}
    assert ("scripts/hygiene_checks.py", "ok", 3008) in zusatz
    assert ("scripts/classifier.py", "_wert_erlaubt", 74) in zusatz
    assert not any(n == "_" for _d, n, _z in zusatz)                         # nur Unterstrich zaehlt nicht
    assert not any(d.startswith(("scripts/bench", "scripts/_archive")) for d, _n, _z in zusatz)
    assert b["zaehlung"]["dead_zusatz"] == len(b["dead_zusatz"])
    assert not any("hygiene_checks" in e["detail"] for e in b["melden"])
    assert b["zaehlung"]["dead_ausserhalb"] >= 2                             # plan/-Orte
    assert b["zaehlung"]["ausgeschlossen"] >= 4                              # bench, _archive (dead), summe_positionen, radon


# ---------------------------------------------------------------- Beispiel 15
def test_b15_refactor_liste_getrennt():
    b = lauf()
    r = melden_nach_detail(b, "refactor")
    assert r["scripts/cli_adapter.py::cmd_run"] == {"nr": 0, "grund": "refactor", "detail": "scripts/cli_adapter.py::cmd_run",
                                                    "zeile": 4066, "zahl": 150, "rang": "F"}
    assert r["scripts/gegencheck.py::cmd_check"]["zahl"] == 105
    assert "scripts/hooks/_shell_write_scan.py::ShellWriteScan.writes" in r      # Methode, Klassenname im Namen
    assert not any("abnahme_router_matrix" in d for d in r)
    assert [e["zahl"] for e in b["melden"] if e["grund"] == "refactor"] == sorted(
        (e["zahl"] for e in b["melden"] if e["grund"] == "refactor"), reverse=True)
    assert b["zaehlung"]["refactor"] == 5
    assert b["zaehlung"]["refactor_rang_d"] == 4               # summary, ShellWriteScan, _download_target, _segment_writes
    assert not any("scripts/bench/" in d or f"scripts/{_ARCHIV}/" in d for d in r)
    # toter Code steht vor den Refactor-Eintraegen, getrennt
    gruende = [e["grund"] for e in b["melden"]]
    assert gruende == sorted(gruende, key=lambda g: g == "refactor")


def test_b15_radon_fehlerzeile_wird_warnung():
    b = lauf(Welt(radon=fix("radon.txt") + fix("radon_syntaxfehler.txt")))
    assert {"text": "radon kaputt.py: invalid syntax (<unknown>, line 1)"} in b["warnungen"]


def test_radon_laut_bei_abbruch():
    with pytest.raises(wd.Abbruch, match="radon endete mit Exit 2"):
        lauf(Welt(rc_radon=2, err_radon="Traceback"))


def test_dead_absturz_ist_laut_funde_nicht():
    with pytest.raises(wd.Abbruch, match="dead endete mit Exit 1"):
        lauf(Welt(rc_dead=1, err_dead="Traceback (most recent call last):\nCalledProcessError"))
    lauf(Welt(rc_dead=1, err_dead=""))        # Exit 1 ohne stderr = Funde: normal


SYNTAXWARNUNG = ("docs/x/scan2.py:4: SyntaxWarning: invalid escape sequence '\\{'\n"
                 "  LIT = re.compile(SEP)\n"
                 "docs/x/y.py:24: SyntaxWarning: invalid escape sequence '\\s'\n"
                 "  print(1)\n")


def test_dead_syntaxwarnung_ist_warnung():
    b = lauf(Welt(rc_dead=1, err_dead=SYNTAXWARNUNG))
    texte = [w["text"] for w in b["warnungen"]]
    assert any("scan2.py:4: SyntaxWarning" in t for t in texte) and "  print(1)" in texte


def test_dead_fremder_stderr_bleibt_abbruch():
    with pytest.raises(wd.Abbruch, match="dead endete mit Exit 1"):
        lauf(Welt(rc_dead=1, err_dead=SYNTAXWARNUNG + "Traceback (most recent call last):\n"))
    with pytest.raises(wd.Abbruch, match="dead endete mit Exit 2"):
        lauf(Welt(rc_dead=2, err_dead=SYNTAXWARNUNG))


def test_dead_schliesst_docs_aus():
    w = Welt()
    lauf(w)
    a = next(a for a in w.aufrufe if "dead" in a)
    rx = re.compile(a[a.index("--exclude") + 1])
    for pfad in ("docs/x/a.py", "tests/fixtures/c.py", _ARCHIV + "/d.py", "scripts/" + _ARCHIV + "/e.py"):
        assert rx.search(pfad), pfad
    for pfad in ("scripts/worker_deadcode.py", "tests/test_x.py", "scripts/docs_tool.py"):
        assert not rx.search(pfad), pfad


def test_dead_unlesbare_zeile_wird_warnung():
    b = lauf(Welt(dead=fix("dead.txt") + "etwas Unerwartetes\n"))
    assert {"text": "etwas Unerwartetes"} in b["warnungen"]


# ---------------------------------------------------------------- Starter-Naht
def test_starter_naht_vertrag_und_merkmal():
    b = lauf()
    ws.pruefe_ergebnis(json.loads(json.dumps(b)))
    assert all(isinstance(e["nr"], int) and e["grund"] for e in b["melden"])
    neue = ws.neue_faelle(b["melden"], set())
    assert neue == b["melden"]
    merkmal = ws.faelle_merkmal("deadcode", b["melden"])
    assert '[0,"toter-code","scripts/main_read.py::list_main_docs"]' in merkmal.replace(" ", "")
    zaehlung = b["zaehlung"]
    assert zaehlung["funktionen_methoden"] == zaehlung["liste_a"] + zaehlung["liste_b"]


def test_melden_ist_stabil_sortiert():
    b = lauf()
    tot = [e for e in b["melden"] if e["grund"] != "refactor"]
    schluessel = [(e["detail"].split("::")[0], e["zeile"]) for e in tot]
    assert schluessel == sorted(schluessel)
    assert lauf()["melden"] == b["melden"]


def test_klartext_und_ohne_liste_b_schalter(capsys):
    assert wd.main(["--ohne-liste-b", "--rang", "D", "--root", str(_REPO)], Welt()) == 0
    aus = capsys.readouterr().out
    assert "TOTER-CODE: scripts/main_read.py::list_main_docs" in aus and "NAME-IN-TESTS" not in aus
    assert "REFACTOR: scripts/abnahme_router_matrix.py::summary" in aus


def test_exit_bei_unerwarteter_ausnahme(capsys):
    def kaputt(argv, cwd):
        raise ValueError("boese")
    assert wd.main(["--json", "--root", str(_REPO)], kaputt) == 1
    assert "ABBRUCH: unerwartete Ausnahme ValueError: boese" in capsys.readouterr().err


def test_stderr_bei_exit_0_wird_wortlich_warnung():
    b = lauf(Welt(err_radon="RadonWarnung: Datei x uebersprungen\n", rc_dead=0, err_dead="DeadWarnung ohne Funde\n",
                  dead=""))
    texte = [w["text"] for w in b["warnungen"]]
    assert "RadonWarnung: Datei x uebersprungen" in texte and "DeadWarnung ohne Funde" in texte
    r = melden_nach_detail(b, "refactor")                  # die stderr-Zeile wurde nicht als Dateiname gelesen
    assert "scripts/cli_adapter.py::cmd_run" in r and not any("RadonWarnung" in d for d in r)


def _texte(b):
    return [w["text"] for w in b["warnungen"]]


def test_radon_block_vor_dateiueberschrift_wird_warnung():
    b = lauf(Welt(radon="    F 5:0 verwaist - E (33)" + chr(10) + fix("radon.txt")))
    assert "radon: Block ohne Dateiueberschrift verworfen: F 5:0 verwaist - E (33)" in _texte(b)
    assert not any("verwaist" in e["detail"] for e in b["melden"])
    assert "scripts/cli_adapter.py::cmd_run" in melden_nach_detail(b, "refactor")


class _GrepWelt(Welt):
    def __init__(self, grep_rc, grep_out="", grep_err="", **kw):
        super().__init__(**kw)
        self.g = (grep_rc, grep_out, grep_err)

    def __call__(self, argv, cwd):
        if argv[:2] == ["git", "grep"]:
            self.aufrufe.append(list(argv))
            return self.g
        return super().__call__(argv, cwd)


@pytest.mark.parametrize("rc,out", [(1, ""), (0, "scripts/x.sh:1:main_read")])
def test_git_grep_stderr_wird_warnung_bei_exit_0_und_1(rc, out):
    zeile = "scripts" + BS + "main_read.py:283: unused function 'list_main_docs' (60% confidence)" + chr(10)
    b = lauf(_GrepWelt(rc, out, "warning: LF will be replaced" + chr(10), v1=zeile, v2=zeile,
                       dead="list_main_docs is never read, defined in scripts/main_read.py:283" + chr(10), radon=""))
    assert "git grep list_main_docs: warning: LF will be replaced" in _texte(b)


def test_git_grep_unlesbare_trefferzeile_und_anderer_exit():
    zeile = "scripts" + BS + "main_read.py:283: unused function 'list_main_docs' (60% confidence)" + chr(10)
    b = lauf(_GrepWelt(0, "ohne Muster", "", v1=zeile, v2=zeile, dead="", rc_dead=0, radon=""))
    assert "git grep list_main_docs: unlesbare Zeile: ohne Muster" in _texte(b)
    with pytest.raises(wd.Abbruch, match="git grep endete mit Exit 128"):
        lauf(_GrepWelt(128, "", "fatal: x", v1=zeile, v2=zeile, dead="", rc_dead=0, radon=""))


def test_rev_parse_stderr_und_lauf2_ohne_lauf1():
    class W(Welt):
        def __call__(self, argv, cwd):
            if argv[:2] == ["git", "rev-parse"]:
                return 0, SHA + chr(10), "warning: rev"
            return super().__call__(argv, cwd)
    b = lauf(W(v2=fix("vulture_scripts_tests.txt") + "scripts" + BS + "nur2.py:1: unused function 'g' (60% confidence)" + chr(10)))
    assert "git rev-parse HEAD: warning: rev" in _texte(b)
    assert "vulture Lauf 2 nennt scripts/nur2.py::g, Lauf 1 nicht (nicht eingeordnet)" in _texte(b)


def test_radon_nicht_eingerueckte_zeile_ohne_py_ist_warnung_keine_ueberschrift():
    b = lauf(Welt(radon="ERROR: Analyse fehlgeschlagen" + chr(10) + fix("radon.txt")))
    assert "ERROR: Analyse fehlgeschlagen" in [w["text"] for w in b["warnungen"]]
    assert "scripts/cli_adapter.py::cmd_run" in melden_nach_detail(b, "refactor")
    spaet = lauf(Welt(radon=fix("radon.txt") + "ERROR: spaet" + chr(10) + "    F 9:0 spaeter - E (33)" + chr(10)))
    assert "ERROR: spaet" in [w["text"] for w in spaet["warnungen"]]
    assert not any("spaeter" in e["detail"] for e in spaet["melden"])      # Block gehoert nicht mehr zur Datei davor
    assert "radon: Block ohne Dateiueberschrift verworfen: F 9:0 spaeter - E (33)" in [w["text"] for w in spaet["warnungen"]]
