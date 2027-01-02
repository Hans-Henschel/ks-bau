"""Beispiel-Tests B2 (SYS-REVIEWBOT-01: Schalter vertretung und Bot-Abnahme).

Geschrieben vor dem Bau gegen die feste Schnittstelle von
`scripts/vertretung_schalter.py` (Bauplan B2, S1-S6, E1/E2, Beispiele 1-5).

Rot bis der Bauer das Modul gebaut hat: KEIN Import auf Modulebene, damit
pytest die fuenf Tests sammelt und jeder einzeln fehlschlaegt (nicht
Sammelfehler, nicht uebersprungen). Nur tmp_path, kein Netz, keine echte UAC,
kein Konto. Besitzer, Reparse-Punkt und Link-Zahl kommen ueber ein
`oeffne`-Doppel (NamedTuple OffeneDatei); das echte Konto `ks-review` und die
echte Windows-ACL prueft erst die Probe in B5 E2.

Konsumenten-Ebene (Beispiele 1, 2, 5): zusaetzlich die echte Kartenpruefung
`kontra.treue_ersatzgrundlage(text)` mit der Zeile
`**Vom Review-Bot abgenommen am JJJJ-MM-TT** · Beleg <Kommentar-Link>`
(statt der Hans-Zeile); `karte_sha12` kommt aus
`vertretung_schalter.karte_sha12(block)`; der Standard-Handle-Leser
`oeffne_standard` wird per monkeypatch ersetzt, die Schalter-Wurzel per
`KS_FREIGABE_WURZEL`.

Beleg-Datei `abnahmen/<antrag-id>.json`:
{"version":1,"antrag_id","ticket","zeit","kommentar_url","karte_sha12"}
Schalter-Datei `vertretung.json`:
{"version":1,"verlauf":[{"zeit":"<ISO, UTC>","stand":"an|aus"}]}
Stand zu einer Zeit t = letzter Eintrag bis t; kein Eintrag davor, fehlende
oder unlesbare Datei = `aus`. Eine fruehere Unlesbarkeit ist im Nachhinein
nicht beobachtbar; massgeblich ist der Verlauf (Bauplan S5).
Betriebssperre im `belege_ordner` (Standard `docs/belege/4928-reviewbot/`):
`VORHER_DATEI` = "vorher_messung.jsonl" (mindestens eine JSON-Zeile),
`PROBE_DATEI`  = "probe_protokoll.json" (alle fuenf Ergebnisse "bestanden").
"""
import importlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

WURZEL_REPO = Path(__file__).resolve().parents[1]
SKRIPTE = WURZEL_REPO / "scripts"

BOT_KONTO_ERWARTET = "ks-review"
KOMMENTAR_URL = "https://github.com/Hans-Henschel/kalter-stern/issues/4928#issuecomment-900001"
KOMMENTAR_URL_2 = "https://github.com/Hans-Henschel/kalter-stern/issues/4928#issuecomment-900002"
KARTE_SHA12_FALSCH = "000000000000"

# Heutige Meldung ohne Abnahme-Zeile (scripts/kontra.py, treue_ersatzgrundlage);
# eine ungueltige Bot-Zeile muss genauso enden.
OHNE_ABNAHME_HEUTE = (
    "Kein Konzept: Ziel-Karte nicht von Hans abgenommen — keine Prüfung "
    "(braucht genau ein Konzept oder abgenommene Ziel-Karte)."
)
HANS_ABNAHME_ZEILE = "**Von Hans abgenommen am 2026-12-18**"

VORHER_DATEI_ERWARTET = "vorher_messung.jsonl"
PROBE_DATEI_ERWARTET = "probe_protokoll.json"
PROBE_ERGEBNISSE_BESTANDEN = {
    "a": "bestanden",
    "b": "bestanden",
    "c": "bestanden",
    "d": "bestanden",
    "e": "bestanden",
}


def _modul(monkeypatch):
    # Kein Import auf Modulebene: solange scripts/vertretung_schalter.py fehlt,
    # soll pytest sammeln und jeder Test einzeln rot zeigen (nicht Sammelfehler).
    monkeypatch.syspath_prepend(str(SKRIPTE))
    return importlib.import_module("vertretung_schalter")


def _iso(zeit):
    return zeit.strftime("%Y-%m-%dT%H:%M:%SZ")


def _utc(stunde, minute=0):
    return datetime(2026, 12, 20, stunde, minute, tzinfo=timezone.utc)


def _schalter_datei(wurzel, verlauf):
    wurzel.mkdir(parents=True, exist_ok=True)
    pfad = wurzel / "vertretung.json"
    daten = {"version": 1, "verlauf": verlauf}
    pfad.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")
    return pfad


def _beleg_bytes(antrag_id, ticket, zeit, kommentar_url, karte_sha12):
    daten = {
        "version": 1,
        "antrag_id": antrag_id,
        "ticket": ticket,
        "zeit": _iso(zeit),
        "kommentar_url": kommentar_url,
        "karte_sha12": karte_sha12,
    }
    return json.dumps(daten, ensure_ascii=False).encode("utf-8")


def _beleg_ablegen(wurzel, antrag_id, inhalt):
    ordner = wurzel / "abnahmen"
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / (antrag_id + ".json")
    pfad.write_bytes(inhalt)
    return pfad


def _bot_abnahme_zeile(kommentar_url):
    return (
        "**Vom Review-Bot abgenommen am 2026-12-20** · Beleg "
        + kommentar_url
    )


def _hauptplan_text(abnahme_zeile):
    # Hauptplan-Text mit Ziel-Karte und Kernziel im Wortlaut; der Block reicht
    # von nach `## Ziel-Karte` bis vor die naechste `## `-Sektion.
    return (
        "# BAUPLAN — HAUPT\n\n"
        "## Ziel-Karte\n\n"
        + abnahme_zeile
        + "\n\n"
        "| Feld | Inhalt |\n|---|---|\n"
        "| **Wer tut danach was anders** | Hans liest eine Zahl ab |\n"
        "| **Woran gemessen** | Wartestunden |\n"
        "| **Ausgangswert** | 4 |\n"
        "| **Prüftermin** | 2027-01-31 |\n"
        "| **Versuchsobjekt** | keins |\n"
        "| **Kernziele** | Z1 unten |\n\n"
        "- **Z1 — Test:** *„Test.\"*\n\n"
        "## Vision-Anker\n\nIn einem Satz: Test.\n"
    )


def _karte_block(text):
    # Dieselbe Abgrenzung wie kontra.treue_ersatzgrundlage: HTML-Kommentare und
    # Code-Zaeune entfernen, dann den Block aus EINER Quelle holen.
    import gate_vorflug

    sauber = gate_vorflug._HTML_KOMMENTAR_RE.sub(
        "", gate_vorflug._text_ohne_code_fences(text)
    )
    block = gate_vorflug._ziel_karte_block(sauber)
    assert block is not None, "Testtext traegt keinen Ziel-Karten-Block"
    return block


def _karte_sha12(modul, block):
    sha = modul.karte_sha12(block)
    assert isinstance(sha, str) and len(sha) == 12, "karte_sha12 muss 12 Zeichen liefern"
    # Zeilenenden normalisiert (Bauplan S4): LF und CRLF desselben Blocks
    # tragen denselben Abdruck.
    assert modul.karte_sha12(block.replace("\n", "\r\n")) == sha, (
        "karte_sha12 muss Zeilenenden normalisieren"
    )
    # Ein geaenderter Block traegt einen anderen Abdruck (keine Konstante).
    assert modul.karte_sha12(block + "\n- **Z9 — Zusatz:** geaendert\n") != sha
    return sha


def _beleg_zu_text(modul, wurzel, antrag_id, zeit, text, kommentar_url):
    block = _karte_block(text)
    sha = _karte_sha12(modul, block)
    inhalt = _beleg_bytes(antrag_id, 4928, zeit, kommentar_url, sha)
    _beleg_ablegen(wurzel, antrag_id, inhalt)
    return block, sha, inhalt


def _erwarte_heute_ohne_abnahme(text):
    import kontra

    with pytest.raises(kontra.KontraFehler) as fehler:
        kontra.treue_ersatzgrundlage(text)
    assert str(fehler.value) == OHNE_ABNAHME_HEUTE


def _oeffne_doppel(modul, inhalt, besitzer, *, reparse=False, links=1):
    # Doppel an der Systemgrenze Handle: liefert Inhalt, Besitzer, Reparse-Punkt
    # und Link-Zahl, wie es das echte Oeffnen am Handle taete.
    def oeffne(pfad):
        return modul.OffeneDatei(
            inhalt=inhalt, besitzer=besitzer, reparse=reparse, links=links
        )

    return oeffne


def _oeffne_standard_setzen(
    monkeypatch, modul, inhalt, besitzer, *, reparse=False, links=1
):
    monkeypatch.setattr(
        modul,
        "oeffne_standard",
        _oeffne_doppel(modul, inhalt, besitzer, reparse=reparse, links=links),
    )


def _vorher_messung_ablegen(belege, vorher_datei):
    belege.mkdir(parents=True, exist_ok=True)
    zeile = {
        "woche": "2026-W50",
        "grund": "zielkarte",
        "stunden": 5,
        "faelle": 1,
        "offen": 0,
    }
    (belege / vorher_datei).write_text(
        json.dumps(zeile, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def _probe_protokoll_ablegen(belege, probe_datei, ergebnisse):
    belege.mkdir(parents=True, exist_ok=True)
    daten = {"version": 1, "ergebnisse": ergebnisse}
    (belege / probe_datei).write_text(
        json.dumps(daten, ensure_ascii=False), encoding="utf-8"
    )


def test_beispiel_1_entstehung_bei_aus_gilt_nicht_auch_wenn_jetzt_an(tmp_path, monkeypatch):
    """Bauplan B2 Beispiel 1.

    Gegeben der Schalter war bei der Entstehung einer Bot-Abnahme aus oder
    nicht lesbar, wenn die Karte geprueft wird, dann gilt die Abnahme nicht,
    auch wenn der Schalter inzwischen an ist, und die Halte gelten wie heute.

    Geprueft wird die zeitliche Folge: (a) Entstehung bei `aus`, jetzt `an`;
    (b) kein Eintrag vor der Entstehung (= `aus`), spaeter `an`. Die Grenze:
    eine fruehere Unlesbarkeit ist im Nachhinein nicht beobachtbar,
    massgeblich ist der Verlauf (Bauplan S5); den Fall einer heute unlesbaren
    Schalter-Datei prueft Beispiel 2 (d).
    """
    m = _modul(monkeypatch)
    t_aus = _utc(9)
    t_beleg = _utc(9, 30)
    t_an = _utc(11)
    t_jetzt = _utc(12)

    # (a) Entstehung lag bei Schalter aus, inzwischen steht er an.
    wurzel = tmp_path / "freigabe_aus"
    _schalter_datei(
        wurzel,
        [
            {"zeit": _iso(t_aus), "stand": "aus"},
            {"zeit": _iso(t_an), "stand": "an"},
        ],
    )
    text = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL))
    block, sha, inhalt = _beleg_zu_text(
        m, wurzel, "1-abc", t_beleg, text, KOMMENTAR_URL
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel))
    _oeffne_standard_setzen(monkeypatch, m, inhalt, BOT_KONTO_ERWARTET)
    oeffne = _oeffne_doppel(m, inhalt, BOT_KONTO_ERWARTET)

    assert m.stand_zu(t_beleg, wurzel=wurzel) == "aus"
    assert m.stand_zu(t_jetzt, wurzel=wurzel) == "an"
    assert m.stand_zu(t_jetzt) == "an", "Umgebungs-Wurzel gilt"
    assert (
        m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne) is False
    )
    # Echte Kartenpruefung: die Bot-Zeile gilt nicht; Meldung wie heute ohne
    # Abnahme-Zeile.
    _erwarte_heute_ohne_abnahme(text)

    # (b) Kein Eintrag vor der Entstehung (= aus), spaeter an: der einzige
    # Eintrag liegt NACH der Entstehung.
    wurzel_vor = tmp_path / "freigabe_vor"
    _schalter_datei(
        wurzel_vor,
        [
            {"zeit": _iso(t_an), "stand": "an"},
        ],
    )
    t_vor = _utc(8)
    text_vor = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL_2))
    _block_vor, sha_vor, inhalt_vor = _beleg_zu_text(
        m, wurzel_vor, "1-vor", t_vor, text_vor, KOMMENTAR_URL_2
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_vor))
    _oeffne_standard_setzen(monkeypatch, m, inhalt_vor, BOT_KONTO_ERWARTET)
    oeffne_vor = _oeffne_doppel(m, inhalt_vor, BOT_KONTO_ERWARTET)

    assert m.stand_zu(t_vor, wurzel=wurzel_vor) == "aus"
    assert m.stand_zu(t_jetzt, wurzel=wurzel_vor) == "an"
    assert (
        m.bot_abnahme_gilt(
            KOMMENTAR_URL_2, sha_vor, wurzel=wurzel_vor, oeffne=oeffne_vor
        )
        is False
    )
    _erwarte_heute_ohne_abnahme(text_vor)


def test_beispiel_2_entstehung_bei_an_gilt_auch_wenn_jetzt_aus(tmp_path, monkeypatch):
    """Bauplan B2 Beispiel 2.

    Gegeben der Schalter war an und der Bot hat mit Beleg des Bot-Kontos
    abgenommen, wenn die Karte geprueft wird, dann gilt sie, auch wenn der
    Schalter inzwischen aus ist; war er bei der Entstehung der Abnahme aus
    oder unlesbar, gilt sie nicht, auch wenn er spaeter an geht.

    (a) Entstehung bei `an`, jetzt `aus` -> gilt (Funktion und echte
    Kartenpruefung). (b) Entstehung bei `aus`, spaeter `an` -> gilt nicht.
    (c) kein Eintrag vor der Entstehung (= `aus`), spaeter `an` -> gilt nicht.
    (d) heute unlesbare Schalter-Datei -> `aus`, gilt nicht (geprueft ist
    gegenwaertige Unlesbarkeit fail-closed; eine fruehere Unlesbarkeit ist im
    Nachhinein nicht beobachtbar, massgeblich ist der Verlauf, Bauplan S5).
    (e) fehlende Schalter-Datei -> `aus`, gilt nicht.
    Regressionsfall: die Hans-Zeile gilt unveraendert.
    """
    m = _modul(monkeypatch)
    assert m.BOT_KONTO == BOT_KONTO_ERWARTET
    t_aus = _utc(8)
    t_an = _utc(9)
    t_beleg = _utc(10)
    t_wieder_aus = _utc(12)

    # (a) Entstehung bei an, jetzt aus: gilt.
    wurzel = tmp_path / "freigabe_an"
    _schalter_datei(
        wurzel,
        [
            {"zeit": _iso(t_aus), "stand": "aus"},
            {"zeit": _iso(t_an), "stand": "an"},
            {"zeit": _iso(t_wieder_aus), "stand": "aus"},
        ],
    )
    text = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL))
    block, sha, inhalt = _beleg_zu_text(
        m, wurzel, "2-abc", t_beleg, text, KOMMENTAR_URL
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel))
    _oeffne_standard_setzen(monkeypatch, m, inhalt, BOT_KONTO_ERWARTET)
    oeffne = _oeffne_doppel(m, inhalt, BOT_KONTO_ERWARTET)

    assert m.stand_zu(t_beleg, wurzel=wurzel) == "an"
    assert m.stand_zu(t_wieder_aus, wurzel=wurzel) == "aus"
    assert m.stand_zu(t_wieder_aus) == "aus", "Umgebungs-Wurzel gilt"
    gefunden = m.beleg_finden(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne)
    assert gefunden is not None
    assert gefunden["antrag_id"] == "2-abc"
    assert gefunden["karte_sha12"] == sha
    assert (
        m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne) is True
    )
    import kontra

    ergebnis = kontra.treue_ersatzgrundlage(text)
    assert ergebnis == block.strip() + "\n"
    assert _bot_abnahme_zeile(KOMMENTAR_URL) in ergebnis

    # Regressionsfall: Hans-Zeile gilt unveraendert, ohne Schalter/Beleg-Zugriff.
    monkeypatch.delenv("KS_FREIGABE_WURZEL", raising=False)

    def nie_oeffnen(pfad):
        raise AssertionError("Hans-Zeile darf keinen Beleg oeffnen: " + str(pfad))

    monkeypatch.setattr(m, "oeffne_standard", nie_oeffnen)
    hans_text = _hauptplan_text(HANS_ABNAHME_ZEILE)
    hans_block = _karte_block(hans_text)
    assert kontra.treue_ersatzgrundlage(hans_text) == hans_block.strip() + "\n"

    # (b) Entstehung bei aus, spaeter an: gilt nicht.
    wurzel_aus = tmp_path / "freigabe_aus_dann_an"
    _schalter_datei(
        wurzel_aus,
        [
            {"zeit": _iso(t_aus), "stand": "aus"},
            {"zeit": _iso(t_an), "stand": "an"},
        ],
    )
    t_beleg_aus = _utc(8, 30)
    text_aus = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL_2))
    _b, sha_aus, inhalt_aus = _beleg_zu_text(
        m, wurzel_aus, "2-aus", t_beleg_aus, text_aus, KOMMENTAR_URL_2
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_aus))
    _oeffne_standard_setzen(monkeypatch, m, inhalt_aus, BOT_KONTO_ERWARTET)
    oeffne_aus = _oeffne_doppel(m, inhalt_aus, BOT_KONTO_ERWARTET)

    assert m.stand_zu(t_beleg_aus, wurzel=wurzel_aus) == "aus"
    assert m.stand_zu(t_an, wurzel=wurzel_aus) == "an"
    assert (
        m.bot_abnahme_gilt(
            KOMMENTAR_URL_2, sha_aus, wurzel=wurzel_aus, oeffne=oeffne_aus
        )
        is False
    )
    _erwarte_heute_ohne_abnahme(text_aus)

    # (c) Kein Eintrag vor der Entstehung (= aus), spaeter an: gilt nicht.
    # Der einzige Eintrag (`an`) liegt NACH der Entstehung (t_beleg 10:00,
    # t_wieder_aus 12:00); bis t_beleg gibt es keinen Eintrag.
    wurzel_kein_eintrag = tmp_path / "freigabe_kein_eintrag"
    _schalter_datei(
        wurzel_kein_eintrag,
        [
            {"zeit": _iso(t_wieder_aus), "stand": "an"},
        ],
    )
    text_kein = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL))
    _b, sha_kein, inhalt_kein = _beleg_zu_text(
        m, wurzel_kein_eintrag, "2-kein", t_beleg, text_kein, KOMMENTAR_URL
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_kein_eintrag))
    _oeffne_standard_setzen(monkeypatch, m, inhalt_kein, BOT_KONTO_ERWARTET)
    oeffne_kein = _oeffne_doppel(m, inhalt_kein, BOT_KONTO_ERWARTET)

    assert m.stand_zu(t_beleg, wurzel=wurzel_kein_eintrag) == "aus"
    assert m.stand_zu(t_wieder_aus, wurzel=wurzel_kein_eintrag) == "an"
    assert (
        m.bot_abnahme_gilt(
            KOMMENTAR_URL, sha_kein, wurzel=wurzel_kein_eintrag, oeffne=oeffne_kein
        )
        is False
    )
    _erwarte_heute_ohne_abnahme(text_kein)

    # (d) Schalter-Datei heute unlesbar = aus, gilt nicht.
    wurzel_kaputt = tmp_path / "freigabe_kaputt"
    wurzel_kaputt.mkdir(parents=True, exist_ok=True)
    (wurzel_kaputt / "vertretung.json").write_text("{kaputt", encoding="utf-8")
    text_kaputt = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL))
    _b, sha_kaputt, inhalt_kaputt = _beleg_zu_text(
        m, wurzel_kaputt, "2-kaputt", t_beleg, text_kaputt, KOMMENTAR_URL
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_kaputt))
    _oeffne_standard_setzen(monkeypatch, m, inhalt_kaputt, BOT_KONTO_ERWARTET)
    oeffne_kaputt = _oeffne_doppel(m, inhalt_kaputt, BOT_KONTO_ERWARTET)
    assert m.stand_zu(t_beleg, wurzel=wurzel_kaputt) == "aus"
    assert (
        m.bot_abnahme_gilt(
            KOMMENTAR_URL, sha_kaputt, wurzel=wurzel_kaputt, oeffne=oeffne_kaputt
        )
        is False
    )
    _erwarte_heute_ohne_abnahme(text_kaputt)

    # (e) Schalter-Datei fehlt = aus, gilt nicht.
    wurzel_leer = tmp_path / "freigabe_ohne_datei"
    wurzel_leer.mkdir(parents=True, exist_ok=True)
    text_leer = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL_2))
    _b, sha_leer, inhalt_leer = _beleg_zu_text(
        m, wurzel_leer, "2-fehlend", t_beleg, text_leer, KOMMENTAR_URL_2
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_leer))
    _oeffne_standard_setzen(monkeypatch, m, inhalt_leer, BOT_KONTO_ERWARTET)
    oeffne_leer = _oeffne_doppel(m, inhalt_leer, BOT_KONTO_ERWARTET)
    assert m.stand_zu(t_beleg, wurzel=wurzel_leer) == "aus"
    assert (
        m.bot_abnahme_gilt(
            KOMMENTAR_URL_2, sha_leer, wurzel=wurzel_leer, oeffne=oeffne_leer
        )
        is False
    )
    _erwarte_heute_ohne_abnahme(text_leer)


def test_beispiel_3_ohne_bestaetigte_rueckfrage_datei_unveraendert(tmp_path, monkeypatch):
    """Bauplan B2 Beispiel 3.

    Gegeben eine Sitzung versucht, den Schalter selbst zu stellen, wenn sie
    den Befehl aufruft, dann scheitert sie an der Windows-Rueckfrage, die nur
    Du bestaetigen kannst, und die Datei bleibt unveraendert.

    Geprueft wird der testbare Kern: die Rueckfrage (uac) wird gestellt, ohne
    Bestaetigung bricht der Befehl mit Exit != 0 ab und die Datei bleibt
    byte-gleich. Die echte Windows-Rueckfrage/Secure Desktop (nur Hans) traegt
    die Probe B5 E2.

    Richtung `aus` (nicht `an`): `an` scheitert ohne Vorher-Messung/Probe schon
    an der Betriebssperre (Beispiel 4), dann waere die abgelehnte Rueckfrage
    nicht der Grund des Scheiterns. `aus` traegt keine Betriebssperre.
    KS_FREIGABE_WURZEL zeigt auf die Test-Wurzel, damit die gepruefte Datei
    dieselbe ist, die der Befehl liest und schreiben wuerde.
    """
    m = _modul(monkeypatch)
    wurzel = tmp_path / "freigabe"
    t_an = _utc(9)
    t_jetzt = _utc(12)
    pfad = _schalter_datei(wurzel, [{"zeit": _iso(t_an), "stand": "an"}])
    vorher = pfad.read_bytes()
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel))
    assert m.stand_zu(t_jetzt) == "an", "Befehl und Pruefung muessen dieselbe Datei sehen"

    aufrufe = []

    def uac_abgelehnt(stand, skript):
        aufrufe.append((stand, skript))
        return False

    rc = m.main(["aus"], uac=uac_abgelehnt, belege_ordner=tmp_path / "belege")
    assert rc != 0
    assert aufrufe, "die Windows-Rueckfrage (uac) wurde nicht aufgerufen"
    assert pfad.read_bytes() == vorher
    assert m.stand_zu(t_jetzt) == "an"


def test_beispiel_4_an_verweigert_ohne_vorher_messung_oder_probe(tmp_path, monkeypatch):
    """Bauplan B2 Beispiel 4.

    Gegeben die Vorher-Messung oder die Probe des Bot-Kontos fehlt, wenn Du
    den Schalter anstellen willst, dann verweigert der Befehl das.

    Drei Faelle: (1) nur die Vorher-Messung fehlt (Probe bestanden),
    (2) nur die Probe fehlt bzw. ist nicht bestanden (Vorher-Messung da),
    (3) beide fehlen. In jedem Fall verweigert `an` und die Rueckfrage darf
    gar nicht erst gestellt werden; KS_FREIGABE_WURZEL zeigt auf die
    Test-Wurzel, damit die gepruefte Datei die des Befehls ist.

    Gegenprobe: liegen beide Belege vor (Vorher-Messung und bestandene Probe),
    geht `an` bis zur Rueckfrage (uac wird gerufen und abgelehnt -> Exit != 0,
    Datei unveraendert). So faellt ein Befehl auf, der `an` immer verweigert,
    ohne die Rueckfrage zu stellen.
    """
    m = _modul(monkeypatch)
    assert m.VORHER_DATEI == VORHER_DATEI_ERWARTET
    assert m.PROBE_DATEI == PROBE_DATEI_ERWARTET
    t_aus = _utc(9)
    t_jetzt = _utc(12)
    # Fall 1 fuehrt die Vorher-Messung absichtlich NICHT an (vorher_art "keiner")
    # und legt dafuer das bestandene Probe-Protokoll ab; Fall 2 umgekehrt mit
    # fehlender bzw. nicht bestandener Probe.
    faelle = [
        ("nur_vorher_fehlt", "keiner", ["probe_bestanden"]),
        ("nur_probe_fehlt", "vorher", ["probe_fehlt", "probe_nicht_bestanden"]),
        ("beide_fehlen", "keiner", ["keiner"]),
    ]
    for name, vorher_art, probe_arten in faelle:
        for probe_art in probe_arten:
            fall = name + "__" + probe_art
            wurzel = tmp_path / ("freigabe_" + fall)
            belege = tmp_path / ("belege_" + fall)
            belege.mkdir(parents=True, exist_ok=True)
            pfad = _schalter_datei(wurzel, [{"zeit": _iso(t_aus), "stand": "aus"}])
            vorher_bytes = pfad.read_bytes()
            if vorher_art == "vorher":
                _vorher_messung_ablegen(belege, m.VORHER_DATEI)
                assert (belege / m.VORHER_DATEI).exists(), "Fall " + fall
            else:
                assert not (belege / m.VORHER_DATEI).exists(), "Fall " + fall
            if probe_art == "probe_bestanden":
                _probe_protokoll_ablegen(
                    belege, m.PROBE_DATEI, dict(PROBE_ERGEBNISSE_BESTANDEN)
                )
                assert (belege / m.PROBE_DATEI).exists(), "Fall " + fall
            elif probe_art == "probe_nicht_bestanden":
                ergebnisse = dict(PROBE_ERGEBNISSE_BESTANDEN)
                ergebnisse["d"] = "fehlgeschlagen"
                _probe_protokoll_ablegen(belege, m.PROBE_DATEI, ergebnisse)
                assert (belege / m.PROBE_DATEI).exists(), "Fall " + fall
            elif probe_art in ("probe_fehlt", "keiner"):
                assert not (belege / m.PROBE_DATEI).exists(), "Fall " + fall
            monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel))
            aufrufe = []

            def uac(stand, skript):
                aufrufe.append((stand, skript))
                return True

            rc = m.main(["an"], uac=uac, belege_ordner=belege)
            assert rc != 0, "Fall " + fall + ": an haette verweigert werden muessen"
            assert aufrufe == [], (
                "Fall "
                + fall
                + ": UAC-Rueckfrage darf bei fehlender Messung/Probe nicht gestellt werden"
            )
            assert m.stand_zu(t_jetzt) == "aus", "Fall " + fall
            assert pfad.read_bytes() == vorher_bytes, "Fall " + fall

    # Gegenprobe: beide Belege liegen vor -> `an` stellt die Rueckfrage.
    wurzel_ok = tmp_path / "freigabe_beide_da"
    belege_ok = tmp_path / "belege_beide_da"
    belege_ok.mkdir(parents=True, exist_ok=True)
    pfad_ok = _schalter_datei(wurzel_ok, [{"zeit": _iso(t_aus), "stand": "aus"}])
    vorher_ok = pfad_ok.read_bytes()
    _vorher_messung_ablegen(belege_ok, m.VORHER_DATEI)
    _probe_protokoll_ablegen(
        belege_ok, m.PROBE_DATEI, dict(PROBE_ERGEBNISSE_BESTANDEN)
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_ok))
    aufrufe_ok = []

    def uac_abgelehnt_ok(stand, skript):
        aufrufe_ok.append((stand, skript))
        return False

    rc_ok = m.main(["an"], uac=uac_abgelehnt_ok, belege_ordner=belege_ok)
    assert rc_ok != 0, "abgelehnte Rueckfrage darf nicht als Erfolg gelten"
    assert aufrufe_ok, (
        "mit Vorher-Messung und bestandener Probe muss die Rueckfrage gestellt werden"
    )
    assert pfad_ok.read_bytes() == vorher_ok
    assert m.stand_zu(t_jetzt) == "aus"


def test_beispiel_5_kommentar_ohne_beleg_gilt_nicht(tmp_path, monkeypatch):
    """Bauplan B2 Beispiel 5.

    Gegeben eine Sitzung schreibt einen Kommentar, der wie ein Bot-Entscheid
    aussieht, und traegt eine Abnahme-Zeile ein, wenn die Karte geprueft wird,
    dann gilt sie nicht, weil der Beleg des Bot-Kontos fehlt.

    (a) keine Beleg-Datei in abnahmen/ -> gilt nicht, Funktion und echte
    Kartenpruefung. (b) Beleg-Datei da, Besitzer Hans' Konto -> gilt nicht
    (Funktion und Kartenpruefung); Reparse-Punkt, Link-Zahl 2 und fremde
    karte_sha12 gelten nicht; Gegenprobe Bot-Konto/sauberes Handle -> gilt
    (kein immer-False-Test).
    """
    m = _modul(monkeypatch)
    assert m.BOT_KONTO == BOT_KONTO_ERWARTET
    t_an = _utc(9)
    t_beleg = _utc(10)

    # (a) Der Kommentar ist da, aber keine Beleg-Datei in abnahmen/.
    wurzel_ohne = tmp_path / "freigabe_ohne_beleg"
    _schalter_datei(wurzel_ohne, [{"zeit": _iso(t_an), "stand": "an"}])
    (wurzel_ohne / "abnahmen").mkdir(parents=True, exist_ok=True)
    text_ohne = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL))
    sha_ohne = _karte_sha12(m, _karte_block(text_ohne))
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel_ohne))

    def nie_oeffnen(pfad):
        raise AssertionError("ohne Beleg-Datei darf kein Handle gelesen werden: " + str(pfad))

    monkeypatch.setattr(m, "oeffne_standard", nie_oeffnen)
    assert m.beleg_finden(KOMMENTAR_URL, sha_ohne, wurzel=wurzel_ohne) is None
    assert m.bot_abnahme_gilt(KOMMENTAR_URL, sha_ohne, wurzel=wurzel_ohne) is False
    _erwarte_heute_ohne_abnahme(text_ohne)

    # (b) Beleg-Datei da, aber Besitzer ist Hans' Konto statt des Bot-Kontos.
    wurzel = tmp_path / "freigabe"
    _schalter_datei(wurzel, [{"zeit": _iso(t_an), "stand": "an"}])
    text = _hauptplan_text(_bot_abnahme_zeile(KOMMENTAR_URL))
    _block, sha, inhalt = _beleg_zu_text(
        m, wurzel, "5-abc", t_beleg, text, KOMMENTAR_URL
    )
    monkeypatch.setenv("KS_FREIGABE_WURZEL", str(wurzel))
    _oeffne_standard_setzen(monkeypatch, m, inhalt, "Hans-Henschel")
    assert m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel) is False
    _erwarte_heute_ohne_abnahme(text)

    # Gegenprobe: mit Bot-Konto und sauberem Handle gilt der Beleg - ein
    # Ergebnis, das immer False liefert, waere sonst faelschlich gruen.
    oeffne_bot = _oeffne_doppel(m, inhalt, BOT_KONTO_ERWARTET)
    assert (
        m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne_bot)
        is True
    )

    # Hans' Konto ist nicht der Beleg des Bot-Kontos: gilt nicht.
    oeffne_hans = _oeffne_doppel(m, inhalt, "Hans-Henschel")
    assert (
        m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne_hans)
        is False
    )

    # Reparse-Punkt: gilt nicht.
    oeffne_reparse = _oeffne_doppel(m, inhalt, BOT_KONTO_ERWARTET, reparse=True)
    assert (
        m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne_reparse)
        is False
    )

    # Link-Zahl 2 (Hardlink): gilt nicht.
    oeffne_hardlink = _oeffne_doppel(m, inhalt, BOT_KONTO_ERWARTET, links=2)
    assert (
        m.bot_abnahme_gilt(KOMMENTAR_URL, sha, wurzel=wurzel, oeffne=oeffne_hardlink)
        is False
    )

    # Passende karte_sha12 gehoert zum Beleg; eine fremde Pruefsumme gilt nicht.
    assert KARTE_SHA12_FALSCH != sha
    oeffne_falsche_karte = _oeffne_doppel(m, inhalt, BOT_KONTO_ERWARTET)
    assert (
        m.bot_abnahme_gilt(
            KOMMENTAR_URL, KARTE_SHA12_FALSCH, wurzel=wurzel, oeffne=oeffne_falsche_karte
        )
        is False
    )
