"""B1: Zählregel und Buch im Wegwerf-Ort, ohne Netz."""
import hashlib
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from scripts import pruef_runden as pr


PLAN = {"art": "plan", "papiere": ["B.md"]}
TREUE = {"art": "treue", "papiere": ["B.md", "K.md"]}


def lauf(nr, hashwert, *, kette=PLAN, slots=("A",), go=False, code=2, ende=True,
         marke=""):
    return {"pruefung_id": str(nr), "kette": kette, "hash": hashwert,
            "start": "%03d-0" % nr, "ende": "%03d-1" % nr if ende else "",
            "plaetze": [{"slot": s, "model": "test"} for s in slots],
            "alle_go": go, "exit": code, "hans_go": marke}


def test_ein_urteil_zaehlt_wiederholung_und_rueckkehr_nicht():
    laeufe = [lauf(1, "a"), lauf(2, "b"), lauf(3, "c"),
              lauf(4, "c", slots=("B",)), lauf(5, "a")]
    s = pr.stand(laeufe, PLAN, "B.md")
    assert s["hashes"] == {"a", "b", "c"}
    assert pr.darf_laufen(s, "c", "")
    assert not pr.darf_laufen(s, "d", "")


@pytest.mark.parametrize("kette", [PLAN, TREUE])
def test_3473_ticket_filter_greift_vor_go_reset_und_markierung(kette):
    eigene = dict(lauf(1, "eigen", kette=kette), ticket="ticket-1")
    fremd = dict(lauf(2, "frei", slots=("A", "B"), go=True), ticket="ticket-2")
    alt = lauf(3, "alt", kette=kette, marke="Hans-Go")
    fremde_marke = dict(lauf(4, "fremd", kette=kette, marke="Hans-Go"), ticket="ticket-2")
    laeufe = [eigene, fremd, alt, fremde_marke]
    s = pr.stand(laeufe, kette, "B.md", ticket="ticket-1")
    assert s == {"hashes": {"eigen"}, "laeufe": [eigene], "markiert": set()}
    # Der eigene GO-Reset gilt weiterhin fuer beide Ketten.
    eigenes_go = dict(fremd, ticket="ticket-1")
    assert pr.stand(laeufe + [eigenes_go], kette, "B.md", ticket="ticket-1")["hashes"] == set()
    # Ohne Ticket bleibt das alte Hand-Lauf-Verhalten einschliesslich Altlasten.
    hand = pr.stand(laeufe, kette, "B.md")
    assert hand["hashes"] == {"alt", "fremd"}
    assert hand["markiert"] == {"alt", "fremd"}


@pytest.mark.parametrize("kwargs", [dict(slots=()), dict(ende=False), dict(code=3)])
def test_total_ausfall_unbeendet_und_riegel_zaehlen_nicht(kwargs):
    assert pr.stand([lauf(1, "a", **kwargs)], PLAN, "B.md")["hashes"] == set()


@pytest.mark.parametrize("marke", ["", " ", "\t"])
def test_leere_marke_ist_keine_freigabe(marke):
    s = pr.stand([lauf(i, str(i)) for i in range(1, 4)], PLAN, "B.md")
    assert not pr.darf_laufen(s, "neu", marke)
    assert pr.darf_laufen(s, "neu", "Hans: Go")


def test_marke_gilt_nur_fuer_ihre_fassung_auch_nach_total_ausfall():
    s = pr.stand([lauf(i, str(i)) for i in range(1, 4)] +
                 [lauf(4, "d", slots=(), marke="Hans: Go")], PLAN, "B.md")
    assert pr.darf_laufen(s, "d", "")
    assert not pr.darf_laufen(s, "e", "")


@pytest.mark.parametrize("kette", [PLAN, TREUE, {"art": "kontra", "papiere": ["B.md"]}])
def test_freigabe_ueber_zwei_versuche_setzt_nur_zugehoerige_kette_zurueck(kette):
    vorher = [lauf(i, str(i), kette=kette) for i in range(1, 4)]
    freigabe = [lauf(4, "frei", slots=("A",), go=True, code=1),
                lauf(5, "frei", slots=("B",), go=True, code=1)]
    # Ein einzelnes GO zählt für die eigene Plan-Kette bereits als Runde,
    # setzt aber weder sie noch die Kontra-/Treue-Kette zurück (PG-4).
    assert len(pr.stand(vorher + freigabe[:1], kette, "B.md")["hashes"]) == (4 if kette == PLAN else 3)
    assert pr.stand(vorher + freigabe, kette, "B.md")["hashes"] == set()
    danach = vorher + freigabe + [lauf(6, "neu", kette=kette)]
    assert pr.stand(danach, kette, "B.md")["hashes"] == {"neu"}


@pytest.mark.parametrize("papiere", [["K.md"], ["B.md", "K.md"]])
def test_ueberschneidung_oder_konzept_freigabe_setzt_nicht_zurueck(papiere):
    vorher = [lauf(i, str(i), kette=TREUE) for i in range(1, 4)]
    fremd = lauf(4, "frei", kette={"art": "plan", "papiere": papiere},
                 slots=("A", "B"), go=True, code=0)
    assert len(pr.stand(vorher + [fremd], TREUE, "B.md")["hashes"]) == 3


def test_nogo_oder_derselbe_slot_verhindert_freigabe():
    for zweiter in (lauf(2, "a", slots=("A",), go=True),
                    lauf(2, "a", slots=("B",), go=False)):
        s = pr.stand([lauf(1, "a", go=True), zweiter], PLAN, "B.md")
        assert s["hashes"] == {"a"}


@pytest.mark.parametrize("kette", [PLAN, TREUE, {"art": "kontra", "papiere": ["B.md"]}])
def test_spaetes_nogo_widerruft_freigabe_derselben_fassung(kette):
    vorher = [lauf(i, str(i), kette=kette) for i in range(1, 4)]
    freigabe = [lauf(4, "F", slots=("A",), go=True),
                lauf(5, "F", slots=("B",), go=True)]
    assert pr.stand(vorher + freigabe, kette, "B.md")["hashes"] == set()
    laeufe = vorher + freigabe + [lauf(6, "F", slots=("A",), go=False)]
    s = pr.stand(laeufe, kette, "B.md")
    assert s["hashes"] == ({"1", "2", "3", "F"} if kette == PLAN else {"1", "2", "3"})
    assert not pr.darf_laufen(s, "neu", "")


def test_ungueltige_freigabe_verdeckt_nicht_andere_gueltige_fassung():
    laeufe = [lauf(1, "alt"), lauf(2, "frei", slots=("A", "B"), go=True),
              lauf(3, "F", slots=("A",), go=True),
              lauf(4, "F", slots=("B",), go=True), lauf(5, "F", go=False)]
    assert pr.stand(laeufe, PLAN, "B.md")["hashes"] == {"F"}


def test_hash_messung_pruefzeile_und_zeilenenden(tmp_path):
    p = tmp_path / "B.md"
    text = "# Inhalt\n\n| Art | Lauf |\n|---|---|\n"
    p.write_bytes(text.encode())
    vorher = pr.fassungs_hash([p], tmp_path)
    mit = text + "| Plan-Gegencheck | 20261111T024129-b7febe02 | a · b | NO-GO · GO | _runtime/x.log |\n"
    assert hashlib.sha256(text.encode()).digest() != hashlib.sha256(mit.encode()).digest()
    p.write_bytes(mit.replace("\n", "\r\n").encode())
    assert pr.fassungs_hash([p], tmp_path) == vorher
    p.write_bytes((mit + "Fachänderung\n").encode())
    assert pr.fassungs_hash([p], tmp_path) != vorher


@pytest.mark.parametrize("lauf_feld", [
    "Lauf 1, `e8ae972f4787`, 2026-11-08",
    "Graph 20261110T200408-753a92c2",
    "08a5b72c5052",
    "`3717de63c58f`",
    "`kontra.py treue` gegen Hauptplan BAUPLAN.md",
])
def test_nachgetragene_bestands_pruefformen_aendern_hash_nicht(tmp_path, lauf_feld):
    p = tmp_path / "B.md"
    text = "# Plan\n"
    p.write_text(text, encoding="utf-8")
    vorher = pr.fassungs_hash([p], tmp_path)
    p.write_text(text + f"| Kontra | {lauf_feld} | a · b | GO | log |\n", encoding="utf-8")
    assert pr.fassungs_hash([p], tmp_path) == vorher
    p.write_text(text + "| Kontra | gegen X |\n", encoding="utf-8")
    assert pr.fassungs_hash([p], tmp_path) != vorher


@pytest.mark.parametrize("worktree", [False, True])
@pytest.mark.parametrize("absolut", [False, True])
def test_git_orte_ohne_subprozess(tmp_path, monkeypatch, worktree, absolut):
    repo = tmp_path / "repo"
    repo.mkdir()
    if worktree:
        common = tmp_path / "common"
        gitdir = common / "worktrees" / "probe"
        gitdir.mkdir(parents=True)
        (repo / ".git").write_text(
            "gitdir: " + (gitdir.as_posix() if absolut else "../common/worktrees/probe") + "\n",
            encoding="utf-8")
        (gitdir / "commondir").write_text(
            common.as_posix() if absolut else "../..\n", encoding="utf-8")
    else:
        common = repo / ".git"
        common.mkdir()
    unterordner = repo / "scripts"
    unterordner.mkdir()
    monkeypatch.chdir(unterordner)

    def kein_subprozess(*a, **k):
        pytest.fail("git_orte darf keinen Subprozess starten")

    monkeypatch.setattr(subprocess, "run", kein_subprozess)
    assert pr.git_orte() == (repo, common / "ks_pruef_runden")


def test_git_orte_ohne_repo_meldet_buch_ausfall(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError, match="Kein .git-Verzeichnis"):
        pr.git_orte()


@pytest.mark.parametrize("art", ["Plan-Gegencheck", "Kontra", "Treue", "Audit", "Kontra (Verlauf)"])
def test_nur_echte_fuenfzellige_pruefzeilen_ausgenommen(tmp_path, art):
    p = tmp_path / "B.md"
    fachtext = "# Plan\n| Kontra | gegen X |\n"
    p.write_text(fachtext, encoding="utf-8")
    vorher = pr.fassungs_hash([p], tmp_path)
    zeile = f"| {art} | 20261111T024129-b7febe02 | a · b | NO-GO · GO | _runtime/x.log |\n"
    p.write_text(fachtext + zeile, encoding="utf-8")
    assert pr.fassungs_hash([p], tmp_path) == vorher
    p.write_text(fachtext.replace("gegen X", "gegen Y") + zeile, encoding="utf-8")
    assert pr.fassungs_hash([p], tmp_path) != vorher
    for keine_pruefzeile in (
        f"| {art} | gegen X | a | b | c |\n",
        f"| {art} | 20261111T024129 | a | b |\n",
        f"| {art} | 20261111T024129 | a | b | c | extra |\n",
    ):
        p.write_text(fachtext + keine_pruefzeile, encoding="utf-8")
        assert pr.fassungs_hash([p], tmp_path) != vorher


@pytest.mark.parametrize("mit_konzept", [True, False])
def test_treue_ursprungspapiere_aendern_fassung_nicht_kette(tmp_path, monkeypatch, mit_konzept):
    import gegencheck as gc
    import kontra
    import pruef_runden as buch_modul
    import test_kontra as tk

    monkeypatch.chdir(tmp_path)  # Auch der bestehende Ketten-Platzhalter keins liegt im Wegwerf-Ort.
    haupt = tmp_path / "bauplaene" / "BAUPLAN_HAUPT.md"
    haupt.parent.mkdir()
    haupttext = tk._TREUE_HAUPTPLAN_VOLL.replace(
        "## Ziel-Karte\n\n", "## Ziel-Karte\n\n**Von Hans abgenommen am 2026-11-10**\n\n")
    haupttext = haupttext.replace("| **Versuchsobjekt** | keins |", "| **Versuchsobjekt** | SYS-PROBE-01 |")
    haupt.write_text(haupttext, encoding="utf-8")
    konzept, welle = tk._treue_docs(tmp_path, vo_konzept="SYS-PROBE-01", plan_text=(
        "# BAUPLAN — Welle\n\n**Stand:** 2026-11-10 · **Hauptplan:** [H](BAUPLAN_HAUPT.md)\n\n"
        + tk._TREUE_KURZ + "## Ziel-Karte\n\nVerweis auf den Hauptplan.\n"))
    vo = tmp_path / "KONZEPT_PROBE.md"
    vo.write_text("# KONZEPT — Probe\n\nZusagen des Versuchsobjekts.\n", encoding="utf-8")
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    ort = tmp_path / "buch"
    monkeypatch.setattr(buch_modul, "git_orte", lambda: (tmp_path, ort))

    def vor_modellwahl_stoppen(*a):
        raise ValueError("Test-Ende vor Modellwahl")

    monkeypatch.setattr(gc, "_pruefkarte", vor_modellwahl_stoppen)
    vorher = None
    for geaendert in (None, haupt, vo, konzept if mit_konzept else welle):
        if geaendert is not None:
            geaendert.write_text(geaendert.read_text(encoding="utf-8") + "\nFachänderung.\n", encoding="utf-8")
        with monkeypatch.context() as prozessgrenze:
            code, cmds, _report, err, _prompt = tk._treue_lauf(
                prozessgrenze, tmp_path, [konzept if mit_konzept else "keins", welle], vo_override=str(vo))
        assert code == 0 and len(cmds) == 1, err
        cmd = cmds[0]
        auftrag = tmp_path / "auftrag.md"
        auftrag.write_text(_prompt, encoding="utf-8")
        cmd[cmd.index("--prompt-file") + 1] = str(auftrag)
        papiere = {Path(cmd[i + 1]) for i, arg in enumerate(cmd) if arg == "--fassungs-papier"}
        assert papiere == {welle, haupt, vo} | ({konzept} if mit_konzept else set())
        # Grundlage-Kopie ist nach Treue beseitigt: für den Eintritt ins Tor
        # genügen zwei vorhandene Leseträger; der Hash MUSS die Ursprünge nutzen.
        for i, arg in enumerate(cmd):
            if arg == "--papier-datei" and not Path(cmd[i + 1]).exists():
                cmd[i + 1] = str(vo)
        assert gc.main(cmd[2:] + ["--set-id", "495", "--welle-id", "test"]) == gc.EX_RUN_ERROR
        eintraege = [json.loads(p.read_text(encoding="utf-8")) for p in ort.glob("*.json")]
        assert len({json.dumps(e["kette"], sort_keys=True) for e in eintraege}) == 1
        hashes = {e["hash"] for e in eintraege}
        assert len(hashes) == len(eintraege)
        if vorher is not None:
            assert hashes > vorher
        vorher = hashes


def test_kettenschluessel_normalisiert_pfade_und_menge(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert pr.kette_bilden("treue", ["./B.md", tmp_path / "K.md", "B.md"], tmp_path) == TREUE


def test_buch_start_ende_eine_datei_und_wieder_einlesen(tmp_path):
    p = tmp_path / "B.md"
    p.write_text("# Plan\n", encoding="utf-8")
    ort = tmp_path / "buch"
    zeiten = iter(["001-start", "001-ende"])
    b = pr.Buch("plan", [p], p, "lauf-1", "Hans: Go", orte=(tmp_path, ort),
                uhr=lambda: next(zeiten))
    assert b.erlaubt() and b.runde == "1"
    b.schreiben()
    assert json.loads(b.pfad.read_text(encoding="utf-8"))["ende"] == ""
    b.beenden(1, [{"adapter_exit": 0, "returncode": 0, "verdict": "NO-GO", "model": "a"},
                  {"adapter_exit": 1, "returncode": 1, "verdict": "GO", "model": "b"}])
    assert list(ort.iterdir()) == [b.pfad]
    gelesen = pr.Buch("plan", [p], p, "lauf-2", "", orte=(tmp_path, ort), uhr=lambda: "002")
    assert gelesen.zustand["hashes"] == {b.hash}
    assert gelesen.runde == "1"
    assert b.eintrag["plaetze"] == [{"slot": "0", "model": "a"}]
    assert not b.eintrag["alle_go"]
    assert "lauf-1" in gelesen.sperrtext()


def test_alte_helper_snapshots_sind_keine_laeufe(tmp_path):
    p = tmp_path / "B.md"
    p.write_text("# Plan\n", encoding="utf-8")
    ort = tmp_path / "buch"
    ort.mkdir()
    (ort / "alt.prev.json").write_text("kein JSON", encoding="utf-8")
    b = pr.Buch("plan", [p], p, "neu", "", orte=(tmp_path, ort), uhr=lambda: "001")
    assert b.laeufe == []


def test_defektes_buch_meldet_fehler_an_aufrufer(tmp_path):
    p = tmp_path / "B.md"
    p.write_text("# Plan\n", encoding="utf-8")
    ort = tmp_path / "buch"
    ort.mkdir()
    (ort / "lauf.json").write_text("kein JSON", encoding="utf-8")
    with pytest.raises(ValueError):
        pr.Buch("plan", [p], p, "neu", "", orte=(tmp_path, ort))


@pytest.mark.parametrize("feld,wert", [
    ("hans_go", 5), ("plaetze", "x"), ("plaetze", [{"slot": [], "model": "test"}]),
    ("kette", []), ("kette", {"art": "plan", "papiere": [5]}),
    ("start", 5), ("ende", []), ("alle_go", 1), ("exit", False), ("hash", []),
])
def test_falscher_buch_feldtyp_ist_lauter_ausfall_lauf_geht_weiter(
        tmp_path, monkeypatch, capsys, feld, wert):
    import gegencheck as gc
    import pruef_runden as buch_modul

    p = tmp_path / "B.md"
    p.write_text("# Plan\n", encoding="utf-8")
    ort = tmp_path / "buch"
    monkeypatch.setattr(buch_modul, "git_orte", lambda: (tmp_path, ort))
    b = buch_modul.Buch("plan", [p], p, "alt", "", uhr=lambda: "001")
    eintrag = dict(b.eintrag, **{feld: wert})
    b.pfad.write_text(json.dumps(eintrag), encoding="utf-8")
    # Reale Lese-Stelle, nicht nur ein breiteres except im Konsumenten.
    with pytest.raises(ValueError, match="Buchdatei.*" + feld):
        buch_modul.Buch("plan", [p], p, "neu", "")
    monkeypatch.setattr(gc, "_docwacht_tor_sicher", lambda *a, **k: ("nicht_geprueft", []))
    fortgesetzt = []

    def vor_modellwahl_stoppen(*a):
        fortgesetzt.append(True)
        raise ValueError("Test-Ende nach Runden-Tor")

    monkeypatch.setattr(gc, "_pruefkarte", vor_modellwahl_stoppen)
    args = SimpleNamespace(native="claude", prompt_file=str(p), pruef_art="plan")
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    assert fortgesetzt == [True]
    err = capsys.readouterr().err
    assert "Zählung nicht möglich" in err and "Runde unbekannt" in err
    assert "Buchdatei" in err and feld in err
    assert list(ort.iterdir()) == [b.pfad]  # keine neue Datei mit scheinbar sicherem Zähler


def test_lesbares_schreibgeschuetztes_buch_sperrt_vierte_fassung_nie(tmp_path, monkeypatch, capsys):
    import gegencheck as gc
    import pruef_runden as buch_modul

    p = tmp_path / "B.md"
    ort = tmp_path / "buch"
    monkeypatch.setattr(buch_modul, "git_orte", lambda: (tmp_path, ort))
    for nr in range(1, 4):
        p.write_text("# Fassung %s\n" % nr, encoding="utf-8")
        b = buch_modul.Buch("plan", [p], p, "lauf-%s" % nr, "",
                           uhr=lambda nr=nr: "%03d" % nr)
        b.schreiben()
        b.beenden(2, [{"adapter_exit": 0, "returncode": 0,
                       "verdict": "NO-GO", "model": "test"}])
    p.write_text("# Neue Fassung\n", encoding="utf-8")
    assert len(buch_modul.Buch("plan", [p], p, "probe", "").zustand["hashes"]) == 3
    monkeypatch.setattr(gc, "_docwacht_tor_sicher", lambda *a, **k: ("nicht_geprueft", []))
    args = SimpleNamespace(native="claude", prompt_file=str(p), pruef_art="plan")
    # Gegenprobe (K1, #1981): diese vierte Fassung warnt bei gesundem Buch laut, sperrt aber nicht (Halt 5 nach Gewicht);
    # der Lauf geht bis zur Prüfer-Wahl weiter (dort gestoppt: kein Netz, kein Modell-Lauf).
    weiter = []

    def bis_pruefer_wahl(*a):
        weiter.append(True)
        raise ValueError("Test-Ende nach Runden-Tor")

    monkeypatch.setattr(gc, "_pruefkarte", bis_pruefer_wahl)
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    assert weiter == [True]
    assert "weitere Überarbeitungs-Runde" in capsys.readouterr().err
    vorher = {datei.name: datei.read_bytes() for datei in ort.iterdir()}  # nach der Gegenprobe (sie schreibt ihren Lauf)

    def schreibschutz(*a, **k):
        raise PermissionError("Buch-Ordner schreibgeschützt")

    # Dateisystem-Grenze statt chmod: auch unter Windows reproduzierbar.
    monkeypatch.setattr(buch_modul.tempfile, "TemporaryFile", schreibschutz)
    fortgesetzt = []

    def pruefer_wahl(*a):
        fortgesetzt.append(True)
        # Am Beginn der Prüfer-Wahl stoppen: kein Netz, kein Modell-Lauf.
        raise ValueError("Test-Ende nach Runden-Tor")

    monkeypatch.setattr(gc, "_pruefkarte", pruefer_wahl)
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    assert fortgesetzt == [True]
    err = capsys.readouterr().err
    assert "Zählung nicht möglich" in err and "Runde unbekannt" in err
    assert "Buch-Ordner schreibgeschützt" in err
    assert {datei.name: datei.read_bytes() for datei in ort.iterdir()} == vorher
