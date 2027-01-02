# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W4: Tests fuer scripts/worker_pr_tag.py (kein Netz, kein Modell, kein echtes GitHub).

`gh` ist ein Fake-Programm ueber KS_GH_BIN; das Skript laeuft im Unterprozess. Die Starter-Seite (Beispiele 2 und 4)
laeuft mit einer kleinen Fake-Huelle nach dem Muster aus tests/test_worker_start.py."""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import worker_start as ws  # noqa: E402

SKRIPT = _REPO / "scripts" / "worker_pr_tag.py"
TAG = "2026-11-13"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet worker_pr_tag.py als Kindprozess mit gh-Fake ueber KS_GH_BIN; die Abnahme-Beispiele pruefen den echten Skript-Aufruf samt Exit-Code",
    zustaendig="#1899 SYS-WORKER-01 W4-E1",
)
HEUTE = datetime.date(2026, 11, 14)
KUERZUNG = "mehr als 100 PRs am Tag, Liste gekürzt"

FAKE_GH = """
import json, os, sys
a = sys.argv[1:]
cfg = json.load(open(os.environ["FAKE_GH_CFG"], encoding="utf-8"))
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(a) + chr(10))
if a[:2] == ["pr", "list"]:
    if cfg.get("pr_fehler"):
        sys.stderr.write("HTTP 504 Gateway Timeout")
        sys.exit(1)
    print(json.dumps(cfg["prs"]))
    sys.exit(0)
if a[:2] == ["issue", "view"]:
    if a[2] in cfg.get("issue_fehler", []):
        sys.stderr.write("HTTP 502")
        sys.exit(1)
    print(json.dumps(cfg["issues"].get(a[2], {"title": "Titel " + a[2], "state": "OPEN"})))
    sys.exit(0)
sys.stderr.write("unerlaubter gh-Aufruf: " + " ".join(a))
sys.exit(3)
"""


def ortszeit_utc(jahr, monat, tag, std, minute):
    """Ortszeit des Testrechners -> UTC-Zeitstempel mit Z (host-unabhaengig)."""
    t = datetime.datetime(jahr, monat, tag, std, minute).astimezone(datetime.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def pr(nr, titel, merged=None, zweig=None, labels=()):
    return {"number": nr, "title": titel, "mergedAt": merged or ortszeit_utc(2026, 11, 13, 12, 0),
            "headRefName": zweig or "ticket/%d-x" % nr, "labels": [{"name": n} for n in labels],
            "author": {"login": "Hans-Henschel"}}


@pytest.fixture
def gh(tmp_path):
    fake = tmp_path / "fake_gh.py"
    fake.write_text(FAKE_GH, encoding="utf-8")
    cfg = tmp_path / "cfg.json"
    log = tmp_path / "gh.log"
    log.write_text("", encoding="utf-8")

    class G:
        pass
    g = G()
    g.cfg_pfad, g.log_pfad = cfg, log
    g.cfg = {"prs": [], "issues": {}, "issue_fehler": [], "pr_fehler": False}
    g.env = dict(os.environ, KS_GH_BIN=json.dumps([sys.executable, str(fake)]), FAKE_GH_CFG=str(cfg),
                 FAKE_GH_LOG=str(log), PYTHONIOENCODING="utf-8")

    def lauf(*zusatz):
        cfg.write_text(json.dumps(g.cfg), encoding="utf-8")
        return subprocess.run([sys.executable, str(SKRIPT), *zusatz], env=g.env, capture_output=True, text=True,
                              encoding="utf-8", timeout=120, cwd=str(tmp_path))

    def aufrufe():
        return [json.loads(z) for z in log.read_text(encoding="utf-8").splitlines() if z.strip()]
    g.lauf, g.aufrufe = lauf, aufrufe
    return g


def json_lauf(g, *zusatz):
    p = g.lauf("--tag", TAG, "--json", *zusatz)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def drei_prs():
    return [pr(1, "Ticket #1750: erster-slug"), pr(2, "Ticket #1750: zweiter-slug"),
            pr(3, "Ticket #1881: dritter-slug", labels=("x",))]


# --- Beispiel 1 ------------------------------------------------------------------
def test_bsp1_drei_prs_zwei_gruppen(gh):
    gh.cfg["prs"] = drei_prs()
    gh.cfg["issues"] = {"1750": {"title": "Schöner Titel", "state": "OPEN"}}
    b = json_lauf(gh)
    assert [p["nr"] for p in b["prs"]] == [1, 2, 3]
    assert b["prs"][2]["labels"] == ["x"] and b["prs"][0]["ticket"] == 1750
    assert [(t["ticket"], t["prs"]) for t in b["tickets"]] == [(1750, [1, 2]), (1881, [3])]
    assert b["tickets"][0]["titel"] == "Schöner Titel" and b["tickets"][0]["zustand"] == "OPEN"
    assert b["melden"] == [] and b["warnungen"] == [] and b["geraeumt"] == [] and b["uebersprungen"] == []
    assert b["routine"] == "pr-tag" and b["tag"] == TAG and b["nur_pruefen"] is False


def test_json_ist_genau_ein_objekt_und_nur_pruefen_wird_angenommen(gh):
    gh.cfg["prs"] = drei_prs()
    p = gh.lauf("--tag", TAG, "--json", "--nur-pruefen")
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["nur_pruefen"] is True
    assert len(p.stdout.strip().splitlines()) == 1


def test_klartext_ohne_json(gh):
    gh.cfg["prs"] = drei_prs()
    p = gh.lauf("--tag", TAG)
    assert p.returncode == 0 and "#1750" in p.stdout and "#1881" in p.stdout


# --- Beispiel 2 (Skript-Seite) ---------------------------------------------------
def test_bsp2_null_prs(gh):
    b = json_lauf(gh)
    assert b["prs"] == [] and b["tickets"] == [] and b["melden"] == []


# --- Beispiel 3 ------------------------------------------------------------------
def test_bsp3_mitternacht_ortszeit(gh):
    gh.cfg["prs"] = [pr(1, "Ticket #1: a", merged=ortszeit_utc(2026, 11, 13, 23, 30)),
                     pr(2, "Ticket #2: b", merged=ortszeit_utc(2026, 11, 14, 0, 5))]
    b = json_lauf(gh)
    assert [p["nr"] for p in b["prs"]] == [1]


def test_fenster_rand_genau_mitternacht_gehoert_nicht_dazu(gh):
    gh.cfg["prs"] = [pr(1, "Ticket #1: a", merged=ortszeit_utc(2026, 11, 14, 0, 0)),
                     pr(2, "Ticket #2: b", merged=ortszeit_utc(2026, 11, 13, 0, 0)),
                     pr(3, "Ticket #3: c", merged=ortszeit_utc(2026, 11, 12, 23, 59))]
    b = json_lauf(gh)
    assert [p["nr"] for p in b["prs"]] == [2]


def test_suchbegriff_mit_zone_und_limit(gh):
    json_lauf(gh)
    aufruf = [a for a in gh.aufrufe() if a[:2] == ["pr", "list"]][0]
    assert aufruf[aufruf.index("--limit") + 1] == "101"
    suche = aufruf[aufruf.index("--search") + 1]
    assert re.fullmatch(r"merged:2026-11-13T00:00:00[+-]\d\d:\d\d\.\.2026-11-14T00:00:00[+-]\d\d:\d\d", suche), suche
    assert "--base" in aufruf and "--state" in aufruf


# --- Beispiel 4 (Skript-Seite) ---------------------------------------------------
def test_bsp4_pr_list_fehler_exit_1(gh):
    gh.cfg["pr_fehler"] = True
    p = gh.lauf("--tag", TAG, "--json")
    assert p.returncode == 1 and p.stdout.strip() == ""
    assert "FEHLER" in p.stderr and "Traceback" not in p.stderr
    assert len([a for a in gh.aufrufe() if a[:2] == ["pr", "list"]]) == 1      # kein zweiter Versuch


# --- Beispiel 5 ------------------------------------------------------------------
def test_bsp5_101_prs_werden_auf_100_gekuerzt(gh):
    gh.cfg["prs"] = [pr(n, "Ticket #%d: s" % (1000 + n % 3)) for n in range(1, 102)]
    b = json_lauf(gh)
    assert len(b["prs"]) == 100
    assert b["warnungen"] == [{"text": KUERZUNG}]


# --- weitere Faelle ---------------------------------------------------------------
def test_ticket_aus_zweigname_und_ohne_ticket(gh):
    gh.cfg["prs"] = [pr(1, "Ohne Nummer im Titel", zweig="ticket/1234-etwas"),
                     pr(2, "Auch ohne", zweig="dependabot/foo")]
    b = json_lauf(gh)
    assert [p["ticket"] for p in b["prs"]] == [1234, None]
    gruppen = {t["ticket"]: t for t in b["tickets"]}
    assert gruppen[1234]["prs"] == [1] and gruppen[None]["prs"] == [2]
    assert gruppen[None]["zustand"] == ""
    # ohne Ticket gibt es keinen issue view dafuer
    assert [a[2] for a in gh.aufrufe() if a[:2] == ["issue", "view"]] == ["1234"]


def test_issue_view_fehler_ist_warnung_slug_bleibt(gh):
    gh.cfg["prs"] = drei_prs()
    gh.cfg["issue_fehler"] = ["1881"]
    b = json_lauf(gh)
    assert len(b["warnungen"]) == 1 and "#1881" in b["warnungen"][0]["text"]
    t = {x["ticket"]: x for x in b["tickets"]}
    assert t[1881]["titel"] == "dritter-slug" and t[1881]["zustand"] == ""
    assert t[1750]["titel"] == "Titel 1750"


def test_ein_issue_view_je_verschiedener_ticketnummer(gh):
    gh.cfg["prs"] = drei_prs()
    json_lauf(gh)
    assert sorted(a[2] for a in gh.aufrufe() if a[:2] == ["issue", "view"]) == ["1750", "1881"]


def test_nur_lesende_gh_aufrufe(gh):
    gh.cfg["prs"] = drei_prs()
    json_lauf(gh)
    unterbefehle = {tuple(a[:2]) for a in gh.aufrufe()}
    assert unterbefehle <= {("pr", "list"), ("issue", "view")}


def test_falscher_tag_ist_exit_1(gh):
    p = gh.lauf("--tag", "kaputt")
    assert p.returncode == 1 and "FEHLER" in p.stderr


def test_vertrag_mit_dem_starter(gh):
    gh.cfg["prs"] = drei_prs()
    ws.pruefe_ergebnis(json_lauf(gh))


# --- Starter-Seite (Beispiele 2 und 4) mit Fake-Huelle ----------------------------
AUFTRAG = """---
routine: pr-tag
skript: scripts/worker_pr_tag.py
modell: ja
worker_ticket: 1963
---
Lies die Ausgabe und schreibe den Bericht.
"""


from _worker_ablage import AblageAussen, texte, handlungen


class Fake(AblageAussen):
    """Aussen-Huelle ohne Netz/Modell; schreibt mit, was gerufen wurde."""

    def __init__(self, root, skript):
        super().__init__(root)
        self.skript = skript
        self.schreib = []
        self.adapter_argv = []
        self.prompt = None

    def git(self, *args):
        if args[:1] == ("fetch",):
            return ""
        if args[:1] == ("show",):
            return AUFTRAG
        if args[:1] == ("rev-parse",):
            return "a" * 40 if args[1] == "HEAD" else "b" * 40
        raise AssertionError(args)

    def festes_skript(self, skript_pfad, nur_pruefen):
        if isinstance(self.skript, Exception):
            raise self.skript
        return self.skript

    def waehle(self, *, benutzt=()):
        from _worker_ablage import wahl_aus_testdaten
        return wahl_aus_testdaten([("x", "m1")], benutzt=benutzt)

    def adapter(self, argv):
        self.adapter_argv.append(argv)
        self.prompt = Path(argv[argv.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        huelle = {"cli": "x", "model": "m1", "raw_output": "Gestern wurde nichts zusammengeführt.",
                  "meta": {"returncode": 0, "run_status": "ok"}}
        return 0, json.dumps(huelle), ""


@pytest.fixture
def ort(tmp_path):
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    (main / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (main / "scripts" / "worker_pr_tag.py").write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / "pr-tag.md").write_text(AUFTRAG, encoding="utf-8")
    return main


def starter(ort, fake):
    ausgabe = []
    rc = ws.starten("pr-tag", False, root=ort, main_root=ort, aussen=fake, heute=HEUTE, ausgabe=ausgabe.append)
    return rc


def kommentar_texte(fake):
    return texte(fake)


def marken(fake):
    return handlungen(fake)


def test_bsp2_starter_null_prs_kommentar_ohne_marke(gh, ort):
    p = gh.lauf("--json", "--tag", TAG)           # echte Skript-Ausgabe, gh-Fake ohne PRs
    assert p.returncode == 0, p.stderr
    daten = json.loads(p.stdout)
    f = Fake(ort, daten)
    assert starter(ort, f) == 0
    texte = kommentar_texte(f)
    assert len(texte) == 1 and marken(f) == []
    assert texte[0].split("\n")[0].startswith("pr-tag · Lauf 2026-11-14 · vorheriger Lauf ")
    assert '"prs": []' in f.prompt


def test_bsp4_starter_fehler_kommentar_eine_marke_kein_modell(ort):
    f = Fake(ort, ws.WorkerFehler("festes Skript endete mit Exit 1"))
    assert starter(ort, f) != 0
    texte = kommentar_texte(f)
    assert len(texte) == 1 and texte[0].startswith("pr-tag · Lauf 2026-11-14 · FEHLER")
    assert marken(f) == [True]
    assert f.adapter_argv == []


# --- Dateien ------------------------------------------------------------------------


