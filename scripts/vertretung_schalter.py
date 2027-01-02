"""B2: fail-closed Verlauf/Belege. Schreiben nur per installiertem UAC-Skript."""
import argparse
import ctypes as c
from ctypes import wintypes as w
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import NamedTuple

WURZEL_STANDARD = Path(r"C:\ProgramData\KS-Freigabe")
BOT_KONTO = "ks-review"
BELEGE_REL = "docs/belege/4928-reviewbot"
# Quelle: Bauplan B1-Ausgabe/E9, Betriebssperre B2; kein Echtheitsbeweis.
VORHER_DATEI = "vorher_messung.jsonl"
PROBE_DATEI = "probe_protokoll.json"
BOT_ZEILE = re.compile(r"^\*\*Vom Review-Bot abgenommen am \d{4}-\d{2}-\d{2}\*\* · Beleg (https://github\.com/[^/\s]+/[^/\s]+/issues/\d+#issuecomment-\d+)\s*$", re.M)

class OffeneDatei(NamedTuple):
    inhalt: bytes
    besitzer: str
    reparse: bool
    links: int

def _wurzel(wurzel):
    return Path(wurzel) if wurzel is not None else Path(os.environ.get("KS_FREIGABE_WURZEL", WURZEL_STANDARD))

def _utc(zeit):
    if not isinstance(zeit, datetime) or zeit.tzinfo is None or zeit.utcoffset() is None:
        raise ValueError("Zeit muss zeitzonenbewusst sein")
    return zeit.astimezone(timezone.utc)

def _zeit(text):
    return _utc(datetime.fromisoformat(text.replace("Z", "+00:00")))

def _stand_lesen(zeit: datetime, *, wurzel=None) -> str | None:
    """None unterscheidet fehlende Bestaetigung vom expliziten Stand aus."""
    try:
        # B2 E5: ks-vortest kann lokal laufen. CI darf die installierte Wahrheit
        # nicht zur Autorisierung nutzen. Explizite Test-/Probe-Wurzeln bleiben
        # fuer hermetische Tests verfuegbar (feste B2-Schnittstelle).
        if wurzel is None and "KS_FREIGABE_WURZEL" not in os.environ and os.environ.get("GITHUB_ACTIONS") == "true":
            return None
        t = _utc(zeit)
        daten = json.loads((_wurzel(wurzel) / "vertretung.json").read_bytes())
        if type(daten["version"]) is not int or daten["version"] != 1 or not isinstance(daten["verlauf"], list):
            return None
        stand, zuletzt = None, None
        for e in daten["verlauf"]:
            wann = _zeit(e["zeit"])
            if e["stand"] not in ("an", "aus") or (zuletzt is not None and wann < zuletzt):
                return None
            zuletzt = wann
            if wann <= t:
                stand = e["stand"]
        return stand
    except Exception:  # Externe Datei/OS/JSON: kein bestaetigter Stand (S5).
        return None


def stand_zu(zeit: datetime, *, wurzel=None) -> str:
    stand = _stand_lesen(zeit, wurzel=wurzel)
    return "aus" if stand is None else stand


def ziel_karte_block(text: str) -> str | None:
    """Gemeinsamer S4-Schnitt fuer Treue und Hook (wie Bot #4980).

    Erst Code-Fences und HTML-Kommentare entfernen, dann den ersten
    Ziel-Karten-Block bis zur naechsten ##-Sektion lesen. Kein Trimmen
    oder Entfernen von Go-Zeilen: der historische Hans-Go-Hash ist separat.
    """
    import gate_vorflug as gate
    return gate._ziel_karte_block(gate._HTML_KOMMENTAR_RE.sub("", gate._text_ohne_code_fences(text)))


def karte_sha12(block: str) -> str:
    """S4 + Nachtrag #4980: Abnahme-Zeilen gehoeren nicht zum Karten-Hash.

    Nach dem Block-Schnitt CRLF/CR zu LF normalisieren, nur an LF trennen
    (Unicode-Zeilentrenner bleiben Inhalt) und Abnahme-Zeilen entfernen.
    Am Blockende entfallen Leerzeilen, Trennlinien (`---`) und Leerzeichen/
    Tabulatoren; sonst alle Bytes (auch Rand-Leerraum am Anfang und Go-Zeilen)
    erhalten; mit LF verbinden, SHA-256 auf UTF-8, erste 12 Hex-Zeichen.
    Dieselbe Rechnung wie `review_lage.karte_sha12`.
    """
    normal = block.replace("\r\n", "\n").replace("\r", "\n")
    zeilen = [z for z in normal.split("\n")
              if not z.lstrip(" \t").startswith(("**Von Hans abgenommen am", "**Vom Review-Bot abgenommen am"))]
    while zeilen and zeilen[-1].strip(" \t") in ("", "---"):
        zeilen.pop()
    inhalt = "\n".join(zeilen).rstrip(" \t")
    return hashlib.sha256(inhalt.encode("utf-8")).hexdigest()[:12]

def oeffne_standard(pfad) -> OffeneDatei:
    """Win32: Besitzer-SID/Typ/Links/Inhalt ueber denselben geoeffneten Handle."""
    if os.name != "nt":
        raise OSError("Windows-Handle erforderlich")
    k, a = c.WinDLL("kernel32", use_last_error=True), c.WinDLL("advapi32", use_last_error=True)
    ptr = c.c_void_p
    def api(dll, name, args, rest=w.BOOL):
        f = getattr(dll, name)
        f.argtypes, f.restype = args, rest
        return f
    create = api(k, "CreateFileW", [w.LPCWSTR,w.DWORD,w.DWORD,ptr,w.DWORD,w.DWORD,w.HANDLE], w.HANDLE)
    close = api(k, "CloseHandle", [w.HANDLE])
    free = api(k, "LocalFree", [ptr], ptr)
    class Info(c.Structure):
        _fields_ = [("attributes",w.DWORD),("created",w.FILETIME),("access",w.FILETIME),("written",w.FILETIME),
                    ("volume",w.DWORD),("high",w.DWORD),("low",w.DWORD),("links",w.DWORD),("ih",w.DWORD),("il",w.DWORD)]
    info_api = api(k, "GetFileInformationByHandle", [w.HANDLE,c.POINTER(Info)])
    security_api = api(a, "GetSecurityInfo", [w.HANDLE,w.DWORD,w.DWORD,c.POINTER(ptr),ptr,ptr,ptr,c.POINTER(ptr)], w.DWORD)
    lookup = api(a, "LookupAccountNameW", [w.LPCWSTR,w.LPCWSTR,ptr,c.POINTER(w.DWORD),w.LPWSTR,c.POINTER(w.DWORD),c.POINTER(w.DWORD)])
    equal = api(a, "EqualSid", [ptr,ptr])
    read = api(k, "ReadFile", [w.HANDLE,ptr,w.DWORD,c.POINTER(w.DWORD),ptr])
    h = create(str(pfad), 0x80000000 | 0x20000, 1, None, 3, 0x200000 | 0x2000000, None)
    if h == w.HANDLE(-1).value:
        raise c.WinError(c.get_last_error())
    sd = ptr()
    try:
        info, owner = Info(), ptr()
        if not info_api(h, c.byref(info)):
            raise c.WinError(c.get_last_error())
        if info.attributes & (0x400 | 0x10) or info.links != 1:
            raise OSError("Reparse/Verzeichnis/Hardlink")
        result = security_api(h, 1, 1, c.byref(owner), None, None, None, c.byref(sd))
        if result:
            raise c.WinError(result)
        size, ds, use = w.DWORD(), w.DWORD(), w.DWORD()
        # SID des lokalen Kontos, nicht irgendein Domain-Konto gleichen Namens.
        konto = os.environ["COMPUTERNAME"] + "\\" + BOT_KONTO
        lookup(None, konto, None, c.byref(size), None, c.byref(ds), c.byref(use))
        if c.get_last_error() != 122:
            raise c.WinError(c.get_last_error())
        sid, domain = c.create_string_buffer(size.value), c.create_unicode_buffer(ds.value)
        if not lookup(None,konto,sid,c.byref(size),domain,c.byref(ds),c.byref(use)) or not equal(owner,sid):
            raise OSError("Besitzer ist nicht lokales Bot-Konto")
        # 64 KiB ReadFile-Stuecke, kein Inhaltslimit; bis EOF lesen.
        buf, n, teile = c.create_string_buffer(65536), w.DWORD(), []
        while True:
            if not read(h,buf,len(buf),c.byref(n),None):
                raise c.WinError(c.get_last_error())
            if n.value == 0:
                break
            teile.append(buf.raw[:n.value])
        return OffeneDatei(b"".join(teile),BOT_KONTO,False,info.links)
    finally:
        if sd:
            free(sd)
        close(h)

def beleg_finden(kommentar_url: str, karte_sha12: str, *, wurzel=None, oeffne=None) -> dict | None:
    try:
        leser = oeffne_standard if oeffne is None else oeffne
        for pfad in (_wurzel(wurzel) / "abnahmen").glob("*.json"):
            try:
                f = leser(pfad)
                if f.reparse or f.links != 1 or f.besitzer.rsplit("\\",1)[-1].casefold() != BOT_KONTO:
                    continue
                b = json.loads(f.inhalt)
                if (type(b["version"]) is not int or b["version"] != 1 or pfad.stem != b["antrag_id"]
                        or not re.fullmatch(r"[a-z0-9-]+",b["antrag_id"])
                        or type(b["ticket"]) is not int or b["ticket"] <= 0
                        or b["kommentar_url"] != kommentar_url or b["karte_sha12"] != karte_sha12
                        or not re.fullmatch(r"[0-9a-f]{12}",b["karte_sha12"])):
                    continue
                _zeit(b["zeit"])
                return b
            except Exception:  # Externe Beleg-Datei: Fehler ist keine Abnahme.
                continue
    except Exception:  # Externe Ordner-/OS-Grenze.
        return None
    return None

def bot_abnahme_gilt(kommentar_url: str, karte_sha12: str, *, wurzel=None, oeffne=None) -> bool:
    b = beleg_finden(kommentar_url,karte_sha12,wurzel=wurzel,oeffne=oeffne)
    return b is not None and stand_zu(_zeit(b["zeit"]),wurzel=wurzel) == "an"

beleg_pruefen = beleg_finden

def _betrieb_bereit(ordner):
    try:
        zeilen = [z for z in (ordner / VORHER_DATEI).read_text(encoding="utf-8").splitlines() if z.strip()]
        if not zeilen:
            return False
        # Bauplan B1 Ausgabeformat: syntaktisches JSON allein ist keine Messung.
        messfelder = {"woche", "grund", "stunden", "faelle", "offen"}
        messung_vorhanden = False
        for z in zeilen:
            messung = json.loads(z)
            if isinstance(messung, dict) and messfelder <= messung.keys():
                messung_vorhanden = True
        if not messung_vorhanden:
            return False
        p = json.loads((ordner / PROBE_DATEI).read_text(encoding="utf-8"))
        return type(p["version"]) is int and p["version"] == 1 and all(p["ergebnisse"][k] == "bestanden" for k in "abcde")
    except Exception:  # Betriebssperre: fehlend/kaputt = kein Einschalten.
        return False


def _uac(stand, skript):
    if os.name != "nt" or not skript.is_file():
        return False
    class Execute(c.Structure):
        _fields_ = [("cbSize",w.DWORD),("fMask",w.ULONG),("hwnd",w.HWND),
                    ("lpVerb",w.LPCWSTR),("lpFile",w.LPCWSTR),("lpParameters",w.LPCWSTR),
                    ("lpDirectory",w.LPCWSTR),("nShow",c.c_int),("hInstApp",w.HINSTANCE),
                    ("lpIDList",c.c_void_p),("lpClass",w.LPCWSTR),("hkeyClass",w.HKEY),
                    ("dwHotKey",w.DWORD),("hIcon",w.HANDLE),("hProcess",w.HANDLE)]
    shell, kernel = c.WinDLL("shell32",use_last_error=True), c.WinDLL("kernel32",use_last_error=True)
    shell.ShellExecuteExW.argtypes = [c.POINTER(Execute)]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE,w.DWORD]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE,c.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    start = Execute()
    start.cbSize, start.fMask, start.lpVerb = c.sizeof(start), 0x40, "runas"
    start.lpFile = str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe")
    start.lpParameters = '-NoProfile -File "' + str(skript) + '" ' + stand
    start.nShow = 1
    if not shell.ShellExecuteExW(c.byref(start)):
        return False
    try:
        # INFINITE: Hans' Rueckfrage/lebender Schreibprozess hat keine Stoppuhr.
        if kernel.WaitForSingleObject(start.hProcess,0xFFFFFFFF) != 0:
            return False
        code = w.DWORD()
        return bool(kernel.GetExitCodeProcess(start.hProcess,c.byref(code))) and code.value == 0
    finally:
        kernel.CloseHandle(start.hProcess)


def _gleicher_ort(a, b) -> bool:
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def _grundkopie() -> str:
    """Die gueltige ks-bau-Grundkopie `ks-bau/_haupt` (alter oder neuer Ort), aus der Wurzel-Kette."""
    import wurzeln
    return wurzeln.code_grundkopie(wurzeln.systemorte().fremd_ordner)


def _abgeloest_hinweis() -> str:
    """Zusatz zur Verweigerung, wenn dieses Skript in der abgeloesten installierten Kopie liegt; sonst leer."""
    import wurzeln
    try:
        if not _gleicher_ort(Path(__file__).resolve().parents[1], wurzeln.systemorte().installierte_kopie):
            return ""
        hinweis = " ks-bau-installiert ist abgelöst, nicht benutzen; "
        kopie = _grundkopie()
        if Path(kopie).is_dir():
            return hinweis + "gültig ist " + kopie
        gesetzt = any(os.environ.get(n) for n in wurzeln.ENV_SYSTEM_ORT)
        return hinweis + ("die Grundkopie ist unter KS_SYSTEM_ORT nicht zu finden" if gesetzt
                          else "KS_SYSTEM_ORT fehlt, darum ist die Grundkopie nicht bestimmbar")
    except wurzeln.WurzelFehler as exc:
        return " Gueltiger Ordner nicht bestimmbar: " + str(exc)


def _papier_ort() -> Path:
    """Papier-Wurzel aus der Wurzel-Kette; die Grundkopie traegt keine Belege, dort gilt der Hauptordner.

    Ein gesetztes KS_PAPIER_ROOT und Ticket-Ordner behalten ihren Weg.
    """
    import wurzeln
    code = str(Path(__file__).resolve().parents[1])
    basis = wurzeln.papier_basis(workspace_root=code)
    if (not any(os.environ.get(n) for n in wurzeln.ENV_PAPIER_ROOT) and _gleicher_ort(basis, code)
            and _gleicher_ort(code, _grundkopie())):
        basis = wurzeln.hauptordner_ort()
    return Path(basis)


def main(argv=None, *, uac=None, belege_ordner=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stand",choices=("an","aus","zeigen"))
    args = parser.parse_args(argv)
    vorher = stand_zu(datetime.now(timezone.utc))
    if args.stand == "zeigen":
        print(vorher)
        return 0
    if args.stand == "an" and belege_ordner is None:     # der Ort wird nur fuer `an` gebraucht und nur dort aufgeloest
        import wurzeln
        try:
            belege_ordner = _papier_ort() / BELEGE_REL
        except wurzeln.WurzelFehler as exc:
            print("Betriebssperre: Papier-Ort nicht bestimmbar (nicht prüfbar): " + str(exc),file=sys.stderr)
            return 2
    if args.stand == "an" and not _betrieb_bereit(Path(belege_ordner)):
        print("Betriebssperre: Vorher-Messung oder bestandene Probe fehlt/ungueltig." + _abgeloest_hinweis(),file=sys.stderr)
        return 2
    # Test-Wurzel lenkt NUR Lesungen um; UAC startet immer die installierte Fassung.
    skript = WURZEL_STANDARD / "schalter_schreiben.ps1"
    try:
        start = _uac if uac is None else uac
        if not start(args.stand,skript):
            print("Abbruch: installiertes Schreib-Skript fehlt, UAC abgelehnt oder Lauf fehlgeschlagen.",file=sys.stderr)
            return 1
        # Sicherheits-Grundstellung aus ist keine Bestaetigung eines Schreib-Laufs.
        nachher = _stand_lesen(datetime.now(timezone.utc))
        if nachher != args.stand:
            print("Abbruch: Schalter-Datei bestaetigt angeforderten Stand nicht.",file=sys.stderr)
            return 1
        if nachher != vorher:
            import halte_tafel
            return halte_tafel.vertretung_anzeige_schreiben(nachher)
        return 0
    except Exception as exc:  # Windows-/Journal-Grenze: Fehler laut, nie Erfolg vortaeuschen.
        print("Schalter-Aufruf fehlgeschlagen: " + str(exc),file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
