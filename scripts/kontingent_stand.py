"""Kontingent bewerten und anzeigen; die Modellwahl nutzt denselben Stand (E3).

Abhaengigkeiten: cockpit_orca_limits.lesen, commandcode_kontingent.lesen,
model_registry; kein Cache.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
import os
import subprocess
import sys

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import model_registry

try:
    ZONE = ZoneInfo("Europe/Berlin")
except ZoneInfoNotFoundError:
    ZONE = timezone.utc  # Ohne tzdata: explizite UTC statt Import-Abbruch.


# Einspritzbare Leser-Naht fuer Tests; produktiv kein Import oder Cache hier.
lesen = None
commandcode_lesen = None  # Eigene Systemgrenzen-Naht; lesen ersetzt beide.
COMMANDCODE_QUELLE = "pi /commandcode-quota"

VOLL = 100  # W-MW-2 Statusregeln, nicht die Anzeige-Warnschwelle 95.
QUELLE = "Orca (Verlauf und Kommando)"
FENSTER_HINWEIS = "5-Stunden-Fenster unbekannt"
# Leser-Vertrag: cockpit_orca_limits.ANDERE und commandcode_kontingent._parse.
# Zusaetzliche lange Fenster bleiben beim Minimum wirksam.
LANGE_FENSTER = {
    "commandcode": frozenset({"Woche", "Monat"}),
    "opencode-go": frozenset({"Woche", "Monat"}),
    "openai": frozenset({"Woche"}),
    "agy": frozenset({"Woche"}),
}


def _hinweis(text):
    print("[kontingent] HINWEIS: " + text, file=sys.stderr)


def _pruefe_zeilen(zeilen, textfelder):
    """Nur den von Bewertung/Anzeige genutzten Vertrag der Leser pruefen."""
    if not isinstance(zeilen, list):
        raise ValueError("Leser-Format")
    for zeile in zeilen:
        if not isinstance(zeile, dict):
            raise ValueError("Leser-Format")
        for feld in textfelder:
            if not isinstance(zeile[feld], str):
                raise ValueError("Leser-Format")
        prozent = zeile["prozent"]
        if prozent is not None and (type(prozent) not in (int, float)
                                    or not math.isfinite(prozent)):
            raise ValueError("Leser-Format")
        for feld in ("stand", "reset"):
            wert = zeile[feld]
            if wert is not None:
                if not isinstance(wert, str):
                    raise ValueError("Leser-Format")
                zeit = datetime.fromisoformat(wert)
                if zeit.utcoffset() is None:
                    raise ValueError("Leser-Format")
                # Auch die spaetere Umrechnung muss innerhalb des Schutzes gehen.
                zeit.astimezone(ZONE).astimezone(timezone.utc)


def _vorgabe_lesen(*, jetzt=None):
    from cockpit_orca_limits import lesen as orca_lesen
    def commandcode(**kw):
        if commandcode_lesen is not None:
            return commandcode_lesen(**kw)
        # Import und Aufruf gehoeren gemeinsam zur isolierten Systemgrenze.
        import commandcode_kontingent
        return commandcode_kontingent.lesen(**kw)
    kw = {} if jetzt is None else dict(jetzt=jetzt)
    with ThreadPoolExecutor(max_workers=2) as pool:  # Zwei unabhaengige Quellen parallel.
        orca = pool.submit(orca_lesen, **kw)
        cc = pool.submit(commandcode, **kw)
        stand = orca.result()  # Orca-Ausfall behaelt den bisherigen Rueckweg.
        try:
            neu = cc.result()
            _pruefe_zeilen(neu['anbieter'], ('anbieter', 'fenster'))
            _pruefe_zeilen(neu['kurze_fenster'], ('anbieter', 'fenster'))
            if neu['hinweis']:
                raise ValueError('Command Code nicht lesbar')
        except Exception:  # Nur neutraler Grund; niemals Fremdtext melden.
            _hinweis('Command Code nicht lesbar')
            zeit = datetime.now(ZONE) if jetzt is None else jetzt
            neu = dict(anbieter=[dict(anbieter='Command Code', fenster='Monat',
                                       prozent=None, stand=zeit.isoformat(), reset=None)],
                       kurze_fenster=[])
    if not stand['lesbar']:
        return stand
    return dict(stand,
                anbieter=[z for z in stand['anbieter'] if z['anbieter'] != 'Command Code'] + neu['anbieter'],
                kurze_fenster=[z for z in stand['kurze_fenster'] if z['anbieter'] != 'Command Code'] + neu['kurze_fenster'])


def lies(*, jetzt=None):
    """Ein Leser-Aufruf; aus und Prozessfehler sind unlesbar, ohne Rohtexte.

    Ohne ausdrueckliches `jetzt` liest der Leser mit seiner eigenen Uhr (nach dem
    Abruf); die Bewertung nimmt ihre Uhr ebenfalls erst danach.
    """
    if os.environ.get("KS_KONTINGENT_LESEN") == "aus":
        grund = "KS_KONTINGENT_LESEN=aus: nicht gelesen"
    else:
        try:
            leser = lesen
            if leser is None:
                leser = _vorgabe_lesen
            stand = leser() if jetzt is None else leser(jetzt=jetzt)
            if not isinstance(stand, dict):
                raise ValueError("Leser-Format")
            grund = stand["hinweis"]
            if not isinstance(stand["lesbar"], bool) or not isinstance(grund, str):
                raise ValueError("Leser-Format")
            if stand["lesbar"]:
                _pruefe_zeilen(stand["konten"], ("konto",))
                _pruefe_zeilen(stand["anbieter"], ("anbieter", "fenster"))
                _pruefe_zeilen(stand["kurze_fenster"], ("anbieter", "fenster"))
                return stand
        except subprocess.TimeoutExpired:
            grund = "Orca antwortet nicht innerhalb der Leser-Zeitgrenze"
        except OSError:
            grund = "Orca-Aufruf nicht moeglich"
        except subprocess.CalledProcessError:
            grund = "Orca-Aufruf nicht erfolgreich"
        except Exception:  # noqa: BLE001
            # Systemgrenze zu Orca: auch unerwartete Leser-/Dekodierfehler
            # lassen den Merker gelten; Rohtexte koennen Kontodaten enthalten.
            grund = "Orca-Stand nicht lesbar"
    _hinweis(grund)
    return dict(lesbar=False, hinweis=grund, konten=[], anbieter=[], kurze_fenster=[])


def stand_wert(kontingent):
    """`None` = selbst lesen, `False` = nicht lesen, sonst der hineingereichte Stand."""
    if kontingent is None:
        return lies()
    if kontingent is False:
        return None
    return kontingent


def uebersprungen_meldung(wert):
    """Meldung fuer ein wegen leer uebersprungenes Konto (nie AUSFALL/FEHLER)."""
    return ("[kontingent] HINWEIS: %s übersprungen; Quelle %s; Stand %s; "
            "zurück am %s" % (wert["konto"], wert["quelle"],
                              _anzeige_zeit(wert["stand"]),
                              _kurze_zeit(wert["bis"])))


def override_meldung(wert):
    """Meldung fuer einen ausdruecklich gesetzten Pruefer auf leerem Konto."""
    return ("[kontingent] HINWEIS: %s ist leer; Override läuft trotzdem; "
            "Quelle %s; Stand %s; zurück am %s"
            % (wert["konto"], wert["quelle"], _anzeige_zeit(wert["stand"]),
               _kurze_zeit(wert["bis"])))


def zeitpunkt(wert):
    """Rueckkehr als UTC-Zeitpunkt; keine Wanduhrvergleiche in der Doppelstunde."""
    if isinstance(wert, dict):
        wert = wert["bis"]
    if wert is None:
        return None
    if isinstance(wert, str):
        wert = datetime.fromisoformat(wert)
    return wert.astimezone(timezone.utc)


def merker_zeit(stempel):
    """Unveraenderten Sekunden-Stempel des Merkers als Zeitpunkt lesen."""
    return None if stempel is None else datetime.fromtimestamp(stempel, timezone.utc)


def zeit_wahl(werte, *, spaeteste=False):
    """Fruehesten/spaetesten vorhandenen Zeitpunkt waehlen, erst danach rendern."""
    zeiten = [zeitpunkt(w) for w in werte if w is not None]
    return (max if spaeteste else min)(zeiten, default=None)


def frueheste_rueckkehr(eintraege, zulaessig):
    """Nur fuer diesen Aufruf zulaessige Leer-Tupel (cli, Modell, Familie, bis)."""
    return zeit_wahl(e[3] for e in eintraege if zulaessig(e))


def _zonen_zusatz(zeit):
    """Doppelte Herbststunde eindeutig machen; UTC-Fallback bleibt sichtbar."""
    if ZONE is timezone.utc:
        return " UTC"
    if zeit.replace(fold=0).utcoffset() != zeit.replace(fold=1).utcoffset():
        return zeit.strftime(" %Z")
    return ""


def bis_kurz(wert):
    """Berliner `YYYY-MM-DD HH:MM`; Zone bei Doppelstunde oder ohne tzdata."""
    bis = zeitpunkt(wert)
    if bis is None:
        return None
    zeit = bis.astimezone(ZONE)
    return zeit.strftime("%Y-%m-%d %H:%M") + _zonen_zusatz(zeit)


def _kurze_zeit(wert):
    if wert is None:
        return "unbekannt"
    zeit = _zeit(wert)
    return zeit.strftime("%d.%m. %H:%M") + _zonen_zusatz(zeit)


def _zeit(wert):
    return None if wert is None else datetime.fromisoformat(wert).astimezone(ZONE)


def _iso(wert):
    return None if wert is None else wert.astimezone(ZONE).isoformat()


def _messzeitpunkt_gueltig(stand, jetzt):
    """Nur vorhandene, nicht zukuenftige Messungen sind verwertbar."""
    return stand is not None and zeitpunkt(stand) <= zeitpunkt(jetzt)


def _fenster(zeile, jetzt):
    prozent = zeile["prozent"]
    stand, reset = _zeit(zeile["stand"]), _zeit(zeile["reset"])
    wert = dict(status="ungewiss", hinten=False, bis=None, prozent=prozent,
                stand=_iso(stand), reset=_iso(reset), grund="Zahl unbekannt")
    if prozent is None:
        return wert
    # Verstrichene Zeit statt Wanduhrzeit: der Herbst-Tag hat 25 Stunden.
    jetzt_utc = jetzt.astimezone(timezone.utc)
    reset_utc = None if reset is None else reset.astimezone(timezone.utc)
    if reset_utc is not None and reset_utc <= jetzt_utc:
        wert["grund"] = "Reset erreicht; neue Messung fehlt"
        return wert
    # Alte Werte desselben Resetfensters bleiben Obergrenzen. Nur der
    # erreichte Reset beendet ihre Wirkung, nicht das Alter der Messung.
    gemessen = _messzeitpunkt_gueltig(stand, jetzt)
    if prozent >= VOLL:
        if reset is not None and gemessen:
            wert.update(status="leer", bis=_iso(reset), grund="Fenster ausgeschoepft")
        else:
            wert.update(hinten=True, grund="Messzeitpunkt ungewiss oder Reset unbekannt")
    elif reset is not None and gemessen:
        wert.update(status="ok", grund="Rest im gemessenen Fenster")
    else:
        wert["grund"] = "Messzeitpunkt ungewiss oder Reset unbekannt"
    return wert


def _rang(wert):
    rang = 3 if wert["status"] == "leer" else 2 if wert["hinten"] else 1 if wert["status"] == "ungewiss" else 0
    bis = _zeit(wert["bis"])
    return rang, bis.timestamp() if bis is not None else 0


def _menge(zeilen, jetzt, *, konto):
    """Rest-Obergrenze im laufenden langen Fenster, ohne weitere Abfrage.

    0,25 h aus rest_h() der Kontingent-Probe #5540 begrenzt den Nenner.
    Unvollstaendige Werte behalten ihr Minimum zur Anzeige, nicht zur Ordnung.
    """
    werte = []
    for z in zeilen:
        reset = zeitpunkt(z["reset"])
        prozent = z["prozent"]
        if (type(prozent) not in (int, float) or not math.isfinite(prozent) or prozent < 0
                or reset is None or reset <= jetzt.astimezone(timezone.utc)
                or not _messzeitpunkt_gueltig(_zeit(z["stand"]), jetzt)):
            continue
        stunden = max(.25, (reset - jetzt.astimezone(timezone.utc)).total_seconds() / 3600)
        rest = max(0, 100 - prozent)
        werte.append((rest / stunden, rest, z["reset"]))
    if not werte:
        return dict(menge="fehlend", rest_je_stunde=None, rest_prozent=None, rest_bis=None)
    rate, rest, reset = min(werte, key=lambda w: w[0])
    vorhanden = {z["fenster"] for z in zeilen}
    vollstaendig = (len(werte) == len(zeilen)
                    and LANGE_FENSTER.get(konto, frozenset()).issubset(vorhanden))
    return dict(menge="bekannt" if vollstaendig else "unvollstaendig",
                rest_je_stunde=rate, rest_prozent=rest, rest_bis=reset)


def rest_text(wert):
    """Dieselben Restwerte fuer Anzeige und Wahl-Grund; fehlend bleibt unbekannt."""
    if wert.get("rest_je_stunde") is None:
        return "frei unbekannt"
    rate = f'{wert["rest_je_stunde"]:.2f}'.replace(".", ",")
    text = (f'frei {wert["rest_prozent"]:g} % bis {bis_kurz(wert["rest_bis"])}, '
            f'{rate} je Stunde')
    if wert.get("menge") == "unvollstaendig":
        text += " (unvollstaendig)"
    if wert.get("hinweis"):
        text += " · " + wert["hinweis"]
    return text


def bewerte(stand, cli, model, konto, *, jetzt=None):
    """Schlechtestes Fenster entscheidet; Claude-Zahlen nur zur Anzeige."""
    jetzt = datetime.now(ZONE) if jetzt is None else jetzt.astimezone(ZONE)
    basis = dict(konto=konto, cli=cli, model=model, status="ungewiss", hinten=False,
                 bis=None, prozent=None, stand=None, reset=None, quelle=QUELLE,
                 grund="Keine Leser-Zeile", fenster=[], kurz=[], hinweis=FENSTER_HINWEIS,
                 menge="fehlend", rest_je_stunde=None, rest_prozent=None, rest_bis=None)
    if konto == 'commandcode':
        basis['quelle'] = COMMANDCODE_QUELLE
    if not stand["lesbar"]:
        basis.update(status="fehler", grund=stand["hinweis"])
        return basis
    namen = {"openai": "ChatGPT/Codex", "opencode-go": "opencode-go",
             "agy": "Agy (Gemini)", "commandcode": "Command Code"}
    if konto == "claude:anthropic":
        zeilen = stand["konten"]
        zuordnung = "Claude: Zuordnung zum Kindprozess offen"
    else:
        name = namen.get(konto)
        zeilen = [z for z in stand["anbieter"] if name is not None and z["anbieter"] == name]
        basis["kurz"] = [z for z in stand["kurze_fenster"]
                         if name is not None and z["anbieter"] == name]
        zuordnung = ("Agy: Zahl gilt nur fuer Gemini" if konto == "agy" and
                     not model.startswith("agy/gemini-") else None)
    basis["fenster"] = zeilen
    if zeilen:
        basis.update(max((_fenster(z, jetzt) for z in zeilen), key=_rang))
    # Kurzer Rest ist kein Beleg fuer langen Rest. Nur ein voller kurzer
    # Stand (leer oder hinten) kann die Bewertung des langen verschlechtern.
    kurze_werte = [_fenster(z, jetzt) for z in basis["kurz"]]
    wirksam = [w for w in kurze_werte if w["status"] == "leer" or w["hinten"]]
    if wirksam:
        basis.update(max([basis, *wirksam], key=_rang))
    if any(w["status"] in {"ok", "leer"} for w in kurze_werte):
        basis["hinweis"] = ""
    if zuordnung is not None:
        basis.update(status="ungewiss", hinten=False, bis=None, grund=zuordnung)
    else:
        basis.update(_menge(zeilen, jetzt, konto=konto))
    return basis


def _registry_hinweis(text):
    _hinweis(text.replace("AUSFALL", "nicht erreichbar").replace("FEHLER", "Problem"))


def _kandidaten():
    return (model_registry.alle_kandidaten(melder=_registry_hinweis)
            + model_registry.zen_reserve_kandidaten(melder=_registry_hinweis))


def konten_ohne_zahl(stand, kandidaten=None, *, jetzt=None):
    """Freigegebene Konten ohne Zahl/Zuordnung, nicht bloss veraltete Zahlen."""
    kandidaten = _kandidaten() if kandidaten is None else kandidaten
    out, gesehen = [], set()
    # Dieselbe gelesene Quelle, nur die langen Fenster: weder weiterer Abruf
    # noch Einfluss auf bewerte() fuer die Wahl oder Mutation des Standes.
    lange = dict(stand, kurze_fenster=[])
    for k in kandidaten:
        key = model_registry.konto(k["model"], k["cli"])
        w = bewerte(lange, k["cli"], k["model"], key, jetzt=jetzt)
        luecke = (not w["fenster"] or all(z["prozent"] is None for z in w["fenster"])
                  or key == "claude:anthropic" or
                  (key == "agy" and not k["model"].startswith("agy/gemini-")))
        ident = (key, w["grund"])
        if w["status"] == "ungewiss" and luecke and ident not in gesehen:
            gesehen.add(ident)
            out.append(dict(konto=key, grund=w["grund"]))
    return out


def _anzeige_zeit(wert):
    return "unbekannt" if wert is None else _zeit(wert).strftime("%d.%m.%Y %H:%M %Z")


def main(argv=None, *, jetzt=None, kandidaten=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Stand als JSON anzeigen")
    args = parser.parse_args(argv)
    jetzt = None if jetzt is None else jetzt.astimezone(ZONE)
    stand = lies(jetzt=jetzt)
    jetzt = datetime.now(ZONE) if jetzt is None else jetzt
    kandidaten = _kandidaten() if kandidaten is None else kandidaten
    konten, gesehen = [], set()
    for k in kandidaten:
        key = model_registry.konto(k["model"], k["cli"])
        w = bewerte(stand, k["cli"], k["model"], key, jetzt=jetzt)
        ident = (key, w["status"], w["grund"])
        if ident not in gesehen:
            gesehen.add(ident)
            konten.append(w)
    ohne = konten_ohne_zahl(stand, kandidaten, jetzt=jetzt)
    bericht = dict(konten=konten, konten_ohne_zahl=ohne)
    if args.json:
        print(json.dumps(bericht, ensure_ascii=False))
    else:
        for w in konten:
            print(f'[kontingent] HINWEIS: {w["konto"]}: {w["status"]}; Prozent {w["prozent"]}; '
                  f'Stand {_anzeige_zeit(w["stand"])}; zurueck {_anzeige_zeit(w["bis"])}; '
                  f'Quelle {w["quelle"]}; {w["grund"]}; {rest_text(w)}'
                  + ('; ' + w['hinweis'] if w['hinweis'] else ''))
            for z in w["fenster"] + w["kurz"]:
                label = z["konto"] if w["konto"] == "claude:anthropic" else z["fenster"]
                if not label:
                    continue  # Leere Fensterbezeichnungen nicht anzeigen.
                print(f'[kontingent] HINWEIS: {label}: Prozent {z["prozent"]}; '
                      f'Stand {_anzeige_zeit(z["stand"])}; Reset {_anzeige_zeit(z["reset"])}; Quelle {w["quelle"]}')
        print("[kontingent] HINWEIS: Konten ohne Zahl")
        for w in ohne:
            print(f'[kontingent] HINWEIS: {w["konto"]}: {w["grund"]}')
    return 0 if stand["lesbar"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
