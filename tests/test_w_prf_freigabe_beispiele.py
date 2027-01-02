#!/usr/bin/env python3
"""Beispiel-Tests W-PRF-FREIGABE (Ticket #3299) — VOR dem Bau geschrieben.

Eine Karten-Freigabe `pruefung` zaehlt je Pruef-Art (plan, audit, treue) nur mit
gueltigem Verweis in der Zelle `beleg/ableitung`, nach dem Marker
`Freigabe-Verweis:`. Teile durch ' · ' getrennt:
  * `<Arten>: Mess-Beleg <Pfad>`  (Pfad relativ zur Wurzel; JSON wie
    `scripts/pruefer_messung.py` es schreibt; `pruefziffer` = erste 12 Hex von
    SHA-256 ueber json.dumps(daten ohne pruefziffer, sort_keys=True,
    separators=(",", ":"), ensure_ascii=False))
  * `<Arten>: Bestand Hans <JJJJ-MM-TT>`  (nur Modelle der Bestandsliste)
  * `<Arten>: Hans-Wort <JJJJ-MM-TT>`  (nur Neuaufnahmen ohne Mess-Beleg;
    Bestand nutzt `Bestand Hans`; Waechter nennt es gelb, nicht rot)
  * Zusatz `Behalten Hans <JJJJ-MM-TT>` direkt hinter einem Mess-Beleg-Teil
Eine Pruef-Art in zwei Teilen ist ein Fehler.
Bestandsliste: `bestand_<datum>.md` mit `## Bestand am Stichtag` und einem
```json-Block {"stichtag", "basismodelle", "pruefziffer"}.

Schnittstelle, die der Bau erfuellen muss:
  scripts/pruef_freigabe.py
    freigabe_gueltig(basismodell, pruef_art, *, karte_pfad, wurzel,
                     bestand_pfad) -> (bool, str)
    waechter(*, karte_pfad, wurzel, bestand_pfad) -> list[dict]
        (Schluessel `severity` "🔴"/"🟡" und `text`; leer = gruen)
  scripts/gegencheck.py kandidaten_pruefer(..., pruef_art=None,
                     freigabe_fn=None) — freigabe_fn(basismodell, pruef_art)
        -> (bool, grund); False => Kandidat nicht gezogen, Grund an `melder`.

Beispiel 7 (uebernommene Zahlen + frische Messung fuer Terra, keine Zeile
"nicht gemessen") ist erst nach den bezahlten Nachmessungen pruefbar und hat
HIER BEWUSST KEINEN Test.

Hermetisch: nur tmp_path, kein Netz, kein Modellaufruf.
"""
import functools
import hashlib
import json
import sys
from pathlib import Path
from unittest import mock

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import gegencheck as gc  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE

KOPF = ("| basismodell | hersteller | stärke | einsatz_primär | einsatz_zweit "
        "| quelle | beleg/ableitung | freigabe |")
TRENN = "|---|---|---|---|---|---|---|---|"
DATUM = "2026-12-01"
BELEG_DIR = f"{_REL_BELEGE}/pruefer_messung"

LUNA = "openai/gpt-6-luna"
DSF = "opencode-go/deepseek-v4.1-flash"
SOL = "openai/gpt-6.1-sol"
HYD = "openai/gpt-6.1-hydrogen"
BASIS = {LUNA: "GPT-6 Luna", DSF: "DeepSeek V4.1 Flash",
         SOL: "GPT-6.1 Sol", HYD: "GPT-6.1 Hydrogen"}


def _pf():
    import pruef_freigabe
    return pruef_freigabe


def _ziffer(daten):
    ohne = {k: v for k, v in daten.items() if k != "pruefziffer"}
    text = json.dumps(ohne, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _mess(wurzel, name, modell, arten=("plan", "audit"), urteil="freigabereif",
          zahl=0.9):
    """Schreibt einen Mess-Beleg mit gueltiger Pruefziffer, gibt den Pfad zurueck."""
    daten = {"modell": modell, "weg": "fixture", "pruef_arten": list(arten),
             "urteil": urteil, "trefferquote": zahl}
    daten["pruefziffer"] = _ziffer(daten)
    pfad = wurzel / BELEG_DIR / name
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    return "%s/%s" % (BELEG_DIR, name)


def _bestand(wurzel, basismodelle):
    daten = {"stichtag": DATUM, "basismodelle": sorted(basismodelle)}
    daten["pruefziffer"] = _ziffer(daten)
    pfad = wurzel / BELEG_DIR / ("bestand_%s.md" % DATUM)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("# Bestand\n\n## Bestand am Stichtag\n\n```json\n%s\n```\n"
                    % json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    return pfad


def _karte(wurzel, zeilen):
    """zeilen: [(modell, verweis-oder-None)] -> Karten-Datei + karte_fn-Dict."""
    md = ["# Karte", "", "## Tabelle A", "", KOPF, TRENN]
    karte = {}
    for modell, verweis in zeilen:
        basis = BASIS[modell]
        beleg = "Ableitung fixture"
        if verweis is not None:
            beleg += " Freigabe-Verweis: " + verweis
        md.append("| %s | fixture | stark | pruefung |  | https://example.invalid | %s | pruefung |"
                  % (basis, beleg))
        karte[("opencode", modell)] = {"freigabe": frozenset({"pruefung"}),
                                       "basismodell": basis}
    md += ["", "## Tabelle B — Abrufnamen", "",
           "| cli | model | basismodell | abo | denkstufe | speed_variante | abstellgleis |",
           "|-----|-------|-------------|-----|-----------|----------------|--------------|"]
    for modell, _verweis in zeilen:
        md.append("| opencode | %s | %s | fixture | — | — | — |" % (modell, BASIS[modell]))
    pfad = wurzel / "karte.md"
    pfad.write_text("\n".join(md) + "\n", encoding="utf-8")
    return pfad, karte


def _fixture_familie(model):
    return str(model).split("/", 1)[0] if "/" in str(model) else None


class _Welt:
    def __init__(self, tmp_path, zeilen, bestand=()):
        self.tmp = tmp_path
        self.karte_pfad, self.karte = _karte(tmp_path, zeilen)
        self.bestand_pfad = _bestand(tmp_path, [BASIS[m] for m in bestand])
        self.modelle = [m for m, _v in zeilen]
        self.kw = dict(karte_pfad=self.karte_pfad, wurzel=tmp_path,
                       bestand_pfad=self.bestand_pfad)

    def gueltig(self, modell, art):
        return _pf().freigabe_gueltig(BASIS[modell], art, **self.kw)

    def waechter(self):
        return _pf().waechter(**self.kw)

    def wahl(self, art):
        meldungen = []
        fn = functools.partial(_pf().freigabe_gueltig, **self.kw)
        # Hersteller-Auskunft ist eine Systemgrenze (Live-Katalog ~/.cache/opencode/models.json
        # fehlt in CI): feste Fixture-Zuordnung, sonst "Hersteller unbelegt" statt Beleg-Filter.
        with mock.patch.object(gc, "familie", _fixture_familie):
            res = gc.kandidaten_pruefer(
                "claude",
                kandidaten_fn=lambda: [{"cli": "opencode", "model": m} for m in self.modelle],
                karte_fn=lambda: self.karte,
                rotation_pfad=str(self.tmp / "rotation.json"),
                melder=meldungen.append, pruef_art=art, freigabe_fn=fn)
        return {k["model"] for k in res}, "\n".join(meldungen)


def _texte(eintraege):
    return "\n".join(e["text"] for e in eintraege)


def _rot(eintraege):
    return [e for e in eintraege if e["severity"] == "🔴"]


# --- Beispiel 1 -----------------------------------------------------------
def test_beispiel_1_pruefung_ohne_verweis_wird_nicht_gezogen(tmp_path):
    w = _Welt(tmp_path, [(LUNA, None)], bestand=[LUNA])
    gezogen, meldung = w.wahl("plan")
    assert gezogen == set()
    assert "Prüf-Freigabe ohne Beleg" in meldung, meldung


def test_gegenprobe_a3_pruefung_ohne_verweis_waechter_rot_und_wahl_ueberspringt(tmp_path):
    p = _mess(tmp_path, "mess_dsf.json", DSF)
    w = _Welt(tmp_path, [(LUNA, None), (DSF, "plan,audit: Mess-Beleg " + p)],
              bestand=[LUNA, DSF])
    rot = _rot(w.waechter())
    assert rot and "Prüf-Freigabe ohne Beleg" in _texte(rot), rot
    gezogen, _m = w.wahl("plan")
    assert gezogen == {DSF}


# --- Beispiel 2 -----------------------------------------------------------
def test_beispiel_2_hans_wort_neuaufnahme_gezogen_waechter_nennt(tmp_path):
    w = _Welt(tmp_path, [(HYD, "plan: Hans-Wort 2026-12-03")], bestand=[])
    assert w.wahl("plan")[0] == {HYD}
    eintraege = w.waechter()
    assert _rot(eintraege) == [], eintraege
    gelb = [e for e in eintraege if e["severity"] == "🟡"]
    # "die Bilanz nennt es": der Waechter-Eintrag ist die Bilanz-Zeile
    assert "Neuaufnahme per Hans-Wort, ohne Messung" in _texte(gelb), eintraege
    assert w.wahl("audit")[0] == set(), "audit ist nicht eingetragen"


def test_beispiel_2_ohne_hans_wort_und_ohne_beleg_rot(tmp_path):
    w = _Welt(tmp_path, [(HYD, None)], bestand=[])
    assert w.wahl("plan")[0] == set()
    rot = _rot(w.waechter())
    assert rot and "Neuaufnahme ohne Mess-Beleg" in _texte(rot), rot


# --- Beispiel 3 -----------------------------------------------------------
def test_beispiel_3_geaenderte_zahl_bricht_pruefziffer(tmp_path):
    p = _mess(tmp_path, "mess_luna.json", LUNA)
    w = _Welt(tmp_path, [(LUNA, "plan,audit: Mess-Beleg " + p)], bestand=[LUNA])
    assert w.waechter() == []
    pfad = tmp_path / p
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    daten["trefferquote"] = 0.99
    pfad.write_text(json.dumps(daten, ensure_ascii=False), encoding="utf-8")
    rot = _rot(w.waechter())
    assert rot and "Prüfziffer" in _texte(rot), rot


# --- Beispiel 4 -----------------------------------------------------------
def test_beispiel_4_unter_schwelle_bleibt_waehlbar_wird_genannt_ohne_behalten_rot(tmp_path):
    p = _mess(tmp_path, "mess_luna.json", LUNA, urteil="nicht freigabereif")
    w = _Welt(tmp_path, [(LUNA, "plan,audit: Mess-Beleg " + p)], bestand=[LUNA])
    gezogen, _m = w.wahl("plan")
    assert gezogen == {LUNA}, "heutiger Pruefer wird nicht ausgeschlossen"
    rot = _rot(w.waechter())
    assert rot and "ohne Behalten" in _texte(rot), rot
    assert BASIS[LUNA] in _texte(rot), "die Bilanz muss den Pruefer nennen"


def test_beispiel_4_behalten_hans_macht_waechter_gruen_und_pruefer_bleibt(tmp_path):
    p = _mess(tmp_path, "mess_luna.json", LUNA, urteil="nicht freigabereif")
    verweis = "plan,audit: Mess-Beleg %s Behalten Hans %s" % (p, DATUM)
    w = _Welt(tmp_path, [(LUNA, verweis)], bestand=[LUNA])
    assert w.waechter() == []
    assert w.wahl("audit")[0] == {LUNA}


# --- Beispiel 5 -----------------------------------------------------------
def test_beispiel_5_plan_audit_beleg_zaehlt_nicht_fuer_treue(tmp_path):
    p = _mess(tmp_path, "mess_hyd.json", HYD)
    w = _Welt(tmp_path, [(HYD, "plan,audit: Mess-Beleg " + p)], bestand=[])
    gezogen, meldung = w.wahl("treue")
    assert gezogen == set()
    assert "Prüf-Freigabe ohne Beleg für Treue" in meldung, meldung


def test_beispiel_5_bestand_uebergang_wird_fuer_treue_weiter_gezogen(tmp_path):
    w = _Welt(tmp_path, [(SOL, "plan,audit,treue: Bestand Hans " + DATUM)], bestand=[SOL])
    assert w.wahl("treue")[0] == {SOL}


# --- Beispiel 6 -----------------------------------------------------------
def test_beispiel_6_neuaufnahme_plan_audit_gezogen_treue_nicht_waechter_gruen(tmp_path):
    p = _mess(tmp_path, "mess_hyd.json", HYD)
    w = _Welt(tmp_path, [(HYD, "plan,audit: Mess-Beleg " + p)], bestand=[])
    assert w.waechter() == []
    assert w.wahl("plan")[0] == {HYD}
    assert w.wahl("audit")[0] == {HYD}
    assert w.wahl("treue")[0] == set()


# --- Gegenproben ----------------------------------------------------------
def test_gegenprobe_a6_bestand_modell_mit_treue_bestand_waehlbar_waechter_gruen(tmp_path):
    p = _mess(tmp_path, "mess_luna.json", LUNA)
    verweis = "plan,audit: Mess-Beleg %s · treue: Bestand Hans %s" % (p, DATUM)
    w = _Welt(tmp_path, [(LUNA, verweis)], bestand=[LUNA])
    assert w.waechter() == []
    assert w.wahl("treue")[0] == {LUNA}
    assert w.wahl("plan")[0] == {LUNA}


def test_gegenprobe_pruef_art_in_zwei_teilen_ist_fehler(tmp_path):
    p = _mess(tmp_path, "mess_luna.json", LUNA)
    verweis = "plan,audit: Mess-Beleg %s · audit: Bestand Hans %s" % (p, DATUM)
    w = _Welt(tmp_path, [(LUNA, verweis)], bestand=[LUNA])
    assert _rot(w.waechter()), "doppelte Pruef-Art muss den Waechter rot machen"
