"""W-LANGFUSE-BEWERTUNG-1 E1/E2/E3: Befehle `fund` und `welle`
(scripts/langfuse_bewertung.py), `spuren_backend.score_haengen` und der
Anschluss am Welle-Abschluss (`pruefvorgang_zaehler.drucke_abschluss_baustein`)
— HTTP komplett gemockt.

Kein Netz, kein echter Schluessel: `_anfrage` wird ersetzt; die Schluessel-Variablen
tragen nur Platzhalter (Test-Spuren-Sperre).
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import langfuse_bewertung as lb  # noqa: E402
import pruefvorgang_zaehler as pz  # noqa: E402
import spuren_backend as sb  # noqa: E402

PID = "935ab25e9085"
WELLE = "W-LANGFUSE-BAUM-1"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Ein echter Kindprozess startet scripts/langfuse_bewertung.py ohne PYTHONPATH; nur so "
                         "laeuft die dynamische Importkette utils/experiment_backend im frischen Interpreter, "
                         "waehrend sie im Testprozess schon auf sys.path liegt.",
    zustaendig="Ticket #1510",
)


def test_stichprobe_cli_ohne_pythonpath(tmp_path):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    # Netzgrenze: fehlende Anbindung stoppt nach dem echten dynamischen
    # utils-/experiment_backend-Import, aber vor SDK und Netz-Zugriff.
    for name in ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        env.pop(name, None)
    ziel = tmp_path / "ziehung.json"
    # 60 s: grosszuegiger Test-Haengerschutz nach testbau H6, kein Pipeline-Limit.
    result = subprocess.run(
        [sys.executable, "scripts/langfuse_bewertung.py", "stichprobe", "--datei", str(ziel)],
        cwd=_WURZEL, env=env, capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=60,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "VoraussetzungFehlt: Langfuse-Anbindung nicht moeglich" in result.stderr
    assert "LANGFUSE_BASE_URL" in result.stderr
    assert "ModuleNotFoundError" not in result.stderr
    assert not ziel.exists()


def _go_item(n, model="m", art="audit", stand="sauber", verdict="GO", text="Papier"):
    return {"id": "item-%d" % n, "created_at": None,
            "input": {"prompt": "Prompt", "papier": [{"name": "p", "text": text}]},
            "expected": {"verdict": verdict},
            "metadata": {"pruefung_id": "p%011d" % n, "pruef_platz": "0", "pruef_versuch": "1",
                         "model": model, "pruef_art": art, "stand": stand, "commit": "abc"}}


def _go_historie(items):
    scores, huellen = [], {}
    for e in items:
        m = e["metadata"]
        scores.append({"id": lb._go_kennung(m),
                       "subject": {"kind": "observation", "id": e["id"]}})
        huellen.setdefault(m["pruefung_id"], []).append(
            {"id": e["id"], "extra": {"metadata": m}})
    return scores, huellen


def _landung_git(*, betreff="Ticket #1510: Stand", merge="200\n", aufloesbar=True,
                  fetch_ok=True, fehler_bei=None, patch_gelandet=True,
                  merge_betreff="Merge pull request #123 from Hans-Henschel/ticket/1510-test"):
    """Git-Systemgrenze gefaelscht: keine Netz- oder Git-Aufrufe im Test."""
    aufrufe = []

    def git(args, *, input=None):
        aufrufe.append(args)
        befehl = args[0]
        if befehl == "fetch":
            assert args == ["fetch", "origin", "main"]
            return SimpleNamespace(returncode=0 if fetch_ok else 1, stdout="", stderr="Fetch kaputt")
        if befehl == "cat-file":
            assert args == ["cat-file", "--batch-check=%(objectname) %(objecttype)"]
            assert input == "abc^{commit}\n"
            text = "abc commit\n" if aufloesbar else "abc^{commit} missing\n"
        elif befehl == "show":
            if "-s" in args:
                assert args == ["show", "-s", "--format=%ct%n%s", "abc", "--"]
                text = "100\n" + betreff + "\n"
            else:
                assert args == ["show", "--format=commit %H", "--no-merges",
                                *_landung_diff_optionen(), "abc", "--"]
                text = "Original-Patch\n"
        elif befehl == "log" and args[1] == "origin/main":
            assert args == ["log", "origin/main", "--merges", "--format=%H %ct %s",
                              "--fixed-strings", "--grep=/ticket/1510-", "--"]
            text = "".join("%s %s %s\n" % ("e" * 40, z, merge_betreff) for z in merge.splitlines())
        elif befehl == "log":
            assert args == ["log", "e" * 40 + "^2", "^" + "e" * 40 + "^1",
                            "--no-merges", "--format=commit %H", "-p", *_landung_diff_optionen(), "--"]
            text = "Rebase-Patch\n" if patch_gelandet else "Anderer-Patch\n"
        elif befehl == "patch-id":
            assert args == ["patch-id", "--verbatim"]
            assert input in ("Original-Patch\n", "Rebase-Patch\n", "Anderer-Patch\n")
            text = ("d" if input != "Anderer-Patch\n" else "f") * 40 + " " + "a" * 40 + "\n"
        else:
            pytest.fail("Unerwarteter Git-Aufruf: %r" % args)
        return SimpleNamespace(returncode=1 if befehl == fehler_bei else 0,
                               stdout=text, stderr="Git kaputt" if befehl == fehler_bei else "")

    return git, aufrufe


def _landung_diff_optionen():
    return ["--no-ext-diff", "--no-textconv", "--binary", "--full-index", "--no-renames",
            "--diff-algorithm=myers", "--unified=3", "--no-color"]


@pytest.fixture(autouse=True)
def _git_landung_gefaelscht(monkeypatch):
    git, _ = _landung_git()
    monkeypatch.setattr(lb, "_stichprobe_git", git)


@pytest.mark.parametrize("merge", ["200\n", "100\n", "99\n200\n"])
def test_landung_gelandet_im_pool_und_fetch_einmal(merge):
    git, aufrufe = _landung_git(merge=merge)
    items = [_go_item(1), _go_item(2)]
    assert lb.stichprobe_pool(items, git=git) == (items, 0, 2)
    assert aufrufe[0] == ["fetch", "origin", "main"]
    assert [a[0] for a in aufrufe] == ["fetch", "cat-file", "show", "log", "show", "patch-id", "log", "patch-id"]


@pytest.mark.parametrize("optionen,grund", [
    ({"merge": "99\n"}, "nicht gelandet"),
    ({"merge": ""}, "nicht gelandet"),
    ({"patch_gelandet": False}, "nicht gelandet"),
    ({"betreff": "Ohne Ticket"}, "Ticket nicht bestimmbar"),
    ({"betreff": "Prefix Ticket #1510: Stand"}, "Ticket nicht bestimmbar"),
    ({"aufloesbar": False}, "Commit nicht aufloesbar"),
])
def test_landung_ausschluss_getrennt_gezaehlt(optionen, grund):
    git, _ = _landung_git(**optionen)
    items = [_go_item(1), _go_item(2)]
    gruende = {}
    assert lb.stichprobe_pool(items, git=git, gruende=gruende) == ([], 2, 2)
    assert gruende[grund] == 2 and sum(gruende.values()) == 2
    gezogen, zeilen = lb.stichprobe_ziehen(items, [], git=git)
    assert gezogen == []
    assert "ausgeschlossen: 2 von 2" in zeilen[0]
    assert "davon %s: 2" % grund in zeilen


def test_landung_fetch_fehler_laut_ohne_datei(monkeypatch, tmp_path, capsys):
    git, aufrufe = _landung_git(fetch_ok=False)
    monkeypatch.setattr(lb, "_stichprobe_git", git)
    monkeypatch.setattr(lb, "_go_eintraege_lesen", lambda: [_go_item(1)])
    monkeypatch.setattr(lb, "go_scores_lesen", lambda name: [])
    ziel = tmp_path / "ziehung.json"
    assert lb.main(["stichprobe", "--datei", str(ziel)]) == 1
    assert "git fetch origin main gescheitert: Fetch kaputt" in capsys.readouterr().err
    assert not ziel.exists()
    assert aufrufe == [["fetch", "origin", "main"]]


@pytest.mark.parametrize("befehl", ["cat-file", "show", "log", "patch-id"])
def test_landung_git_lesefehler_laut(befehl):
    git, _ = _landung_git(fehler_bei=befehl)
    with pytest.raises(sb.SpurenBackendFehler, match="Git kaputt"):
        lb.stichprobe_pool([_go_item(1)], git=git)


def test_landung_spaeterer_merge_anderer_stand_reicht_nicht():
    git, aufrufe = _landung_git(patch_gelandet=False)
    gruende = {}
    assert lb.stichprobe_pool([_go_item(1)], git=git, gruende=gruende) == ([], 1, 1)
    assert gruende["nicht gelandet"] == 1
    assert aufrufe[-1] == ["patch-id", "--verbatim"]


def test_landung_rebase_auf_weitergelaufenes_main_anderer_gesamtbaum():
    # Modell: main aendert andere.txt, der Ticket-Commit nur fall.txt. Daher
    # unterscheiden sich Commit-ID und Gesamtbaum, nicht aber dessen Patch.
    # Keine echten Git-Aufrufe: Systemgrenze patch-id ist explizit gefaelscht.
    basis, aufrufe = _landung_git()
    diff = ("diff --git a/fall.txt b/fall.txt\n"
            "index " + "1" * 40 + ".." + "2" * 40 + " 100644\n"
            "--- a/fall.txt\n+++ b/fall.txt\n@@ -1 +1 @@\n-alt\n+neu\n")
    original = "commit " + "a" * 40 + "\n" + diff
    rebased = "commit " + "b" * 40 + "\n" + diff
    patches = []

    def git(args, *, input=None):
        if args[0] == "show" and "-s" not in args:
            return SimpleNamespace(returncode=0, stdout=original, stderr="")
        if args[0] == "log" and args[1] != "origin/main":
            return SimpleNamespace(returncode=0, stdout=rebased, stderr="")
        if args[0] == "patch-id":
            assert args == ["patch-id", "--verbatim"]
            assert input in (original, rebased)
            patches.append(input)
            return SimpleNamespace(returncode=0, stdout="d" * 40 + " " + input.split()[1] + "\n", stderr="")
        return basis(args, input=input)

    items = [_go_item(1)]
    assert lb.stichprobe_pool(items, git=git) == (items, 0, 1)
    assert patches == [original, rebased]
    assert not any("%T" in arg for args in aufrufe for arg in args)


def test_landung_leerer_patch_keine_landung():
    basis, _ = _landung_git()

    def git(args, **kwargs):
        if args[0] == "patch-id":
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return basis(args, **kwargs)

    assert lb.stichprobe_pool([_go_item(1)], git=git) == ([], 1, 1)


def test_landung_defekte_patch_id_laut():
    basis, _ = _landung_git()

    def git(args, **kwargs):
        if args[0] == "patch-id":
            return SimpleNamespace(returncode=0, stdout="defekte Antwort\n", stderr="")
        return basis(args, **kwargs)

    with pytest.raises(sb.SpurenBackendFehler, match="ungueltige Patch-ID"):
        lb.stichprobe_pool([_go_item(1)], git=git)


@pytest.mark.parametrize("betreff", [
    "Merge pull request #123 from Hans-Henschel/ticket/9999-test",
    "Merge pull request #123 from Hans-Henschel/ticket/15100-test",
    "Notiz /ticket/1510-test",
    "Merge pull request #123 from Hans-Henschel/ticket/9999-test /ticket/1510-test",
])
def test_landung_ticket_nur_im_nachrichtentext_reicht_nicht(betreff):
    # --grep kann wegen einer Erwaehnung im Body treffen; selbst ein identischer
    # Patch im fremden Merge darf dann keine Landung dieses Tickets belegen.
    git, aufrufe = _landung_git(merge_betreff=betreff)
    assert lb.stichprobe_pool([_go_item(1)], git=git) == ([], 1, 1)
    assert not any(a[0] == "patch-id" for a in aufrufe)


def test_landung_patch_lesefehler_laut():
    basis, _ = _landung_git()

    def git(args, **kwargs):
        if args[0] == "log" and args[1] != "origin/main":
            return SimpleNamespace(returncode=128, stdout="", stderr="Baum kaputt")
        return basis(args, **kwargs)

    with pytest.raises(sb.SpurenBackendFehler, match="Baum kaputt"):
        lb.stichprobe_pool([_go_item(1)], git=git)


@pytest.mark.parametrize("stdout,stderr", [
    ("abc^{commit} missing\n", "Repository kaputt"),
    ("abc^{commit} ambiguous\n", ""),
    ("", ""),
])
def test_landung_cat_file_kein_stiller_ausschluss_bei_defekt(stdout, stderr):
    basis, _ = _landung_git()

    def git(args, **kwargs):
        if args[0] == "cat-file":
            return SimpleNamespace(returncode=0, stdout=stdout, stderr=stderr)
        return basis(args, **kwargs)

    with pytest.raises(sb.SpurenBackendFehler, match="Landungs-Pruefung"):
        lb.stichprobe_pool([_go_item(1)], git=git)


def _go_v3(body):
    # Reale GET-v3-Form statt POST-Body: KEIN observationId auf oberster Ebene.
    return {"id": body["id"], "name": body["name"], "value": body["value"],
            "comment": body.get("comment"),
            "subject": {"kind": "observation", "id": body["observationId"],
                        "traceId": body["traceId"]}}


def test_w8b_stichprobe_20_gleichmaessig_wenigste_zuerst_und_keine_wiederholung():
    import numpy as np
    items = [_go_item(i, model="m%02d" % (i % 26)) for i in range(78)]
    # Schon nachgeprueft, genau ein Fall in m00. Restliche 25 Zellen zuerst.
    scores, huellen = _go_historie(items[:1])
    gezogen, zeilen = lb.stichprobe_ziehen(items, scores, np.random.default_rng(7), score_huellen=huellen)
    assert len(gezogen) == 20
    assert len({e["id"] for e in gezogen}) == 20
    assert {e["metadata"]["model"] for e in gezogen} == {"m%02d" % i for i in range(1, 21)}
    assert all(lb._go_kennung(e["metadata"]) != scores[0]["id"] for e in gezogen)
    assert "ausgeschlossen: 0 von 78" in zeilen[0]


def test_w8b_stichprobe_ueberschuss_und_filter():
    import numpy as np
    items = [_go_item(0, "a")] + [_go_item(i, "b") for i in range(1, 31)]
    items += [_go_item(100, stand="unsauber"), _go_item(101, stand="unbekannt"),
              _go_item(102, verdict="NO-GO")]
    items += [_go_item(110 + i, text=m.replace("/", "\\")) for i, m in enumerate(lb.HILFSDATEI_MUSTER)]
    gezogen, zeilen = lb.stichprobe_ziehen(items, [], np.random.default_rng(1))
    assert len(gezogen) == 20
    assert sum(e["metadata"]["model"] == "a" for e in gezogen) == 1
    assert all(e["metadata"]["stand"] == "sauber" for e in gezogen)
    assert "ausgeschlossen: 3 von 34" in zeilen[0]
    # Auch den Pool selbst pruefen: Mutation ohne stand-Filter muss rot werden.
    pool, _, n = lb.stichprobe_pool(items)
    assert n == 34 and len(pool) == 31
    assert all(e["metadata"]["stand"] == "sauber" for e in pool)
    assert "weniger als 15 Zellen" in zeilen[-1]


def test_w8b_stichprobe_ein_fall_je_pruefung_platz_zaehlstaende():
    import numpy as np
    alt = _go_item(0, "a")
    neu = dict(alt, id="neuer-versuch", metadata=dict(alt["metadata"], pruef_versuch="2"))
    weitere = [_go_item(i, "b") for i in range(1, 5)]
    gezogen, _ = lb.stichprobe_ziehen([alt, neu] + weitere, [], np.random.default_rng(1))
    assert len(gezogen) == 5 and neu in gezogen and alt not in gezogen
    scores, huellen = _go_historie([alt])
    gezogen, _ = lb.stichprobe_ziehen([alt, neu] + weitere,
                                    scores, np.random.default_rng(1), score_huellen=huellen)
    assert len(gezogen) == 4 and neu not in gezogen and alt not in gezogen


@pytest.mark.parametrize("historisch,angebot_a,erwartet_a", [(100, 30, 20), (4, 30, 12), (100, 3, 3)])
def test_w8b_stichprobe_gleicht_historische_fallzahlen_bei_jeder_zuteilung_aus(
        historisch, angebot_a, erwartet_a):
    import numpy as np
    alt = [_go_item(i, "b") for i in range(historisch)]
    neu = ([_go_item(1000 + i, "a") for i in range(angebot_a)]
           + [_go_item(2000 + i, "b") for i in range(30)])
    scores, huellen = _go_historie(alt)
    gezogen, _ = lb.stichprobe_ziehen(alt + neu, scores, np.random.default_rng(1), score_huellen=huellen)
    assert len(gezogen) == 20
    assert sum(e["metadata"]["model"] == "a" for e in gezogen) == erwartet_a
    assert len({lb._go_kennung(e["metadata"]) for e in gezogen}) == 20


def test_w8b_cli_stichprobe_schreibt_liste(monkeypatch, tmp_path, capsys):
    import experiment_backend
    aufrufe = []
    def lesen(name):
        aufrufe.append(name)
        return [_go_item(1)] if name.endswith("audit") else []
    monkeypatch.setattr(experiment_backend, "beispiele_lesen", lesen)
    monkeypatch.setattr(sb, "_anfrage", lambda *a, **kw: {"data": [], "meta": {}})
    ziel = tmp_path / "ziehung.json"
    assert lb.main(["stichprobe", "--datei", str(ziel)]) == 0
    assert json.loads(ziel.read_text(encoding="utf-8"))[0]["metadata"]["stand"] == "sauber"
    assert aufrufe == ["ks-pruefurteil-" + a for a in ("audit", "plan", "kontra")]
    assert "gezogen: 1 von 20" in capsys.readouterr().out


def test_w8b_fehlender_papiertext_wird_laut_ausgeschlossen():
    items = [_go_item(1, text=None), _go_item(2)]
    gezogen, zeilen = lb.stichprobe_ziehen(items, [])
    assert gezogen == [items[1]]
    assert "ausgeschlossen: 1 von 2" in zeilen[0]
    assert "fehlender Papier-Text: 1" in zeilen[1]


def test_w8b_historie_zaehlt_subject_statt_ersten_versuch(monkeypatch):
    import numpy as np
    alt = _go_item(0, "a")
    neu = dict(alt, id="versuch2", metadata=dict(alt["metadata"], model="b", pruef_versuch="2"))
    scores, huellen = _go_historie([neu])
    aufrufe = []
    def lesen(pid, *args, **kwargs):
        aufrufe.append(pid)
        assert kwargs["vollstaendig"] is True
        return huellen[pid]
    monkeypatch.setattr(sb, "huellen_zu_pruefung", lesen)
    angebot = [_go_item(100 + i, "a") for i in range(20)]
    angebot += [_go_item(200 + i, "b") for i in range(20)]
    gezogen, _ = lb.stichprobe_ziehen([alt, neu] + angebot, scores, np.random.default_rng(1))
    # Historie a=0,b=1: bei 20 neuen Faellen a=11,b=9 (alphabetischer Gleichstand).
    assert sum(e["metadata"]["model"] == "a" for e in gezogen) == 11
    assert aufrufe == [neu["metadata"]["pruefung_id"]]
    assert alt not in gezogen and neu not in gezogen


@pytest.mark.parametrize("sichturteil", ["bestaetigt", "verworfen"])
def test_w8b_go_vermerke_upsert_sichtung_unberuehrt_offen(monkeypatch, sichturteil):
    import experiment_backend
    item = _go_item(1, model="deepseek-v4.1-flash")
    item["metadata"]["pruefung_id"] = PID
    monkeypatch.setattr(experiment_backend, "beispiele_lesen",
                        lambda name: [item] if name.endswith("audit") else [])
    gespeichert = {}
    def anfrage(methode, pfad, params=None, body=None):
        if methode == "POST":
            gespeichert[body["id"]] = dict(body)
            return {}
        if pfad.endswith("/v3/scores"):
            return {"data": [_go_v3(s) for s in gespeichert.values() if s["name"] == params["name"]], "meta": {}}
        return {"data": [_beob(0, 0)], "meta": {}}
    monkeypatch.setattr(sb, "_anfrage", anfrage)
    lb.go_vermerk(PID, 0, "stimmte")
    lb.go_vermerk(PID, 0, "uebersehen", "Text\nBELEG: a.py:2\nEINWAND: Fehler\nignorieren")
    k = PID + "-0-go_nachpruefung"
    assert len(gespeichert) == 1
    assert gespeichert[k]["dataType"] == "CATEGORICAL"
    assert gespeichert[k]["comment"] == "BELEG: a.py:2\nEINWAND: Fehler"
    vorher = dict(gespeichert[k])
    assert "BELEG: a.py:2" in "\n".join(lb.go_sichtung_offen())
    lb.go_vermerk(PID, 0, "unentscheidbar", "BELEG: Fremd-Repo fehlt", sichtung=True)
    assert gespeichert[PID + "-0-go_sichtung"]["value"] == "ausstehend"
    assert gespeichert[PID + "-0-go_sichtung"]["comment"].startswith("UEBERSPRUNGEN: BELEG: Fremd-Repo fehlt")
    assert lb.go_sichtung_liste() == [(PID, 0, "BELEG: a.py:2\nEINWAND: Fehler", True)]
    assert lb.go_sichtung_offen() == []
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: neuer Beleg")
    assert lb.go_sichtung_liste()[0][3] is False
    assert lb.go_sichtung_offen()
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: a.py:2\nEINWAND: Fehler")
    lb.go_vermerk(PID, 0, "bestaetigt", sichtung=True)
    lb.go_vermerk(PID, 0, "verworfen", sichtung=True)
    assert len(gespeichert) == 2 and gespeichert[k] == vorher
    assert lb.go_sichtung_offen() == []
    lb.go_vermerk(PID, 0, sichturteil, sichtung=True)
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: a.py:2\nEINWAND: Fehler")
    assert gespeichert[PID + "-0-go_sichtung"]["value"] == sichturteil
    lb.go_vermerk(PID, 0, "stimmte")
    assert gespeichert[PID + "-0-go_sichtung"]["value"] == "ausstehend"
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: neuer Hinweis")
    assert "neuer Hinweis" in "\n".join(lb.go_sichtung_offen())
    lb.go_vermerk(PID, 0, sichturteil, sichtung=True)
    # Auch ein anderer Beleg zum selben Urteil braucht erneute Sichtung.
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: andere Stelle")
    assert gespeichert[PID + "-0-go_sichtung"]["value"] == "ausstehend"
    assert "andere Stelle" in "\n".join(lb.go_sichtung_offen())
    # Andere Urteile ohne Sichtung sind keine offenen Hinweise.
    gespeichert.clear()
    lb.go_vermerk(PID, 0, "unentscheidbar")
    assert lb.go_sichtung_offen() == []
    lb.go_vermerk(PID, 0, "stimmte")
    assert lb.go_sichtung_offen() == []


def test_w8b_kommentar_laut_gekuerzt(monkeypatch, capsys):
    import experiment_backend
    item = _go_item(1, model="deepseek-v4.1-flash")
    item["metadata"]["pruefung_id"] = PID
    monkeypatch.setattr(experiment_backend, "beispiele_lesen",
                        lambda name: [item] if name.endswith("audit") else [])
    monkeypatch.setattr(lb, "go_scores_lesen", lambda name: [])
    server = _installiere(monkeypatch, [_beob(0, 0)])
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: " + "x" * lb.GO_KOMMENTAR_MAX)
    kommentar = server.posts[0]["comment"]
    assert len(kommentar) == lb.GO_KOMMENTAR_MAX
    assert "GEKUERZT" in kommentar and "BAUCH ungemessen" in kommentar
    assert "Kommentar gekuerzt" in capsys.readouterr().err


def test_w8b_vermerk_und_sichtung_am_gezogenen_go_statt_spaeterem_nogo(monkeypatch):
    import experiment_backend
    import numpy as np
    go = _go_item(1, model="original")
    go["metadata"]["pruefung_id"] = PID
    nogo = dict(go, id="nogo", expected={"verdict": "NO-GO"},
                metadata=dict(go["metadata"], pruef_versuch="2", model="anderes"))
    items = [go, nogo]
    monkeypatch.setattr(experiment_backend, "beispiele_lesen",
                        lambda name: list(items) if name.endswith("audit") else [])
    huellen = [_beob(0, 0, "1", "original"), _beob(1, 0, "2", "anderes")]
    gespeichert = {}
    def anfrage(methode, pfad, params=None, body=None):
        if methode == "POST":
            gespeichert[body["id"]] = dict(body)
            return {}
        if pfad.endswith("/v3/scores"):
            return {"data": [_go_v3(s) for s in gespeichert.values() if s["name"] == params["name"]], "meta": {}}
        return {"data": list(huellen), "meta": {}}
    monkeypatch.setattr(sb, "_anfrage", anfrage)
    gezogen, _ = lb.stichprobe_ziehen(items, [], np.random.default_rng(1))
    assert gezogen == [go]
    # Neuer sauberer GO ZWISCHEN Ziehung und erstem Vermerk: ohne Identitaet
    # laut ablehnen, mit Versuch aus der Liste den Original-Lauf beschreiben.
    items.append(dict(go, id="go3", metadata=dict(go["metadata"], pruef_versuch="3", model="neu")))
    huellen.append(_beob(2, 0, "3", "neu"))
    with pytest.raises(sb.SpurenBackendFehler, match="mehrere GO-Versuche"):
        lb.go_vermerk(PID, 0, "uebersehen")
    assert gespeichert == {}
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: original.py:1", versuch=1)
    k = PID + "-0-go_nachpruefung"
    assert gespeichert[k]["observationId"] == "obs-0"
    vorher = dict(gespeichert[k])
    # Auch ein inzwischen neuer sauberer GO darf die Sichtung nicht umhaengen.
    lb.go_vermerk(PID, 0, "bestaetigt", sichtung=True)
    assert gespeichert[PID + "-0-go_sichtung"]["observationId"] == "obs-0"
    assert gespeichert[k] == vorher
    lb.go_vermerk(PID, 0, "stimmte")
    assert len(gespeichert) == 2 and gespeichert[k]["observationId"] == "obs-0"
    # Verschwundene Zielhuelle: laut abbrechen, keine andere Huelle beschreiben.
    huellen.pop(0)
    with pytest.raises(sb.SpurenBackendFehler, match="GO-Zielhuelle nicht eindeutig"):
        lb.go_vermerk(PID, 0, "unentscheidbar")
    assert gespeichert[k]["value"] == "stimmte"


def test_w8b_cli_sichtung_offen_und_fehler(monkeypatch, capsys):
    monkeypatch.setattr(sb, "_anfrage", lambda *a, **kw: {"data": [], "meta": {}})
    assert lb.main(["go_sichtung", "--offen"]) == 0
    assert "keine offenen Hinweise" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        lb.main(["go_sichtung", "--offen", "--platz", "0"])
    assert exc.value.code == 2
    with pytest.raises(SystemExit):
        lb.main(["go_sichtung", "--pruefung", PID])
    def kaputt(*a, **kw):
        raise sb.SpurenBackendFehler("Lesefehler")
    monkeypatch.setattr(sb, "_anfrage", kaputt)
    assert lb.main(["go_sichtung", "--offen"]) == 1
    assert "Lesefehler" in capsys.readouterr().err


def test_w8b_scores_cursor_vollstaendig_und_fehler_laut(monkeypatch):
    aufrufe = []
    def anfrage(m, p, params):
        aufrufe.append(dict(params))
        return {"data": [{"id": str(len(aufrufe))}],
                "meta": {"cursor": "weiter"} if len(aufrufe) == 1 else {}}
    monkeypatch.setattr(sb, "_anfrage", anfrage)
    assert len(lb.go_scores_lesen(lb.GO_NACHPRUEFUNG)) == 2
    assert aufrufe[1]["cursor"] == "weiter" and aufrufe[0]["fields"] == "subject,details"
    monkeypatch.setattr(sb, "_anfrage", lambda *a: {"data": [], "meta": {"cursor": "gleich"}})
    with pytest.raises(sb.SpurenBackendFehler, match="wiederholter Cursor"):
        lb.go_scores_lesen(lb.GO_NACHPRUEFUNG)


@pytest.fixture(autouse=True)
def _sauber(monkeypatch):
    monkeypatch.delenv("KS_SPUREN_BACKEND", raising=False)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:3100")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-platzhalter")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-platzhalter")


def _beob(nr, platz, versuch="1", model="deepseek-v4.1-flash", pid=PID):
    meta = {"pruefung_id": pid, "pruef_platz": str(platz), "model": model}
    if versuch is not None:
        meta["pruef_versuch"] = versuch
    return {"id": "obs-%d" % nr, "traceId": "tr-%d" % nr, "name": sb.HUELLE_NAME,
            "startTime": "2026-10-24T04:29:0%dZ" % nr, "metadata": meta}


class Server:
    """Ersatz fuer sb._anfrage: eine Seite Beobachtungen, merkt sich POSTs.

    `metriken` beantwortet den v2/metrics-Aufruf von `_urteile_haengen`; ohne
    Angabe bleibt das Verhalten der E1-Tests unveraendert."""

    def __init__(self, beobachtungen, fehler_bei_post=None, metriken=None):
        self.beobachtungen = beobachtungen
        self.fehler_bei_post = fehler_bei_post
        self.metriken = metriken
        self.aufrufe = []

    def __call__(self, methode, pfad, params=None, body=None):
        self.aufrufe.append((methode, pfad, params, body))
        if pfad.endswith("/observations"):
            return {"data": list(self.beobachtungen), "meta": {}}
        if pfad.endswith("/metrics"):
            return {"data": list(self.metriken or [])}
        if pfad.endswith("/v3/scores"):
            # Persistierte Scores an der HTTP-Grenze, inklusive bestehender Alt-ID.
            aktuell = {p["id"]: p for p in self.posts}
            return {"data": [dict(id=p["id"], subject={"kind": "observation",
                            "id": p["observationId"]}) for p in aktuell.values()
                            if p["name"] == params["name"]], "meta": {}}
        if self.fehler_bei_post:
            raise self.fehler_bei_post
        return {"id": body.get("id") if body else None}

    @property
    def posts(self):
        return [a[3] for a in self.aufrufe if a[0] == "POST"]


def _installiere(monkeypatch, beobachtungen, **kw):
    server = Server(beobachtungen, **kw)
    monkeypatch.setattr(sb, "_anfrage", server)
    return server


def _fund_probe(tmp_path, monkeypatch, *, fehlend=False, versuch=1, fehler=False):
    """Echtes Inventar -> gemeinsamer Abgleich -> Landen-Schreiber -> HTTP.

    Nachbar test_fund_schreibt_genau_einen_score prueft nur den alten
    Lauf-Wert; weder Fund-Inventar noch Einordnung kommt dort vor.
    """
    import pruef_zeilen as pz
    import ticket_sitzung as ts
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    ids = ["gc-%s-r1-s0-v%d-%d" % (PID, versuch, i) for i in (1, 2, 3)]
    bericht = tmp_path / "funde.md"
    if not fehlend:
        bericht.write_text("\n\n".join(fid + "\n- **EINWAND:** scripts/x.py:1 Fehler"
                                      for fid in ids), encoding="utf-8")
    inventar = dict(schema=1, ticket="3639", lauf=PID, basis="a" * 40,
                    kopf="b" * 40, baum="c" * 40, bereich=["scripts"],
                    abgeschlossen=True, quellen={"pi/pruefer": dict(
                        status="erfolgreich", bericht="funde.md", fund_ids=ids)})
    body = pz.baue_kommentar(station="audit", pruef_kennung=PID,
        fingerabdruck="a" * 64, plan_paare=[("plan.md", "b" * 64)],
        urteile=[("pi/pruefer", "GO")], fundstelle="funde.md", einwaende=[],
        antwort=[pz.audit_inventar_text(inventar)])
    abschnitt = "\n".join("pi/pruefer · %s · %s · %s" % (fid, wert, beleg)
        for fid, wert, beleg in zip(ids, "AAG", ["behoben commit 1234567",
            "behoben commit 1234567", "scripts/x.py:1"]))
    maengel, inventare = pz.audit_fund_abgleich([{"body": body}], "3639", abschnitt)
    assert maengel == []
    assert inventare == [inventar]
    maengel, _, zeilen = pz.audit_fund_zeilen([{"body": body}], "3639", abschnitt)
    assert maengel == []

    class FundServer(Server):
        def __call__(self, methode, pfad, params=None, body=None):
            if fehler and methode == "POST" and body["id"].endswith("-2"):
                self.aufrufe.append((methode, pfad, params, body))
                raise sb.SpurenBackendFehler("Schreiben fehlgeschlagen\nzweite Zeile")
            return super().__call__(methode, pfad, params, body)

    server = FundServer([_beob(0, 0, "1"), _beob(1, 0, "2")])
    monkeypatch.setattr(sb, "_anfrage", server)
    return ts, zeilen, server


def test_landen_schreibt_je_einwand_einen_wert(tmp_path, monkeypatch, capsys):
    """Faengt fehlende Einzelwerte; Nachbar test_fund_schreibt_genau_einen_score: Laufwert."""
    ts, zeilen, server = _fund_probe(tmp_path, monkeypatch)
    ts._fund_einordnungen_schreiben("3639", zeilen, tmp_path)
    assert [p["value"] for p in server.posts] == list("AAG")
    assert {p["name"] for p in server.posts} == {"fund_einordnung"}
    assert {p["dataType"] for p in server.posts} == {"CATEGORICAL"}
    assert [p["id"] for p in server.posts] == [PID + "-" + z["fund_id"] for z in zeilen]
    assert all(p["comment"] == "quelle=pi/pruefer; art=einwand; ticket=3639; lauf=" + PID
               for p in server.posts)
    assert len([a for a in server.aufrufe if a[1].endswith("/observations")]) == 1
    ausgabe = capsys.readouterr()
    assert "geschrieben=3; nicht geschrieben=0; Dauer=" in ausgabe.out
    assert ausgabe.err == ""
    ts._fund_einordnungen_schreiben("3639", zeilen, tmp_path)
    assert [p["id"] for p in server.posts[:3]] == [p["id"] for p in server.posts[3:]]


def test_ersetzter_versuch_trifft_genau_seine_huelle(tmp_path, monkeypatch):
    """Nachbar test_hoechster_versuch_gewinnt verlangt beim Laufwert gerade das Gegenteil."""
    ts, zeilen, server = _fund_probe(tmp_path, monkeypatch, versuch=1)
    ts._fund_einordnungen_schreiben("3639", zeilen, tmp_path)
    assert {p["observationId"] for p in server.posts} == {"obs-0"}


def test_schreibfehler_je_fund_ist_laut_und_haelt_nicht_an(tmp_path, monkeypatch, capsys):
    """Nachbar test_w2e2_schreibfehler_je_platz_laut_ohne_abbruch prueft Plaetze, keine Funde."""
    ts, zeilen, server = _fund_probe(tmp_path, monkeypatch, fehler=True)
    ts._fund_einordnungen_schreiben("3639", zeilen, tmp_path)
    ausgabe = capsys.readouterr()
    assert len(server.posts) == 3
    assert server.posts[-1]["value"] == "G"
    assert len(ausgabe.err.splitlines()) == 1
    assert zeilen[1]["fund_id"] in ausgabe.err
    assert "nicht geschrieben" in ausgabe.err
    assert "geschrieben=2; nicht geschrieben=1; Dauer=" in ausgabe.out


def test_fund_rohbeleg_fehlt_laut_und_spuren_aus_ohne_http(tmp_path, monkeypatch, capsys):
    """Nachbar test_e3_ohne_tor_keine_bewertung_und_kein_netz prueft nicht Einzelwerte/Art."""
    ts, zeilen, server = _fund_probe(tmp_path, monkeypatch, fehlend=True)
    ts._fund_einordnungen_schreiben("3639", zeilen, tmp_path)
    assert all("art=unbekannt" in p["comment"] for p in server.posts)
    assert len(capsys.readouterr().err.splitlines()) == 1
    server.aufrufe.clear()
    monkeypatch.setenv("KS_SPUREN_AN", "0")
    ts._fund_einordnungen_schreiben("3639", zeilen, tmp_path)
    assert server.aufrufe == []
    err = capsys.readouterr().err
    assert len(err.splitlines()) == 1
    assert "fund_einordnung nicht geschrieben" in err and "KS_SPUREN_AN" in err


def test_cr_anker_und_hinweis_ohne_geratene_art(tmp_path, monkeypatch, capsys):
    """Nachbar test_ersetzter_versuch_trifft_genau_seine_huelle hat nur gc-Einwaende."""
    ts, zeilen, server = _fund_probe(tmp_path, monkeypatch)
    z = zeilen[0]
    z["quelle"] = "code-review"
    z["fund_id"] = "cr-%s-abcdef0-1" % PID
    z["quell_daten"] = dict(bericht="cr.md", fund_ids=[z["fund_id"]])
    (tmp_path / "cr.md").write_text("## " + z["fund_id"] +
        "\nSchweregrad: P1\nEinwand ohne Praefix", encoding="utf-8")
    ts._fund_einordnungen_schreiben("3639", [z], tmp_path)
    assert server.posts[0]["observationId"] == "obs-0"
    assert "quelle=code-review; art=fund" in server.posts[0]["comment"]
    assert capsys.readouterr().err == ""
    (tmp_path / "cr.md").write_text(z["fund_id"] + "\n1) **HINWEIS**: Hinweis", encoding="utf-8")
    ts._fund_einordnungen_schreiben("3639", [z], tmp_path)
    assert "art=fund" in server.posts[-1]["comment"]
    assert capsys.readouterr().err == ""
    z["quell_daten"]["bericht"] = "nicht-vorhanden.md"
    ts._fund_einordnungen_schreiben("3639", [z], tmp_path)
    assert "art=fund" in server.posts[-1]["comment"]
    assert capsys.readouterr().err == ""


def test_gc_hinweis_bleibt_aus_rohbeleg_bestimmt(tmp_path, monkeypatch, capsys):
    """Nachbar test_cr_anker_und_hinweis_ohne_geratene_art hat nur cr-IDs.
    Faengt: Die neue feste Review-Art ueberschreibt auch gc-Hinweise.
    """
    ts, zeilen, server = _fund_probe(tmp_path, monkeypatch)
    z = zeilen[0]
    (tmp_path / "funde.md").write_text(
        z["fund_id"] + "\n1) **HINWEIS**: Hinweis", encoding="utf-8")
    ts._fund_einordnungen_schreiben("3639", [z], tmp_path)
    assert "quelle=pi/pruefer; art=hinweis" in server.posts[0]["comment"]
    assert capsys.readouterr().err == ""


ZWEI_PRUEFER = [_beob(0, 0, model="claude-opus-5-5"), _beob(1, 1)]


def _paar_backend(monkeypatch, urteile, fund_wert):
    """HTTP-Grenze ersetzen; echte Leser und Score-Schreiber bleiben im Test."""
    beobachtungen = [_beob(n, n) for n in range(len(urteile))]
    for beobachtung in beobachtungen:
        beobachtung["metadata"]["pruef_art"] = "audit"
        beobachtung["metadata"]["rolle"] = "ks-pruefer"

    class PaarServer(Server):
        def __init__(self):
            super().__init__(beobachtungen)
            self.scores = {}

        def __call__(self, methode, pfad, params=None, body=None):
            if pfad.endswith("/metrics"):
                self.aufrufe.append((methode, pfad, params, body))
                abfrage = json.loads(params["query"])
                if abfrage["view"] == "scores-categorical":
                    return {"data": [
                        {"name": sb.URTEIL_NAME, "stringValue": urteil,
                         "observationId": "obs-%d" % n, "traceId": "tr-%d" % n,
                         "count_count": 1} for n, urteil in enumerate(urteile)]}
                assert abfrage["view"] == "scores-boolean"
                return {"data": [] if fund_wert is None else [
                    {"name": lb.FUND_NAME, "observationId": "obs-1",
                     "avg_value": fund_wert}]}
            antwort = super().__call__(methode, pfad, params, body)
            if methode == "POST":
                self.scores[body["id"]] = body
            return antwort

    server = PaarServer()
    monkeypatch.setattr(sb, "_anfrage", server)
    return server


def test_paar_signal_bestaetigtes_nogo_schreibt_am_go(monkeypatch, capsys):
    server = _paar_backend(monkeypatch, ["GO", "NO-GO"], 1)
    assert lb.main(["paar_signal", "--pruefung", PID]) == 0
    assert server.posts == [{"id": PID + "-0-go_paar_signal", "traceId": "tr-0",
                             "observationId": "obs-0", "name": "go_paar_signal",
                             "value": "uebersehen", "dataType": "CATEGORICAL"}]
    assert "go_paar_signal=uebersehen" in capsys.readouterr().out


@pytest.mark.parametrize("urteile,fund_wert", [
    (["GO", "NO-GO"], 0),  # stimmte nicht
    (["GO", "NO-GO"], None),  # beobachtung: kein Fund-Wert
    (["GO", "GO"], 1),
    (["NO-GO", "NO-GO"], 1),
    (["GO"], None),
    (["NO-GO"], 1),
])
def test_paar_signal_ohne_bestaetigtes_paar_kein_wert(monkeypatch, urteile, fund_wert):
    server = _paar_backend(monkeypatch, urteile, fund_wert)
    zeile = lb.paar_signal(PID)
    assert "kein Wert, Grund" in zeile
    assert server.posts == []


def test_paar_signal_wiederholung_ersetzt(monkeypatch):
    server = _paar_backend(monkeypatch, ["GO", "NO-GO"], 1)
    lb.paar_signal(PID)
    lb.paar_signal(PID)
    assert len(server.posts) == 2
    assert server.posts[0] == server.posts[1]
    assert list(server.scores) == [PID + "-0-go_paar_signal"]


@pytest.mark.parametrize("urteile", [["GO", "NO-GO"], ["GO"]])
@pytest.mark.parametrize("grenze", ["seiten", "menge"])
def test_paar_signal_abgeschnitten_bricht_laut_ab(monkeypatch, capsys, urteile, grenze):
    server = _paar_backend(monkeypatch, urteile, 1)
    # Kleine bestehende Grenzen: echter Cursor-Leser, keine Netz-Aufrufe.
    if grenze == "seiten":
        monkeypatch.setattr(sb, "MAX_SEITEN", 1)
    else:
        monkeypatch.setattr(sb, "LANGFUSE_MAX_LAUFE", len(urteile))

    def anfrage(methode, pfad, params=None, body=None):
        antwort = server(methode, pfad, params, body)
        if pfad.endswith("/observations"):
            antwort["meta"] = {"cursor": "weitere-huellen"}
        return antwort

    monkeypatch.setattr(sb, "_anfrage", anfrage)
    assert lb.main(["paar_signal", "--pruefung", PID]) != 0
    assert "abgeschnitten" in capsys.readouterr().err
    assert server.posts == []
    assert all(a[1].endswith("/observations") for a in server.aufrufe)


# --- gueltiger Aufruf --------------------------------------------------------
def test_fund_schreibt_genau_einen_score(monkeypatch, capsys):
    server = _installiere(monkeypatch, ZWEI_PRUEFER)
    rc = lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert rc == 0
    assert len(server.posts) == 1
    body = server.posts[0]
    assert body == {"id": "%s-1-fund_bestaetigt" % PID, "traceId": "tr-1",
                    "observationId": "obs-1", "name": "fund_bestaetigt",
                    "value": 0, "dataType": "BOOLEAN"}
    pfad = [a[1] for a in server.aufrufe if a[0] == "POST"][0]
    assert pfad == "/api/public/scores"


@pytest.mark.parametrize("urteil,wert", [("bestaetigt", 1), ("bestätigt", 1),
                                         ("verworfen", 0)])
def test_urteil_wird_boolean(monkeypatch, urteil, wert):
    server = _installiere(monkeypatch, ZWEI_PRUEFER)
    assert lb.main(["fund", "--pruefung", PID, "--platz", "0", "--urteil", urteil]) == 0
    assert server.posts[0]["value"] == wert
    assert server.posts[0]["observationId"] == "obs-0"


def test_erfolgszeile_nennt_platz_modell_huelle(monkeypatch, capsys):
    _installiere(monkeypatch, ZWEI_PRUEFER)
    lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "bestaetigt"])
    zeilen = capsys.readouterr().out.strip().splitlines()
    assert len(zeilen) == 1
    assert "Platz 1" in zeilen[0]
    assert "Modell deepseek-v4.1-flash" in zeilen[0]
    assert "Huelle obs-1" in zeilen[0]


def test_fehlendes_modell_heisst_unbekannt(monkeypatch, capsys):
    _installiere(monkeypatch, [_beob(0, 0, model=None)])
    lb.main(["fund", "--pruefung", PID, "--platz", "0", "--urteil", "bestaetigt"])
    assert "Modell unbekannt" in capsys.readouterr().out


# --- Huellen-Wahl ------------------------------------------------------------
def test_hoechster_versuch_gewinnt(monkeypatch):
    server = _installiere(monkeypatch, [_beob(3, 1, versuch="2"), _beob(4, 1, versuch="1"),
                                        _beob(5, 0, versuch="9")])
    assert lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"]) == 0
    assert server.posts[0]["observationId"] == "obs-3"
    assert server.posts[0]["traceId"] == "tr-3"


def test_fehlender_versuch_zaehlt_als_null(monkeypatch):
    server = _installiere(monkeypatch, [_beob(6, 1, versuch=None), _beob(7, 1, versuch="1")])
    lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert server.posts[0]["observationId"] == "obs-7"


def test_huelle_fremder_pruefung_zaehlt_nicht(monkeypatch, capsys):
    server = _installiere(monkeypatch, [_beob(8, 1, pid="anderepruef1")])
    rc = lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert rc != 0
    assert server.posts == []
    assert "keine Huelle zur Pruefung %s" % PID in capsys.readouterr().err


# --- laute Fehler ------------------------------------------------------------
def test_falscher_platz_endet_laut(monkeypatch, capsys):
    server = _installiere(monkeypatch, [_beob(0, 0)])
    rc = lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert rc != 0
    assert server.posts == []
    err = capsys.readouterr().err
    assert "keine Huelle auf Platz 1" in err and "vorhandene Plaetze: 0" in err


def test_fehlende_huelle_endet_laut(monkeypatch, capsys):
    server = _installiere(monkeypatch, [])
    rc = lb.main(["fund", "--pruefung", PID, "--platz", "0", "--urteil", "bestaetigt"])
    assert rc != 0
    assert server.posts == []
    assert "keine Huelle zur Pruefung" in capsys.readouterr().err


def test_backend_fehler_endet_laut_ohne_schluessel(monkeypatch, capsys):
    _installiere(monkeypatch, ZWEI_PRUEFER, fehler_bei_post=sb.SpurenBackendFehler(
        "Langfuse POST /api/public/scores -> HTTP 500"))
    rc = lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert rc != 0
    err = capsys.readouterr().err
    assert "HTTP 500" in err
    assert "pk-platzhalter" not in err and "sk-platzhalter" not in err


def test_fehlender_zugang_endet_laut(monkeypatch, capsys):
    monkeypatch.delenv("LANGFUSE_SECRET_KEY")
    rc = lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert rc != 0
    err = capsys.readouterr().err
    assert "LANGFUSE_SECRET_KEY" in err and "pk-platzhalter" not in err


@pytest.mark.parametrize("argv", [
    ["fund", "--pruefung", "kurz", "--platz", "1", "--urteil", "verworfen"],
    ["fund", "--pruefung", PID, "--platz", "2", "--urteil", "verworfen"],
    ["fund", "--pruefung", PID, "--platz", "1", "--urteil", "vielleicht"],
    ["fund", "--pruefung", PID, "--urteil", "verworfen"],
    [],
])
def test_ungueltige_argumente_enden_laut(monkeypatch, argv):
    server = _installiere(monkeypatch, ZWEI_PRUEFER)
    with pytest.raises(SystemExit) as exc:
        lb.main(argv)
    assert exc.value.code != 0
    assert server.aufrufe == []


# --- Kommentar und Idempotenz -------------------------------------------------
def test_grund_wird_comment(monkeypatch):
    server = _installiere(monkeypatch, ZWEI_PRUEFER)
    lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen",
             "--grund", "Fehlalarm: Datei existiert"])
    assert server.posts[0]["comment"] == "Fehlalarm: Datei existiert"


def test_ohne_grund_kein_comment_schluessel(monkeypatch):
    server = _installiere(monkeypatch, ZWEI_PRUEFER)
    lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    assert "comment" not in server.posts[0]


def test_korrektur_nutzt_dieselbe_id(monkeypatch):
    """Beispiel 2: erst verworfen, dann bestaetigt — gleiche Kennung, ein Wert."""
    server = _installiere(monkeypatch, ZWEI_PRUEFER)
    lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "verworfen"])
    lb.main(["fund", "--pruefung", PID, "--platz", "1", "--urteil", "bestaetigt"])
    erst, dann = server.posts
    assert erst["id"] == dann["id"] == "%s-1-fund_bestaetigt" % PID
    assert (erst["value"], dann["value"]) == (0, 1)


# --- score_haengen direkt -----------------------------------------------------
def test_score_haengen_numeric(monkeypatch):
    server = _installiere(monkeypatch, [])
    sb.score_haengen({"id": "obs-9", "trace_id": "tr-9"}, name="audit_runden", wert=4,
                     datentyp="NUMERIC", score_id="W-1-audit_runden")
    assert server.posts == [{"id": "W-1-audit_runden", "traceId": "tr-9",
                             "observationId": "obs-9", "name": "audit_runden",
                             "value": 4, "dataType": "NUMERIC"}]


def test_score_haengen_unbekannter_datentyp_laut(monkeypatch):
    server = _installiere(monkeypatch, [])
    with pytest.raises(sb.SpurenBackendFehler, match="Datentyp"):
        sb.score_haengen({"id": "o", "trace_id": "t"}, "x", 1, "UNBEKANNT", "k")
    assert server.aufrufe == []


# =============================================================================
# E2 — Befehl `welle` (Plan B2, B5 E2, B6, B9)
# =============================================================================
def _lauf(nr, platz=None, versuch="1", urteile=("GO",), pid=PID, model=None,
          anlass="pruefung", start="2026-10-24T04:29:00+00:00",
          pruef_art="audit"):
    """Eine Huelle in der Form, die `laeufe_der_welle` liefert.

    `urteile=None` = kein `pruef_urteil`; mehrere Werte im Tupel = mehrere
    verschiedene Urteile an derselben Huelle (nicht auswertbar)."""
    meta = {"welle_id": WELLE, "anlass": anlass}
    if pid is not None:
        meta["pruefung_id"] = pid
    if platz is not None:
        meta["pruef_platz"] = str(platz)
    if versuch is not None:
        meta["pruef_versuch"] = versuch
    if model is not None:
        meta["model"] = model
    if pruef_art is not None and anlass == "pruefung":
        meta["pruef_art"] = pruef_art
    feedback = None
    if urteile is not None:
        feedback = {sb.URTEIL_NAME: {"n": len(urteile),
                                     "values": {u: 1 for u in urteile}}}
    return {"id": "obs-%d" % nr, "trace_id": "tr-%d" % nr,
            "start_time": start, "extra": {"metadata": meta},
            "feedback_stats": feedback}


def _zaehlung(kernwert=1, zusatzwert=1, status=pz.STATUS_ZAHL,
              gruende=None, zusatz_gruende=None):
    z = pz.PruefvorgangZaehlung(welle_id=WELLE, kernwert=kernwert,
                                zusatzwert=zusatzwert,
                                zusatzwert_status=status)
    z.gruende = list(gruende or [])
    z.zusatzwert_gruende = list(zusatz_gruende or [])
    return z


@pytest.fixture(autouse=True)
def audit_buch(monkeypatch, tmp_path):
    """Echte Dateigrenze im Wegwerf-Ort statt fremdes Rundenbuch lesen.

    Bestehende Einpruefer-Fixtures belegen explizit Stufe leicht; ohne
    Buchdatei gilt der produktive Standard schwer (zwei Plaetze).
    """
    import pruef_runden
    monkeypatch.setattr(pruef_runden, "git_orte", lambda: (tmp_path, tmp_path))

    def leicht(*ids):
        for pid in ids:
            lauf = dict(pruefung_id=pid, art="audit", hash="h", plan_doc="p.md",
                        start="2026-10-24T04:29:00+00:00", ende="", hans_go="",
                        kette={"art": "audit", "papiere": ["p.md"]}, alle_go=True,
                        exit=0, plaetze=[{"slot": "0", "model": "m"}], stufe="leicht")
            (tmp_path / (pid + ".json")).write_text(json.dumps(lauf), encoding="utf-8")
    return leicht


def _installiere_welle(monkeypatch, huellen, abgeschnitten=False,
                       zaehlung=None, metriken=None):
    """Backend faken: Huellen lesen direkt, Zaehler fest, Schreiben ueber den
    HTTP-Fake der E1-Tests (kein Netz). `metriken` beantwortet die
    `scores-boolean`-Abfrage der Luecken-Zeile (E3)."""
    server = _installiere(monkeypatch, [], metriken=metriken)
    monkeypatch.setattr(
        sb, "laeufe_der_welle",
        lambda welle_id, limit=None: (list(huellen), abgeschnitten))
    z = zaehlung if zaehlung is not None else _zaehlung()
    monkeypatch.setattr(pz, "zaehle_audit_pruefvorgaenge",
                        lambda *a, **k: z)
    return server


def test_formgerechter_kontra_und_treue_befund_ohne_go_nogo_ist_verwertbar():
    # BEFUND transportiert das Ergebnis des vorhandenen Formatpruefers.
    for art in ("kontra", "treue"):
        assert lb.urteil_verwertbar(art, "BEFUND", "ok")
        for wert in ("UNPARSBAR", "LAUF-FEHLER", "SECRET", None):
            assert not lb.urteil_verwertbar(art, wert, "ok")
        assert not lb.urteil_verwertbar(art, "BEFUND", "aborted")
        assert not lb.urteil_verwertbar(art, "GO", None)


@pytest.mark.parametrize("art", ["plan", "audit", "go_nachpruefung", "go_sichtung"])
def test_verwertbar_plan_audit_go_nur_bei_go_oder_nogo(art):
    assert lb.urteil_verwertbar(art, "GO", "ok")
    assert lb.urteil_verwertbar(art, "NO-GO", "ok")
    for wert in ("BEFUND", "UNPARSBAR", "LAUF-FEHLER", "SECRET", None):
        assert not lb.urteil_verwertbar(art, wert, "ok")
    assert not lb.urteil_verwertbar(art, "GO", "aborted")


@pytest.mark.parametrize("werte", [("BEFUND", "BEFUND"), ("BEFUND", "NO-GO")])
def test_befund_zaehlt_nicht_als_einigkeits_urteil(monkeypatch, werte):
    # Rueckverfolgung: 14a Regeln: genau zwei auswertbare Plaetze (GO oder NO-GO).
    hs = [_lauf(i, i, urteile=(wert,)) for i, wert in enumerate(werte)]
    for h in hs:
        h["extra"]["metadata"]["pruef_art"] = "treue"
    server = _installiere_welle(monkeypatch, hs)
    lb.werte_fuer_welle(WELLE)
    assert not [p for p in server.posts if p["name"] == lb.STIMMT_NAME]


@pytest.mark.parametrize("erstes", ["LAUF-FEHLER", "NO-GO"])
def test_audit_gueltiger_ersatzversuch_je_platz(monkeypatch, erstes):
    # Ersetzter technischer Ausfall ist keine Nacharbeit; ein gueltiges
    # NO-GO der ersten Runde bleibt dagegen Nacharbeits-Nachweis.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(1, 0, versuch="0", urteile=(erstes,)),
          _lauf(2, 0, versuch="1", urteile=("GO",),
                start="2026-10-24T04:40:00+00:00"),
          _lauf(3, 1, versuch="0", urteile=("GO",))]
    server = _installiere_welle(monkeypatch, hs)
    lb.werte_fuer_welle(WELLE)
    assert [(p["observationId"], p["value"]) for p in server.posts
            if p["name"] == lb.AUDIT_GO_NAME] == [("obs-10", int(erstes != "NO-GO"))]


@pytest.mark.parametrize("altwert", [False, True])
def test_audit_score_bleibt_beim_bau_wenn_weiterer_bau_hinzukommt(monkeypatch, altwert, audit_buch):
    audit_buch("a", "b")  # Einpruefer nur mit belegter Stufe leicht.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(1, 0, pid="a", urteile=("NO-GO",))]
    server = _installiere_welle(monkeypatch, hs)
    # Vorhandener Altwert muss seine Huelle behalten, nicht zum neuen Bau wandern.
    if altwert:
        server.aufrufe.append(("POST", "scores", None, dict(
            id=WELLE + "-audit_go_runde1", name=lb.AUDIT_GO_NAME,
            observationId="obs-10", value=0)))
    lb.werte_fuer_welle(WELLE)
    hs.extend([_lauf(11, anlass="bau", model="m", urteile=None, pid=None,
                    start="2026-10-24T05:00:00+00:00"),
               _lauf(2, 0, pid="b", urteile=("GO",),
                     start="2026-10-24T05:30:00+00:00")])
    lb.werte_fuer_welle(WELLE)
    posts = [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert all(p["observationId"] == "obs-10" for p in posts
               if p["id"] == WELLE + "-audit_go_runde1")
    assert len({p["id"] for p in posts if p["observationId"] == "obs-10"}) == 1
    assert {p["observationId"]: p["value"] for p in posts} == {"obs-10": 0, "obs-11": 1}


@pytest.mark.parametrize("zustand", ["lesefehler", "konflikt", "ohne_ziel"])
def test_audit_score_zuordnung_unklar_schreibt_nicht(monkeypatch, zustand, audit_buch):
    audit_buch(PID)  # Sollplaetze aus echtem Buchschema, nicht aus Sichtbarkeit.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"), _lauf(1, 0)]
    server = _installiere_welle(monkeypatch, hs)

    def http(methode, pfad, params=None, body=None):
        if pfad.endswith("/v3/scores"):
            if zustand == "lesefehler":
                raise sb.SpurenBackendFehler("Test: offline")
            alte = [dict(id=WELLE + "-audit_go_runde1", subject={})]
            if zustand == "konflikt":
                alte = [dict(id=kennung, subject={"kind": "observation", "id": "obs-10"})
                        for kennung in (WELLE + "-audit_go_runde1",
                                       WELLE + "-obs-10-audit_go_runde1")]
            return {"data": alte, "meta": {}}
        return server(methode, pfad, params, body)

    monkeypatch.setattr(sb, "_anfrage", http)
    ergebnis = lb.werte_fuer_welle(WELLE)
    assert not [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert any("unbekannt" in zeile for zeile in ergebnis.zeilen)
    assert bool(ergebnis.ausfaelle) == (zustand == "lesefehler")


def test_audit_fehlender_zweiter_pruefplatz_ist_nicht_bestanden(monkeypatch):
    # Audit Runde 4: sichtbares GO ist kein Vollstaendigkeitsbeweis.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"), _lauf(1, 0)]
    server = _installiere_welle(monkeypatch, hs)
    ergebnis = lb.werte_fuer_welle(WELLE)
    assert not [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert any("nicht bewertet" in z for z in ergebnis.zeilen)


def test_welle_beide_urteile_gleich_schreibt_eins_an_beide(monkeypatch, capsys):
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [(p["id"], p["value"], p["dataType"], p["observationId"])
            for p in server.posts] == [
        ("%s-0-stimmt" % PID, 1, "BOOLEAN", "obs-0"),
        ("%s-1-stimmt" % PID, 1, "BOOLEAN", "obs-1"),
    ]
    out = capsys.readouterr().out
    assert "urteil_stimmt_mit_zweitpruefer=1 geschrieben" in out
    assert "Prüfungen gesamt: 1" in out


def test_welle_gegensaetzliche_urteile_schreiben_null(monkeypatch):
    huellen = [_lauf(0, 0, urteile=("GO",)),
               _lauf(1, 1, urteile=("NO-GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [p["value"] for p in server.posts] == [0, 0]
    assert {p["id"] for p in server.posts} == {"%s-0-stimmt" % PID,
                                               "%s-1-stimmt" % PID}


def test_welle_ein_auswertbares_urteil_kein_wert(monkeypatch, capsys):
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=None)]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert server.posts == []
    out = capsys.readouterr().out
    assert "urteil_stimmt_mit_zweitpruefer übersprungen" in out
    assert "Prüfungen ohne zwei auswertbare Urteile: 1" in out


def test_welle_hoechster_versuch_mit_urteil_gewinnt(monkeypatch):
    huellen = [
        _lauf(0, 0, versuch="1", urteile=("GO",),
              start="2026-10-24T04:00:00+00:00"),
        _lauf(2, 0, versuch="2", urteile=("NO-GO",),
              start="2026-10-24T04:05:00+00:00"),
        _lauf(1, 1, versuch="1", urteile=("NO-GO",)),
    ]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    posts = {p["id"]: p for p in server.posts}
    assert posts["%s-0-stimmt" % PID]["observationId"] == "obs-2"
    assert posts["%s-0-stimmt" % PID]["value"] == 1
    assert posts["%s-1-stimmt" % PID]["value"] == 1


def test_welle_mehrdeutige_huelle_zaehlt_nicht(monkeypatch, capsys):
    huellen = [
        _lauf(0, 0, versuch="1", urteile=("GO",)),
        _lauf(2, 0, versuch="2", urteile=("GO", "NO-GO")),
        _lauf(1, 1, versuch="1", urteile=("GO",)),
    ]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    posts = {p["id"]: p for p in server.posts}
    assert posts["%s-0-stimmt" % PID]["observationId"] == "obs-0"
    assert posts["%s-0-stimmt" % PID]["value"] == 1
    assert "Hüllen nicht auswertbar (übersprungen): 1" in capsys.readouterr().out


def test_welle_nur_ausfall_etikett_kein_wert(monkeypatch):
    huellen = [_lauf(0, 0, urteile=("LAUF-FEHLER",)),
               _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert server.posts == []


def test_welle_abgeschnitten_kein_wert(monkeypatch, capsys):
    server = _installiere_welle(monkeypatch, [_lauf(0, 0), _lauf(1, 1)],
                                abgeschnitten=True)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert server.posts == []
    out = capsys.readouterr().out
    assert "Abfrage abgeschnitten: ja" in out
    assert out.count("übersprungen (Abfrage abgeschnitten") == 3


def test_zwei_bau_laeufe_je_welle_bekommen_je_ihren_audit_wert(monkeypatch, audit_buch):
    audit_buch("p1", "p2")  # Beide Audits haben belegte Stufe leicht.
    # Produktive Bau-Huellen haben keine pruefung_id. Jeder Audit-Vorgang
    # startet nach seinem Bau und vor dem naechsten Bau (Router-Entscheid E4).
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(11, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T05:00:00+00:00"),
          _lauf(1, 0, pid="p1", urteile=("GO",)),
          _lauf(2, 0, pid="p2", urteile=("NO-GO",),
                start="2026-10-24T05:30:00+00:00")]
    server = _installiere_welle(monkeypatch, hs)
    lb.werte_fuer_welle(WELLE)
    posts = [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert {p["observationId"]: p["value"] for p in posts} == {"obs-10": 1, "obs-11": 0}
    # Begruendung: neue IDs muessen je Huelle stabil bleiben; eine wandernde
    # Wellen-ID ist nach Runde 3 gerade der zu fangende Fehler (keine Schwaechung).
    assert {p["id"] for p in posts} == {WELLE + "-obs-10-audit_go_runde1",
                                       WELLE + "-obs-11-audit_go_runde1"}
    lb.werte_fuer_welle(WELLE)
    assert len({p["id"] for p in server.posts if p["name"] == lb.AUDIT_GO_NAME}) == 2


@pytest.mark.parametrize("mehrere", [False, True])
def test_audit_score_traegt_zeitliche_zuordnungsmarke(monkeypatch, audit_buch, mehrere):
    audit_buch("audit1")
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(1, 0, pid="audit1", urteile=("GO",))]
    server = _installiere_welle(monkeypatch, hs)
    lb.werte_fuer_welle(WELLE, bau_modelle=["weiterer-bauer"] if mehrere else None)
    post = next(p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME)
    assert post["comment"] == ("zuordnung=zeitlich; mehrere Bauer" if mehrere
                               else "zuordnung=zeitlich")
    assert post["value"] == 1
    assert post["observationId"] == "obs-10"


def test_bau_ohne_folgendes_audit_zaehlt_laut_ohne_audit(monkeypatch, capsys, audit_buch):
    audit_buch("audit1")  # Ein sichtbarer Pruefer ist hier wirklich vollstaendig.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(11, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T05:00:00+00:00"),
          _lauf(1, 0, pid="audit1", urteile=("GO",))]
    server = _installiere_welle(monkeypatch, hs)
    ergebnis = lb.werte_fuer_welle(WELLE)
    posts = [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert [(p["observationId"], p["value"]) for p in posts] == [("obs-10", 1)]
    assert any("ohne Audit" in zeile and "obs-11" in zeile for zeile in ergebnis.zeilen)


@pytest.mark.parametrize("spaetes_urteil", ["GO", "LAUF-FEHLER"])
def test_erstes_audit_zaehlt_spaetere_vorgaenge_aendern_wert_nicht(monkeypatch, spaetes_urteil, audit_buch):
    audit_buch("erstes", "spaeter")  # Einpruefer-Audits explizit leicht.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(1, 0, pid="erstes", urteile=("NO-GO",)),
          _lauf(2, 0, pid="spaeter", urteile=(spaetes_urteil,),
                start="2026-10-24T05:00:00+00:00")]
    server = _installiere_welle(monkeypatch, hs)
    lb.werte_fuer_welle(WELLE)
    assert [(p["observationId"], p["value"]) for p in server.posts
            if p["name"] == lb.AUDIT_GO_NAME] == [("obs-10", 0)]


def test_gleichzeitige_erste_audits_bleiben_unbekannt(monkeypatch):
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(1, 0, pid="a", urteile=("GO",)),
          _lauf(2, 0, pid="b", urteile=("NO-GO",))]
    server = _installiere_welle(monkeypatch, hs)
    ergebnis = lb.werte_fuer_welle(WELLE)
    assert not [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert any("unbekannt" in zeile for zeile in ergebnis.zeilen)


def test_nicht_eindeutige_zuordnung_gibt_unbekannt_statt_raten(monkeypatch, capsys):
    hs = [_lauf(10, anlass="bau", model="m", urteile=None),
          _lauf(11, anlass="bau", model="m", urteile=None), _lauf(1, 0)]
    server = _installiere_welle(monkeypatch, hs)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert not [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME]
    assert "unbekannt" in capsys.readouterr().out


def test_audit_ausfall_ist_nicht_bewertet_statt_nein(monkeypatch, capsys):
    # Keine erfundenen Bau-IDs/gleichzeitigen Starts: echter Zeit-Zuordnungsweg.
    hs = [_lauf(10, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T04:00:00+00:00"),
          _lauf(11, anlass="bau", model="m", urteile=None, pid=None,
                start="2026-10-24T05:00:00+00:00"),
          _lauf(1, 0, pid="p1", urteile=("LAUF-FEHLER",)),
          _lauf(2, 0, pid="p2", urteile=("GO",),
                start="2026-10-24T05:30:00+00:00")]
    server = _installiere_welle(monkeypatch, hs)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert not [p for p in server.posts if p["name"] == lb.AUDIT_GO_NAME and p["observationId"] == "obs-10"]
    assert "nicht bewertet" in capsys.readouterr().out


def test_welle_kernwert_none_kein_audit_runden(monkeypatch, audit_buch):
    audit_buch(PID)  # Vollstaendiger leichter Audit, unabhaengig vom Zaehlerstub.
    huellen = [_lauf(9, model="deepseek-v4.1-flash", anlass="bau",
                     urteile=None, start="2026-10-22T16:10:00+00:00")]
    # Der Einzelwert stammt jetzt vom folgenden Audit, nicht vom Wellenzaehler.
    huellen.append(_lauf(1, 0, urteile=("NO-GO",)))
    z = _zaehlung(kernwert=None, zusatzwert=None, status=pz.STATUS_KEINER)
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    # Runde 3: neue Einzelwerte sind fest an die Bau-ID gebunden.
    assert [p["id"] for p in server.posts] == ["%s-obs-9-audit_go_runde1" % WELLE]
    assert server.posts[0]["value"] == 0


def test_welle_zusatzwert_nicht_bestimmbar_kein_audit_go(monkeypatch, capsys):
    # Unbestimmbares Urteil im zugeordneten Audit, nicht bloss im Wellenstub.
    huellen = [_lauf(9, model="m", anlass="bau", urteile=None, pid=None,
                     start="2026-10-24T04:00:00+00:00"),
               _lauf(1, 0, urteile=("LAUF-FEHLER",))]
    z = _zaehlung(kernwert=4, zusatzwert=None,
                  status=pz.STATUS_UNBESTIMMBAR,
                  zusatz_gruende=["Urteil unklar"])
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [p["id"] for p in server.posts] == ["%s-audit_runden" % WELLE]
    assert server.posts[0]["value"] == 4
    out = capsys.readouterr().out
    assert "audit_go_runde1 übersprungen (nicht bestimmbar" in out
    assert "Werte nicht bestimmbar: 1" in out


def test_welle_mehrere_bauer_comment_an_derselben_huellen(monkeypatch):
    huellen = [
        _lauf(1, model="claude-sonnet-5-5", anlass="bau", urteile=None,
              start="2026-10-24T04:00:00+00:00"),
        _lauf(2, model="deepseek-v4.1-flash", anlass="bau", urteile=None,
              start="2026-10-24T05:00:00+00:00"),
    ]
    z = _zaehlung(kernwert=4, zusatzwert=3, status=pz.STATUS_ZAHL)
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    # E4: Ohne folgende Audits kein Einzelwert. audit_runden bleibt Wellenwert.
    assert len(server.posts) == 1
    assert {p["observationId"] for p in server.posts} == {"obs-2"}
    assert {p["comment"] for p in server.posts} == {"mehrere Bauer"}
    assert {p["id"]: p["value"] for p in server.posts} == {
        "%s-audit_runden" % WELLE: 4,
    }


def test_welle_bau_modell_parameter_wird_vereinigt(monkeypatch):
    huellen = [_lauf(9, model="modell-a", anlass="bau", urteile=None)]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE,
                    "--bau-modell", "modell-b"]) == 0
    assert {p["comment"] for p in server.posts} == {"mehrere Bauer"}


def test_welle_ohne_bau_huelle_kein_audit_wert(monkeypatch, capsys):
    server = _installiere_welle(monkeypatch, [])
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert server.posts == []
    out = capsys.readouterr().out
    assert "keine Bau-Hülle" in out
    assert "Wellen ohne Bau-Hülle: 1" in out


def test_welle_ohne_audit_vorgang_kein_audit_wert(monkeypatch, capsys):
    """B2: eine Welle ohne Audit-Pruefvorgang bekommt keinen Audit-Wert
    (keine 0), auch wenn der Zusatzwert 'keiner' sagt."""
    huellen = [_lauf(9, model="m", anlass="bau", urteile=None)]
    z = _zaehlung(kernwert=0, zusatzwert=None, status=pz.STATUS_KEINER)
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert server.posts == []
    out = capsys.readouterr().out
    assert "kein Audit-Prüfvorgang" in out
    assert "Wellen ohne Audit-Prüfvorgang: 1" in out


def test_welle_ohne_bau_modell_kein_wert(monkeypatch, capsys):
    huellen = [_lauf(9, model=None, anlass="bau", urteile=None)]
    server = _installiere_welle(monkeypatch, huellen)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert server.posts == []
    assert "kein Bau-Modell bestimmbar" in capsys.readouterr().out


def test_welle_kennungen_exakt(monkeypatch):
    huellen = [
        _lauf(0, 0, urteile=("GO",)),
        _lauf(1, 1, urteile=("GO",)),
        # Audit muss nach dem Bau beginnen (Router-Entscheid E4).
        _lauf(9, model="m", anlass="bau", urteile=None, pid=None,
              start="2026-10-24T04:00:00+00:00"),
    ]
    z = _zaehlung(kernwert=1, zusatzwert=1, status=pz.STATUS_ZAHL)
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [p["id"] for p in server.posts] == [
        "%s-0-stimmt" % PID, "%s-1-stimmt" % PID,
        # Runde 3: feste Bau-ID statt wandernder Wellen-ID.
        "%s-obs-9-audit_go_runde1" % WELLE, "%s-audit_runden" % WELLE,
    ]
    assert {p["name"]: p["dataType"] for p in server.posts} == {
        "urteil_stimmt_mit_zweitpruefer": "BOOLEAN",
        "audit_go_runde1": "BOOLEAN",
        "audit_runden": "NUMERIC",
    }


def test_werte_fuer_welle_ist_ohne_cli_aufrufbar(monkeypatch):
    huellen = [_lauf(0, 0), _lauf(1, 1)]
    _installiere_welle(monkeypatch, huellen)
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.welle_id == WELLE
    assert erg.pruefungen_gesamt == 1
    assert erg.pruefungen_mit_wert == 1
    assert erg.geschrieben == 2


@pytest.mark.parametrize("argv", [["welle"], ["welle", "--welle-id", "   "]])
def test_welle_ungueltige_argumente_enden_laut(monkeypatch, argv):
    server = _installiere_welle(monkeypatch, [])
    with pytest.raises(SystemExit) as exc:
        lb.main(argv)
    assert exc.value.code != 0
    assert server.posts == []


def test_welle_echter_lese_weg_mit_metriken(monkeypatch):
    """Ohne gefakte Lesefunktion: `laeufe_der_welle` und `_urteile_haengen`
    lesen die Urteile aus v2/metrics, der echte Zaehler zaehlt die Audit-
    Pruefung. Ein GO gegen ein NO-GO ergibt stimmt=0; ein Anlauf mit beiden
    Urteilen ist nicht vollstaendig gruen → audit_go_runde1=0, audit_runden=1."""
    beobachtungen = [
        {"id": "obs-bau", "traceId": "tr-bau", "name": "cli_adapter.run",
         "startTime": "2026-10-24T04:00:00Z",
         "metadata": {"welle_id": WELLE, "anlass": "bau", "model": "m-1"}},
        {"id": "obs-0", "traceId": "tr-0", "name": "cli_adapter.run",
         "startTime": "2026-10-24T04:29:00Z",
         "metadata": {"welle_id": WELLE, "anlass": "pruefung",
                      "pruef_art": "audit", "pruefung_id": PID,
                      "pruef_platz": "0", "pruef_versuch": "1"}},
        {"id": "obs-1", "traceId": "tr-1", "name": "cli_adapter.run",
         "startTime": "2026-10-24T04:29:01Z",
         "metadata": {"welle_id": WELLE, "anlass": "pruefung",
                      "pruef_art": "audit", "pruefung_id": PID,
                      "pruef_platz": "1", "pruef_versuch": "1"}},
    ]
    metriken = [
        {"name": "pruef_urteil", "stringValue": "GO", "observationId": "obs-0",
         "traceId": "tr-0", "count_count": 1},
        {"name": "pruef_urteil", "stringValue": "NO-GO",
         "observationId": "obs-1", "traceId": "tr-1", "count_count": 1},
    ]
    server = Server(beobachtungen, metriken=metriken)
    monkeypatch.setattr(sb, "_anfrage", server)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [(p["id"], p["value"]) for p in server.posts] == [
        ("%s-0-stimmt" % PID, 0), ("%s-1-stimmt" % PID, 0),
        # Runde 3: feste Bau-ID statt wandernder Wellen-ID.
        ("%s-obs-bau-audit_go_runde1" % WELLE, 0),
        ("%s-audit_runden" % WELLE, 1),
    ]


@pytest.mark.parametrize("kurzart", ["Spuren-Backend-Fehler", "Anbieter-Fehler"])
def test_welle_kernwert_none_mit_anbieter_kurzart_ist_ausfall(monkeypatch, capsys,
                                                              kurzart):
    """Audit E2-R1/E2-R2: faellt die zweite Abfrage aus, ist `kernwert` None und
    der Zaehler traegt eine der beiden Anbieter-Kurzarten. Dann kein Audit-Wert
    (keine 0), der Grund steht auf stderr mit dem Hinweis auf den
    unvollstaendigen Lauf, Exit 1 — die schon geschriebenen Pruef-Werte bleiben
    geschrieben."""
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",)),
               _lauf(9, model="m", anlass="bau", urteile=None)]
    z = _zaehlung(kernwert=None, zusatzwert=None,
                  status=pz.STATUS_UNBESTIMMBAR,
                  gruende=["Spuren-Backend: HTTP 503"],
                  zusatz_gruende=[kurzart])
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 1
    assert [p["id"] for p in server.posts] == [
        "%s-0-stimmt" % PID, "%s-1-stimmt" % PID]
    ausgabe = capsys.readouterr()
    assert "HTTP 503" in ausgabe.err
    assert "unvollständig" in ausgabe.err
    assert "audit_runden übersprungen (nicht bestimmbar: Spuren-Backend: HTTP 503)" \
        in ausgabe.out
    assert "audit_go_runde1 übersprungen" in ausgabe.out


@pytest.mark.parametrize("kurzart", ["Kernwert nicht bestimmbar", "ohne pruef_art"])
def test_welle_metadaten_luecke_ist_kein_ausfall(monkeypatch, capsys, kurzart):
    """Audit E2-R2: fehlende `pruef_art`/`pruefung_id` oder eine abgeschnittene
    zweite Abfrage sind kein Anbieter-Ausfall, obwohl `kernwert` dann ebenfalls
    None ist. Die andere Kurzart bleibt ein uebersprungener Wert: keine
    Ausfall-Zeile auf stderr, keine Audit-Werte, Exit 0, Zaehlzeile nennt den
    Fall."""
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",)),
               _lauf(9, model="m", anlass="bau", urteile=None)]
    z = _zaehlung(kernwert=None, zusatzwert=None,
                  status=pz.STATUS_UNBESTIMMBAR,
                  gruende=["1 von 3 Prueflaeufen ohne pruef_art"],
                  zusatz_gruende=[kurzart])
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [p["id"] for p in server.posts] == [
        "%s-0-stimmt" % PID, "%s-1-stimmt" % PID]
    ausgabe = capsys.readouterr()
    assert ausgabe.err == ""
    assert "audit_runden übersprungen (nicht bestimmbar: 1 von 3 Prueflaeufen " \
        "ohne pruef_art)" in ausgabe.out
    assert "audit_go_runde1 übersprungen" in ausgabe.out
    assert "Werte nicht bestimmbar: 2" in ausgabe.out


def test_welle_kernwert_null_bleibt_normaler_leerfall(monkeypatch, capsys):
    """Audit E2-R1: `kernwert == 0` (Welle ohne Audit-Pruefvorgang) ist kein
    Ausfall — keine Audit-Werte, Zaehlzeile, Exit 0."""
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",)),
               _lauf(9, model="m", anlass="bau", urteile=None)]
    z = _zaehlung(kernwert=0, zusatzwert=None, status=pz.STATUS_KEINER)
    server = _installiere_welle(monkeypatch, huellen, zaehlung=z)
    assert lb.main(["welle", "--welle-id", WELLE]) == 0
    assert [p["id"] for p in server.posts] == [
        "%s-0-stimmt" % PID, "%s-1-stimmt" % PID]
    ausgabe = capsys.readouterr()
    assert ausgabe.err == ""
    assert "Wellen ohne Audit-Prüfvorgang: 1" in ausgabe.out


# =============================================================================
# E3 — Anschluss am Welle-Abschluss (Plan B5 E3, B7 Punkt 1)
# =============================================================================
def test_e3_ohne_tor_keine_bewertung_und_kein_netz(monkeypatch, capsys):
    """Ohne `KS_SPUREN_AN` gibt es keine Huelle — also wird weder geschrieben
    noch gedruckt, und es faellt kein Fehler an. E6a: Statt Stille steht GENAU
    eine Zeile da, damit "Modelle je Rolle" nicht unbemerkt ausfaellt."""
    monkeypatch.delenv("KS_SPUREN_AN", raising=False)
    server = _installiere(monkeypatch, [])
    aufrufe = []
    monkeypatch.setattr(lb, "werte_fuer_welle",
                        lambda *a, **k: aufrufe.append((a, k)))
    z = pz.drucke_abschluss_baustein(WELLE)
    assert aufrufe == []
    assert isinstance(z, pz.PruefvorgangZaehlung)
    out, err = capsys.readouterr()
    assert "urteil_stimmt_mit_zweitpruefer" not in out
    assert "NO-GO-Läufe ohne Router-Urteil" not in out
    zeilen = [z for z in out.splitlines() if "KS_SPUREN_AN" in z]
    assert len(zeilen) == 1, out
    assert "Wellen-Werte nicht geschrieben" in zeilen[0]
    assert err == ""
    # nur der Zaehl-Lese-Weg (GET observations), kein Schreibvorgang
    assert [a[0] for a in server.aufrufe] == ["GET", "GET"]  # welle_id und set_id


def test_e3_mit_tor_druckt_bewertungszeilen(monkeypatch, capsys):
    """Tor an: die Zeilen von `werte_fuer_welle` erscheinen unter dem
    bestehenden Block, `bau_modelle` wird durchgereicht."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    _installiere(monkeypatch, [])
    gesehen = {}

    def fake(welle_id, bau_modelle=None, bewertete_huellen=frozenset()):
        gesehen["welle_id"] = welle_id
        gesehen["bau_modelle"] = bau_modelle
        return SimpleNamespace(
            textzeilen=lambda: [
                "urteil_stimmt_mit_zweitpruefer=1 geschrieben: Prüfung x",
                "NO-GO-Läufe ohne Router-Urteil: 2",
            ],
            fehler=[], ausfaelle=[])

    monkeypatch.setattr(lb, "werte_fuer_welle", fake)
    pz.drucke_abschluss_baustein(WELLE, bau_modelle=["m-1"])
    out, err = capsys.readouterr()
    assert "urteil_stimmt_mit_zweitpruefer=1 geschrieben" in out
    assert "NO-GO-Läufe ohne Router-Urteil: 2" in out
    assert "sichtbare Audit-Pruefvorgaenge je Welle" in out   # Block bleibt
    assert "KS_SPUREN_AN" not in out          # E6a-Aus-Zeile nur bei Tor aus
    assert gesehen == {"welle_id": WELLE, "bau_modelle": ["m-1"]}
    assert err == ""


def test_e3_fehler_ist_genau_eine_laute_zeile(monkeypatch, capsys):
    """Wirft `werte_fuer_welle`, kommt keine Ausnahme nach aussen — nur eine
    stderr-Zeile mit dem festen Praefix; die Zaehlung bleibt."""
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    _installiere(monkeypatch, [])

    def boom(*a, **k):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(lb, "werte_fuer_welle", boom)
    z = pz.drucke_abschluss_baustein(WELLE)
    assert isinstance(z, pz.PruefvorgangZaehlung)
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith(pz.BEWERTUNG_FEHLER_PRAEFIX)
    assert "RuntimeError: kaputt" in err


def test_e3_importfehler_ist_eine_laute_zeile(monkeypatch, capsys):
    """Auch ein `ImportError` ist nur eine Zeile auf stderr (fail-open)."""
    monkeypatch.setenv("KS_SPUREN_AN", "on")
    _installiere(monkeypatch, [])
    monkeypatch.setitem(sys.modules, "langfuse_bewertung", None)
    z = pz.drucke_abschluss_baustein(WELLE)
    assert isinstance(z, pz.PruefvorgangZaehlung)
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith(pz.BEWERTUNG_FEHLER_PRAEFIX)
    assert "import of langfuse_bewertung halted" in err


def test_e3_renderfehler_ist_eine_laute_zeile(monkeypatch, capsys):
    """E3-R2 (Fund 1): wirft `textzeilen()` selbst, kommt die Ausnahme nicht
    nach aussen — genau eine stderr-Zeile mit festem Praefix, und die
    Rueckgabe der Zaehlung bleibt unveraendert."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    _installiere_welle(monkeypatch, [])

    def fake(*a, **k):
        erg = SimpleNamespace(fehler=[], ausfaelle=[])

        def textzeilen():
            raise RuntimeError("Renderfehler")

        erg.textzeilen = textzeilen
        return erg

    monkeypatch.setattr(lb, "werte_fuer_welle", fake)
    z = pz.drucke_abschluss_baustein(WELLE)
    assert isinstance(z, pz.PruefvorgangZaehlung)
    assert (z.kernwert, z.zusatzwert) == (1, 1)
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith(pz.BEWERTUNG_FEHLER_PRAEFIX)
    assert "RuntimeError: Renderfehler" in err


def test_e3_mehrzeiliger_fehlertext_bleibt_eine_zeile(monkeypatch, capsys):
    """E3-R2 (Fund 2): ein Fehlertext mit Zeilenumbruch erzeugt trotzdem
    GENAU eine stderr-Zeile — die Umbrueche werden zu Leerzeichen."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    _installiere_welle(monkeypatch, [])

    def boom(*a, **k):
        raise RuntimeError("Zeile 1\nZeile 2")

    monkeypatch.setattr(lb, "werte_fuer_welle", boom)
    z = pz.drucke_abschluss_baustein(WELLE)
    assert isinstance(z, pz.PruefvorgangZaehlung)
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith(pz.BEWERTUNG_FEHLER_PRAEFIX)
    assert "RuntimeError: Zeile 1 Zeile 2" in err


def test_e3_steuerzeichen_und_lange_meldung_eine_zeile(monkeypatch, capsys):
    """E3-R2: auch Tabulator/DEL werden zu einem Leerzeichen, und die Meldung
    endet an der benannten Obergrenze `BEWERTUNG_MELDUNG_MAX` mit sichtbarem
    „…“ statt still gekuerzt."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    _installiere_welle(monkeypatch, [])
    assert pz.BEWERTUNG_MELDUNG_MAX > 0

    def boom(*a, **k):
        raise RuntimeError("a\tb\x7fc\n" + "x" * (2 * pz.BEWERTUNG_MELDUNG_MAX))

    monkeypatch.setattr(lb, "werte_fuer_welle", boom)
    z = pz.drucke_abschluss_baustein(WELLE)
    assert isinstance(z, pz.PruefvorgangZaehlung)
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith(pz.BEWERTUNG_FEHLER_PRAEFIX)
    meldung = err[len(pz.BEWERTUNG_FEHLER_PRAEFIX):].rstrip("\n")
    assert len(meldung) == pz.BEWERTUNG_MELDUNG_MAX
    assert meldung.endswith("…")
    assert "\t" not in meldung and "\x7f" not in meldung
    assert meldung.startswith("RuntimeError: a b c x")


def test_e3_luecken_zeile_zaehlt_no_go_ohne_fund(monkeypatch):
    """Zwei NO-GO-Huellen, eine mit `fund_bestaetigt`, eine ohne → 1.

    Die zweite Abfrage ist die Boolean-Metrik (`scores-boolean`) in der live
    gemessenen Form: Dimensionen `name` und `observationId`, `avg` auf `value`,
    `orderBy` `avg_value` absteigend und `config.row_limit`. Ohne `orderBy`
    antwortet Langfuse v4 bei hochvielstaetigen Dimensionen mit HTTP 400."""
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("NO-GO",))]
    metriken = [{"name": "fund_bestaetigt", "observationId": "obs-0",
                 "avg_value": 1}]
    server = _installiere_welle(monkeypatch, huellen, metriken=metriken)
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == "NO-GO-Läufe ohne Router-Urteil: 1"
    assert erg.zeilen[-1] == erg.luecken_zeile
    abfragen = [json.loads(a[2]["query"]) for a in server.aufrufe
                if a[1].endswith("/metrics")]
    assert len(abfragen) == 1
    abfrage = abfragen[0]
    assert abfrage["view"] == "scores-boolean"
    assert [d["field"] for d in abfrage["dimensions"]] == [
        "name", "observationId"]
    assert abfrage["metrics"] == [{"measure": "value", "aggregation": "avg"}]
    assert abfrage["orderBy"] == [{"field": "avg_value", "direction": "desc"}]
    assert abfrage["config"] == {"row_limit": lb.FUND_ABFRAGE_ROW_LIMIT}
    assert lb.FUND_ABFRAGE_ROW_LIMIT > 0
    assert abfrage["filters"] == [{"column": "name", "operator": "=",
                                   "type": "string",
                                   "value": "fund_bestaetigt"}]


@pytest.mark.parametrize("art", ["smoke", "beispiel", "unbekannt", None])
def test_no_go_anderer_pruefart_bleibt_in_landungs_luecke(monkeypatch, art):
    """E3 darf die bestehende NO-GO-Landungspruefung nicht verengen."""
    huelle = _lauf(0, 0, urteile=("NO-GO",), pruef_art=art)
    _installiere_welle(monkeypatch, [huelle], metriken=[])
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == "NO-GO-Läufe ohne Router-Urteil: 1"


@pytest.mark.parametrize("art", ["smoke", "beispiel", "unbekannt", None])
def test_urteil_abgleich_anderer_pruefart_bleibt_erhalten(monkeypatch, art):
    """Berichts-Formatquote und bestehender Zweitpruefer-Abgleich sind getrennt."""
    huellen = [_lauf(0, 0, urteile=("NO-GO",), pruef_art=art),
               _lauf(1, 1, urteile=("NO-GO",), pruef_art=art)]
    server = _installiere_welle(monkeypatch, huellen, metriken=[])
    lb.werte_fuer_welle(WELLE)
    posts = [p for p in server.posts if p["name"] == lb.STIMMT_NAME]
    assert {p["observationId"]: p["value"] for p in posts} == {
        "obs-0": 1, "obs-1": 1}


def test_e3_leere_metrik_antwort_ist_kein_ausfall(monkeypatch):
    """Eine leere `data`-Liste heisst „keine Huelle hat einen Wert“ — das ist
    die volle Zahl der NO-GO-Huellen, nicht `nicht bestimmbar`."""
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("NO-GO",))]
    server = _installiere_welle(monkeypatch, huellen, metriken=[])
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == "NO-GO-Läufe ohne Router-Urteil: 2"
    assert [a for a in server.aufrufe if a[1].endswith("/metrics")]


def test_e3_fund_nein_ist_ein_vorhandenes_urteil(monkeypatch):
    """„Fund stimmt = nein“ (`avg_value` 0) ist ein vorhandenes Router-Urteil —
    nur das Fehlen zaehlt in die Luecke."""
    huellen = [_lauf(0, 0, urteile=("NO-GO",))]
    _installiere_welle(
        monkeypatch, huellen,
        metriken=[{"name": "fund_bestaetigt", "observationId": "obs-0",
                   "avg_value": 0}])
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == "NO-GO-Läufe ohne Router-Urteil: 0"


@pytest.mark.parametrize("vermerke,offen", [
    ("%s 0 stimmte\n%s 1 stimmte-nicht Grund" % (PID, PID), 0),
    ("%s 0 stimmte-nicht Grund" % PID, 1),
    ("%s 0 stimmte-nicht Grund\n%s 1 beobachtung nur gesehen" % (PID, PID), 1),
])
def test_luecke_zaehlt_im_selben_lauf_geschriebene_vermerke_als_belegt(
        monkeypatch, capsys, vermerke, offen):
    """Ticket #3043: echter Weg Vermerke schreiben -> Abschluss-Baustein, waehrend die
    Fund-Abfrage noch leer antwortet (gerade Geschriebenes ist nicht lesbar). Selbst
    geschriebene Huellen sind belegt, nicht geschriebene bleiben gezaehlt."""
    import ticket_sitzung as ts
    huellen = [_lauf(0, 0, urteile=("NO-GO",)), _lauf(1, 1, urteile=("NO-GO",))]
    server = _installiere_welle(monkeypatch, huellen, metriken=[])
    monkeypatch.setattr(sb, "huellen_zu_pruefung", lambda *a, **k: list(huellen))
    monkeypatch.setattr(pz, "_spuren_an", lambda: True)
    monkeypatch.setattr(ts, "_commits_vor_main", lambda zweig: 0)
    uebergabe = "## %s\n%s\n" % (ts.NO_GO_UEBERSCHRIFT, vermerke)
    stand = {}

    ts._landen_vermerke("42", uebergabe, bewertet=stand.setdefault("bewertete_huellen", set()))
    capsys.readouterr()
    ts._abschluss_baustein("42", stand)

    assert "NO-GO-Läufe ohne Router-Urteil: %d" % offen in capsys.readouterr().out
    assert [a for a in server.aufrufe if a[1].endswith("/metrics")] if offen else True


def test_e3_luecken_zeile_ohne_no_go_ist_gesicherte_null(monkeypatch):
    """Ohne eine einzige NO-GO-Huelle ist die 0 belegt — die zweite Abfrage
    entfaellt (kein zweiter Lese-Weg ohne Anlass)."""
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == "NO-GO-Läufe ohne Router-Urteil: 0"
    assert not [a for a in server.aufrufe if a[1].endswith("/metrics")]


def test_e3_luecken_zeile_abfrage_ausfall_nicht_bestimmbar(monkeypatch):
    """Faellt die Boolean-Abfrage aus, steht `nicht bestimmbar` mit Grund —
    keine 0, die niemand belegen kann."""
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)

    def kaputt(methode, pfad, params=None, body=None):
        if pfad.endswith("/metrics"):
            raise sb.SpurenBackendFehler(
                "Langfuse GET /api/public/v2/metrics -> HTTP 500")
        return server(methode, pfad, params, body)

    monkeypatch.setattr(sb, "_anfrage", kaputt)
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == (
        "NO-GO-Läufe ohne Router-Urteil: nicht bestimmbar "
        "(Langfuse GET /api/public/v2/metrics -> HTTP 500)")
    assert erg.zeilen[-1] == erg.luecken_zeile


def test_e3_luecken_zeile_abgeschnittene_abfrage_nicht_bestimmbar(monkeypatch):
    """Ist schon die Huellen-Abfrage abgeschnitten, ist jede NO-GO-Zahl zu
    klein — die Zeile sagt `nicht bestimmbar (Abfrage abgeschnitten)`."""
    _installiere_welle(monkeypatch, [_lauf(0, 0, urteile=("NO-GO",))],
                       abgeschnitten=True)
    erg = lb.werte_fuer_welle(WELLE)
    assert erg.luecken_zeile == (
        "NO-GO-Läufe ohne Router-Urteil: nicht bestimmbar (Abfrage abgeschnitten)")


# =============================================================================
# E3-R3 — Meldungen auch auf dem Rueckgabeweg einzeilig (an der Quelle)
# =============================================================================
def _merke_bewertung(monkeypatch):
    """`werte_fuer_welle` laeuft EINMAL echt, das Ergebnis wird mitgegeben."""
    gesehen = {}
    echt = lb.werte_fuer_welle

    def merke(welle_id, **kw):
        gesehen["erg"] = echt(welle_id, **kw)
        return gesehen["erg"]

    monkeypatch.setattr(lb, "werte_fuer_welle", merke)
    return gesehen


def test_e3r3_schreibfehler_mehrzeilig_wird_eine_zeile(monkeypatch, capsys):
    """Ein gefangener `SpurenBackendFehler("Zeile 1\\nZeile 2")` landet
    einzeilig in `ergebnis.fehler` und erzeugt am Abschluss-Anschluss genau
    EINE stderr-Zeile — bereinigt wird an der Quelle (`_schreibe`), damit
    beide Verbraucher sicher sind."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    posts = []

    def erster_post_kaputt(methode, pfad, params=None, body=None):
        if methode == "POST":
            posts.append(pfad)
            if len(posts) == 1:
                raise sb.SpurenBackendFehler("Zeile 1\nZeile 2")
        return server(methode, pfad, params, body)

    monkeypatch.setattr(sb, "_anfrage", erster_post_kaputt)
    gesehen = _merke_bewertung(monkeypatch)
    pz.drucke_abschluss_baustein(WELLE)

    erg = gesehen["erg"]
    assert len(erg.fehler) == 1
    assert "\n" not in erg.fehler[0] and "\r" not in erg.fehler[0]
    assert "Zeile 1 Zeile 2" in erg.fehler[0]
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith("[pruefvorgang_zaehler] Bewertung: ")
    assert "Zeile 1 Zeile 2" in err


def test_e3r3_ausfall_mehrzeilig_wird_eine_zeile(monkeypatch, capsys):
    """Dasselbe fuer einen Ausfall-Eintrag: der Grund aus dem Zaehler traegt
    einen Umbruch, `ergebnis.ausfaelle` bleibt einzeilig und der
    Abschluss-Anschluss schreibt genau EINE stderr-Zeile."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    huellen = [_lauf(0, 0, urteile=("GO",)), _lauf(1, 1, urteile=("GO",)),
               _lauf(9, model="m", anlass="bau", urteile=None)]
    z = _zaehlung(kernwert=None, zusatzwert=None,
                  status=pz.STATUS_UNBESTIMMBAR,
                  gruende=["Spuren-Backend: Zeile 1\nZeile 2"],
                  zusatz_gruende=["Spuren-Backend-Fehler"])
    _installiere_welle(monkeypatch, huellen, zaehlung=z)
    gesehen = _merke_bewertung(monkeypatch)
    pz.drucke_abschluss_baustein(WELLE)

    erg = gesehen["erg"]
    assert len(erg.ausfaelle) == 1
    assert "\n" not in erg.ausfaelle[0] and "\r" not in erg.ausfaelle[0]
    assert "Zeile 1 Zeile 2" in erg.ausfaelle[0]
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert err.startswith("[pruefvorgang_zaehler] Ausfall: ")
    assert "Zeile 1 Zeile 2" in err


# =============================================================================
# E3-R4 — Fehler der Fund-Abfrage zusaetzlich laut melden
# =============================================================================
def _fund_abfrage_kaputt(monkeypatch, server, text):
    """Die scores-boolean-Abfrage scheitert, alles andere laeuft weiter."""
    def kaputt(methode, pfad, params=None, body=None):
        if pfad.endswith("/metrics"):
            raise sb.SpurenBackendFehler(text)
        return server(methode, pfad, params, body)

    monkeypatch.setattr(sb, "_anfrage", kaputt)


def test_e3r4_fund_fehler_welle_endet_mit_exit_1(monkeypatch, capsys):
    """E3-R4: scheitert die Fund-Abfrage, bleibt die Ausgabezeile woertlich
    `nicht bestimmbar (HTTP 500)`; der Grund steht zusaetzlich in
    `ergebnis.fehler`, und der Befehl `welle` endet mit Exit 1 und genau
    einer stderr-Zeile."""
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    _fund_abfrage_kaputt(monkeypatch, server, "HTTP 500")

    assert lb.main(["welle", "--welle-id", WELLE]) == 1
    ausgabe = capsys.readouterr()
    assert ("NO-GO-Läufe ohne Router-Urteil: nicht bestimmbar (HTTP 500)"
            in ausgabe.out)
    assert ausgabe.err.count("\n") == 1
    assert ausgabe.err.startswith("[langfuse_bewertung] Fehler: ")
    assert "HTTP 500" in ausgabe.err


def test_e3r4_fund_fehler_abschluss_genau_eine_zeile(monkeypatch, capsys):
    """E3-R4: der Abschluss-Anschluss bleibt fail-open — der Grund erzeugt
    genau EINE stderr-Zeile, der Baustein laeuft weiter und liefert seine
    Zaehlung."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    _fund_abfrage_kaputt(monkeypatch, server, "HTTP 500")

    z = pz.drucke_abschluss_baustein(WELLE)
    assert isinstance(z, pz.PruefvorgangZaehlung)
    ausgabe = capsys.readouterr()
    assert ("NO-GO-Läufe ohne Router-Urteil: nicht bestimmbar (HTTP 500)"
            in ausgabe.out)
    assert ausgabe.err.count("\n") == 1
    assert ausgabe.err.startswith("[pruefvorgang_zaehler] Bewertung: ")
    assert "HTTP 500" in ausgabe.err


def test_e3r4_mehrzeiliger_fund_fehler_bleibt_eine_zeile(monkeypatch, capsys):
    """E3-R4: ein mehrzeiliger Fehlertext der Fund-Abfrage bleibt in der
    Ausgabezeile, in `fehler` und auf stderr eine Zeile."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    _fund_abfrage_kaputt(monkeypatch, server, "HTTP 500\nZeile 2")
    gesehen = _merke_bewertung(monkeypatch)

    pz.drucke_abschluss_baustein(WELLE)

    erg = gesehen["erg"]
    assert erg.luecken_zeile == ("NO-GO-Läufe ohne Router-Urteil: "
                                 "nicht bestimmbar (HTTP 500 Zeile 2)")
    assert len(erg.fehler) == 1
    assert "\n" not in erg.fehler[0] and "\r" not in erg.fehler[0]
    assert "HTTP 500 Zeile 2" in erg.fehler[0]
    ausgabe = capsys.readouterr()
    assert ("NO-GO-Läufe ohne Router-Urteil: nicht bestimmbar "
            "(HTTP 500 Zeile 2)" in ausgabe.out)
    assert ausgabe.err.count("\n") == 1
    assert "HTTP 500 Zeile 2" in ausgabe.err


# =============================================================================
# E3-R5 — leerer Grund nach der Bereinigung ist nicht bestimmbar (Audit R4/F1)
# =============================================================================
def test_e3r5_grund_nur_steuerzeichen_ist_nicht_bestimmbar(monkeypatch, capsys):
    """E3-R5 (F1): ein Fehlertext, der nach der Bereinigung leer ist (nur
    `\\x00`), gilt als `nicht bestimmbar` mit dem Ausnahmetyp als Grund — nie
    als Erfolg mit einer falschen 0 und nie mit leerem Klammerzusatz."""
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    huellen = [_lauf(0, 0, urteile=("NO-GO",)),
               _lauf(1, 1, urteile=("GO",))]
    server = _installiere_welle(monkeypatch, huellen)
    _fund_abfrage_kaputt(monkeypatch, server, "\x00")
    gesehen = _merke_bewertung(monkeypatch)

    pz.drucke_abschluss_baustein(WELLE)

    erg = gesehen["erg"]
    assert erg.luecken_zeile == ("NO-GO-Läufe ohne Router-Urteil: "
                                 "nicht bestimmbar (SpurenBackendFehler)")
    assert erg.fehler == [erg.luecken_zeile]
    assert "()" not in erg.luecken_zeile
    ausgabe = capsys.readouterr()
    assert "NO-GO-Läufe ohne Router-Urteil: 0" not in ausgabe.out
    assert "nicht bestimmbar (SpurenBackendFehler)" in ausgabe.out
    assert ausgabe.err.count("\n") == 1
    assert "SpurenBackendFehler" in ausgabe.err


# =============================================================================
# W1a — landen_tests_gruen (W-Dauerbewertung W1a-E2)
# =============================================================================
def _beob_bau(nr, model="m-1", start="2026-11-08T18:00:00+00:00", versuch="1"):
    """Bau-Huelle in Beobachtungs-Rohform (Name cli_adapter.run), wie sie
    `laeufe_der_welle` nach `_als_lauf` liest."""
    meta = {"welle_id": WELLE, "anlass": "bau", "model": model}
    if versuch is not None:
        meta["pruef_versuch"] = versuch
    return {"id": "obs-%d" % nr, "traceId": "tr-%d" % nr, "name": sb.HUELLE_NAME,
            "startTime": start, "metadata": meta}


def _installiere_landen(monkeypatch, beobachtungen, fehl_bei_post=None,
                        abgeschnitten=False, leser_fehler=None):
    """Backend faken: Beobachtungen als echter Lese-Weg (mit `_als_lauf`), der
    Schreibweg merkt die POST-Bodies. `leser_fehler` wirft statt der
    Beobachtungen (Spuren-Backend aus)."""
    server = _installiere(monkeypatch, beobachtungen, fehler_bei_post=fehl_bei_post)
    if leser_fehler:
        def kaputt(welle_id, limit=None):
            raise leser_fehler
        monkeypatch.setattr(sb, "laeufe_der_welle", kaputt)
        return server

    def leser(welle_id, limit=None):
        return [sb._als_lauf(b) for b in beobachtungen], abgeschnitten
    monkeypatch.setattr(sb, "laeufe_der_welle", leser)
    return server


TICKET = "1500"
VERSUCH_ID = "^%s-landen-\\d{8}T\\d{6}\\.\\d{6}[Zz]$" % WELLE


def test_w1a_gruen_eins_an_juengste_bau_huelle(monkeypatch, capsys):
    """Ziel = juengste Bau-Huelle (`startzeit`), Wert 1, BOOLEAN, Kennung
    `<welle_id>-landen-<UTC-Versuch>`, Kommentar traegt Ticket, Testanzahl, Dauer."""
    server = _installiere_landen(
        monkeypatch,
        [_beob_bau(0, model="m-1", start="2026-11-08T18:00:00+00:00"),
         _beob_bau(1, model="m-1", start="2026-11-08T18:05:00+00:00"),
         _beob(9, 0)])
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 9, 12.34) is True
    assert len(server.posts) == 1
    body = server.posts[0]
    assert body["observationId"] == "obs-1"
    assert body["name"] == "landen_tests_gruen"
    assert body["value"] == 1
    assert body["dataType"] == "BOOLEAN"
    assert re.match(VERSUCH_ID, body["id"]), body["id"]
    assert body["comment"] == "Ticket %s, 9 Tests, 12.3 s" % TICKET
    pfad = [a[1] for a in server.aufrufe if a[0] == "POST"][0]
    assert pfad == "/api/public/scores"
    ausgabe = capsys.readouterr()
    assert "landen_tests_gruen=1 geschrieben" in ausgabe.out
    assert "Huelle obs-1" in ausgabe.out
    assert ausgabe.err == ""


def test_w1a_rot_ist_null(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0)])
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, False, 9, 3.0) is True
    assert server.posts[0]["value"] == 0


def test_w1a_zwei_versuche_zwei_kennungen(monkeypatch):
    """Keine Zaehl-Datei: jeder Versuch schreibt seinen eigenen Wert; „erster
    Versuch" ist die frueheste Kennung. Die Uhr ist am Schreibweg aufgezogen,
    damit der Test deterministisch ist (im Betrieb laeuft die echte Wanduhr)."""
    sekunden = {"wert": 0}

    class Zeit:
        @staticmethod
        def now(_tz):
            sekunden["wert"] += 1
            return datetime(2026, 11, 8, 18, 0, sekunden["wert"] % 60, 123456,
                            tzinfo=timezone.utc)

    monkeypatch.setattr(lb, "datetime", Zeit)
    server = _installiere_landen(monkeypatch, [_beob_bau(0)])
    erster = lb.schreibe_landen_tests_gruen(WELLE, TICKET, False, 9, 1.0)
    zweiter = lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 9, 2.0)
    assert erster is True and zweiter is True
    (eins, zwei) = server.posts
    assert eins["id"] != zwei["id"]
    assert (eins["value"], zwei["value"]) == (0, 1)
    assert re.match(VERSUCH_ID, eins["id"]) and re.match(VERSUCH_ID, zwei["id"])


def test_w1a_mehrere_bauer_steht_im_comment(monkeypatch):
    server = _installiere_landen(
        monkeypatch,
        [_beob_bau(0, model="m-a", start="2026-11-08T18:00:00+00:00"),
         _beob_bau(1, model="m-b", start="2026-11-08T19:00:00+00:00")])
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 2, 5.0) is True
    assert server.posts[0]["comment"].endswith(", mehrere Bauer")
    assert server.posts[0]["comment"] == "Ticket %s, 2 Tests, 5.0 s, mehrere Bauer" % TICKET


def test_w1a_ohne_bau_huelle_nichts_gesendet_laut(monkeypatch, capsys):
    server = _installiere_landen(monkeypatch, [_beob(9, 0)])   # pruef-Huelle, kein anlass=bau
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 9, 3.0) is False
    assert server.posts == []
    err = capsys.readouterr().err
    assert "nicht geschrieben" in err
    assert "keine Bau-Huelle" in err


def test_w1a_spuren_backend_aus_laut_ohne_post(monkeypatch, capsys):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:3100")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-platzhalter")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-platzhalter")
    server = _installiere_landen(monkeypatch, [], leser_fehler=sb.SpurenBackendFehler(
        "Langfuse nicht erreichbar bei /api/public/v2/observations (URLError)"))
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 9, 3.0) is False
    assert server.posts == []
    err = capsys.readouterr().err
    assert "nicht geschrieben" in err and "URLError" in err
    assert "sk-platzhalter" not in err and "pk-platzhalter" not in err


def test_w1a_abgeschnitten_kein_wert(monkeypatch, capsys):
    server = _installiere_landen(monkeypatch, [], abgeschnitten=True)
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 9, 3.0) is False
    assert server.posts == []
    err = capsys.readouterr().err
    assert "nicht geschrieben" in err and "abgeschnitten" in err


def test_w1a_summenzeile_unlesbar_steht_laut_im_comment(monkeypatch, capsys):
    """Testanzahl unbekannt (keine pytest-Summe) → kein stiller Ersatzwert, der
    Kommentar sagt es wörtlich."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0)])
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, None, 3.0) is True
    assert server.posts[0]["comment"] == "Ticket %s, Testanzahl unbekannt, 3.0 s" % TICKET


def test_w1a_testanzahl_text():
    assert lb.testanzahl_text(9) == "9 Tests"
    assert lb.testanzahl_text(1) == "1 Test"
    assert lb.testanzahl_text(None) == "Testanzahl unbekannt"


# --- W1a Runde 6 (Audit Runde 2): Modell-lose Bau-Huelle bekommt keinen Wert ------

def test_w1a_r6_ohne_bau_modell_nichts_gesendet_laut(monkeypatch, capsys):
    """Runde 6 (Audit 2): wie `audit_go_runde1` ueberspringt auch
    `landen_tests_gruen` den Fall "Bau-Huelle ohne bestimmbares Modell" - kein
    geratener Wert, eine laute Zeile mit Grund, Rueckgabe nicht gesendet."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model=None)])
    assert lb.schreibe_landen_tests_gruen(WELLE, TICKET, True, 9, 3.0) is False
    assert server.posts == []
    err = capsys.readouterr().err
    assert "nicht geschrieben" in err
    assert "kein Bau-Modell bestimmbar" in err
    assert "obs-0" in err


# --- W2-E2: fehler_uebersehen ------------------------------------------------------

def _audit_huelle(nr, pid, platz, urteil, start, versuch="1", anlass="pruefung", art="audit"):
    """Pruefer-Huelle in Lauf-Form (wie `laeufe_der_welle`), mit `pruef_urteil` als feedback_stats."""
    stats = ({sb.URTEIL_NAME: {"n": 1, "values": {urteil: 1}}} if urteil else None)
    return {"id": "au-%d" % nr, "trace_id": "tau-%d" % nr, "start_time": start,
            "extra": {"metadata": {"welle_id": "ticket-1400", "anlass": anlass, "pruef_art": art,
                                   "pruefung_id": pid, "pruef_platz": str(platz),
                                   "pruef_versuch": versuch}},
            "feedback_stats": stats}


def _installiere_uebersehen(monkeypatch, huellen, abgeschnitten=False):
    server = Server([])
    monkeypatch.setattr(sb, "_anfrage", server)
    gefragt = []

    def leser(welle_id, limit=None):
        gefragt.append(welle_id)
        return list(huellen), abgeschnitten
    monkeypatch.setattr(sb, "laeufe_der_welle", leser)
    server.gefragt = gefragt
    return server


def test_w2e2_zwei_go_ein_nogo_im_letzten_audit_zwei_scores(monkeypatch):
    """Letzter Audit: Platz 0 GO, Platz 1 GO (hoechster Versuch), dazu ein NO-GO-Lauf mit
    niedrigerem Versuch auf Platz 1 -> zwei Werte; ein NO-GO-Platz bekommt keinen."""
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidneu000001", 0, "GO", "2026-11-05T10:00:00+00:00"),
        _audit_huelle(1, "pidneu000001", 1, "NO-GO", "2026-11-05T10:01:00+00:00", versuch="1"),
        _audit_huelle(2, "pidneu000001", 1, "GO", "2026-11-05T10:05:00+00:00", versuch="2"),
        _audit_huelle(3, "pidneu000002", 0, "GO", "2026-11-05T11:00:00+00:00"),
        _audit_huelle(4, "pidneu000002", 1, "NO-GO", "2026-11-05T11:00:30+00:00")])
    erg = lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert server.gefragt == ["ticket-1400"]
    assert erg.pruefung_id == "pidneu000002"
    assert erg.geschrieben == [("pidneu000002", 0)]
    assert erg.uebersprungen == 1 and erg.fehler == []
    assert server.posts == [{"id": "pidneu000002-0-uebersehen", "traceId": "tau-3",
                             "observationId": "au-3", "name": "fehler_uebersehen", "value": 1,
                             "dataType": "BOOLEAN",
                             "comment": "Folge von PR #1700 (ticket-1505), Pruefung pidneu000002"}]


def test_w2e2_zwei_plaetze_go_genau_zwei_scores(monkeypatch):
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidneu000001", 0, "GO", "2026-11-05T10:00:00+00:00"),
        _audit_huelle(1, "pidneu000001", 1, "GO", "2026-11-05T10:01:00+00:00"),
        _audit_huelle(2, "pidneu000001", 1, "NO-GO", "2026-11-05T10:02:00+00:00", versuch="0")])
    erg = lb.fehler_uebersehen("1400", "Ticket", 1400, "1505")
    assert erg.geschrieben == [("pidneu000001", 0), ("pidneu000001", 1)]
    assert [p["id"] for p in server.posts] == ["pidneu000001-0-uebersehen",
                                               "pidneu000001-1-uebersehen"]
    assert {(p["name"], p["value"], p["dataType"]) for p in server.posts} == {
        ("fehler_uebersehen", 1, "BOOLEAN")}
    assert server.posts[0]["comment"] == ("Folge von Ticket #1400 (ticket-1505), "
                                          "Pruefung pidneu000001")


def test_w2e2_aelteres_audit_wird_nicht_belastet(monkeypatch):
    """Das fruehere Audit hatte GO auf beiden Plaetzen, das letzte nur NO-GO: kein Wert."""
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidalt000001", 0, "GO", "2026-11-01T10:00:00+00:00"),
        _audit_huelle(1, "pidalt000001", 1, "GO", "2026-11-01T10:01:00+00:00"),
        _audit_huelle(2, "pidneu000002", 0, "NO-GO", "2026-11-05T10:00:00+00:00"),
        _audit_huelle(3, "pidneu000002", 1, None, "2026-11-05T10:01:00+00:00")])
    erg = lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert erg.pruefung_id == "pidneu000002"
    assert erg.geschrieben == [] and erg.uebersprungen == 2
    assert server.posts == []


def _utc(stunde, minute):
    return datetime(2026, 11, 29, stunde, minute, tzinfo=timezone.utc)


def _akten_huellen():
    """Befund-Akte 110-t3083: zwei Audits vor der Landung von PR #3087, eines (PR #3112) danach."""
    return [
        _audit_huelle(0, "68fd9b1e15de", 0, "GO", "2026-11-29T03:22:00+00:00"),
        _audit_huelle(1, "43a578c17184", 0, "GO", "2026-11-29T03:28:00+00:00"),
        _audit_huelle(2, "0bffa2aa7426", 0, "GO", "2026-11-29T13:18:00+00:00"),
        _audit_huelle(3, "0bffa2aa7426", 1, "GO", "2026-11-29T13:19:00+00:00")]


def test_w2e2_pr_fenster_belastet_audit_vor_der_landung(monkeypatch):
    server = _installiere_uebersehen(monkeypatch, _akten_huellen())
    erg = lb.fehler_uebersehen("1400", "PR", 3087, "3083", bis=_utc(3, 40))
    assert erg.pruefung_id == "43a578c17184"
    assert erg.geschrieben == [("43a578c17184", 0)]
    assert [(p["id"], p["observationId"]) for p in server.posts] == [
        ("43a578c17184-0-uebersehen", "au-1")]
    assert server.posts[0]["comment"] == ("Folge von PR #3087 (ticket-3083), "
                                          "Pruefung 43a578c17184")


def test_w2e2_pr_fenster_audit_vor_vorgaenger_pr_nicht_belastet(monkeypatch):
    """`ab` = Landung des Vorgaenger-PR: nur Audits danach gehoeren zu PR #N."""
    server = _installiere_uebersehen(monkeypatch, _akten_huellen())
    erg = lb.fehler_uebersehen("1400", "PR", 3112, "3083", bis=_utc(14, 0), ab=_utc(3, 40))
    assert erg.pruefung_id == "0bffa2aa7426"
    assert {p["observationId"] for p in server.posts} == {"au-2", "au-3"}
    server = _installiere_uebersehen(monkeypatch, _akten_huellen())
    erg = lb.fehler_uebersehen("1400", "PR", 3100, "3083", bis=_utc(12, 0), ab=_utc(3, 40))
    assert erg.pruefung_id == "" and erg.geschrieben == [] and server.posts == []


def test_w2e2_pr_fenster_ohne_vorgang_schreibt_nichts(monkeypatch):
    server = _installiere_uebersehen(monkeypatch, _akten_huellen())
    erg = lb.fehler_uebersehen("1400", "PR", 3000, "3083", bis=_utc(3, 0))
    assert erg.pruefung_id == "" and erg.geschrieben == [] and erg.uebersprungen == 0
    assert server.posts == []


def test_w2e2_pr_landung_fenster_aus_gh(monkeypatch):
    import welle_merge as wm
    gerufen = []

    def gh_json(args, cwd):
        gerufen.append(args)
        if args[1] == "view":
            return {"headRefName": "ticket/3083-x", "mergedAt": "2026-11-29T13:40:00Z"}, ""
        return [{"number": 3200, "mergedAt": "2026-11-29T20:00:00Z"},
                {"number": 3112, "mergedAt": "2026-11-29T13:40:00Z"},
                {"number": 3087, "mergedAt": "2026-11-29T03:40:00Z"},
                {"number": 3001, "mergedAt": "2026-11-28T09:00:00Z"}], ""
    monkeypatch.setattr(wm, "_gh_json", gh_json)
    assert lb.pr_landung(3112) == ("3083", _utc(13, 40), _utc(3, 40), "")
    assert gerufen == [
        ["pr", "view", "3112", "--json", "headRefName,mergedAt"],
        ["pr", "list", "--head", "ticket/3083-x", "--state", "merged", "--json",
         "number,mergedAt", "--limit", "100"]]


_ANSICHT_OK = {"headRefName": "ticket/3083-x", "mergedAt": "2026-11-29T13:40:00Z"}


@pytest.mark.parametrize("ansicht, liste, grund", [
    ({"headRefName": "ticket/3083-x", "mergedAt": None}, [], "PR nicht gemergt"),
    ({"headRefName": "welle/x", "mergedAt": "2026-11-29T13:40:00Z"}, [], "Zweig welle/x"),
    (None, [], "gh aus"),
    (_ANSICHT_OK, None, "gh aus"),
    (_ANSICHT_OK, [{"number": n, "mergedAt": "2026-11-28T09:00:00Z"} for n in range(100)],
     "Liste voll"),
])
def test_w2e2_pr_landung_nennt_grund_statt_fenster(monkeypatch, ansicht, liste, grund):
    import welle_merge as wm

    def gh_json(args, cwd):
        daten = ansicht if args[1] == "view" else liste
        return daten, ("" if daten is not None else "gh aus")
    monkeypatch.setattr(wm, "_gh_json", gh_json)
    ticket_nr, bis, ab, text = lb.pr_landung(3112)
    assert (ticket_nr, bis, ab) == (None, None, None)
    assert grund in text


def test_w2e2_abgeschnitten_schreibt_nichts(monkeypatch):
    """Unvollstaendiger Bestand: letztes Audit/hoechster Versuch ungewiss → 0 Score-Aufrufe."""
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidalt000001", 0, "GO", "2026-11-01T10:00:00+00:00")],
        abgeschnitten=True)
    erg = lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert erg.abgeschnitten is True
    assert erg.geschrieben == [] and erg.pruefung_id == "" and server.posts == []


def test_w2e2_wiederholung_gleiche_id(monkeypatch):
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidneu000001", 0, "GO", "2026-11-05T10:00:00+00:00")])
    lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert len(server.posts) == 2
    assert server.posts[0]["id"] == server.posts[1]["id"] == "pidneu000001-0-uebersehen"


def test_w2e2_keine_huellen_leere_rueckgabe(monkeypatch):
    server = _installiere_uebersehen(monkeypatch, [])
    erg = lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert erg.pruefung_id == "" and erg.geschrieben == [] and erg.uebersprungen == 0
    assert server.posts == []


def test_w2e2_nur_audit_laeufe_zaehlen(monkeypatch):
    """Plan-Gegencheck (pruef_art plan) und Bau-Huellen sind kein Audit."""
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidplan00001", 0, "GO", "2026-11-05T10:00:00+00:00", art="plan"),
        _audit_huelle(1, "pidbau000001", 0, "GO", "2026-11-05T10:00:00+00:00", anlass="bau")])
    erg = lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert erg.pruefung_id == "" and server.posts == []


def test_w2e2_schreibfehler_je_platz_laut_ohne_abbruch(monkeypatch):
    server = _installiere_uebersehen(monkeypatch, [
        _audit_huelle(0, "pidneu000001", 0, "GO", "2026-11-05T10:00:00+00:00"),
        _audit_huelle(1, "pidneu000001", 1, "GO", "2026-11-05T10:01:00+00:00")])
    server.fehler_bei_post = sb.SpurenBackendFehler("Langfuse aus\nzweite Zeile")
    erg = lb.fehler_uebersehen("1400", "PR", 1700, "1505")
    assert erg.geschrieben == []
    assert len(erg.fehler) == 2 and all("\n" not in f for f in erg.fehler)


# --- W2-E1: nachlese -> merge_tests_gruen -------------------------------------------

def _nachlese_gh(monkeypatch, laeufe, jobs, commits, zweige, gh_fehler=None):
    """gh gefaelscht (kein Netz, nur lesende Befehle): `laeufe` = Antwort von `run list`,
    `jobs` {run_id: [(name, conclusion)]}, `commits` unbenutzt (die PR-Zahl kommt aus dem
    Lauf-Titel `displayTitle`; ein `api`-Aufruf waere ein Fehler), `zweige` {pr: Kopf-Zweig}.
    Rueckgabe: Liste aller gh-Argumentlisten."""
    import welle_merge as wm
    gerufen = []

    def gh_json(args, cwd):
        gerufen.append(list(args))
        if gh_fehler:
            return None, gh_fehler
        if args[:2] == ["run", "list"]:
            return laeufe, ""
        if args[:2] == ["run", "view"]:
            assert args[3] == "--attempt"        # Versuch des Laufs mitgeben
            return {"jobs": [{"name": n, "conclusion": c} for n, c in jobs[int(args[2])]]}, ""
        if args[:2] == ["pr", "view"]:
            return {"headRefName": zweige[int(args[2])]}, ""
        raise AssertionError("unerwarteter gh-Aufruf %r" % (args,))
    monkeypatch.setattr(wm, "_gh_json", gh_json)
    return gerufen


def _mq_lauf(lauf_id, sha, zweig="mergify/merge-queue/pr-1", status="completed",
             titel="merge queue: merged #101: Ticket #1400: frueher", attempt=1):
    lauf = {"databaseId": lauf_id, "headBranch": zweig, "headSha": sha,
            "conclusion": "x", "status": status}
    if attempt is not None:
        lauf["attempt"] = attempt
    if titel is not None:
        lauf["displayTitle"] = titel
    return lauf


FEST = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)


def test_w2e1_gruen_und_rot_ein_pr_zwei_werte(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(
        monkeypatch,
        [_mq_lauf(11, "sha-g", titel="merge queue: merged #101: Ticket #1400: frueher"),
         _mq_lauf(12, "sha-r", titel="merge queue: merged #102")],
        {11: [("ks-tests-vorlauf", "success"), ("ks-tests", "success")],
         12: [("ks-tests", "failure")]},
        {"sha-g": "Merge of #101 (queue)", "sha-r": "Merge of #102 (queue)"},
        {101: "ticket/1400-frueher", 102: "ticket/1401-anderes"})
    erg = lb.nachlese(jetzt=FEST)
    assert (erg.gelesen, erg.vorhanden, erg.geschrieben, erg.gruen, erg.rot) == (2, 0, 2, 1, 1)
    assert erg.fehler == []
    assert [(p["id"], p["name"], p["value"], p["dataType"]) for p in server.posts] == [
        ("ticket-1400-merge-11-1", "merge_tests_gruen", 1, "BOOLEAN"),
        ("ticket-1401-merge-12-1", "merge_tests_gruen", 0, "BOOLEAN")]
    assert server.posts[0]["comment"] == "Merge-Lauf 11, Versuch 1, PR #101"
    assert gh[0] == ["run", "list", "--workflow", "ks-tests-pc.yml", "--created", ">=2026-11-04",
                     "--limit", "1000", "--json",
                     "databaseId,attempt,headBranch,headSha,displayTitle,conclusion,status"]
    assert all(a[:2] in (["run", "list"], ["run", "view"], ["pr", "view"]) or a[0] == "api"
               for a in gh)                  # nur lesende gh-Befehle
    assert "neu geschrieben 2 (gruen 1 / rot 1)" in erg.zeile()
    assert "gelesen 2 · schon vorhanden 0" in erg.zeile()


def test_w2e1_keine_obergrenze_fuer_gh_run_view(monkeypatch):
    """Runde 3: alle unbekannten Merge-Laeufe werden gelesen (kein stilles Limit), andere Laeufe
    stoeren nicht."""
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    andere = [_mq_lauf(100 + i, "sha-x", zweig="ticket/1-x") for i in range(60)]
    ids = list(range(1000, 1075))
    merge = [_mq_lauf(i, "sha-m") for i in ids]
    jobs = {i: [("ks-tests", "success")] for i in ids}
    gh = _nachlese_gh(monkeypatch, andere + merge, jobs, {}, {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert erg.gelesen == 75 and erg.geschrieben == 75 and erg.fehler == []
    assert len([a for a in gh if a[:2] == ["run", "view"]]) == 75


def test_w2e1_bekannter_lauf_kein_gh_run_view_unbekannter_schon(monkeypatch):
    """Runde 3: Lauf-ID mit vorhandenem Wert (Metrics-Abfrage `id`) → kein `gh run view`, kein
    Schreiben; unbekannter Lauf → view + Wert."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    server.metriken = [{"id": "ticket-1400-merge-11-1", "count_count": 1},
                       {"id": "fremd", "count_count": 1}]
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a"), _mq_lauf(12, "sha-b")],
                      {11: [("ks-tests", "success")], 12: [("ks-tests", "failure")]}, {},
                      {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert [a[2] for a in gh if a[:2] == ["run", "view"]] == ["12"]
    assert (erg.gelesen, erg.vorhanden, erg.geschrieben, erg.rot) == (1, 1, 1, 1)
    assert [p["id"] for p in server.posts] == ["ticket-1400-merge-12-1"]
    abfrage = json.loads([a for a in server.aufrufe if a[1].endswith("/metrics")][0][2]["query"])
    assert abfrage["view"] == "scores-boolean" and abfrage["dimensions"] == [{"field": "id"}]
    assert abfrage["filters"][0]["value"] == "merge_tests_gruen"
    assert "schon vorhanden 1" in erg.zeile()


def test_w2e1_gleicher_lauf_neuer_versuch_wird_eigener_wert(monkeypatch):
    """Runde 4: Lauf 11 Versuch 1 (rot) ist bekannt, Versuch 2 (gruen) ist neu → `gh run view
    --attempt 2`, eigener Wert `-2`; der rote Wert bleibt stehen."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    server.metriken = [{"id": "ticket-1400-merge-11-1", "count_count": 1}]
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a", attempt=2)],
                      {11: [("ks-tests", "success")]}, {}, {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert [a for a in gh if a[:2] == ["run", "view"]] == [
        ["run", "view", "11", "--attempt", "2", "--json", "jobs"]]
    assert (erg.gelesen, erg.vorhanden, erg.geschrieben, erg.gruen) == (1, 0, 1, 1)
    assert [(p["id"], p["value"]) for p in server.posts] == [("ticket-1400-merge-11-2", 1)]
    assert server.posts[0]["comment"] == "Merge-Lauf 11, Versuch 2, PR #101"


def test_w2e1_bekanntes_paar_lauf_und_versuch_kein_view(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    server.metriken = [{"id": "ticket-1400-merge-11-2", "count_count": 1}]
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a", attempt=2)],
                      {11: [("ks-tests", "success")]}, {}, {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert erg.vorhanden == 1 and server.posts == []
    assert not [a for a in gh if a[:2] == ["run", "view"]]


def test_w2e1_fehlendes_attempt_kein_wert_gezaehlt(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a", attempt=None)],
                      {11: [("ks-tests", "success")]}, {}, {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert erg.ohne_versuch == 1 and erg.gelesen == 0 and erg.geschrieben == 0
    assert server.posts == [] and not [a for a in gh if a[:2] == ["run", "view"]]
    assert "ohne Versuchs-Nr. 1" in erg.zeile()


def test_w2e1_batch_und_ohne_titel_vor_dem_bekannt_check_ohne_gh(monkeypatch):
    """Runde 3: Titel-Pruefung kommt vor `gh run view` (billig zuerst)."""
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s", titel="merge queue: checking #1 + #2 together on main"),
                                    _mq_lauf(12, "s", titel=None)], {}, {}, {})
    erg = lb.nachlese(jetzt=FEST)
    assert (erg.mehrere_prs, erg.ohne_titel, erg.gelesen) == (1, 1, 0)
    assert [a[:2] for a in gh] == [["run", "list"]]


def test_w2e1_lesefehler_bekannte_werte_nichts_geschrieben(monkeypatch):
    """Runde 3: scheitert das Lesen der bekannten Werte, wird weder gh run list/view gerufen noch
    geschrieben (kein Rueckfall auf „alles lesen“); der Fehler ist gezaehlt, Exit 1."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    echt = sb._anfrage

    def kaputt(methode, pfad, params=None, body=None):
        if pfad.endswith("/metrics"):
            raise sb.SpurenBackendFehler("Langfuse GET /api/public/v2/metrics -> HTTP 500")
        return echt(methode, pfad, params, body)
    monkeypatch.setattr(sb, "_anfrage", kaputt)
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert gh == [] and server.posts == [] and erg.gelesen == 0 and erg.geschrieben == 0
    assert len(erg.fehler) == 1 and "nichts geschrieben" in erg.fehler[0] and "HTTP 500" in erg.fehler[0]
    assert "Fehler 1" in erg.zeile()
    assert lb.main(["nachlese"]) == 1


def test_w2e1_bekannte_werte_abfrage_traegt_zeitfenster(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    server.metriken = [{"id": "ticket-1400-merge-11-1", "count_count": 1}]
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    abfrage = json.loads([a for a in server.aufrufe if a[1].endswith("/metrics")][0][2]["query"])
    assert abfrage["fromTimestamp"].startswith("2026-11-03T12:00")      # jetzt − (NACHLESE_TAGE + 1) Tage
    assert abfrage["toTimestamp"].startswith("2026-11-12T12:00")
    assert erg.vorhanden == 1 and erg.gelesen == 0 and not [a for a in gh if a[:2] == ["run", "view"]]


def test_w2e1_bekannte_werte_row_limit_erreicht_ist_fehler(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    server.metriken = [{"id": "ticket-1-merge-%d-1" % i, "count_count": 1} for i in range(1000)]
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-a")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert gh == [] and server.posts == [] and "row_limit 1000 erreicht" in erg.fehler[0]


def test_w2e1_liste_voll_ist_warnung_kein_fehler_exit_0(monkeypatch, capsys):
    """Runde 3: Zahl gelieferter Laeufe == NACHLESE_LISTE_MAX → Warnung (eigenes Feld), kein Fehler."""
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    laeufe = [_mq_lauf(1000 + i, "sha-x", zweig="ticket/1-x") for i in range(lb.NACHLESE_LISTE_MAX - 1)]
    laeufe.append(_mq_lauf(11, "sha-a"))
    _nachlese_gh(monkeypatch, laeufe, {11: [("ks-tests", "success")]}, {}, {101: "ticket/1400-frueher"})
    erg = lb.nachlese(jetzt=FEST)
    assert len(erg.warnungen) == 1 and erg.warnungen[0].startswith("Liste voll")
    assert erg.fehler == [] and erg.geschrieben == 1 and "Warnungen 1" in erg.zeile()
    assert lb.main(["nachlese"]) == 0
    assert "Warnung: Liste voll" in capsys.readouterr().err
    # eine Lauf weniger: keine Warnung
    _nachlese_gh(monkeypatch, laeufe[1:], {11: [("ks-tests", "success")]}, {}, {101: "ticket/1400-frueher"})
    assert lb.nachlese(jetzt=FEST).warnungen == []


def test_w2e1_endzeile_etikett_huelle_oder_modell(monkeypatch):
    erg = lb.NachleseErgebnis(ohne_huelle=2)
    assert "ohne Bau-Huelle/Modell 2" in erg.zeile()


def test_w2e1_wiederholung_gleiche_kennung(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-g")], {11: [("ks-tests", "success")]},
                 {"sha-g": "Merge of #101"}, {101: "ticket/1400-frueher"})
    lb.nachlese()
    lb.nachlese()
    assert [p["id"] for p in server.posts] == ["ticket-1400-merge-11-1"] * 2


@pytest.mark.parametrize("titel", [
    # echte Titel (gh run view, 2026-11-11): Kopf-Commit nennt dort nur den LETZTEN PR
    "merge queue: checking #1699 + #1667 together on main (03d75dc)",
    "merge queue: merged #1718, #1719: Ticket #1344: sys-regelkarte-01-w-rk-5 (+1 more)",
    "merge queue: merged #1718: Ticket #1344: sys-regelkarte-01-w-rk-5 (+1 more)",
])
def test_w2e1_batch_titel_kein_wert_gezaehlt(monkeypatch, titel):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-b", titel=titel)],
                      {11: [("ks-tests", "failure")]}, {}, {1667: "ticket/1400-frueher",
                                                          1719: "ticket/1400-frueher"})
    erg = lb.nachlese()
    assert erg.mehrere_prs == 1 and erg.geschrieben == 0 and server.posts == []
    assert "mehrere PRs 1" in erg.zeile()
    assert not any(a[:2] == ["pr", "view"] or a[0] == "api" for a in gh)


def test_w2e1_ein_pr_titel_mit_ticketnummer_schreibt(monkeypatch):
    """`merged #1181: Ticket #1181: ...` = ein PR; `Ticket #N` im Titel zaehlt nicht mit."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-e", titel="merge queue: merged #1181")],
                 {11: [("ks-tests", "success")]}, {}, {1181: "ticket/1400-frueher"})
    erg = lb.nachlese()
    assert erg.mehrere_prs == 0 and erg.geschrieben == 1
    assert server.posts[0]["comment"] == "Merge-Lauf 11, Versuch 1, PR #1181"


def test_w2e1_ohne_lauf_titel_kein_wert_laut_gezaehlt(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-n", titel=None),
                                    _mq_lauf(12, "sha-m", titel="merge queue: irgendwas")],
                      {11: [("ks-tests", "success")], 12: [("ks-tests", "success")]}, {}, {})
    erg = lb.nachlese()
    assert erg.ohne_titel == 1 and erg.ohne_pr == 1 and erg.geschrieben == 0
    assert server.posts == [] and "ohne Lauf-Titel 1" in erg.zeile()
    assert not any(a[0] == "api" for a in gh)


def test_w2e1_nicht_mergify_zweig_und_laufender_lauf_ignoriert(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(
        monkeypatch,
        [_mq_lauf(11, "sha-x", zweig="ticket/1400-frueher"),
         _mq_lauf(12, "sha-y", status="in_progress")], {}, {}, {})
    erg = lb.nachlese()
    assert erg.gelesen == 0 and erg.geschrieben == 0 and server.posts == []
    assert len(gh) == 1                       # nur `run list`, kein run view / api


def test_w2e1_job_cancelled_oder_fehlend_kein_wert(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-c"), _mq_lauf(12, "sha-d")],
                 {11: [("ks-tests", "cancelled")], 12: [("ks-tests-vorlauf", "success")]},
                 {}, {})
    erg = lb.nachlese()
    assert erg.ohne_ergebnis == 2 and erg.geschrieben == 0 and server.posts == []


def test_w2e1_pr_ohne_ticket_zweig_kein_wert_gezaehlt(monkeypatch):
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-t")], {11: [("ks-tests", "success")]},
                 {"sha-t": "Merge of #101"}, {101: "dependabot/pip/x"})
    erg = lb.nachlese()
    assert erg.kein_ticket == 1 and erg.fehler == [] and server.posts == []
    assert "kein Ticket-Zweig 1" in erg.zeile()


def test_w2e1_ohne_bau_huelle_gezaehlt_gh_ausfall_laut(monkeypatch):
    server = _installiere_landen(monkeypatch, [])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-g")], {11: [("ks-tests", "success")]},
                 {"sha-g": "Merge of #101"}, {101: "ticket/1400-frueher"})
    erg = lb.nachlese()
    assert erg.ohne_huelle == 1 and server.posts == []
    _nachlese_gh(monkeypatch, [], {}, {}, {}, gh_fehler="gh run list gescheitert: kein Netz")
    erg = lb.nachlese()
    assert erg.fehler == ["gh run list gescheitert: kein Netz"]


def test_w2e1_cli_nachlese_zeile_und_exitcode(monkeypatch, capsys):
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "sha-g")], {11: [("ks-tests", "success")]},
                 {"sha-g": "Merge of #101"}, {101: "ticket/1400-frueher"})
    assert lb.main(["nachlese"]) == 0
    assert capsys.readouterr().out.startswith("Nachlese Merge-Tests: gelesen 1")


# --- W8-E1: Merker fuer abgeschlossene Laeufe (Beispiele 1, 2) ----------------------------------

def _merker_datei():
    import ablage_zustand
    return Path(ablage_zustand.pfad(lb.MERKER_DATEI))


def _run_aufrufe(gh):
    """Aufrufzaehler an der Naht `_gh_json` je Unterbefehl."""
    return {u: len([a for a in gh if a[:2] == u.split()]) for u in ("run list", "run view", "pr view")}


def test_w8e1_zweite_nachlese_ruft_run_view_und_pr_view_nicht_mehr(monkeypatch):
    """Beispiel 1: Merker -> 0 `gh run view`/`gh pr view`, `run list` bleibt 1, gelesen nur neue."""
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s"), _mq_lauf(12, "s", titel="merge queue: merged #102")],
                      {11: [("ks-tests", "success")], 12: [("ks-tests", "failure")]}, {},
                      {101: "ticket/1400-frueher", 102: "ticket/1401-anderes"})
    erste = lb.nachlese(jetzt=FEST)
    assert _run_aufrufe(gh) == {"run list": 1, "run view": 2, "pr view": 2}
    assert (erste.gelesen, erste.gemerkt, erste.geschrieben) == (2, 0, 2)
    gh.clear()
    zweite = lb.nachlese(jetzt=FEST)
    assert _run_aufrufe(gh) == {"run list": 1, "run view": 0, "pr view": 0}
    assert (zweite.gelesen, zweite.gemerkt, zweite.geschrieben, zweite.gruen, zweite.rot) == (0, 2, 2, 1, 1)
    assert "gelesen 0 " in zweite.zeile() and "aus Merker 2" in zweite.zeile()


def test_w8e1_wert_wie_bisher_gruen_rot_und_fehler_ohne_merker(monkeypatch):
    """Beispiel 2: success -> 1, failure -> 0; gh-Fehler -> kein Merker, naechstes Mal wieder gelesen;
    Job ohne Urteil -> kein Merker."""
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s"), _mq_lauf(12, "s"), _mq_lauf(13, "s"),
                                    _mq_lauf(14, "s")],
                      {11: [("ks-tests", "success")], 12: [("ks-tests", "failure")],
                       13: [("ks-tests", "success")], 14: [("ks-tests", None)]},
                      {}, {101: "ticket/1400-frueher"})
    import welle_merge as wm
    echt = wm._gh_json

    def mit_fehler(args, cwd):
        if args[:3] == ["run", "view", "13"]:
            gh.append(list(args))
            return None, "gh: Zeitgrenze"
        return echt(args, cwd)
    monkeypatch.setattr(wm, "_gh_json", mit_fehler)
    erg = lb.nachlese(jetzt=FEST)
    assert [(p["id"], p["value"]) for p in server.posts] == [
        ("ticket-1400-merge-11-1", 1), ("ticket-1400-merge-12-1", 0)]
    assert len(erg.fehler) == 1 and erg.ohne_ergebnis == 1
    merker = json.loads(_merker_datei().read_text(encoding="utf-8"))["eintraege"]
    assert sorted(merker) == ["11-1", "12-1"]                 # weder 13 (Fehler) noch 14 (kein Urteil)
    gh.clear()
    lb.nachlese(jetzt=FEST)
    gelesen = sorted(a[2] for a in gh if a[:2] == ["run", "view"])
    assert gelesen == ["13", "14"]                            # nur die ungemerkten werden wieder gelesen


def test_w8e1_huelle_erst_spaeter_wert_ohne_neue_gh_aufrufe(monkeypatch):
    """Beispiel 2 (dritter Fall): Job-Urteil da, Bau-Huelle erst nach der ersten Nachlese."""
    server = _installiere_landen(monkeypatch, [])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})
    erste = lb.nachlese(jetzt=FEST)
    assert erste.ohne_huelle == 1 and server.posts == []
    assert "11-1" in json.loads(_merker_datei().read_text(encoding="utf-8"))["eintraege"]
    beob = [_beob_bau(0, model="m-1")]
    monkeypatch.setattr(sb, "laeufe_der_welle",
                        lambda welle_id, limit=None: ([sb._als_lauf(b) for b in beob], False))
    gh.clear()
    zweite = lb.nachlese(jetzt=FEST)
    assert zweite.geschrieben == 1 and zweite.gemerkt == 1
    assert [p["id"] for p in server.posts] == ["ticket-1400-merge-11-1"]
    assert _run_aufrufe(gh) == {"run list": 1, "run view": 0, "pr view": 0}


def test_w8e1_ziel_fehler_schreibt_keinen_merker(monkeypatch):
    """Audit A1: meldet die Bau-Huelle-Abfrage (Langfuse) einen Fehler, wird nichts gemerkt."""
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})

    def kaputt(welle_id, limit=None):
        raise sb.SpurenBackendFehler("Langfuse nicht erreichbar")
    monkeypatch.setattr(sb, "laeufe_der_welle", kaputt)
    erste = lb.nachlese(jetzt=FEST)
    assert len(erste.fehler) == 1 and erste.geschrieben == 0
    assert not _merker_datei().exists() or "11-1" not in json.loads(
        _merker_datei().read_text(encoding="utf-8"))["eintraege"]
    gh.clear()
    lb.nachlese(jetzt=FEST)
    assert _run_aufrufe(gh)["run view"] == 1                  # wieder gelesen: kein Merker


def test_w8e1_langfuse_schreibfehler_hinterlaesst_keinen_merker(monkeypatch):
    """Audit-Runde 3 C1: scheitert score_haengen, bleibt kein Merker; naechstes Mal wieder gelesen."""
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})

    def kaputt(*a, **k):
        raise sb.SpurenBackendFehler("Langfuse Schreibfehler")
    monkeypatch.setattr(sb, "score_haengen", kaputt)
    erste = lb.nachlese(jetzt=FEST)
    assert len(erste.fehler) == 1 and erste.geschrieben == 0
    assert not _merker_datei().exists() or "11-1" not in json.loads(
        _merker_datei().read_text(encoding="utf-8"))["eintraege"]
    gh.clear()
    lb.nachlese(jetzt=FEST)
    assert _run_aufrufe(gh)["run view"] == 1


def test_w8e1_kein_ticket_zweig_wird_gemerkt(monkeypatch):
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                      {101: "dependabot/pip/x"})
    lb.nachlese(jetzt=FEST)
    gh.clear()
    zweite = lb.nachlese(jetzt=FEST)
    assert zweite.kein_ticket == 1 and zweite.gemerkt == 1
    assert _run_aufrufe(gh) == {"run list": 1, "run view": 0, "pr view": 0}


def test_w8e1_merker_verfaellt_mit_dem_fenster(monkeypatch):
    from datetime import timedelta
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    gh = _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                      {101: "ticket/1400-frueher"})
    lb.nachlese(jetzt=FEST)
    gh.clear()
    spaeter = FEST + timedelta(days=lb.NACHLESE_TAGE + 1)
    erg = lb.nachlese(jetzt=spaeter)
    assert erg.gemerkt == 0 and erg.gelesen == 1


def test_w8e1_kaputte_merker_datei_ist_leer_nachlese_laeuft_weiter(monkeypatch):
    _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                 {101: "ticket/1400-frueher"})
    datei = _merker_datei()
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text('{"schema": 1, "eintr', encoding="utf-8")
    erg = lb.nachlese(jetzt=FEST)
    assert erg.gelesen == 1 and erg.geschrieben == 1 and erg.fehler == []
    assert "11-1" in json.loads(datei.read_text(encoding="utf-8"))["eintraege"]


def test_w8e1_austausch_scheitert_nachlese_gleiches_ergebnis_eine_zeile(monkeypatch, capsys):
    """Beispiel 8 (Austausch mit PermissionError): kein Merker, gleiches Ergebnis, eine Meldezeile,
    kein Zwischennamen-Rest."""
    import ablage_zustand
    server = _installiere_landen(monkeypatch, [_beob_bau(0, model="m-1")])
    _nachlese_gh(monkeypatch, [_mq_lauf(11, "s")], {11: [("ks-tests", "success")]}, {},
                 {101: "ticket/1400-frueher"})

    def verweigert(quelle, ziel):
        raise PermissionError("Zugriff verweigert")
    monkeypatch.setattr(ablage_zustand.os, "replace", verweigert)
    erg = lb.nachlese(jetzt=FEST)
    assert erg.geschrieben == 1 and erg.fehler == [] and len(server.posts) == 1
    zeilen = [z for z in capsys.readouterr().err.splitlines() if "[ablage]" in z]
    assert len(zeilen) == 1 and "nicht geschrieben" in zeilen[0]
    assert not _merker_datei().exists()
    assert not [p for p in _merker_datei().parent.iterdir() if p.suffix == ".tmp"]


def test_w8b_pool_halter_liest_nur_bei_bedarf(monkeypatch):
    """#3028 Runde 2: der traeger Pool-Halter liest erst, wenn ein Fall den Pool
    wirklich braucht (kein Vermerk vorhanden); ein Fall mit vorhandenem Vermerk
    liest nichts. `stichprobe_pool` soll nie neben dem Halter laufen."""
    item = _go_item(1, model="deepseek-v4.1-flash")
    item["metadata"]["pruefung_id"] = PID
    huellen = [{"id": item["id"], "trace_id": "tr-1",
                "extra": {"metadata": dict(item["metadata"])}}]
    monkeypatch.setattr(sb, "huellen_zu_pruefung", lambda *a, **kw: list(huellen))
    server = _installiere(monkeypatch, [])

    def nie(*a, **kw):
        raise AssertionError("stichprobe_pool soll neben dem Halter nicht laufen")
    monkeypatch.setattr(lb, "stichprobe_pool", nie)
    vermerke = []
    monkeypatch.setattr(lb, "go_scores_lesen", lambda name: list(vermerke))
    halter = []
    def halter_fn():
        halter.append(1)
        return [item]
    lb.go_vermerk(PID, 0, "uebersehen", "BELEG: a.py:1", versuch=1, pool=halter_fn)
    assert halter == [1]
    assert server.posts[0]["observationId"] == item["id"]
    vermerke.append(_go_v3(server.posts[0]))
    lb.go_vermerk(PID, 0, "stimmte", versuch=1, pool=halter_fn)
    assert halter == [1]        # vorhandener Vermerk: kein zweites Lesen
    assert server.posts[1]["observationId"] == item["id"]
