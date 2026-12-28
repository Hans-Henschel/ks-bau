"""Pruef-Freigaben aus Tabelle A lesen, ohne Karte oder Belege zu veraendern.

Bestand wird am Stichtag festgeschrieben, nicht aus der heutigen Karte erraten.
Mess-Belege haben vier Pflichtfelder: modell, pruef_arten, urteil, pruefziffer.
"""
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys

_HIER = str(Path(__file__).resolve().parent)
if _HIER not in sys.path:
    sys.path.insert(0, _HIER)
import modellkarte_tabellen

KARTE = Path("docs/referenz/REFERENZ_Modell-Kategorien-v0.md")
# Werkzeug-Beleg der Modellkarte, kein Papier der Werkstatt: relativ zum Werkzeug-Ort (Vertrag §7.2).
# Produkt-Konfiguration (Etappe 5.1b, #3547): Kopie des Werkstatt-Belegs pruefer_messung/bestand_2026-12-02;
# der Beleg bleibt in der Werkstatt, das Produkt liest kein Werkstatt-Papier.
BESTAND = Path("config/pruefer_bestand.md")
ARTEN = frozenset({"plan", "audit", "treue"})
URTEILE = frozenset({"freigabereif", "nicht freigabereif", "unklar"})
MARKER = "Freigabe-Verweis:"


def pruefziffer(daten):
    """12 Hex, gleicher kanonischer JSON-Vertrag wie pruefer_messung.py."""
    ohne = {k: v for k, v in daten.items() if k != "pruefziffer"}
    text = json.dumps(ohne, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _datum(text):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError("ungueltiges Datum: " + text)
    datetime.date.fromisoformat(text)
    return text


def _ziffer_pruefen(daten):
    if not isinstance(daten, dict):
        raise ValueError("Beleg ist kein JSON-Objekt")
    if daten.get("pruefziffer") != pruefziffer(daten):
        raise ValueError("Prüfziffer fehlt oder stimmt nicht")


def _bestand(pfad):
    text = Path(pfad).read_text(encoding="utf-8")
    abschnitt = re.search(r"^## Bestand am Stichtag\s*\n(.*?)(?=^## |\Z)",
                          text, re.M | re.S)
    blocks = re.findall(r"```json\s*\n(.*?)\n```", abschnitt[1] if abschnitt else "", re.S)
    if len(blocks) != 1:
        raise ValueError("Bestandsliste: genau ein JSON-Block am Stichtag erforderlich")
    daten = json.loads(blocks[0])
    _ziffer_pruefen(daten)
    _datum(daten["stichtag"])
    modelle = daten["basismodelle"]
    if (not isinstance(modelle, list) or not all(isinstance(m, str) and m.strip() for m in modelle)
            or len(set(modelle)) != len(modelle)):
        raise ValueError("Bestandsliste: basismodelle muss eine eindeutige Namensliste sein")
    return frozenset(modelle)


def _karte(pfad):
    # Derselbe Markdown-Tabellenleser wie die bestehende Auswahl-Engine.
    from modellkarte import _finde_header, _parse_tabelle
    zeilen = Path(pfad).read_text(encoding="utf-8").splitlines()
    try:
        saetze = _parse_tabelle(zeilen, _finde_header(zeilen, "basismodell", "hersteller"))
        for satz in saetze:
            modellkarte_tabellen.freigaben(satz["freigabe"])
    except modellkarte_tabellen.ModellkarteError as exc:
        raise ValueError("Modellkarte nicht lesbar: " + str(exc)) from exc
    result = {}
    for satz in saetze:
        basis = satz["basismodell"]
        if basis in result:
            raise ValueError("doppeltes Basismodell: " + basis)
        result[basis] = satz
    if not result:
        raise ValueError("Tabelle A ist leer")
    return result


def _verweise(zelle):
    if MARKER not in zelle:
        raise ValueError("Prüf-Freigabe ohne Beleg")
    if zelle.count(MARKER) != 1:
        raise ValueError("mehrfacher Freigabe-Verweis")
    teile = zelle.split(MARKER, 1)[1].strip().split(" · ")
    result = {}
    for teil in teile:
        match = re.fullmatch(r"([a-z, ]+):\s*(.+)", teil.strip())
        if not match:
            raise ValueError("ungueltiger Verweis-Teil: " + teil)
        arten = [a.strip() for a in match[1].split(",")]
        if not set(arten) <= ARTEN or len(set(arten)) != len(arten):
            raise ValueError("ungueltige oder doppelte Prüf-Art: " + match[1])
        form = match[2]
        bestand = re.fullmatch(r"Bestand Hans (\d{4}-\d{2}-\d{2})", form)
        hans_wort = re.fullmatch(r"Hans-Wort (\d{4}-\d{2}-\d{2})", form)
        mess = re.fullmatch(r"Mess-Beleg (\S+)(?: Behalten Hans (\d{4}-\d{2}-\d{2}))?", form)
        if bestand:
            verweis = {"form": "bestand", "datum": _datum(bestand[1])}
        elif hans_wort:
            verweis = {"form": "hans_wort", "datum": _datum(hans_wort[1])}
        elif mess:
            verweis = {"form": "mess", "pfad": mess[1],
                       "behalten": _datum(mess[2]) if mess[2] else None}
        else:
            raise ValueError("ungueltige Verweisform: " + form)
        verweis["arten"] = frozenset(arten)
        for art in arten:
            if art in result:
                raise ValueError("Prüf-Art doppelt in Verweis-Teilen: " + art)
            result[art] = verweis
    return result


def _mess(verweis, wurzel, basis, karte_pfad):
    rel = Path(verweis["pfad"])
    pfad = (wurzel / rel).resolve()
    if rel.is_absolute() or not pfad.is_relative_to(wurzel.resolve()):
        raise ValueError("Mess-Beleg muss innerhalb der Wurzel liegen")
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    _ziffer_pruefen(daten)
    modell = daten.get("modell")
    if not isinstance(modell, str) or not modell.strip():
        raise ValueError("Mess-Beleg: modell fehlt oder ist ungueltig")
    from modellkarte import ModellkarteError, _finde_header, _parse_tabelle
    zeilen = Path(karte_pfad).read_text(encoding="utf-8").splitlines()
    try:
        wege = _parse_tabelle(zeilen, _finde_header(zeilen, "cli", "model"))
    except ModellkarteError as exc:
        raise ValueError("Mess-Beleg: Modell-Zuordnung nicht lesbar: " + str(exc)) from exc
    # pruefer_messung.main schreibt cli:modell; Tabelle B traegt nur die Modell-ID.
    # Rohe Modell-IDs sind ebenfalls Teil des Beleg-Vertrags. Nur den CLI-Praefix
    # abtrennen, nicht etwa den :free-Suffix einer provider/modell:free-ID.
    # R2 (#3299): Zuordnung je Basismodell ueber alle Wege, kein Weg-Zwang.
    spec = re.fullmatch(r"[a-z][a-z0-9_-]*:(.+)", modell)
    modell_id = spec[1] if spec else modell
    zuordnung = {s.get("basismodell") for s in wege if s.get("model") == modell_id}
    if zuordnung != {basis}:
        raise ValueError(f"Mess-Beleg gehört zu anderem Modell (Modell {modell})")
    arten = daten.get("pruef_arten")
    if (not isinstance(arten, list) or not arten
            or not all(isinstance(a, str) and a in ARTEN for a in arten)
            or len(set(arten)) != len(arten)):
        raise ValueError("Mess-Beleg: pruef_arten fehlt oder ist ungueltig")
    if daten.get("urteil") not in URTEILE:
        raise ValueError("Mess-Beleg: urteil fehlt oder ist ungueltig")
    if not verweis["arten"] <= set(arten):
        raise ValueError("Prüf-Arten stimmen nicht mit dem Mess-Beleg überein")
    return daten


def _pruefen(basis, verweis, bestand, wurzel, karte_pfad):
    neu = basis not in bestand
    # Hans' Entscheid #3299, 2026-12-03/04: bewusste Neuaufnahme ohne Messung.
    # Bestandspruefer behalten ihren getrennten Uebergangsvertrag.
    if verweis["form"] == "hans_wort":
        if not neu:
            return False, "Hans-Wort ist nur für Neuaufnahmen gültig; Bestand nutzt Bestand Hans"
        arten = ",".join(sorted(verweis["arten"]))
        return True, f"Neuaufnahme per Hans-Wort, ohne Messung (Prüf-Arten: {arten})"
    if verweis["form"] == "bestand":
        if neu:
            return False, "Neuaufnahme ohne Mess-Beleg (Bestand Hans ist nur für Bestand gültig)"
        return True, ""
    daten = _mess(verweis, wurzel, basis, karte_pfad)
    anzeige = " (Modell %s, Weg %s)" % (daten.get("modell", basis), daten.get("weg", "nicht angegeben"))
    if neu and daten["urteil"] != "freigabereif":
        return False, "Neuaufnahme ohne Mess-Beleg mit Urteil freigabereif" + anzeige
    if not neu and daten["urteil"] == "nicht freigabereif" and not verweis["behalten"]:
        # Bestands-Urteil ist kein automatischer Ausschluss; nur der Waechter ist rot.
        return True, "heutiger Prüfer unter Schwelle ohne Behalten" + anzeige
    return True, ""


def _pfade(karte_pfad, wurzel, bestand_pfad):
    # Karte, Bestand und Mess-Belege gehoeren zusammen (Werkzeug-Daten): ohne Parameter `wurzel` alle aus
    # dem Werkzeug-Ort wie die Auswahl (`modellkarte`, Code-Ort), unabhaengig von Arbeitsverzeichnis und
    # Orts-Variablen. Ein ausdruecklich genannter `wurzel`-Baum traegt seine eigene Karte und Belege.
    if wurzel is None:
        import modellkarte
        wurzel = modellkarte._REPO_ROOT
        if karte_pfad is None:
            karte_pfad = modellkarte._REFERENZ_PFAD
    wurzel = Path(wurzel)
    return (Path(karte_pfad) if karte_pfad is not None else wurzel / KARTE,
            wurzel, Path(bestand_pfad) if bestand_pfad is not None else wurzel / BESTAND)


def freigabe_gueltig(basismodell, pruef_art, *, karte_pfad=None, wurzel=None, bestand_pfad=None):
    """(waehlbar, lauter Grund); Bestands-Untergrenze betrifft nur den Waechter."""
    neu = False
    try:
        karte_pfad, wurzel, bestand_pfad = _pfade(karte_pfad, wurzel, bestand_pfad)
        bestand = _bestand(bestand_pfad)
        neu = basismodell not in bestand
        karte = _karte(karte_pfad)
        satz = karte.get(basismodell)
        if not satz or "pruefung" not in {t.strip() for t in satz.get("freigabe", "").split(",")}:
            return False, "Prüf-Freigabe ohne Beleg (keine Karten-Freigabe)"
        verweise = _verweise(satz.get("beleg/ableitung", ""))
        if pruef_art not in ARTEN:
            return False, "unbekannte Prüf-Art: %s" % pruef_art
        if pruef_art not in verweise:
            return False, "Prüf-Freigabe ohne Beleg für " + pruef_art.capitalize()
        return _pruefen(basismodell, verweise[pruef_art], bestand, wurzel, karte_pfad)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        prefix = "Neuaufnahme ohne Mess-Beleg: " if neu else "Prüf-Freigabe ohne Beleg: "
        return False, prefix + str(exc)


def waechter(*, karte_pfad=None, wurzel=None, bestand_pfad=None):
    """Struktur- und Entscheidungsfehler rot; ausgelassene Prüf-Arten sind erlaubt."""
    result = []

    def rot(text):
        result.append({"severity": "🔴", "text": text})

    try:
        karte_pfad, wurzel, bestand_pfad = _pfade(karte_pfad, wurzel, bestand_pfad)
        bestand = _bestand(bestand_pfad)
        karte = _karte(karte_pfad)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        rot("Prüf-Freigabe: " + str(exc))
        return result
    for basis, satz in karte.items():
        if "pruefung" not in {t.strip() for t in satz.get("freigabe", "").split(",")}:
            continue
        try:
            verweise = _verweise(satz.get("beleg/ableitung", ""))
            gesehen = set()
            for verweis in verweise.values():
                if id(verweis) in gesehen:
                    continue
                gesehen.add(id(verweis))
                ok, grund = _pruefen(basis, verweis, bestand, wurzel, karte_pfad)
                if ok and verweis["form"] == "hans_wort":
                    result.append({"severity": "🟡", "text": basis + ": " + grund})
                elif not ok or grund:
                    rot(basis + ": " + grund)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            prefix = "Neuaufnahme ohne Mess-Beleg: " if basis not in bestand else ""
            rot(basis + ": " + prefix + str(exc))
    return result
