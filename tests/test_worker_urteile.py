# -*- coding: utf-8 -*-
"""SYS-WORKER-01 W2-E2b/E3 (#1845): Tests der Urteilsstufe in scripts/worker_start.py (ohne Netz, ohne Modell).

Beispiele des Bauplans: 17, 18, 19, 33, 34, 35 (Ablauf mit gefaelschtem Modell), 36, 37, 38, 40, 41 (Starter-Teil).
Der Classifier ist durch `Aussen.frage` ersetzt; es gibt kein Netz und keinen Adapter-Lauf.
"""
import datetime
import json
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import classifier  # noqa: E402
import worker_start as ws  # noqa: E402
from _worker_ablage import AblageAussen, texte, handlungen
import worker_vorschlaege as wv  # noqa: E402

HEUTE = datetime.date(2026, 11, 15)
# Testmaterial: Kopie des Auftrags docs/worker/vorschlaege.md (Etappe 5.1b, #3547).
AUFTRAG = (_REPO / "tests" / "fixtures" / "worker" / "vorschlaege.md").read_text(encoding="utf-8")


def vorschlag(nr, art="öffnen", summe=None, gekuerzt=False, text="Nach W-X-1 starten."):
    kopf = "=== VORSCHLAG #%d · Art: %s · %s ===" % (
        nr, art, "GEKÜRZT (nur ja oder unklar)" if gekuerzt else "vollständig")
    return {"nr": nr, "art": art, "wurzel": 1, "titel": "Titel %d" % nr, "gekuerzt": gekuerzt,
            "pruefsumme": summe or ("s%d" % nr) * 4,
            "block": "%s\nTicket-Text:\n%s\n=== ENDE VORSCHLAG #%d ===" % (kopf, text, nr)}


def antwort(frage, wert, pruefpunkt=None, beleg=None, fehler=None, sicherheit=0.9, modell="agy/m1"):
    return classifier.Antwort(
        abnehmer=frage.abnehmer, frage_id=frage.frage_id, wert=None if fehler else wert,
        sicherheit=None if fehler else sicherheit, modell=modell, version="v", latenz_s=1.0,
        fehler=fehler, pruefpunkt=pruefpunkt, beleg=beleg)


class Fake(AblageAussen):
    """Aussen-Huelle ohne Netz/Modell. `urteile`: {nr: (wert, pruefpunkt, beleg) | 'ausfall: ...'}."""

    def __init__(self, root, vorschlaege, urteile=None, kommentare=(), traeger=None, kandidaten=None,
                 warnungen=()):
        super().__init__(root)
        self.vorschlaege = vorschlaege
        self.urteile = urteile or {}
        self.kommentare = list(kommentare)
        self.traeger = traeger if traeger is not None else [("agy", "agy/m1")]
        self.kand = kandidaten if kandidaten is not None else [("agy", "agy/m1")]
        self.warnungen = list(warnungen)
        self.schreib, self.fragen, self.modelle = [], [], []

    def git(self, *args):
        if args[:1] == ("fetch",):
            return ""
        if args[:1] == ("show",):
            return AUFTRAG
        if args[:1] == ("rev-parse",):
            return "a" * 40 if args[1] == "HEAD" else "b" * 40
        raise AssertionError(args)

    def berichte(self, routine):
        return self.vorberichte(routine, self.kommentare)

    def festes_skript(self, skript_pfad, nur_pruefen):
        return {"routine": "vorschlaege", "vorschlaege": self.vorschlaege, "melden": [],
                "warnungen": self.warnungen}

    def waehle(self, *, benutzt=()):
        from _worker_ablage import wahl_aus_testdaten
        return wahl_aus_testdaten(self.kand, traeger=self.traeger, benutzt=benutzt)

    def adapter(self, argv):
        raise AssertionError("W2 ruft den Adapter nie selbst (nur ueber den Classifier)")

    def frage(self, frage, modell, *, wahl_grund=None):
        self.fragen.append(frage)
        self.modelle.append(modell)
        nr = int(frage.frage_id.split("_")[1])
        u = self.urteile.get(nr, ("ja", None, None))
        if isinstance(u, str):
            return antwort(frage, None, fehler=u)
        return antwort(frage, *u)


@pytest.fixture
def ort(tmp_path):
    main = tmp_path / "Bau_System"
    (main / ".git").mkdir(parents=True)
    (main / "scripts").mkdir()
    (main / "scripts" / "worker_start.py").write_text("# x", encoding="utf-8")
    (main / "scripts" / "worker_vorschlaege.py").write_text("# x", encoding="utf-8")
    (main / "docs" / "worker").mkdir(parents=True)
    (main / "docs" / "worker" / "vorschlaege.md").write_text(AUFTRAG, encoding="utf-8")
    return main


def lauf(ort, fake, trocken=False, heute=HEUTE):
    ausgabe = []
    rc = ws.starten("vorschlaege", trocken, root=ort, main_root=ort, aussen=fake, heute=heute,
                    ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


def kommentare_von(f):
    return texte(f)


def marken(f):
    return handlungen(f)


def merkmal(kommentar):
    m = ws.FAELLE_MERKMAL.findall(kommentar)[-1]
    assert m[0] == "vorschlaege"
    return json.loads(m[1])


def bericht_kommentar(eintraege, datum="2026-11-08"):
    return {"body": "vorschlaege · Lauf %s · vorheriger Lauf keiner · Modell agy/m1 · ja 0\n\nText\n\n"
                    "<!-- worker-faelle: vorschlaege %s -->" % (datum, json.dumps(eintraege, ensure_ascii=False))}


# --- Auftrag + XML (Beispiel 36) ---------------------------------------------------------------


def test_auftrag_prueffliste_und_grenzen_stehen_im_auftrag():
    for kennung in ("Ö1", "Ö2", "Ö3", "Ö4", "S1", "S2", "S3", "S4", "S5"):
        assert "`%s`" % kennung in AUFTRAG, kennung
    for kennung in sum((list(v) for v in wv.NEIN_KENNUNGEN.values()), []):
        assert "`%s`" % kennung in AUFTRAG
    assert "schließt, archiviert und startet nichts" in AUFTRAG
    assert "keine Werkzeuge" in AUFTRAG
    assert "## Was der Lauf verändert" in AUFTRAG


def test_urteile_kopf_defaults_und_pruefung():
    w1 = "---\nroutine: x\nskript: s\nmodell: ja\nworker_ticket: 1\n---\nProsa"
    assert "urteile" not in ws.auftrag_parsen(w1, "x")    # fehlt = nein, kein Zusatzfeld im Kopf (W7-Kopftest)
    with pytest.raises(ws.WorkerFehler):
        ws.auftrag_parsen(w1.replace("worker_ticket: 1", "worker_ticket: 1\nurteile: vielleicht"), "x")
    with pytest.raises(ws.WorkerFehler):
        ws.auftrag_parsen(w1.replace("modell: ja", "modell: nein").replace(
            "worker_ticket: 1", "worker_ticket: 1\nurteile: ja"), "x")


# --- Ablauf: ja, nein, Marke (Beispiele 15/16 Bericht, 18, 19) ----------------------------------
def test_ja_meldet_setzt_marke_und_schreibt_merkmal(ort):
    f = Fake(ort, [vorschlag(101, "schließen"), vorschlag(102, "öffnen")])
    rc, _ = lauf(ort, f)
    assert rc == 0
    k = kommentare_von(f)
    assert len(k) == 1 and marken(f) == [True]
    kopf = k[0].split("\n")[0]
    assert re.fullmatch(r"vorschlaege · Lauf 2026-11-15 · vorheriger Lauf keiner · Modell agy/m1 · ja 2 · "
                        r"unklar 0 · nein 0 · nicht bewertet 0 · unverändert 0 · melden 2 · Warnungen 0 · "
                        r"Skriptstand a{9} \(origin/main b{9}\)", kopf)
    assert "schließen und archivieren?" in k[0] and "starten?" in k[0] and "#101" in k[0]
    assert merkmal(k[0]) == [[101, "schließen", vorschlag(101)["pruefsumme"], "ja"],
                             [102, "öffnen", vorschlag(102)["pruefsumme"], "ja"]]


def test_nein_mit_beleg_meldet_nicht_und_setzt_keine_marke_beispiel_18(ort):
    v = [vorschlag(201, "öffnen", text="Nach W-X-1 starten."), vorschlag(202, "schließen", text="E2 gebaut.")]
    f = Fake(ort, v, {201: ("nein", "Ö1", "Nach W-X-1 starten."), 202: ("nein", "S1", "E2 gebaut.")})
    rc, _ = lauf(ort, f)
    assert rc == 0 and marken(f) == []
    k = kommentare_von(f)
    assert len(k) == 1 and "Nichts Neues zu entscheiden." in k[0]
    assert "#201 öffnen: Prüfpunkt Ö1 Beleg: „Nach W-X-1 starten.“" in k[0]
    # S1 haengt am eigenen Text und steht im Merkmal; Ö1 haengt am Vorgaenger und steht NICHT darin
    assert [e[:2] for e in merkmal(k[0])] == [[202, "schließen"]]


def test_leerer_lauf_ein_kommentar_keine_marke(ort):
    f = Fake(ort, [])
    rc, _ = lauf(ort, f)
    assert rc == 0 and marken(f) == [] and len(kommentare_von(f)) == 1 and f.fragen == []
    assert "ja 0 · unklar 0 · nein 0 · nicht bewertet 0" in kommentare_von(f)[0]


def test_worker_startet_und_schliesst_nie_beispiel_19(ort):
    f = Fake(ort, [vorschlag(101, "öffnen", text="Startbereit.")])
    lauf(ort, f)
    schreib = [a[:2] for a in f.schreib]
    assert schreib == []                       # nur die echte lokale Ablage
    assert len(f.laeufe) == 1 and f.laeufe[0]["handlung"] == 1
    assert not any(w in " ".join(map(str, a)) for a in f.schreib for w in ("close", "archive", "ticket_sitzung"))


def test_trocken_schreibt_nichts_ruft_aber_die_fragen(ort):
    f = Fake(ort, [vorschlag(101, "öffnen")])
    rc, aus = lauf(ort, f, trocken=True)
    assert rc == 0 and f.schreib == [] and len(f.fragen) == 1
    assert "[trocken]" in aus and "vorschlaege · Lauf 2026-11-15" in aus


# --- Ausfall und fehlende Zusatzfelder (Beispiel 33) -----------------------------------------------
def test_ausfall_einzeln_nicht_bewertet_nicht_im_merkmal_keine_marke_beispiel_33(ort):
    v = [vorschlag(301), vorschlag(302), vorschlag(303)]
    f = Fake(ort, v, {301: "ausfall: adapter run_status=empty abbruch=None", 302: ("nein", None, None),
                      303: ("nein", "Ö1", "Nach W-X-1 starten.")})
    rc, _ = lauf(ort, f)
    assert rc == 0
    k = kommentare_von(f)[0]
    assert "#301 öffnen: nicht bewertet (Ausfall: ausfall: adapter run_status=empty abbruch=None), nächster Lauf" in k
    assert "#302" in k.split("Zu entscheiden (neu):")[1].split("Aussortiert")[0]      # nein ohne Felder -> unklar, meldet
    assert marken(f) == [True]                                                # wegen 302, nicht wegen 301
    assert [e[:2] for e in merkmal(k)] == [[302, "öffnen"]]                           # 301 fehlt, 303 (Ö1) fehlt
    assert "unklar 1 · nein 1 · nicht bewertet 1" in k.split("\n")[0]


def test_ausfall_allein_loest_keine_marke_aus(ort):
    f = Fake(ort, [vorschlag(301), vorschlag(302)], {301: "ausfall: x", 302: ("nein", "Ö1", "Nach W-X-1 starten.")})
    rc, _ = lauf(ort, f)
    assert rc == 0 and marken(f) == []


def test_alle_ausfaelle_enden_laut_mit_fehlerkommentar_und_marke(ort):
    f = Fake(ort, [vorschlag(301), vorschlag(302)], {301: "ausfall: riegel_inhalt", 302: "ausfall: x"})
    rc, aus = lauf(ort, f)
    assert rc == 1
    assert aus.startswith("FEHLER · vorschlaege · keiner der 2 Vorschlaege konnte bewertet werden")
    assert "vorschlaege · Lauf 2026-11-15 · FEHLER" in kommentare_von(f)[0]
    assert marken(f) == [True]


# --- Beleg-Pruefung (Beispiel 34) --------------------------------------------------------------------
@pytest.mark.parametrize("pruefpunkt,beleg,gekuerzt,grund", [
    ("Ö1", "Das steht nirgends im Block", False, "Beleg, der wörtlich im Block steht"),
    ("Ö1", "", False, "Beleg"),
    (None, "Nach W-X-1 starten.", False, "Prüfpunkt-Kennung"),
    ("Ö9", "Nach W-X-1 starten.", False, "Prüfpunkt-Kennung"),
    ("S1", "Nach W-X-1 starten.", False, "Prüfpunkt-Kennung"),      # S-Kennung gehoert nicht zu `öffnen`
    ("Ö1", "Nach W-X-1 starten.", True, "GEKÜRZT"),
])
def test_nein_ohne_pruefbaren_beleg_gilt_unklar_und_meldet_beispiel_34(ort, pruefpunkt, beleg, gekuerzt, grund):
    f = Fake(ort, [vorschlag(401, "öffnen", gekuerzt=gekuerzt)], {401: ("nein", pruefpunkt, beleg)})
    lauf(ort, f)
    k = kommentare_von(f)[0]
    assert grund in k and marken(f) == [True]
    assert merkmal(k) == [[401, "öffnen", vorschlag(401)["pruefsumme"], "unklar"]]


def test_beleg_in_anfuehrungszeichen_und_mit_klammern_wird_gefunden(ort):
    v = vorschlag(402, "öffnen", text="Wartet auf {W-X-1} und mehr.")
    f = Fake(ort, [v], {402: ("nein", "Ö1", '"Wartet auf {W-X-1} und mehr."')})
    lauf(ort, f)
    assert marken(f) == []


def test_ja_und_unklar_ohne_zusatzfelder_sind_zulaessig(ort):
    f = Fake(ort, [vorschlag(501), vorschlag(502)], {501: ("ja", None, None), 502: ("unklar", None, None)})
    lauf(ort, f)
    k = kommentare_von(f)[0]
    assert "ja 1 · unklar 1" in k and marken(f) == [True]


# --- Wiederholungsschluessel (Beispiele 17, 37, 38) -------------------------------------------------
def test_gleiche_pruefsumme_weder_bewertet_noch_gemeldet_beispiel_17_38(ort):
    v = vorschlag(601)
    f = Fake(ort, [v], kommentare=[bericht_kommentar([[601, "öffnen", v["pruefsumme"], "ja"]])])
    rc, _ = lauf(ort, f)
    assert rc == 0 and f.fragen == [] and marken(f) == []
    k = kommentare_von(f)[0]
    assert "vorheriger Lauf 2026-11-08 (Lücke 7 Tage)" in k and "unverändert 1" in k.split("\n")[0]
    assert merkmal(k) == [[601, "öffnen", v["pruefsumme"], "ja"]]


def test_geaenderte_pruefsumme_wird_neu_bewertet_ohne_neue_meldung_wenn_schon_gemeldet(ort):
    v = vorschlag(602, summe="neu" * 8)
    f = Fake(ort, [v], kommentare=[bericht_kommentar([[602, "öffnen", "alt" * 8, "ja"]])])
    lauf(ort, f)
    assert len(f.fragen) == 1 and marken(f) == []
    assert merkmal(kommentare_von(f)[0]) == [[602, "öffnen", "neu" * 8, "ja"]]


def test_nein_s1_bearbeitet_wird_ja_und_meldet_beispiel_38(ort):
    v = vorschlag(603, "schließen", summe="neu" * 8)
    f = Fake(ort, [v], {603: ("ja", None, None)},
             kommentare=[bericht_kommentar([[603, "schließen", "alt" * 8, "nein"]])])
    lauf(ort, f)
    assert len(f.fragen) == 1 and marken(f) == [True]


def test_nein_oe1_wird_bei_jedem_lauf_neu_bewertet_und_kann_ja_werden_beispiel_37(ort):
    v1 = vorschlag(701, "öffnen", text="Nach W-X-1 starten.")
    v2 = vorschlag(702, "öffnen", text="Termin 2026-11-16.")
    f1 = Fake(ort, [v1, v2], {701: ("nein", "Ö1", "Nach W-X-1 starten."), 702: ("nein", "Ö2", "Termin 2026-11-16.")})
    lauf(ort, f1)
    assert marken(f1) == [] and merkmal(kommentare_von(f1)[0]) == []
    # Lauf 2: gleiches Material (die Zeit/der Vorgaenger steckt nicht in der Summe) - Merkmal ist leer, also neu bewertet
    f2 = Fake(ort, [v1, v2], {701: ("ja", None, None), 702: ("ja", None, None)},
              kommentare=[{"body": kommentare_von(f1)[0]}])
    lauf(ort, f2)
    assert len(f2.fragen) == 2 and marken(f2) == [True]
    # ein nein mit S1 bleibt dagegen unterdrueckt
    v3 = vorschlag(703, "schließen", text="Nur E1.")
    f3 = Fake(ort, [v3], {703: ("nein", "S1", "Nur E1.")})
    lauf(ort, f3)
    f4 = Fake(ort, [v3], kommentare=[{"body": kommentare_von(f3)[0]}])
    lauf(ort, f4)
    assert f4.fragen == [] and marken(f4) == []


def test_neue_vorschlaege_zuerst_dann_wiederholte(ort):
    alt = vorschlag(10, summe="neu" * 8)                       # (nr, art) bekannt, Summe geaendert
    neu = vorschlag(99)
    f = Fake(ort, [alt, neu], kommentare=[bericht_kommentar([[10, "öffnen", "alt" * 8, "ja"]])])
    lauf(ort, f)
    assert [fr.frage_id for fr in f.fragen] == ["vorschlag_99_oeffnen", "vorschlag_10_oeffnen"]


def test_ausfall_von_gestern_ist_kein_eintrag_und_wird_neu_bewertet(ort):
    v = vorschlag(801)
    f = Fake(ort, [v], kommentare=[bericht_kommentar([])])
    lauf(ort, f)
    assert len(f.fragen) == 1


# --- Einzelaufrufe, Frage-Form, Modell-Weiche (Beispiel 40) --------------------------------------------
def test_frage_form_je_vorschlag(ort):
    f = Fake(ort, [vorschlag(101, "schließen"), vorschlag(102, "öffnen")])
    lauf(ort, f)
    fr = {x.frage_id: x for x in f.fragen}
    assert set(fr) == {"vorschlag_101_schliessen", "vorschlag_102_oeffnen"}
    s = fr["vorschlag_101_schliessen"]
    assert s.abnehmer == "w2_vorschlag" and list(s.werte) == ["ja", "nein", "unklar"]
    assert s.lage.startswith("=== VORSCHLAG #101") and s.werte == wv.kriterien("schließen")
    assert fr["vorschlag_102_oeffnen"].werte == wv.kriterien("öffnen")


def test_vierundvierzig_einzelaufrufe_ohne_stapel_beispiel_40(ort):
    v = [vorschlag(1000 + i, "öffnen" if i % 2 else "schließen") for i in range(44)]
    f = Fake(ort, v, {1005: "ausfall: adapter run_status=error"})
    rc, _ = lauf(ort, f)
    assert rc == 0 and len(f.fragen) == 44
    assert len({x.frage_id for x in f.fragen}) == 44 and all(x.lage.count("=== VORSCHLAG") == 1 for x in f.fragen)
    k = kommentare_von(f)[0]
    assert "ja 43 · unklar 0 · nein 0 · nicht bewertet 1" in k.split("\n")[0]


def test_jede_adapter_cli_wird_gerufen_mit_vorsatz_beispiel_40(ort, monkeypatch):
    import ablage_zustand
    ablage_basis = Path(ablage_zustand.ordner())
    for cli, model, erwartet in (("claude", "claude-x", "claude/claude-x"),
                                 ("opencode", "provider/modell", "opencode/provider/modell"),
                                 ("pi", "provider/modell", "pi/provider/modell"),
                                 ("agy", "agy/m1", "agy/m1")):
        # Jede CLI ist ein unabhängiger Erstlauf, kein Gedächtnis der vorigen CLI.
        monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ablage_basis / cli))
        f = Fake(ort, [vorschlag(101)], traeger=[(cli, model)], kandidaten=[(cli, model)])
        rc, _ = lauf(ort, f)
        assert rc == 0 and f.modelle == [erwartet], cli
        assert "Modell %s ·" % erwartet in kommentare_von(f)[0]


def test_kein_routing_modell_laut_und_ohne_ersatz(ort):
    f = Fake(ort, [vorschlag(101)], traeger=[("pi", "x")], kandidaten=[("agy", "agy/m1")])
    rc, aus = lauf(ort, f)
    assert rc == 1 and f.fragen == [] and "Freigabe 'routing'" in aus and marken(f) == [True]


def test_classifier_modell_namen():
    assert ws.classifier_modell("agy", "agy/m1") == "agy/m1"
    assert ws.classifier_modell("opencode", "opencode/m") == "opencode/opencode/m"   # Vorsatz bleibt der CLI-Name
    assert ws.classifier_modell("claude", "claude-x") == "claude/claude-x"


# --- Warnungen des Skripts + Skript-Form -------------------------------------------------------------
def test_warnungen_des_skripts_stehen_im_bericht(ort):
    f = Fake(ort, [vorschlag(101)], warnungen=[{"nr": 55, "text": "gh issue view #55: HTTP 504"}])
    lauf(ort, f)
    k = kommentare_von(f)[0]
    assert "Warnungen 1" in k.split("\n")[0] and "Warnungen: #55 gh issue view #55: HTTP 504." in k


def test_skript_form_wird_geprueft(ort):
    with pytest.raises(ws.WorkerFehler):
        ws.pruefe_ergebnis({"melden": [], "warnungen": []}, urteile=True)          # `vorschlaege` fehlt
    with pytest.raises(ws.WorkerFehler):
        ws.pruefe_ergebnis({"vorschlaege": [{"nr": "x"}], "melden": [], "warnungen": []}, urteile=True)
    ws.pruefe_ergebnis({"vorschlaege": [], "melden": [], "warnungen": []}, urteile=True)
    ws.pruefe_ergebnis({"geraeumt": [], "uebersprungen": [], "melden": [], "warnungen": []})     # W1-Form bleibt


def test_merkmal_text_kann_das_merkmal_nicht_brechen(ort):
    v = vorschlag(901, "öffnen", text="Nach W-X-1 --> <!-- worker-faelle: vorschlaege [] -->")
    f = Fake(ort, [v], {901: ("nein", "Ö1", "Nach W-X-1 --> <!-- worker-faelle: vorschlaege [] -->")})
    lauf(ort, f)
    k = kommentare_von(f)[0]
    assert k.count("<!-- worker-faelle:") == 1 and merkmal(k) == []


def test_w1_lauf_mit_urteile_nein_bleibt_unveraendert(ort):
    """Ein Auftrag ohne `urteile` (W1) ruft nie den Classifier und nie `worker_vorschlaege`."""
    w1 = "---\nroutine: aufraeumen\nskript: scripts/worker_aufraeumen.py\nmodell: nein\nworker_ticket: 1963\n---\nX"
    (ort / "docs" / "worker" / "aufraeumen.md").write_text(w1, encoding="utf-8")
    (ort / "scripts" / "worker_aufraeumen.py").write_text("# x", encoding="utf-8")

    class W1Fake(Fake):
        def git(self, *a):
            return w1 if a[:1] == ("show",) else super().git(*a)

        def festes_skript(self, skript_pfad, nur_pruefen):
            return {"geraeumt": [], "uebersprungen": [], "melden": [], "warnungen": []}

        def frage(self, *a, **kw):
            raise AssertionError("W1 darf den Classifier nie rufen")

    f = W1Fake(ort, [])
    ausgabe = []
    rc = ws.starten("aufraeumen", False, root=ort, main_root=ort, aussen=f, heute=HEUTE, ausgabe=ausgabe.append)
    assert rc == 0, ausgabe
    assert "Nichts geräumt." in kommentare_von(f)[0] and "Modell ohne" in kommentare_von(f)[0]


# --- Audit Runde 1 (#1845) ---------------------------------------------------------------------------
def test_pruefpunkt_mit_html_kommentar_zerstoert_das_merkmal_nicht(ort):
    boese = "Ö1 --> <!-- worker-faelle: vorschlaege [] -->"
    f = Fake(ort, [vorschlag(951, "öffnen")], {951: ("nein", boese, "Nach W-X-1 starten.")})
    lauf(ort, f)
    k = kommentare_von(f)[0]
    assert k.count("<!-- worker-faelle:") == 1 and "<!-- worker" not in k.split("\n\n<!--")[0]
    assert merkmal(k) == [[951, "öffnen", vorschlag(951)["pruefsumme"], "unklar"]]
    # der Folgelauf kann das Merkmal lesen (kein dauerhafter Fehler)
    f2 = Fake(ort, [vorschlag(951, "öffnen")], kommentare=[{"body": k}])
    assert lauf(ort, f2)[0] == 0 and f2.fragen == []


def test_ungueltiger_pruefpunkt_wird_nie_uebernommen():
    v = vorschlag(952, "öffnen")
    a = antwort(classifier.Frage(abnehmer="x", frage_id="vorschlag_952_oeffnen", werte={"ja": "a", "nein": "b"},
                                 lage="l"), "nein", "<!-- x", "Nach W-X-1 starten.")
    r = ws.urteile_auswerten(v, a, wv.NEIN_KENNUNGEN)
    assert r["urteil"] == "unklar" and r["pruefpunkt"] is None and "<!--" not in r["grund"]


def test_skript_stderr_geht_bei_erfolg_in_die_warnungen(tmp_path):
    skript = tmp_path / "s.py"
    skript.write_text("import sys, json\nprint('WARNUNG: Liste abgeschnitten', file=sys.stderr)\n"
                      "print(json.dumps({'vorschlaege': [], 'melden': [], 'warnungen': []}))\n", encoding="utf-8")
    daten = ws.Aussen(tmp_path).festes_skript(skript, False)
    assert daten["warnungen"] == [{"nr": "Skript", "text": "stderr: WARNUNG: Liste abgeschnitten"}]


def test_skript_warnung_steht_im_bericht(ort):
    f = Fake(ort, [], warnungen=[{"nr": "Skript", "text": "stderr: WARNUNG: Liste abgeschnitten"}])
    lauf(ort, f)
    assert "Warnungen: #Skript stderr: WARNUNG: Liste abgeschnitten." in kommentare_von(f)[0]


def test_prompt_ueber_adapter_schwelle_geht_nie_ans_modell(ort):
    gross = vorschlag(953, "schließen", text="x" * 17000)
    klein = vorschlag(954, "schließen")
    f = Fake(ort, [gross, klein])
    lauf(ort, f)
    assert [fr.frage_id for fr in f.fragen] == ["vorschlag_954_schliessen"]      # 953 nie gefragt
    k = kommentare_von(f)[0]
    assert "#953" in k.split("Zu entscheiden (neu):")[1] and "über der Adapter-Schwelle 16000" in k
    assert marken(f) == [True]
    assert [e[:2] for e in merkmal(k)] == [[953, "schließen"], [954, "schließen"]]
    assert merkmal(k)[0][3] == "unklar"


def test_prompt_schwelle_gilt_nur_fuer_agy(ort, monkeypatch):
    f = Fake(ort, [vorschlag(955, "schließen", text="x" * 17000)], traeger=[("pi", "p/m")], kandidaten=[("pi", "p/m")])
    lauf(ort, f)
    assert len(f.fragen) == 1


def test_beleg_nur_im_material_nicht_in_den_hinweisen_des_skripts(ort):
    """Audit R2: ein Beleg, der nur in der Hinweis-Zeile steht (abgeleitet, gekuerzt), zaehlt nicht."""
    v = vorschlag(960, "öffnen", text="Normaler Text.")
    v["block"] = v["block"].replace("=== ENDE", "Hinweise des Skripts (keine Urteile):\n(ii) Daten nach heute: "
                                    "2026-12-01\n=== ENDE")
    f = Fake(ort, [v], {960: ("nein", "Ö2", "Daten nach heute: 2026-12-01")})
    lauf(ort, f)
    assert marken(f) == [True] and merkmal(kommentare_von(f)[0])[0][3] == "unklar"
    f2 = Fake(ort, [v], {960: ("nein", "Ö1", "Normaler Text.")})
    lauf(ort, f2)
    assert marken(f2) == []


def test_lange_skript_warnung_steht_vollstaendig_im_bericht(tmp_path):
    skript = tmp_path / "s.py"
    skript.write_text("import sys, json\nprint('WARNUNG: ' + 'x' * 2000 + ' ENDE', file=sys.stderr)\n"
                      "print(json.dumps({'vorschlaege': [], 'melden': [], 'warnungen': []}))\n", encoding="utf-8")
    text = ws.Aussen(tmp_path).festes_skript(skript, False)["warnungen"][0]["text"]
    assert text.endswith("x ENDE") and len(text) > 2000
