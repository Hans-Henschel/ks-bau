"""W-C #5429: oberste Ebene lesen; bestaetigen erst ueber den Worker-Stand.

Nur zwei Ablagedateien werden geschrieben. Niemals Befehle aus Mitschriften
serialisieren; an der Lesenaht verlassen ausschliesslich Metadaten den Leser.
"""
import argparse
import ast
import collections
import copy
import ctypes
import datetime as dt
import fnmatch
import hashlib
import html
import json
import ntpath
import os
from pathlib import Path
import re
import sys

import ablage_zustand as ablage
import orte

# Hauptplan W-C, "Aufhalt und Fehler": 50, BAUCH wegen 65536 Zeichen beim
# Starter. Folge: Rest bleibt unbestaetigt und wird beim naechsten Lauf gesendet.
MAX_MELDEN = 50
# Runde-5-Auftrag, Zeichenbudget gegen worker_start.py (KOMMENTAR_ZEICHEN).
# 512 Zeichen je Anzeigefeld/Kennung, 4096 Reserve fuer Kopf und Zaehler:
# BAUCH, bewusst unter 65536; Rest bleibt unbestaetigt, Kuerzung sichtbar.
FELD_ZEICHEN = 512
KOMMENTAR_ZEICHEN = 65536
KOPF_RESERVE = 4096
# Runde-5-Auftrag: 10 Belege gegen Handlaeufe ohne Stand. Bei Ueberlauf bleibt
# der aelteste erhalten; mittlere entfallen mit Zahl, neuester bleibt pruefbar.
MAX_KANDIDATEN = 10
# Auftrag Runde 2: hoechstens 50 Warnpfade, Erstlauf letzte 24 Stunden.
# Folge: weitere verschwundene Pfade nur zaehlen; keine weiteren Dateilaeufe.
MAX_WARNPFADE = 50
ERSTLAUF_STUNDEN = 24
# Hauptplan W-C, "Fund-Ablage": 35 Tage, BAUCH (14-Tage-Pruefung plus Puffer).
# Folge: Aelteres bleibt nur in den Ticket-Kommentaren.
AUFBEWAHREN_TAGE = 35
# Hauptplan W-C, "Verursacher": 10 min vorher, 1 min nachher, BAUCH.
# Folge: lange laufende Befehle bleiben unbekannt, statt eine Sitzung zu raten.
VORHER_MIN = 10
NACHHER_MIN = 1
SNAP_DATEI = "orte_schnappschuss.json"
FUND_DATEI = "orte_funde.json"


class VergleichsstandVerloren(ValueError):
    """Kontrollierter eigener Text, der ohne Befehlstexte ausgegeben werden darf."""


def jetzt():
    return dt.datetime.now(dt.timezone.utc)


def zeit(text):
    if not isinstance(text, str):
        raise ValueError("Zeit muss Text sein")
    wert = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if wert.tzinfo is None:
        raise ValueError("Zeit ohne Zeitzone")
    return wert.astimezone(dt.timezone.utc)


def norm(pfad):
    return str(pfad).replace("\\", "/").rstrip("/").casefold()


def anlagezeit(stat, pfad):
    """Windows birthtime; POSIX ctime ist keine Anlagezeit (Grenze offengelegt)."""
    wert = getattr(stat, "st_birthtime", stat.st_ctime)
    if wert is None:
        wert = stat.st_ctime
    if wert is None:
        wert = 0  # OS liefert keine Zeit: Epoch statt eine ganze Zone zu verlieren.
    return (dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
            + dt.timedelta(seconds=wert)).isoformat()


def schnappschuss(liste):
    """Nicht rekursiv, keine Links verfolgen; fehlende Zonen bleiben abwesend."""
    zonen, fehler = {}, []
    for wurzel, regeln in orte.zonen(liste):
        wurzel = Path(wurzel).as_posix()
        eintraege = {}
        try:
            with os.scandir(wurzel) as it:
                for e in it:
                    try:
                        stat = e.stat(follow_symlinks=False)
                    except OSError:
                        fehler.append("Eintrag nicht lesbar: " + e.path)
                        # Keine halbe Zone bestaetigen: sonst gilt Altbestand als neu.
                        raise
                    grund = next((g["grund"] for g in regeln
                                  if fnmatch.fnmatchcase(e.name.casefold(), g["name"].casefold())), None)
                    eintraege[e.name] = {"name": e.name, "pfad": Path(e.path).as_posix(),
                                         "anlage": anlagezeit(stat, e.path), "gelistet": grund is not None,
                                         "grund": grund}
        except FileNotFoundError:
            continue
        except OSError:
            fehler.append("Zone nicht vollstaendig lesbar: " + str(wurzel))
            continue
        zonen[wurzel] = {"eintraege": eintraege}
    return {"zonen": zonen, "zeit": jetzt().isoformat(), "fehler": fehler}


def vergleich(alt, neu):
    """Neue Zonen sind Bestand; fehlende Zonen sind kein geloeschter Bestand."""
    funde = []
    for zone, daten in neu["zonen"].items():
        if zone not in alt["zonen"]:
            continue
        vorher = alt["zonen"][zone]["eintraege"]
        for name, e in sorted(daten["eintraege"].items()):
            if name in vorher and (vorher[name]["anlage"] == e["anlage"] or e["gelistet"]):
                continue
            funde.append(dict(e, zone=zone, zeit=e["anlage"],
                              seit=alt["zonen"][zone].get("zeit", alt["zeit"]), bis=neu["zeit"],
                              kennung=_fallkennung(f"{zone} / {name} / {e['anlage']}"), art="fund"))
    return funde


def feste_laufwerke():
    """Windows DRIVE_FIXED=3 (Win32 GetDriveTypeW); keine Netz-/Wechseldatentraeger."""
    if os.name != "nt":
        return []
    kernel = ctypes.windll.kernel32
    maske = kernel.GetLogicalDrives()
    return [f"{chr(65 + i)}:/" for i in range(26)
            if maske & (1 << i) and kernel.GetDriveTypeW(f"{chr(65 + i)}:\\") == 3]


def mitschriften_wurzeln(fehler):
    wurzeln = [Path.home() / ".claude/projects"]
    appdata = os.environ.get("APPDATA")
    if appdata:
        profiles = Path(appdata) / "orca/claude-profiles"
        try:
            with os.scandir(profiles) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            wurzeln.append(Path(e.path) / "home/projects")
                    except OSError:
                        fehler.append("Mitschriften-Profile nicht lesbar")
        except OSError:
            fehler.append("Mitschriften-Profile nicht lesbar")
    return wurzeln


def _fenster(e):
    anlage = zeit(e["anlage"])
    if anlage < zeit(e["seit"]):
        return zeit(e["seit"]), zeit(e["bis"])
    return anlage - dt.timedelta(minutes=VORHER_MIN), anlage + dt.timedelta(minutes=NACHHER_MIN)


def _klebe(pfad):
    return re.sub(r"[\\/:\uf03a]", "", str(pfad)).casefold()


def _klebeursache(name):
    rest = re.sub(r"^[A-Za-z](?:[:\uf03a]|(?=Users))", "", name, flags=re.I)
    if "\uf03a" in name or (rest.casefold().startswith("users") and "appdata" in rest.casefold()):
        return "schraegstrich-verloren"
    if re.fullmatch("[A-Za-z]", name):
        return "laufwerk-als-ordner"
    return None


def _passt(ziel, e):
    voll, oben = norm(ziel), norm(e["pfad"])
    if voll == oben or voll.startswith(oben + "/"):
        return True
    return (_klebeursache(e["name"]) == "schraegstrich-verloren"
            and _klebe(ziel) in (_klebe(e["pfad"]), _klebe(e["name"])))


def _metadaten(z):
    # Whitelist, kein input/command/content und keine unkontrollierten Fehlertexte.
    return {"sitzung": z.get("sitzung"), "helfer": z.get("helfer"),
            "werkzeug": z.get("werkzeug"), "zeit": z.get("zeit")}


def besitzer(pfad):
    """Dateieigentuemer, nicht das Konto des Bericht-Prozesses."""
    try:
        if os.name != "nt":
            import pwd
            return pwd.getpwuid(os.stat(pfad, follow_symlinks=False).st_uid).pw_name
        from ctypes import wintypes as w
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        ptr = ctypes.c_void_p
        adv.GetNamedSecurityInfoW.argtypes = [w.LPWSTR, w.DWORD, w.DWORD,
                                              ctypes.POINTER(ptr), ptr, ptr, ptr,
                                              ctypes.POINTER(ptr)]
        adv.GetNamedSecurityInfoW.restype = w.DWORD
        adv.LookupAccountSidW.argtypes = [w.LPCWSTR, ptr, w.LPWSTR, ctypes.POINTER(w.DWORD),
                                         w.LPWSTR, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
        adv.LookupAccountSidW.restype = w.BOOL
        kernel.LocalFree.argtypes = [ptr]
        kernel.LocalFree.restype = ptr
        sid, descriptor = ptr(), ptr()
        if adv.GetNamedSecurityInfoW(str(pfad), 1, 1, ctypes.byref(sid), None, None, None,
                                    ctypes.byref(descriptor)):
            raise OSError("Besitzer nicht lesbar")
        try:
            n, d, typ = w.DWORD(), w.DWORD(), w.DWORD()
            adv.LookupAccountSidW(None, sid, None, ctypes.byref(n), None, ctypes.byref(d),
                                  ctypes.byref(typ))
            if not n.value:
                raise OSError("Besitzer nicht aufloesbar")
            name, domain = ctypes.create_unicode_buffer(n.value), ctypes.create_unicode_buffer(d.value)
            if not adv.LookupAccountSidW(None, sid, name, ctypes.byref(n), domain, ctypes.byref(d),
                                         ctypes.byref(typ)):
                raise OSError("Besitzer nicht aufloesbar")
            return domain.value + "\\" + name.value
        finally:
            kernel.LocalFree(descriptor)
    except (OSError, KeyError):
        return "unbekannt (Besitzer-Konto nicht lesbar)"


def _dateien(wurzeln, seit, fehler):
    """Verzeichnisse nur per scandir; Dateizeit filtern, bevor Inhalt gelesen wird.

    Verzeichnis-mtime darf NICHT filtern: Aendern einer bestehenden Mitschrift
    aendert die Zeit des Elternordners nicht.
    """
    stapel = [Path(w) for w in wurzeln]
    while stapel:
        p = stapel.pop()
        try:
            with os.scandir(p) as it:
                for e in it:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stapel.append(Path(e.path))
                    elif e.name.endswith(".jsonl") and e.stat().st_mtime >= seit.timestamp():
                        yield Path(e.path)
        except FileNotFoundError:
            continue
        except OSError:
            fehler.append("Mitschriften-Suche nicht lesbar")


def _mitschriften_mehrere(eintraege, wurzeln, fehler):
    fenster = [(e, *_fenster(e)) for e in eintraege]
    for p in _dateien(wurzeln, min(von for _, von, _ in fenster), fehler):
        try:
            with p.open(encoding="utf-8") as fh:
                for line in fh:
                    try:
                        z = json.loads(line)
                        if not isinstance(z, dict):
                            raise ValueError("Mitschrift-Zeile ist kein Objekt")
                        if z.get("type") != "assistant" or "timestamp" not in z:
                            continue
                        zzeit = zeit(z["timestamp"])
                        passend = [e for e, von, bis in fenster if von <= zzeit <= bis]
                        if not passend:
                            continue
                        message = z.get("message", {})
                        if not isinstance(message, dict):
                            raise ValueError("Mitschrift-Nachricht ist kein Objekt")
                        content = message.get("content", [])
                        if not isinstance(content, list):
                            continue
                        for tool in content:
                            if not isinstance(tool, dict) or tool.get("type") != "tool_use":
                                continue
                            if not isinstance(tool.get("input"), dict) or not z.get("cwd"):
                                continue
                            ziele = orte.angelegte_ziele(tool["name"], tool["input"], z["cwd"])
                            helfer = z.get("agentId")
                            if p.parent.name == "subagents":
                                helfer = p.stem
                            for e in passend:
                                if any(_passt(ziel, e) for ziel in ziele):
                                    yield e["kennung"], {
                                        "sitzung": z.get("sessionId"), "helfer": helfer,
                                        "werkzeug": tool["name"], "zeit": z["timestamp"]}
                    except (ValueError, TypeError, KeyError):
                        fehler.append("Mitschrift-Zeile unlesbar")
        except (OSError, UnicodeError):
            fehler.append("Mitschrift nicht lesbar")


def _eindeutig(treffer):
    sitzungen = {t["sitzung"] for t in treffer}
    helfer = {t["helfer"] for t in treffer if t["helfer"]}
    if len(sitzungen) == 1 and treffer[0]["sitzung"] and len(helfer) <= 1:
        return next((t for t in treffer if not t["helfer"]), treffer[0])
    return None


def verursacher(eintrag):
    """Oeffentliche Naht; Kontext optional zur Einspritzung an der Systemgrenze."""
    von, bis = _fenster(eintrag)
    protokoll = eintrag.get("_protokoll", [])
    treffer = []
    for z in protokoll:
        # Nur Warnungen entstehen am anlegenden Aufruf, ein Grund ist kein Beweis.
        if (z.get("art") != "warnung" or not z.get("sitzung")
                or not _passt(z.get("pfad", ""), eintrag)):
            continue
        try:
            if von <= zeit(z["zeit"]) <= bis:
                treffer.append(_metadaten(z))
        except (ValueError, KeyError):
            continue
    if not treffer:
        if "_treffer" in eintrag:
            treffer = eintrag["_treffer"]
        else:
            wurzeln = (eintrag["_wurzeln"] if "_wurzeln" in eintrag
                       else mitschriften_wurzeln(eintrag.get("_fehler", [])))
            treffer = [t for _, t in _mitschriften_mehrere(
                [eintrag], wurzeln, eintrag.get("_fehler", []))]
    eindeutig = _eindeutig(treffer) if treffer else None
    return dict(eindeutig if eindeutig else {"sitzung": "unbekannt", "helfer": None,
                                             "werkzeug": None, "zeit": None},
                konto=besitzer(eintrag["pfad"]))


def _skripte_lesen(gesucht):
    """Ein Lesegang je Lauf mit Funden; Inhalte bleiben nur im Lauf-Speicher."""
    namen, unlesbar = set(), False
    suchtexte = set(gesucht)
    suchtexte.update(json.dumps(n, ensure_ascii=True)[1:-1] for n in gesucht)
    suchmuster = re.compile(r"""(?<=[/'"\\])(?:"""
                           + "|".join(re.escape(n) for n in suchtexte)
                           + r""")(?=[/'"\\]|\s|$)""")
    stapel = [Path(__file__).parent]
    while stapel:
        try:
            with os.scandir(stapel.pop()) as it:
                for e in it:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        stapel.append(Path(e.path))
                    elif (e.name.endswith(".py") and e.name != "orte_bericht.py"
                          and e.is_file(follow_symlinks=False)):
                        try:
                            text = Path(e.path).read_text(encoding="utf-8")
                            if not suchmuster.search(text):
                                continue
                            # Ein Index je Lauf statt je Fund erneut alle Texte
                            # mit einem regulaeren Ausdruck zu durchsuchen.
                            try:
                                knoten = [ast.parse(text)]
                            except SyntaxError:
                                knoten = []
                                unlesbar = True
                            while knoten:
                                k = knoten.pop()
                                if isinstance(k, ast.JoinedStr):
                                    continue  # Teil eines f-Strings ist kein volles Literal.
                                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                                    namen.add(k.value)
                                    namen.update(re.split(r"[/\\]", k.value))
                                knoten.extend(ast.iter_child_nodes(k))
                            namen.update(re.findall(
                                r"""(?<=[/\\])[^/\\\s'"]+(?=[/\\]|$|\s|['"])""", text))
                        except (OSError, UnicodeError):
                            unlesbar = True
        except OSError:
            unlesbar = True
    return namen, unlesbar


def _ursache(fund, skripte):
    form = _klebeursache(fund["name"])
    if form:
        return form
    # Nur Hinweis, kein Beweis: Name als Text in einem Skript.
    namen, unlesbar = skripte
    if fund["name"] in namen:
        if fund["verursacher"]["sitzung"] == "unbekannt":
            return "Ursache offen (Ort im Programm: Hinweis, kein Beweis)"
        return "Ort im Programm (Hinweis, kein Beweis)"
    if unlesbar:
        return "Ursache offen (Skriptsuche nicht lesbar)"
    return "Agent waehlt Ort frei" if fund["verursacher"]["sitzung"] != "unbekannt" else "Ursache offen"


def _kennung(art, text, tag):
    # Digest dient nur stabiler Deduplikation, nicht kryptographischem Schutz.
    kurz = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
    return _fallkennung(f"{art} / {tag} / {kurz}")


def _kurz(text):
    text = str(text).encode("utf-8", "backslashreplace").decode("utf-8")
    if len(text) <= FELD_ZEICHEN:
        return text
    return text[:FELD_ZEICHEN - len(" [gekuerzt]")] + " [gekuerzt]"


def _fallkennung(text):
    ungewoehnlich = any(0xD800 <= ord(c) <= 0xDFFF for c in text)
    if len(text) <= FELD_ZEICHEN and not ungewoehnlich:
        return text
    digest = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()
    hinweis = " [Unicode kodiert]" if ungewoehnlich else " [gekuerzt]"
    anfang = text.encode("utf-8", "backslashreplace").decode("utf-8")
    return anfang[:FELD_ZEICHEN - len(hinweis) - 67] + hinweis + " / " + digest


def _textabbild(daten, funktion):
    """Reversible Kodierung an der UTF-8-Ablagegrenze, auch fuer JSON-Schluessel."""
    if isinstance(daten, str):
        return funktion(daten)
    if isinstance(daten, list):
        return [_textabbild(v, funktion) for v in daten]
    if isinstance(daten, dict):
        return {funktion(k): _textabbild(v, funktion) for k, v in daten.items()}
    return daten


def _speicherform(daten):
    sicher = _textabbild(daten, lambda s: json.dumps(s, ensure_ascii=True)[1:-1])
    sicher["textkodierung"] = "json-ascii-v1"
    return sicher


def _ablage_lesen(name, fehler):
    # lies() verschluckt OSError ohne typisierten Rueckkanal. Deshalb hier
    # ueber die oeffentliche pfad()-Lesenaht genau einmal lesen. Die Huellform
    # stammt aus ablage_zustand.py lies()/aendere(): schema=1, eintraege=dict.
    # OSError (ausser fehlend) entkommt VOR jedem Schreibvorgang.
    try:
        with open(ablage.pfad(name), encoding="utf-8") as fh:
            roh = json.load(fh)
    except FileNotFoundError:
        return {}
    except (ValueError, UnicodeError):
        fehler.append("Ablage unlesbar: " + name)
        return {}
    if (not isinstance(roh, dict) or roh.get("schema") != 1
            or not isinstance(roh.get("eintraege"), dict)):
        fehler.append("Ablage unlesbar: " + name)
        return {}
    daten = roh["eintraege"]
    if daten.get("textkodierung") == "json-ascii-v1":
        daten.pop("textkodierung")
        return _textabbild(daten, lambda s: json.loads('"' + s + '"'))
    return daten


def _kommentar_passt(text, melden):
    """Obere Schranke fuer Text + sichtbare Fallliste + finales Fall-Merkmal.

    Quelle: worker_start.py starten(), marker_json(), erwaehnungen_entschaerfen().
    ASCII-JSON ist mindestens so lang wie dessen Unicode-JSON; '@' wird dort
    hoechstens einmal entschaerft. Kopf/Zaehler/Stand deckt die Reserve ab.
    """
    kennungen = [f["kennung"] for f in melden]
    liste = "\n".join("- " + html.escape(k) for k in kennungen)
    merkmal = json.dumps([[k, "", ""] for k in kennungen], ensure_ascii=True)
    merkmal = merkmal.replace("<", "\\u003c").replace(">", "\\u003e").replace("@", "\\u0040")
    return (len(text) + text.count("@") + len(liste) + liste.count("@")
            + len(merkmal) + KOPF_RESERVE < KOMMENTAR_ZEICHEN)


def _ereignisse(protokoll, bestaetigt, offen):
    faelle, buendel = [], collections.Counter()
    for z in protokoll:
        art = z.get("art")
        if art == "aufgehalten":
            text = str(z.get("grund", "kein Text vermerkt"))
            faelle.append({"kennung": _kennung(art, text, z["zeit"]),
                           "art": art, "text": text, "zeit": z["zeit"]})
        elif art == "fehler":
            # Protokollvertrag: meldung; alte Zeilen durften grund verwenden.
            text = z.get("meldung")
            if not text:
                text = z.get("grund")
            if not text:
                text = "Fehler ohne Meldung"
            buendel[(str(text), z["zeit"][:10])] += 1
    for (text, tag), anzahl in sorted(buendel.items()):
        basis = _kennung("fehler", text, tag)
        # Alte Ablagen haben noch keine zaehler; ihre Felder bleiben optional.
        von = bestaetigt.get("fehler_zaehler", {}).get(basis, 0)
        if anzahl <= von:
            continue
        bis = anzahl
        if basis in offen and offen[basis]["von"] == von:
            bis = offen[basis]["bis"]
        faelle.append({"kennung": _fallkennung(f"{basis} / Zeilen {von + 1}-{bis}"), "art": "fehler",
                       "text": text, "anzahl": bis - von, "zeit": tag,
                       "fehler_basis": basis, "fehler_von": von, "fehler_bis": bis})
    return faelle


def _zahlen(historie, heute):
    woche = [f for f in historie if zeit(f["gemeldet"]) >= heute - dt.timedelta(days=7)
             and not f["gelistet"]]
    unbekannt = sum(f["verursacher"]["sitzung"] == "unbekannt" for f in woche)
    return {"woche_ohne_liste": len(woche),
            "unbekannt_quote": unbekannt / len(woche) if woche else 0,
            "aufbewahrt": len(historie),
            "ursache_offen": sum(f["ursache"].startswith("Ursache offen") for f in woche)}


def _a4(historie, protokoll, heute):
    """Gleitende Gegenprobe; der Start nach Landung aller Pflicht-Wellen ist extern."""
    seit = heute - dt.timedelta(days=14)
    fenster = [f for f in historie if zeit(f["gemeldet"]) >= seit and not f["gelistet"]]
    return {"ursachen": dict(collections.Counter(f["ursache"] for f in fenster)),
            "ursache_offen": sum(f["ursache"].startswith("Ursache offen") for f in fenster),
            "ohne_liste": len(fenster),
            "unbekannt_quote": (sum(f["verursacher"]["sitzung"] == "unbekannt" for f in fenster)
                                / len(fenster) if fenster else 0),
            "aufgehalten_vermerkt": sum(
                z.get("art") == "aufgehalten" and zeit(z["zeit"]) >= seit for z in protokoll)}


def bericht_text(funde, protokoll, *, seit=None, bis=None):
    """Nur vorbereitete, befehlsfreie Daten rendern."""
    z = []
    for f in funde:
        if f["art"] == "fund":
            v = f["verursacher"]
            status = "in Liste" if f["gelistet"] else "ohne Grund"
            if f["grund"]:
                if not f["gelistet"]:
                    status = "nachgereichter Grund"
                status += ": " + _kurz(f["grund"])
            z.append(f"{_kurz(f['pfad'])} · {_kurz(f['zeit'])} · {_kurz(v['sitzung'])}"
                     + f" · Konto {_kurz(v['konto'])}"
                     + (f" · Helfer {_kurz(v['helfer'])}" if v["helfer"] else "")
                     + f" · Werkzeug {_kurz(v['werkzeug'])} · {status} · {_kurz(f['ursache'])}"
                     + (" · schon wieder weg" if f.get("weg") else ""))
        else:
            z.append(f"{f['art']}: {_kurz(f['text'])} · Anzahl {f.get('anzahl', 1)}")
    bis = jetzt() if bis is None else bis
    seit = bis - dt.timedelta(hours=ERSTLAUF_STUNDEN) if seit is None else seit
    warnungen = {}
    for p in protokoll:
        if p.get("art") == "warnung" and seit < zeit(p["zeit"]) <= bis and p.get("pfad"):
            warnungen.setdefault(norm(p["pfad"]), p["pfad"])
    aufhalte = [p for p in protokoll if p.get("art") == "aufgehalten"]
    z.append(f"Warnungen: {len(warnungen)}; aufgehalten: {len(aufhalte)} "
             "(0 = kein Fall vermerkt)")
    verschwunden, unpruefbar = 0, 0
    for pfad in warnungen.values():
        laufwerk = ntpath.splitdrive(pfad)[0]
        if laufwerk and not os.path.isdir(laufwerk + "/"):
            unpruefbar += 1
            if unpruefbar <= MAX_WARNPFADE:
                z.append("nicht pruefbar: " + _kurz(pfad))
            continue
        if not os.path.lexists(pfad):
            verschwunden += 1
            if verschwunden <= MAX_WARNPFADE:
                z.append("schon wieder weg: " + _kurz(pfad))
    if verschwunden > MAX_WARNPFADE:
        z.append(f"weitere verschwundene Pfade: {verschwunden - MAX_WARNPFADE}")
    if unpruefbar > MAX_WARNPFADE:
        z.append(f"weitere nicht pruefbare Pfade: {unpruefbar - MAX_WARNPFADE}")
    return "\n".join(z)


def _leer():
    return {"snapshot": {"zonen": {}, "zeit": "1970-01-01T00:00:00+00:00", "fehler": []},
            "ereignisse": [], "faelle": []}


def laufen(liste, *, stand=None, nur_pruefen=False, uhr=jetzt,
           laufwerke=feste_laufwerke, mitschriften_wurzeln=mitschriften_wurzeln, protokoll=None):
    heute = uhr()
    lesefehler = []
    # Ablagefehler nie mit Rohtext/Dateiinhalt an den Starter weitergeben.
    gespeichert = _ablage_lesen(SNAP_DATEI, lesefehler)
    historien = _ablage_lesen(FUND_DATEI, lesefehler)
    historie = historien.get("funde", [])
    historie = [f for f in historie if zeit(f["gemeldet"]) >= heute - dt.timedelta(days=AUFBEWAHREN_TAGE)]
    empfangen = stand.get("schnappschuss") if stand is not None else None
    kandidat = gespeichert.get("kandidat")
    # Runde-4-Dateien haben nur kandidat. Neue behalten die vorigen Belege.
    kandidaten = gespeichert.get("kandidaten", [])
    if kandidat and not any(k["kennung"] == kandidat["kennung"] for k in kandidaten):
        kandidaten.append(kandidat)
    quittiert = gespeichert.get("quittiert")
    bestaetigt = gespeichert.get("bestaetigt", _leer())
    belege = [b for b in kandidaten + [quittiert] if b and b["kennung"] == empfangen]
    verloren = bool(empfangen and not belege)
    if nur_pruefen and verloren:
        # Ohne die zugehoerigen Faelle kann ein Prueflauf die Quittung nicht
        # wahrheitsgemaess erhalten. Laut abbrechen, keinen leeren Beleg ausgeben.
        raise VergleichsstandVerloren("Vergleichsstand verloren")
    if nur_pruefen and belege:
        # Auch nach einem fehlgeschlagenen Versand den vorher bestaetigten
        # Beleg erhalten; ein offener neuer Kandidat darf ihn nicht ersetzen.
        ergebnis = copy.deepcopy(belege[0]["ergebnis"])
        ergebnis["schliessen"] = []
        return ergebnis
    bestaetigter_kandidat = next((k for k in kandidaten if k["kennung"] == empfangen), None)
    if bestaetigter_kandidat:
        kandidat = bestaetigter_kandidat
        bestaetigt = kandidat["stand"]
        quittiert = {"kennung": kandidat["kennung"], "ergebnis": kandidat["ergebnis"]}
        index = {f["kennung"]: f for f in historie}
        index.update({f["kennung"]: f for f in kandidat["funde"]})
        historie = list(index.values())
        historie = [f for f in historie if zeit(f["gemeldet"]) >= heute - dt.timedelta(days=AUFBEWAHREN_TAGE)]
        kandidaten = []
    if protokoll is None:
        protokoll = orte.protokoll_lesen()
    lesbar = []
    for z in protokoll:
        try:
            zeit(z["zeit"])
        except (ValueError, KeyError, TypeError):
            lesefehler.append("Protokoll-Zeile ohne lesbare Zeit")
            continue
        lesbar.append(z)
    protokoll = lesbar
    neu = schnappschuss(liste)
    neu["zeit"] = heute.isoformat()
    for daten in neu["zonen"].values():
        daten["zeit"] = neu["zeit"]
    funde = vergleich(bestaetigt["snapshot"], neu)
    # Offene Fenster sind Beobachtungen, keine Versand-Quittungen. Deshalb
    # ueberleben sie auch das Ersetzen eines nicht versandten Kandidaten.
    offen = gespeichert.get("offen", {})
    # Eine gemeinsame Struktur traegt Fenster UND vollstaendigen Fund.
    # Runde-4-Kandidaten liefern die schon damals vorbereiteten Metadaten.
    for k in gespeichert.get("kandidaten", []) + [gespeichert.get("kandidat")]:
        if k:
            for f in k["funde"]:
                offen.setdefault(f["kennung"], f)
                if "verursacher" not in offen[f["kennung"]]:
                    offen[f["kennung"]] = f
    quittierte_funde = {f["kennung"] for f in historie}
    if bestaetigter_kandidat:
        quittierte_funde.update(f["kennung"] for f in bestaetigter_kandidat["funde"])
    offen = {k: v for k, v in offen.items() if k not in quittierte_funde}
    fenster = dict(offen)
    for f in funde:
        if f["kennung"] in offen:
            f["seit"], f["bis"] = offen[f["kennung"]]["seit"], offen[f["kennung"]]["bis"]
    zuordnung_fehler = []
    # Mitschriften-Wurzeln und Inhalte nur dann suchen, wenn es wirklich Funde gibt.
    neue_funde = [f for f in funde if "verursacher" not in offen.get(f["kennung"], {})]
    wurzeln = mitschriften_wurzeln(zuordnung_fehler) if neue_funde else []
    treffer = collections.defaultdict(list)
    if neue_funde:
        for kennung, meta in _mitschriften_mehrere(neue_funde, wurzeln, zuordnung_fehler):
            treffer[kennung].append(meta)
    skripte = _skripte_lesen({f["name"] for f in funde}) if funde else (set(), False)
    for f in funde:
        if "verursacher" in offen.get(f["kennung"], {}):
            f.update({k: offen[f["kennung"]][k] for k in ("verursacher", "ursache", "gemeldet")})
        else:
            f["verursacher"] = verursacher(dict(f, _protokoll=protokoll, _wurzeln=wurzeln,
                                               _fehler=zuordnung_fehler, _treffer=treffer[f["kennung"]]))
            f["ursache"] = _ursache(f, skripte)
            f["gemeldet"] = heute.isoformat()
        gruende = [z["grund"] for z in protokoll if z.get("art") == "grund"
                   and norm(z.get("pfad", "")) == norm(f["pfad"]) and z.get("grund")
                   and zeit(z["zeit"]) >= _fenster(f)[0]]
        if gruende:
            f["grund"] = gruende[-1]
        fenster[f["kennung"]] = f
    aktuell = {f["kennung"] for f in funde}
    for k, f in offen.items():
        if k not in aktuell and "verursacher" in f and f["zone"] in neu["zonen"]:
            # Nur ein fehlender Name in der gelesenen Zone beweist Verschwinden.
            eintrag = neu["zonen"][f["zone"]]["eintraege"].get(f["name"])
            if eintrag is not None and eintrag["anlage"] != f["anlage"]:
                fenster.pop(k, None)  # Ersetzt: nur die neue Anlage bleibt ein Fund.
                continue
            f = dict(f, weg=eintrag is None)
            if eintrag is not None:
                f.update(gelistet=eintrag["gelistet"], grund=eintrag["grund"])
            funde.append(f)
            fenster[k] = f
    extras = _ereignisse(protokoll, bestaetigt, gespeichert.get("fehler_offen", {}))
    fehler_offen = {e["fehler_basis"]: {"von": e["fehler_von"], "bis": e["fehler_bis"]}
                    for e in extras if "fehler_basis" in e}
    zonen_laufwerke = {ntpath.splitdrive(p)[0].casefold() for p, _ in orte.zonen(liste)}
    for laufwerk in laufwerke():
        if ntpath.splitdrive(laufwerk)[0].casefold() not in zonen_laufwerke:
            extras.append({"kennung": "nicht geregelt / " + laufwerk,
                           "art": "laufwerk", "text": laufwerk + " nicht geregelt", "dauerhaft": True})
    for text, zahl in sorted(collections.Counter(lesefehler + neu["fehler"]).items()):
        extras.append({"kennung": _kennung("Lesefehler", text, str(zahl)),
                       "art": "fehler", "text": text, "anzahl": zahl, "dauerhaft": True})
    # Die Suche laeuft nur bei neuen Funden: ihr Fehler ist kein Dauerzustand.
    # Unquittierte Buendel behalten Tag und Anzahl auch ohne erneute Suche.
    gesehen = set(bestaetigt["ereignisse"])
    mitschrift_fehler = {e["kennung"]: e for e in gespeichert.get("mitschrift_fehler", [])}
    for text, zahl in sorted(collections.Counter(zuordnung_fehler).items()):
        e = {"kennung": _kennung("Mitschrift-Lesefehler", text, heute.date().isoformat()),
             "art": "fehler", "text": text, "anzahl": zahl}
        mitschrift_fehler.setdefault(e["kennung"], e)
    mitschrift_fehler = {k: e for k, e in mitschrift_fehler.items() if k not in gesehen}
    extras.extend(mitschrift_fehler.values())
    verlust = []
    if verloren:
        verlust.append({"kennung": _fallkennung("Vergleichsstand verloren / " + empfangen),
                        "art": "fehler", "text": "Vergleichsstand verloren; neuer Bestand erfasst; "
                        "frueher gemeldete Faelle auf der Tafel von Hand zu schliessen"})
    dauer_jetzt = {e["kennung"] for e in extras if e.get("dauerhaft")}
    dauer_vorher = set(bestaetigt.get("dauerfaelle", []))
    # Lesekompatibilitaet Runde 4: deren Laufwerks-Faelle waren schon dauerhaft.
    dauer_vorher.update(f["kennung"] for f in bestaetigt["faelle"] if f["art"] == "laufwerk")
    schliessen = sorted(
        {f["kennung"] for f in bestaetigt["faelle"] if f["kennung"] not in dauer_jetzt}
        | (dauer_vorher - dauer_jetzt))
    alle = verlust + funde + [e for e in extras if e["kennung"] not in
                    (dauer_vorher if e.get("dauerhaft") else gesehen)]
    melden = alle[:MAX_MELDEN]
    seit = zeit(bestaetigt["snapshot"]["zeit"])
    if bestaetigt["snapshot"]["zeit"] == _leer()["snapshot"]["zeit"]:
        seit = heute - dt.timedelta(hours=ERSTLAUF_STUNDEN)
    # Auswahl nur im Speicher. Auch Warnpfade, freie Felder, sichtbare Kennungen
    # und Marker werden eingerechnet; kein weiterer Verzeichnis-Lesegang.
    bericht_basis = bericht_text([], protokoll, seit=seit, bis=heute)
    while len(melden) > 1 and not _kommentar_passt(
            bericht_text(melden, [], seit=seit, bis=heute) + bericht_basis, melden):
        melden.pop()
    gesendet = {f["kennung"] for f in melden}
    ausgewaehlt = [f for f in funde if f["kennung"] in gesendet]
    folge = copy.deepcopy(bestaetigt)
    # Vor dem Vorruecken der globalen Berichtsuhr alte Zonen-Zeiten sichern.
    # Lesekompatibilitaet fuer Staende vor Runde 4 ohne zonenweise Zeit.
    for daten in folge["snapshot"]["zonen"].values():
        if "zeit" not in daten:
            daten["zeit"] = folge["snapshot"]["zeit"]
    folge["snapshot"]["zeit"] = neu["zeit"]
    # Neue Zonen werden voll als Bestand aufgenommen; abwesende Zonen behalten.
    for zone, daten in neu["zonen"].items():
        folge["snapshot"]["zonen"][zone] = copy.deepcopy(daten)
    # Nur gesendete Funde duerfen bestaetigt werden, der Rest bleibt neu.
    for f in funde:
        if f["kennung"] not in gesendet and not f.get("weg"):
            zone, name = f["zone"], f["name"]
            alt = bestaetigt["snapshot"]["zonen"][zone]["eintraege"]
            if name in alt:
                folge["snapshot"]["zonen"][zone]["eintraege"][name] = copy.deepcopy(alt[name])
            else:
                del folge["snapshot"]["zonen"][zone]["eintraege"][name]
    folge["ereignisse"] = sorted(gesehen | {e["kennung"] for e in melden
                                          if e["art"] != "fund" and not e.get("dauerhaft")})
    folge["dauerfaelle"] = sorted((dauer_vorher & dauer_jetzt)
                                 | {e["kennung"] for e in melden if e.get("dauerhaft")})
    folge["fehler_zaehler"] = dict(bestaetigt.get("fehler_zaehler", {}))
    for e in melden:
        if "fehler_basis" in e:
            folge["fehler_zaehler"][e["fehler_basis"]] = e["fehler_bis"]
    folge["faelle"] = melden
    laufende_historie = historie + [f for f in ausgewaehlt
                                   if f["kennung"] not in {h["kennung"] for h in historie}]
    zahlen = _zahlen(laufende_historie, heute)
    zahlen["a4_14_tage"] = _a4(laufende_historie, protokoll, heute)
    text = bericht_text(melden, protokoll, seit=seit, bis=heute)
    text += (f"\nWoche ohne Listen-Eintrag: {zahlen['woche_ohne_liste']}"
             f"; Unbekannt-Quote: {zahlen['unbekannt_quote']:.1%}"
             f"; Ursache offen: {zahlen['ursache_offen']}")
    a4 = zahlen["a4_14_tage"]
    text += (f"\nGleitende 14 Tage (keine Abnahme): Ursachen {_kurz(a4['ursachen'])}; "
             f"Ursache offen {a4['ursache_offen']}; "
             f"aufgehalten vermerkt {a4['aufgehalten_vermerkt']}")
    if len(alle) > len(melden):
        text += (f"\nObergrenze {MAX_MELDEN} / {KOMMENTAR_ZEICHEN} Zeichen: "
                 f"{len(alle) - len(melden)} noch unbestaetigt.")
    # Inhalt statt Zufall: gleicher unbestaetigter Lauf traegt dieselbe Kennung.
    kennung = hashlib.sha256(json.dumps(folge, sort_keys=True).encode("utf-8")).hexdigest()
    if len(kandidaten) >= MAX_KANDIDATEN and all(k["kennung"] != kennung for k in kandidaten):
        text += "\nKandidaten-Obergrenze 10: 1 mittlerer Beleg entfaellt; Funde bleiben offen."
    # Auch die SQLite-Ablage des Starters ist eine UTF-8-Grenze. Vollstaendige
    # Originalnamen bleiben in den umkehrbar kodierten eigenen Funddaten.
    ausgabe_faelle = _textabbild(
        melden, lambda s: s.encode("utf-8", "backslashreplace").decode("utf-8"))
    ergebnis = {"melden": ausgabe_faelle, "uebersprungen": [], "warnungen": [],
                "staende": {"schnappschuss": kennung}, "klartext": text, "zahlen": zahlen,
                "schliessen": schliessen}
    if nur_pruefen:
        ergebnis["staende"] = {} if stand is None else dict(stand)
        ergebnis["melden"] = []
        ergebnis["schliessen"] = []
        return ergebnis
    neuer_kandidat = {"kennung": kennung, "stand": folge, "funde": ausgewaehlt,
                      "ergebnis": copy.deepcopy(ergebnis)}
    kandidaten = [k for k in kandidaten if k["kennung"] != kennung] + [neuer_kandidat]
    if len(kandidaten) > MAX_KANDIDATEN:
        kandidaten = kandidaten[:1] + kandidaten[-(MAX_KANDIDATEN - 1):]
    if not ablage.aendere(FUND_DATEI, lambda _: _speicherform({"funde": historie}),
                         melder=lambda _: None):
        raise OSError("Fund-Ablage nicht geschrieben; nichts bestaetigt")
    if not ablage.aendere(SNAP_DATEI, lambda _: _speicherform({
            "bestaetigt": bestaetigt, "kandidat": neuer_kandidat, "kandidaten": kandidaten,
            "quittiert": quittiert, "offen": fenster, "fehler_offen": fehler_offen,
            "mitschrift_fehler": list(mitschrift_fehler.values())}),
            melder=lambda _: None):
        raise OSError("Schnappschuss nicht geschrieben; nichts bestaetigt")
    return ergebnis


def main(argv=None):
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--nur-pruefen", "--trocken", action="store_true")
    parser.add_argument("--stand", type=json.loads)
    args = parser.parse_args(argv)
    try:
        if args.stand is not None and (not isinstance(args.stand, dict)
                                      or any(not isinstance(v, str) for v in args.stand.values())):
            raise ValueError("Stand muss ein Objekt aus Texten sein")
        e = laufen(orte.laden(), stand=args.stand, nur_pruefen=args.nur_pruefen)
        ausgabe = json.dumps(e, ensure_ascii=True) if args.json else e["klartext"]
    except Exception as exc:
        # Prozessgrenze: auch unerwartete Ausnahmen duerfen keinen
        # Befehlstext/Traceback an den Starter weiterreichen (Auftrag R4).
        # Nur die vereinbarten Orts- und eigenen Standfehler duerfen Text liefern.
        text = type(exc).__name__
        if isinstance(exc, (orte.OrteFehler, VergleichsstandVerloren)):
            text += ": " + str(exc)
        print("ABBRUCH: Orte-Bericht nicht ausfuehrbar (" + text + ")", file=sys.stderr)
        return 1
    print(ausgabe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
