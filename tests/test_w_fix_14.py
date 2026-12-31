"""W-FIX-14 U01-U23: Klartext und Einordnungs-Befehl, nur Systemgrenzen ersetzt.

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


@pytest.mark.parametrize("prompt", [None, 42])
def test_rezept_ohne_text_ist_ausfall(audit_welt, prompt):
    """U22: falscher Rezepttyp wird Ausfall mit Akte, nicht andere Ereignisse.

    Nachbar test_fehlende_kaputte_fremde_mitschrift_ist_ausfall prueft die
    Mitschrift, nicht prompt null/Zahl im echten pruefen()-Weg.
    Plan Teil 1, Fall-Tabelle: „plus Aktenstatus, Liste leer“.
    Betroffen: letzte_fundantwort(), dieser Test; Parser/Writer/_ausfall echt.
    Sonstige Aenderungen leer, keine neue Zeitgrenze.
    """
    stream = [json.dumps({"type": "system", "subtype": "task_started",
                         "description": "/code-review", "prompt": prompt}),
              json.dumps({"type": "assistant", "parent_tool_use_id": "forked-command-code-review",
                          "session_id": "s", "agent_id": "a",
                          "message": {"content": [{"type": "text", "text": "(none)"}]}})]
    res = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"meta": {
        "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))
    akten = []

    def runner(repo, argv):
        if "add-ausfall" in argv:
            akten.append(argv)
            return SimpleNamespace(returncode=0, stdout="Akte: Test", stderr="")
        return res

    daten = cr.kontext(audit_welt, ex.NR, "rezept-typ", ["plan.md"])
    quelle = ex.ECHT_PRUEFEN(audit_welt, daten, runner=runner)
    assert quelle["status"] == "ausfall"
    assert "prompt" in quelle["grund"] and "Text" in quelle["grund"]
    assert quelle["akte"] == "Akte: Test" and len(akten) == 1
    assert cr.funde_aus_bericht(audit_welt, quelle) == []
    assert "Status: Ausfall" in (audit_welt / quelle["bericht"]).read_text(encoding="utf-8")


@pytest.mark.parametrize("adapter_ausfall", [False, True])
@pytest.mark.parametrize("ort", ["stdout", "stream"])
def test_rohbeleg_ohne_verdecktes_geheimnis(audit_welt, adapter_ausfall, ort):
    """U23: dekodierte Rohwerte sperren nur Rohdatei; nicht unbekannte Muster.

    Nachbar U09 sperrt die Durchsicht bei Geheimnissen in der Endantwort;
    hier bleibt eine harmlose Endantwort erfolgreich, auch wenn ein fruehes
    Ereignis oder ein Metadatum ein JSON-escaptes Muster enthaelt.
    Plan Teil 1, Geheimnisse: „über jeden Fund erneut“.
    Betroffen: pruefen(), dieses Blatt; Writer/Scan echt, nur Adapter ersetzt.
    Keine neue Zeitgrenze und keine Aenderung an Status-/Fundvertraegen.
    """
    muster = "ghp_" + "Z" * 36
    stream = [json.dumps({"type": "assistant", "parent_tool_use_id": "forked-command-code-review",
                          "session_id": "s", "agent_id": "a",
                          "message": {"content": [{"type": "text", "text": json.dumps(ex.FUNDE)}]}})]
    meta = {"returncode": int(adapter_ausfall),
            "run_status": "error" if adapter_ausfall else "ok", "code_review_stream": stream}
    if ort == "stdout":
        meta["diagnose"] = {"werte": [7, None, {"frueh": "\n" + muster}]}
    else:
        stream.insert(0, json.dumps({"type": "system", "diagnose": {
            "werte": [7, None, {"frueh": "\n" + muster}]}}))
    res = SimpleNamespace(returncode=0, stderr="Diagnose ohne Muster", stdout=json.dumps({"meta": meta}))
    assert not cr.secret_scan.scan_text(res.stdout, immer_fenster=True)
    akten = []

    def runner(repo, argv):
        if "add-ausfall" in argv:
            akten.append(argv)
            assert muster not in " ".join(argv)
            return SimpleNamespace(returncode=0, stdout="Akte: Test", stderr="")
        return res

    daten = cr.kontext(audit_welt, ex.NR, "roh-dekodiert", ["plan.md"])
    quelle = ex.ECHT_PRUEFEN(audit_welt, daten, runner=runner)
    assert quelle["status"] == ("ausfall" if adapter_ausfall else "erfolgreich")
    assert len(akten) == int(adapter_ausfall)
    bericht = (audit_welt / quelle["bericht"]).read_text(encoding="utf-8")
    funde = cr.funde_aus_bericht(audit_welt, quelle)
    if adapter_ausfall:
        assert "Adapter-/Prozessausfall" in quelle["grund"]
        assert "gesperrte Ausgabe" not in quelle["grund"]
        assert funde == []
    else:
        assert [f["zusammenfassung"] for f in funde] == [z for _, _, z in ex.ERWARTET]
        assert "Status: erfolgreich" in bericht
    roh = audit_welt / "_runtime" / "audit" / ex.NR / daten["lauf"] / "code_review_roh.txt"
    assert "gesperrte Ausgabe" in roh.read_text(encoding="utf-8")
    for datei in roh.parent.rglob("*"):
        if datei.is_file():
            inhalt = datei.read_text(encoding="utf-8")
            assert muster not in inhalt
            assert res.stdout not in inhalt
    assert list(roh.parent.glob("code_review_roh*")) == [roh]

    # Harmloser Umschlag: ganze Rohausgabe erhalten; Nachbarwerte nie verbinden.
    meta.pop("diagnose", None)
    if ort == "stream":
        stream.pop(0)
    meta["nachbarn"] = ['token = "', "Ab7Cd9" * 6 + '"']
    res.stdout = json.dumps({"meta": meta})
    assert not cr.secret_scan.scan_text(res.stdout, immer_fenster=True)
    daten = cr.kontext(audit_welt, ex.NR, "roh-harmlos", ["plan.md"])
    kontrolle = ex.ECHT_PRUEFEN(audit_welt, daten, runner=runner)
    assert kontrolle["status"] == quelle["status"]
    roh = roh.parent.parent / daten["lauf"] / roh.name
    assert roh.read_text(encoding="utf-8") == res.stdout + "\nSTDERR:\n" + res.stderr


@pytest.mark.parametrize("form", ["liste", "nummeriert"])
@pytest.mark.parametrize("zeichen,erwartet", [
    ("\ud83d", r"\ud83d"), ("\ude00", r"\ude00"),
    ("\ud83d\ude00", "\U0001f600"), ("\U0001f600", "\U0001f600"),
])
def test_einzelnes_surrogat_bricht_audit_nicht_ab(
        audit_welt, monkeypatch, capsys, form, zeichen, erwartet):
    """U21: Listen-Bericht und nummerierte Ausgabe bleiben UTF-8-schreibbar.

    Nachbar U02 prueft vollstaendigen Text, aber keine einzelnen Surrogate;
    U12 nur Weissraum. Faengt nicht andere nicht druckbare Zeichen.
    Plan Teil 1, Fall-Tabelle: „ganzer Text als Zusammenfassung“.
    Betroffen: pruefen()/funde_aus_bericht(), dieses Blatt; Abhaengigkeiten:
    Writer -> abschliessen -> cmd_check echt, Review-Prozess Attrappe.
    Weitere Code-Aenderungen leer, keine neue Zeitgrenze.
    """
    fund = {"summary": "Text " + zeichen, "file": "datei" + zeichen,
            "severity": "Grad " + zeichen}
    antwort = json.dumps([fund]) if form == "liste" else "1. " + json.dumps(fund)
    stream = [json.dumps({"type": "system", "subtype": "task_started", "description": "/code-review",
                         "prompt": "Rezept " + (zeichen if form == "liste" else "normal")}),
              json.dumps({"type": "assistant", "parent_tool_use_id": "forked-command-code-review",
                          "session_id": "s", "agent_id": "a",
                          "message": {"content": [{"type": "text", "text": antwort}]}})]
    res = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"meta": {
        "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))
    monkeypatch.setattr(cr, "pruefen", lambda root, daten: ex.ECHT_PRUEFEN(
        root, daten, runner=lambda *a: res))
    report, err = ex._audit(audit_welt, capsys)
    assert report["code_review"]["status"] == "erfolgreich"
    assert report["code_review_funde"] == [{
        "kennung": report["code_review"]["fund_ids"][0],
        "schweregrad": "Grad " + erwartet if form == "liste" else "nicht geliefert",
        "fundstelle": "datei" + erwartet, "zusammenfassung": "Text " + erwartet}]
    assert "Text " + erwartet in err
    err.encode("utf-8", "strict")  # die echte Ausgabe darf keinen Surrogat weiterreichen
    bericht = (audit_welt / report["code_review"]["bericht"]).read_text(encoding="utf-8")
    assert "Rezept " + (erwartet if form == "liste" else "normal") in bericht
    wieder, err = ex._audit(audit_welt, capsys, lauf=report["audit_inventar"]["lauf"])
    assert wieder["code_review_funde"] == report["code_review_funde"]
    err.encode("utf-8", "strict")


def test_kein_fehlalarm_ueber_fundgrenzen(audit_welt, monkeypatch, capsys):
    """U19: Nachbarn bilden kein Secret; nicht Fehlalarme innerhalb eines Funds.

    Nachbar U09 sperrt einen echten Treffer in EINEM Fund; hier sind beide
    einzeln harmlos. Plan Teil 1, Geheimnisse: „über jeden Fund erneut“.
    Betroffen: pruefen(), dieser Test; Writer/Scanner/Parser als Abhaengigkeiten.
    Weitere Dateien leer, keine neue Zeitgrenze.
    """
    texte = ['token = "', 'Ab7Cd9' * 6 + '"']
    assert all(not cr.secret_scan.scan_text(t, immer_fenster=True) for t in texte)
    assert cr.secret_scan.scan_text(" ".join(texte), immer_fenster=True)
    ex._review_mit(monkeypatch, json.dumps([
        {"summary": texte[0]}, {"severity": "Ab7Cd9" * 6, "summary": texte[1]}]))
    report, err = ex._audit(audit_welt, capsys)
    assert report["code_review"]["status"] == "erfolgreich", report["code_review"]
    assert [f["zusammenfassung"] for f in report["code_review_funde"]] == texte
    assert "AUSFALL" not in err


def test_schreibfehler_rohbeleg_ist_ausfall(audit_welt, monkeypatch):
    """U20: OSError am Rohbeleg wird Ausfall; nicht volle Platte beim Bericht.

    Nachbar test_ausfall_mit_akte_nie_nullfund wirft im Review-Prozess, nicht
    im Writer. Plan Teil 1, Fall-Tabelle: „plus Aktenstatus, Liste leer“.
    Betroffen: pruefen(), dieser Test; echter Writer ausser OS-Fehler am Rohbeleg.
    Weitere Dateien leer, keine neue Zeitgrenze.
    """
    schreiben = cr.atomic_write_text
    muster = "ghp_" + "Z" * 36
    versuche = []

    def writer(pfad, text, **kwargs):
        if pfad.name == "code_review_roh.txt":
            versuche.append(pfad)
            raise OSError("Schreibfehler\n" + muster)
        return schreiben(pfad, text, **kwargs)

    monkeypatch.setattr(cr, "atomic_write_text", writer)
    akten = []

    def runner(repo, argv):
        if "add-ausfall" in argv:
            akten.append(argv)
            assert muster not in " ".join(argv)
            return SimpleNamespace(returncode=0, stdout="Akte: Test", stderr="")
        stream = [json.dumps({
            "type": "assistant", "parent_tool_use_id": "forked-command-code-review",
            "session_id": "s", "agent_id": "a",
            "message": {"content": [{"type": "text", "text": json.dumps(ex.FUNDE)}]}})]
        return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"meta": {
            "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))

    daten = cr.kontext(audit_welt, ex.NR, "roh-schreibfehler", ["plan.md"])
    quelle = ex.ECHT_PRUEFEN(audit_welt, daten, runner=runner)
    assert len(versuche) == 1
    assert quelle["status"] == "ausfall"
    assert "Code-Review-Ausfall" in quelle["grund"]
    assert quelle["akte"] and akten
    assert cr.funde_aus_bericht(audit_welt, quelle) == []
    bericht = (audit_welt / quelle["bericht"]).read_text(encoding="utf-8")
    assert "Status: Ausfall" in bericht
    assert muster not in bericht + json.dumps(quelle)
    assert not cr.secret_scan.scan_text(bericht, immer_fenster=True)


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
                return SimpleNamespace(returncode=0, stdout="Akte: Test", stderr="")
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
    # Echter Schreiber oben; danach nur die autoritative Datenzeile verfaelschen.
    prefix = "KS-REVIEW-FUNDE v1: "
    daten = json.loads(text.rsplit(prefix, 1)[1])
    daten[0]["text" if ort == "text" else "schweregrad"] = muster
    text = text[:text.rindex(prefix)] + prefix + json.dumps(daten, ensure_ascii=False) + "\n"
    pfad.write_text(text, encoding="utf-8")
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


@pytest.mark.parametrize("fehler", ["geschlossen", "fork", "zweig", "origin", "origin_besitzer",
                                   "origin_https_server", "origin_scp_server", "schmutzig", "fehlt"])
def test_einordnung_lehnt_antrag_und_ordner_ab(befehl, monkeypatch, capsys, fehler):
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
    elif fehler in ("origin", "origin_besitzer"):
        # Erreichbare Gegenstelle mit identischem main: ohne origin-Sperre
        # koennen Fetch UND Einordnungs-Pruefung erfolgreich durchlaufen.
        fern = (befehl.ordner.parent / "fremd" / "anderes.git" if fehler == "origin"
                else befehl.ordner.parent / "x-Hans-Henschel" / "ks-bau.git")
        fern.parent.mkdir(parents=True, exist_ok=True)
        ex._git(befehl.ordner, "clone", "--bare",
                str(befehl.ordner.parent / "Hans-Henschel" / "ks-bau.git"), str(fern))
        ex._git(befehl.ordner, "remote", "set-url", "origin", fern.as_posix())
    elif fehler in ("origin_https_server", "origin_scp_server"):
        origin = ("https://fremd.example/Hans-Henschel/ks-bau.git"
                  if fehler == "origin_https_server"
                  else "git@fremd.example:Hans-Henschel/ks-bau.git")
        ex._git(befehl.ordner, "remote", "set-url", "origin", origin)
        echt = ts.git

        def git(*args, **kwargs):
            # Netzgrenze: erreicht der fehlerhafte Code fetch, gelingt er.
            # Damit belegt nur die Herkunftssperre den Abbruch, kein Netzfehler.
            if args == ("fetch", "origin", "main"):
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            return echt(*args, **kwargs)

        monkeypatch.setattr(ts, "git", git)
    elif fehler == "schmutzig":
        (befehl.ordner / "neu.py").write_text("x = 3\n", encoding="utf-8")
    befehl.welt.write_text(json.dumps(welt), encoding="utf-8")
    ordner = befehl.ordner / "fehlt" if fehler == "fehlt" else befehl.ordner
    code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(ordner)])
    ausgabe = capsys.readouterr()
    assert code == 2
    assert "ABBRUCH:" in ausgabe.out + ausgabe.err
    if fehler.startswith("origin"):
        assert "origin des Ordners ist nicht Hans-Henschel/ks-bau" in ausgabe.err
    assert "ks-einordnung gesetzt" not in ausgabe.out + ausgabe.err
    assert befehl.status_aufrufe() == []


@pytest.mark.parametrize("schwere", ["nicht lesbar", "zurückgehalten"])
def test_schweregrad_gleich_fehler_marker(audit_welt, monkeypatch, capsys, schwere):
    """U17: gueltiger Schweregrad darf keinen Fundtext verlieren.

    Nachbar U12 prueft Zeilenumbrueche, nicht Kollisionen mit Fehler-Markern.
    Faengt nicht: andere Marker-Kollisionen. Plan Teil 1, SOLL 3:
    „Alle Funde, keine Kappung.“.
    Betroffen: dieses Testblatt, funde_aus_bericht in audit_code_review.py und
    cmd_einordnung in ticket_sitzung.py (origin-Grenze, U06).
    Abhaengigkeiten: pruefen -> abschliessen -> cmd_check; weitere Aenderungen leer.
    """
    fund = dict(ex.FUNDE[0], severity=schwere)
    ex._review_mit(monkeypatch, json.dumps([fund]))
    report, err = ex._audit(audit_welt, capsys)
    assert report["code_review_funde"] == [{
        "kennung": report["code_review"]["fund_ids"][0], "schweregrad": schwere,
        "fundstelle": "code.py:1", "zusammenfassung": "Erster Fund: Wert falsch"}]
    assert f" · {schwere} · code.py:1 · Erster Fund: Wert falsch\n" in err


@pytest.mark.parametrize("origin", [
    "https://github.com/Hans-Henschel/ks-bau.git",
    "https://konto@github.com/Hans-Henschel/ks-bau.git",
    "ssh://git@github.com/Hans-Henschel/ks-bau.git",
    "git@github.com:Hans-Henschel/ks-bau.git",
])
def test_origin_formen_von_github(befehl, monkeypatch, capsys, origin):
    """U18: erlaubte GitHub-Formen bleiben erreichbar, nur fetch ist Attrappe.

    Faengt nicht: andere Schreibweisen, echtes Netz. Nachbar U07 prueft nur
    einen lokalen origin, nicht die vier GitHub-Formen.
    Plan E2 Schritt 2: „`origin` ist `ks-bau`“.
    Runde 5: betroffen dieses Testblatt, cmd_einordnung in ticket_sitzung.py,
    pruefen in audit_code_review.py (Rohbeleg-Sperre, U09).
    Abhaengigkeiten: main -> cmd_einordnung -> _audit_funde_maengel (unveraendert),
    pruefen -> abschliessen -> cmd_check; weitere Aenderungen leer.
    """
    befehl.antrag(eingeordnet=befehl.IDS)
    ex._git(befehl.ordner, "remote", "set-url", "origin", origin)
    echt = ts.git
    geholt = []

    def git(*args, **kwargs):
        if args == ("fetch", "origin", "main"):
            geholt.append(args)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return echt(*args, **kwargs)

    monkeypatch.setattr(ts, "git", git)
    code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(befehl.ordner)])
    ausgabe = capsys.readouterr()
    assert code == 0, ausgabe.out + ausgabe.err
    assert geholt == [("fetch", "origin", "main")]
    assert "ks-einordnung gesetzt" in ausgabe.out
    befehl.assert_genau_ein_status()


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


@pytest.mark.parametrize("feld", ["summary", "file", "severity", "zuweisung", "zeile",
                                 "unlesbar", "rezept", "adapter", "fehlertext"])
def test_geheimnis_erst_nach_dem_dekodieren_sichtbar(audit_welt, monkeypatch, capsys, feld):
    """U09: kein Secret im Laufordner, auch nicht im Rohbeleg oder dessen .prev.

    Gefangener Fehler R6: spaetes Ueberschreiben hinterlaesst die rohe .prev;
    Parser-/Adapter-Ausfaelle koennen vor der dekodierten Sperre abbrechen.
    Nachbar U04 prueft Wiederlesen, test_json_escaptes_token_nicht_im_bericht
    nur den Bericht, nicht alle Dateien oder fruehe Ausfaelle. Unbekannte
    Secret-Muster bleiben Grenze. Plan Teil 1: „über jeden Fund erneut“.
    Betroffen: dieser Test und pruefen() in scripts/audit_code_review.py;
    Abhaengigkeiten: echter Writer, Parser, _mit_ursache(), _ausfall().
    Weitere Aenderungen leer; keine neuen Zeitgrenzen.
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
    # Der echte Schreibweg muss schon vor der ersten Berichtsablage sperren.
    # JSON-Escapes verstecken die Muster im Rohtext, nicht in den Ausgabewerten.
    antwort = "\n" + muster if feld == "unlesbar" else json.dumps([fund])
    if feld != "unlesbar":
        assert not cr.secret_scan.scan_text(antwort, immer_fenster=True)
    stream = [json.dumps({
        "type": "assistant", "parent_tool_use_id": "forked-command-code-review", "session_id": "s",
        "agent_id": "a", "message": {"content": [{"type": "text", "text": antwort}]}})]
    if feld == "rezept":
        stream.insert(0, json.dumps({"type": "system", "subtype": "task_started",
                                    "description": "/code-review", "prompt": "\n" + muster}))
    meta = {"returncode": 0, "run_status": "ok", "code_review_stream": stream}
    if feld == "adapter":
        meta.update(returncode=1, run_status="error", error="\n" + muster)
    res = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"meta": meta}))
    assert not cr.secret_scan.scan_text(res.stdout, immer_fenster=True)
    daten = cr.kontext(audit_welt, ex.NR, "secret-probe", ["plan.md"])
    roh = audit_welt / "_runtime" / "audit" / ex.NR / daten["lauf"] / "code_review_roh.txt"

    def runner(repo, argv):
        if "add-ausfall" in argv:
            # Die Akte muss bereits auf einen sicheren, vorhandenen Beleg zeigen.
            assert roh.exists()
            assert "gesperrte Ausgabe" in roh.read_text(encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="Akte: Test", stderr="")
        if feld == "fehlertext":
            raise ValueError("Adapterfehler\n" + muster)
        return res

    q = ex.ECHT_PRUEFEN(audit_welt, daten, runner=runner)
    assert q["status"] == "ausfall"
    assert "gesperrte Ausgabe" in q["grund"]
    assert roh.read_text(encoding="utf-8") == q["grund"]
    assert list(roh.parent.glob("code_review_roh*")) == [roh], "kein .prev-Rohbeleg"
    for datei in roh.parent.rglob("*"):
        if datei.is_file():
            inhalt = datei.read_text(encoding="utf-8")
            assert muster not in inhalt, datei.name
            assert res.stdout not in inhalt, datei.name
            assert not cr.secret_scan.scan_text(inhalt, immer_fenster=True), datei.name

    if feld in {"unlesbar", "rezept", "adapter", "fehlertext"}:
        # Gegenprobe: ein nicht gesperrter Format-Ausfall behaelt alles,
        # auch stderr, und der Rohbeleg steht bereits beim Akten-Aufruf.
        harmlos = SimpleNamespace(returncode=0, stdout=json.dumps({"meta": {
            "returncode": 0, "run_status": "ok", "code_review_stream": [json.dumps({
                "type": "assistant", "parent_tool_use_id": "forked-command-code-review",
                "session_id": "s", "agent_id": "a",
                "message": {"content": [{"type": "text", "text": "unbekannt"}]}})]}}),
            stderr="vollstaendige Diagnose")
        kontrolle = cr.kontext(audit_welt, ex.NR, "ohne-muster", ["plan.md"])
        roh_kontrolle = roh.parent.parent / kontrolle["lauf"] / roh.name

        def ohne_muster(repo, argv):
            if "add-ausfall" in argv:
                assert roh_kontrolle.read_text(encoding="utf-8") == (
                    harmlos.stdout + "\nSTDERR:\n" + harmlos.stderr)
                return SimpleNamespace(returncode=0, stdout="Akte: Test", stderr="")
            return harmlos

        normal = ex.ECHT_PRUEFEN(audit_welt, kontrolle, runner=ohne_muster)
        assert normal["status"] == "ausfall"
        assert "gesperrte Ausgabe" not in normal["grund"]
        assert roh_kontrolle.read_text(encoding="utf-8") == (
            harmlos.stdout + "\nSTDERR:\n" + harmlos.stderr)
        return

    # Wiederaufnahme: denselben Schutz nach Manipulation eines echt geschriebenen Berichts.
    pfad = audit_welt / quelle["bericht"]
    text = pfad.read_text(encoding="utf-8")
    prefix = "KS-REVIEW-FUNDE v1: "
    liste = json.loads(text.rsplit(prefix, 1)[1])
    liste[0]["text"] = json.dumps(fund)
    pfad.write_text(text[:text.rindex(prefix)] + prefix + json.dumps(liste) + "\n",
                    encoding="utf-8")
    report, err = ex._audit(audit_welt, capsys, lauf=erst["audit_inventar"]["lauf"])
    assert report["code_review_funde"][0] == {
        "kennung": quelle["fund_ids"][0], "schweregrad": "zurückgehalten",
        "fundstelle": "ohne Fundstelle", "zusammenfassung": "Text zurückgehalten (Secret-Muster)"}
    assert muster not in json.dumps(report, ensure_ascii=False) + err
    assert "Text zurückgehalten (Secret-Muster)" in err


@pytest.mark.parametrize("text", ['{kein JSON}\nvolle Aussage', '{"summary": 42}',
                                       '{"anderes": "Feld"}', '["Text"]'])
def test_textfund_mit_geschweifter_klammer(audit_welt, monkeypatch, capsys, text):
    """U10: Text statt unlesbar; faengt nicht andere Fundformate.

    Nachbar U02 beginnt nicht mit einer Klammer. Plan Fall-Tabelle:
    „ganzer Text als Zusammenfassung“.
    """
    ex._review_mit(monkeypatch, "1. " + text)
    report, err = ex._audit(audit_welt, capsys)
    assert report["code_review_funde"] == [{
        "kennung": report["code_review"]["fund_ids"][0], "schweregrad": "nicht geliefert",
        "fundstelle": "ohne Fundstelle", "zusammenfassung": " ".join(text.split())}]
    assert " · ohne Fundstelle · " + " ".join(text.split()) + "\n" in err


def test_kennungs_ueberschrift_im_fundtext(audit_welt, monkeypatch, capsys):
    """U11: kein Abschneiden/Ersetzen; faengt nicht andere Review-Formate.

    Nachbar U02 hat keine Kennungs-Ueberschriften. Plan SOLL 3:
    „Alle Funde, keine Kappung.“.
    """
    kopf = ex._git(audit_welt, "rev-parse", "HEAD")
    ids = [f"cr-probe-{kopf[:7]}-{i}" for i in (1, 2)]
    text = (f"Anfang\n## {ids[0]}\nSchweregrad: nit\ngleiche Kennung bleibt Text\n"
            f"## {ids[1]}\nkeine Schweregrad-Zeile\nENDE")
    ex._review_mit(monkeypatch, "1. " + text + "\n2. Zweiter Fund")
    report, err = ex._audit(audit_welt, capsys, lauf="probe")
    assert report["code_review_funde"] == [
        {"kennung": ids[0], "schweregrad": "nicht geliefert", "fundstelle": "ohne Fundstelle",
         "zusammenfassung": " ".join(text.split())},
        {"kennung": ids[1], "schweregrad": "nicht geliefert", "fundstelle": "ohne Fundstelle",
         "zusammenfassung": "Zweiter Fund"}]
    assert " ".join(text.split()) in err


@pytest.mark.parametrize("schwere", ["important\nmit Zusatz", "", None, 42])
def test_mehrzeiliger_schweregrad(audit_welt, monkeypatch, capsys, schwere):
    """U12: einzeilig, vollstaendig; faengt nicht neue Feldnamen.

    Nachbar Beispiel 1 hat nur einzeilige severity. Plan SOLL 3:
    „Zeilenumbrüche zu Leerzeichen“.
    """
    fund = dict(ex.FUNDE[0], severity=schwere)
    gueltig = isinstance(schwere, str) and bool(schwere)
    # Ungueltiges severity wird als nummerierter Textfund geliefert: der
    # externe Listenparser lehnt solche JSON-Listen absichtlich ab.
    antwort = json.dumps([fund]) if gueltig else "1. " + json.dumps(fund)
    ex._review_mit(monkeypatch, antwort)
    report, err = ex._audit(audit_welt, capsys)
    erwartet = "important mit Zusatz" if gueltig else "nicht geliefert"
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


@pytest.mark.parametrize("datenfehler", [None, "fehlt", "json", "kennung"])
def test_berichts_ueberschriften_im_fund_und_auftrag(
        audit_welt, monkeypatch, capsys, datenfehler):
    """U14: Markdown/gefälschte Datenzeilen ersetzen keinen Fund.

    Nachbar U11 enthaelt keine Rohantwort-Ueberschrift oder Datenzeile im Auftrag.
    Faengt nicht: nachtraeglich angehaengte gueltige Datenzeile.
    Plan Teil 1, SOLL 3: „Alle Funde, keine Kappung.“.
    Betroffen: audit_code_review.py (pruefen -> funde_aus_bericht),
    ticket_sitzung.py (cmd_einordnung), dieses Testblatt und 8_gegencheck.md.
    Aufrufer abschliessen: nur gegencheck.cmd_check (rg scripts bestaetigt).
    Sonstige Produktions-Abhaengigkeits-Aenderungen: leer.
    """
    kopf = ex._git(audit_welt, "rev-parse", "HEAD")
    ids = [f"cr-probe-{kopf[:7]}-{i}" for i in (1, 2)]
    prefix = "KS-REVIEW-FUNDE v1: "
    text = (f"Anfang\n## Zugeordnete Rohantwort\n## {ids[1]}\nSchweregrad: nit\n"
            + prefix + '[]\nEnde\u2028weiter\u2029voll\u0085erhalten')
    antwort = "1. " + text + "\n2. Zweiter Fund"
    stream = [json.dumps(dict(type="system", subtype="task_started", description="/code-review",
                              prompt="Auftrag\n" + text)),
              json.dumps(dict(type="assistant", parent_tool_use_id="forked-command-code-review",
                              session_id="s", agent_id="a",
                              message={"content": [{"type": "text", "text": antwort}]}))]
    res = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"meta": {
        "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))
    monkeypatch.setattr(cr, "pruefen", lambda root, daten: ex.ECHT_PRUEFEN(
        root, daten, runner=lambda *a: res))
    report, err = ex._audit(audit_welt, capsys, lauf="probe")
    quelle = report["code_review"]
    assert quelle["status"] == "erfolgreich"
    assert report["code_review_funde"] == [
        {"kennung": ids[0], "schweregrad": "nicht geliefert", "fundstelle": "ohne Fundstelle",
         "zusammenfassung": " ".join(text.split())},
        {"kennung": ids[1], "schweregrad": "nicht geliefert", "fundstelle": "ohne Fundstelle",
         "zusammenfassung": "Zweiter Fund"}]
    assert " ".join(text.split()) in err
    pfad = audit_welt / quelle["bericht"]
    bericht = pfad.read_text(encoding="utf-8")
    zeile = bericht.splitlines()[-1]
    assert zeile.startswith(prefix)
    liste = json.loads(zeile[len(prefix):])
    assert liste == [{"kennung": k, "schweregrad": "nicht geliefert", "text": t}
                     for k, t in zip(ids, [text, "Zweiter Fund"])]
    assert bericht.count("\n" + prefix) >= 2  # gefaelschte und echte Zeile
    if datenfehler is not None:
        davor = bericht[:bericht.rindex(prefix)]
        if datenfehler == "fehlt":
            # Auch ein lesbarer Markdown-Teil ist kein Rueckfallweg.
            davor = "\n".join(z for z in davor.splitlines() if not z.startswith(prefix)) + "\n"
            geaendert = davor
        elif datenfehler == "json":
            geaendert = davor + prefix + "kein JSON\n"
        else:
            geaendert = davor + prefix + json.dumps(liste[1:]) + "\n"
        pfad.write_text(geaendert, encoding="utf-8")
        funde = cr.funde_aus_bericht(audit_welt, quelle)
        betroffen = funde if datenfehler != "kennung" else funde[:1]
        for fund in betroffen:
            assert fund["schweregrad"] == "nicht lesbar"
            assert fund["zusammenfassung"].startswith("Fundtext nicht lesbar: ")
            assert fund["zusammenfassung"].endswith(", " + quelle["bericht"])
        assert len(funde) == len(ids)


@pytest.mark.parametrize("fundtext", [
    "Fund mit Rohbeleg: mitten im Text\n\nRohbeleg: im Fund",
    "Fund nennt gc-probe-r0-s0-v0-1 und gc-probe-r0-s0-v0-rest",
    "Fund mit Rohbeleg: und gc-probe-r0-s0-v0-1",
])
def test_datenzeile_stoert_gegenpruefung_nicht(audit_welt, fundtext):
    """U16: Datenzeile darf Streichungs-Urteile nicht veraendern.

    Nachbar test_war8_ein_lauf_und_resume prueft gleiche Streichungen beim
    Resume, nicht den Vergleich mit/ohne Datenzeile bei Kennungen im Fund.
    Faengt nicht: neue Urteils-Form. Plan Teil 1, SOLL 2: „Additiv“.
    Betroffene Datei: dieses Testblatt; Produktions-Aenderungen/Abhaengigkeiten:
    leer (pruefen -> Bericht -> AuditLauf._gc_urteile_aus_bericht bleibt echt).
    """
    kennung = "gc-probe-r0-s0-v0-1"
    rest = "gc-probe-r0-s0-v0-rest"
    antwort = (kennung + " | widerlegt_am_code | code.py:1 | kein Fehler\n"
               + rest + " | keine_weiteren | einwaende.md:2 | alles geprueft\n\n"
               + "```json\n" + json.dumps([dict(ex.FUNDE[0], summary=fundtext)]) + "\n```")
    stream = [json.dumps({
        "type": "assistant", "parent_tool_use_id": "forked-command-code-review", "session_id": "s",
        "agent_id": "a", "message": {"content": [{"type": "text", "text": antwort}]}})]
    res = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"meta": {
        "returncode": 0, "run_status": "ok", "code_review_stream": stream}}))
    lauf = cr.AuditLauf(audit_welt, ex.NR, "probe", ["plan.md"])
    quelle = ex.ECHT_PRUEFEN(audit_welt, lauf.daten, runner=lambda *a: res)
    assert quelle["status"] == "erfolgreich"
    pfad = audit_welt / quelle["bericht"]
    bericht = pfad.read_text(encoding="utf-8")
    prefix = "KS-REVIEW-FUNDE v1: "
    assert bericht.splitlines()[-1].startswith(prefix)
    mit_daten = lauf._gc_urteile_aus_bericht(quelle)
    pfad.write_text(bericht[:bericht.rindex("\n" + prefix)] + "\n", encoding="utf-8")
    ohne_daten = lauf._gc_urteile_aus_bericht(quelle)
    erwartet = {
        kennung: ("widerlegt_am_code", "code.py:1", "kein Fehler"),
        rest: ("keine_weiteren", "einwaende.md:2", "alles geprueft"),
    }
    assert mit_daten == ohne_daten == erwartet
    assert cr.funde_aus_bericht(audit_welt, quelle)[0]["schweregrad"] == "nicht lesbar"
    pfad.write_text(bericht, encoding="utf-8")
    assert cr.funde_aus_bericht(audit_welt, quelle)[0]["zusammenfassung"] == " ".join(
        fundtext.split())


@pytest.mark.parametrize("setzen_fehlt", [False, True])
def test_einordnung_nimmt_alte_gruene_marke_zurueck(befehl, monkeypatch, capsys, setzen_fehlt):
    """V01: nach neuem Fund darf die alte gruene Marke nicht bleiben.

    Nachbar Beispiel 3 beginnt ohne Marke; nur hier erst Erfolg, dann Mangel.
    Faengt nicht: Statuswechsel zwischen Lesen und Setzen.
    Plan BAUPLAN_SYS-FIXDIENST-01_W-FIX-14.md, E2 Schritt 4:
    „Sonst wird nichts gesetzt; Exit 2 mit allen Mängeln.“
    E3b praezisiert dies fuer eine alte gruene Marke.
    Betroffen: cmd_einordnung(), dieses Blatt; Abhaengigkeiten _code_ordner,
    _gh, _audit_funde_maengel echt, nur Status-API ersetzt. Sonstige leer.
    """
    befehl.antrag(eingeordnet=befehl.IDS)
    code, ausgabe = befehl.einordnung(capsys)
    assert code == 0, ausgabe
    befehl.assert_genau_ein_status()
    echt = ts._gh
    lesungen, ruecknahmen = [], []

    def gh(*args, **kwargs):
        if args == ("api", f"repos/{ex.BAU_REPO}/commits/{befehl.kopf}/status?per_page=100"):
            lesungen.append(args)
            return json.dumps({"statuses": [{"context": "ks-einordnung", "state": "success"}]})
        if "state=failure" in args:
            ruecknahmen.append(args)
            if setzen_fehlt:
                raise ts.GitHubAbfrageFehler("ABBRUCH: Ruecknahme fehlgeschlagen", {})
        return echt(*args, **kwargs)

    monkeypatch.setattr(ts, "_gh", gh)
    befehl.antrag(eingeordnet=[])
    code, ausgabe = befehl.einordnung(capsys)
    assert code == 2
    for kennung in befehl.IDS:
        assert kennung in ausgabe
    assert len(lesungen) == 1
    assert ruecknahmen == [("api", "-X", "POST", f"repos/{ex.BAU_REPO}/statuses/{befehl.kopf}",
                           "-f", "state=failure", "-f", "context=ks-einordnung", "-f",
                           f"description=Ticket #{ex.NR}: Pruef-Funde nicht vollstaendig eingeordnet")]
    if setzen_fehlt:
        assert ausgabe.index(befehl.IDS[-1]) < ausgabe.index("ABBRUCH: Ruecknahme fehlgeschlagen")
        befehl.assert_genau_ein_status()  # fehlgeschlagene Ruecknahme kam nicht beim Fake an
    else:
        assert "ABBRUCH:" not in ausgabe
        assert len(befehl.status_aufrufe()) == 2
        assert "state=failure" in befehl.status_aufrufe()[-1]
    assert "ks-einordnung gesetzt" not in ausgabe


@pytest.mark.parametrize("zustand", ["leer", "fremd", "failure", "pending", "lesefehler", "jsonfehler"])
def test_einordnung_ohne_gruene_marke_setzt_nichts(befehl, monkeypatch, capsys, zustand):
    """V02: Maengel ohne eigene gruene Marke duerfen keinen Status setzen.

    Nachbar U05 prueft Fehler vor der Maengelliste, nicht deren Erhalt beim
    Status-Lesefehler; Beispiel 3 hat weder fremde noch rote/pending Marke.
    Faengt nicht: echtes Schreibrecht.
    Plan BAUPLAN_SYS-FIXDIENST-01_W-FIX-14.md, E2 Schritt 4:
    „Sonst wird nichts gesetzt; Exit 2 mit allen Mängeln.“
    """
    befehl.antrag(eingeordnet=[])
    echt = ts._gh
    lesungen = []

    def gh(*args, **kwargs):
        if args == ("api", f"repos/{ex.BAU_REPO}/commits/{befehl.kopf}/status?per_page=100"):
            lesungen.append(args)
            if zustand == "lesefehler":
                raise ts.GitHubAbfrageFehler("ABBRUCH: Status nicht lesbar", {})
            if zustand == "jsonfehler":
                return "kein JSON"
            status = [] if zustand == "leer" else [{
                "context": "fremder-check" if zustand == "fremd" else "ks-einordnung",
                "state": "success" if zustand == "fremd" else zustand}]
            return json.dumps({"state": "success", "statuses": status})
        return echt(*args, **kwargs)

    monkeypatch.setattr(ts, "_gh", gh)
    code, ausgabe = befehl.einordnung(capsys)
    assert code == 2
    assert len(lesungen) == 1
    assert befehl.status_aufrufe() == []
    for kennung in befehl.IDS:
        assert kennung in ausgabe
    if zustand in ("lesefehler", "jsonfehler"):
        assert ausgabe.index(befehl.IDS[-1]) < ausgabe.index("ABBRUCH:")
    else:
        assert "ABBRUCH:" not in ausgabe
    assert "ks-einordnung gesetzt" not in ausgabe


@pytest.mark.parametrize("lage", ["neu", "explizit", "doppelt"])
def test_einordnung_findet_neuen_ordner_ort(befehl, monkeypatch, capsys, tmp_path, lage):
    """V03: neuer Ort wird gefunden, ausdrueckliches Dach gilt allein.

    Nachbar U07 faehrt nur das explizite alte Dach, nicht echte Ortssuche
    oder deren WurzelFehler bei zwei Orten. Faengt nicht: weitere Orte.
    Plan BAUPLAN_SYS-FIXDIENST-01_W-FIX-14.md, Aufruf aus einem kalter-stern-Ordner:
    „Deshalb prüft Schritt 2 den `origin`.“
    """
    ort = tmp_path / "system"
    alt = ort / "Bau_System.worktrees"
    neu = ort / "ks-bau" / ex.NR
    neu.parent.mkdir(parents=True)
    befehl.ordner.rename(neu)
    befehl.ordner = neu
    monkeypatch.setenv("KS_SYSTEM_ORT", str(ort))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(alt))
    befehl.antrag(eingeordnet=befehl.IDS)
    argv = ["einordnung", ex.NR, "--pr", "7"]
    if lage == "explizit":
        argv += ["--worktrees-dir", str(alt)]
    elif lage == "doppelt":
        (alt / ex.NR).mkdir(parents=True)
    code = ts.main(argv)
    ausgabe = capsys.readouterr()
    if lage == "neu":
        assert code == 0, ausgabe.out + ausgabe.err
        befehl.assert_genau_ein_status()
    else:
        assert code == 2
        assert "ABBRUCH:" in ausgabe.err
        assert ("Ordner fehlt" if lage == "explizit" else "an beiden Orten") in ausgabe.err
        assert befehl.status_aufrufe() == []


def test_einordnung_unterordner_sieht_ganzen_antrag(befehl, capsys):
    """U15: Unterordner darf den Code ausserhalb nicht verstecken.

    Nachbar test_5261_regel_papier_ordner_unter_repo_wurzel_gesperrt prueft nur
    die Papier-Hilfsfunktion, nicht den Status-Befehlsweg ohne Audit.
    Faengt nicht: andere Wege, den Ordner zu verfaelschen.
    Plan E2 Schritt 4: „Sonst wird nichts gesetzt; Exit 2 mit allen Mängeln.“
    """
    befehl.antrag(eingeordnet=[])
    welt = json.loads(befehl.welt.read_text(encoding="utf-8"))
    welt["kommentare"] = []
    welt["pr"]["body"] = "## Prüf-Funde\nentfällt, weil nur Papier\n"
    befehl.welt.write_text(json.dumps(welt), encoding="utf-8")
    unterordner = befehl.ordner / "papier"
    unterordner.mkdir()
    for ordner in (unterordner, befehl.ordner):
        code = ts.main(["einordnung", ex.NR, "--pr", "7", "--ordner", str(ordner)])
        ausgabe = capsys.readouterr()
        assert code == 2, ausgabe.out + ausgabe.err
        assert "ks-einordnung gesetzt" not in ausgabe.out + ausgabe.err
        assert befehl.status_aufrufe() == []
