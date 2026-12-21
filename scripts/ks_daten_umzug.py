"""Daten-Umzug C: nach D: fuer Orca-Datenbanken und Temp-Ort (BAUPLAN SYS-PCLAST-01 GL-19, E5 und E5b, Ticket #3517).

Laien-Ebene: Orca, Claude und die CLIs sollen nicht auf die langsame Platte C: warten. Dieses Skript
zieht die Orca-Datenbanken (neun Dateien) nach D:, laesst am alten Ort einen Verweis (Datei-Symlink)
zurueck und fuehrt ein Journal, mit dem alles rueckgaengig geht. Hans startet es selbst als
Administrator bei geschlossenem Orca. Zusaetzlich stellt es TEMP/TMP des Benutzers auf `D:\\Temp`
(E5b) und stellt den alten Wert wieder her. Anmeldedateien bleiben auf C: und werden nie geoeffnet.

Technik: Befehle `plan` (Trockenlauf, aendert nichts), `anwenden --ja-echt`, `pruefen`,
`zurueck --ja-echt [--posten <name>]`, `temp-plan`, `temp-setzen --ja-echt`, `temp-zurueck --ja-echt`.
Alles Verdrahtete (Prozessliste, Administrator-Pruefung, freier Platz, Kopie, Symlink, Rechte,
Variablen-Schreiber) steckt in `Umgebung` und ist im Test austauschbar; die echten Orte werden von
Tests nie beruehrt. Vorbild fuer die Form: `scripts/ks_ort_abgleich.py` (Trockenlauf, `--ja-echt`).

Werte (Wert, Quelle, Konsequenz): Platz-Reserve 1,1 (BAUCH, Plan E5) - darunter Abbruch vor der ersten
Kopie. `robocopy /R:1 /W:1` (Plan E5, wie E4) - gesperrte Datei scheitert schnell, Exit ab 8 ist Fehler
(Microsoft-Doku robocopy). Kein Zeitlimit fuer die Kopie (Regel Lebenszeichen vor Stoppuhr): die
robocopy-Ausgabe laeuft sichtbar mit. Rundruf WM_SETTINGCHANGE 5000 ms je Fenster (Microsoft-Beispiel,
BAUCH) - danach laeuft er weiter, die Variable steht in der Registry. Zustaende im Journal sind ASCII
(`geprueft` statt `geprüft`), weil Konsole und Helfer-Skripte cp1252 sind.
"""
from __future__ import annotations

import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

if __package__ in (None, ""):  # Aufruf als `python scripts/ks_daten_umzug.py`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

PLATZ_FAKTOR = 1.1  # 1,1 · BAUCH (Plan E5, Werte) · darunter Abbruch vor der ersten Kopie.
ROBOCOPY_OK_BIS = 8  # Exit ab 8 ist Fehler · Microsoft-Doku robocopy, Exit-Codes.
REPARSE = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT (Windows), Symlink und Junction.
UMZUG_ORDNER = "_umzug"
STANDARD_ZIEL = r"D:\KS-Daten"
STANDARD_TEMP = r"D:\Temp"
SETTINGCHANGE_MS = 5000  # 5000 ms · BAUCH, Microsoft-Beispiel · Rundruf bricht je Fenster ab.

# Ausschlussliste Anmeldedateien (Plan E5): Dateinamen-Muster, ohne Ruecksicht auf Gross-/Kleinschreibung.
AUSSCHLUSS_MUSTER = (
    "*credential*", "auth*.json", "mcp-auth.json", "*oauth*", "*token*", "*.key", "*.pem", "*secret*",
    "*session*.enc", "*.enc", "account-session*", "*cookie*", "network trust tokens*", "local state",
    "login data", "local storage", "indexeddb",
)
# Wurzeln, die nie selbst ein Posten sind (relativ zum Benutzerordner).
WURZELN = (
    ".claude", ".codex", ".local/share/opencode", "AppData/Roaming/orca", ".gemini", ".gemini/antigravity-cli",
    "AppData/Roaming/Notion", "AppData/Roaming/Notion/Partitions/notion", ".pi",
)
MASKE = "<maskiert>"

# Zustandsfolge je Posten: geplant -> kopiert -> geprueft -> umbenannt -> verlinkt -> fertig.
ZUSTAENDE = ("geplant", "kopiert", "geprueft", "umbenannt", "verlinkt", "fertig")
# Ist-Zustand je Datei, der zum Journal-Zustand passen darf (Journal ist Wegweiser, die Platte entscheidet).
ERLAUBT = {
    "geplant": {"quelle"}, "kopiert_begonnen": {"quelle"}, "kopiert": {"quelle"},
    "geprueft_begonnen": {"quelle"}, "geprueft": {"quelle"}, "umbenannt_begonnen": {"quelle", "umbenannt"},
    "umbenannt": {"umbenannt"}, "verlinkt_begonnen": {"umbenannt", "verlinkt"},
    "verlinkt": {"verlinkt"}, "fertig": {"verlinkt"},
}


class UmzugFehler(Exception):
    """Abbruch mit lesbarer Meldung; main() gibt sie aus und endet mit Exit 1."""


@dataclass
class Posten:
    name: str
    ordner: Path  # Quell-Ordner (Orca-Wurzel); nur die benannten Dateien werden angefasst
    dateien: tuple  # Namen der Hauptdateien; `-wal`/`-shm` kommen dazu, soweit vorhanden
    ziel_unter: str = "orca"


def standard_posten(quell_ordner: Path) -> list:
    return [
        Posten("orca-db", quell_ordner, ("agent-session-domain.db",)),
        Posten("orca-orchestrierung-db", quell_ordner, ("orchestration.db", "bot-items.sqlite")),
    ]


# --- verdrahtete Werkzeuge (Standard) --------------------------------------------------------

def _prozesse_standard() -> list:
    ausgabe = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", check=True, **verborgen_kwargs()).stdout
    namen = []
    for zeile in ausgabe.splitlines():
        if zeile.startswith('"'):
            namen.append(zeile.split('","')[0].strip('"'))
    return namen


def _ist_admin_standard() -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _frei_standard(pfad: Path) -> int:
    pfad = Path(pfad)
    while not pfad.exists() and pfad != pfad.parent:
        pfad = pfad.parent
    return shutil.disk_usage(pfad).free


def _oem_kodierung() -> str:
    """Codepage der Konsolen-Ausgabe von robocopy (OEM, z. B. cp850); Rueckfall cp850."""
    try:
        import ctypes
        name = f"cp{ctypes.windll.kernel32.GetOEMCP()}"
        "".encode(name)
        return name
    except (AttributeError, OSError, LookupError):
        return "cp850"


def _zeile_ausgeben(text: str) -> None:
    """Ausgabe darf den Kopierschritt nie abbrechen: nicht kodierbare Zeichen werden ersetzt, Ausgabefehler verschluckt."""
    try:
        print(text, flush=True)
    except (UnicodeError, OSError, ValueError):
        try:
            print(text.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
        except (UnicodeError, OSError, ValueError):
            pass


def _kopieren_standard(quelle: Path, ziel: Path, namen: list) -> int:
    befehl = ["robocopy", str(quelle), str(ziel), *namen, "/COPY:DAT", "/R:1", "/W:1", "/NP"]
    # Ohne eigenes Fenster (verborgen_kwargs); die Ausgabe (OEM-Bytes) wird zeilenweise dekodiert und weitergereicht (Lebenszeichen).
    prozess = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **verborgen_kwargs())
    kodierung = _oem_kodierung()
    try:
        try:
            for roh in prozess.stdout:
                _zeile_ausgeben(roh.decode(kodierung, errors="replace").rstrip())
        except (OSError, ValueError):
            pass  # Lesefehler der Anzeige: robocopy laeuft trotzdem zu Ende, der Exit-Code entscheidet
        return prozess.wait()
    finally:
        if prozess.poll() is None:  # jeder andere Abbruch: Kind beenden und warten
            prozess.kill()
            prozess.wait()


def _symlink_standard(link: Path, ziel: Path) -> None:
    os.symlink(str(ziel), str(link))  # braucht Administrator (belegt, Plan Fremdloesung)


def _konto() -> str:
    """`*<SID>` des Kontos, unter dem dieser Prozess laeuft (Beispiel 22, Rechte-Zeile).

    Warum SID statt Kontoname: icacls loest den Namen unter Dienst-/Maschinen-Konten nicht auf
    (Runner: `WORKGROUP\\HANS-MINI$`, Exit 1332; Merge-Warteschlange PR #4337, Lauf 49121458014);
    die SID-Form `*S-1-...` geht ueberall (SYSTEM und Administratoren stehen schon so da).
    Weg: OpenProcessToken/GetTokenInformation(TokenUser)/ConvertSidToStringSidW. Scheitert die
    Bestimmung, bricht laut ab - kein stiller Rueckfall auf den Namen.
    """
    import ctypes
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_uint)]
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    token = ctypes.c_void_p()
    TOKEN_QUERY = 0x0008  # Microsoft-Doku OpenProcessToken
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
        raise UmzugFehler("SID des aktuellen Kontos: OpenProcessToken fehlgeschlagen (Fehler %s)" % ctypes.get_last_error())
    try:
        laenge = ctypes.c_ulong()
        TokenUser = 1  # Microsoft-Doku TOKEN_INFORMATION_CLASS
        advapi32.GetTokenInformation(token, TokenUser, None, 0, ctypes.byref(laenge))
        if laenge.value == 0:
            raise UmzugFehler("SID des aktuellen Kontos: GetTokenInformation keine Groesse (Fehler %s)" % ctypes.get_last_error())
        puffer = ctypes.create_string_buffer(laenge.value)
        if not advapi32.GetTokenInformation(token, TokenUser, puffer, laenge.value, ctypes.byref(laenge)):
            raise UmzugFehler("SID des aktuellen Kontos: GetTokenInformation fehlgeschlagen (Fehler %s)" % ctypes.get_last_error())
        # TOKEN_USER beginnt mit dem PSID; der Zeiger zeigt in denselben Puffer.
        sid = ctypes.cast(puffer, ctypes.POINTER(ctypes.c_void_p)).contents.value
        text = ctypes.c_void_p()
        if not sid or not advapi32.ConvertSidToStringSidW(ctypes.c_void_p(sid), ctypes.byref(text)):
            raise UmzugFehler("SID des aktuellen Kontos: ConvertSidToStringSidW fehlgeschlagen (Fehler %s)" % ctypes.get_last_error())
        try:
            sid_text = ctypes.wstring_at(text)
        finally:
            kernel32.LocalFree(text)
        if not re.fullmatch(r"S-1-\d+(-\d+)+", sid_text):
            raise UmzugFehler("SID des aktuellen Kontos: unerwartete Form %r" % sid_text)
        return "*" + sid_text
    finally:
        kernel32.CloseHandle(token)


def _rechte_setzen_standard(pfad: Path) -> None:
    """Vererbung aus; nur Benutzer, SYSTEM, Administratoren (Plan E5, Beispiel 22). SIDs: sprachunabhaengig."""
    befehl = ["icacls", str(pfad), "/inheritance:r", "/grant:r", f"{_konto()}:(OI)(CI)F",
              "/grant:r", "*S-1-5-18:(OI)(CI)F", "/grant:r", "*S-1-5-32-544:(OI)(CI)F"]
    ergebnis = subprocess.run(befehl, capture_output=True, text=True, encoding="utf-8", errors="replace", **verborgen_kwargs())
    if ergebnis.returncode != 0:
        raise UmzugFehler(f"icacls auf {pfad} fehlgeschlagen (Exit {ergebnis.returncode}): {ergebnis.stdout.strip()} {ergebnis.stderr.strip()}")


def _rechte_lesen_standard(pfad: Path) -> str:
    return subprocess.run(["icacls", str(pfad)], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **verborgen_kwargs()).stdout


def _var_lesen_standard(name: str):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as schluessel:
        try:
            wert, art = winreg.QueryValueEx(schluessel, name)
        except FileNotFoundError:
            return None
    return wert, art


def _rundruf() -> None:
    import ctypes
    ergebnis = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, SETTINGCHANGE_MS,
                                             ctypes.byref(ergebnis))


def _var_schreiben_standard(name: str, wert: str, art: int) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as schluessel:
        winreg.SetValueEx(schluessel, name, 0, art, wert)
    _rundruf()


def _var_entfernen_standard(name: str) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as schluessel:
        try:
            winreg.DeleteValue(schluessel, name)
        except FileNotFoundError:
            pass
    _rundruf()


def _ist_verweis_standard(pfad) -> bool:
    st = os.lstat(pfad)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & REPARSE)


def _aufloesen_standard(pfad) -> str:
    return os.path.normcase(os.path.realpath(pfad))


def _zeit_standard() -> str:
    return datetime.datetime.now().strftime("%Y%m%dT%H%M%S%f")[:18]


@dataclass
class Umgebung:
    benutzer: Path
    quell_ordner: Path
    ziel_wurzel: Path
    temp_ziel: Path
    posten: Optional[list] = None
    prozesse: Callable = _prozesse_standard
    ist_admin: Callable = _ist_admin_standard
    frei: Callable = _frei_standard
    kopieren: Callable = _kopieren_standard
    symlink: Callable = _symlink_standard
    rechte_setzen: Callable = _rechte_setzen_standard
    rechte_lesen: Callable = _rechte_lesen_standard
    var_lesen: Callable = _var_lesen_standard
    var_schreiben: Callable = _var_schreiben_standard
    var_entfernen: Callable = _var_entfernen_standard
    zeit: Callable = _zeit_standard
    ist_verweis: Callable = _ist_verweis_standard
    aufloesen: Callable = _aufloesen_standard
    ausgabe: Callable = print
    hash_pruefen: bool = False
    gemeldet: list = field(default_factory=list)

    def liste(self) -> list:
        return self.posten if self.posten is not None else standard_posten(self.quell_ordner)

    def sage(self, text: str) -> None:
        self.gemeldet.append(text)
        self.ausgabe(text)


# --- Hilfen -----------------------------------------------------------------------------------

def ist_wurzel(pfad: Path, benutzer: Path) -> bool:
    ziel = os.path.normcase(os.path.normpath(str(pfad)))
    return any(ziel == os.path.normcase(os.path.normpath(str(Path(benutzer) / w))) for w in WURZELN)


def muster_treffer(name: str) -> list:
    klein = name.lower()
    return [m for m in AUSSCHLUSS_MUSTER if fnmatch.fnmatchcase(klein, m)]


def laeuft_orca(namen: list) -> list:
    treffer = []
    for n in namen:
        stamm = n.lower()[:-4] if n.lower().endswith(".exe") else n.lower()
        if stamm == "orca" or stamm.startswith("orca-"):
            treffer.append(n)
    return sorted(set(treffer))


def mb(zahl: int) -> str:
    return f"{zahl / 1048576:.2f} MB"


def dateien_des_postens(p: Posten) -> list:
    """Liste (Name, Pfad) der vorhandenen Dateien: Hauptdatei plus -wal/-shm, soweit vorhanden."""
    ergebnis = []
    for haupt in p.dateien:
        for endung in ("", "-wal", "-shm"):
            pfad = p.ordner / (haupt + endung)
            if os.path.lexists(pfad):
                ergebnis.append((haupt + endung, pfad))
    return ergebnis


def _journal_schreiben(pfad: Path, daten: dict) -> None:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pfad)


def _journale(umzug: Path) -> list:
    if not umzug.is_dir():
        return []
    return sorted(umzug.glob("journal_*.json"))


def _lesen(pfad: Path) -> dict:
    return json.loads(pfad.read_text(encoding="utf-8"))


# --- Bewertung der Posten (nur lesen) --------------------------------------------------------

@dataclass
class Bewertung:
    posten: Posten
    ausgefallen: Optional[str] = None  # Grund, sonst None
    dateien: list = field(default_factory=list)  # (name, pfad, bytes)
    bereits_fertig: bool = False

    @property
    def bytes(self) -> int:
        return sum(b for _n, _p, b in self.dateien)

    @property
    def leer(self) -> bool:
        return bool(self.dateien) and self.bytes == 0


def bewerten(env: Umgebung) -> list:
    ergebnis = []
    for p in env.liste():
        b = Bewertung(p)
        ergebnis.append(b)
        ziel_ordner = env.ziel_wurzel / p.ziel_unter
        gefunden = dateien_des_postens(p)
        for name, pfad in gefunden:
            if ist_wurzel(pfad, env.benutzer):
                b.ausgefallen = f"Wurzel ist nie ein Posten ({MASKE})"
                break
            treffer = muster_treffer(name)
            if treffer:
                b.ausgefallen = f"Anmeldedatei-Muster {', '.join(treffer)} (Name {MASKE})"
                break
        if b.ausgefallen:
            continue
        for haupt in p.dateien:
            if muster_treffer(haupt):  # auch eine fehlende Hauptdatei wird auf den Namen geprueft
                b.ausgefallen = f"Anmeldedatei-Muster {', '.join(muster_treffer(haupt))} (Name {MASKE})"
                break
        if b.ausgefallen:
            continue
        fehlend = [h for h in p.dateien if not os.path.lexists(p.ordner / h)]
        if fehlend and not gefunden:
            b.ausgefallen = "Quelle fehlt (keine der benannten Dateien vorhanden)"
            continue
        for name, pfad in gefunden:
            if env.ist_verweis(pfad):
                ziel = ziel_ordner / name
                if os.path.lexists(ziel) and env.aufloesen(pfad) == env.aufloesen(ziel):
                    b.bereits_fertig = True
                    continue
                b.ausgefallen = f"Quelle ist ein Verweis (Symlink/Junction), wird nie bewegt: {name}"
                break
            st = os.lstat(pfad)
            if st.st_nlink > 1:
                b.ausgefallen = f"Quelle hat Linkzahl {st.st_nlink} (Hardlink), Umbenennen trennte die Geschwister: {name}"
                break
            if os.path.lexists(pfad.with_name(name + "_alt")):
                b.ausgefallen = f"`{name}_alt` liegt schon da (frueherer Umzug, nicht zurueckgeraeumt); erst nach Hans' Wort aufraeumen"
                break
            b.dateien.append((name, pfad, st.st_size))
        if not b.ausgefallen and not b.dateien and not b.bereits_fertig:
            b.ausgefallen = "keine Datei zu bewegen"
    return ergebnis


# --- plan -------------------------------------------------------------------------------------

def cmd_plan(env: Umgebung) -> int:
    bew = bewerten(env)
    summe = 0
    env.sage("Trockenlauf (aendert nichts)")
    for b in bew:
        p = b.posten
        ziel_ordner = env.ziel_wurzel / p.ziel_unter
        env.sage(f"Posten {p.name}: Quelle {p.ordner} -> Ziel {ziel_ordner}, Art Datei-Symlink")
        if b.ausgefallen:
            env.sage(f"  FAELLT AUS: {b.ausgefallen}")
            continue
        if b.bereits_fertig and not b.dateien:
            env.sage("  schon umgezogen (Verweis zeigt auf das Ziel)")
            continue
        for name, _pfad, groesse in b.dateien:
            env.sage(f"  {name}: {groesse} Byte ({mb(groesse)})")
        summe += b.bytes
        if b.leer:
            env.sage("  Hinweis: leer (0 Byte)")
    frei = env.frei(env.ziel_wurzel)
    env.sage(f"Summe: {summe} Byte ({mb(summe)}); freier Platz auf dem Ziel-Laufwerk: {frei} Byte ({mb(frei)}); benoetigt mit Reserve {PLATZ_FAKTOR}: {int(summe * PLATZ_FAKTOR)} Byte")
    laufend = laeuft_orca(env.prozesse())
    env.sage("Orca laeuft: " + (", ".join(laufend) if laufend else "nein") + "; Administrator: " + ("ja" if env.ist_admin() else "nein"))
    return 0


# --- anwenden ---------------------------------------------------------------------------------

def _ist_zustand(env: Umgebung, eintrag: dict) -> dict:
    """Ist-Zustand je Datei auf der Platte: quelle | umbenannt | verlinkt | abweichung."""
    ordner = Path(eintrag["quell_ordner"])
    ergebnis = {}
    for d in eintrag["dateien"]:
        pfad = ordner / d["name"]
        alt = ordner / (d["name"] + "_alt")
        if os.path.lexists(pfad) and env.ist_verweis(pfad):
            ergebnis[d["name"]] = "verlinkt" if os.path.lexists(alt) else "abweichung"
        elif os.path.lexists(pfad):
            ergebnis[d["name"]] = "abweichung" if os.path.lexists(alt) else "quelle"
        else:
            ergebnis[d["name"]] = "umbenannt" if os.path.lexists(alt) else "abweichung"
    return ergebnis


def _abweichung_pruefen(env: Umgebung, name: str, eintrag: dict) -> None:
    ist = _ist_zustand(env, eintrag)
    erlaubt = ERLAUBT.get(eintrag["zustand"], set())
    schlecht = {n: z for n, z in ist.items() if z not in erlaubt}
    if schlecht:
        raise UmzugFehler(
            f"Abweichung zwischen Journal (Posten {name}, Zustand {eintrag['zustand']}) und Platte: "
            + ", ".join(f"{n}={z}" for n, z in schlecht.items()) + ". Keine Fortsetzung; nichts geaendert.")


def _schritt(env: Umgebung, journal_pfad: Path, journal: dict, name: str, begonnen: str, ziel: str, aktion: Callable) -> None:
    """Absicht vor Tat: `<schritt>_begonnen` vor, Zielzustand nach dem Schritt.

    Bei Fehler zurueck auf den letzten Zustand, ausser der Schritt hat schon einen Teil der Dateien
    bewegt (Mehrdatei-Schritt): dann bleibt `<schritt>_begonnen` stehen und der Wiederanlauf setzt je Datei fort.
    """
    eintrag = journal["posten"][name]
    vorher = eintrag["zustand"]
    eintrag["zustand"] = begonnen
    eintrag["historie"].append(begonnen)
    _journal_schreiben(journal_pfad, journal)
    try:
        aktion()
    except Exception as exc:
        ist = _ist_zustand(env, eintrag)
        teilweise = any(z not in ERLAUBT.get(vorher, set()) for z in ist.values())
        eintrag["zustand"] = begonnen if teilweise else vorher
        eintrag["historie"].append(f"fehler_bei_{begonnen}")
        _journal_schreiben(journal_pfad, journal)
        if isinstance(exc, UmzugFehler):
            raise UmzugFehler(f"Posten {name}, Zustand {eintrag['zustand']}: {exc}") from exc
        raise UmzugFehler(f"Posten {name}, Zustand {eintrag['zustand']}: Fehler im Schritt {begonnen}: {exc}") from exc
    eintrag["zustand"] = ziel
    eintrag["historie"].append(ziel)
    _journal_schreiben(journal_pfad, journal)


def _probe_umbenennen(pfad: Path) -> None:
    probe = pfad.with_name(pfad.name + ".probe")
    try:
        os.rename(pfad, probe)
    except OSError as exc:
        raise UmzugFehler(f"Datei {pfad.name} laesst sich nicht umbenennen (offen/gesperrt?): {exc}") from exc
    try:
        os.rename(probe, pfad)
    except OSError as exc:
        raise UmzugFehler(f"Probe-Umbenennung von {pfad.name}: Rueckweg scheiterte, Datei liegt als {probe.name}: {exc}") from exc


def _proben(journal_pfad: Path, journal: dict, pfade: list) -> None:
    """Probe-Umbenennung erst NACH dem Journal-Eintrag (`probe_begonnen`); ein Abbruch laesst eine lesbare Spur."""
    if not pfade:
        return
    journal["probe_begonnen"] = [str(p) for p in pfade]
    _journal_schreiben(journal_pfad, journal)
    try:
        for pfad in pfade:
            _probe_umbenennen(pfad)
    finally:
        if not any(p.with_name(p.name + ".probe").exists() for p in pfade):
            journal["probe_begonnen"] = []
            _journal_schreiben(journal_pfad, journal)


def _rechte_herstellen(env: Umgebung, pfad: Path) -> None:
    """Rechte bei JEDEM Lauf vor jeder Kopie herstellen und pruefen: Vererbung aus, nur Benutzer, SYSTEM, Administratoren (Beispiel 22)."""
    env.rechte_setzen(pfad)
    text = env.rechte_lesen(pfad)
    if "(I)" in text:
        raise UmzugFehler(f"Rechte von {pfad} erben noch (Vererbung nicht aus); Abbruch vor jeder Kopie")
    if len(re.findall(r":\(", text)) != 3:
        raise UmzugFehler(f"Rechte von {pfad}: nicht genau Benutzer, SYSTEM und Administratoren; Abbruch vor jeder Kopie, bitte Rechte pruefen")


def _probe_aufraeumen(env: Umgebung) -> None:
    """Wiederanlauf: eine liegengebliebene `<datei>.probe` wird zurueckbenannt (nur wenn am Original nichts Neues liegt)."""
    journale = _journale(env.ziel_wurzel / UMZUG_ORDNER)
    if not journale:
        return
    journal = _lesen(journale[-1])
    for name, e in journal["posten"].items():
        for d in e["dateien"]:
            pfad = Path(e["quell_ordner"]) / d["name"]
            probe = pfad.with_name(pfad.name + ".probe")
            if probe.exists() and not os.path.lexists(pfad):
                os.rename(probe, pfad)
                env.sage(f"Posten {name}: liegengebliebene Probe-Umbenennung zurueckgenommen: {d['name']}")
            elif probe.exists():
                raise UmzugFehler(f"Posten {name}: {probe.name} und {pfad.name} liegen beide da; keine Fortsetzung")


def _sha256(pfad: Path) -> str:
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _positivliste(env: Umgebung) -> set:
    """Die einzigen Namen, die je kopiert werden: Hauptdateien der Posten plus `-wal`/`-shm` (Plan E5: die neun Dateien)."""
    return {h + e for p in env.liste() for h in p.dateien for e in ("", "-wal", "-shm")}


def _platz_pruefen(env: Umgebung, eintrag: dict) -> None:
    """Platz auf D: vor jeder Kopie, auch im Wiederanlauf (Beispiel 23); schon vorhandene Ziel-Bytes zaehlen nicht doppelt."""
    ziel_ordner = Path(eintrag["ziel_ordner"])
    summe = 0
    for d in eintrag["dateien"]:
        z = ziel_ordner / d["name"]
        da = z.stat().st_size if z.is_file() else 0
        summe += max(0, d["bytes"] - da)
    frei = env.frei(env.ziel_wurzel)
    if frei < summe * PLATZ_FAKTOR:
        raise UmzugFehler(f"Platz reicht nicht: frei {frei} Byte, benoetigt Summe {summe} Byte mal {PLATZ_FAKTOR} = {int(summe * PLATZ_FAKTOR)} Byte")


def _kopieren(env: Umgebung, eintrag: dict, ziel_ordner: Path) -> None:
    namen = [d["name"] for d in eintrag["dateien"]]
    if not namen:  # robocopy ohne Dateifilter kopierte `*.*`, also die ganze Orca-Wurzel (Audit A)
        raise UmzugFehler("Kopie ohne Dateiliste verweigert (kein robocopy-Aufruf)")
    erlaubt = _positivliste(env)
    fremd = [n for n in namen if n not in erlaubt or muster_treffer(n)]
    if fremd:
        raise UmzugFehler(f"Positivliste verletzt: {len(fremd)} Name(n) nicht unter den benannten Dateien (Namen {MASKE}); kein robocopy-Aufruf")
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    code = env.kopieren(Path(eintrag["quell_ordner"]), ziel_ordner, namen)
    stray = [e.name for e in ziel_ordner.iterdir() if e.name not in erlaubt]
    if stray:
        raise UmzugFehler(f"Positivliste verletzt: {len(stray)} Eintrag/Eintraege im Ziel {ziel_ordner} ausserhalb der benannten Dateien (Namen {MASKE}); "
                          "nichts umbenannt, nichts verlinkt, bitte den Ordner pruefen (das Skript loescht nichts)")
    if code >= ROBOCOPY_OK_BIS:
        raise UmzugFehler(f"robocopy endete mit Exit {code} (ab {ROBOCOPY_OK_BIS} ist Fehler); Kopie auf D: bleibt liegen")


def _pruefen_kopie(env: Umgebung, eintrag: dict, ziel_ordner: Path) -> None:
    ordner = Path(eintrag["quell_ordner"])
    fehler = []
    ziel_summe = 0
    ziel_zahl = 0
    for d in eintrag["dateien"]:
        z = ziel_ordner / d["name"]
        if not z.is_file():
            fehler.append(f"{d['name']}: fehlt im Ziel")
            continue
        groesse = z.stat().st_size
        ziel_zahl += 1
        ziel_summe += groesse
        if groesse != d["bytes"]:
            fehler.append(f"{d['name']}: geplant {d['bytes']} Byte, im Ziel {groesse} Byte")
        q = ordner / d["name"]
        if q.exists() and (q.stat().st_size != d["bytes"] or q.stat().st_mtime_ns != d.get("mtime_ns", q.stat().st_mtime_ns)):
            fehler.append(f"{d['name']}: Quelle hat sich seit der Planung geaendert (Groesse oder Schreibzeit)")
        if env.hash_pruefen and q.exists() and z.is_file() and _sha256(q) != _sha256(z):
            fehler.append(f"{d['name']}: Pruefsumme weicht ab")
    if ziel_zahl != eintrag["dateizahl"]:
        fehler.append(f"Dateizahl: geplant {eintrag['dateizahl']}, im Ziel {ziel_zahl}")
    if ziel_summe != eintrag["bytes"]:
        fehler.append(f"Bytes gesamt: geplant {eintrag['bytes']}, im Ziel {ziel_summe}")
    if fehler:
        raise UmzugFehler("Pruefung der Kopie abgewichen: " + "; ".join(fehler) + ". Nichts umbenannt, kein Verweis; Kopie auf D: bleibt")


def _neue_begleiter(env: Umgebung, name: str, eintrag: dict) -> list:
    """Positivliste gegen die Platte: echte Dateien (Hauptdatei, -wal, -shm) am alten Ort, die nicht in der Journal-Dateiliste stehen."""
    posten = next((p for p in env.liste() if p.name == name), None)
    if posten is None:
        return []
    bekannt = {d["name"] for d in eintrag["dateien"]}
    gefunden = []
    for haupt in posten.dateien:
        for endung in ("", "-wal", "-shm"):
            n = haupt + endung
            pf = Path(eintrag["quell_ordner"]) / n
            if n not in bekannt and os.path.lexists(pf) and not env.ist_verweis(pf) and not os.path.lexists(pf.with_name(n + "_alt")):
                gefunden.append((n, pf))
    return gefunden


def _nachplanen(eintrag: dict) -> bool:
    """Wiederanlauf: hat sich eine Quelle seit der Planung geaendert, wird neu geplant (Groesse, Schreibzeit); True = neu kopieren."""
    geaendert = False
    for d in eintrag["dateien"]:
        q = Path(eintrag["quell_ordner"]) / d["name"]
        if not q.exists():
            continue
        st = q.stat()
        if st.st_size != d["bytes"] or st.st_mtime_ns != d.get("mtime_ns", st.st_mtime_ns):
            d["bytes"], d["mtime_ns"] = st.st_size, st.st_mtime_ns
            geaendert = True
    if geaendert:
        eintrag["bytes"] = sum(d["bytes"] for d in eintrag["dateien"])
        eintrag["leer"] = eintrag["bytes"] == 0
    return geaendert


def _umbenennen(eintrag: dict) -> None:
    ordner = Path(eintrag["quell_ordner"])
    for d in eintrag["dateien"]:
        quelle = ordner / d["name"]
        alt = ordner / (d["name"] + "_alt")
        if os.path.lexists(alt) and not os.path.lexists(quelle):
            continue  # bereits umbenannt (Wiederanlauf)
        if os.path.lexists(alt):
            raise UmzugFehler(f"{alt.name} existiert schon neben {quelle.name}")
        os.rename(quelle, alt)


def _verlinken(env: Umgebung, eintrag: dict, ziel_ordner: Path) -> None:
    ordner = Path(eintrag["quell_ordner"])
    for d in eintrag["dateien"]:
        link = ordner / d["name"]
        ziel = ziel_ordner / d["name"]
        if os.path.lexists(link):
            if env.ist_verweis(link) and env.aufloesen(link) == env.aufloesen(ziel):
                continue
            raise UmzugFehler(f"am alten Pfad {link.name} liegt schon etwas anderes")
        env.symlink(link, ziel)
        if env.aufloesen(link) != env.aufloesen(ziel):
            raise UmzugFehler(f"Kontrolle realpath: {link.name} zeigt nicht auf das Ziel")


def _neues_journal(env: Umgebung, bew: list) -> tuple:
    zeit = env.zeit()
    pfad = env.ziel_wurzel / UMZUG_ORDNER / f"journal_{zeit}.json"
    daten = {"version": 1, "zeit": zeit, "ziel_wurzel": str(env.ziel_wurzel), "posten": {}}
    for b in bew:
        if not b.ausgefallen and not b.dateien:
            continue  # schon umgezogener Posten (Verweise) wird nie neu journalisiert (Audit A)
        p = b.posten
        eintrag = {
            "quell_ordner": str(p.ordner), "ziel_ordner": str(env.ziel_wurzel / p.ziel_unter), "art": "datei-symlink",
            "dateien": [{"name": n, "bytes": gr, "mtime_ns": os.lstat(pf).st_mtime_ns} for n, pf, gr in b.dateien],
            "dateizahl": len(b.dateien), "bytes": b.bytes, "leer": b.leer,
            "zustand": "ausgefallen" if b.ausgefallen else "geplant",
            "historie": ["ausgefallen" if b.ausgefallen else "geplant"],
        }
        if b.ausgefallen:
            eintrag["grund"] = b.ausgefallen
        daten["posten"][p.name] = eintrag
    return pfad, daten


def _protokoll_schreiben(env: Umgebung, journal: dict) -> Path:
    pfad = env.ziel_wurzel / UMZUG_ORDNER / f"protokoll_{journal['zeit']}.json"
    zeilen = []
    for name, e in journal["posten"].items():
        zeilen.append({"posten": name, "quelle": e["quell_ordner"], "ziel": e["ziel_ordner"], "art": e["art"],
                       "dateizahl": e["dateizahl"], "bytes": e["bytes"], "zustand": e["zustand"], "grund": e.get("grund", "")})
    _journal_schreiben(pfad, {"zeit": journal["zeit"], "posten": zeilen})
    return pfad


def _unfertiges_journal(env: Umgebung):
    journale = _journale(env.ziel_wurzel / UMZUG_ORDNER)
    if not journale:
        return None
    pfad = journale[-1]
    daten = _lesen(pfad)
    offen = [n for n, e in daten["posten"].items() if e["zustand"] not in ("fertig", "ausgefallen", "zurueckgenommen")]
    return (pfad, daten) if offen else None


def cmd_anwenden(env: Umgebung, ja_echt: bool) -> int:
    if not ja_echt:
        env.sage("Ohne --ja-echt wird nichts geaendert; zeige den Trockenlauf.")
        return cmd_plan(env)
    # 0 Vorpruefung gesamt (nichts geaendert, bevor alle Pruefungen durch sind)
    if not env.ist_admin():
        raise UmzugFehler("Administratorrecht fehlt (Datei-Symlinks brauchen es); Abbruch vor jeder Aenderung")
    laufend = laeuft_orca(env.prozesse())
    if laufend:
        raise UmzugFehler("Prozess laeuft noch: " + ", ".join(laufend) + "; bitte Orca beenden. Nichts kopiert, umbenannt oder verlinkt")
    _probe_aufraeumen(env)
    fortsetzen = _unfertiges_journal(env)
    if fortsetzen:
        journal_pfad, journal = fortsetzen
        env.sage(f"Unfertiges Journal gefunden, setze fort: {journal_pfad}")
        _rechte_herstellen(env, env.ziel_wurzel)
        bew = None
    else:
        bew = bewerten(env)
        for b in bew:
            if b.ausgefallen:
                env.sage(f"Posten {b.posten.name} faellt aus: {b.ausgefallen}")
        aktiv = [b for b in bew if not b.ausgefallen and b.dateien]
        if not aktiv:
            env.sage("Nichts zu bewegen.")
            return 0
        summe = sum(b.bytes for b in aktiv)
        frei = env.frei(env.ziel_wurzel)
        if frei < summe * PLATZ_FAKTOR:
            raise UmzugFehler(f"Platz reicht nicht: frei {frei} Byte, benoetigt Summe {summe} Byte mal {PLATZ_FAKTOR} = {int(summe * PLATZ_FAKTOR)} Byte")
        env.ziel_wurzel.mkdir(parents=True, exist_ok=True)
        _rechte_herstellen(env, env.ziel_wurzel)
        journal_pfad, journal = _neues_journal(env, bew)
        _journal_schreiben(journal_pfad, journal)
        _proben(journal_pfad, journal, [pfad for b in aktiv for _n, pfad, _g in b.dateien])
    # Posten abarbeiten
    ergebnis = 0
    try:
        for name, eintrag in journal["posten"].items():
            if eintrag["zustand"] in ("fertig", "ausgefallen", "zurueckgenommen"):
                continue
            _posten_abarbeiten(env, journal_pfad, journal, name)
    except UmzugFehler as fehler:
        _protokoll_schreiben(env, journal)
        raise fehler
    protokoll = _protokoll_schreiben(env, journal)
    env.sage(f"Fertig. Journal {journal_pfad}; Protokoll {protokoll}. `_alt`-Dateien bleiben bis Hans' Wort (Loeschungs-Tor).")
    return ergebnis


def _posten_abarbeiten(env: Umgebung, journal_pfad: Path, journal: dict, name: str) -> None:
    eintrag = journal["posten"][name]
    ziel_ordner = Path(eintrag["ziel_ordner"])
    env.sage(f"Posten {name}: Zustand {eintrag['zustand']}")
    laufend = laeuft_orca(env.prozesse())
    if laufend:
        raise UmzugFehler("Prozess laeuft: " + ", ".join(laufend) + f" (Posten {name})")
    if not eintrag["dateien"]:
        raise UmzugFehler(f"Posten {name}: keine Dateiliste im Journal; nichts kopiert")
    _abweichung_pruefen(env, name, eintrag)
    zustand = eintrag["zustand"]
    reihe = {z: i for i, z in enumerate(ZUSTAENDE)}
    if zustand.endswith("_begonnen"):
        stufe = reihe[zustand[:-len("_begonnen")]] - 1  # begonnene Stufe gilt als nicht fertig
    else:
        stufe = reihe[zustand]
    ordner = Path(eintrag["quell_ordner"])
    alle_quelle = all(z == "quelle" for z in _ist_zustand(env, eintrag).values())
    neue = _neue_begleiter(env, name, eintrag)
    if neue and not alle_quelle:
        raise UmzugFehler(f"Posten {name}: nach dem Umbenennen entstand am alten Ort eine neue Begleitdatei ({', '.join(n for n, _p in neue)}); "
                          "keine Fortsetzung, bitte `zurueck --ja-echt` und neu anwenden")
    if neue and stufe >= reihe["kopiert"]:
        for n, pf in neue:  # Positivliste gegen die Platte neu erhoben: neue Begleitdatei kommt in die Dateiliste
            st = os.lstat(pf)
            eintrag["dateien"].append({"name": n, "bytes": st.st_size, "mtime_ns": st.st_mtime_ns})
        eintrag["dateizahl"] = len(eintrag["dateien"])
        eintrag["bytes"] = sum(d["bytes"] for d in eintrag["dateien"])
        eintrag["leer"] = eintrag["bytes"] == 0
        env.sage(f"Posten {name}: neue Begleitdatei seit dem Abbruch ({', '.join(n for n, _p in neue)}); wird mitkopiert, geprueft und verlinkt")
        _journal_schreiben(journal_pfad, journal)
        stufe = -1
    elif neue:
        for n, pf in neue:
            st = os.lstat(pf)
            eintrag["dateien"].append({"name": n, "bytes": st.st_size, "mtime_ns": st.st_mtime_ns})
        eintrag["dateizahl"] = len(eintrag["dateien"])
        eintrag["bytes"] = sum(d["bytes"] for d in eintrag["dateien"])
    if alle_quelle and stufe >= reihe["kopiert"]:
        # Wiederanlauf: Kopie vor dem Umbenennen immer erneut gegen die Quelle pruefen (Groesse, Schreibzeit, mit --hash Pruefsumme)
        if _nachplanen(eintrag):
            env.sage(f"Posten {name}: Quelle hat sich seit der Planung geaendert, neu geplant und neu kopiert")
            _journal_schreiben(journal_pfad, journal)
            stufe = -1
        else:
            try:
                _pruefen_kopie(env, eintrag, ziel_ordner)
            except UmzugFehler as fehler:
                env.sage(f"Posten {name}: Kopie weicht von der Quelle ab, kopiere neu ({fehler})")
                stufe = -1
    if stufe < reihe["kopiert"]:
        _platz_pruefen(env, eintrag)
        _proben(journal_pfad, journal, [ordner / d["name"] for d in eintrag["dateien"] if (ordner / d["name"]).exists() and not env.ist_verweis(ordner / d["name"])])
        _schritt(env, journal_pfad, journal, name, "kopiert_begonnen", "kopiert", lambda: _kopieren(env, eintrag, ziel_ordner))
        stufe = reihe["kopiert"]
    if stufe < reihe["geprueft"]:
        _schritt(env, journal_pfad, journal, name, "geprueft_begonnen", "geprueft", lambda: _pruefen_kopie(env, eintrag, ziel_ordner))
        stufe = reihe["geprueft"]
    if stufe < reihe["umbenannt"]:
        _schritt(env, journal_pfad, journal, name, "umbenannt_begonnen", "umbenannt", lambda: _umbenennen(eintrag))
        stufe = reihe["umbenannt"]
    if stufe < reihe["verlinkt"]:
        _schritt(env, journal_pfad, journal, name, "verlinkt_begonnen", "verlinkt", lambda: _verlinken(env, eintrag, ziel_ordner))
        stufe = reihe["verlinkt"]
    if stufe < reihe["fertig"]:
        eintrag["zustand"] = "fertig"
        eintrag["historie"].append("fertig")
        _journal_schreiben(journal_pfad, journal)


# --- pruefen ----------------------------------------------------------------------------------

def cmd_pruefen(env: Umgebung) -> int:
    schlecht_gesamt = 0
    for p in env.liste():
        schlecht = 0
        journal = None
        for pfad in reversed(_journale(env.ziel_wurzel / UMZUG_ORDNER)):
            daten = _lesen(pfad)
            e = daten["posten"].get(p.name)
            if e and e["zustand"] not in ("ausgefallen",):
                journal = e
                break
        if journal is None:
            env.sage(f"Posten {p.name}: NICHT umgezogen (kein Journal-Eintrag)")
            schlecht_gesamt += 1
            continue
        if journal["zustand"] != "fertig":
            env.sage(f"Posten {p.name}: Zustand {journal['zustand']} (nicht fertig)")
            schlecht_gesamt += 1
            continue
        ordner = Path(journal["quell_ordner"])
        ziel_ordner = Path(journal["ziel_ordner"])
        for d in journal["dateien"]:
            link = ordner / d["name"]
            ziel = ziel_ordner / d["name"]
            if not (os.path.lexists(link) and env.ist_verweis(link) and ziel.exists()
                    and env.aufloesen(link) == env.aufloesen(ziel)):
                env.sage(f"Posten {p.name}: {d['name']} ist kein Verweis auf das Ziel oder das Ziel fehlt")
                schlecht += 1
        for haupt in p.dateien:
            for endung in ("-wal", "-shm"):
                x = ordner / (haupt + endung)
                if os.path.lexists(x) and not env.ist_verweis(x):
                    env.sage(f"FEHLER Posten {p.name}: {haupt + endung} liegt als echte Datei auf C: neben der verlinkten Datenbank "
                             "(von SQLite neu angelegt oder uebrig; Risiko der Handprobe 29)")
                    schlecht += 1
        if not schlecht:
            env.sage(f"Posten {p.name}: in Ordnung")
        schlecht_gesamt += schlecht
    return 1 if schlecht_gesamt else 0


# --- zurueck ----------------------------------------------------------------------------------

def _letzter_eintrag(env: Umgebung, name: str):
    for pfad in reversed(_journale(env.ziel_wurzel / UMZUG_ORDNER)):
        e = _lesen(pfad)["posten"].get(name)
        if e and e["zustand"] not in ("ausgefallen", "zurueckgenommen"):
            return e
    return None


def _zurueck_vorschau(env: Umgebung, nur: Optional[str]) -> int:
    """Vorschau ohne --ja-echt: je Posten Quelle, Ziel, Dateizahl und was `zurueck --ja-echt` taete; aendert nichts."""
    env.sage("Vorschau Rueckweg (aendert nichts; mit --ja-echt ausfuehren, Orca beendet)")
    namen = [p.name for p in env.liste() if nur is None or p.name == nur]
    if nur is not None and not namen:
        raise UmzugFehler(f"Posten {nur} unbekannt")
    for name in namen:
        e = _letzter_eintrag(env, name)
        if e is None:
            env.sage(f"Posten {name}: nichts zurueckzunehmen")
            continue
        env.sage(f"Posten {name}: Zustand {e['zustand']}, Quelle {e['quell_ordner']}, Ziel {e['ziel_ordner']}, {len(e['dateien'])} Datei(en)")
        ist = _ist_zustand(env, e)
        for d in e["dateien"]:
            tat = {"verlinkt": "Verweis entfernen, Datei von D: zurueckkopieren",
                   "umbenannt": "`_alt` zurueckbenennen (ohne Kopieren)",
                   "quelle": "nichts (Original liegt am alten Ort)"}.get(ist[d["name"]], "Sonderfall, wird gemeldet")
            env.sage(f"  {d['name']}: {tat}")
    return 0


def _rueck_neu_kopieren(env: Umgebung, journal_pfad: Path, journal: dict, rk: dict, name: str, d: dict,
                       ziel: Path, rueck: Path, alter_pfad: Path, text_ok: str) -> bool:
    """D:-Datei nach `<datei>.rueck` kopieren, pruefen, einsetzen. Eine unvollstaendige `.rueck` wird vorher beiseitegelegt (nie geloescht)."""
    if os.path.lexists(rueck):
        beiseite = rueck.with_name(f"{d['name']}.rueck_unvollstaendig_{env.zeit()}")
        os.rename(rueck, beiseite)
        env.sage(f"Posten {name}: {d['name']}: unvollstaendige `.rueck` beiseitegelegt als {beiseite.name}")
    rk[d["name"]] = "rueck_begonnen"
    _journal_schreiben(journal_pfad, journal)
    shutil.copy2(ziel, rueck)
    if rueck.stat().st_size != ziel.stat().st_size:
        env.sage(f"Posten {name}: {d['name']}: Pruefung der Rueck-Kopie abgewichen, nichts zurueckgeholt; erneutes `zurueck` kopiert neu")
        return False
    rk[d["name"]] = "umbenennen_begonnen"  # Absicht vor Tat
    _journal_schreiben(journal_pfad, journal)
    os.rename(rueck, alter_pfad)
    rk[d["name"]] = "fertig"
    _journal_schreiben(journal_pfad, journal)
    env.sage(text_ok)
    return True


def cmd_zurueck(env: Umgebung, ja_echt: bool, nur: Optional[str]) -> int:
    if not ja_echt:
        return _zurueck_vorschau(env, nur)
    laufend = laeuft_orca(env.prozesse())
    if laufend:
        raise UmzugFehler("Prozess laeuft: " + ", ".join(laufend) + "; bitte Orca beenden. Nichts geaendert")
    _probe_aufraeumen(env)
    namen = [p.name for p in env.liste() if nur is None or p.name == nur]
    if nur is not None and not namen:
        raise UmzugFehler(f"Posten {nur} unbekannt")
    fehler_gesamt = 0
    for name in reversed(namen):
        fehler = 0
        gefunden = None
        for pfad in reversed(_journale(env.ziel_wurzel / UMZUG_ORDNER)):
            daten = _lesen(pfad)
            e = daten["posten"].get(name)
            if e and e["zustand"] not in ("ausgefallen", "zurueckgenommen"):
                gefunden = (pfad, daten)
                break
        if gefunden is None:
            env.sage(f"Posten {name}: nichts zurueckzunehmen")
            continue
        journal_pfad, journal = gefunden
        eintrag = journal["posten"][name]
        ordner = Path(eintrag["quell_ordner"])
        ziel_ordner = Path(eintrag["ziel_ordner"])
        rk = eintrag.setdefault("rueck", {})
        if any(z != "quelle" for z in _ist_zustand(env, eintrag).values()):
            # Bestand auf D: neu erheben: eine spaeter dort entstandene -wal/-shm muss mit zurueck (sonst Datenverlust)
            posten = next((p for p in env.liste() if p.name == name), None)
            bekannt = {d["name"] for d in eintrag["dateien"]}
            for haupt in (posten.dateien if posten else ()):
                for endung in ("", "-wal", "-shm"):
                    n = haupt + endung
                    z = ziel_ordner / n
                    if n in bekannt or not z.is_file():
                        continue
                    if os.path.lexists(ordner / n) or os.path.lexists(ordner / (n + "_alt")):
                        env.sage(f"Sonderfall Posten {name}: {n} liegt neu auf D: und am alten Ort liegt schon etwas; nichts zurueckgeholt, Posten bleibt offen")
                        fehler += 1
                        continue
                    eintrag["dateien"].append({"name": n, "bytes": z.stat().st_size, "nur_ziel": True})
                    env.sage(f"Posten {name}: {n} entstand nach dem Umzug auf D:; wird mit zurueckgeholt")
            eintrag["dateizahl"] = len(eintrag["dateien"])
            _journal_schreiben(journal_pfad, journal)
        for d in eintrag["dateien"]:
            alt = ordner / (d["name"] + "_alt")
            alter_pfad = ordner / d["name"]
            rueck = ordner / (d["name"] + ".rueck")
            ziel = ziel_ordner / d["name"]
            try:
                if rk.get(d["name"]) == "entfallen":
                    env.sage(f"Posten {name}: {d['name']}: entfallen (auf D: nicht mehr vorhanden), uebersprungen")
                elif (rk.get(d["name"]) == "umbenennen_begonnen" and os.path.lexists(alter_pfad) and not env.ist_verweis(alter_pfad)
                      and not os.path.lexists(rueck)):
                    # Absturz zwischen Rueckbenennung und Journal-Zeile: Original liegt da, `.rueck` ist weg
                    if ziel.is_file() and alter_pfad.stat().st_size != ziel.stat().st_size:
                        env.sage(f"Sonderfall Posten {name}: {d['name']}: Original weicht von der D:-Seite ab; Posten bleibt offen")
                        fehler += 1
                        continue
                    rk[d["name"]] = "fertig"
                    _journal_schreiben(journal_pfad, journal)
                    env.sage(f"Posten {name}: {d['name']}: Rueckbenennung war schon erfolgt, als fertig vermerkt")
                elif rk.get(d["name"]) == "fertig" and os.path.lexists(alter_pfad) and not env.ist_verweis(alter_pfad):
                    env.sage(f"Posten {name}: {d['name']}: schon zurueckgeholt (Journal), uebersprungen")
                elif (d["name"].endswith(("-wal", "-shm")) and not d.get("nur_ziel") and not ziel.is_file()
                      and (env.ist_verweis(alter_pfad) if os.path.lexists(alter_pfad) else not os.path.lexists(rueck))):
                    # Begleitdatei auf D: weg (normaler SQLite-Lebenszyklus): nichts zurueckzuholen, Verweis weg, `_alt` bleibt (keine alte WAL neben neue Hauptdatei)
                    if os.path.lexists(alter_pfad):
                        os.unlink(alter_pfad)  # nur der Verweis
                    rk[d["name"]] = "entfallen"
                    _journal_schreiben(journal_pfad, journal)
                    env.sage(f"Posten {name}: {d['name']}: auf D: nicht mehr vorhanden; Verweis entfernt, `_alt` bleibt unberuehrt")
                elif (d.get("nur_ziel") and not os.path.lexists(alter_pfad) and ziel.is_file()
                      and (not os.path.lexists(rueck)
                           or (rueck.stat().st_size != ziel.stat().st_size and rk.get(d["name"]) != "umbenennen_begonnen"))):
                    if not _rueck_neu_kopieren(env, journal_pfad, journal, rk, name, d, ziel, rueck, alter_pfad,
                                               f"Posten {name}: {d['name']}: neue Datei von D: zurueckgeholt"):
                        fehler += 1
                        continue
                elif not os.path.lexists(alter_pfad) and os.path.lexists(rueck):
                    # Abbruch nach dem Entfernen des Verweises: die .rueck-Kopie (neue Daten) hat Vorrang vor `_alt`
                    if ziel.is_file() and rueck.stat().st_size != ziel.stat().st_size:
                        if rk.get(d["name"]) == "umbenennen_begonnen":
                            env.sage(f"Sonderfall Posten {name}: {d['name']}: .rueck weicht von der D:-Seite ab; nichts umbenannt")
                            fehler += 1
                            continue
                        if not _rueck_neu_kopieren(env, journal_pfad, journal, rk, name, d, ziel, rueck, alter_pfad,
                                                   f"Posten {name}: {d['name']}: unvollstaendige `.rueck` ersetzt, Daten der D:-Seite zurueck"):
                            fehler += 1
                            continue
                        continue
                    rk[d["name"]] = "umbenennen_begonnen"  # Absicht vor Tat
                    _journal_schreiben(journal_pfad, journal)
                    os.rename(rueck, alter_pfad)
                    rk[d["name"]] = "fertig"
                    _journal_schreiben(journal_pfad, journal)
                    env.sage(f"Posten {name}: {d['name']}: .rueck aus unterbrochenem Rueckweg eingesetzt (Daten der D:-Seite)")
                elif os.path.lexists(alter_pfad) and env.ist_verweis(alter_pfad):
                    if not ziel.is_file():
                        env.sage(f"Posten {name}: {d['name']}: D:-Seite fehlt, Verweis bleibt (Sonderfall)")
                        fehler += 1
                        continue
                    rk[d["name"]] = "rueck_begonnen"  # Absicht vor Tat
                    _journal_schreiben(journal_pfad, journal)
                    shutil.copy2(ziel, rueck)
                    if rueck.stat().st_size != ziel.stat().st_size:
                        rueck.unlink()
                        env.sage(f"Posten {name}: {d['name']}: Pruefung der Rueck-Kopie abgewichen, Verweis bleibt")
                        fehler += 1
                        continue
                    rk[d["name"]] = "entfernen_begonnen"
                    _journal_schreiben(journal_pfad, journal)
                    os.unlink(alter_pfad)  # entfernt nur den Verweis
                    rk[d["name"]] = "umbenennen_begonnen"  # Absicht vor Tat
                    _journal_schreiben(journal_pfad, journal)
                    os.rename(rueck, alter_pfad)
                    rk[d["name"]] = "fertig"
                    _journal_schreiben(journal_pfad, journal)
                    env.sage(f"Posten {name}: {d['name']}: echte Datei mit Inhalt der D:-Seite zurueck, Verweis entfernt")
                elif not os.path.lexists(alter_pfad) and os.path.lexists(alt):
                    rk[d["name"]] = "rueck_begonnen"
                    _journal_schreiben(journal_pfad, journal)
                    os.rename(alt, alter_pfad)
                    rk[d["name"]] = "fertig"
                    _journal_schreiben(journal_pfad, journal)
                    env.sage(f"Posten {name}: {d['name']}: `_alt` zurueckbenannt (ohne Kopieren)")
                elif os.path.lexists(alter_pfad) and os.path.lexists(alt):
                    env.sage(f"Sonderfall Posten {name}: {d['name']}: am alten Pfad liegt neu etwas neben `_alt`; nichts zurueckbenannt, nichts ueberschrieben")
                    fehler += 1
                else:
                    env.sage(f"Posten {name}: {d['name']}: schon in Ordnung (echte Datei am alten Pfad)")
            except OSError as exc:
                raise UmzugFehler(f"Rueckweg Posten {name}, Datei {d['name']}, Stand {rk.get(d['name'])}: {exc}; erneutes `zurueck` setzt fort") from exc
        if not fehler:
            eintrag["zustand"] = "zurueckgenommen"
            eintrag["historie"].append("zurueckgenommen")
            _journal_schreiben(journal_pfad, journal)
        fehler_gesamt += fehler
    return 1 if fehler_gesamt else 0


# --- E5b TEMP/TMP -----------------------------------------------------------------------------

STANDARD_TEMP_ALT = r"%USERPROFILE%\AppData\Local\Temp"
REG_EXPAND_SZ = 2


def _temp_journal(env: Umgebung) -> Path:
    return env.ziel_wurzel / UMZUG_ORDNER / "temp_vorwerte.json"


def cmd_temp_plan(env: Umgebung) -> int:
    env.sage("Trockenlauf Temp (aendert nichts)")
    for var in ("TEMP", "TMP"):
        alt = env.var_lesen(var)
        env.sage(f"  {var}: jetzt {alt[0] if alt else '(nicht gesetzt)'} -> neu {env.temp_ziel}")
    env.sage(f"  Ordner {env.temp_ziel}: " + ("vorhanden (Rechte werden geprueft, nicht ueberschrieben)" if env.temp_ziel.exists() else "wird angelegt (Rechte wie D:\\KS-Daten)"))
    env.sage("  Wirkung erst nach Neuanmeldung und Orca-Neustart; der alte Temp-Ordner bleibt.")
    return 0


def cmd_temp_setzen(env: Umgebung, ja_echt: bool) -> int:
    if not ja_echt:
        env.sage("Ohne --ja-echt wird nichts geaendert; zeige den Trockenlauf.")
        return cmd_temp_plan(env)
    vorwerte = {}
    for var in ("TEMP", "TMP"):
        alt = env.var_lesen(var)
        vorwerte[var] = {"gesetzt": alt is not None, "wert": alt[0] if alt else None, "art": alt[1] if alt else None}
    pfad = _temp_journal(env)
    if pfad.exists():
        # Ein zweiter Lauf darf die ersten Vorwerte nicht ueberschreiben (Rueckweg bliebe sonst D:\Temp).
        vorwerte = _lesen(pfad)["vorwerte"]
    else:
        # Journal vor der Tat
        env.ziel_wurzel.mkdir(parents=True, exist_ok=True)
        _rechte_herstellen(env, env.ziel_wurzel)
        _journal_schreiben(pfad, {"version": 1, "zeit": env.zeit(), "temp_ziel": str(env.temp_ziel), "vorwerte": vorwerte})
    if env.temp_ziel.exists():
        text = env.rechte_lesen(env.temp_ziel)
        env.sage(f"Rechte von {env.temp_ziel} (nur geprueft, nicht geaendert):\n{text.strip()}")
        if "(I)" in text:
            env.sage("  Hinweis: der Ordner erbt Rechte (Vererbung an); bei Bedarf von Hand anpassen, Verlaeufe enthalten Klartext.")
    else:
        env.temp_ziel.mkdir(parents=True, exist_ok=True)
        env.rechte_setzen(env.temp_ziel)
    for var in ("TEMP", "TMP"):
        env.var_schreiben(var, str(env.temp_ziel), REG_EXPAND_SZ)
        env.sage(f"{var} = {env.temp_ziel} gesetzt (wirksam nach Neuanmeldung)")
    return 0


def cmd_temp_zurueck(env: Umgebung, ja_echt: bool) -> int:
    pfad = _temp_journal(env)
    if not ja_echt:
        env.sage("Vorschau Temp-Rueckweg (aendert nichts; mit --ja-echt ausfuehren)")
        vorwerte = _lesen(pfad)["vorwerte"] if pfad.exists() else {v: {"gesetzt": True, "wert": STANDARD_TEMP_ALT} for v in ("TEMP", "TMP")}
        if not pfad.exists():
            env.sage("  Kein Vorwert-Journal; es gaelte der Windows-Standard " + STANDARD_TEMP_ALT)
        for var, v in vorwerte.items():
            jetzt = env.var_lesen(var)
            ziel = v["wert"] if v["gesetzt"] else "(entfernen, vorher nicht gesetzt)"
            env.sage(f"  {var}: jetzt {jetzt[0] if jetzt else '(nicht gesetzt)'} -> {ziel}")
        return 0
    if pfad.exists():
        vorwerte = _lesen(pfad)["vorwerte"]
    else:
        vorwerte = {v: {"gesetzt": True, "wert": STANDARD_TEMP_ALT, "art": REG_EXPAND_SZ} for v in ("TEMP", "TMP")}
        env.sage("Kein Vorwert-Journal gefunden; setze den Windows-Standard " + STANDARD_TEMP_ALT)
    for var, v in vorwerte.items():
        if v["gesetzt"]:
            env.var_schreiben(var, v["wert"], v["art"] if v["art"] is not None else REG_EXPAND_SZ)
            env.sage(f"{var} zurueck auf {v['wert']}")
        else:
            env.var_entfernen(var)
            env.sage(f"{var} war vorher nicht gesetzt; Variable entfernt")
    return 0


# --- Kommandozeile ----------------------------------------------------------------------------

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Orca-Datenbanken nach D: und Temp-Ort (GL-19, E5/E5b)")
    p.add_argument("befehl", choices=["plan", "anwenden", "pruefen", "zurueck", "temp-plan", "temp-setzen", "temp-zurueck"])
    p.add_argument("--ja-echt", action="store_true", help="wirklich aendern (ohne: Trockenlauf)")
    p.add_argument("--posten", help="nur dieser Posten (zurueck)")
    p.add_argument("--hash", action="store_true", help="zusaetzlich SHA256 vergleichen (Dauer ungemessen)")
    p.add_argument("--benutzer", default=os.environ.get("USERPROFILE", ""), help="Benutzerordner")
    p.add_argument("--quell-ordner", help="Orca-Ordner (Standard: <Benutzer>\\AppData\\Roaming\\orca)")
    p.add_argument("--ziel-wurzel", default=STANDARD_ZIEL)
    p.add_argument("--temp-ziel", default=STANDARD_TEMP)
    return p


def main(argv=None, env: Optional[Umgebung] = None) -> int:
    args = _parser().parse_args(argv)
    if env is None:
        benutzer = Path(args.benutzer)
        quell = Path(args.quell_ordner) if args.quell_ordner else benutzer / "AppData" / "Roaming" / "orca"
        env = Umgebung(benutzer=benutzer, quell_ordner=quell, ziel_wurzel=Path(args.ziel_wurzel),
                       temp_ziel=Path(args.temp_ziel), hash_pruefen=args.hash)
    try:
        if args.befehl == "plan":
            return cmd_plan(env)
        if args.befehl == "anwenden":
            return cmd_anwenden(env, args.ja_echt)
        if args.befehl == "pruefen":
            return cmd_pruefen(env)
        if args.befehl == "zurueck":
            return cmd_zurueck(env, args.ja_echt, args.posten)
        if args.befehl == "temp-plan":
            return cmd_temp_plan(env)
        if args.befehl == "temp-setzen":
            return cmd_temp_setzen(env, args.ja_echt)
        return cmd_temp_zurueck(env, args.ja_echt)
    except (UmzugFehler, OSError) as fehler:
        env.sage(f"ABBRUCH: {fehler}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
