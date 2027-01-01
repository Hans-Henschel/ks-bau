"""Konsumentenpfad-Tests des Review-Bots (SYS-REVIEWBOT-01 B3 Teil 2, E4): einreichen -> Tor -> Arbeiter -> Beleg -> Abnahme.

Ohne Netz und ohne Modell gegen die Test-Wurzel (``KS_FREIGABE_WURZEL`` = tmp_path): gh über ``review_antrag.gh_lauf``
(FakeGh aus ``test_review_lage``), das Modell über ``review_lage.claude_lauf``, Prozesse über die Nähte des Tors.

OFFEN AUSGEWIESEN (Router-Entscheid 1): Die echte Abnahme-Erkennung (`treue_ersatzgrundlage()`/`_go_pruefen()` in
`scripts/kontra.py`, `einordnung_waechter.py`) ist B2 und noch nicht auf `main`. ``abnahme_erkennen`` unten ist eine
test-lokale Nachbildung der S4-Bedingungen (Bauplan Z. 161): Beleg-Datei existiert, `kommentar_url` = Link der Zeile,
`karte_sha12` = Prüfsumme des Ziel-Karten-Blocks, Beleg-`zeit` bei Schalter `an`. NICHT nachgebildet: Besitzer
`ks-review` am Handle und Reparse-Punkt (B4/B5). Der echte Konsumenten-Aufruf-Pfad liegt in B5 E4.
Nachbildungs-Annahme (Router-Entscheid 2, Befund für B2): die Sitzung setzt die S4-Zeile in den Ziel-Karten-Block neben
die Hans-Zeile; die Prüfsumme wird deshalb (`review_lage.karte_sha12`, dieselbe Funktion wie im Bot) über den Block OHNE
Abnahme-Zeilen gerechnet, sonst änderte die Zeile selbst ihre Prüfsumme. Die Karte trägt die Hans-Zeile beim Einreichen schon.
"""
import json
import re
from datetime import timedelta

import pytest
import review_antrag as ra
import review_lage as rl
from _review_stubs import (
    JETZT,
    KARTE_URL,
    FakeGh,
    Prozesse,
    cswap_stub,
    frei,
    iso,
    modell_stub,
    schalter,
    sha,
    sperre_frei,
)
import vertretung_schalter as vs

HANS_ZEILE = "**Von Hans abgenommen am 2026-12-18**"
S4_RE = re.compile(r"^\*\*Vom Review-Bot abgenommen am (\d{4}-\d{2}-\d{2})\*\* · Beleg (\S+)$", re.MULTILINE)
KARTE_MIT_HANS = "## Ziel-Karte\nKernziel Z1\n" + HANS_ZEILE + "\n"  # die Karte trägt die Hans-Zeile beim Einreichen schon


@pytest.fixture(autouse=True)
def _sitzung(monkeypatch):
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "sitzung-konsument")  # Quelle der Sitzungsmarke beim Einreichen


@pytest.fixture
def welt(tmp_path, monkeypatch):
    """Wie die Fixture in test_review_lage: Test-Wurzel in tmp_path, zustandsbehaftetes FakeGh, Rolle als Platzhalter."""
    w = tmp_path / "w"
    (w / "bot").mkdir(parents=True)
    (w / "bot" / "ks-review.SOUL.md").write_text("# Rolle (Test)\n", encoding="utf-8")
    monkeypatch.setenv(ra.WURZEL_ENV, str(w))
    gh = FakeGh()
    monkeypatch.setattr(ra, "gh_lauf", gh)
    welt_ = type("Welt", (), {})()
    welt_.w, welt_.gh, welt_.modell, welt_.halter = w, gh, [], []
    cswap_stub(monkeypatch, welt_)
    yield welt_
    sperre_frei(welt_)


# ---------------------------------------------------------------- Glieder der Kette

def einreichen_zielkarte(kennung="karte-1", karte=KARTE_URL):
    """Der Sitzungs-Weg: die Befehlszeile von `review_antrag.py einreichen`."""
    return ra.main(["einreichen", "--ticket", "4980", "--art", "zielkarte", "--kennung", kennung,
                    "--gegenstand", "Ziel-Karte abnehmen", "--karte", karte])


def einreichen_admin(tmp_path, kennung="adm-1", klasse="paket", skript=b"Write-Host 'x'\r\n", dep=None):
    quelle = tmp_path / "quelle"
    quelle.mkdir(exist_ok=True)
    (quelle / "mein.ps1").write_bytes(skript)
    argv = ["einreichen", "--ticket", "4980", "--art", "admin", "--kennung", kennung, "--gegenstand", "Paket",
            "--klasse", klasse, "--skript", str(quelle / "mein.ps1"), "--begruendung", "Werkzeug fehlt",
            "--rueckgaengig", "winget uninstall"]
    if dep is not None:
        (quelle / "inst.msi").write_bytes(dep)
        argv += ["--abhaengigkeit", str(quelle / "inst.msi")]
    return ra.main(argv)


def tor_und_arbeiter(welt_, monkeypatch):
    """Tor (Wecken gestubbt) und, wenn es geweckt hat, der Arbeiter. Gibt (Tor-Code, Meldung, geweckt) zurück."""
    prozesse = Prozesse(monkeypatch)
    code, meldung = rl.tor(welt_.w, jetzt=JETZT)
    if prozesse.gestartet:
        assert rl.arbeiter(welt_.w, jetzt=JETZT) == 0
    return code, meldung, bool(prozesse.gestartet)


def block_ohne_abnahme_zeilen(plan_text):
    """Test-lokale S4-Prüfsumme: Ziel-Karten-Block ohne die beiden Abnahme-Zeilen (siehe Kopf)."""
    block = rl.ziel_karte_block(plan_text)
    if block is None:
        return None
    return rl.karte_sha12(block)


def abnahme_erkennen(w, plan_text, antrag_id):
    """Test-lokale Nachbildung der S4-Bedingungen: (anerkannt, Grund)."""
    block = rl.ziel_karte_block(plan_text)
    if block is None:
        return False, "kein Ziel-Karten-Block"
    treffer = S4_RE.search(block)
    if treffer is None:
        return False, "keine Bot-Abnahme-Zeile im Block"
    datei = w / "abnahmen" / f"{antrag_id}.json"
    if not datei.is_file():
        return False, "keine Beleg-Datei"
    try:
        beleg = json.loads(datei.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "Beleg-Datei unlesbar"
    if beleg.get("kommentar_url") != treffer.group(2):
        return False, "kommentar_url passt nicht zum Link der Zeile"
    if beleg.get("karte_sha12") != block_ohne_abnahme_zeilen(plan_text):
        return False, "karte_sha12 passt nicht zum Ziel-Karten-Block"
    if rl.schalter_lesen(w, rl._parse_iso(beleg["zeit"])) != "an":
        return False, "Schalter bei Entstehung des Belegs nicht an"
    return True, "anerkannt"


def sitzung_uebernimmt_zeile(bot_kommentar, karte_text=KARTE_MIT_HANS):
    """Router-Entscheid 2: die Sitzung nimmt die S4-Zeile aus dem Bot-Entscheid und setzt sie neben die Hans-Zeile
    im Ziel-Karten-Block des Plan-Textes."""
    treffer = S4_RE.search(bot_kommentar)
    assert treffer is not None, "der Bot-Entscheid trägt keine S4-Zeile"
    block = karte_text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    return f"{block}\n{treffer.group(0)}\n## Weiter\nText\n"



# ---------------------------------------------------------------- Tests

def test_konsumentenpfad_zielkarte_bis_abnahme_erkennung(welt, monkeypatch, capsys):
    # fängt: ein Glied der Kette einreichen → Tor → Arbeiter → Beleg → Abnahme-Zeile passt nicht zum nächsten
    schalter(welt.w)
    welt.gh.karten[555] = KARTE_MIT_HANS
    modell_stub(monkeypatch, welt, frei())
    assert einreichen_zielkarte() == 0
    assert "Antrag 4980-karte-1 eingereicht" in capsys.readouterr().out
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["4980-karte-1"]
    code, meldung, geweckt = tor_und_arbeiter(welt, monkeypatch)
    assert code == 0 and geweckt, meldung
    entscheid = welt.gh.entscheide(4980)
    assert len(entscheid) == 1 and "Urteil: freigegeben" in entscheid[0]
    assert ra.offene_antraege() == []
    # Sitzung übernimmt die S4-Zeile in den Plan-Text; Erkennung gegen die Test-Wurzel
    plan = sitzung_uebernimmt_zeile(entscheid[0])
    assert abnahme_erkennen(welt.w, plan, "4980-karte-1") == (True, "anerkannt")
    # Gegenproben: ohne Übernahme der Zeile, mit falschem Link, mit falschem karte_sha12, bei fehlendem Beleg
    ohne = KARTE_MIT_HANS
    assert abnahme_erkennen(welt.w, ohne, "4980-karte-1")[0] is False
    falscher_link = plan.replace("#issuecomment-", "#issuecomment-9")
    assert abnahme_erkennen(welt.w, falscher_link, "4980-karte-1")[1] == "kommentar_url passt nicht zum Link der Zeile"
    geaendert = plan.replace("Kernziel Z1", "Kernziel Z9")
    assert abnahme_erkennen(welt.w, geaendert, "4980-karte-1")[1] == "karte_sha12 passt nicht zum Ziel-Karten-Block"
    assert abnahme_erkennen(welt.w, plan, "4980-karte-2")[1] == "keine Beleg-Datei"
    # Beleg und Spur gehören zum selben Lauf
    beleg = json.loads((welt.w / "abnahmen" / "4980-karte-1.json").read_text(encoding="utf-8"))
    spur = json.loads(ra.entscheid_datei("4980-karte-1", welt.w).read_text(encoding="utf-8"))
    assert beleg["kommentar_url"] == spur["kommentar_url"] and beleg["antrag_id"] == "4980-karte-1"


def test_konsumentenpfad_zielkarte_beleg_vor_schalter_an_wird_nicht_anerkannt(welt, monkeypatch):
    # Absicherung der S4-Zeitbedingung in der Nachbildung: Beleg-`zeit` vor dem Einschalten zählt nicht
    schalter(welt.w)
    welt.gh.karten[555] = KARTE_MIT_HANS
    modell_stub(monkeypatch, welt, frei())
    assert einreichen_zielkarte() == 0
    tor_und_arbeiter(welt, monkeypatch)
    plan = sitzung_uebernimmt_zeile(welt.gh.entscheide(4980)[0])
    assert abnahme_erkennen(welt.w, plan, "4980-karte-1")[0] is True
    schalter(welt.w, "an", zeit=JETZT + timedelta(hours=1))  # Schalter erst nach dem Beleg an
    assert abnahme_erkennen(welt.w, plan, "4980-karte-1")[0] is False


def test_konsumentenpfad_admin_bis_freigabe_datei(welt, monkeypatch, tmp_path):
    # fängt: Freigabe-Datei passt nicht zu den Bot-Kopien oder zu S5
    schalter(welt.w)
    skript, dep = b"Write-Host 'x'\r\n", b"\x00MSI"
    modell_stub(monkeypatch, welt, frei())
    assert einreichen_admin(tmp_path, skript=skript, dep=dep) == 0
    assert (welt.w / "eingang" / "4980-adm-1" / "skript.ps1").read_bytes() == skript
    code, meldung, geweckt = tor_und_arbeiter(welt, monkeypatch)
    assert code == 0 and geweckt, meldung
    kommentar = welt.gh.entscheide(4980)[0]
    url = welt.gh.tickets[4980]["comments"][-1]["url"]
    freigabe = json.loads((welt.w / "freigaben" / "4980-adm-1.json").read_text(encoding="utf-8"))
    assert freigabe == {"version": 1, "antrag_id": "4980-adm-1", "ticket": 4980, "klasse": "paket",
                        "ordner": "freigaben\\4980-adm-1\\", "sha256": sha(skript),
                        "abhaengigkeiten": [{"datei": "inst.msi", "sha256": sha(dep)}],
                        "begruendung": "Alles in Ordnung", "rueckgaengig": "Rückgängig per Ticket",
                        "zeit": iso(JETZT), "kommentar_url": url}
    kopie = welt.w / "freigaben" / "4980-adm-1"  # die Freigabe zeigt auf die Bot-Kopie, nicht auf eingang\
    assert sha((kopie / "skript.ps1").read_bytes()) == freigabe["sha256"]
    assert sha((kopie / "inst.msi").read_bytes()) == freigabe["abhaengigkeiten"][0]["sha256"]
    assert "eingang" not in freigabe["ordner"]
    # S3-Kommentar, Beleg-Datei und Spur sagen dasselbe
    assert f"Hash: {freigabe['sha256']}" in kommentar and "Beleg-Datei: freigaben\\4980-adm-1.json" in kommentar
    assert not S4_RE.search(kommentar)  # keine Ziel-Karten-Zeile bei Admin
    assert ra.offene_antraege() == [] and not (welt.w / "abnahmen").exists()


def test_konsumentenpfad_schalter_aus_kein_beleg(welt, monkeypatch, tmp_path):
    # fängt: Kette erzeugt bei Schalter aus doch Beleg oder Modell-Aufruf
    schalter(welt.w, "aus")
    modell_stub(monkeypatch, welt, AssertionError("kein Modell-Aufruf bei Schalter aus"))
    assert einreichen_zielkarte() == 0 and einreichen_admin(tmp_path) == 0
    vorher = len(welt.gh.aufrufe)
    prozesse = Prozesse(monkeypatch)
    code, meldung = rl.tor(welt.w, jetzt=JETZT)
    assert code == 0 and "Schalter aus" in meldung
    assert prozesse.gestartet == [] and len(welt.gh.aufrufe) == vorher  # Tor: kein Wecken, kein gh
    assert rl.arbeiter(welt.w, jetzt=JETZT) == 0  # auch ein von Hand gestarteter Arbeiter arbeitet nicht
    assert welt.modell == [] and welt.gh.entscheide(4980) == [] and len(welt.gh.aufrufe) == vorher
    assert not (welt.w / "abnahmen").exists() and not (welt.w / "freigaben").exists()
    assert not (welt.w / "stempel" / "entscheide").exists()
    assert len(ra.offene_antraege()) == 2  # beide Anträge bleiben für die Sitzung sichtbar offen


@pytest.mark.parametrize("fall", ["sperrliste", "x2"])
def test_konsumentenpfad_sperrliste_bleibt_liegen(welt, monkeypatch, tmp_path, fall):
    # fängt: Sperrlisten-Antrag (oder ein Fall, den der Bot nicht vertritt) läuft im Gesamtpfad doch durch
    schalter(welt.w)
    if fall == "sperrliste":
        modell_stub(monkeypatch, welt, AssertionError("gesperrte Klasse darf nie ans Modell"))
        assert einreichen_admin(tmp_path, kennung="adm-2", klasse="zugangsdaten") == 0
        aid, grund = "4980-adm-2", "sperrliste"
    else:
        modell_stub(monkeypatch, welt, {"urteil": "liegen-gelassen", "grund": "x2",
                                        "begruendung": "Echte Mehrdeutigkeit in Hans' Absicht", "rueckgaengig": "entfällt"})
        assert einreichen_zielkarte(kennung="karte-2") == 0
        aid, grund = "4980-karte-2", "x2"
    code, meldung, geweckt = tor_und_arbeiter(welt, monkeypatch)
    assert code == 0 and geweckt, meldung
    kommentar = welt.gh.entscheide(4980)[0]
    zeilen = kommentar.splitlines()
    assert "Urteil: liegen-gelassen" in zeilen and f"Grund: {grund}" in zeilen
    assert not any(z.startswith(("Beleg-Datei", "Hash:")) for z in zeilen)  # nichts Eigenes vorgeschlagen
    assert not S4_RE.search(kommentar)
    assert not (welt.w / "abnahmen").exists() and not (welt.w / "freigaben").exists()
    assert len(welt.gh.entscheide(4980)) == 1
    assert ra.offene_antraege() == []  # entschieden (liegen gelassen), die Sitzung wartet auf Hans wie heute
    assert abnahme_erkennen(welt.w, KARTE_MIT_HANS, aid)[0] is False



def test_konsumentenpfad_abnahme_ueberlebt_leerzeile_trennlinie_und_abschnitt(welt, monkeypatch, capsys):
    # fängt: die Prüfstelle (`vertretung_schalter`) rechnet nach dem Einbetten in den Bauplan einen anderen Prüfwert
    schalter(welt.w)
    welt.gh.karten[555] = KARTE_MIT_HANS
    assert einreichen_zielkarte() == 0
    modell_stub(monkeypatch, welt, frei())
    assert tor_und_arbeiter(welt, monkeypatch)[2] is True
    kommentar = welt.gh.entscheide(4980)[0]
    beleg = json.loads((welt.w / "abnahmen" / "4980-karte-1.json").read_text(encoding="utf-8"))
    zeile = S4_RE.search(kommentar).group(0)
    plan = f"# Plan\n\n## Ziel-Karte\nKernziel Z1\n{HANS_ZEILE}\n{zeile}\n\n---\n\n## Weiter\nText\n"
    assert vs.karte_sha12(vs.ziel_karte_block(plan)) == beleg["karte_sha12"]
    assert abnahme_erkennen(welt.w, plan, "4980-karte-1") == (True, "anerkannt")
    geaendert = plan.replace("Kernziel Z1", "Kernziel Z2")
    assert vs.karte_sha12(vs.ziel_karte_block(geaendert)) != beleg["karte_sha12"]
