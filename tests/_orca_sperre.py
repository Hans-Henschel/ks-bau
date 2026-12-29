"""Orca-Sperre der Tests (#5982), nur Standardbibliothek im Prozess-Waechter.

Faengt: Popen/run im Test-Prozess (auch verschluckte Ausnahmen), Python-Kinder
mit geerbter Umgebung, PATH/which und LOCALAPPDATA-Rueckfall im Test-Prozess.
Faengt nicht: Kinder mit vollstaendig ersetzter Umgebung oder absolutem
Orca-Pfad; native Starts ausserhalb subprocess, Shell-Kommandoketten. Keine
Sandbox gegen absichtliche Umgehung. Eigene Attrappen bleiben erlaubt.
Kinder, die das Sitzungsende ueberleben, werden nicht nachtraeglich ausgewertet.
Der -I -S-Ersatz protokolliert erst nach dem Interpreterstart: wird er davor
(z.B. nach STARTER_ABFRAGE_ZEIT=1,3 s) beendet, bleibt der Versuch unsichtbar.
Messungen unter Last sind eine Stichprobe, keine garantierte Startzeit.
Einrichtung/Launcher/Journal einmal pro Worker, kein Prozess/Dateibau je Test.
Windows: echter EXE-Sperr-Ersatz, nicht nur CMD (CreateProcess sucht keine CMD).
Dafuer wird der eigenstaendige distlib-Launcher benutzt, ersatzweise die mit
pip ausgelieferte Kopie. Fehlen beide, ist bereits die Einrichtung laut rot,
niemals ein ungeschuetzter Testlauf.
"""
import inspect
import io
import json
import ntpath
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

_WHICH = shutil.which
_SIGNATURE = inspect.signature(subprocess.Popen.__init__)
_NAMEN = {"orca", "orca.exe", "orca.cmd"}
_ECHTE_ENV = "KS_TEST_ORCA_ECHTE_PFADE"


def norm(pfad):
    return os.path.normcase(str(Path(pfad).resolve()))


def echte_pfade(umgebung):
    """Vor jeder Umlenkung alle PATH-Treffer und die Installation festhalten."""
    pfade = {norm(p) for p in json.loads(umgebung.get(_ECHTE_ENV, "[]"))}
    roh = umgebung.get("KS_ORCA_BIN", "").strip()
    befehl = json.loads(roh)[0] if roh.startswith("[") else roh
    if befehl and ntpath.basename(befehl).lower() in _NAMEN:
        pfade.add(norm(befehl))
    for ordner in umgebung.get("PATH", "").split(os.pathsep):
        for name in _NAMEN:
            kandidat = Path(ordner.strip('"')) / name
            if kandidat.is_file():
                pfade.add(norm(kandidat))
    lokal = umgebung.get("LOCALAPPDATA")
    if lokal:
        basis = Path(lokal) / "Programs" / "orca" / "resources" / "bin"
        pfade.update(norm(basis / name) for name in _NAMEN)
    return pfade


def programm_aus_zeichenkette(befehl, cwd=None):
    """Nur den Programmpraefix lesen; Argument-Quotes sind nicht unser Parser.

    Windows ohne lpApplicationName probiert Praefixe bis zum ersten existierenden
    Programm (CreateProcessW). .exe ergaenzen, nicht PATHEXT/CMD durchsuchen.
    """
    befehl = befehl.lstrip()
    if befehl.startswith('"'):
        return befehl[1:].partition('"')[0]
    if os.name != "nt":
        return befehl  # POSIX Popen ohne Shell behandelt den String als ganzen Pfad.
    praefixe = [befehl[:m.start()] for m in re.finditer(r"\s+", befehl)] + [befehl]
    for praefix in praefixe:
        weg = Path(praefix)
        if not weg.is_absolute() and cwd:
            weg = Path(cwd) / weg
        if not ntpath.splitext(praefix)[1]:
            weg = Path(str(weg) + ".exe")
        if weg.is_file():
            return str(weg)
    return praefixe[0]


def launcher_anlegen(ordner, code, *, isoliert=False):
    """Einmaliger Launcher. Format wie distlib.scripts.ScriptMaker._write_script."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        try:
            import distlib
        except ModuleNotFoundError as fehler:
            if fehler.name != "distlib":
                raise
            from pip._vendor import distlib
        arch = "-arm" if platform.machine().lower() == "arm64" else ""
        bits = "64" if sys.maxsize > 2**32 else "32"
        vorlage = Path(distlib.__file__).parent / ("t" + bits + arch + ".exe")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archiv:
            archiv.writestr("__main__.py", code)
        ziel = ordner / "orca.exe"
        optionen = " -I -S" if isoliert else ""
        ziel.write_bytes(vorlage.read_bytes() + ('#!"' + sys.executable + '"' + optionen + '\n').encode() + stream.getvalue())
    else:
        ziel = ordner / "orca"
        # /usr/bin/env -S zerlegt die Optionen auch bei einem Interpreterpfad mit Leerzeichen.
        shebang = '/usr/bin/env -S "' + sys.executable + '" -I -S' if isoliert else sys.executable
        ziel.write_text("#!" + shebang + "\n" + code, encoding="utf-8")
        ziel.chmod(0o755)
    return ziel


class OrcaSperre:
    def __init__(self, echte, journal, ersatz=None):
        self.echte = set(echte)
        self.ersatz = norm(ersatz) if ersatz else None
        self.journal = Path(journal)
        self.position = 0
        self.versuche = []

    def init_bauen(self, original):
        def init(prozess, *a, **k):
            args = a[0] if a else k.get("args")
            programm = args[0] if isinstance(args, (list, tuple)) and args else args
            executable = a[2] if len(a) > 2 else k.get("executable")
            # Bei explizitem executable sind args nur die unveraenderten Argumente.
            if isinstance(args, str) and executable is None:
                gebunden = _SIGNATURE.bind(prozess, *a, **k).arguments
                programm = programm_aus_zeichenkette(args, gebunden.get("cwd"))
            for kandidat in ((executable,) if executable is not None else (programm,)):
                if kandidat is None:
                    continue
                if isinstance(kandidat, (str, bytes, os.PathLike)):
                    kandidat = os.fsdecode(kandidat)
                else:
                    continue
                if ntpath.basename(kandidat).lower() not in _NAMEN:
                    continue  # Nur dieser Vergleich fuer normale Prozessstarts.
                gebunden = _SIGNATURE.bind(prozess, *a, **k).arguments
                env = gebunden.get("env")
                env = os.environ if env is None else env
                cwd = gebunden.get("cwd")
                if ntpath.dirname(kandidat):
                    weg = Path(kandidat)
                    if not weg.is_absolute() and cwd:
                        weg = Path(cwd) / weg
                    gefunden = norm(weg) if weg.is_file() else None
                else:
                    # CreateProcess sucht bei nacktem orca ohne Shell nur EXE,
                    # nicht die von shutil.which ebenfalls gelieferte CMD.
                    suche = "orca.exe" if os.name == "nt" and kandidat.lower() == "orca" and not gebunden.get("shell", False) else kandidat
                    treffer = _WHICH(suche, path=env.get("PATH", ""))
                    gefunden = norm(treffer) if treffer else None
                if gefunden is None or gefunden == self.ersatz or gefunden in self.echte:
                    meldung = "ORCA-SPERRE: Test=%s Programm=%r Argumente=%r" % (
                        os.environ.get("PYTEST_CURRENT_TEST", "collection/setup"), kandidat, args)
                    self.versuche.append(meldung)
                    raise RuntimeError(meldung)
            return original(prozess, *a, **k)
        return init

    def pruefen(self):
        """Verbraucht Versuche seit der letzten Pruefung, auch bei gefangener Exception."""
        meldungen = self.versuche[:]
        self.versuche.clear()
        if self.journal.exists() and self.journal.stat().st_size != self.position:
            with self.journal.open("r", encoding="utf-8") as datei:
                datei.seek(self.position)
                meldungen.extend(zeile.rstrip() for zeile in datei)
                self.position = datei.tell()
        return meldungen


def einrichten():
    """Konfigurationszeit: vor Collection, vor Test-Monkeypatches und Umgebungen."""
    vorher = dict(os.environ)
    echte = echte_pfade(vorher)
    temporaer = tempfile.TemporaryDirectory(prefix="ks-orca-sperre-", ignore_cleanup_errors=True)
    ordner = Path(temporaer.name)
    journal = ordner / "versuche.jsonl"
    journal.touch()
    code = (
        "import os, sys\n"
        "meldung = 'ORCA-SPERRE: Test=%s Programm=%r Argumente=%r' % "
        "(os.environ.get('PYTEST_CURRENT_TEST', 'Kindprozess'), sys.argv[0], sys.argv[1:])\n"
        f"with open({str(journal)!r}, 'a', encoding='utf-8') as datei:\n"
        "    datei.write(meldung + chr(10))\n"
        "print(meldung, file=sys.stderr)\n"
        "sys.exit(97)\n")
    ersatz = launcher_anlegen(ordner, code, isoliert=True)
    sperre = OrcaSperre(echte, journal, ersatz)
    original = subprocess.Popen.__init__
    subprocess.Popen.__init__ = sperre.init_bauen(original)
    # Gemeinsame bin-/npm-Ordner behalten: der Ersatz steht ohnehin davor.
    # Nur der dedizierte Installationsordner bleibt aus dem Suchpfad entfernt.
    path = [p for p in vorher.get("PATH", "").split(os.pathsep)
            if tuple(part.lower() for part in Path(p.strip('"')).parts[-3:])
            != ("orca", "resources", "bin")]
    os.environ[_ECHTE_ENV] = json.dumps(sorted(echte))
    os.environ["PATH"] = str(ordner) + os.pathsep + os.pathsep.join(path)
    # Standard-Naht verhindert den Installations-Rueckfall auch in erbenden Kindern.
    # Eine ausdruecklich konfigurierte eigene Attrappe bleibt unveraendert.
    roh = vorher.get("KS_ORCA_BIN", "").strip()
    befehl = json.loads(roh)[0] if roh.startswith("[") else roh
    if not befehl or norm(befehl) in echte or befehl.lower() in _NAMEN:
        os.environ["KS_ORCA_BIN"] = str(ersatz)

    def abbauen():
        subprocess.Popen.__init__ = original
        for name in ("PATH", "KS_ORCA_BIN", _ECHTE_ENV):
            if name in vorher:
                os.environ[name] = vorher[name]
            else:
                os.environ.pop(name, None)
        temporaer.cleanup()
    return sperre, abbauen
