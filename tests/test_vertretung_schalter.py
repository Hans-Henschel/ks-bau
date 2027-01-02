"""B2: lokale Schalter-/Handle-Systemgrenzen, kein Netz und keine UAC."""
from datetime import datetime, timezone
import fnmatch
import json
from pathlib import Path

import pytest
import halte_tafel as ht
import vertretung_schalter as vs

T = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
URL = "https://github.com/Hans-Henschel/kalter-stern/issues/4928#issuecomment-900001"


def welt(tmp_path, monkeypatch, block="Karte", stand="an"):
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    (tmp_path / "vertretung.json").write_text(json.dumps({"version": 1, "verlauf": [
        {"zeit": "2026-12-20T09:00:00Z", "stand": stand},
        {"zeit": "2026-12-20T11:00:00Z", "stand": "aus"}]}), encoding="utf-8")
    abnahmen = tmp_path / "abnahmen"
    abnahmen.mkdir(exist_ok=True)
    beleg = {"version": 1, "antrag_id": "4928-test", "ticket": 4928,
             "zeit": "2026-12-20T10:00:00Z", "kommentar_url": URL,
             "karte_sha12": vs.karte_sha12(block)}
    pfad = abnahmen / "4928-test.json"
    pfad.write_text(json.dumps(beleg), encoding="utf-8")
    monkeypatch.setattr(vs, "oeffne_standard", lambda p: vs.OffeneDatei(p.read_bytes(), r"HANS02\KS-REVIEW", False, 1))
    return beleg, pfad


def test_karte_sha12_fester_wert_und_abnahme_invariant():
    # #4980: unabhaengiger SHA-256-Vektor ueber exakt diese UTF-8-Bytes,
    # nicht aus der Funktion unter Test berechnet. Leerraum am Blockende zählt nicht (R4),
    # der Vektor ist der von "\n- **Z1** Ziel".
    block = "\n- **Z1** Ziel  \n\n"
    erwartet = "73a7761d631c"
    assert vs.karte_sha12(block) == erwartet
    for zeile in (
        "**Von Hans abgenommen am 2026-12-20**",
        "  **Vom Review-Bot abgenommen am 2026-12-20** · Beleg " + URL,
    ):
        mit_abnahme = block + zeile + "\n"
        assert vs.karte_sha12(mit_abnahme) == erwartet
        assert vs.karte_sha12(mit_abnahme.replace("\n", "\r\n")) == erwartet
        assert vs.karte_sha12(mit_abnahme.replace("\n", "\r")) == erwartet
    assert vs.karte_sha12(block.replace("Ziel", "Anderes Ziel")) != erwartet


def test_karte_sha12_unicode_zeilentrenner_bleibt_inhalt():
    # Runde 4 / #4980: nur CRLF/CR/LF sind Zeilenenden, U+2028 ist Inhalt.
    # Fester SHA-256-Vektor ueber die gesamten UTF-8-Bytes, unabhaengig gerechnet.
    block = "Ziel\u2028**Von Hans abgenommen am nicht-zeilenanfang\n"
    erwartet = "0e1997ac45fc"
    assert vs.karte_sha12(block) == erwartet
    assert vs.karte_sha12(block.replace("\n", "\r\n")) == erwartet
    assert vs.karte_sha12(block.replace("\n", "\r")) == erwartet
    assert vs.karte_sha12(block + "**Vom Review-Bot abgenommen am 2026-12-20**\n") == erwartet


def test_karten_block_gemeinsamer_s4_schnitt():
    text = ("# Plan\n```\n## Ziel-Karte\nfalsch\n```\n"
            "<!-- ## Ziel-Karte\nfalsch -->\n## Ziel-Karte\n- **Z1** Ziel  \n\n"
            "## Danach\nNicht im Hash\n")
    assert vs.ziel_karte_block(text) == "\n- **Z1** Ziel  \n\n"
    assert vs.karte_sha12(vs.ziel_karte_block(text)) == "73a7761d631c"
    assert vs.ziel_karte_block("# Ohne Karte\n") is None


def test_stand_fehlende_datei_ist_aus(tmp_path):
    assert vs.stand_zu(T, wurzel=tmp_path) == "aus"


@pytest.mark.parametrize("inhalt", ["kaputt", "[]", '{"version":1,"verlauf":[{"zeit":"2026-12-20T09:00:00Z","stand":"semi"}]}',
    '{"version":true,"verlauf":[]}', '{"version":1,"verlauf":[{"zeit":"2026-12-20T09:00:00","stand":"an"}]}'])
def test_stand_unlesbar_oder_falsches_format_ist_aus(tmp_path, inhalt, monkeypatch):
    (tmp_path / "vertretung.json").write_text(inhalt, encoding="utf-8")
    assert vs.stand_zu(T, wurzel=tmp_path) == "aus"
    assert vs.stand_zu(T.replace(tzinfo=None), wurzel=tmp_path) == "aus"
    def unlesbar(pfad):
        raise PermissionError("Test-Datei unlesbar")
    monkeypatch.setattr(Path, "read_bytes", unlesbar)
    assert vs.stand_zu(T, wurzel=tmp_path) == "aus"


def test_stand_zu_zeit_letzter_eintrag_bis_t(tmp_path, monkeypatch):
    welt(tmp_path, monkeypatch)
    assert vs.stand_zu(T) == "an"
    assert vs.stand_zu(T.replace(hour=8)) == "aus"
    assert vs.stand_zu(T.replace(hour=11)) == "aus"
    assert vs.stand_zu(datetime.fromisoformat("2026-12-20T11:00:00+01:00")) == "an"


def test_beleg_falscher_besitzer_reparse_oder_fehlend_nicht_anerkannt(tmp_path, monkeypatch):
    beleg, pfad = welt(tmp_path, monkeypatch)
    sha = beleg["karte_sha12"]
    assert vs.bot_abnahme_gilt(URL, sha)
    for owner, reparse, links in [("Hans", False, 1), (vs.BOT_KONTO, True, 1), (vs.BOT_KONTO, False, 2)]:
        def oeffne(p):
            return vs.OffeneDatei(p.read_bytes(), owner, reparse, links)
        assert vs.beleg_finden(URL, sha, oeffne=oeffne) is None
    # Fehlend durch Verschieben, keine Loeschung versionierter Daten.
    pfad.rename(tmp_path / "beleg-weg.json")
    assert vs.beleg_finden(URL, sha) is None


def test_beleg_url_oder_sha12_abweichend_nicht_anerkannt(tmp_path, monkeypatch):
    beleg, _ = welt(tmp_path, monkeypatch)
    assert vs.bot_abnahme_gilt(URL, beleg["karte_sha12"])
    assert not vs.bot_abnahme_gilt(URL + "0", beleg["karte_sha12"])
    assert not vs.bot_abnahme_gilt(URL, "000000000000")


def test_an_verweigert_ohne_vorher_messung_oder_probe(tmp_path, monkeypatch):
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    def nie(*args):
        pytest.fail("Betriebssperre darf UAC nicht aufrufen")
    assert vs.main(["an"], uac=nie, belege_ordner=tmp_path) == 2
    # B1-Ausgabeformat: positive Gegenprobe braucht eine echte Messdaten-Zeile.
    (tmp_path / vs.VORHER_DATEI).write_text(json.dumps({
        "woche": "2026-W50", "grund": "zielkarte", "stunden": 5,
        "faelle": 1, "offen": 0}) + "\n", encoding="utf-8")
    assert vs.main(["an"], uac=nie, belege_ordner=tmp_path) == 2
    (tmp_path / vs.PROBE_DATEI).write_text(json.dumps({"version":1,"ergebnisse":dict.fromkeys("abcde","bestanden")}), encoding="utf-8")
    calls = []
    assert vs.main(["an"], uac=lambda *args: calls.append(args) or False, belege_ordner=tmp_path) == 1
    assert calls == [("an", vs.WURZEL_STANDARD / "schalter_schreiben.ps1")]


@pytest.mark.parametrize("messung", [
    {}, {"fremd": 1}, [], None, 5, "fremd",
    *[{k: v for k, v in {"woche": "2026-W50", "grund": "zielkarte",
                         "stunden": 5, "faelle": 1, "offen": 0}.items() if k != fehlt}
      for fehlt in ("woche", "grund", "stunden", "faelle", "offen")],
])
def test_an_verweigert_vorher_ohne_b1_messobjekt(tmp_path, monkeypatch, messung):
    # Bauplan B1 Ausgabeformat / B2 Beispiel 4: JSON allein ist keine Messung.
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    (tmp_path / vs.PROBE_DATEI).write_text(json.dumps({
        "version": 1, "ergebnisse": dict.fromkeys("abcde", "bestanden")}), encoding="utf-8")
    vorher = tmp_path / vs.VORHER_DATEI
    vorher.write_text(json.dumps(messung) + "\n", encoding="utf-8")
    aufrufe = []
    def abgelehnt(*args):
        aufrufe.append(args)
        return False
    assert vs.main(["an"], uac=abgelehnt, belege_ordner=tmp_path) != 0
    assert aufrufe == []
    # Mindestens ein B1-Objekt genuegt; fremde JSON-Objekte zaehlen nicht mit.
    vorher.write_text(json.dumps(messung) + "\n" + json.dumps({
        "woche": "2026-W50", "grund": "zielkarte", "stunden": 5,
        "faelle": 1, "offen": 0}) + "\n", encoding="utf-8")
    assert vs.main(["an"], uac=abgelehnt, belege_ordner=tmp_path) != 0
    assert aufrufe == [("an", vs.WURZEL_STANDARD / "schalter_schreiben.ps1")]


def test_schreibweg_nur_ueber_installiertes_skript_mit_uac(tmp_path, monkeypatch):
    welt(tmp_path, monkeypatch)
    pfad = tmp_path / "vertretung.json"
    vorher = pfad.read_bytes()
    aufrufe = []
    def abgelehnt(stand, skript):
        aufrufe.append((stand, skript))
        return False
    assert vs.main(["aus"], uac=abgelehnt) == 1
    assert aufrufe == [("aus", vs.WURZEL_STANDARD / "schalter_schreiben.ps1")]
    assert pfad.read_bytes() == vorher


def test_anzeige_nur_nach_bestaetigtem_geaendertem_stand(tmp_path, monkeypatch):
    welt(tmp_path, monkeypatch)
    # Zeitunabhaengig: Eingang sicher an, UAC-Systemgrenze setzt aus.
    pfad = tmp_path / "vertretung.json"
    pfad.write_text('{"version":1,"verlauf":[{"zeit":"2000-01-01T00:00:00Z","stand":"an"}]}', encoding="utf-8")
    journal = []
    monkeypatch.setattr(ht, "vertretung_anzeige_schreiben", lambda stand: journal.append(stand) or 0)
    def bestaetigt(stand, skript):
        pfad.write_text('{"version":1,"verlauf":[{"zeit":"2000-01-01T00:00:00Z","stand":"aus"}]}', encoding="utf-8")
        return True
    assert vs.main(["aus"], uac=bestaetigt) == 0
    assert journal == ["aus"]
    assert vs.main(["aus"], uac=bestaetigt) == 0
    assert journal == ["aus"]


@pytest.mark.parametrize("inhalt", [None, "kaputt", '{"version":1,"verlauf":[]}'])
def test_aus_braucht_lesbare_bestaetigung_nach_uac(tmp_path, monkeypatch, inhalt):
    # Fehler: fail-closed aus darf nicht als bestaetigter Schreib-Erfolg gelten.
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path))
    if inhalt is not None:
        (tmp_path / "vertretung.json").write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(ht, "vertretung_anzeige_schreiben", lambda s: pytest.fail("keine Bestaetigung"))
    assert vs.main(["aus"], uac=lambda *args: True) == 1


def test_ci_standard_bleibt_aus_auch_auf_lokalem_runner(tmp_path, monkeypatch):
    # CI kann laut ks-vortest.yml auch lokal laufen; keine reale Bot-Autorisierung.
    welt(tmp_path, monkeypatch)
    monkeypatch.delenv("KS_FREIGABE_WURZEL")
    monkeypatch.setattr(vs, "WURZEL_STANDARD", tmp_path)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert vs.stand_zu(T) == "aus"
    # Ausdrueckliche Test-/Probe-Wurzel bleibt fuer hermetische CI-Tests nutzbar.
    assert vs.stand_zu(T, wurzel=tmp_path) == "an"


def test_vertretung_deny_in_quelle_und_erzeugnissen():
    root = Path(__file__).resolve().parents[1]
    policy = json.loads((root / "scripts/hooks/deny_policy.json").read_text(encoding="utf-8"))
    res = next(r for r in policy["resources"] if r["id"] == "vertretung-stellen")
    claude = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8"))
    opencode = json.loads((root / "opencode.json").read_text(encoding="utf-8"))
    for regel in res["claude_deny"]:
        assert regel in claude["permissions"]["deny"]
    for muster in res["opencode_bash_deny"]:
        assert opencode["permission"]["bash"][muster] == "deny"
    for cmd in ("python scripts/vertretung_schalter.py an", "python -m scripts.vertretung_schalter aus", r"py scripts\vertretung_schalter.py aus"):
        assert any(fnmatch.fnmatchcase(cmd, m) for m in res["opencode_bash_deny"])
    assert not any(fnmatch.fnmatchcase("python scripts/vertretung_schalter.py zeigen", m) for m in res["opencode_bash_deny"])


def _welt_r5(tmp_path, monkeypatch, *, messung=True, probe=True, struktur="alt", code=None):
    """Dieses Skript liegt in der Grundkopie `ks-bau/_haupt` eines Test-Orts (alte oder neue Struktur,
    oder in `code`); die Belege liegen nur im Hauptordner."""
    import wurzeln
    ort = tmp_path / "ort"
    orte_ = {"alt": ort / (wurzeln.HAUPTORDNER_NAME + wurzeln.FREMD_ENDUNG) / "ks-bau" / "_haupt",
             "neu": ort / "ks-bau" / "_haupt"}
    code = orte_[struktur] if code is None else ort / code
    (code / "scripts").mkdir(parents=True)
    if struktur == "neu":
        (code / ".git").mkdir()  # am neuen Ort zählt nur ein echter Klon
    haupt = ort / wurzeln.HAUPTORDNER_NAME
    belege = haupt / vs.BELEGE_REL
    belege.mkdir(parents=True)
    if messung:
        (belege / vs.VORHER_DATEI).write_text(json.dumps(
            {"woche": "2026-W50", "grund": "zielkarte", "stunden": 5, "faelle": 1, "offen": 0}) + "\n",
            encoding="utf-8")
    if probe:
        (belege / vs.PROBE_DATEI).write_text(json.dumps(
            {"version": 1, "ergebnisse": dict.fromkeys("abcde", "bestanden")}), encoding="utf-8")
    for name in (*wurzeln.ENV_PAPIER_ROOT, *wurzeln.ENV_STATE_ROOT, *wurzeln.ENV_FREMD_ORDNER,
                 *wurzeln.ENV_ARBEITSORDNER_DACH):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(wurzeln.ENV_SYSTEM_ORT[0], str(ort))
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(tmp_path / "freigabe"))
    monkeypatch.setattr(vs, "__file__", str(code / "scripts" / "vertretung_schalter.py"))
    return code, haupt


def _an():
    aufrufe = []
    code = vs.main(["an"], uac=lambda *args: aufrufe.append(args) or False)
    return code, len(aufrufe)


@pytest.mark.parametrize("struktur", ["alt", "neu"])
def test_r5_grundkopie_nimmt_belege_aus_dem_hauptordner(tmp_path, monkeypatch, struktur):
    _welt_r5(tmp_path, monkeypatch, struktur=struktur)
    assert _an() == (1, 1)  # die Rückfrage wird erreicht (Doppel lehnt ab)


@pytest.mark.parametrize("fehlt", ["messung", "probe"])
def test_r5_fehlender_beleg_verweigert(tmp_path, monkeypatch, fehlt):
    _welt_r5(tmp_path, monkeypatch, **{fehlt: False})
    assert _an() == (2, 0)


@pytest.mark.parametrize("ziel", ["fremd", "kopie"])
def test_r5_gesetzter_papier_ordner_behaelt_seinen_weg(tmp_path, monkeypatch, ziel):
    code, _ = _welt_r5(tmp_path, monkeypatch)
    ordner = code if ziel == "kopie" else tmp_path / "leer"
    ordner.mkdir(exist_ok=True)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(ordner))
    assert _an() == (2, 0)


def test_r5_anderer_ordner_unveraendert(tmp_path, monkeypatch, capsys):
    _welt_r5(tmp_path, monkeypatch, code="anderer-klon")
    assert _an() == (2, 0)
    assert "abgelöst" not in capsys.readouterr().err


def test_r5_alte_grundkopie_neben_neuer_verweigert(tmp_path, monkeypatch):
    code, _ = _welt_r5(tmp_path, monkeypatch)  # läuft am alten Ort
    (tmp_path / "ort" / "ks-bau" / "_haupt" / ".git").mkdir(parents=True)  # gültig ist der neue Klon
    assert _an() == (2, 0)


def test_r5_alte_installierte_kopie_verweigert_und_nennt_die_grundkopie(tmp_path, monkeypatch, capsys):
    _welt_r5(tmp_path, monkeypatch, code="ks-bau-installiert")
    (tmp_path / "ort" / "Bau_System.fremd" / "ks-bau" / "_haupt").mkdir(parents=True)
    assert _an() == (2, 0)
    meldung = capsys.readouterr().err.replace("\\", "/")
    assert "ks-bau-installiert ist abgelöst, nicht benutzen" in meldung
    assert "Bau_System.fremd/ks-bau/_haupt" in meldung


@pytest.mark.parametrize("system_ort", [False, True], ids=["ohne-ks-system-ort", "ordner-fehlt"])
def test_r5_installierte_kopie_ohne_vorhandene_grundkopie_nennt_keinen_pfad(tmp_path, monkeypatch, capsys,
                                                                          system_ort):
    import wurzeln
    code, _ = _welt_r5(tmp_path, monkeypatch, code="ks-bau-installiert")
    if not system_ort:  # ohne Einstellung leitet die Wurzel-Kette den Code-Klon selbst als Hauptordner ab
        monkeypatch.delenv(wurzeln.ENV_SYSTEM_ORT[0])
        monkeypatch.setattr(wurzeln, "_BAU_SYSTEM_MAIN_ROOT", str(code).replace("\\", "/"))
    assert _an() == (2, 0)
    meldung = capsys.readouterr().err.replace("\\", "/")
    assert "ks-bau-installiert ist abgelöst" in meldung and "ks-bau/_haupt" not in meldung.replace("`", "")
    assert ("KS_SYSTEM_ORT fehlt" in meldung) is not system_ort


def test_r5_unbestimmbarer_ort_bleibt_exit_2(tmp_path, monkeypatch, capsys):
    _welt_r5(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_MAIN_ROOT", str(tmp_path / "gibt-es-nicht"))
    assert _an() == (2, 0)
    assert "nicht bestimmbar" in capsys.readouterr().err
