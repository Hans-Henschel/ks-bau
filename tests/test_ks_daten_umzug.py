"""Tests zu scripts/ks_daten_umzug.py (BAUPLAN SYS-PCLAST-01 GL-19, E5 und E5b, Ticket #3517).

Testgrenzen (Plan E5, Testliste): alles in `tmp_path`; echte Kandidaten-Ordner, `D:\\KS-Daten` und
`HKCU\\Environment` werden nie beruehrt (Wurzeln, Prozessliste, Platz, Admin-Pruefung und Variablen-Schreiber
sind Parameter). `robocopy` und `icacls` laufen echt. Der echte Datei-Symlink braucht Administrator: die
Verweis-Funktion ist ein Einspiel (Platzhalter-Datei mit Marke `LINK->`); den echten Symlink pruefen nur
Pilot und Handprobe 29.
"""
import itertools
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import ks_daten_umzug as ku
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="robocopy und icacls laufen als echte Kindprozesse (Kopie, Pruefung, Zugriffsrechte); Attrappen allein belegten Positivliste und Rechte nicht",
    zustaendig="ticket-3517",
)

MARKE = b"LINK->"
NEUN = ["agent-session-domain.db", "agent-session-domain.db-wal", "agent-session-domain.db-shm",
        "orchestration.db", "orchestration.db-wal", "orchestration.db-shm",
        "bot-items.sqlite", "bot-items.sqlite-wal", "bot-items.sqlite-shm"]


class Welt:
    """Wegwerf-Orca-Ordner, Ziel-Wurzel und eingespielte Werkzeuge."""

    def __init__(self, tmp_path, *, prozesse=(), admin=True, frei=10 ** 12, posten=None, kopieren=None, symlink=None):
        self.benutzer = tmp_path / "benutzer"
        self.quell = self.benutzer / "AppData" / "Roaming" / "orca"
        self.quell.mkdir(parents=True)
        self.ziel = tmp_path / "ziel" / "KS-Daten"
        self.temp_ziel = tmp_path / "ziel" / "Temp"
        self.kopier_aufrufe = 0
        self.rechte_aufrufe = []
        self.rechte_text = "A:(OI)(CI)(F)\nB:(OI)(CI)(F)\nC:(OI)(CI)(F)"
        self.variablen = {}
        self.entfernt = []
        zaehler = itertools.count(1)
        echt_kopie = ku._kopieren_standard

        def kopie(q, z, namen):
            self.kopier_aufrufe += 1
            return (kopieren or echt_kopie)(q, z, namen)

        def verweis(link, ziel):
            if symlink:
                symlink(link, ziel)
            link.write_bytes(MARKE + str(ziel).encode("utf-8"))

        def ist_verweis(p):
            return os.path.isfile(p) and open(p, "rb").read(len(MARKE)) == MARKE

        def aufloesen(p):
            if ist_verweis(p):
                return os.path.normcase(os.path.realpath(open(p, "rb").read()[len(MARKE):].decode("utf-8")))
            return os.path.normcase(os.path.realpath(p))

        self.env = ku.Umgebung(
            benutzer=self.benutzer, quell_ordner=self.quell, ziel_wurzel=self.ziel, temp_ziel=self.temp_ziel,
            posten=posten, prozesse=lambda: list(prozesse), ist_admin=lambda: admin, frei=lambda p: frei,
            kopieren=kopie, symlink=verweis, rechte_setzen=lambda p: self.rechte_aufrufe.append(p),
            rechte_lesen=lambda p: self.rechte_text, zeit=lambda: f"20261213T0000{next(zaehler):02d}",
            ist_verweis=ist_verweis, aufloesen=aufloesen,
            var_lesen=lambda n: self.variablen.get(n), var_schreiben=self._schreiben,
            var_entfernen=lambda n: (self.variablen.pop(n, None), self.entfernt.append(n)),
            ausgabe=lambda t: None)

    def _schreiben(self, name, wert, art):
        self.variablen[name] = (wert, art)

    def lauf(self, *argv):
        return ku.main(list(argv), env=self.env)

    def text(self):
        return "\n".join(self.env.gemeldet)

    def datei(self, name, inhalt=b"x" * 10, ordner=None):
        ziel = (ordner or self.quell) / name
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_bytes(inhalt)
        return ziel

    def neun_dateien(self):
        for n in NEUN:
            self.datei(n, (n * 3).encode("utf-8"))

    def journal(self):
        pfade = sorted((self.ziel / "_umzug").glob("journal_*.json"))
        return json.loads(pfade[-1].read_text(encoding="utf-8"))

    def stand(self):
        return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in self.quell.rglob("*") if p.is_file()}


def eigener_posten(welt, *namen, name="x"):
    return ku.Posten(name, welt.quell, tuple(namen))


# --- Beispiel 12: Trockenlauf ----------------------------------------------------------------

def test_plan_aendert_nichts(tmp_path):
    w = Welt(tmp_path)
    w.neun_dateien()
    vorher = w.stand()
    assert w.lauf("plan") == 0
    assert w.stand() == vorher
    assert not w.ziel.exists() and not w.ziel.parent.joinpath("KS-Daten").exists()
    text = w.text()
    for n in NEUN:
        assert n in text
    assert "orca-db" in text and "orca-orchestrierung-db" in text and "Datei-Symlink" in text
    assert "Summe" in text and "freier Platz" in text


# --- Beispiel 13: Abbruch bei laufendem Programm oder offener Datei -----------------------------

def test_abbruch_bei_laufendem_prozess(tmp_path):
    w = Welt(tmp_path, prozesse=["python.exe", "Orca.exe"])
    w.neun_dateien()
    vorher = w.stand()
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Orca.exe" in w.text()
    assert w.stand() == vorher and not w.ziel.exists() and w.kopier_aufrufe == 0
    assert not list(w.quell.glob("*_alt"))


def test_abbruch_bei_offener_datei(tmp_path):
    w = Welt(tmp_path)
    w.neun_dateien()
    with open(w.quell / "agent-session-domain.db", "rb"):  # offener Handle ohne Loesch-Freigabe
        assert w.lauf("anwenden", "--ja-echt") != 0
    assert "agent-session-domain.db" in w.text()
    assert w.kopier_aufrufe == 0 and not (w.ziel / "orca").exists()  # Journal darf stehen (Probe nach Journal, Audit B)
    assert not list(w.quell.glob("*_alt")) and not list(w.quell.glob("*.probe"))


def test_abbruch_ohne_administrator_vor_jeder_aenderung(tmp_path):
    w = Welt(tmp_path, admin=False)
    w.neun_dateien()
    vorher = w.stand()
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Administrator" in w.text()
    assert w.stand() == vorher and not w.ziel.exists()


# --- Beispiel 14: Anmeldedateien bleiben ---------------------------------------------------------

VEKTOREN = ["demo-konto-sess" + "ion.json.enc", "demo-sec" + "ret-schutz.json", "sitzung-7." + "key", "Cookies",
            "Login Data", "Local State", "auth.json"]


def test_wurzel_nie_posten(tmp_path):
    w = Welt(tmp_path)
    for wurzel in ku.WURZELN:
        assert ku.ist_wurzel(w.benutzer / wurzel, w.benutzer)
    for posten in ku.standard_posten(w.quell):
        for haupt in posten.dateien:
            assert not ku.ist_wurzel(posten.ordner / haupt, w.benutzer)
    for n in NEUN:  # alle neun Dateinamen werden gegen die Muster geprueft: keiner trifft
        assert ku.muster_treffer(n) == [], n


@pytest.mark.parametrize("vektor", VEKTOREN)
def test_posten_mit_anmeldedatei_faellt_aus(tmp_path, vektor):
    w = Welt(tmp_path)
    w.datei(vektor, b"geheim")
    w.datei("gut.db", b"abc")
    w.env.posten = [eigener_posten(w, vektor, name="schlecht"), eigener_posten(w, "gut.db", name="gut")]
    vorher = (w.quell / vektor).read_bytes()
    assert ku.muster_treffer(vektor), vektor
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert (w.quell / vektor).read_bytes() == vorher and not (w.quell / (vektor + "_alt")).exists()
    assert not (w.ziel / "orca" / vektor).exists()  # nichts kopiert
    assert ku.MASKE in w.text() and vektor not in w.text()  # Name maskiert
    j = w.journal()["posten"]
    assert j["schlecht"]["zustand"] == "ausgefallen" and j["gut"]["zustand"] == "fertig"
    protokoll = json.loads(next((w.ziel / "_umzug").glob("protokoll_*.json")).read_text(encoding="utf-8"))
    assert {z["posten"]: z["zustand"] for z in protokoll["posten"]} == {"schlecht": "ausgefallen", "gut": "fertig"}


def test_orca_posten_dateiauswahl(tmp_path):
    w = Welt(tmp_path)
    w.neun_dateien()
    koeder = {"demo-wurzel.key": b"k", "daemon/x.token": b"t", "demo-konto-sess" + "ion.json.enc": b"e"}
    for n, inh in koeder.items():
        w.datei(n, inh)
    assert w.lauf("anwenden", "--ja-echt") == 0
    for n in NEUN:
        assert (w.quell / (n + "_alt")).is_file() and w.env.ist_verweis(w.quell / n)
        assert (w.ziel / "orca" / n).is_file()
    assert sorted(p.name for p in (w.ziel / "orca").iterdir()) == sorted(NEUN)
    for n, inh in koeder.items():  # Koeder unveraendert, kein Verweis
        assert (w.quell / n).read_bytes() == inh and not w.env.ist_verweis(w.quell / n)
        assert not (w.quell / (n + "_alt")).exists()


# --- Beispiel 30: Verweise und leere Ziele ----------------------------------------------------

def test_reparse_ordner_nie_kopiert(tmp_path):
    w = Welt(tmp_path)
    w.datei("ziel_fuer_link", b"x")
    (w.quell / "ein_link.db").write_bytes(MARKE + b"irgendwo")  # eingespielter Symlink als Quelle
    w.datei("hart.db", b"hart")
    os.link(w.quell / "hart.db", w.quell / "geschwister.db")  # Linkzahl 2
    w.datei("normal.db", b"normal")
    w.env.posten = [eigener_posten(w, "ein_link.db", name="symlink-quelle"), eigener_posten(w, "hart.db", name="hardlink"),
                    eigener_posten(w, "normal.db", name="normal")]
    assert w.lauf("anwenden", "--ja-echt") == 0
    j = w.journal()["posten"]
    assert j["symlink-quelle"]["zustand"] == "ausgefallen" and "Verweis" in j["symlink-quelle"]["grund"]
    assert j["hardlink"]["zustand"] == "ausgefallen" and "Linkzahl" in j["hardlink"]["grund"]
    assert j["normal"]["zustand"] == "fertig"
    assert not (w.quell / "ein_link.db_alt").exists() and not (w.quell / "hart.db_alt").exists()
    assert not (w.ziel / "orca" / "ein_link.db").exists() and not (w.ziel / "orca" / "hart.db").exists()


def test_null_null_ist_kein_erfolg(tmp_path):
    def leer_kopieren(q, z, namen):
        z.mkdir(parents=True, exist_ok=True)
        for n in namen:
            (z / n).write_bytes(b"")
        return 1  # robocopy meldet "kopiert", das Ziel ist aber 0 Byte

    w = Welt(tmp_path, kopieren=leer_kopieren)
    w.datei("voll.db", b"inhalt-n")
    w.env.posten = [eigener_posten(w, "voll.db", name="voll")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "voll" in w.text() and "geplant" in w.text()
    assert not (w.quell / "voll.db_alt").exists() and not w.env.ist_verweis(w.quell / "voll.db")
    assert w.journal()["posten"]["voll"]["zustand"] == "kopiert"

    # leere Quelle mit geplant 0 gilt als `leer` und besteht
    w2 = Welt(tmp_path / "zwei", kopieren=leer_kopieren)
    w2.datei("leer.db", b"")
    w2.env.posten = [eigener_posten(w2, "leer.db", name="leer")]
    assert w2.lauf("plan") == 0 and "leer" in w2.text()
    assert w2.lauf("anwenden", "--ja-echt") == 0
    assert w2.journal()["posten"]["leer"]["zustand"] == "fertig"


# --- Beispiel 16: Pruef-Fehler -------------------------------------------------------------------

def test_pruef_fehler_kein_umbenennen(tmp_path):
    echt = ku._kopieren_standard

    def exit_acht(q, z, namen):
        echt(q, z, namen)
        return 8

    def ohne_wal(q, z, namen):
        code = echt(q, z, namen)
        (z / "x.db-wal").unlink()
        return code

    for kopie, erwartet in ((exit_acht, "Exit 8"), (ohne_wal, "fehlt")):
        w = Welt(tmp_path / kopie.__name__, kopieren=kopie)
        w.datei("x.db", b"d" * 20)
        w.datei("x.db-wal", b"w" * 5)
        w.env.posten = [eigener_posten(w, "x.db", name="x")]
        assert w.lauf("anwenden", "--ja-echt") != 0
        assert erwartet in w.text()
        assert not list(w.quell.glob("*_alt")) and not w.env.ist_verweis(w.quell / "x.db")
        assert (w.quell / "x.db").read_bytes() == b"d" * 20
        assert (w.ziel / "orca" / "x.db").is_file()  # Kopie bleibt liegen


# --- Beispiel 29: Datei-Symlink samt -wal/-shm ------------------------------------------------------

def test_datei_posten_mit_wal_shm_symlink(tmp_path):
    w = Welt(tmp_path)
    w.datei("agent-session-domain.db", b"d" * 100)
    w.datei("agent-session-domain.db-wal", b"w" * 40)
    w.datei("agent-session-domain.db-shm", b"s" * 8)
    assert w.lauf("anwenden", "--ja-echt") == 0
    for n, groesse in (("agent-session-domain.db", 100), ("agent-session-domain.db-wal", 40), ("agent-session-domain.db-shm", 8)):
        assert (w.ziel / "orca" / n).stat().st_size == groesse
        assert (w.quell / (n + "_alt")).stat().st_size == groesse
        assert w.env.ist_verweis(w.quell / n)
        assert w.env.aufloesen(w.quell / n) == os.path.normcase(os.path.realpath(w.ziel / "orca" / n))
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    assert w.lauf("pruefen") == 0
    assert w.journal()["posten"]["orca-db"]["zustand"] == "fertig"


def test_zweiter_lauf_ohne_fortsetzung_macht_nichts_doppelt(tmp_path):
    w = Welt(tmp_path)
    w.datei("agent-session-domain.db", b"d" * 10)
    assert w.lauf("anwenden", "--ja-echt") == 0
    aufrufe = w.kopier_aufrufe
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.kopier_aufrufe == aufrufe


# --- Beispiel 20: Rueckweg -----------------------------------------------------------------------

def test_rueckweg_neue_datei_alt_unberuehrt(tmp_path):
    w = Welt(tmp_path)
    w.datei("agent-session-domain.db", b"alt" * 10)
    assert w.lauf("anwenden", "--ja-echt") == 0
    ziel = w.ziel / "orca" / "agent-session-domain.db"
    with open(ziel, "ab") as f:  # Orca lief und schrieb auf D:
        f.write(b"NEU")
    alt_vorher = (w.quell / "agent-session-domain.db_alt").read_bytes()
    ziel_vorher = ziel.read_bytes()
    assert w.lauf("zurueck", "--ja-echt") == 0
    alt = w.quell / "agent-session-domain.db"
    assert not w.env.ist_verweis(alt) and alt.read_bytes() == ziel_vorher and alt.read_bytes().endswith(b"NEU")
    assert (w.quell / "agent-session-domain.db_alt").read_bytes() == alt_vorher and ziel.read_bytes() == ziel_vorher
    assert w.journal()["posten"]["orca-db"]["zustand"] == "zurueckgenommen"


# --- Beispiel 22: Zugriffsrechte -----------------------------------------------------------------

def test_konto_ist_sid():
    """Beispiel 22: `_konto()` liefert die SID des Prozess-Kontos (`*S-1-...`), keinen Namen.

    Fehler, den nur dieser Test faengt: der Rueckfall auf den Kontonamen (`DOMAIN\\name`)
    scheitert erst unter Dienst-/Maschinen-Konten (icacls loest `HANS-MINI$` nicht auf,
    Exit 1332; Merge-Warteschlange PR #4337, Lauf 49121458014); dieser Test schlaegt
    auf jedem Rechner an, nicht erst am Runner.
    """
    konto = ku._konto()
    assert re.fullmatch(r"\*S-1-\d+(-\d+)+", konto), \
        "Konto ist keine SID-Form: %r" % konto


def test_zielrechte_ohne_vererbung(tmp_path):
    ziel = tmp_path / "KS-Daten"
    ziel.mkdir()
    ku._rechte_setzen_standard(ziel)
    ausgabe = subprocess.run(["icacls", str(ziel)], capture_output=True, text=True, errors="replace", **verborgen_kwargs()).stdout
    assert "(I)" not in ausgabe  # keine geerbten Rechte
    assert len(re.findall(r":\(OI\)\(CI\)\(F\)", ausgabe)) == 3  # Benutzer, SYSTEM, Administratoren


def test_anwenden_legt_ziel_mit_rechten_an(tmp_path):
    w = Welt(tmp_path)
    w.datei("x.db", b"a")
    w.env.posten = [eigener_posten(w, "x.db")]
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.rechte_aufrufe == [w.ziel]


# --- Beispiel 23: Platz -----------------------------------------------------------------------------

def test_platz_reicht_nicht(tmp_path):
    w = Welt(tmp_path, frei=105)  # Summe 100, mal 1,1 = 110 > 105
    w.datei("x.db", b"a" * 100)
    w.env.posten = [eigener_posten(w, "x.db")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "105" in w.text() and "100" in w.text() and "110" in w.text()
    assert w.kopier_aufrufe == 0 and not w.ziel.exists()


# --- Beispiel 24: Abbruch nach dem Umbenennen ------------------------------------------------------

def test_abbruch_nach_umbenennen_journal_rueckweg(tmp_path):
    zustand = {"kaputt": True}

    def verweis_fehler(link, ziel):
        if zustand["kaputt"]:
            raise OSError("eingespielter Fehler beim Symlink")

    w = Welt(tmp_path, symlink=verweis_fehler)
    w.datei("X.db", b"B" * 30)
    w.datei("X.db-wal", b"W" * 7)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    j = w.journal()["posten"]["x"]
    assert j["zustand"] == "umbenannt"
    assert j["historie"].index("umbenannt_begonnen") < j["historie"].index("umbenannt")
    assert not (w.quell / "X.db").exists() and (w.quell / "X.db_alt").stat().st_size == 30
    assert "x" in w.text() and "umbenannt" in w.text()
    # Rueckweg ohne Kopieren
    aufrufe = w.kopier_aufrufe
    assert w.lauf("zurueck", "--ja-echt") == 0
    assert (w.quell / "X.db").read_bytes() == b"B" * 30 and (w.quell / "X.db-wal").read_bytes() == b"W" * 7
    assert w.kopier_aufrufe == aufrufe


def test_abbruch_nach_umbenennen_wiederanlauf_ohne_zweite_kopie(tmp_path):
    zustand = {"kaputt": True}

    def verweis_fehler(link, ziel):
        if zustand["kaputt"]:
            raise OSError("eingespielter Fehler beim Symlink")

    w = Welt(tmp_path, symlink=verweis_fehler)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0 and w.kopier_aufrufe == 1
    zustand["kaputt"] = False
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.kopier_aufrufe == 1  # keine zweite Kopie
    assert w.env.ist_verweis(w.quell / "X.db") and w.journal()["posten"]["x"]["zustand"] == "fertig"


def test_abbruch_nach_umbenennen_neues_objekt_keine_rueckbenennung(tmp_path):
    def verweis_fehler(link, ziel):
        raise OSError("eingespielter Fehler beim Symlink")

    w = Welt(tmp_path, symlink=verweis_fehler)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    w.datei("X.db", b"neu-entstanden")  # ein Programm legte am alten Pfad etwas Neues an
    assert w.lauf("zurueck", "--ja-echt") != 0
    assert "Sonderfall" in w.text()
    assert (w.quell / "X.db").read_bytes() == b"neu-entstanden" and (w.quell / "X.db_alt").read_bytes() == b"B" * 30


def test_abweichung_zwischen_journal_und_platte_verweigert_fortsetzung(tmp_path):
    def verweis_fehler(link, ziel):
        raise OSError("eingespielter Fehler beim Symlink")

    w = Welt(tmp_path, symlink=verweis_fehler)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    (w.quell / "X.db_alt").unlink()  # Platte weicht vom Journal ab
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Abweichung" in w.text()


# --- E5b: TEMP/TMP ---------------------------------------------------------------------------------

def test_temp_setzen_und_rueckweg(tmp_path):
    w = Welt(tmp_path)
    w.variablen = {"TEMP": ("%USERPROFILE%/Temp-alt", 2), "TMP": ("%USERPROFILE%/Temp-alt", 2)}
    assert w.lauf("temp-plan") == 0 and w.variablen["TEMP"][0] == "%USERPROFILE%/Temp-alt"  # Trockenlauf aendert nichts
    assert not w.temp_ziel.exists()
    assert w.lauf("temp-setzen", "--ja-echt") == 0
    assert w.variablen["TEMP"][0] == str(w.temp_ziel) and w.variablen["TMP"][0] == str(w.temp_ziel)
    assert w.temp_ziel.is_dir() and w.temp_ziel in w.rechte_aufrufe
    assert w.lauf("temp-setzen", "--ja-echt") == 0  # zweiter Lauf ueberschreibt die Vorwerte nicht
    assert w.lauf("temp-zurueck", "--ja-echt") == 0
    assert w.variablen == {"TEMP": ("%USERPROFILE%/Temp-alt", 2), "TMP": ("%USERPROFILE%/Temp-alt", 2)}


def test_temp_vorhandener_ordner_wird_nicht_blind_ueberschrieben(tmp_path):
    w = Welt(tmp_path)
    w.temp_ziel.mkdir(parents=True)
    sauber = w.rechte_text
    w.env.rechte_lesen = lambda p: ("ERBE (I)" if p == w.temp_ziel else sauber)
    assert w.lauf("temp-setzen", "--ja-echt") == 0
    assert w.temp_ziel not in w.rechte_aufrufe  # Rechte nur geprueft
    assert "nur geprueft" in w.text() and "Vererbung" in w.text()


def test_temp_zurueck_entfernt_vorher_ungesetzte_variable(tmp_path):
    w = Welt(tmp_path)
    assert w.lauf("temp-setzen", "--ja-echt") == 0
    assert w.lauf("temp-zurueck", "--ja-echt") == 0
    assert w.variablen == {} and sorted(w.entfernt) == ["TEMP", "TMP"]


def test_temp_zurueck_ohne_journal_setzt_windows_standard(tmp_path):
    w = Welt(tmp_path)
    assert w.lauf("temp-zurueck", "--ja-echt") == 0
    assert w.variablen["TEMP"][0] == ku.STANDARD_TEMP_ALT and w.variablen["TMP"][0] == ku.STANDARD_TEMP_ALT


def test_ohne_ja_echt_aendert_nichts(tmp_path):
    w = Welt(tmp_path)
    w.neun_dateien()
    vorher = w.stand()
    for befehl in (["anwenden"], ["zurueck"], ["temp-setzen"], ["temp-zurueck"]):
        assert w.lauf(*befehl) == 0
    assert w.stand() == vorher and not w.ziel.exists() and w.variablen == {} and not w.temp_ziel.exists()


# --- Audit-Einwaende A bis F (Nachbesserung zu 211bf33de0) -------------------------------------------

def _koeder_in_wurzel(w):
    for n, inh in {"demo-wurzel.key": b"k", "daemon/x.token": b"t", "demo-konto-sess" + "ion.json.enc": b"e"}.items():
        w.datei(n, inh)


def _namen_unter(ordner):
    return sorted(str(p.relative_to(ordner)).replace("\\", "/") for p in ordner.rglob("*") if p.is_file())


def test_a_anwenden_zurueck_anwenden_kopiert_nie_die_wurzel(tmp_path):
    # Abfolge aus dem Audit: anwenden -> zurueck --posten orca-orchestrierung-db -> anwenden
    w = Welt(tmp_path)
    w.neun_dateien()
    _koeder_in_wurzel(w)
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.lauf("zurueck", "--ja-echt", "--posten", "orca-orchestrierung-db") == 0
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert set(_namen_unter(w.ziel / "orca")) <= set(NEUN), _namen_unter(w.ziel / "orca")
    assert not list(w.ziel.rglob("*.key")) and not list(w.ziel.rglob("*.token")) and not list(w.ziel.rglob("*.enc"))
    assert (w.quell / "demo-wurzel.key").read_bytes() == b"k"
    for n in NEUN[:3]:  # orca-db bleibt umgezogen; der zurueckgenommene Posten faellt wegen `_alt` aus (kein Doppel-Umzug)
        assert w.env.ist_verweis(w.quell / n)
    assert not w.env.ist_verweis(w.quell / "orchestration.db") and "_alt" in w.text()


def test_a_kopie_nie_ohne_dateiliste(tmp_path):
    w = Welt(tmp_path)
    w.neun_dateien()
    eintrag = {"quell_ordner": str(w.quell), "dateien": []}
    with pytest.raises(ku.UmzugFehler):
        ku._kopieren(w.env, eintrag, w.ziel / "orca")
    assert w.kopier_aufrufe == 0


def test_a_positivliste_name_ausserhalb_ist_harter_abbruch(tmp_path):
    echt = ku._kopieren_standard

    def alles_kopieren(q, z, namen):  # wie robocopy `*.*`
        return echt(q, z, ["*.*"])

    w = Welt(tmp_path, kopieren=alles_kopieren)
    w.neun_dateien()
    _koeder_in_wurzel(w)
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Positivliste" in w.text()
    assert not list(w.quell.glob("*_alt")) and not any(w.env.ist_verweis(w.quell / n) for n in NEUN)
    # ein Name ausserhalb der Liste in der Datei-Liste selbst: gar kein Aufruf
    eintrag = {"quell_ordner": str(w.quell), "dateien": [{"name": "demo-wurzel.key", "bytes": 1}]}
    aufrufe = w.kopier_aufrufe
    with pytest.raises(ku.UmzugFehler):
        ku._kopieren(w.env, eintrag, w.ziel / "orca")
    assert w.kopier_aufrufe == aufrufe


def test_b_probe_nach_journal_und_wiederanlauf_stellt_probe_zurueck(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    echt = os.rename

    def rename_zurueck_scheitert(a, b):
        if str(a).endswith(".probe"):
            raise OSError("Absturz zwischen Probe und Rueckbenennung")
        return echt(a, b)

    monkeypatch.setattr(os, "rename", rename_zurueck_scheitert)
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert (w.quell / "X.db.probe").exists() and not (w.quell / "X.db").exists()
    assert w.journal()["probe_begonnen"], "Probe-Umbenennung steht nicht im Journal"
    monkeypatch.setattr(os, "rename", echt)
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert not list(w.quell.glob("*.probe"))
    assert w.env.ist_verweis(w.quell / "X.db") and (w.quell / "X.db_alt").read_bytes() == b"B" * 30


def test_c_teilweiser_mehrdatei_schritt_wiederanlauf(tmp_path):
    zaehler = {"n": 0, "kaputt": True}

    def zweiter_scheitert(link, ziel):
        zaehler["n"] += 1
        if zaehler["kaputt"] and zaehler["n"] == 2:
            raise OSError("zweite Datei scheitert")

    w = Welt(tmp_path, symlink=zweiter_scheitert)
    w.datei("X.db", b"B" * 30)
    w.datei("X.db-wal", b"W" * 7)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert w.env.ist_verweis(w.quell / "X.db") and not w.env.ist_verweis(w.quell / "X.db-wal")
    zaehler["kaputt"] = False
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert "Abweichung" not in w.text()
    assert w.kopier_aufrufe == 1
    assert w.env.ist_verweis(w.quell / "X.db-wal") and w.journal()["posten"]["x"]["zustand"] == "fertig"


def test_d_geprueft_begonnen_ist_erlaubt_und_setzt_fort(tmp_path):
    for zustand in ("kopiert_begonnen", "geprueft_begonnen", "umbenannt_begonnen", "verlinkt_begonnen"):
        assert ku.ERLAUBT[zustand], zustand
    echt = ku._kopieren_standard
    erster = {"ja": True}

    def kopie(q, z, namen):
        code = echt(q, z, namen)
        if erster["ja"]:
            erster["ja"] = False
            return 8
        return code

    w = Welt(tmp_path, kopieren=kopie)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    pfad = sorted((w.ziel / "_umzug").glob("journal_*.json"))[-1]
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    daten["posten"]["x"]["zustand"] = "geprueft_begonnen"  # harter Absturz mitten in der Pruefung
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.journal()["posten"]["x"]["zustand"] == "fertig"


@pytest.mark.parametrize("neu,alter_versatz", [(b"C" * 45, 0), (b"C" * 30, 10)])
def test_e_wiederanlauf_aus_geprueft_prueft_kopie_gegen_quelle(tmp_path, monkeypatch, neu, alter_versatz):
    w = Welt(tmp_path)
    q = w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    echt = ku._umbenennen
    monkeypatch.setattr(ku, "_umbenennen", lambda e: (_ for _ in ()).throw(OSError("Abbruch vor Umbenennen")))
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert w.journal()["posten"]["x"]["zustand"] == "geprueft"
    monkeypatch.setattr(ku, "_umbenennen", echt)
    q.write_bytes(neu)  # die Quelle aenderte sich zwischen den Laeufen
    if alter_versatz:
        st = q.stat()
        os.utime(q, ns=(st.st_atime_ns, st.st_mtime_ns + alter_versatz * 10 ** 9))
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert (w.ziel / "orca" / "X.db").read_bytes() == neu
    assert (w.quell / "X.db_alt").read_bytes() == neu
    assert w.kopier_aufrufe == 2


def test_f_rueckweg_abbruch_zwischen_symlink_entfernen_und_rueck_umbenennen(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    w.datei("agent-session-domain.db", b"alt" * 10)
    assert w.lauf("anwenden", "--ja-echt") == 0
    ziel = w.ziel / "orca" / "agent-session-domain.db"
    with open(ziel, "ab") as f:
        f.write(b"NEU")
    neu_inhalt = ziel.read_bytes()
    echt = os.rename

    def rueck_scheitert(a, b):
        if str(a).endswith(".rueck"):
            raise OSError("Absturz nach Symlink-Entfernen")
        return echt(a, b)

    monkeypatch.setattr(os, "rename", rueck_scheitert)
    assert w.lauf("zurueck", "--ja-echt") != 0
    j = w.journal()["posten"]["orca-db"]
    assert j["rueck"]["agent-session-domain.db"] == "umbenennen_begonnen", "Absicht des Rueckwegs fehlt im Journal"
    assert not (w.quell / "agent-session-domain.db").exists()
    monkeypatch.setattr(os, "rename", echt)
    assert w.lauf("zurueck", "--ja-echt") == 0
    alt = w.quell / "agent-session-domain.db"
    assert alt.read_bytes() == neu_inhalt, "Rueckkehr auf `_alt` (alte Daten) statt .rueck (neue Daten)"
    assert (w.quell / "agent-session-domain.db_alt").read_bytes() == b"alt" * 10 and ziel.read_bytes() == neu_inhalt


# --- Audit Runde 2 -----------------------------------------------------------------------------------

def test_r2_1_neue_wal_nach_abbruch_wird_mitkopiert_und_verlinkt(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    echt = ku._umbenennen
    monkeypatch.setattr(ku, "_umbenennen", lambda e: (_ for _ in ()).throw(OSError("Abbruch in geprueft")))
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert w.journal()["posten"]["orca-db"]["zustand"] == "geprueft"
    monkeypatch.setattr(ku, "_umbenennen", echt)
    w.datei("agent-session-domain.db-wal", b"w" * 9)  # entsteht nach dem Abbruch
    assert w.lauf("anwenden", "--ja-echt") == 0
    wal = w.quell / "agent-session-domain.db-wal"
    assert w.env.ist_verweis(wal) and (w.ziel / "orca" / "agent-session-domain.db-wal").read_bytes() == b"w" * 9
    assert (w.quell / "agent-session-domain.db-wal_alt").read_bytes() == b"w" * 9
    assert w.lauf("pruefen") == 0


def test_r2_1_wal_nach_dem_umbenennen_verweigert_fortsetzung(tmp_path):
    def kaputt(link, ziel):
        raise OSError("Symlink scheitert")

    w = Welt(tmp_path, symlink=kaputt)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    assert w.lauf("anwenden", "--ja-echt") != 0
    w.datei("agent-session-domain.db-wal", b"neu")
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Begleitdatei" in w.text()


def test_r2_1_pruefen_meldet_echte_wal_neben_symlink_db(tmp_path):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    assert w.lauf("anwenden", "--ja-echt") == 0 and w.lauf("pruefen") == 0
    w.datei("agent-session-domain.db-wal", b"von SQLite neu angelegt")
    assert w.lauf("pruefen") == 1
    assert "FEHLER" in w.text() and "agent-session-domain.db-wal" in w.text()


def test_r2_2_pruefen_nicht_umgezogener_posten_ist_fehler(tmp_path):
    w = Welt(tmp_path)
    w.neun_dateien()
    assert w.lauf("pruefen") == 1
    assert "NICHT umgezogen" in w.text()


def test_r2_3_doku_ablauf_reihenfolge_platz_journal_probe():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "docs" / "tech" / "scripts" / "11za_ks_daten_umzug.md").read_text(encoding="utf-8")
    zeile = next(z for z in text.splitlines() if z.startswith("- **Ablauf `anwenden`:**"))
    assert zeile.index("Platz auf D:") < zeile.index("Journal `") < zeile.index("Probe-Umbenennung")


# --- Audit Runde 3 -----------------------------------------------------------------------------------

def test_r3_1_rueckweg_holt_spaeter_auf_d_entstandene_wal_zurueck(tmp_path):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    assert w.lauf("anwenden", "--ja-echt") == 0
    w.datei("agent-session-domain.db-wal", b"nur auf D: entstanden", ordner=w.ziel / "orca")
    assert w.lauf("zurueck", "--ja-echt") == 0
    assert (w.quell / "agent-session-domain.db-wal").read_bytes() == b"nur auf D: entstanden"
    assert not w.env.ist_verweis(w.quell / "agent-session-domain.db-wal")
    assert (w.ziel / "orca" / "agent-session-domain.db-wal").read_bytes() == b"nur auf D: entstanden"
    assert not list(w.quell.glob("*.rueck"))


def test_r3_1_rueckweg_neue_wal_auf_d_und_altes_am_alten_ort_ist_sonderfall(tmp_path):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    assert w.lauf("anwenden", "--ja-echt") == 0
    w.datei("agent-session-domain.db-wal", b"auf D:", ordner=w.ziel / "orca")
    w.datei("agent-session-domain.db-wal", b"am alten Ort")
    assert w.lauf("zurueck", "--ja-echt") != 0
    assert (w.quell / "agent-session-domain.db-wal").read_bytes() == b"am alten Ort"
    assert w.journal()["posten"]["orca-db"]["zustand"] == "fertig"  # nicht als zurueckgenommen markiert


def test_r3_2_wiederanlauf_zurueck_respektiert_fertig_je_datei(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    w.datei("agent-session-domain.db-wal", b"w" * 5)
    assert w.lauf("anwenden", "--ja-echt") == 0
    echt = os.rename

    def wal_scheitert(a, b):
        if str(a).endswith("-wal.rueck"):
            raise OSError("Absturz bei der zweiten Datei")
        return echt(a, b)

    monkeypatch.setattr(os, "rename", wal_scheitert)
    assert w.lauf("zurueck", "--ja-echt") != 0
    monkeypatch.setattr(os, "rename", echt)
    assert w.lauf("zurueck", "--ja-echt") == 0
    assert "Sonderfall" not in w.text()
    assert (w.quell / "agent-session-domain.db").read_bytes() == b"d" * 30
    assert (w.quell / "agent-session-domain.db-wal").read_bytes() == b"w" * 5
    assert w.journal()["posten"]["orca-db"]["zustand"] == "zurueckgenommen"


def test_r3_3_platz_wird_auch_im_wiederanlauf_geprueft(tmp_path):
    w = Welt(tmp_path, kopieren=lambda q, z, namen: 8)  # kopiert nichts, Exit 8
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0 and w.kopier_aufrufe == 1
    w.env.frei = lambda p: 5
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Platz reicht nicht" in w.text() and "5" in w.text() and "33" in w.text()
    assert w.kopier_aufrufe == 1


def test_vorschau_zurueck_und_temp_zurueck_zeigen_posten_und_variablen(tmp_path):
    w = Welt(tmp_path)
    w.variablen = {"TEMP": ("alt-temp", 2), "TMP": ("alt-tmp", 2)}
    w.datei("agent-session-domain.db", b"d" * 30)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    assert w.lauf("anwenden", "--ja-echt") == 0 and w.lauf("temp-setzen", "--ja-echt") == 0
    w.env.gemeldet.clear()
    stand = w.stand(), dict(w.variablen)
    assert w.lauf("zurueck") == 0
    text = w.text()
    assert "orca-db" in text and str(w.quell) in text and str(w.ziel / "orca") in text and "1 Datei" in text and "Verweis entfernen" in text
    w.env.gemeldet.clear()
    assert w.lauf("temp-zurueck") == 0
    text = w.text()
    assert "TEMP" in text and "TMP" in text and "alt-temp" in text and str(w.temp_ziel) in text
    assert (w.stand(), dict(w.variablen)) == stand and w.env.ist_verweis(w.quell / "agent-session-domain.db")


# --- Audit Runde 7 -----------------------------------------------------------------------------------

def test_r7_1_entfernte_begleitdatei_auf_d_scheitert_den_rueckweg_nicht(tmp_path):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    w.datei("agent-session-domain.db-wal", b"alte wal")
    assert w.lauf("anwenden", "--ja-echt") == 0
    (w.ziel / "orca" / "agent-session-domain.db-wal").unlink()  # SQLite hat die WAL entfernt
    (w.ziel / "orca" / "agent-session-domain.db").write_bytes(b"neu" * 12)
    assert w.lauf("zurueck", "--ja-echt") == 0
    assert (w.quell / "agent-session-domain.db").read_bytes() == b"neu" * 12
    assert not os.path.lexists(w.quell / "agent-session-domain.db-wal")  # kein Verweis, keine alte WAL
    assert (w.quell / "agent-session-domain.db-wal_alt").read_bytes() == b"alte wal"  # unberuehrt, nicht zurueckbenannt
    j = w.journal()["posten"]["orca-db"]
    assert j["rueck"]["agent-session-domain.db-wal"] == "entfallen" and j["zustand"] == "zurueckgenommen"
    assert w.lauf("zurueck", "--ja-echt") == 0  # nochmal: nichts mehr zu tun


def test_r7_2_absturz_zwischen_rueckbenennung_und_journalzeile(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    assert w.lauf("anwenden", "--ja-echt") == 0
    echt = os.rename

    def danach_absturz(a, b):
        echt(a, b)
        if str(a).endswith(".rueck"):
            raise OSError("Absturz nach der Rueckbenennung")

    monkeypatch.setattr(os, "rename", danach_absturz)
    assert w.lauf("zurueck", "--ja-echt") != 0
    assert w.journal()["posten"]["orca-db"]["rueck"]["agent-session-domain.db"] == "umbenennen_begonnen"
    monkeypatch.setattr(os, "rename", echt)
    assert w.lauf("zurueck", "--ja-echt") == 0
    assert "Sonderfall" not in w.text()
    assert (w.quell / "agent-session-domain.db").read_bytes() == b"d" * 30
    assert w.journal()["posten"]["orca-db"]["zustand"] == "zurueckgenommen"


def test_r7_3_vorhandene_zielwurzel_wird_vor_jeder_kopie_gesichert_und_geprueft(tmp_path):
    w = Welt(tmp_path)
    w.ziel.mkdir(parents=True)  # Wurzel existiert schon (zu offene Rechte)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.rechte_aufrufe == [w.ziel]  # Rechte auch bei vorhandener Wurzel hergestellt


def test_r7_3_rechte_nicht_herstellbar_bricht_vor_der_kopie_ab(tmp_path):
    w = Welt(tmp_path)
    w.ziel.mkdir(parents=True)
    w.rechte_text = "ERBE (I)\nA:(OI)(CI)(F)\nB:(OI)(CI)(F)\nC:(OI)(CI)(F)"
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    assert w.lauf("anwenden", "--ja-echt") != 0
    assert "Rechte" in w.text() and w.kopier_aufrufe == 0 and not list(w.quell.glob("*_alt"))
    w.rechte_text = "A:(OI)(CI)(F)\nB:(OI)(CI)(F)\nC:(OI)(CI)(F)\nD:(OI)(CI)(R)"  # vierter Eintrag
    assert w.lauf("anwenden", "--ja-echt") != 0 and w.kopier_aufrufe == 0



# --- Audit Runde 8 -----------------------------------------------------------------------------------

class _FalschesPopen:
    """Ersatz fuer subprocess.Popen: liefert OEM-Bytes (deutsches Windows, 0x81 = u-Umlaut) wie robocopy; beachtet `text`/`encoding`."""

    ausgabe = b"Datei f\x81r Orca\r\nzweite Zeile\r\n"
    gestartet = []

    def __init__(self, befehl, **kwargs):
        import io
        roh = io.BytesIO(self.ausgabe)
        if kwargs.get("text"):  # wie das echte Popen: Dekodierung nach Locale (cp1252), errors wie angegeben
            self.stdout = io.TextIOWrapper(roh, encoding=kwargs.get("encoding") or "cp1252", errors=kwargs.get("errors", "strict"))
        else:
            self.stdout = roh
        self.beendet = False
        _FalschesPopen.gestartet.append(self)

    def wait(self):
        self.beendet = True
        return 1

    def poll(self):
        return 1 if self.beendet else None

    def kill(self):
        self.beendet = True


def _cp1252_stdout(monkeypatch):
    import io
    import sys
    roh = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(roh, encoding="cp1252", errors="strict"))
    return roh


def test_r8_oem_ausgabe_bricht_den_kopierschritt_nicht_ab(tmp_path, monkeypatch):
    import sys
    _FalschesPopen.gestartet.clear()
    monkeypatch.setattr(ku.subprocess, "Popen", _FalschesPopen)
    roh = _cp1252_stdout(monkeypatch)
    code = ku._kopieren_standard(tmp_path, tmp_path / "z", ["a.db"])
    sys.stdout.flush()
    assert code == 1
    assert b"zweite Zeile" in roh.getvalue() and b"Datei f" in roh.getvalue()
    assert all(p.beendet for p in _FalschesPopen.gestartet)


def test_r8_ausgabefehler_brechen_nicht_ab_und_kind_wird_beendet(tmp_path, monkeypatch):
    import sys

    class Zu:
        def write(self, *a):
            raise OSError("stdout geschlossen")

        def flush(self):
            raise OSError("stdout geschlossen")

    _FalschesPopen.gestartet.clear()
    monkeypatch.setattr(ku.subprocess, "Popen", _FalschesPopen)
    monkeypatch.setattr(sys, "stdout", Zu())
    assert ku._kopieren_standard(tmp_path, tmp_path / "z", ["a.db"]) == 1
    assert all(p.beendet for p in _FalschesPopen.gestartet)


def test_r8_anwenden_mit_cp1252_stdout_und_oem_ausgabe_kommt_bis_fertig(tmp_path, monkeypatch):
    class MitKopie(_FalschesPopen):
        def __init__(self, befehl, **kwargs):
            super().__init__(befehl, **kwargs)
            quelle, ziel = Path(befehl[1]), Path(befehl[2])  # robocopy <quelle> <ziel> <namen...> /Optionen
            ziel.mkdir(parents=True, exist_ok=True)
            for n in (a for a in befehl[3:] if not a.startswith("/")):
                shutil.copy2(quelle / n, ziel / n)

        def wait(self):
            super().wait()
            return 1

    w = Welt(tmp_path, kopieren=ku._kopieren_standard)
    w.datei("X.db", b"B" * 30)
    w.env.posten = [eigener_posten(w, "X.db", name="x")]
    monkeypatch.setattr(ku.subprocess, "Popen", MitKopie)
    _cp1252_stdout(monkeypatch)
    assert w.lauf("anwenden", "--ja-echt") == 0
    assert w.journal()["posten"]["x"]["zustand"] == "fertig"
    assert (w.ziel / "orca" / "X.db").read_bytes() == b"B" * 30


# --- Audit Runde 9 -----------------------------------------------------------------------------------

def test_r9_unvollstaendige_rueck_wird_beiseitegelegt_und_neu_kopiert(tmp_path, monkeypatch):
    w = Welt(tmp_path)
    w.env.posten = [ku.Posten("orca-db", w.quell, ("agent-session-domain.db",))]
    w.datei("agent-session-domain.db", b"d" * 30)
    assert w.lauf("anwenden", "--ja-echt") == 0
    w.datei("agent-session-domain.db-wal", b"nur auf D: " * 5, ordner=w.ziel / "orca")
    echt = shutil.copy2

    def abbruch_mitten_im_kopieren(quelle, ziel):
        if str(ziel).endswith("-wal.rueck"):
            Path(ziel).write_bytes(b"halb")
            raise OSError("Abbruch mitten im Kopieren")
        return echt(quelle, ziel)

    monkeypatch.setattr(shutil, "copy2", abbruch_mitten_im_kopieren)
    assert w.lauf("zurueck", "--ja-echt") != 0
    assert (w.quell / "agent-session-domain.db-wal.rueck").read_bytes() == b"halb"
    monkeypatch.setattr(shutil, "copy2", echt)
    assert w.lauf("zurueck", "--ja-echt") == 0
    assert "Sonderfall" not in w.text()
    assert (w.quell / "agent-session-domain.db-wal").read_bytes() == b"nur auf D: " * 5
    beiseite = list(w.quell.glob("agent-session-domain.db-wal.rueck_unvollstaendig_*"))
    assert len(beiseite) == 1 and beiseite[0].read_bytes() == b"halb"  # nie geloescht
    assert not (w.quell / "agent-session-domain.db-wal.rueck").exists()
    assert w.journal()["posten"]["orca-db"]["zustand"] == "zurueckgenommen"
