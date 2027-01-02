"""SYS-FENSTER-01 E3: Einheiten-Test der Fixture `_fenster_still` (tests/_fenster_schutz.py).

Kein echter Prozess: das Original-`__init__` ist eine Attrappe, die nur ihre Argumente aufzeichnet.
"""
import os
import subprocess

import pytest

import _fenster_schutz

NO_WINDOW = 0x08000000
NEW_GROUP = 0x00000200
DETACHED = 0x00000008
NEW_CONSOLE = 0x00000010

_PARAMS = list(_fenster_schutz.ORIG_POPEN_SIG.parameters)  # ['self', 'args', 'bufsize', ..., 'creationflags', ...]


class _Aufnahme:
    def __init__(self):
        self.aufrufe = []

    def __call__(self, *a, **k):
        self.aufrufe.append((a, k))


def _bauen(nt=True, zaehlen=False):
    original = _Aufnahme()
    return _fenster_schutz.fenster_init_bauen(original, nt, zaehlen), original


def _flags(aufnahme):
    """creationflags des (einzigen) aufgezeichneten Aufrufs, egal ob positional oder Schluesselwort."""
    a, k = aufnahme.aufrufe[-1]
    if "creationflags" in k:
        return k["creationflags"]
    idx = _PARAMS.index("creationflags")
    return a[idx] if len(a) > idx else None


@pytest.fixture
def zaehlung(monkeypatch):
    neu = {"flaglos": [], "unveraendert": []}
    monkeypatch.setattr(_fenster_schutz, "FENSTER_ZAEHLUNG", neu)
    return neu


def test_ohne_flag_wird_no_window_gesetzt():
    init, orig = _bauen()
    init(object(), ["git", "status"])
    assert _flags(orig) == NO_WINDOW


def test_keyword_creationflags_bleibt_erhalten():
    init, orig = _bauen()
    init(object(), ["git"], creationflags=NEW_GROUP)
    assert _flags(orig) == NEW_GROUP | NO_WINDOW


def test_positionales_creationflags_kein_typeerror():
    init, orig = _bauen()
    pos = [None] * (_PARAMS.index("creationflags") - 1)   # ohne self
    pos[0] = ["git"]
    pos.append(NEW_GROUP)
    init(object(), *pos)
    a, k = orig.aufrufe[-1]
    assert "creationflags" not in k
    assert _flags(orig) == NEW_GROUP | NO_WINDOW


@pytest.mark.parametrize("flag", [DETACHED, NEW_CONSOLE])
def test_detached_und_neue_konsole_bleiben_unveraendert_und_werden_gezaehlt(flag, zaehlung):
    init, orig = _bauen()
    init(object(), ["python"], creationflags=flag)
    assert _flags(orig) == flag
    assert len(zaehlung["unveraendert"]) == 1
    assert zaehlung["unveraendert"][0]["programm"] == "python"


def test_startupinfo_bleibt_creationflags_wird_ergaenzt():
    init, orig = _bauen()
    marke = object()
    init(object(), ["git"], startupinfo=marke)
    a, k = orig.aufrufe[-1]
    assert k["startupinfo"] is marke
    assert _flags(orig) == NO_WINDOW


def test_shell_true_bekommt_das_flag():
    init, orig = _bauen()
    init(object(), "echo hallo", shell=True)
    a, k = orig.aufrufe[-1]
    assert k["shell"] is True
    assert _flags(orig) == NO_WINDOW


def test_nicht_windows_ersetzt_nichts():
    class Fake:
        def __init__(self, *a, **k):
            pass
    vorher = Fake.__init__
    gen = _fenster_schutz.fenster_schutz_einrichten(popen=Fake, nt=False)
    next(gen)
    assert Fake.__init__ is vorher
    with pytest.raises(StopIteration):
        next(gen)


def test_schalter_aus_ersetzt_nichts(monkeypatch):
    monkeypatch.setenv("KS_FENSTER_SCHUTZ", "aus")
    monkeypatch.delenv("KS_FENSTER_ZAEHLEN", raising=False)

    class Fake:
        def __init__(self, *a, **k):
            pass
    vorher = Fake.__init__
    gen = _fenster_schutz.fenster_schutz_einrichten(popen=Fake, nt=True)
    next(gen)
    assert Fake.__init__ is vorher
    with pytest.raises(StopIteration):
        next(gen)


def test_einrichten_und_abbau_stellen_das_original_wieder_her(monkeypatch):
    monkeypatch.delenv("KS_FENSTER_SCHUTZ", raising=False)
    monkeypatch.delenv("KS_FENSTER_ZAEHLEN", raising=False)
    aufnahme = []

    class Fake:
        def __init__(self, *a, **k):
            aufnahme.append((a, k))
    vorher = Fake.__init__
    gen = _fenster_schutz.fenster_schutz_einrichten(popen=Fake, nt=True)
    next(gen)
    assert Fake.__init__ is not vorher
    Fake(["git"])
    assert aufnahme[-1][1]["creationflags"] == NO_WINDOW
    with pytest.raises(StopIteration):
        next(gen)
    assert Fake.__init__ is vorher


def test_zaehlmodus_zaehlt_flaglose_und_aendert_nichts(zaehlung):
    init, orig = _bauen(nt=True, zaehlen=True)
    init(object(), ["git", "status"])
    init(object(), ["git", "log"], creationflags=NEW_GROUP)
    assert [e["programm"] for e in zaehlung["flaglos"]] == ["git"]
    a0, k0 = orig.aufrufe[0]
    assert "creationflags" not in k0
    assert _flags(orig) == NEW_GROUP        # zweiter Aufruf unveraendert


def test_wechselwirkung_mit_aeusserem_patch_ohne_signatur():
    """Aeusserer Patch mit `*a, **k` (wie `_gitleaks_startzaehler`) um den Fenster-Patch: positionales
    `creationflags` -> kein TypeError, Flag gesetzt, der aeussere Patch sieht die Argumente unveraendert."""
    innen, orig = _bauen()
    gesehen = []

    def aussen(self, *a, **k):
        gesehen.append((a, k))
        return innen(self, *a, **k)

    pos = [None] * (_PARAMS.index("creationflags") - 1)
    pos[0] = ["git"]
    pos.append(0)
    aussen(object(), *pos)
    assert gesehen[0][0][-1] == 0             # unveraendert (kein Flag vor dem aeusseren Patch)
    assert _flags(orig) == NO_WINDOW


@pytest.mark.skipif(os.name != "nt" or os.environ.get("KS_FENSTER_SCHUTZ") == "aus"
                    or os.environ.get("KS_FENSTER_ZAEHLEN") == "1",
                    reason="Kette nur bei aktivem Schutz unter Windows")
def test_reihenfolge_fenster_innen_gitleaks_aussen_in_der_echten_sitzung():
    """Mechanisch erzwungen: `_gitleaks_startzaehler` fordert `_fenster_still` an, also steht der
    Fenster-Patch direkt um das Original (innen) und der gitleaks-Zaehler darum (aussen)."""
    aussen = subprocess.Popen.__init__
    assert aussen.__qualname__.startswith("_gitleaks_startzaehler"), aussen.__qualname__
    eingeschlossen = [c.cell_contents for c in (aussen.__closure__ or ())
                      if callable(c.cell_contents)]
    innen = [f for f in eingeschlossen if getattr(f, "__qualname__", "").startswith("fenster_init_bauen")]
    assert len(innen) == 1
