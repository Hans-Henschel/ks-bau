"""Tests für scripts/review_antrag.py (SYS-REVIEWBOT-01 B3, E1): Antragsweg ohne Netz.

gh wird über die Naht ``review_antrag.gh_lauf`` ersetzt; geschrieben wird nur unter tmp_path
(``KS_FREIGABE_WURZEL``), nie nach C:/ProgramData.
"""
import hashlib
import json

import pytest
import review_antrag as ra

HEX = "a" * 64
URL = "https://github.com/Hans-Henschel/kalter-stern/issues/4980#issuecomment-111"


def _admin(**ueber):
    felder = {
        "Art": "admin",
        "Antrag-Id": "4980-t1",
        "Gegenstand": "Paket installieren",
        "Klasse": "paket",
        "Skript": "eingang\\4980-t1\\skript.ps1",
        "Abhaengigkeiten": "keine",
        "Hash": HEX,
        "Begründung": "Werkzeug fehlt",
        "Rückgängig": "winget uninstall",
    }
    felder.update(ueber)
    return {k: v for k, v in felder.items() if v is not None}


def _zielkarte(**ueber):
    felder = {
        "Art": "zielkarte",
        "Antrag-Id": "4980-karte",
        "Gegenstand": "Karte abnehmen",
        "Karte": URL,
    }
    felder.update(ueber)
    return {k: v for k, v in felder.items() if v is not None}


class FakeGh:
    def __init__(self, issues=None):
        self.aufrufe = []
        self.issues = issues if issues is not None else []

    def __call__(self, args, eingabe=None):
        self.aufrufe.append((list(args), eingabe))
        if args[:2] == ["issue", "comment"]:
            return URL + "\n"
        if args[:2] == ["issue", "list"]:
            return json.dumps([{**issue, "comments": issue["comments"][:100]} for issue in self.issues])
        if args[:2] == ["issue", "view"]:
            issue = next(issue for issue in self.issues if issue["number"] == int(args[2]))
            return json.dumps({"comments": issue["comments"]})
        return ""

    def kommentare(self):
        return [e for a, e in self.aufrufe if a[:2] == ["issue", "comment"]]


def test_formpruefung_meldet_fehlende_pflichtfelder():
    assert ra.formpruefung(_admin()) == []
    assert ra.formpruefung(_zielkarte()) == []
    fehler = " | ".join(ra.formpruefung({}))
    for pflicht in ("Art", "Antrag-Id", "Gegenstand"):
        assert pflicht in fehler
    # je ein fehlendes Feld je Art
    assert any("Karte" in f for f in ra.formpruefung(_zielkarte(Karte=None)))
    assert any("Karte" in f for f in ra.formpruefung(_zielkarte(Karte="D:\\karten\\k.md")))
    for feld in ("Klasse", "Skript", "Hash", "Begründung", "Rückgängig", "Abhaengigkeiten"):
        assert any(feld in f for f in ra.formpruefung(_admin(**{feld: None}))), feld
    assert any("Klasse" in f for f in ra.formpruefung(_admin(Klasse="irgendwas")))
    assert any("doppelt" in f for f in ra.formpruefung(_admin(_doppelt=["Hash"])))


@pytest.mark.parametrize("antrag_id", ["4980-Gross", "4980-", "abc-x", "4980_x", "4980-a b", "-x"])
def test_formpruefung_antrag_id_muster(antrag_id):
    assert any("Antrag-Id" in f for f in ra.formpruefung(_zielkarte(**{"Antrag-Id": antrag_id})))
    assert ra.formpruefung(_zielkarte(**{"Antrag-Id": "4980-ok-1"})) == []
    # falsche Ticket-Nummer
    assert any("Ticket" in f for f in ra.formpruefung(_zielkarte(), ticket=4981))
    assert ra.formpruefung(_zielkarte(), ticket=4980) == []


@pytest.mark.parametrize("ueber", [
    {"Skript": "eingang\\4980-t1\\skript.exe"},
    {"Skript": "eingang\\4980-t1\\skript.psm1"},
    {"Skript": "C:\\temp\\skript.ps1"},
    {"Skript": "eingang\\4999-x\\skript.ps1"},
    {"Hash": "a" * 63},
    {"Hash": "g" * 64},
    {"Abhaengigkeiten": "inst.msi sha256:abc"},
    {"Abhaengigkeiten": "..\\x.msi sha256:" + HEX},
])
def test_formpruefung_admin_skript_nur_ps1_und_hash(ueber):
    assert ra.formpruefung(_admin(**ueber)) != []
    assert ra.formpruefung(_admin(Abhaengigkeiten="inst.msi sha256:" + HEX + "; m.psm1 sha256:" + HEX)) == []


def _einreichen(tmp_path, monkeypatch, gh, **ueber):
    monkeypatch.setenv(ra.WURZEL_ENV, str(tmp_path / "w"))
    monkeypatch.setattr(ra, "gh_lauf", gh)
    monkeypatch.setenv("ORCA_AGENT_SESSION_ID", "sitzung-abc")
    quelle = tmp_path / "quelle"
    quelle.mkdir(exist_ok=True)
    (quelle / "mein.ps1").write_bytes(b"Write-Host 'hallo'\r\n")
    (quelle / "inst.msi").write_bytes(b"\x00\x01binaer")
    args = {"ticket": 4980, "art": "admin", "kennung": "t1", "gegenstand": "Paket installieren", "klasse": "paket",
            "skript": str(quelle / "mein.ps1"), "abhaengigkeiten": [str(quelle / "inst.msi")],
            "begruendung": "Werkzeug fehlt", "rueckgaengig": "winget uninstall"}
    args.update(ueber)
    return ra.einreichen(**args)


def test_einreichen_legt_eingang_an_und_postet_einmal(tmp_path, monkeypatch):
    gh = FakeGh()
    ergebnis = _einreichen(tmp_path, monkeypatch, gh)
    ordner = tmp_path / "w" / "eingang" / "4980-t1"
    assert (ordner / "skript.ps1").read_bytes() == b"Write-Host 'hallo'\r\n"
    assert (ordner / "inst.msi").read_bytes() == b"\x00\x01binaer"
    kommentare = gh.kommentare()
    assert len(kommentare) == 1
    text = kommentare[0]
    assert text.splitlines()[0] == "## Antrag an Review-Bot"
    assert text.rstrip().endswith("<!-- ks-sitzung sitzung-abc -->")
    # Hash vom Werkzeug selbst gerechnet, nicht vom Aufrufer
    skript_hash = hashlib.sha256(b"Write-Host 'hallo'\r\n").hexdigest()
    inst_hash = hashlib.sha256(b"\x00\x01binaer").hexdigest()
    felder = ra.antrag_parsen(text)
    assert felder["Hash"] == skript_hash
    assert felder["Abhaengigkeiten"] == f"inst.msi sha256:{inst_hash}"
    assert felder["Skript"] == "eingang\\4980-t1\\skript.ps1"
    assert ra.formpruefung(felder, 4980) == []
    # Label genau einmal gesetzt
    labels = [a for a, _ in gh.aufrufe if a[:2] == ["issue", "edit"]]
    assert len(labels) == 1 and "--add-label" in labels[0] and ra.LABEL in labels[0]
    assert ergebnis["antrag_id"] == "4980-t1" and ergebnis["url"] == URL


def test_einreichen_formfehler_ohne_netz(tmp_path, monkeypatch):
    gh = FakeGh()
    with pytest.raises(ra.AntragFehler) as e:
        _einreichen(tmp_path, monkeypatch, gh, kennung="Gross Schrift")
    assert any("Antrag-Id" in f for f in e.value.fehler)
    with pytest.raises(ra.AntragFehler):
        _einreichen(tmp_path, monkeypatch, gh, rueckgaengig=None)
    with pytest.raises(ra.AntragFehler) as e:
        _einreichen(tmp_path, monkeypatch, gh, skript=str(tmp_path / "quelle" / "mein.ps1.txt"))
    assert gh.aufrufe == []
    assert not (tmp_path / "w" / "eingang").exists()


def test_einreichen_bestehender_ordner_kein_ueberschreiben(tmp_path, monkeypatch):
    bestehend = tmp_path / "w" / "eingang" / "4980-t1"
    bestehend.mkdir(parents=True)
    (bestehend / "skript.ps1").write_bytes(b"ALT")
    gh = FakeGh()
    with pytest.raises(ra.AntragFehler) as e:
        _einreichen(tmp_path, monkeypatch, gh)
    assert any("existiert" in f for f in e.value.fehler)
    assert (bestehend / "skript.ps1").read_bytes() == b"ALT"
    assert gh.aufrufe == []


def test_einreichen_gh_fehler_raeumt_eigenen_ordner(tmp_path, monkeypatch):
    def kaputt(args, eingabe=None):
        raise ra.GhFehler("kein Netz")
    with pytest.raises(ra.GhFehler):
        _einreichen(tmp_path, monkeypatch, kaputt)
    assert not (tmp_path / "w" / "eingang" / "4980-t1").exists()


# Router-Entscheid 5i. Rückverfolgung: Bauplan Z. 158 S2 · „Eingereicht über `python scripts/review_antrag.py
# einreichen` (neu, B3), das auch das Skript in `eingang\` ablegt.“ (Label erst nach dem Kommentar)
def test_einreichen_setzt_label_nach_dem_kommentar_und_behaelt_eingang_bei_label_fehler(tmp_path, monkeypatch):
    gh = FakeGh()
    _einreichen(tmp_path, monkeypatch, gh)
    namen = [a[:2] for a, _ in gh.aufrufe]
    assert namen == [["issue", "comment"], ["issue", "edit"]]

    def label_kaputt(args, eingabe=None):
        if args[:2] == ["issue", "edit"]:
            raise ra.GhFehler("kein Netz")
        return URL + "\n"
    with pytest.raises(ra.GhFehler, match="gepostet.*Label"):
        _einreichen(tmp_path, monkeypatch, label_kaputt, kennung="t2")
    assert (tmp_path / "w" / "eingang" / "4980-t2" / "skript.ps1").is_file()  # Kommentar steht, Eingang bleibt


def _spur(w, aid, urteil, antrag_id=None):
    """Spur des Bots im geschützten Ordner (S5), wie sie der Arbeiter nach dem Entscheid-Kommentar schreibt."""
    datei = w / "stempel" / "entscheide" / f"{aid}.json"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(json.dumps({"antrag_id": antrag_id or aid, "urteil": urteil, "grund": None,
                                 "zeit": "2026-12-19T12:30:00Z", "kommentar_url": URL}), encoding="utf-8")


def _kommentar(body, nr):
    return {"body": body, "url": f"https://github.com/Hans-Henschel/kalter-stern/issues/7#issuecomment-{nr}"}


def test_offen_nur_ohne_bot_entscheid(tmp_path, monkeypatch, capsys):
    antrag_a = "## Antrag an Review-Bot\nArt: zielkarte\nAntrag-Id: 7-a\nGegenstand: x\nKarte: " + URL
    antrag_b = antrag_a.replace("7-a", "7-b")
    entscheid_a = "## Bot-Entscheid\nAntrag-Id: 7-a\nUrteil: freigegeben\nBegründung: ok"
    gh = FakeGh(issues=[
        {"number": 7, "comments": [_kommentar(antrag_a, 1), _kommentar(entscheid_a, 2), _kommentar(antrag_b, 3),
                                   _kommentar("irgendein Kommentar", 4)]},
        {"number": 8, "comments": [_kommentar("kein Antrag hier", 5)]},
    ])
    monkeypatch.setattr(ra, "gh_lauf", gh)
    monkeypatch.setenv(ra.WURZEL_ENV, str(tmp_path / "w"))
    # Ein Kommentar allein zählt nie (Router-Entscheid 5f); `freigegeben` gilt erst mit Spur UND Beleg (5a)
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["7-a", "7-b"]
    _spur(tmp_path / "w", "7-a", "freigegeben")
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["7-a", "7-b"]  # Spur ohne Beleg-Datei
    (tmp_path / "w" / "abnahmen").mkdir(parents=True)
    (tmp_path / "w" / "abnahmen" / "7-a.json").write_text("{}", encoding="utf-8")
    gh.aufrufe.clear()
    offen = ra.offene_antraege()
    assert [a["antrag_id"] for a in offen] == ["7-b"]
    assert offen[0]["ticket"] == 7 and offen[0]["kommentar_url"].endswith("issuecomment-3")
    assert offen[0]["felder"]["Art"] == "zielkarte"
    # genau eine gh-Abfrage (Tor-Grenze: höchstens zwei)
    assert len(gh.aufrufe) == 1
    assert ra.main(["offen"]) == 0
    assert "7-b" in capsys.readouterr().out


# R9: Ab 100 Kommentaren in der Sammel-Abfrage alle Kommentare einzeln nachlesen.
def test_offen_liest_lange_tickets_vollstaendig(tmp_path, monkeypatch):
    monkeypatch.setenv(ra.WURZEL_ENV, str(tmp_path / "w"))
    antrag = "## Antrag an Review-Bot\nArt: zielkarte\nAntrag-Id: 7-spaet\nGegenstand: x\nKarte: " + URL
    kommentare = [_kommentar("kein Antrag", nr) for nr in range(1, 118)]
    kommentare.append(_kommentar(antrag, 118))
    gh = FakeGh(issues=[{"number": 7, "comments": kommentare}])
    monkeypatch.setattr(ra, "gh_lauf", gh)

    offen = ra.offene_antraege()
    assert [a["antrag_id"] for a in offen] == ["7-spaet"]
    assert offen[0]["ticket"] == 7
    assert offen[0]["kommentar_url"].endswith("issuecomment-118")
    assert len(gh.aufrufe) == 2
    assert gh.aufrufe[0][0][:2] == ["issue", "list"]
    assert gh.aufrufe[1] == (["issue", "view", "7", "--repo", ra.REPO, "--json", "comments"], None)

    # 99 Kommentare kosten keine zweite Abfrage; der sichtbare Antrag bleibt auffindbar.
    gh.issues[0]["comments"] = kommentare[:98] + [kommentare[-1]]
    gh.aufrufe.clear()
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["7-spaet"]
    assert len(gh.aufrufe) == 1
    assert gh.aufrufe[0][0][:2] == ["issue", "list"]


def test_offen_antrag_ohne_gueltige_id_bekommt_abgeleitete_id(tmp_path, monkeypatch):
    monkeypatch.setenv(ra.WURZEL_ENV, str(tmp_path / "w"))
    kaputt = "## Antrag an Review-Bot\nArt: admin\nGegenstand: x"
    gh = FakeGh(issues=[{"number": 7, "comments": [_kommentar(kaputt, 9)]}])
    monkeypatch.setattr(ra, "gh_lauf", gh)
    offen = ra.offene_antraege()
    assert [a["antrag_id"] for a in offen] == ["7-kommentar-9"]
    _spur(tmp_path / "w", "7-kommentar-9", "form-rueckweisung")
    assert ra.offene_antraege() == []


# Router-Entscheid 5f. Rückverfolgung: Bauplan Z. 158 S2 · „Antrag: Ticket-Kommentar mit der ersten Zeile
# `## Antrag an Review-Bot`“ (offen bleibt ein Antrag, den nur ein Sitzungs-Kommentar „entschieden“ nennt)
def test_sitzungs_kommentar_mit_kopf_bot_entscheid_laesst_antrag_offen(tmp_path, monkeypatch):
    monkeypatch.setenv(ra.WURZEL_ENV, str(tmp_path / "w"))
    antrag = "## Antrag an Review-Bot\nArt: zielkarte\nAntrag-Id: 7-a\nGegenstand: x\nKarte: " + URL
    falsch = "## Bot-Entscheid\nAntrag-Id: 7-a\nUrteil: liegen-gelassen\nGrund: x2\nBegründung: von der Sitzung"
    monkeypatch.setattr(ra, "gh_lauf", FakeGh(issues=[
        {"number": 7, "comments": [_kommentar(antrag, 1), _kommentar(falsch, 2)]}]))
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["7-a"]
    # eine Spur mit fremder Id oder unlesbarem Inhalt erledigt nichts
    _spur(tmp_path / "w", "7-a", "liegen-gelassen", antrag_id="7-b")
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["7-a"]
    ra.entscheid_datei("7-a").write_text("{kaputt", encoding="utf-8")
    assert [a["antrag_id"] for a in ra.offene_antraege()] == ["7-a"]
    _spur(tmp_path / "w", "7-a", "liegen-gelassen")
    assert ra.offene_antraege() == []


# Router-Entscheid 5g. Rückverfolgung: Bauplan Z. 126 Beispiel 4 · „Gegeben ein Antrag ist unvollständig oder
# formwidrig, wenn der Bot ihn liest, dann geht er als Form-Rückweisung an die Sitzung zurück“
@pytest.mark.parametrize("karte", [URL.replace("https://", "HTTPS://"), URL.replace("https://", "Https://")])
def test_karten_link_ohne_gross_kleinschreibung(karte):
    assert ra.formpruefung(_zielkarte(Karte=karte)) == []
    assert ra.KARTE_LINK_RE.fullmatch(karte) is not None
    assert any("Link" in f for f in ra.formpruefung(_zielkarte(Karte="HTTP://github.com/Hans-Henschel/x/issues/1")))


# Router-Entscheid 5k. Rückverfolgung: Bauplan Z. 126 Beispiel 4 · „Gegeben ein Antrag ist unvollständig oder
# formwidrig, wenn der Bot ihn liest, dann geht er als Form-Rückweisung an die Sitzung zurück“
@pytest.mark.parametrize("name", ["C:datei", "..\\x", "a/b", "CON", "nul.txt", "COM1.ps1", "a..b", "datei.", "-x",
                                  "a b", "x" * 101])
def test_dateiname_positivliste_lehnt_gefaehrliche_namen_ab(name):
    assert ra.dateiname_fehler(name) is not None
    f = ra.formpruefung(_admin(Abhaengigkeiten=f"{name} sha256:{HEX}"), 4980)
    assert f and not any("Dateiname" not in x and "Abhaengigkeiten" not in x for x in f)


@pytest.mark.parametrize("name", ["inst.msi", "Hilfe-1_a.psm1", "x"])
def test_dateiname_positivliste_laesst_schlichte_namen_zu(name):
    assert ra.dateiname_fehler(name) is None
    assert ra.formpruefung(_admin(Abhaengigkeiten=f"{name} sha256:{HEX}"), 4980) == []


def test_einreichen_lehnt_reservierten_abhaengigkeitsnamen_ohne_netz(tmp_path, monkeypatch):
    skript = tmp_path / "s.ps1"
    skript.write_bytes(b"x")
    dep = tmp_path / "NUL.txt"
    dep.write_bytes(b"y")
    gh = FakeGh()
    monkeypatch.setattr(ra, "gh_lauf", gh)
    with pytest.raises(ra.AntragFehler):
        ra.einreichen(ticket=4980, art="admin", kennung="t1", gegenstand="g", klasse="paket", skript=str(skript),
                      abhaengigkeiten=[str(dep)], begruendung="b", rueckgaengig="r", wurzel_pfad=tmp_path / "w")
    assert gh.aufrufe == [] and not (tmp_path / "w" / "eingang" / "4980-t1").exists()
