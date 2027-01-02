"""SYS-PCLAST-01 W8 E1-E4: Ablage-Hilfe, Modell-Zwischenspeicher, gitleaks-Attrappe, `_pid_alive`.

Beispiele des Plans: 3 und 8 (Ablage, Modell-Liste), 4 (gitleaks), 5 (`_pid_alive`). Die Merker-Tests
der Nachlese (Beispiele 1, 2, 8) stehen in `tests/test_langfuse_bewertung.py` (`test_w8e1_*`).
"""
import json
import os
import secrets
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import ablage_zustand as az  # noqa: E402
import model_registry as mr  # noqa: E402
import prozess_kennung as pk  # noqa: E402
import test_schlank_w3_landen as _landen  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (Popen/git/gitleaks); geprueft wird gerade das Verhalten ueber die Prozessgrenze (gleichzeitiges Schreiben, echter Start-Zaehler)",
    zustaendig="SYS-PCLAST-01 #1864",
)

welt = _landen.welt                       # Fixture: Git-Welt mit `env` (wie die Nachbar-Tests)


# --- Ablage-Hilfe (E1/E2, Beispiel 8) ---------------------------------------------------------------

def test_ablage_lesen_schreiben_und_leer_bei_fehlender_oder_kaputter_datei():
    assert az.lies("x.json") == {}
    assert az.aendere("x.json", lambda a: {**a, "k": {"t": 1}}) is True
    assert az.lies("x.json") == {"k": {"t": 1}}
    Path(az.pfad("x.json")).write_text("{kaputt", encoding="utf-8")
    assert az.lies("x.json") == {}
    Path(az.pfad("x.json")).write_text('{"schema": 1, "eintraege": [1]}', encoding="utf-8")
    assert az.lies("x.json") == {}


def test_kaputte_datei_meldet_eine_zeile_fehlende_datei_bleibt_still(capsys):
    """Beispiel 8: kaputte/falsch geformte Datei -> leer + Meldezeile; fehlende Datei -> still."""
    assert az.lies("fehlt.json") == {}
    assert capsys.readouterr().err == ""
    Path(az.pfad("y.json")).parent.mkdir(parents=True, exist_ok=True)
    Path(az.pfad("y.json")).write_text("{kaputt", encoding="utf-8")
    assert az.lies("y.json") == {}
    zeilen = capsys.readouterr().err.strip().splitlines()
    assert len(zeilen) == 1 and "y.json" in zeilen[0] and "[ablage]" in zeilen[0]
    Path(az.pfad("y.json")).write_bytes(b"\xff\xfe\x00")
    assert az.lies("y.json") == {}
    assert len(capsys.readouterr().err.strip().splitlines()) == 1
    Path(az.pfad("y.json")).write_text('{"schema": 1, "eintraege": [1]}', encoding="utf-8")
    assert az.lies("y.json") == {}
    assert len(capsys.readouterr().err.strip().splitlines()) == 1
    meldungen = []
    Path(az.pfad("y.json")).write_text("{kaputt", encoding="utf-8")
    assert az.lies("y.json", melder=meldungen.append) == {} and len(meldungen) == 1


_ARBEITER = r"""
import os, sys, time
sys.path.insert(0, sys.argv[1])
import ablage_zustand as az
start, name, key = sys.argv[2], sys.argv[3], sys.argv[4]
while not os.path.exists(start):
    time.sleep(0.005)
ok = az.aendere(name, lambda a: {**a, key: {"t": 1}})
sys.exit(0 if ok else 3)
"""


@pytest.mark.parametrize("name", ["nachlese_merker.json", "opencode_modelle.json"])
def test_zwei_prozesse_schreiben_gleichzeitig_beide_eintraege_kein_rest(tmp_path, name):
    start = tmp_path / "los"
    kinder = [subprocess.Popen([sys.executable, "-c", _ARBEITER, str(_WURZEL / "scripts"), str(start),
                                name, key], env=dict(os.environ), stderr=subprocess.PIPE)
              for key in ("a", "b")]
    start.write_text("go", encoding="utf-8")
    for k in kinder:
        k.wait(timeout=60)
        assert k.returncode == 0, k.stderr.read().decode("utf-8", "replace")
    assert sorted(az.lies(name)) == ["a", "b"]       # Lesen-Aendern-Schreiben serialisiert, kein Lost Update
    json.loads(Path(az.pfad(name)).read_text(encoding="utf-8"))   # gueltiger Stand
    assert not [p for p in Path(az.ordner()).iterdir() if p.suffix == ".tmp"]


def test_austausch_scheitert_eine_zeile_kein_rest(monkeypatch):
    meldungen = []

    def verweigert(quelle, ziel):
        raise PermissionError("Leser haelt die Datei offen")
    monkeypatch.setattr(az.os, "replace", verweigert)
    assert az.aendere("y.json", lambda a: {"k": 1}, melder=meldungen.append) is False
    assert len(meldungen) == 1 and "nicht geschrieben" in meldungen[0]
    assert not [p for p in Path(az.ordner()).iterdir() if p.suffix == ".tmp"]
    assert az.lies("y.json") == {}


def test_schloss_nicht_zu_bekommen_nichts_geschrieben_eine_zeile(monkeypatch):
    import pruefer_rotation as rot

    class KeinSchloss:
        hat = False

        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *e):
            return False
    monkeypatch.setattr(rot, "_Schloss", KeinSchloss)
    meldungen = []
    assert az.aendere("z.json", lambda a: {"k": 1}, melder=meldungen.append) is False
    assert len(meldungen) == 1 and "Schloss" in meldungen[0] and "5.0" in meldungen[0]
    assert az.lies("z.json") == {}


def _attrappe_schloss(enter_fehler=None, exit_fehler=None):
    class Schloss:
        hat = True

        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            if enter_fehler:
                raise enter_fehler
            return self

        def __exit__(self, *e):
            if exit_fehler:
                raise exit_fehler
            return False
    return Schloss


def test_schloss_exit_wirft_oserror_kein_abbruch_eine_zeile(monkeypatch):
    import pruefer_rotation as rot
    monkeypatch.setattr(rot, "_Schloss", _attrappe_schloss(exit_fehler=OSError("Entsperren")))
    meldungen = []
    assert az.aendere("e.json", lambda a: {"k": 1}, melder=meldungen.append) is True
    assert len(meldungen) == 1 and "freigegeben" in meldungen[0]


def test_schloss_enter_wirft_kein_abbruch_nichts_geschrieben_eine_zeile(monkeypatch):
    import pruefer_rotation as rot
    for fehler in (OSError("Datei"), TimeoutError("Frist")):
        monkeypatch.setattr(rot, "_Schloss", _attrappe_schloss(enter_fehler=fehler))
        meldungen = []
        assert az.aendere("f.json", lambda a: {"k": 1}, melder=meldungen.append) is False
        assert len(meldungen) == 1 and "betretbar" in meldungen[0]
    assert az.lies("f.json") == {}


def test_programmfehler_in_funktion_wird_nicht_verschluckt(monkeypatch):
    import pruefer_rotation as rot
    monkeypatch.setattr(rot, "_Schloss", _attrappe_schloss(exit_fehler=OSError("x")))

    def kaputt(a):
        raise KeyError("Programmfehler")
    with pytest.raises(KeyError):
        az.aendere("g.json", kaputt, melder=lambda z: None)


# --- E2: Modell-Liste (Beispiele 3, 8) ----------------------------------------------------------------

@pytest.fixture
def register_sauber():
    mr.cache_leeren()
    yield
    mr._CACHE.clear()
    mr._ABLAGE_UEBERSPRUNGEN = False


class Runner:
    def __init__(self, text="a/m1\nb/m2\n", fehler=None):
        self.text, self.fehler, self.n = text, fehler, 0

    def __call__(self):
        self.n += 1
        if self.fehler:
            raise self.fehler
        return self.text


_KINDER_LAUF = r"""
import sys
sys.path.insert(0, sys.argv[1])
import model_registry as mr
liste, quelle = mr.opencode_modelle()
print(quelle, ",".join(liste or []))
"""


def _opencode_attrappe(ordner):
    """Zaehler-Attrappe fuer `opencode models` (Systemgrenze Fremd-CLI): haengt je Start eine Zeile an
    die Datei aus `KS_OC_ZAEHLER`; Exit steuert `KS_OC_EXIT`."""
    fake = ordner / "opencode_fake.py"
    fake.write_text(
        "import os, sys\n"
        "assert sys.argv[1:] == ['models']\n"
        "open(os.environ['KS_OC_ZAEHLER'], 'a').write('x\\n')\n"
        "if os.environ.get('KS_OC_EXIT', '0') != '0':\n"
        "    sys.exit(int(os.environ['KS_OC_EXIT']))\n"
        "print('a/m1'); print('b/m2')\n", encoding="utf-8")
    bin_ordner = ordner / "oc_bin"
    bin_ordner.mkdir()
    if os.name == "nt":
        (bin_ordner / "opencode.cmd").write_text(
            '@"%s" "%s" %%*\n' % (sys.executable, fake), encoding="utf-8")
    else:
        w = bin_ordner / "opencode"
        w.write_text('#!%s\n%s' % (sys.executable, fake.read_text(encoding="utf-8")), encoding="utf-8")
        w.chmod(0o755)
    return bin_ordner


def _kind_lauf(env):
    return subprocess.run([sys.executable, "-c", _KINDER_LAUF, str(_WURZEL / "scripts")], env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def test_zwei_echte_programme_ein_opencode_start_und_ausfall_speichert_nichts(tmp_path):
    zaehler = tmp_path / "zaehler.txt"
    env = dict(os.environ, KS_ABLAGE_ORDNER=str(tmp_path / "ablage"), KS_OC_ZAEHLER=str(zaehler),
               PATH=str(_opencode_attrappe(tmp_path)) + os.pathsep + os.environ["PATH"],
               PYTHONIOENCODING="utf-8")
    env.pop(mr.MODELLE_ABLAGE_AUS_ENV, None)
    for _ in range(2):                                 # zwei getrennte Python-Prozesse nacheinander
        p = _kind_lauf(env)
        assert p.returncode == 0 and p.stdout.strip() == "registry a/m1,b/m2", p.stdout + p.stderr
    assert zaehler.read_text(encoding="utf-8").count("x") == 1
    # Ausfall: opencode scheitert, frischer Ablage-Ordner - Meldung, keine Liste gespeichert
    env2 = dict(env, KS_ABLAGE_ORDNER=str(tmp_path / "ablage2"), KS_OC_EXIT="5")
    p = _kind_lauf(env2)
    assert p.stdout.strip() == "None" and "REGISTRY-AUSFALL" in p.stderr, p.stdout + p.stderr
    assert not (tmp_path / "ablage2" / mr.MODELLE_ABLAGE_DATEI).exists()


def test_abgelaufene_liste_wird_neu_geholt(register_sauber):
    runner = Runner()
    mr.opencode_modelle(runner=runner)
    datei = Path(az.pfad(mr.MODELLE_ABLAGE_DATEI))
    roh = json.loads(datei.read_text(encoding="utf-8"))
    roh["eintraege"]["opencode"]["t"] -= mr.MODELLE_HALTEDAUER_S + 1
    datei.write_text(json.dumps(roh), encoding="utf-8")
    mr._CACHE.clear()
    mr.opencode_modelle(runner=runner)
    assert runner.n == 2


def test_ausfall_meldet_registry_ausfall_und_speichert_nichts(register_sauber):
    meldungen = []
    assert mr.opencode_modelle(runner=Runner(fehler=RuntimeError("nicht erreichbar")),
                               melder=meldungen.append) == (None, None)
    assert any("REGISTRY-AUSFALL" in m for m in meldungen)
    assert az.lies(mr.MODELLE_ABLAGE_DATEI) == {}
    mr._CACHE.clear()
    assert mr.opencode_modelle(runner=Runner(text="\n \n"), melder=meldungen.append) == (None, None)
    assert az.lies(mr.MODELLE_ABLAGE_DATEI) == {}


def test_kaputte_oder_leere_ablage_wird_ignoriert(register_sauber):
    datei = Path(az.pfad(mr.MODELLE_ABLAGE_DATEI))
    datei.parent.mkdir(parents=True, exist_ok=True)
    runner = Runner()
    for inhalt in ("{halb", json.dumps({"schema": 1, "eintraege": {"opencode": {"liste": [], "t": time.time()}}}),
                   json.dumps({"schema": 1, "eintraege": {"opencode": {"liste": [1], "t": time.time()}}})):
        datei.write_text(inhalt, encoding="utf-8")
        mr._CACHE.clear()
        before = runner.n
        assert mr.opencode_modelle(runner=runner)[1] == "registry"
        assert runner.n == before + 1


def test_umgebungsschalter_und_cache_leeren_umgehen_die_ablage(register_sauber, monkeypatch):
    runner = Runner()
    mr.opencode_modelle(runner=runner)                 # Prozessspeicher bleibt gefuellt (kein Leeren)
    monkeypatch.setenv(mr.MODELLE_ABLAGE_AUS_ENV, "1")
    mr.opencode_modelle(runner=runner)
    assert runner.n == 2
    monkeypatch.delenv(mr.MODELLE_ABLAGE_AUS_ENV)
    mr.opencode_modelle(runner=runner, cache=True)     # Ablage noch gueltig
    mr.cache_leeren()
    assert az.lies(mr.MODELLE_ABLAGE_DATEI) == {}
    mr.opencode_modelle(runner=runner)
    assert runner.n == 3


# --- E3: gitleaks (Beispiel 4) -------------------------------------------------------------------------

@pytest.fixture
def echtes_gitleaks():
    from _werkzeug_probe import erste_startbare, liegt_im_benutzerprofil, skip_ohne_werkzeug
    kandidat = shutil.which("gitleaks")
    if kandidat is None:
        skip_ohne_werkzeug("gitleaks", grund="nicht gefunden - die Pflichtpruefung im PR bleibt Job `gitleaks`")
    if liegt_im_benutzerprofil(kandidat) and (
        os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("KS_NUR_LOKAL") == "1"
    ):
        pytest.skip(f"bewusst: nur_lokal Konto-gitleaks: {kandidat}")
    echt, grund = erste_startbare((kandidat,))
    if echt is None:
        skip_ohne_werkzeug("gitleaks", grund=grund + " - die Pflichtpruefung im PR bleibt Job `gitleaks`")
    return echt


@pytest.mark.echt_gitleaks
def test_echtes_gitleaks_findet_eingeschleustes_geheimnis(tmp_path, gitleaks_echt_starts, echtes_gitleaks):
    import ticket_sitzung as ts
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q", str(tmp_path)], check=True, timeout=120)
    # zur Laufzeit zusammengesetzt, damit die Quelle selbst kein Geheimnis traegt
    zeichen = string.ascii_letters + string.digits
    geheimnis = "gh" + "p_" + "".join(secrets.choice(zeichen) for _ in range(36))
    (tmp_path / "konfig.txt").write_text("token = %s\n" % geheimnis, encoding="utf-8")
    subprocess.run([*git, "-C", str(tmp_path), "add", "."], check=True, timeout=120)
    subprocess.run([*git, "-C", str(tmp_path), "commit", "-q", "-m", "x"], check=True, timeout=120)
    vorher = gitleaks_echt_starts()
    meldungen = list(ts._gitleaks_pruefen(tmp_path, "HEAD", {}))
    assert gitleaks_echt_starts() - vorher == 1               # genau ein echter Start (Zaehler am Prozessstart)
    assert any(m.startswith("gitleaks Fund:") for m in meldungen), meldungen


def test_welt_ohne_marke_bekommt_attrappe_und_keinen_echten_start(welt, gitleaks_echt_starts):
    vorher = gitleaks_echt_starts()
    assert Path(welt["env"]["PATH"].split(os.pathsep)[0]).name == "gitleaks_bin"
    p = subprocess.run(["gitleaks", "git", "--redact", "--exit-code", "3", "--report-path",
                        str(welt["tmp"] / "b.json")], env=welt["env"], capture_output=True, text=True,
                       shell=(os.name == "nt"), timeout=120)
    assert p.returncode == 0 and "DARF_NICHT_ERSCHEINEN" in p.stdout
    assert gitleaks_echt_starts() == vorher                   # Attrappe zaehlt nicht


# --- E4: _pid_alive ohne tasklist (Beispiel 5) ----------------------------------------------------------

pytestmark_nt = pytest.mark.skipif(os.name != "nt", reason="Windows-Zweig von _pid_alive")


class _KeinStart:
    """Aufrufzaehler am Prozessstart: jeder Start waere ein Fehler."""

    def __init__(self, monkeypatch):
        self.starts = []
        namen = ("run", "Popen", "check_output", "check_call", "call")
        stub = SimpleNamespace(**{n: (lambda *a, _n=n, **k: self.starts.append((_n, a))) for n in namen})
        monkeypatch.setattr(pk, "subprocess", stub)      # nur im Modul `prozess_kennung`


def _beenden_mit(code):
    p = subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(%d)" % code])
    p.wait(timeout=60)
    return p


@pytestmark_nt
def test_pid_alive_lebend_beendet_ungueltig_ohne_tasklist(monkeypatch):
    kind = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        zaehler = _KeinStart(monkeypatch)
        assert pk._pid_alive(kind.pid) is True
        assert pk._pid_alive(os.getpid()) is True
        kind.kill()
        kind.wait(timeout=60)
        assert pk._pid_alive(kind.pid) is False               # Zustand am Griff: signalisiert
        assert pk._pid_alive(0) is False and pk._pid_alive(-5) is False
        assert pk._pid_alive("12") is False
        assert zaehler.starts == []                           # nie ein Prozessstart, auch kein tasklist
    finally:
        kind.kill()


@pytestmark_nt
def test_pid_alive_nie_gelebte_nummer_ist_false_annahme_87():
    kind = _beenden_mit(0)
    pid = kind.pid
    del kind                                                  # Griff des Popen-Objekts freigeben
    import gc
    gc.collect()
    assert pk._pid_alive(pid) is False


@pytestmark_nt
def test_pid_alive_exit_code_259_gilt_als_beendet():
    kind = _beenden_mit(259)
    assert kind.returncode == 259
    assert pk._pid_alive(kind.pid) is False                   # nicht der Exit-Code, der Zustand zaehlt


@pytestmark_nt
def test_pid_alive_windows_zugriff_scheitert_ist_none_nie_false(monkeypatch):
    def kaputt(pid, zugriff=None):
        raise OSError("Windows-Zugriff gescheitert")
    monkeypatch.setattr(pk, "_win_handle", kaputt)
    assert pk._pid_alive(os.getpid()) is None

    def api_mit_fehler(code):
        return {"c": SimpleNamespace(get_last_error=lambda: code), "k": SimpleNamespace()}
    monkeypatch.setattr(pk, "_win_handle", lambda pid, zugriff=None: None)
    monkeypatch.setattr(pk, "_win_api", lambda: api_mit_fehler(5))     # Zugriff verweigert
    assert pk._pid_alive(os.getpid()) is None
    monkeypatch.setattr(pk, "_win_api", lambda: api_mit_fehler(87))    # Prozess existiert nicht
    assert pk._pid_alive(os.getpid()) is False


@pytestmark_nt
def test_pid_alive_unerwartete_wait_antwort_ist_none(monkeypatch):
    k = SimpleNamespace(WaitForSingleObject=lambda h, t: 0xFFFFFFFF, CloseHandle=lambda h: 1)
    monkeypatch.setattr(pk, "_win_api", lambda: {"c": SimpleNamespace(get_last_error=lambda: 0), "k": k})
    monkeypatch.setattr(pk, "_win_handle", lambda pid, zugriff=None: 1234)
    assert pk._pid_alive(os.getpid()) is None


def test_cache_leeren_scheitert_dann_frischer_abruf_statt_alter_liste(register_sauber, monkeypatch):
    runner = Runner()
    mr.opencode_modelle(runner=runner)                       # gueltige Liste in der Ablage
    assert runner.n == 1
    with monkeypatch.context() as m:                         # nur die Attrappe zuruecknehmen, nie KS_ABLAGE_ORDNER
        m.setattr(az, "aendere", lambda *a, **k: False)      # Leeren scheitert (Schloss/Schreiben)
        mr.cache_leeren()
        assert mr.MODELLE_ABLAGE_DATEI and az.lies(mr.MODELLE_ABLAGE_DATEI)   # alte Liste liegt noch da
        mr.opencode_modelle(runner=runner)
        assert runner.n == 2                                 # frischer Abruf, nicht die alte Liste
    mr._CACHE.clear()
    mr.opencode_modelle(runner=runner)                       # Marke noch gesetzt -> frisch, Speichern gelingt
    assert runner.n == 3
    mr._CACHE.clear()
    mr.opencode_modelle(runner=runner)                       # Marke weg -> Ablage wieder gueltig
    assert runner.n == 3
