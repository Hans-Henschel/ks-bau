#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests der Verzeichnis-Erzeugung (Welle W-RK-3, Initiative SYS-REGELKARTE-01).

Quelle: die sechs Beispiele aus dem Bauplan (`<Vorhaben>/bau-system/1299-sys-regelkarte-01/BAUPLAN_SYS-REGELKARTE-01.md`,
Abschnitt W-RK-3); nicht zu aendern. Sie stehen hier woertlich:

1. Gegeben eine neue Regel-Datei mit vollständigem Kopf, wenn der Erzeuge-Befehl läuft, dann
   erscheint sie in Kopf-Liste und Übersicht, ohne dass jemand eine Liste von Hand ändert.
2. Gegeben Regel A verweist im Text auf Regel B, wenn die Übersicht erzeugt wird, dann zeigt sie
   die Abhängigkeit A → B.
3. Gegeben eine Situation wie „Bau-Start", wenn jemand nachschlägt, dann nennt das Nachschlagen
   alle Regeln mit dieser Lage aus den Köpfen — 149 von 149 Regeln tragen mindestens eine Lage;
   die 8 Werkzeug-Papiere tragen eine Art und sind keine Regeln.
4. Gegeben die Regel `feedback_zwei_ebenen_immer_im_hauptchat.md` gilt heute in drei Situationen,
   wenn die Wegweiser erzeugt werden, dann steht sie in allen drei.
5. Gegeben ein Helfer-Brief berührt eine Datei, für die die Tabelle heute eine Merk-Zeile führt,
   wenn nach W-RK-3 das Brief-Nachschlagen läuft, dann liefert es dieselben Merk-Zeilen wie
   vorher, und die Teile `brief_memory_situationen` und `cluster` der Tabelle sind zeichengleich.
6. Gegeben das Verzeichnis trägt oben Erklär-Text und unten den Archiv-Block, wenn der
   Erzeuge-Befehl läuft, dann sind beide zeichengleich wie vorher (ausgenommen die mit W-RK-3
   aktualisierten Aussagen zum nur anfügenden Erzeugen im Erklär-Text) und nur die Eintrags-Liste
   dazwischen ist neu erzeugt.

Vor dem Bau rot, nach dem Bau grün. Rot-Grund vor dem Bau: der Befehl `erzeugen` und die
Zielorte fehlen (Tests mit Arbeitskopie), bzw. die eingecheckten Ergebnisse (Tabelle, Verzeichnis,
Merk-Zeilen-Vergleich) sind noch nicht erzeugt. Einige Prüfungen am Ist-Bestand sind schon grün
(Lage/Art je Datei aus W-RK-2); sie halten nur die Voraussetzung fest.

Schnittstelle, gegen die geprüft wird (Vorschlag des Test-Schreibers, der Bauer baut sie):
    python scripts/regeln_index.py erzeugen
        [--regeln-root PFAD]       Regel-Ordner (Standard: regeln/); gelesen werden die *.md direkt darin
        [--verzeichnis PFAD]       Verzeichnis-Datei (Standard: regeln/MEMORY.md)
        [--tabelle PFAD]           Nachschlage-Tabelle (Standard: scripts/regeln_lookup.json)
        [--wegweiser-ordner PFAD]  Ziel der Wegweiser, je Lage eine Datei, deren erste Zeile
                                   `# <Lage wörtlich>` lautet; Ordner wird angelegt
        [--uebersicht PFAD]        Ziel der Hans-Übersicht (eine Datei)
    Exit 0 = erzeugt. Die Eintrags-Liste des Verzeichnisses wird ganz neu geschrieben (ein
    Listenpunkt `- [..](<datei>.md) ...` je Regel, nie für Werkzeug-Papiere); Kopf-Prosa davor und
    Archiv-Block dahinter bleiben. In der Tabelle wird nur der Schlüssel `situationen` geschrieben
    (Einträge `{"situation": <Lage>, "ziele": [<datei>, ...]}`, eine je Lage). Die Übersicht nennt
    jede Datei des Regel-Ordners (Regeln und Werkzeug-Papiere) und je Verweis einer Regel auf eine
    andere eine Zeile `<A>.md → <B>.md`.

Alle Schreib-Prüfungen laufen auf einer Arbeitskopie in tmp_path; das echte `regeln/`,
`regeln/MEMORY.md` und `scripts/regeln_lookup.json` werden nur gelesen. Die Vergleiche gegen den
Stand VOR W-RK-3 (git) laufen NUR auf einem Zweig ticket/1342-* gegen `git merge-base origin/main
HEAD` und werden sonst mit Grund übersprungen (wie in W-RK-2), damit spätere Änderungen an
Verzeichnis-Kopf, Archiv-Block und Tabelle nicht blockiert werden; auf dem Ticket-Zweig ist ein
fehlendes origin/main ein Fehler.

Lauffähig via: diese Datei als expliziten Dateipfad an pytest übergeben, z. B.
    python -m pytest <Pfad zu dieser Datei> -q
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Vergleiche gegen den Stand vor W-RK-3 brauchen git (merge-base, show) als eigenen Prozess; ohne ihn liesse sich 'zeichengleich wie vorher' fuer das echte Verzeichnis und die echte Tabelle nicht belegen",
    zustaendig="SYS-REGELKARTE-01",
)

TICKET_ZWEIG = "ticket/1342-"
_REGELN = _REPO / "regeln"
_VERZEICHNIS = _REGELN / "MEMORY.md"
_TABELLE = _REPO / "scripts" / "regeln_lookup.json"
_LAGEN = _REPO / "scripts" / "regeln_lagen.json"
_QUELLEN = _REPO / "scripts" / "regeln_quellen"


def _echte_situationen():
    """`situationen` des Lagen-Teils; der Teil ist nicht eingecheckt und wird beim Lesen erzeugt (W2-E2)."""
    ri.stelle_erzeugnisse_bereit()
    return json.loads(_LAGEN.read_text(encoding="utf-8"))["situationen"]

# Beispiel 4: die drei Lagen der Regel, wie sie heute in ihrem Kopf stehen (W-RK-2) und in der
# Tabelle `situationen` standen (Quelle: Beispiel 4 im Bauplan, Kopf der Datei).
ZWEI_EBENEN = "feedback_zwei_ebenen_immer_im_hauptchat.md"
ZWEI_EBENEN_LAGEN = [
    "Bevor ein Bau-Plan an Hans geht",
    "Bei Status-Berichten / nach Tasks",
    "Bei Stopp-Zusammenfassung / Welle-Bilanz an Hans",
]
# Beispiel 3: eine Lage, die „Bau-Start" am naechsten kommt (es gibt keine Lage dieses Namens;
# 3 Regeln tragen sie, gemessen an den Koepfen am 2026-11-08).
BAU_START_LAGE = "Vor jedem Bau-Schritt überhaupt"

# Marken im Erklaer-Text von regeln/MEMORY.md, die mit W-RK-3 ueberholt sind (E9, Bauplan
# W-RK-3 „Verzeichnis-Rahmen bleibt"): Wortlaut des heutigen Absatzes.
E9_ALT_MARKEN = ["fügt nur an", "nie überschrieben", "72 von 103"]
# Hans' Entscheid 2026-11-08 („Ja, abgenommen + 1"): diese zwei Hand-Zeilen der Eintrags-Liste
# (Ziele ausserhalb von regeln/) werden in den Archiv-Block VERSCHOBEN; sie sind die einzige
# Ausnahme von „Archiv-Block zeichengleich".
HAND_ZEILEN_ZIELE = [
    f"../{_ARCHIV}/plan/referenz/REFERENZ_Regie-Agent-Handschrift.md",
    f"../{_ARCHIV}/plan/konzepte/{_ARCHIV}/KONZEPT_Regie_Charakter_v1.md",
]
NAMENSREGEL_ANFANG = "> **[P1] Namensregel für neue Einträge"
E9_FOLGE_ANFANG = "> **Was hier hineingehört"


# --------------------------------------------------------------------------- Hilfen

def _lf(s):
    return s.replace("\r\n", "\n")


def _lies(pfad):
    return _lf(Path(pfad).read_bytes().decode("utf-8"))


def _roh_lesen(pfad):
    """Byte-treu als UTF-8: Zeilenenden und Leerraum bleiben, wie sie auf der Platte stehen."""
    return Path(pfad).read_bytes().decode("utf-8")


def _kopf_dict(text):
    m = ri._FRONTMATTER.match(text)
    if not m:
        return None
    kopf = yaml.safe_load(m.group(1))
    return kopf if isinstance(kopf, dict) else None


def _koepfe(wurzel):
    """{dateiname: kopf-dict} aller *.md unter `wurzel` (rekursiv, ohne MEMORY.md in der Wurzel,
    ohne `<Archiv>/` und `_wegweiser/`; W-RK-5: Regeln liegen in Lage-Ordnern)."""
    aus = {}
    wurzel = Path(wurzel)
    for pfad in sorted(wurzel.rglob("*.md")):
        teile = pfad.relative_to(wurzel).parts
        if "_archive" in teile or "_wegweiser" in teile or teile == ("MEMORY.md",):
            continue
        aus[pfad.name] = _kopf_dict(pfad.read_text(encoding="utf-8"))
    return aus


def _lagen_zu_regeln(koepfe):
    """{lage: [dateiname, ...]} aus den Koepfen der Regeln (Dateien mit `lagen`)."""
    aus = {}
    for name, kopf in koepfe.items():
        for lage in (kopf or {}).get("lagen") or []:
            aus.setdefault(lage, []).append(name)
    return aus


def _regel_text(titel, lagen, text="Ganz normaler Inhalt.\n"):
    zeilen = ["---", "name: %s" % titel, "description: Probe-Regel %s." % titel, "lagen:"]
    zeilen += ["  - %s" % lage for lage in lagen]
    zeilen += ["bindung: P2", 'maschinell geprüft: ""', "---", "", "## Regel", "", text]
    return "\n".join(zeilen)


def _teile(text):
    """(prosa_zeilen, liste_zeilen, archiv_zeilen) des Verzeichnisses.

    Archiv-Block = ab der Trennlinie vor „Archivierte Index-Einträge (Tombstones" (vorhandene
    Funktion `_index_teile`); Prosa = alles vor dem ersten Listenpunkt `- `; Liste = dazwischen.
    """
    kopf_und_liste, archiv = ri._index_teile(_lf(text))
    erste = next(i for i, z in enumerate(kopf_und_liste) if re.match(r"^- ", z))
    return kopf_und_liste[:erste], kopf_und_liste[erste:], archiv


def _eintrags_ziele(liste_zeilen):
    """Dateinamen aller Listenpunkte (erstes Link-Ziel je Zeile, ohne Ordner-Teil: W-RK-5 fuehrt
    Regeln in Lage-Ordnern als `ordner/name.md`), Reihenfolge wie im Text."""
    ziele = []
    for z in liste_zeilen:
        if not re.match(r"^- ", z):
            continue
        m = ri._LINK.search(z)
        ziel = ri._normalisiere_ziel(m.group(1)) if m else None
        ziele.append(ziel.rsplit("/", 1)[-1] if ziel else ziel)
    return ziele


def _erzeuge(a):
    """Befehl `erzeugen` auf der Arbeitskopie `a` laufen lassen; Exit 0 verlangen."""
    argv = ["erzeugen",
            "--regeln-root", str(a.regeln),
            "--verzeichnis", str(a.verzeichnis),
            "--tabelle", str(a.tabelle),
            "--wegweiser-ordner", str(a.wegweiser),
            "--uebersicht", str(a.uebersicht)]
    try:
        code = ri.main(argv)
    except SystemExit as ende:
        pytest.fail("Befehl `erzeugen` fehlt oder lehnt die Schnittstelle ab "
                    "(scripts/regeln_index.py, argparse-Exit %r)" % (ende.code,))
    assert code == 0, "`erzeugen` endete mit Exit %r statt 0" % (code,)


def _wegweiser_zu_lage(wegweiser_ordner, lage):
    """Die Wegweiser-Dateien, deren erste nicht leere Zeile `# <lage>` ist."""
    treffer = []
    for pfad in sorted(Path(wegweiser_ordner).rglob("*.md")):
        for zeile in pfad.read_text(encoding="utf-8").splitlines():
            if zeile.strip():
                if zeile.strip() == "# " + lage:
                    treffer.append(pfad)
                break
    return treffer


# Testbau H6, gleicher Git-Schutz wie tests/test_schlank_w3_beispiele.py:31-51:
# Zeitgrenze 120 s (Quelle: dort `GIT_ZEITGRENZE_S`, ~6-Faches der gemessenen 19 s;
# die Herleitung steht dort). Folge: haengt der direkte Git-Prozess, endet der Test
# nach 120 s rot mit `TimeoutExpired` statt offen. `stdin=DEVNULL` nimmt Git jede
# Eingabe; Editor/Abfrage/Pager neutralisiert zusaetzlich die conftest-Umgebung.
GIT_ZEITGRENZE_S = 120


def _git(*args):
    res = subprocess.run(["git", *args], cwd=str(_REPO), capture_output=True,
                         check=False, stdin=subprocess.DEVNULL,
                         timeout=GIT_ZEITGRENZE_S)
    if res.returncode != 0:
        raise AssertionError("git %s endete mit %s: %s" % (
            " ".join(args), res.returncode, res.stderr.decode("utf-8", "replace").strip()))
    return res.stdout


def _basis_oder_skip():
    """Merge-Basis auf einem Ticket-Zweig 1342; sonst bewusster Skip mit Grund."""
    zweig = _git("rev-parse", "--abbrev-ref", "HEAD").decode("utf-8").strip()
    if not zweig.startswith(TICKET_ZWEIG):
        pytest.skip("bewusst: Vergleich mit dem Stand vor W-RK-3 gilt nur auf Zweig %s*, hier: %s"
                    % (TICKET_ZWEIG, zweig))
    basis = _git("merge-base", "origin/main", "HEAD").decode("utf-8").strip()
    assert basis, "merge-base origin/main HEAD ist leer"
    return basis


def _merk_zeilen(tabellen_pfad):
    """Merk-Zeilen (`bullet`) des Brief-Nachschlagens je Beruehrung — wie brief_preflight sie holt.

    Beruehrungen: jedes `match`-Wort der Tabelle einzeln, dazu eine, die nichts trifft (dann
    liefern nur die `immer`-Eintraege). Quelle der Zuordnung: `lade_brief_memory` und
    `match_brief_memory` (scripts/regeln_index.py), dieselben Funktionen wie
    scripts/brief_preflight.py.
    """
    eintraege = ri.lade_brief_memory(tabellen_pfad)
    beruehrungen = ["zzz_trifft_nichts"]
    for e in eintraege:
        beruehrungen += list(e.get("match") or [])
    aus = {}
    for b in beruehrungen:
        aus[b] = [e.get("bullet") for e in ri.match_brief_memory(eintraege, b)]
    return aus


_LEER = re.compile(r"[ \t\r\n]*")


def _tabellenteil_spanne(text, schluessel):
    """(anfang, ende, teil) der vollstaendigen Eigenschaft `schluessel` im Rohtext.

    Die Spanne umfasst alles, was Beispiel 5 „zeichengleich" nennt: die Einrueckung
    vor dem Schluessel, die Schluessel-Schreibweise, Leerraum vor/nach dem Doppelpunkt,
    den Originalwert samt Innenraum/Escapes und den Leerraum nach dem Wert bis zum
    Trennkomma bzw. zur schliessenden Objektklammer (Komma/Klammer selbst nicht).
    `ende` zeigt damit auf das Trennzeichen. Die Positionen liefert
    `json.JSONDecoder.raw_decode`; zwischen den Eigenschaften werden nur Leerraum,
    Doppelpunkt und Komma uebersprungen, nichts umgeschrieben (`text[anfang:ende]`
    bleibt der unveraenderte Originaltext).
    """
    entschluesseler = json.JSONDecoder()
    i = _LEER.match(text, 0).end()
    if i >= len(text) or text[i] != "{":
        raise AssertionError("Tabelle ist kein JSON-Objekt")
    i += 1  # hinter die oeffnende Objektklammer
    while True:
        anfang = i  # hier beginnt die Einrueckung des Schluessels
        i = _LEER.match(text, i).end()
        if i >= len(text):
            raise AssertionError("Tabelle endet ohne schliessende Objektklammer")
        if text[i] == "}":
            raise AssertionError("Schluessel %r fehlt auf oberster Ebene" % schluessel)
        name, i = entschluesseler.raw_decode(text, i)
        i = _LEER.match(text, i).end()
        if i >= len(text) or text[i] != ":":
            raise AssertionError("Doppelpunkt nach Schluessel %r fehlt" % name)
        i = _LEER.match(text, i + 1).end()
        _wert, i = entschluesseler.raw_decode(text, i)
        ende = _LEER.match(text, i).end()  # Leerraum nach dem Wert gehoert zum Teil
        if ende >= len(text):
            raise AssertionError("Tabelle endet ohne schliessende Objektklammer")
        if name == schluessel:
            return anfang, ende, text[anfang:ende]
        if text[ende] == ",":
            i = ende + 1
            continue
        if text[ende] == "}":
            raise AssertionError("Schluessel %r fehlt auf oberster Ebene" % schluessel)
        raise AssertionError("unerwartetes Zeichen %r nach dem Wert von %r"
                             % (text[ende], name))


def _roh_tabellenteil(text, schluessel):
    """Unveraenderter Originaltext der vollstaendigen Eigenschaft `schluessel`."""
    return _tabellenteil_spanne(text, schluessel)[2]


@pytest.fixture
def ak(tmp_path):
    """Arbeitskopie: Regel-Ordner + Tabelle als Kopie, Zielorte der Wegweiser/Uebersicht leer."""
    regeln = tmp_path / "regeln"
    shutil.copytree(_REGELN, regeln)
    tabelle = tmp_path / "regeln_lookup.json"
    shutil.copyfile(_TABELLE, tabelle)
    shutil.copytree(_QUELLEN, tmp_path / "regeln_quellen")
    return SimpleNamespace(
        regeln=regeln, verzeichnis=regeln / "MEMORY.md", tabelle=tabelle,
        lagen=tmp_path / "regeln_lagen.json",
        wegweiser=tmp_path / "wegweiser", uebersicht=tmp_path / "uebersicht.md")


# --------------------------------------------------------------------------- Beispiel 1

def test_beispiel_1_neue_regel_erscheint_in_liste_uebersicht_wegweiser_tabelle(ak):
    _erzeuge(ak)  # Ausgangslage: alles erzeugt
    name = "probe_regel_neu_w_rk_3.md"
    lage = "Probe-Lage W-RK-3"
    (ak.regeln / name).write_bytes(_regel_text("Probe Neu", [lage]).encode("utf-8"))
    # keine Liste von Hand angefasst: nur der Erzeuge-Befehl laeuft
    _erzeuge(ak)

    _prosa, liste, _archiv = _teile(ak.verzeichnis.read_text(encoding="utf-8"))
    assert _eintrags_ziele(liste).count(name) == 1, "Kopf-Liste: Eintrag fehlt oder doppelt"
    assert name in ak.uebersicht.read_text(encoding="utf-8"), "Uebersicht nennt die Datei nicht"
    wege = _wegweiser_zu_lage(ak.wegweiser, lage)
    assert len(wege) == 1, "Wegweiser der neuen Lage fehlt: %s" % len(wege)
    assert name in wege[0].read_text(encoding="utf-8")
    situationen = json.loads(ak.lagen.read_text(encoding="utf-8"))["situationen"]
    zeilen = [e for e in situationen if e.get("situation") == lage]
    assert len(zeilen) == 1 and zeilen[0].get("ziele") == [name]


# W2 #2304: ersetzt test_beispiel_1_eingecheckte_ergebnisse_sind_aktuell_und_erzeugen_ist_idempotent
# (die Erzeugnisse sind seit W2-E2 nicht mehr eingecheckt; geprueft wird jetzt Idempotenz + nicht eingecheckt).
def test_beispiel_1_erzeugen_ist_idempotent_und_erzeugnisse_sind_nicht_eingecheckt(ak):
    """Ein zweiter Lauf aendert kein Byte; Verzeichnis, Lagen-Teil und Uebersicht sind nicht eingecheckt (W2-E2).

    Das Erzeugte des Arbeitsstands stimmt mit dem selbst erzeugten Stand der echten Quellen ueberein.
    """
    _erzeuge(ak)
    erzeugt = {p: Path(p).read_bytes()
               for p in (ak.verzeichnis, ak.lagen, ak.uebersicht)}
    erzeugt_wege = {p.name: p.read_bytes() for p in sorted(ak.wegweiser.rglob("*.md"))}
    _erzeuge(ak)
    for pfad, inhalt in erzeugt.items():
        assert Path(pfad).read_bytes() == inhalt, "nicht idempotent: %s" % Path(pfad).name
    assert {p.name: p.read_bytes() for p in sorted(ak.wegweiser.rglob("*.md"))} == erzeugt_wege

    ri.stelle_erzeugnisse_bereit()  # Leser: Erzeugnisse (W2-E2) vor dem Lesen bereitstellen
    assert _lies(ak.verzeichnis) == _lies(_VERZEICHNIS), \
        "regeln/MEMORY.md ist nicht der erzeugte Stand (erzeugen laufen lassen)"
    assert (json.loads(ak.lagen.read_text(encoding="utf-8"))["situationen"]
            == _echte_situationen()), \
        "scripts/regeln_lagen.json: `situationen` ist nicht der erzeugte Stand"
    eingecheckt = _git("ls-files", "regeln/MEMORY.md", "scripts/regeln_lagen.json",
                       "docs/referenz/REFERENZ_Regelkarte-Uebersicht.md").decode("utf-8").split()
    assert not eingecheckt, "Erzeugnis ist eingecheckt: %s" % eingecheckt


# --------------------------------------------------------------------------- Beispiel 2

def test_beispiel_2_uebersicht_zeigt_abhaengigkeit_a_nach_b(ak):
    a, b, c = ("probe_regel_alpha_w_rk_3.md", "probe_regel_beta_w_rk_3.md",
               "probe_regel_gamma_w_rk_3.md")
    lage = "Probe-Lage W-RK-3"
    # A verweist auf B als Dateiname im Fliesstext (die haeufigste Form im Bestand) und auf C als
    # Markdown-Link; B und C verweisen auf nichts.
    (ak.regeln / a).write_bytes(_regel_text(
        "Alpha", [lage], "Siehe `%s` und [Gamma](%s).\n" % (b, c)).encode("utf-8"))
    (ak.regeln / b).write_bytes(_regel_text("Beta", [lage]).encode("utf-8"))
    (ak.regeln / c).write_bytes(_regel_text("Gamma", [lage]).encode("utf-8"))
    _erzeuge(ak)
    text = ak.uebersicht.read_text(encoding="utf-8")

    def kante(von, nach):
        return re.search(r"^[^\n]*%s[^\n]*(?:→|->)[^\n]*%s" % (re.escape(von), re.escape(nach)),
                         text, re.M)

    assert kante(a, b), "Abhaengigkeit A -> B (Dateiname im Text) fehlt in der Uebersicht"
    assert kante(a, c), "Abhaengigkeit A -> C (Markdown-Link) fehlt in der Uebersicht"
    assert not kante(b, a) and not kante(c, a), "Gegenrichtung steht da, die es nicht gibt"


# --------------------------------------------------------------------------- Beispiel 3

def test_beispiel_3_jede_regel_traegt_lage_jedes_werkzeug_papier_eine_art():
    """Voraussetzung aus W-RK-2 am echten Bestand: Regeln mit >=1 Lage, Werkzeug-Papiere mit Art.

    Gezaehlt wird ohne feste Zahl (149/8 stehen im Bauplan als Stand 2026-11-06; eine neue Regel
    darf diesen Test nicht brechen); die Summen werden in der Meldung genannt.
    """
    koepfe = _koepfe(_REGELN)
    ohne_kopf = [n for n, k in koepfe.items() if k is None]
    assert not ohne_kopf, "ohne Kopf: %s" % ohne_kopf
    regeln = {n: k for n, k in koepfe.items() if "lagen" in k}
    papiere = {n: k for n, k in koepfe.items() if "lagen" not in k}
    ohne_lage = [n for n, k in regeln.items()
                 if not (isinstance(k["lagen"], list) and k["lagen"]) or "art" in k]
    ohne_art = [n for n, k in papiere.items() if not k.get("art")]
    assert not ohne_lage, "Regeln ohne Lage (%s von %s): %s" % (
        len(ohne_lage), len(regeln), ohne_lage)
    assert not ohne_art, "Werkzeug-Papiere ohne Art (%s von %s): %s" % (
        len(ohne_art), len(papiere), ohne_art)
    assert regeln and papiere


def test_beispiel_3_tabelle_nennt_je_lage_alle_regeln_aus_den_koepfen():
    koepfe = _koepfe(_REGELN)
    erwartet = _lagen_zu_regeln(koepfe)
    papiere = {n for n, k in koepfe.items() if "lagen" not in k}
    eintraege = {}
    for e in _echte_situationen():
        assert e["situation"] not in eintraege, "Lage doppelt: %s" % e["situation"]
        eintraege[e["situation"]] = e.get("ziele", [])
    assert set(eintraege) == set(erwartet), "Lagen der Tabelle weichen von den Koepfen ab: " \
        "fehlt %s, zu viel %s" % (sorted(set(erwartet) - set(eintraege)),
                                 sorted(set(eintraege) - set(erwartet)))
    for lage, regeln in erwartet.items():
        assert sorted(eintraege[lage]) == sorted(regeln), "Lage %r weicht ab" % lage
    nennungen = {z for ziele in eintraege.values() for z in ziele}
    assert not (nennungen & papiere), "Werkzeug-Papier als Regel gelistet"


def test_beispiel_3_nachschlagen_nennt_alle_regeln_der_lage(capsys):
    koepfe = _koepfe(_REGELN)
    erwartet = _lagen_zu_regeln(koepfe)
    assert BAU_START_LAGE in erwartet, "Beispiel-Lage fehlt in den Koepfen"
    for lage, regeln in erwartet.items():
        code = ri.main(["lookup", "--situation", lage])
        ausgabe = capsys.readouterr().out
        assert code == 0
        fehlend = [n for n in regeln if n not in ausgabe]
        assert not fehlend, "Nachschlagen %r: fehlt %s" % (lage, fehlend)


# --------------------------------------------------------------------------- Beispiel 4

def test_beispiel_4_regel_gilt_in_drei_lagen_und_steht_in_allen_drei_wegweisern(ak):
    # W-RK-5 E2: die Regel liegt im Ordner ihrer Lage; gesucht wird ueber den Namen.
    quelle = next(p for p in sorted(_REGELN.rglob(ZWEI_EBENEN)) if "_archive" not in p.parts)
    kopf = _kopf_dict(quelle.read_text(encoding="utf-8"))
    assert kopf["lagen"] == ZWEI_EBENEN_LAGEN, "Gegeben: drei Situationen laut Kopf"
    _erzeuge(ak)
    for lage in ZWEI_EBENEN_LAGEN:
        wege = _wegweiser_zu_lage(ak.wegweiser, lage)
        assert len(wege) == 1, "Wegweiser fuer %r: %s Dateien" % (lage, len(wege))
        assert ZWEI_EBENEN in wege[0].read_text(encoding="utf-8"), "fehlt in %r" % lage
    # ein Wegweiser je Lage, nicht mehr und nicht weniger
    lagen = set(_lagen_zu_regeln(_koepfe(ak.regeln)))
    assert len(list(ak.wegweiser.rglob("*.md"))) == len(lagen)


def test_beispiel_4_eingecheckte_tabelle_fuehrt_die_regel_in_allen_drei_lagen():
    je_lage = {e["situation"]: e.get("ziele", []) for e in _echte_situationen()}
    for lage in ZWEI_EBENEN_LAGEN:
        assert ZWEI_EBENEN in je_lage.get(lage, []), "fehlt in Lage %r" % lage


# --------------------------------------------------------------------------- Beispiel 5

def test_beispiel_5_erzeugen_laesst_brief_teile_zeichengleich_und_merk_zeilen_gleich(ak):
    vorher_text = _roh_lesen(ak.tabelle)
    vorher_tab = json.loads(vorher_text)
    vorher_merk = _merk_zeilen(ak.tabelle)
    assert any(vorher_merk.values()), "Ausgangslage ohne Merk-Zeile (Test waere leer)"
    _erzeuge(ak)
    nachher_text = _roh_lesen(ak.tabelle)
    nachher_tab = json.loads(nachher_text)
    for schluessel in ("brief_memory_situationen", "cluster"):
        assert _roh_tabellenteil(nachher_text, schluessel) \
            == _roh_tabellenteil(vorher_text, schluessel), \
            "Tabellenteil %s ist nicht zeichengleich" % schluessel
    # Nur `situationen` darf sich aendern: alle anderen Schluessel bleiben wie sie waren
    # (Bauplan W-RK-3: „der Erzeuge-Befehl schreibt nur diesen Schluessel").
    assert list(nachher_tab) == list(vorher_tab)
    for schluessel in vorher_tab:
        if schluessel != "situationen":
            assert nachher_tab[schluessel] == vorher_tab[schluessel], schluessel
    assert _merk_zeilen(ak.tabelle) == vorher_merk


def test_beispiel_5_echte_tabelle_gegen_stand_vor_w_rk_3(tmp_path):
    basis = _basis_oder_skip()
    alt = tmp_path / "basis_regeln_lookup.json"
    alt.write_bytes(_git("show", "%s:scripts/regeln_lookup.json" % basis))
    alt_text = _roh_lesen(alt)
    jetzt_text = _roh_lesen(_TABELLE)
    for schluessel in ("brief_memory_situationen", "cluster"):
        assert _roh_tabellenteil(jetzt_text, schluessel) \
            == _roh_tabellenteil(alt_text, schluessel), \
            "Tabellenteil %s weicht vom Stand vor W-RK-3 ab" % schluessel
    assert _merk_zeilen(_TABELLE) == _merk_zeilen(alt), "Merk-Zeilen weichen ab"


def test_beispiel_5_tabellenteil_umfasst_die_eigenschaftsgrenzen():
    """Der geschuetzte Text reicht von der Schluessel-Einrueckung bis zum Trennzeichen.

    Regression zum Audit-Befund: ein Vergleich nur des Wert-Tokens liess Leerraum vor
    und nach dem Doppelpunkt sowie nach dem Wert vor dem Trennzeichen unsichtbar.
    """
    text = _roh_lesen(_TABELLE)
    for schluessel in ("brief_memory_situationen", "cluster"):
        anfang, ende, teil = _tabellenteil_spanne(text, schluessel)
        assert teil == text[anfang:ende]
        assert teil.lstrip().startswith('"%s"' % schluessel), \
            "%s: Spanne beginnt nicht an der Schluessel-Einrueckung" % schluessel
        assert text[ende] in ",}", "%s: Spanne endet nicht am Trennzeichen" % schluessel
        # Eine zusaetzliche Leerstelle vor dem Doppelpunkt ist semantisch gleiches JSON,
        # muss aber den Textvergleich aendern.
        pos = anfang + teil.index(":")
        mut = text[:pos] + " " + text[pos:]
        assert json.loads(mut) == json.loads(text)
        assert _roh_tabellenteil(mut, schluessel) != teil, \
            "%s: Leerraum vor dem Doppelpunkt bleibt unsichtbar" % schluessel


# --------------------------------------------------------------------------- Beispiel 6

def _hand_zeilen(liste_zeilen):
    """Die zwei Hand-Zeilen (Wortlaut) aus einer Eintrags-Liste des Standes vor W-RK-3."""
    zeilen = []
    for z in liste_zeilen:
        m = ri._LINK.search(z) if re.match(r"^- ", z) else None
        if m and ri._normalisiere_ziel(m.group(1)) in HAND_ZEILEN_ZIELE:
            zeilen.append(z)
    assert len(zeilen) == len(HAND_ZEILEN_ZIELE), "Hand-Zeilen im Ausgangsstand: %s" % zeilen
    return zeilen


def test_beispiel_6_erzeugen_aendert_nur_die_eintrags_liste(ak):
    prosa, _liste, archiv = _teile(ak.verzeichnis.read_text(encoding="utf-8"))
    # Die Liste durch von Hand geschriebene Zeilen ersetzen: sie muessen verschwinden, Prosa und
    # Archiv-Block muessen bleiben.
    falsch = ["- [Hand A](hand_zeile_a_gibt_es_nicht.md) — von Hand",
              "- [Hand B](hand_zeile_b_gibt_es_nicht.md) — von Hand"]
    ak.verzeichnis.write_bytes("\n".join(prosa + falsch + [""] + archiv).encode("utf-8"))
    _erzeuge(ak)
    prosa2, liste2, archiv2 = _teile(ak.verzeichnis.read_text(encoding="utf-8"))
    assert prosa2 == prosa, "Erklaer-Text oben veraendert"
    assert archiv2 == archiv, "Archiv-Block unten veraendert"
    ziele = _eintrags_ziele(liste2)
    assert not [z for z in ziele if z and z.startswith("hand_zeile_")], "Hand-Zeile blieb stehen"
    # Die zwei verschobenen Hand-Zeilen stehen im Archiv-Block (je genau einmal), nicht in der Liste.
    # (Die Arbeitskopie traegt den Stand des Ticket-Ordners; vor dem Verschieben ist das rot.)
    assert not [z for z in ziele if z in HAND_ZEILEN_ZIELE], "Hand-Zeile steht in der Liste"
    for ziel in HAND_ZEILEN_ZIELE:
        im_archiv = [z for z in archiv2 if re.match(r"^- ", z) and ziel in z]
        assert len(im_archiv) == 1, "%s: %s Zeilen im Archiv-Block" % (ziel, len(im_archiv))
    koepfe = _koepfe(ak.regeln)
    regeln = sorted(n for n, k in koepfe.items() if "lagen" in k)
    papiere = {n for n, k in koepfe.items() if "lagen" not in k}
    for n in regeln:
        assert ziele.count(n) == 1, "Regel %s: %s Eintraege" % (n, ziele.count(n))
    assert not (papiere & set(ziele)), "Werkzeug-Papier in der Eintrags-Liste"


def _e9_zerlegung(text):
    """(fest_vorn, e9_bereich, fest_hinten, archiv) der Prosa; e9_bereich = Zeilen dazwischen."""
    prosa, _liste, archiv = _teile(text)
    vorn = next(i for i, z in enumerate(prosa) if z.startswith(NAMENSREGEL_ANFANG))
    hinten = next(i for i, z in enumerate(prosa) if z.startswith(E9_FOLGE_ANFANG))
    assert vorn < hinten
    return prosa[:vorn + 1], prosa[vorn + 1:hinten], prosa[hinten:], archiv


def test_beispiel_6_echtes_verzeichnis_gegen_stand_vor_w_rk_3():
    basis = _basis_oder_skip()
    alt = _lf(_git("show", "%s:regeln/MEMORY.md" % basis).decode("utf-8"))
    vorn0, e9_0, hinten0, archiv0 = _e9_zerlegung(alt)
    jetzt = _lies(_VERZEICHNIS)
    vorn1, e9_1, hinten1, archiv1 = _e9_zerlegung(jetzt)
    hand = _hand_zeilen(_teile(alt)[1])
    assert vorn1 == vorn0, "Kopf-Prosa vor dem E9-Absatz (Kommentar, Prioritaeten, Namensregel) veraendert"
    assert hinten1 == hinten0, "Kopf-Prosa nach dem E9-Absatz veraendert"
    # Archiv-Block = Stand vor W-RK-3 plus genau die zwei verschobenen Hand-Zeilen (je einmal)
    for z in hand:
        assert archiv1.count(z) == 1, "Hand-Zeile nicht genau einmal im Archiv-Block: %s" % z[:60]
        assert z not in _teile(jetzt)[1], "Hand-Zeile steht noch in der Eintrags-Liste"
    rest = list(archiv1)
    for z in hand:
        rest.remove(z)
    assert rest == archiv0, "Archiv-Block ausser den zwei Hand-Zeilen veraendert"
    assert any(z.strip(" >") for z in e9_0), "Ausgangslage ohne E9-Absatz"
    assert any(z.strip(" >") for z in e9_1), "E9-Absatz fehlt jetzt ganz"


def test_beispiel_6_e9_aussagen_zum_nur_anfuegenden_erzeugen_sind_aktualisiert():
    kopf = "\n".join(_teile(_lies(_VERZEICHNIS))[0])
    noch_da = [m for m in E9_ALT_MARKEN if m in kopf]
    assert not noch_da, "ueberholte Aussage steht noch im Erklaer-Text: %s" % noch_da
    assert "erzeugen" in kopf, "Erklaer-Text nennt den Erzeuge-Befehl nicht"
