"""Beispiel-Tests #3177 (W-LANDEN-TAFEL): `landen` liest die Halte-Tafel `beispiele`.

Echtes Git wie in test_ticket_sitzung_l5 (Bare-origin + Klon + Ticket-Ordner). Systemgrenze ist
`gh`: Tafel-Ticket, Ticket und Protokoll-Zeilen liefert der Fake aus test_schlank_w3_landen
(KS_GH_BIN), die Ticket-Kommentare des Landens faengt KommentarGh an der Naht `ts._gh`.
Die Nummer im Testnamen ist die Nummer des Beispiels im Bauauftrag.
"""
import json
import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest
from _gh_kommentar_seiten import rest_antwort  # #5423: vorhandene Roh-Seiten an neuer REST-Naht.

import test_schlank_w3_landen as _landen
import test_ticket_sitzung_fremd as _fremd
import test_ticket_sitzung_l5 as _l5

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import gate_vorflug as gv  # noqa: E402
import halte_tafel as ht  # noqa: E402
from start_hilfe import flags_verborgen  # noqa: E402

pytestmark = [
    pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Beispiel-Vergleich und Landung lesen echten Git-Verlauf (Basis, Zwischenfassungen) "
                             "und enden in pr_landen; nur gh ist ersetzt",
        zustaendig="Ticket #3177",
    ),
]

welt = _landen.welt          # Fixture-Weitergabe
git = _landen.git
gh_state = _landen.gh_state

PLAN, TESTDATEI = _l5.PLAN, _l5.TESTDATEI
HANS = _l5.HANS
NEU = "1. **Gegeben** ein neuer Block, **wenn** er landet, **dann** gilt die Sitzung.\n"
TEST_ALT = "def test_x():\n    assert 1 == 1\n"
ZEILE = "501"
TAFEL = "1894"


# --- Aufbau ---------------------------------------------------------------------------------------

def _block(ordner, abnahme, beispiele=NEU, testdatei=TESTDATEI, inhalt=TEST_ALT):
    """Plan-Text mit einem Block; `abnahme` ist die Abnahme-Zeile mit `%s` fuer die Pruefziffer.
    `testdatei=None`: Block ohne Test-Zeile."""
    entwurf = "# L5-Probe\n\n### Beispiele zur Abnahme\n\n" + beispiele
    if testdatei is not None:
        _l5.schreibe(ordner, testdatei, inhalt)
        ziffer_test, abw = gv._beispiel_test_datei_ziffer(testdatei, str(ordner))
        assert abw is None
        entwurf += "**Test:** %s · Prüfziffer %s\n" % (testdatei, ziffer_test)
    ziffer = gv.beispiel_bloecke(entwurf, str(ordner))[0]["abnahme_ziffer"]
    return entwurf + abnahme % ziffer + "\n", ziffer


def _sitzung(stellung="aus", zeile=ZEILE, vorlaeufig=False):
    return ("**Abnahme:** Sitzung 2026-11-30 · Halte-Tafel beispiele=%s · Zeile %s · Prüfziffer %%s%s"
            % (stellung, zeile, " · vorläufig" if vorlaeufig else ""))


HANS_FORM = "**Abnahme:** Hans 2026-11-30 · ja · Prüfziffer %s"


def _plan_schreiben(ordner, text, nachricht="Block ersetzt"):
    _l5.schreibe(ordner, PLAN, text)
    return _l5.commit(ordner, nachricht)


def _ersetzt(w, abnahme=None, **block):
    """Basis: Hans-Block auf origin/main; Ticket ersetzt ihn. Gibt (Ordner, neue Pruefziffer)."""
    _l5.main_vorbereiten(w, mit_plan=True)
    ordner = _l5.ticket_ohne_arbeit(w)
    text, ziffer = _block(ordner, abnahme or _sitzung(), **block)
    _plan_schreiben(ordner, text)
    return ordner, ziffer


def _protokoll(ziffer, kid=int(ZEILE), schluessel="beispiele", stellung="aus", stunde=1):
    return {"id": kid, "created_at": "2026-11-30T%02d:00:00Z" % stunde,
            "html_url": "https://github.com/o/r/issues/42#issuecomment-%d" % kid,
            "body": ("## Halt-Protokoll 2026-11-30 (ticket-42) — %s · %s\nFrage: Beispiele abnehmen?\n"
                     "Wahl: abnehmen\nGrund: Prüfziffer %s; geprüft\nRückholweg: Revert\n"
                     "Gegencheck: entfällt, weil kein Grund\nZustand: offen"
                     % (schluessel, stellung, ziffer))}


def _abhaken(urteil, zeile=ZEILE):
    return {"id": 900, "created_at": "2026-11-30T05:00:00Z",
            "html_url": "https://github.com/o/r/issues/42#issuecomment-900",
            "body": "## Halt-Abhaken 2026-11-30 (ticket-42) — Zeile %s · %s\nWortlaut: „ok“" % (zeile, urteil)}


def _gh_setzen(w, monkeypatch, kommentare, stellung="aus", tafel_kaputt=False, claude=True):
    """Tafel und Protokoll-Zeilen im gh-Fake; `claude` = CLAUDECODE in der Umgebung."""
    monkeypatch.delenv(ht.TAFEL_ENV, raising=False)
    if claude:
        monkeypatch.setenv("CLAUDECODE", "1")
        w["env"]["CLAUDECODE"] = "1"
    else:
        w["env"].pop("CLAUDECODE", None)
    s = gh_state(w) if w["state"].exists() else {"prs": [], "calls": [], "merges": []}
    journal = None if tafel_kaputt else [{"body": "Halte-Tafel: beispiele=%s" % stellung,
                                          "createdAt": "2026-11-01T00:00:00Z"}]
    s.setdefault("issues", {}).setdefault(TAFEL, {}).update(body="", comments=journal)
    s["ticket_kommentare"] = kommentare
    w["state"].write_text(json.dumps(s), encoding="utf-8")


def _landen_ts(w, monkeypatch, capsys, *extra):
    gh = _l5.KommentarGh()
    rc = _l5._landen_inproc(w, monkeypatch, gh, *extra)
    aus = capsys.readouterr()
    return rc, aus.out, aus.err, gh


def _kommentare(w, gh):
    """Geschriebene Ticket-Kommentare ohne die Lande-Telemetrie (Naht ts._gh und gh-Fake)."""
    naht = [a for a in gh.aufrufe if a[:2] == ("issue", "comment") and "LANDE-TELEMETRIE" not in a[4]]
    fake = [a for a in gh_state(w).get("calls", [])
            if a[:2] == ["issue", "comment"] and not any("LANDE-TELEMETRIE" in teil for teil in a)]
    return naht + fake


def _haelt(w, rc, out, err, gh):
    assert rc == 2, out + err
    assert "Block zurücknehmen oder Hans' neue Abnahme einholen" in out and "--beispiele-hans-go" in out
    assert "Beispiel-Vergleich nicht bestanden" in err
    assert "Sitzungs-Abnahme gilt" not in out
    assert _kommentare(w, gh) == [] and _l5.keine_antraege(w)


# --- Beispiele 1-2: Tafel an ----------------------------------------------------------------------

def test_beispiel1_tafel_an_bisheriger_text_kein_kommentar(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)], stellung="an")
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "Sitzungs-Weg griff nicht" not in out
    assert "oder bei Tafel `beispiele`=`aus`/`semi` eine Sitzungs-Abnahme mit Protokoll-Zeile eintragen" in err


def test_beispiel1_tafel_an_entfernter_block_ohne_zusatzzeile(welt, monkeypatch, capsys):
    ziffer = _l5.main_vorbereiten(welt, mit_plan=True)
    ordner = _l5.ticket_ohne_arbeit(welt)
    _l5._block_entfernen(ordner)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)], stellung="an")
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "Sitzungs-Weg griff nicht" not in out


def test_beispiel2_tafel_an_hans_go_schreibt_notice(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)], stellung="an")
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--beispiele-hans-go", HANS)
    assert rc == 0, out + err
    notiz = _kommentare(welt, gh)
    assert len(notiz) == 1 and notiz[0][4].startswith("BEISPIEL-VERGLEICH HANS-ABNAHME:") and HANS in notiz[0][4]


# --- Beispiele 3-4: Sitzungs-Weg ------------------------------------------------------------------

def test_beispiel3_aus_landet_ohne_kommentar(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    assert rc == 0, out + err
    assert "Sitzungs-Abnahme gilt: Tafel beispiele=aus, Zeile 501" in out
    assert "vorläufig, Abhaken offen" not in out
    assert _kommentare(welt, gh) == []
    assert gh_state(welt)["merges"] == [1]


def test_beispiel4_semi_vorlaeufig_und_pr_fuehrt_die_zeile(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt, _sitzung("semi", vorlaeufig=True))
    zeile = _protokoll(ziffer, stellung="semi")
    _gh_setzen(welt, monkeypatch, [zeile], stellung="semi")
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    assert rc == 0, out + err
    assert "Sitzungs-Abnahme gilt: Tafel beispiele=semi, Zeile 501" in out
    assert "vorläufig, Abhaken offen" in out
    assert _kommentare(welt, gh) == []
    body = gh_state(welt)["prs"][0]["body"]
    assert "Offene Halte-Zeilen: 1" in body and zeile["html_url"] in body


# --- Beispiele 5-9: der Weg greift nicht ----------------------------------------------------------

def test_beispiel5_zeile_fehlt_hans_weg_bleibt_offen(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt, _sitzung(zeile="999"))
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "Protokoll-Zeile 999 am Ticket nicht gefunden" in out
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--beispiele-hans-go", HANS)
    assert rc == 0, out + err


@pytest.mark.parametrize("abweichung,satz", [
    ({"schluessel": "h4"}, "Schluessel weicht ab (Zeile: h4, erwartet: beispiele)"),
    ({"stellung": "semi"}, "Stellung weicht ab (Zeile: semi, erwartet: aus)"),
])
def test_beispiel6_zeile_mit_anderem_schluessel_oder_stellung(welt, monkeypatch, capsys, abweichung, satz):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer, **abweichung)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert satz in out


def test_beispiel7_stellung_der_zeile_weicht_von_der_tafel_ab(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt, _sitzung("semi"))
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer, stellung="semi")], stellung="aus")
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "Stellung der Zeile weicht von der Tafel ab" in out


def test_beispiel8_hans_form_braucht_das_hans_wort(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt, HANS_FORM)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "Sitzungs-Weg griff nicht" in out and "traegt keine Sitzungs-Abnahme" in out


def test_beispiel9_nur_entfernter_block(welt, monkeypatch, capsys):
    ziffer = _l5.main_vorbereiten(welt, mit_plan=True)
    ordner = _l5.ticket_ohne_arbeit(welt)
    _l5._block_entfernen(ordner)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "keinen Nachfolger-Block" in out


# --- Audit Runde 3: Nachfolger sind nur Sitzungs-Bloecke ------------------------------------------

def _zweiter_block(w, abnahme, testdatei):
    """Ticket ersetzt den Hans-Block A; im selben Papier steht ein weiterer neuer Block mit `abnahme`.
    `testdatei` bestimmt, ob dieser Block die Test-Datei von A teilt. Gibt (Ordner, Text A', Pruefziffer A',
    Text des zweiten Blocks) zurueck."""
    _l5.main_vorbereiten(w, mit_plan=True)
    ordner = _l5.ticket_ohne_arbeit(w)
    nachfolger, ziffer = _block(ordner, _sitzung())
    zweiter, _ = _block(ordner, abnahme, beispiele="1. Zweiter Block\n", testdatei=testdatei)
    return ordner, nachfolger, ziffer, zweiter.replace("# L5-Probe\n\n", "")


def test_unabhaengiger_hans_block_sperrt_den_sitzungs_weg_nicht(welt, monkeypatch, capsys):
    ordner, nachfolger, ziffer, hans = _zweiter_block(welt, HANS_FORM, "pruef/anderer_check.py")
    _plan_schreiben(ordner, nachfolger + "\n" + hans)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    assert rc == 0, out + err
    assert "Sitzungs-Abnahme gilt: Tafel beispiele=aus, Zeile 501" in out
    assert _kommentare(welt, gh) == []


def test_nur_hans_nachfolger_braucht_das_hans_wort(welt, monkeypatch, capsys):
    ordner, _, ziffer, hans = _zweiter_block(welt, HANS_FORM, TESTDATEI)
    _plan_schreiben(ordner, "# L5-Probe\n\n" + hans)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "traegt keine Sitzungs-Abnahme" in out


# --- Beispiel 10: Zwischenfassungen ---------------------------------------------------------------

@pytest.mark.parametrize("dritte,gilt", [("sitzung", True), ("hans", False), ("kaputt", False)])
def test_beispiel10_zwei_zwischenfassungen_ein_nachfolger(welt, monkeypatch, capsys, dritte, gilt):
    _l5.main_vorbereiten(welt)
    ordner = _l5.ticket_ohne_arbeit(welt)
    for nr in (1, 2):
        text, _ = _block(ordner, HANS_FORM, beispiele="1. Fassung %d\n" % nr)
        _plan_schreiben(ordner, text, "Fassung %d" % nr)
    abnahme = {"sitzung": _sitzung(), "hans": HANS_FORM,
               "kaputt": "**Abnahme:** Sitzung ohne Zeile · Prüfziffer %s"}[dritte]
    text, ziffer = _block(ordner, abnahme)
    _plan_schreiben(ordner, text, "Fassung 3")
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    _l5.kontra_vermerk(welt, text)     # #5625: neuer Bauplan braucht Kontra
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--nur-pruefen")
    assert out.count("· HEAD: Block mit Ziffer") == 2, out
    assert rc == (0 if gilt else 2), out + err
    assert ("Sitzungs-Abnahme gilt" in out) is gilt
    assert _kommentare(welt, gh) == []


# --- Beispiel 11: Tafel gilt nicht ----------------------------------------------------------------

@pytest.mark.parametrize("fall,grund", [
    ({"tafel_kaputt": True}, "Tafel nicht lesbar"),
    ({"claude": False}, "gilt nicht oder keine Ticket-Kennung"),
])
def test_beispiel11_unlesbar_oder_ohne_claudecode_gilt_an(welt, monkeypatch, capsys, fall, grund):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)], **fall)
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert grund in err and "Sitzungs-Weg griff nicht" not in out


# --- Beispiele 12-14 ------------------------------------------------------------------------------

def test_beispiel12_hans_wort_geht_vor(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--beispiele-hans-go", HANS)
    assert rc == 0, out + err
    assert "Sitzungs-Abnahme gilt" not in out
    notiz = _kommentare(welt, gh)
    assert len(notiz) == 1 and notiz[0][4].startswith("BEISPIEL-VERGLEICH HANS-ABNAHME:")


def test_beispiel13_nur_pruefen_gleiche_meldung_ohne_schreiben(welt, monkeypatch, capsys):
    ordner, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    kopf = git(ordner, "rev-parse", "HEAD").stdout
    konfig = git(ordner, "config", "--local", "--list").stdout
    vorher = len(gh_state(welt)["calls"])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--nur-pruefen")
    assert rc == 0, out + err
    assert "Sitzungs-Abnahme gilt: Tafel beispiele=aus, Zeile 501" in out
    assert gh.aufrufe == []
    neu = gh_state(welt)["calls"][vorher:]
    assert [a for a in neu if a[:2] in (["issue", "comment"], ["issue", "edit"], ["pr", "create"])] == []
    assert git(ordner, "rev-parse", "HEAD").stdout == kopf
    assert git(ordner, "config", "--local", "--list").stdout == konfig
    assert _l5.keine_antraege(welt)


def test_beispiel14_pruefung1_bleibt_hart(welt, monkeypatch, capsys):
    ordner, ziffer = _ersetzt(welt)
    _l5.schreibe(ordner, TESTDATEI, "def test_x():\n    assert 1 == 2\n")
    _l5.commit(ordner, "Test nach der Abnahme veraendert")
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    assert rc == 2, out + err
    assert "gerechnet" in out and "Sitzungs-Abnahme gilt" not in out
    assert "hebt Prüfung-1- und Testreferenzfehler nicht auf" in out
    assert _kommentare(welt, gh) == [] and _l5.keine_antraege(welt)


# --- Beispiel 15: Fremd-Weg -----------------------------------------------------------------------

@pytest.fixture
def fremd_welt(welt, tmp_path_factory):
    return _fremd._fremd_aufbauen(welt, tmp_path_factory)


def test_beispiel15_fremd_weg_sitzung_gilt_hans_go_bleibt_gesperrt(fremd_welt, monkeypatch):
    w = fremd_welt
    _fremd.fremd_ticket(w)
    stueck = w["stueck"]
    alt, _ = _block(stueck, HANS_FORM, beispiele="1. Alte Fassung\n")
    _plan_schreiben(stueck, alt, "Plan mit Hans-Abnahme")
    neu, ziffer = _block(stueck, _sitzung())
    _plan_schreiben(stueck, neu)
    _gh_setzen(w, monkeypatch, [_protokoll(ziffer)])
    keine = _l5.KommentarGh()      # Unterprozess: alle Kommentare laufen ueber den gh-Fake
    p = _fremd.lauf(w, "landen", "42", "--beispiele-hans-go", HANS)
    assert p.returncode == 2 and "--beispiele-hans-go gilt nicht im Fremd-Weg" in p.stderr, p.stdout + p.stderr
    assert len(_kommentare(w, keine)) == 0
    p = _fremd.lauf(w, "landen", "42")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "Sitzungs-Abnahme gilt: Tafel beispiele=aus, Zeile 501" in p.stdout
    assert len(_kommentare(w, keine)) == 0


# --- Beispiel 16: Graph ---------------------------------------------------------------------------

@pytest.mark.parametrize("gilt", [True, False])
def test_beispiel16_graph_reicht_tafel_gilt_an_landen(welt, monkeypatch, capsys, gilt):
    import graph_prototype_w_graph2 as gp

    ordner, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)], claude=False)
    for k in ("KS_GH_BIN", "KS_FAKE_GH_STATE", "KS_TAFEL_ROOT", "GIT_EDITOR"):
        monkeypatch.setenv(k, welt["env"][k])
    ts = _l5._modul()
    gh = _l5.KommentarGh()
    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setattr(ts, "_board_abgleich", lambda: None)
    befehle = []

    def run(cmd, *a, **kw):
        if len(cmd) > 2 and Path(str(cmd[1])).name == "ticket_sitzung.py":
            befehle.append(list(cmd))
            monkeypatch.chdir(kw["cwd"])
            return subprocess.CompletedProcess(cmd, ts.main(list(cmd[2:])))
        flags = kw.pop("creationflags", 0)
        return subprocess.run(cmd, *a, **kw, creationflags=flags_verborgen(flags))

    # Nur der Name `subprocess` im Graph-Modul wird ersetzt: das Kind-`landen` laeuft im Test-Prozess.
    ersatz = types.SimpleNamespace(**{n: wert for n, wert in vars(subprocess).items() if not n.startswith("__")})
    ersatz.run = run
    monkeypatch.setattr(gp, "subprocess", ersatz)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_abschluss_bereit", lambda state: True)
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda state: None)
    monkeypatch.setattr(gp, "_lauf_log_griff", lambda: None)
    state = {"welle_id": "ticket-42", "set_id": "ticket-42", "workspace_root": str(ordner)}
    if gilt:
        state["tafel_gilt"] = True
    erg = gp.abschluss_node(state)
    aus = capsys.readouterr()
    assert len(befehle) == 1 and ("--tafel-gilt" in befehle[0]) is gilt, befehle
    assert len(_kommentare(welt, gh)) == 0      # weder Sitzungs-Weg noch Halt schreibt eine Notice
    if gilt:
        assert erg["abschluss_ergebnis"] == "gelandet", aus.out + aus.err
        assert "Sitzungs-Abnahme gilt: Tafel beispiele=aus, Zeile 501" in aus.out
    else:
        assert erg["abschluss_exit"] == 2, aus.out + aus.err
        assert "gilt nicht oder keine Ticket-Kennung" in aus.err and _l5.keine_antraege(welt)
        assert "Sitzungs-Weg griff nicht" not in aus.out


def test_beispiel16_graph_vorlage_nennt_die_pruefziffer_im_grund():
    import graph_prototype_w_graph2 as gp

    frage = gp._beispiel_halt_frage({"halte_beispiele": "aus", "beispiel_abnahme_ziffer": "abc123def456",
                                     "welle_id": "ticket-42", "set_id": "ticket-42"})
    assert "--grund 'Prüfziffer abc123def456; <Beleg>'" in frage["frage"]


# --- Beispiele 17-19 ------------------------------------------------------------------------------

@pytest.mark.parametrize("urteil,rc_soll", [("zurückgeholt", 2), ("abgehakt", 0)])
def test_beispiel17_zurueckgeholt_entwertet_abgehakt_nicht(welt, monkeypatch, capsys, urteil, rc_soll):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer), _abhaken(urteil)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--nur-pruefen")
    assert rc == rc_soll, out + err
    assert ("Protokoll-Zeile 501 ist zurückgeholt" in out) is (rc_soll == 2)
    assert _kommentare(welt, gh) == []


def test_beispiel18_fremde_testdatei_ist_kein_nachfolger(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt, testdatei="pruef/anderer_check.py")
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "keinen Nachfolger-Block" in out


def test_beispiel18_alt_block_ohne_testzeile_bleibt_beim_hans_wort(welt, monkeypatch, capsys):
    _l5.main_vorbereiten(welt)
    alt, _ = _block(welt["klon"], HANS_FORM, beispiele="1. Ohne Test\n", testdatei=None)
    _plan_schreiben(welt["klon"], alt, "Plan ohne Test-Zeile")
    git(welt["klon"], "push", "origin", "main")
    ordner = _l5.ticket_ohne_arbeit(welt)
    neu, ziffer = _block(ordner, _sitzung())
    _plan_schreiben(ordner, neu)
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "keinen Nachfolger-Block" in out


def test_beispiel19_grund_muss_die_pruefziffer_des_blocks_nennen(welt, monkeypatch, capsys):
    _, ziffer = _ersetzt(welt)
    _gh_setzen(welt, monkeypatch, [_protokoll("0123456789ab")])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys)
    _haelt(welt, rc, out, err, gh)
    assert "Protokoll-Zeile 501 nennt die Prüfziffer %s des Blocks nicht" % ziffer in out
    _gh_setzen(welt, monkeypatch, [_protokoll(ziffer)])
    rc, out, err, gh = _landen_ts(welt, monkeypatch, capsys, "--nur-pruefen")
    assert rc == 0, out + err


# --- Grenzfaelle der reinen Funktionen ------------------------------------------------------------

def _seiten(monkeypatch, antwort):
    aufrufe = []

    def gh(args, zeit, eingabe=None):
        aufrufe.append(args)
        roh, grund = antwort
        if roh is None:
            return antwort
        try:
            return json.dumps(rest_antwort(args, json.loads(roh), kommentar_api=True)), grund  # #5423
        except ValueError:
            return antwort

    monkeypatch.setattr(ht, "_gh", gh)
    return aufrufe


def _pruefen(ziffer="abc123def456"):
    return ht.protokoll_zeile_pruefen("42", ZEILE, "beispiele", "aus", ziffer)


def test_zeile_auf_zweiter_seite_wird_gefunden_nur_lesend(monkeypatch):
    erste = dict(_protokoll("x", kid=1), body="Notiz")
    # #5423: eine echte REST-Seite hat 100 Eintraege, erst danach beginnt Seite 2.
    fuellung = [dict(erste, id=i) for i in range(1, 101)]
    aufrufe = _seiten(monkeypatch, (json.dumps([fuellung, [_protokoll("abc123def456")]]), None))
    assert _pruefen() == (True, None)
    # #5423: statt --paginate drei explizite REST-Aufrufe, keine Wiederholung.
    assert len(aufrufe) == 3 and all(a[0] == "api" for a in aufrufe)
    assert {a[1].split("/issues/")[1] for a in aufrufe} == {
        "42", "42/comments?per_page=100&page=1", "42/comments?per_page=100&page=2"}


@pytest.mark.parametrize("antwort,wort", [
    ((None, "Netz weg"), "Netz weg"),
    (("kein json", None), "nicht lesbar"),
    ((json.dumps([[dict(_protokoll("abc123def456"), body="nur Text")]]), None), "keine Halt-Protokoll-Zeile"),
    ((json.dumps([[_protokoll("abc123def456x")]]), None), "nennt die Prüfziffer"),
])
def test_zeile_nicht_belegbar_ist_nie_gruen(monkeypatch, antwort, wort):
    aufrufe = _seiten(monkeypatch, antwort)
    ok, grund = _pruefen()
    assert ok is False and wort in grund
    assert len(aufrufe) == 1


def test_rand_stellungen_lesbar_mit_herkunft(monkeypatch):
    monkeypatch.setattr(ht, "stellung", lambda nr, s: ("semi", "Ticket", []))
    herkunft = {}
    assert ht.rand_stellungen("42", ("beispiele",), True, herkunft) == {"beispiele": "semi"}
    assert herkunft == {"beispiele": "Ticket"}


def _wirft(nr, schluessel):
    raise OSError("kaputt")


@pytest.mark.parametrize("leser", [
    lambda nr, s: ("vielleicht" if s == "beispiele" else "aus", "Ticket", []),
    lambda nr, s: ("aus", "Ticket", ["Hinweis"] if s == "beispiele" else []),
    _wirft,
])
def test_rand_stellungen_fehler_setzt_alle_angefragten_an(monkeypatch, capsys, leser):
    monkeypatch.setattr(ht, "stellung", leser)
    assert ht.rand_stellungen("42", ("h4", "beispiele"), True) == {"h4": "an", "beispiele": "an"}
    assert "[HALTE-TAFEL] alle an" in capsys.readouterr().err


def test_rand_stellungen_leere_nummer_liest_die_tafel(monkeypatch, capsys):
    gelesen = []

    def leser(nr, schluessel):
        gelesen.append((nr, schluessel))
        return "aus", "Tafel", []

    monkeypatch.setattr(ht, "stellung", leser)
    assert ht.rand_stellungen("", ("beispiele",), True) == {"beispiele": "aus"}
    assert gelesen == [("", "beispiele")]
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("nr,gilt", [("42", False), (None, True)])
def test_rand_stellungen_ohne_geltung_oder_nummer_liest_nicht(monkeypatch, capsys, nr, gilt):
    monkeypatch.setattr(ht, "stellung", _wirft)
    assert ht.rand_stellungen(nr, ("beispiele",), gilt) == {"beispiele": "an"}
    assert "gilt nicht oder keine Ticket-Kennung" in capsys.readouterr().err
    assert "CLAUDECODE" not in os.environ
