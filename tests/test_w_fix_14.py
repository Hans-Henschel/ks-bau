"""W-FIX-14 U01-U13: Klartext und Einordnungs-Befehl, nur Systemgrenzen ersetzt.

V5-Abweichung: Auftrag verlangt ausdruecklich serielle, gezielte Laeufe ohne -n.
Git-Grenze 30 s unveraendert aus den Beispiel-Tests; keine neue Wartezeit.
"""
import json
import subprocess
from types import SimpleNamespace

import audit_code_review as cr
import pytest
import test_w_fix_14_beispiele as ex
import ticket_sitzung as ts

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Audit-/Befehlswege und Git-Repos, nur Modell/gh ersetzt.",
    zustaendig="#6052",
)
audit_welt = ex.audit_welt
befehl = ex.befehl


@pytest.mark.parametrize("fund,stelle", [
    ({"summary": "ohne Datei", "line": 8}, "ohne Fundstelle"),
    ({"summary": "ohne Zeile", "file": "code.py"}, "code.py"),
    ({"summary": "null Zeile", "file": "code.py", "line": None}, "code.py"),
])
def test_fund_ohne_datei_oder_zeile(audit_welt, monkeypatch, capsys, fund, stelle):
    """U01: kein Abbruch/None bei fehlender Stelle; faengt nicht neue Feldnamen.

    Nachbar: Beispiel 1 hat immer Datei UND Zeile; nur hier fehlen sie.
    Plan Teil 1, Fall-Tabelle: „ohne Fundstelle“.
    """
    ex._review_mit(monkeypatch, json.dumps([fund]))
    report, err = ex._audit(audit_welt, capsys)
    assert report.get("code_review_funde") == [{
        "kennung": report["code_review"]["fund_ids"][0], "schweregrad": "nicht geliefert",
        "fundstelle": stelle, "zusammenfassung": fund["summary"]}]
    assert f" · {stelle} · {fund['summary']}" in err


def test_textfund_ganze_zusammenfassung(audit_welt, monkeypatch, capsys):
    """U02: Text-Fund bleibt vollstaendig; faengt nicht andere Fundformate.

    Nachbar test_externe_fundformate prueft Anzahl, nicht Bericht/Anzeige.
    Plan Teil 1, Fall-Tabelle: „ganzer Text als Zusammenfassung“.
    """
    text = "Erste Zeile\n\t" + "vollstaendig erhalten " * 100 + "ENDE"
    erwartet = " ".join(text.split())
    ex._review_mit(monkeypatch, "1. " + text)
    report, err = ex._audit(audit_welt, capsys)
    assert report.get("code_review_funde") == [{
        "kennung": report["code_review"]["fund_ids"][0], "schweregrad": "nicht geliefert",
        "fundstelle": "ohne Fundstelle", "zusammenfassung": erwartet}]
    assert " · ohne Fundstelle · " + erwartet + "\n" in err


@pytest.mark.parametrize("status", ["ausfall", "nicht anwendbar"])
def test_ausfall_und_nicht_anwendbar_zeilen(audit_welt, monkeypatch, capsys, status):
    """U03: Ausfall/Grund/Akte sichtbar; faengt nicht echten Modell-Ausfall.

    Nachbarn test_ausfall_mit_akte_nie_nullfund und
    test_papier_und_leer_ausdruecklich_nicht_anwendbar pruefen nicht gc-stderr.
    Plan Teil 1, Fall-Tabelle: „plus Aktenstatus, Liste leer“.
    """
    if status == "ausfall":
        def runner(repo, argv):
            if "add-ausfall" in argv:
                return SimpleNamespace(returncode=0, stdout="Akte: docs/befunde/probe.md", stderr="")
            raise OSError("Review-Prozess fehlt")
        monkeypatch.setattr(cr, "pruefen", lambda root, daten: ex.ECHT_PRUEFEN(
            root, daten, runner=runner))
    else:
        ex._git(audit_welt, "reset", "--hard", "origin/main")
    report, err = ex._audit(audit_welt, capsys)
    quelle = report["code_review"]
    assert quelle["status"] == status
    assert report.get("code_review_funde") == []
    if status == "ausfall":
        assert f"  [code-review] AUSFALL: {quelle['grund']} · {quelle['akte']}\n" in err
    else:
        assert "  [code-review] nicht angewendet: " + quelle["grund"] + "\n" in err
    assert "[code-review] keine Funde" not in err


@pytest.mark.parametrize("ort", ["text", "schweregrad"])
def test_geheimnis_muster_wird_zurueckgehalten(audit_welt, monkeypatch, capsys, ort):
    """U04: Wiederaufnahme scannt erneut; faengt nicht unbekannte Secret-Muster.

    Nachbar test_secret_in_vollausgabe_wird_vor_jeder_ablage_gesperrt prueft
    Erstablage, nicht nachtraeglich veraenderten Bericht beim Wiederlesen.
    Plan Teil 1, Geheimnisse: „über jeden Fund erneut“.
    """
    ex._review_mit(monkeypatch, json.dumps(ex.FUNDE))
    erst, _ = ex._audit(audit_welt, capsys)
    pfad = audit_welt / erst["code_review"]["bericht"]
    text = pfad.read_text(encoding="utf-8")
    muster = "ghp_" + "Z" * 36  # synthetisches Scanner-Muster, kein Zugangswert
    alt = "Erster Fund:" if ort == "text" else "Schweregrad: important"
    # Runde 2 verlangt syntaktisch gueltige Blockanfaenge. Den Schluessel
    # weiterhin im Schweregrad testen, ohne dessen Feldnamen zu entfernen;
    # Assertions und Secret-Pruefung bleiben unveraendert (keine V7-Abschwaechung).
    ersatz = muster if ort == "text" else "Schweregrad: " + muster
    pfad.write_text(text.replace(alt, ersatz, 1), encoding="utf-8")
    report, err = ex._audit(audit_welt, capsys, lauf=erst["audit_inventar"]["lauf"])
    assert report.get("code_review_funde"), "Wiederaufnahme muss Fundtexte liefern"
    assert report["code_review_funde"][0] == {
        "kennung": erst["code_review"]["fund_ids"][0], "schweregrad": "zurückgehalten",
        "fundstelle": "ohne Fundstelle", "zusammenfassung": "Text zurückgehalten (Secret-Muster)"}
    assert len(report["code_review_funde"]) == 3
    assert muster not in json.dumps(report, ensure_ascii=False) + err
    assert "Text zurückgehalten (Secret-Muster)" in err


@pytest.mark.parametrize("schritt", ["lesen", "kommentare", "setzen"])
def test_einordnung_api_fehler_exit_2(befehl, monkeypatch, capsys, schritt):
    """U05: gh-Fehler endet mit 2, nicht Traceback/Erfolg; faengt nicht Schreibrecht.

    Nachbar test_e9_api_ausfall_ist_keine_leere_sollmenge prueft nur den Leser.
    Plan E2 Schritt 4: „Sonst wird nichts gesetzt; Exit 2 mit allen Mängeln.“
    """
    befehl.antrag(eingeordnet=befehl.IDS)
    echt = ts._gh
    versucht = []

    def gh(*args, **kwargs):
        trifft = ((schritt == "lesen" and args[:2] == ("pr", "view"))
                  or (schritt == "kommentare" and any(a.endswith("/comments") for a in args))
                  or (schritt == "setzen" and any("/statuses/" in a for a in args)))
        if trifft:
            versucht.append(args)
            raise ts.GitHubAbfrageFehler("ABBRUCH: gh-Testfehler " + schritt, {})
        return echt(*args, **kwargs)

    monkeypatch.setattr(ts, "_gh", gh)
    # Nicht ueber ex.einordnung(): SystemExit soll hier selbst als Fehler auffallen.
    code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(befehl.ordner)])
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert code == 2
    assert versucht
    assert "ABBRUCH:" in text and "gh-Testfehler " + schritt in text
    assert "ks-einordnung gesetzt" not in text
    assert befehl.status_aufrufe() == []


@pytest.mark.parametrize("fehler", ["geschlossen", "fork", "zweig", "origin", "schmutzig", "fehlt"])
def test_einordnung_lehnt_antrag_und_ordner_ab(befehl, capsys, fehler):
    """U06: Vorbedingungen sperren Status; faengt nicht Kopf-Wechsel nach Lesen.

    Nachbar Beispiel 4 prueft nur HEAD-Rueckstand, keine dieser Bedingungen.
    Plan E2 Schritt 1: „Verlangt: offen, kein Fork, Zweig beginnt mit `ticket/<nr>-`.“
    """
    befehl.antrag(eingeordnet=befehl.IDS)
    welt = json.loads(befehl.welt.read_text(encoding="utf-8"))
    if fehler == "geschlossen":
        welt["pr"]["state"] = "CLOSED"
    elif fehler == "fork":
        welt["pr"]["isCrossRepository"] = True
    elif fehler == "zweig":
        welt["pr"]["headRefName"] = "ticket/999-fremd"
    elif fehler == "origin":
        ex._git(befehl.ordner, "remote", "set-url", "origin", "https://example.invalid/fremd/repo.git")
    elif fehler == "schmutzig":
        (befehl.ordner / "neu.py").write_text("x = 3\n", encoding="utf-8")
    befehl.welt.write_text(json.dumps(welt), encoding="utf-8")
    ordner = befehl.ordner / "fehlt" if fehler == "fehlt" else befehl.ordner
    code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(ordner)])
    ausgabe = capsys.readouterr()
    assert code == 2
    assert "ABBRUCH:" in ausgabe.out + ausgabe.err
    assert "ks-einordnung gesetzt" not in ausgabe.out + ausgabe.err
    assert befehl.status_aufrufe() == []


def test_einordnung_ohne_ks_system_ort(befehl, monkeypatch, capsys, tmp_path):
    """U07: origin statt System-Ort; faengt nicht andere Orts-Variablen.

    Nachbar Beispiel 3 prueft nicht aus fremdem CWD ohne KS_SYSTEM_ORT.
    Plan Aufruf aus kalter-stern: „Deshalb prüft Schritt 2 den `origin`.“
    """
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    fremd = tmp_path / "kalter-stern"
    ex._neues_repo(fremd)
    monkeypatch.chdir(fremd)
    befehl.antrag(eingeordnet=befehl.IDS)
    # Ohne --ordner explizit basis(args)/nr pruefen, ohne weiteren Git-Aufbau.
    ziel = befehl.ordner.parent / ex.NR
    befehl.ordner.rename(ziel)
    befehl.ordner = ziel
    code = ts.main(["einordnung", ex.NR, "--pr", "7", "--worktrees-dir", str(ziel.parent)])
    ausgabe = capsys.readouterr()
    assert code == 0, ausgabe.out + ausgabe.err
    assert f"einordnung: ks-einordnung gesetzt an {befehl.kopf[:12]} (Antrag #7)" in ausgabe.out
    befehl.assert_genau_ein_status()
    aufrufe = [json.loads(z) for z in befehl.log.read_text(encoding="utf-8").splitlines()]
    assert aufrufe[0] == ["pr", "view", "7", "--repo", ex.BAU_REPO, "--json",
                           "headRefOid,headRefName,body,state,isCrossRepository"]


def test_einordnung_papier_antrag_entfaellt_zeile(befehl, capsys):
    """U08: Papier ohne Audit braucht Grund; faengt nicht inhaltliche Guete.

    Nachbar test_entfaellt_nur_mit_grund_und_ohne_audit prueft Kommentarparser,
    nicht echten Markdown-Patch und Status-Befehlsweg.
    Plan E2 Folgen: „brauchen im Abschnitt die vorhandene Zeile `entfällt, weil <Grund>`."
    """
    ex._git(befehl.ordner, "reset", "--hard", "origin/main")
    (befehl.ordner / "notiz.md").write_text("Papier\n", encoding="utf-8")
    ex._git(befehl.ordner, "add", "notiz.md")
    ex._git(befehl.ordner, "commit", "-m", "nur Papier")
    befehl.kopf = ex._git(befehl.ordner, "rev-parse", "HEAD")
    for grund, erwartet in [("", 2), ("entfällt, weil ", 2), ("entfällt, weil nur Papier", 0)]:
        befehl.antrag(eingeordnet=[])
        welt = json.loads(befehl.welt.read_text(encoding="utf-8"))
        welt["kommentare"] = []
        welt["pr"]["body"] = "## Prüf-Funde\n" + grund + "\n"
        befehl.welt.write_text(json.dumps(welt), encoding="utf-8")
        code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(befehl.ordner)])
        ausgabe = capsys.readouterr()
        assert code == erwartet, ausgabe.out + ausgabe.err
        if erwartet == 2:
            assert befehl.status_aufrufe() == []
            assert "ks-einordnung gesetzt" not in ausgabe.out + ausgabe.err
    befehl.assert_genau_ein_status()


@pytest.mark.parametrize("feld", ["summary", "file", "severity", "zuweisung", "zeile"])
def test_geheimnis_erst_nach_dem_dekodieren_sichtbar(audit_welt, monkeypatch, capsys, feld):
    """U09: dekodierte und fertige Werte scannen; unbekannte Muster bleiben Grenze.

    Nachbar U04 prueft nur bereits im Rohblock sichtbare Muster.
    Plan Teil 1, Geheimnisse: „über jeden Fund erneut“.
    """
    ex._review_mit(monkeypatch, json.dumps(ex.FUNDE))
    erst, _ = ex._audit(audit_welt, capsys)
    quelle = erst["code_review"]
    fund = dict(ex.FUNDE[0])
    muster = "ghp_" + "Z" * 36
    if feld == "zuweisung":
        muster = 'token = "' + "Ab7Cd9" * 6 + '"'
        fund["summary"] = muster
    elif feld == "zeile":
        # Erst das Zusammenziehen ueberbrueckt drei Leerzeilen; das
        # Zwei-Zeilen-Fenster des Scanners allein reicht hier nicht.
        muster = 'token = "' + "Ab7Cd9" * 6 + '"'
        fund["summary"] = 'token = "' + "Ab7Cd9" * 3 + "\n\n\n" + "Ab7Cd9" * 3 + '"'
    else:
        fund[feld] = "\n" + muster
    block = "Schweregrad: important\n" + json.dumps(fund)
    assert not cr.secret_scan.scan_text(block, immer_fenster=True)
    (audit_welt / quelle["bericht"]).write_text(
        "## " + quelle["fund_ids"][0] + "\n" + block + "\n", encoding="utf-8")
    report, err = ex._audit(audit_welt, capsys, lauf=erst["audit_inventar"]["lauf"])
    assert report["code_review_funde"][0] == {
        "kennung": quelle["fund_ids"][0], "schweregrad": "zurückgehalten",
        "fundstelle": "ohne Fundstelle", "zusammenfassung": "Text zurückgehalten (Secret-Muster)"}
    assert muster not in json.dumps(report, ensure_ascii=False) + err
    assert "Text zurückgehalten (Secret-Muster)" in err


@pytest.mark.parametrize("text", ['{kein JSON}\nvolle Aussage', '{"summary": 42}',
                                       '{"anderes": "Feld"}', '["Text"]'])
def test_textfund_mit_geschweifter_klammer(tmp_path, text):
    """U10: Text statt unlesbar; faengt nicht andere Fundformate.

    Nachbar U02 beginnt nicht mit einer Klammer. Plan Fall-Tabelle:
    „ganzer Text als Zusammenfassung“.
    """
    (tmp_path / "bericht.md").write_text(
        "## cr-1\nSchweregrad: important\n" + text + "\n", encoding="utf-8")
    assert cr.funde_aus_bericht(tmp_path, {"bericht": "bericht.md", "fund_ids": ["cr-1"]}) == [{
        "kennung": "cr-1", "schweregrad": "important", "fundstelle": "ohne Fundstelle",
        "zusammenfassung": " ".join(text.split())}]


def test_kennungs_ueberschrift_im_fundtext(tmp_path):
    """U11: kein Abschneiden/Ersetzen; nachgebaute Folgekennung samt Schweregrad bleibt Grenze.

    Nachbar U02 hat keine Kennungs-Ueberschriften. Plan SOLL 3:
    „Alle Funde, keine Kappung.“.
    """
    text = ("Anfang\n## cr-1\nSchweregrad: nit\ngleiche Kennung bleibt Text\n"
            "## cr-2\nkeine Schweregrad-Zeile\nENDE")
    (tmp_path / "bericht.md").write_text(
        "## cr-1\nSchweregrad: important\n" + text
        + "\n## cr-2\nSchweregrad: nit\nZweiter Fund\n"
        + "## Zugeordnete Rohantwort\nRohtext\n", encoding="utf-8")
    funde = cr.funde_aus_bericht(tmp_path, {"bericht": "bericht.md", "fund_ids": ["cr-1", "cr-2"]})
    assert funde == [
        {"kennung": "cr-1", "schweregrad": "important", "fundstelle": "ohne Fundstelle",
         "zusammenfassung": " ".join(text.split())},
        {"kennung": "cr-2", "schweregrad": "nit", "fundstelle": "ohne Fundstelle",
         "zusammenfassung": "Zweiter Fund"}]


@pytest.mark.parametrize("schwere", ["important\nmit Zusatz", "", None, 42])
def test_mehrzeiliger_schweregrad(audit_welt, monkeypatch, capsys, schwere):
    """U12: einzeilig, vollstaendig; faengt nicht neue Feldnamen.

    Nachbar Beispiel 1 hat nur einzeilige severity. Plan SOLL 3:
    „Zeilenumbrüche zu Leerzeichen“.
    """
    ex._review_mit(monkeypatch, json.dumps(ex.FUNDE))
    erst, _ = ex._audit(audit_welt, capsys)
    quelle = erst["code_review"]
    fund = dict(ex.FUNDE[0], severity=schwere)
    (audit_welt / quelle["bericht"]).write_text(
        "## " + quelle["fund_ids"][0] + "\nSchweregrad: fallback\n"
        + json.dumps(fund) + "\n", encoding="utf-8")
    report, err = ex._audit(audit_welt, capsys, lauf=erst["audit_inventar"]["lauf"])
    erwartet = "important mit Zusatz" if isinstance(schwere, str) and schwere else "fallback"
    assert report["code_review_funde"][0]["schweregrad"] == erwartet
    assert f" · {erwartet} · code.py:1 · Erster Fund: Wert falsch\n" in err


def test_einordnung_git_zeitueberschreitung_exit_2(befehl, monkeypatch, capsys):
    """U13: Timeout ohne Status mit Exit 2; faengt nicht echte Langsamkeit.

    Nachbar U05 ersetzt gh, nicht den Git-Prozess bei der Papier-Pruefung.
    Plan E2 Schritt 4: „Sonst wird nichts gesetzt; Exit 2 mit allen Mängeln.“
    """
    (befehl.ordner / "AGENTS.md").write_text("# Regel-Test\n", encoding="utf-8")
    ex._git(befehl.ordner, "add", "AGENTS.md")
    ex._git(befehl.ordner, "commit", "-m", "Regelpapier")
    befehl.kopf = ex._git(befehl.ordner, "rev-parse", "HEAD")
    befehl.antrag(eingeordnet=befehl.IDS)
    echt = ts.subprocess.run
    getroffen = []

    def run(argv, *args, **kwargs):
        if "cat-file" in argv and "--batch-check" in argv:
            getroffen.append(argv)
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return echt(argv, *args, **kwargs)

    monkeypatch.setattr(ts.subprocess, "run", run)
    code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(befehl.ordner)])
    ausgabe = capsys.readouterr()
    assert getroffen
    assert code == 2
    assert "ABBRUCH:" in ausgabe.err
    assert "ks-einordnung gesetzt" not in ausgabe.out + ausgabe.err
    assert befehl.status_aufrufe() == []
