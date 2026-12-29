"""Quellen und Erprobungs-Angaben sind für Fremde erreichbar oder als eigene Erfahrung benannt.

Betroffene Stellen: `docs/referenz/REFERENZ_Spiele-Wissen*.md` (Sammlung) und
`sammlung_lesen()` in `scripts/worker_spielwissen.py`. Geprüft werden die festen
Wortlaute der Felder `quelle` und `erprobt_in`; doppelte Kennungen und
Pflichtfelder prüft `sammlung_lesen()` selbst.

Testgrenzen: fängt Dateipfade, Text vor der Adresse und Adressen anderer Repos
desselben Kontos (github.com, api.github.com, raw) sowie dieselbe Adresse in
`erprobt_in`; fängt nicht Projektnamen im Satz oder in einer Klammer-Notiz und
keine toten Adressen.
"""
import re
from pathlib import Path

import worker_spielwissen as w

# Feste Wortlaute.
TEIL = r"https?://\S+(?: \([^()]*\))?"
EIGEN = (r"https://(?:github\.com|api\.github\.com/repos|raw\.githubusercontent\.com)"
         r"/Hans-Henschel/ks-bau(?=[/?#]|$)")
KONTO = re.compile(r"hans-?henschel", re.IGNORECASE)
EIGENE_ERFAHRUNG = "eigene Erfahrung, nicht öffentlich"
NICHT_ERPROBT = "nicht erprobt"
EIGENES_SPIEL = "ein eigenes Spiel (nicht öffentlich)"
ERPROBT_ORT = re.compile(r"([^()]+) \((https?://\S+)\)")

# Erfundene Muster-Einträge allein für den Beleg, dass die Prüfregel greift.
MUSTER_VERSTOESSE = {
    "SW-T90-01": {"quelle": "docs/beispiel/notiz.md"},                       # Dateipfad
    "SW-T90-02": {"quelle": "Titel der Notiz (https://example.org/seite)"},  # Text vor der Adresse
    "SW-T90-03": {"quelle": "https://github.com/Hans-Henschel/anderes-repo"},  # github.com, anderes Repo
    "SW-T90-04": {"quelle": "https://api.github.com/repos/Hans-Henschel/anderes-repo/contents/notiz.md"},
    "SW-T90-05": {"quelle": "https://raw.githubusercontent.com/Hans-Henschel/anderes-repo/main/notiz.md"},
    "SW-T90-06": {"erprobt_in": "Beispielspiel (https://github.com/Hans-Henschel/anderes-repo)"},
}
MUSTER_GUELTIG = {
    "SW-T90-07": {
        "quelle": ("https://github.com/Hans-Henschel/ks-bau/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md"
                   " | https://example.invalid/tote-adresse (Beispielprojekt im Klammertext)"
                   " ; https://example.org/zweiter-teil (nur ein Titel)"
                   " | eigene Erfahrung, nicht öffentlich"),
        "erprobt_in": ("Beispielspiel (https://github.com/Hans-Henschel/ks-bau"
                       "/blob/main/docs/referenz/REFERENZ_Spiele-Wissen.md)"),
    },
    "SW-T90-08": {"erprobt_in": NICHT_ERPROBT},
    "SW-T90-09": {"erprobt_in": EIGENES_SPIEL},
}


def wortlaut_fehler(eintrag):
    """Feste Wortlaute für `quelle` und `erprobt_in`; je Verstoß eine Zeile mit der Kennung."""
    kennung = eintrag["kennung"]
    fehler = []
    for teil in re.split(r" [|;] ", eintrag["quelle"]):
        if teil == EIGENE_ERFAHRUNG:
            continue
        if not re.fullmatch(TEIL, teil):
            fehler.append(f"{kennung}: quelle-Teil ist kein Link mit hoechstens einer Klammer-Notiz: {teil!r}")
        elif KONTO.search(teil) and not re.match(EIGEN, teil):
            fehler.append(f"{kennung}: quelle nennt das eigene Konto ausserhalb von ks-bau: {teil!r}")
    if "erprobt_in" not in eintrag:
        return fehler
    wert = eintrag["erprobt_in"]
    if wert in (NICHT_ERPROBT, EIGENES_SPIEL):
        return fehler
    ort = ERPROBT_ORT.fullmatch(wert)
    if ort is None:
        fehler.append(f"{kennung}: erprobt_in ist keine der drei festen Formen: {wert!r}")
    elif KONTO.search(ort[2]) and not re.match(EIGEN, ort[2]):
        fehler.append(f"{kennung}: erprobt_in nennt das eigene Konto ausserhalb von ks-bau: {wert!r}")
    return fehler


def test_echte_sammlung_haelt_die_festen_wortlaute():
    """Nur die echten Dateien unter `docs/referenz` dieses Repos: ein später eingetragener Verstoß wird rot."""
    eintraege = w.sammlung_lesen(Path(__file__).resolve().parents[1])
    verstoesse = [zeile for e in eintraege for zeile in wortlaut_fehler(e)]
    assert verstoesse == []


def test_muster_verstoesse_werden_mit_kennung_genannt(tmp_path):
    """Die Prüfregel lässt keinen Muster-Verstoß durch und nennt je Verstoß die Kennung."""
    ordner = tmp_path / "docs/referenz"
    ordner.mkdir(parents=True)
    bloecke = []
    for kennung, felder in {**MUSTER_VERSTOESSE, **MUSTER_GUELTIG}.items():
        eintrag = {"kennung": kennung, "quelle": "https://github.com/Hans-Henschel/ks-bau",
                   "abruf": "2026-01-02", "geprueft": "2026-12-27", "erprobt_in": NICHT_ERPROBT}
        eintrag.update(felder)
        bloecke.append("```spielwissen\n" + "\n".join(f"{k}: {v}" for k, v in eintrag.items()) + "\n```")
    (ordner / "REFERENZ_Spiele-Wissen_Muster.md").write_text("\n\n".join(bloecke) + "\n", encoding="utf-8")
    eintraege = w.sammlung_lesen(tmp_path)
    gemeldet = {e["kennung"]: wortlaut_fehler(e) for e in eintraege}
    for kennung in MUSTER_VERSTOESSE:
        assert gemeldet[kennung], kennung
        assert all(kennung in zeile for zeile in gemeldet[kennung]), gemeldet[kennung]
    for kennung in MUSTER_GUELTIG:
        assert gemeldet[kennung] == [], gemeldet[kennung]
