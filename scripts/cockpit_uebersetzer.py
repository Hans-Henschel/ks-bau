"""W15 E2: separater Uebersetzer; Sammler-Dateien bleiben unveraendert.

Abhaengigkeiten: cockpit_kurz (Vertrag/Cache/Freigabe), cockpit_erzeuger
(atomar/ausgabeort/lauf_sperre), cli_adapter.py (einzige Prozessgrenze),
secret_scan und hooks.checks.secret (Versandriegel), wurzeln
(papier_basis/ticket_papier_ordner/REL_BELEGE/WurzelFehler;
Ortsaufloesung nur bei Stichprobe), os.environ (Papier-Variable).
Anzeige/Aufgaben: leer.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import cockpit_kurz as kurz
from cockpit_erzeuger import atomar, ausgabeort, lauf_sperre
from hooks.checks.secret import _is_secret
from secret_scan import scan_text
from start_hilfe import verborgen_kwargs
import wurzeln

ROOT = Path(__file__).resolve().parents[1]
# None = erst beim Schreiben aufloesen; Tests koennen ein ausdrueckliches Ziel setzen.
BELEG_ORDNER = None
# W15 Technik / W9 B6: 8/8/7/7 erfolgreich; groessere Stapel ungemessen.
STAPEL = 8
# W15 Technik / W9 zahlen.txt: laengste Antwort 109-112 Zeichen;
# alles ueber 14 Woerter oder 120 Zeichen bleibt Rohtext, kein Abschneiden.
MAX_WOERTER = 14
MAX_ZEICHEN = 120
# R4/cr-1: lokale Wahl gemaess Bau-Auftrag (begrenzte erneute Versuche).
# 3 inhaltliche Versuche je Inhaltsschluessel, dazwischen 1 Lauf Pause:
# Streuung bekommt zwei Chancen, kein Dauerverbrauch; danach Rohtext mit Marke.
# R3-Alteintraege ohne Zaehler gelten als 1 Versuch mit 1 Lauf Pause.
MAX_VERSUCHE = 3
PAUSEN_LAEUFE = 1
# R6/F5, lokale Wahl gemaess Bau-Auftrag: 3 aufeinanderfolgende technische
# Fehler beenden den Lauf; ein erfolgreicher Adapter-Aufruf setzt zurueck.
# Folge: kurze Stoerung bekommt zwei weitere Stapel, kein Lauf voller Fehler.
MAX_TECHNIK_SERIE = 3
# #5209 Runde 2, Router-Entscheid: 1, 2, 4, 8, danach 16 ruhende Laeufe.
# Obergrenze 16 = 4 Stunden bei 15-Minuten-Takt (⚠ BAUCH).
# Dauerfehler: hoechstens rund 9 Laeufe mit je 3 Aufrufen am ersten Tag,
# etwa 1 USD bei 0,04 USD/Aufruf (gemessen 2026-12-30: 0,237 USD/6 Aufrufe).
# Folge: neue Eintraege warten bis zu 4 Stunden; Seite zeigt Originaltext.
TECHNIK_PAUSEN = (1, 2, 4, 8, 16)
MAX_TECHNIK_PAUSE = TECHNIK_PAUSEN[-1]


class LaufFehler(Exception):
    """Kontrollierter Grund ohne Nutzdaten, sicher fuer die Protokollzeile."""


def adapter_starten(argv):
    """Keine Stoppuhr: der Adapter beendet ueber Lebenszeichen (W15)."""
    import verteiler  # Abbruch (Strg-C, SystemExit) beendet auch den Fern-Auftrag.
    return verteiler.lauf_vertreter(argv, capture_output=True, text=True, encoding="utf-8",
                                    stdin=subprocess.DEVNULL, **verborgen_kwargs())


def _antwort_liste(raw_output):
    """None = unlesbarer Stapel; auch eine leere Liste ist lesbares JSON."""
    try:
        daten = json.loads(raw_output)
    except (ValueError, TypeError):
        if not isinstance(raw_output, str):
            return None
        bloecke = re.findall(r"```(?:json)?\s*\n?(.*?)```", raw_output, re.S)
        if len(bloecke) != 1 or raw_output.count("```") != 2:
            return None
        try:
            daten = json.loads(bloecke[0])
        except ValueError:
            return None
    return daten if isinstance(daten, list) else None


def antwort_lesen(raw_output, ids):
    daten = _antwort_liste(raw_output)
    if daten is None:
        return {}
    ergebnis = {}
    for id_ in ids:
        treffer = [e for e in daten if isinstance(e, dict) and e.get("id") == id_]
        if len(treffer) != 1:
            continue
        e = treffer[0]
        text = e.get("kurz")
        if (set(e) == {"id", "kurz"} and isinstance(text, str) and text.strip()
                and len(text) <= MAX_ZEICHEN and len(text.split()) <= MAX_WOERTER):
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:
                continue  # cr-7: nur dieser Eintrag ungueltig, Nachbarn bleiben nutzbar.
            ergebnis[id_] = text
    return ergebnis


def _riegel(text):
    # W15/cr-5: Pfadzeichen herausziehen statt unvollstaendige Trennerliste.
    # Ganze Pfade erhalten (~, Laufwerk), dann jedes Teil ohne Randzeichen:
    # .env-Datei, Datei:.env und ~server.key~ sind ebenfalls Schluessel-Verweise.
    for wort in re.findall(r"[\w./\\:~-]+", text):
        # R4/cr-2: Etiketten duerfen den Pfadanfang nicht verdecken.
        pfade = [wort[m.start():] for m in re.finditer(r"~|[A-Za-z]:[\\/]", wort)]
        # R6/F4: Home-relative Segmentfolgen gegen dieselbe Orts-SSOT pruefen.
        # Keine Variablen auswerten/Dateien lesen: der geschuetzte Orts-Teil
        # zaehlt unabhaengig von Praefix und an beiden Segmentgrenzen.
        # R6 Nachpruefung: Satzpunkte nur am Pfadende abtrennen; fuehrende
        # Punkte (.pi/.aws/...) und echte Dateiendungen bleiben erhalten.
        segmente = [s.strip(":~_-").lower()
                    for s in re.split(r"[:/\\]", wort.rstrip(".")) if s]
        for i, segment in enumerate(segmente):
            rest = segmente[i:]
            if (segment == ".azure"
                    or rest[:2] == [".aws", "credentials"]
                    or rest[:2] == [".claude", "." + "credentials.json"]):
                return "Schluessel-Ort"
            if any(_is_secret("~/" + "/".join(segmente[i:j]))
                   for j in range(i + 1, len(segmente) + 1)):
                return "Schluessel-Ort"
        teile = [wort, *pfade, *re.split(r"[:~/\\\-]", wort)]
        # R5/cr-1/2: jedes Pfadsegment pruefen, auch hinter einem Etikett.
        # Markdown-Unterstriche entfernen, fuehrenden Punkt aber erhalten;
        # SSH-Segment und private Schluesselnamen lokal, SSOT unveraendert.
        if any((_is_secret(kandidat) or kandidat.lower() in
                {".ssh", "id_rsa", "id_ed25519"}) for teil in teile
               for kandidat in (teil, teil.strip(":~_-"), teil.strip(".:~_-"),
                                teil.rstrip(".:~_-"))):
            return "Schluessel-Ort"
    if scan_text(text, immer_fenster=True):
        return "Schluessel-Muster"
    if "<<<EINTRAG" in text or "<<<ENDE>>>" in text:
        return "Prompt-Trenner im Eintrag"
    return None


# R3/Sonnet-2: 240 Zeichen je stderr-Zeile, lokale Protokoll-Entscheidung:
# Diagnose bleibt lesbar; Rest/weitere Zeilen werden nicht gespeichert.
STDERR_ZEICHEN = 240
# R4/cr-4: lokale Diagnose-Wahl: erst ab 4 Zeichen ganze Woerter schwaerzen.
# Kurze Funktionswoerter/Zahlen bleiben lesbar, auch als voller Eintragstext;
# laengere Texte/Woerter nur an Wortgrenzen, nicht innerhalb anderer Woerter.
DIAGNOSE_MIN_WORT = 4


def _grund_code(wert):
    # cli_adapter.py:3914/5285: code: Detail. Nur den validierten Code behalten.
    if isinstance(wert, str):
        code = wert.split(":", 1)[0].strip()
        if re.fullmatch(r"[a-z_]+", code) and not _riegel(code):
            return code
    return "unbekannt"


def _kennung(kennung):
    ident = json.dumps(kennung, ensure_ascii=False)
    return "[geschuetzte Kennung]" if _riegel(ident) else ident


# E4: feste Adapter-Texte aus _werkzeug_probe_pruefen und abbrechen().
# Vertragstest gleicht alle Literale mit cli_adapter.py ab; dynamische Details
# sind NICHT freigegeben, auch nicht wenn sie zufaellig einen festen Satz bilden.
ADAPTER_FESTE_MELDUNGEN = (
    "system/init fehlt",
    "tools: Liste fehlt oder ist ungueltig",
    "mcp_servers: Liste fehlt oder ist ungueltig",
    "tools: gemeldete Liste weicht vom Profil ab",
    "mcp_servers: gemeldete Liste weicht vom Profil ab",
    "ungueltige JSON-Zeile", "Ereignis ist kein Objekt",
    "kein system/init vor dem ersten result", "Probe-result nicht erfolgreich",
    "Strom/Prozess endete vor vollstaendigem Probe-/Antwort-Ablauf",
    "JSON-Zeile ueber bestehendem Parser-Deckel",
    "unvollstaendige JSON-Zeile am Stromende", "stdin vorzeitig geschlossen",
    "Puls-Riegel vor Probe-Ende")


def _adapter_fehler(antwort, meta, stapel):
    # R5/cr-4: CLI-Diagnose zuerst, Adapter-Kanal nur wenn dort keine Aussage
    # bleibt. Allgemeine Status-/Einlasszeilen sind kein Fehlergrund.
    stderr = "leer"
    for kanal in (meta.get("stderr_tail"), antwort.stderr):
        if kanal is None:
            continue
        if not isinstance(kanal, str):
            stderr = "[Diagnose unlesbar]"
            continue
        zeilen = [z.strip() for z in kanal.splitlines() if z.strip()
                  and not z.lstrip().startswith(("[S1-1]", "HINWEIS",
                      "[startkoordination]", "[trace]", "AUSFALL"))]
        if zeilen:
            stderr = zeilen[-1]
            break
    # Nur die feste Meldung unmittelbar hinter dem Adapter-Praefix schuetzen,
    # nicht gleichlautende Eintragsdaten im dynamischen Rest der Diagnose.
    fest = ""
    praefix = "FEHLER: werkzeuge_abweichung: "
    if stderr.startswith(praefix):
        for meldung in ADAPTER_FESTE_MELDUNGEN:
            anfang = praefix + meldung
            if stderr == anfang or stderr.startswith(anfang + ";"):
                fest, stderr = anfang, stderr[len(anfang):]
                break
    # Ein Pass auf dem Original: eingefuegte Platzhalter nie erneut treffen.
    texte = {text for _, _, text in stapel if len(text) >= DIAGNOSE_MIN_WORT}
    woerter = {wort for text in texte for wort in re.findall(r"\w+", text)
               if len(wort) >= DIAGNOSE_MIN_WORT}
    muster = [r"(?<!\w)" + re.escape(t) + r"(?!\w)"
              for t in sorted(texte, key=lambda t: (-len(t), t))]
    muster += [r"(?<!\w)" + re.escape(w) + r"(?!\w)"
               for w in sorted(woerter, key=lambda w: (-len(w), w))]
    if muster:
        stderr = re.sub("|".join(muster),
                        lambda m: "[Eintrag]" if m.group() in texte else "[Eintragsteil]", stderr)
    stderr = fest + stderr
    if _riegel(stderr):
        stderr = "[geschuetzte Diagnose]"
    stderr = stderr.encode("utf-8", errors="replace").decode("utf-8")
    if len(stderr) > STDERR_ZEICHEN:
        stderr = stderr[:STDERR_ZEICHEN] + " [gekuerzt]"
    return (f"Adapter Exit {antwort.returncode}; run_status={_grund_code(meta.get('run_status'))}; "
            f"abbruch_grund={_grund_code(meta.get('abbruch_grund'))}; stderr={stderr}")


def _eintraege(ziel, sorten):
    """Nur benoetigte Quellen, alle vor Versand: kein Teillauf bei Lesefehler."""
    rows = []
    for sorte, quelle, feld, id_felder, text_feld in kurz.QUELLEN:
        if sorte not in sorten:
            continue
        try:
            huelle = json.loads((ziel / "assets/daten" / f"{quelle}.json").read_text(encoding="utf-8"))
            daten = huelle["daten"]
            if daten is None:
                raise LaufFehler(f"Sammler-Datei {quelle}.json: daten null")
            for r in daten[feld]:
                ident = kurz.kennung(r, id_felder)
                text = r[text_feld]
                if not isinstance(text, str):
                    raise ValueError("Rohtext ist kein Text")
                # R5/cr-5: keine erfundenen Aufgaben und keine Schein-Originale
                # fuer die Probe; Sammler-Platzhalter ist kein Inhalt.
                if text.strip() and text.strip() != "Zweck nicht dokumentiert":
                    rows.append((sorte, ident, text))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise LaufFehler(f"Sammler-Datei {quelle}.json unlesbar: {type(exc).__name__}") from exc
    # Titel koennen sowohl zuletzt als auch wartend vorkommen.
    return list(dict.fromkeys(rows))


def _objekt(pfad):
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    if not isinstance(daten, dict):
        raise ValueError("JSON-Objekt erwartet")
    return daten


def _lauf(ziel, args, zeile):
    probe = args.stichprobe is not None
    technik_pfad = ziel / "uebersetzer_technik.json"
    technik = {"serie": 0, "pause": 0}
    if not probe:
        try:
            technik = _objekt(technik_pfad)
            if (set(technik) != {"serie", "pause"}
                    or type(technik["serie"]) is not int or technik["serie"] < 0
                    or type(technik["pause"]) is not int
                    or not 0 <= technik["pause"] <= MAX_TECHNIK_PAUSE):
                raise ValueError("Technikzustand ungueltig")
        except FileNotFoundError:
            pass  # Erstlauf: noch kein Technikzustand vorhanden.
        except (OSError, ValueError):
            raise LaufFehler("Technik-Speicher unlesbar; kein Versand") from None
    if probe:
        sorten = {args.stichprobe}
    else:
        try:
            _objekt(Path(kurz.FREIGABE_DATEI))
        except (OSError, ValueError):
            zeile["fehler"].append("Freigabe-Datei unlesbar; alle Sorten gesperrt")
        sorten = {s for s in kurz.SORTEN if kurz.freigegeben(s)}
    rows = _eintraege(ziel, sorten)
    cache = {}
    cache_pfad = ziel / "uebersetzer_cache.json"
    if not probe and cache_pfad.exists():
        try:
            cache = _objekt(cache_pfad)
        except OSError as exc:
            raise LaufFehler("Zwischenspeicher nicht lesbar; kein Versand/Neuaufbau") from exc
        except ValueError:
            zeile["fehler"].append("Zwischenspeicher ungueltig; Neuaufbau")
    # #5209 Speicher-Haertung: einzelne Defekte isolieren, auch wenn alle
    # Sorten gesperrt sind. Nur Anzahl loggen, nie Key, Kennung oder Inhalt.
    gueltig = {k: e for k, e in cache.items() if kurz.cache_eintrag_gueltig(e)}
    beschaedigt = len(cache) - len(gueltig)
    if beschaedigt:
        zeile.setdefault("hinweise", []).append(
            f"Zwischenspeicher: {beschaedigt} beschaedigte Eintraege uebergangen")
    cache = gueltig
    verworfen = {}
    verworfen_pfad = ziel / "uebersetzer_verworfen.json"
    if not probe and verworfen_pfad.exists():
        try:
            verworfen = _objekt(verworfen_pfad)
            if any(not isinstance(e, dict) for e in verworfen.values()):
                raise LaufFehler("Verwerfungs-Speicher: Eintrag ist kein Objekt; kein Versand")
        except (OSError, ValueError):
            raise LaufFehler("Verwerfungs-Speicher unlesbar; kein Versand")
    if probe:
        rows = [r for r in rows if r[0] == args.stichprobe]
        # W15-A4: mindestens 10 echte Eintraege, sonst kein Freigabe-Beleg.
        if args.anzahl < 10:
            raise LaufFehler("Stichprobe: mindestens 10 Eintraege erforderlich")
    else:
        rows = [r for r in rows if kurz.stand(cache, *r)[1] is not True]
        neu = []
        for r in rows:
            eintrag = verworfen.get(kurz.schluessel(*r))
            if eintrag is not None:
                versuche = eintrag.get("versuche", 1)
                pause = eintrag.get("pause", PAUSEN_LAEUFE)
                if eintrag.get("riegel") or versuche >= MAX_VERSUCHE or pause > 0:
                    zeile.setdefault("hinweise", []).append(
                        "Weiter Rohtext: verworfen: " + eintrag["grund"])
                    if pause > 0:
                        eintrag["pause"] = pause - 1
                    continue
            neu.append(r)
        rows = neu
    erlaubt = []
    for sorte, kennung, text in rows:
        grund = _riegel(text)
        if grund:
            # Nie Rohtext oder Schluesselfunde loggen. Auch Kennungen absichern.
            ident = _kennung(kennung)
            # Ausschluss bleibt sichtbar, verhindert aber nicht die vollstaendige
            # Probe aus den uebrigen erlaubten Eintraegen (W15 E2 Runde 2).
            feld = "hinweise" if probe else "fehler"
            zeile.setdefault(feld, []).append(f"{sorte} {ident}: {grund}")
            if not probe:
                # R4/cr-5: nur neue Riegel-Ausschluesse sind Fehler; identischer
                # Inhaltsschluessel bleibt spaeter als Hinweis sichtbar.
                kurz.merken(verworfen, sorte, kennung, text, None)
                verworfen[kurz.schluessel(sorte, kennung, text)].update(
                    grund=grund, riegel=True, versuche=0, pause=0)
        else:
            erlaubt.append((sorte, kennung, text))
    if probe:
        # W15-A4/cr-6: mindestens 10 verschiedene Originale, nicht nur Kennungen.
        gesehen = set()
        verschieden = []
        for r in erlaubt:
            if r[2] not in gesehen:
                gesehen.add(r[2])
                verschieden.append(r)
        erlaubt = verschieden
        if len(erlaubt) < args.anzahl:
            raise LaufFehler("Stichprobe: nicht genug erlaubte verschiedene echte Eintraege")
        erlaubt = erlaubt[:args.anzahl]
    if not probe and erlaubt and technik["pause"] > 0:
        technik["pause"] -= 1
        atomar(technik_pfad, json.dumps(technik) + "\n")
        zeile.setdefault("hinweise", []).append(
            f"Pause nach technischem Fehler, noch {technik['pause']} Laeufe")
        if verworfen or verworfen_pfad.exists():
            atomar(verworfen_pfad, json.dumps(verworfen, ensure_ascii=False) + "\n")
        return None
    leer = ziel / "uebersetzer_leer"
    leer.mkdir(exist_ok=True)
    if leer.resolve() == ROOT or ROOT in leer.resolve().parents or any(leer.iterdir()):
        raise LaufFehler("Arbeitsordner uebersetzer_leer muss leer und ausserhalb des Repos sein")
    belege = []
    technik_serie = 0
    technik_im_lauf = False

    def technik_fehler(antwort, meta, stapel, zusatz="", laufweit=False):
        nonlocal technik_serie, technik_im_lauf
        technik_serie += 1
        technik_im_lauf = True
        zeile["fehler"].append(_adapter_fehler(antwort, meta, stapel) + zusatz)
        code = _grund_code(meta.get("abbruch_grund"))
        # Grund-Codes: cli_adapter.py:5723-5745; Claude-result mit
        # api_error_status=null ist local, sonst provider (dort result-Zweig).
        # Anmeldewortlaute: bench/gobias/gobias_messung.py PR2_BETRIEB_MUSTER,
        # auth_failed zusaetzlich cli_adapter.py:1608. Hartes Claude-Limit:
        # dort rate_limit_event/rejected-Zweig; allowed/allowed_warning sind
        # kein Fehler. Nur getypte Fehler auswerten, niemals den Text loggen.
        text = meta.get("strukturierter_fehler_text")
        art = meta.get("strukturierter_fehler_art")
        anmeldung = (art in {"local", "provider"}
                     and isinstance(text, str) and re.search(
                         r"auth_failed|token has expired|not logged in|please (?:log|sign) in|"
                         r"authentication (?:failed|error)|unauthori[sz]ed|\b401\b", text, re.I))
        if anmeldung:
            code = "anmeldung"
        elif (art == "provider"
              and text == "rate_limit_event status=rejected (hartes Limit erreicht)"):
            code = "kontingent_erschoepft"
        laufweit = laufweit or bool(anmeldung) or code in {
            "kontingent_erschoepft", "werkzeuge_abweichung", "mcp_liste"}
        if laufweit or technik_serie >= MAX_TECHNIK_SERIE:
            grund = code if laufweit and code != "unbekannt" else (
                "werkzeug_beleg" if laufweit else "technik_serie")
            raise LaufFehler("Lauf abgebrochen: " + grund)

    with tempfile.TemporaryDirectory(prefix="ks-cockpit-prompt-") as temp:
        prompt_pfad = Path(temp) / "prompt.txt"
        # W15 Kosten: Stapel je Sorte (keine Vermischung der Sorten).
        stapel_liste = []
        for sorte in kurz.SORTEN:
            sorte_rows = [r for r in erlaubt if r[0] == sorte]
            stapel_liste.extend(sorte_rows[i:i + STAPEL] for i in range(0, len(sorte_rows), STAPEL))
        for stapel in stapel_liste:
            ids = [f"e{i + 1}" for i in range(len(stapel))]
            prompt = kurz.PROMPT_VORLAGE + "\n" + "\n".join(
                f"<<<EINTRAG id={id_}>>>\n{text}\n<<<ENDE>>>"
                for id_, (_, _, text) in zip(ids, stapel))
            prompt_pfad.write_text(prompt, encoding="utf-8")
            argv = [sys.executable, str(ROOT / "scripts/cli_adapter.py"), "run",
                    "--cli", "claude", "--model", kurz.MODELL, "--ohne-werkzeuge",
                    "--claude-setting-sources", "project", "--workspace-root", str(leer),
                    "--control-root", str(leer), "--lauf-rolle", "worker",
                    "--prompt-fassung", kurz.PROMPT_FASSUNG, "--prompt-file", str(prompt_pfad)]
            from modellkarte import ausnahme_argumente
            argv += ausnahme_argumente("worker", "claude", kurz.MODELL, "Cockpit-Kurzfassung")
            if not probe and zeile["aufrufe"] == 0:
                # #5209 Runde 3: vor dem ersten Versand dauerhaft vormerken.
                # Abbruch/Schreibfehler hinterlassen die Pause; erst nach allen
                # Speichern darf ein technisch fehlerfreier Lauf sie loeschen.
                technik["serie"] += 1
                technik["pause"] = TECHNIK_PAUSEN[min(technik["serie"], len(TECHNIK_PAUSEN)) - 1]
                atomar(technik_pfad, json.dumps(technik) + "\n")
            zeile["aufrufe"] += 1
            zeile["eintraege"] += len(stapel)
            antwort = adapter_starten(argv)
            try:
                huelle = json.loads(antwort.stdout)
                meta = huelle["meta"]
                if not isinstance(meta, dict):
                    raise TypeError("meta kein Objekt")
            except (ValueError, KeyError, TypeError):
                technik_fehler(antwort, {}, stapel, "; Adapter-Huelle ungueltig")
                continue  # Technik bleibt wiederholbar; kein Verwerfungs-Eintrag.
            if antwort.returncode != 0 or meta.get("run_status") != "ok":
                technik_fehler(antwort, meta, stapel)
                continue
            werkzeuge = meta.get("ohne_werkzeuge")
            if not (isinstance(werkzeuge, dict) and werkzeuge.get("an") is True
                    and werkzeuge.get("tools") == [] and werkzeuge.get("mcp_servers") == []):
                technik_fehler(antwort, meta, stapel, "; Werkzeug-Beleg ungueltig", laufweit=True)
                continue
            if not isinstance(huelle.get("raw_output"), str):
                technik_fehler(antwort, meta, stapel, "; Adapter-Huelle raw_output ungueltig")
                continue
            technik_serie = 0
            if _antwort_liste(huelle["raw_output"]) is None and len(stapel) > 1:
                # R5/cr-3, lokale Wahl gemaess Auftrag: genau 1 Einzelversuch
                # je Nachbar, keine rekursive Teilung. Pro Ursprungsstapel max.
                # 1 + STAPEL (=9) Aufrufe; nur Einzelantworten belasten Zaehler.
                # Folge: Mehrkosten nur bei unlesbarer Gesamtliste, gesunde
                # Nachbarn werden nicht mit dem Stoerer erneut gruppiert.
                zeile.setdefault("hinweise", []).append(
                    "Stapel-Antwort unlesbar; Einzelversuche ohne Stapel-Belastung")
                stapel_liste.extend([r] for r in stapel)
                continue
            result = antwort_lesen(huelle["raw_output"], ids)
            for id_, (sorte, kennung, text) in zip(ids, stapel):
                grund = ("Antwort ungueltig" if id_ not in result else
                         "Antwort gesperrt" if _riegel(result[id_]) else None)
                if grund:
                    zeile["fehler"].append(f"{grund}: {sorte} {_kennung(kennung)} ({id_})")
                    if not probe:
                        # Separat vom Kurzsatz-Cache: dort nur gueltige Saetze.
                        # Nie Rohtext speichern; technische Fehler zaehlen nicht.
                        key = kurz.schluessel(sorte, kennung, text)
                        versuche = verworfen.get(key, {}).get("versuche", 1 if key in verworfen else 0)
                        kurz.merken(verworfen, sorte, kennung, text, None)
                        verworfen[key].update(grund=grund, versuche=versuche + 1,
                                              pause=PAUSEN_LAEUFE)
                    continue
                if probe:
                    belege.append({"sorte": sorte, "kennung": kennung,
                                   "original": text, "kurz": result[id_]})
                else:
                    kurz.merken(cache, sorte, kennung, text, result[id_])
                    verworfen.pop(kurz.schluessel(sorte, kennung, text), None)
            if not probe:
                # Jeder fertige Stapel ist vor dem naechsten Aufruf dauerhaft.
                atomar(cache_pfad, json.dumps(cache, ensure_ascii=False) + "\n")
                if verworfen or verworfen_pfad.exists():
                    atomar(verworfen_pfad, json.dumps(verworfen, ensure_ascii=False) + "\n")
    if probe:
        if zeile["fehler"] or len(belege) != args.anzahl:
            raise LaufFehler("Stichprobe unvollstaendig; vorhandener Beleg bleibt unveraendert")
        return belege
    atomar(cache_pfad, json.dumps(cache, ensure_ascii=False) + "\n")
    if verworfen or verworfen_pfad.exists():
        atomar(verworfen_pfad, json.dumps(verworfen, ensure_ascii=False) + "\n")
    if zeile["aufrufe"] and not technik_im_lauf:
        atomar(technik_pfad, json.dumps({"serie": 0, "pause": 0}) + "\n")
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("befehl", choices=["lauf"], nargs="?")
    parser.add_argument("--stichprobe", choices=kurz.SORTEN)
    parser.add_argument("--anzahl", type=int)
    args = parser.parse_args(argv)
    if (args.befehl is None) == (args.stichprobe is None):
        parser.error("Entweder lauf oder --stichprobe verwenden")
    if args.stichprobe and args.anzahl is None:
        parser.error("Stichprobe braucht --anzahl")
    ziel = ausgabeort()
    ziel.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    zeile = {"start": datetime.now(timezone.utc).isoformat(), "aufrufe": 0,
             "eintraege": 0, "dauer_s": 0, "fehler": []}
    with lauf_sperre(ziel, "uebersetzer.lock"):
        belege = None
        beleg_ordner = None
        if args.stichprobe:
            try:
                if BELEG_ORDNER is not None:
                    beleg_ordner = Path(BELEG_ORDNER)
                else:
                    # Wie freigegeben(): gesetzte Variable ueber wurzeln validieren.
                    if (os.environ.get("KS_PAPIER_ROOT") or "").strip():
                        papier = Path(wurzeln.papier_basis())
                    else:
                        # Nur Ticket-Papier am Code-Ort; niemals den Hauptordner beschreiben.
                        papier = wurzeln.ticket_papier_ordner(ROOT)
                        if papier is None:
                            raise LaufFehler(
                                "Probe-Beleg ohne Papier-Ort: KS_PAPIER_ROOT auf den Papier-Ordner des Tickets setzen")
                    beleg_ordner = Path(papier) / wurzeln.REL_BELEGE / "cockpit_w15"
                beleg_ordner.mkdir(parents=True, exist_ok=True)
            except LaufFehler as exc:
                zeile["fehler"].append(str(exc))
            except (OSError, ValueError, wurzeln.WurzelFehler) as exc:
                zeile["fehler"].append(f"Probe-Beleg nicht schreibbar: {type(exc).__name__}")
        try:
            if not zeile["fehler"]:
                belege = _lauf(ziel, args, zeile)
        except LaufFehler as exc:
            zeile["fehler"].append(str(exc))
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            # Keine Exception-Texte mit moeglichen Nutzdaten nach aussen tragen.
            zeile["fehler"].append(f"Lauf abgebrochen: {type(exc).__name__}")
        except BaseException as exc:
            # R6/F8: auch Unterbrechungen protokollieren, unerwartete Ausnahmen
            # danach unveraendert weiterreichen; niemals Exception-Texte loggen.
            zeile["fehler"].append(f"Lauf abgebrochen: {type(exc).__name__}")
            raise
        finally:
            zeile["dauer_s"] = time.monotonic() - start
            if not args.stichprobe:
                monat = datetime.now(timezone.utc).strftime("%Y-%m")
                with (ziel / f"uebersetzer_{monat}.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(zeile, ensure_ascii=False) + "\n")
        if args.stichprobe:
            # Erst nach der Dauer-Messung schreiben; fehlgeschlagene Proben
            # ersetzen niemals den Beleg einer bereits geprueften Freigabe.
            if belege is not None and not zeile["fehler"]:
                try:
                    atomar(beleg_ordner / f"stichprobe_{args.stichprobe}.json",
                           json.dumps({"modell": kurz.MODELL,
                                       "prompt_fassung": kurz.PROMPT_FASSUNG,
                                       "eintraege": belege, "lauf": zeile}, ensure_ascii=False) + "\n")
                except OSError:
                    zeile["fehler"].append("Probe-Beleg nicht schreibbar: OSError")
            if zeile["fehler"] or zeile.get("hinweise"):
                print(json.dumps(zeile, ensure_ascii=True), file=sys.stderr)
    return 1 if zeile["fehler"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
