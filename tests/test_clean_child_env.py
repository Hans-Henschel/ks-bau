"""Golden-Test — SYS-NEUTRAL-01 Bau-Linie 1a (Env-Scrub).

Friert ein: (1) der Helfer entfernt Secrets / behaelt die Windows-realistische
Allowlist; (2) der LEBENDE Adapter startet seinen Child mit einem gesaeuberten
Env (kein ANTHROPIC_API_KEY / kein config.txt-Key), aber mit PATH.

Umgestellt in W-NEU-ARCHIV-1: Teil (2) haing frueher an
`codex_review_adapter._run_codex`. Dieses Skript ist jetzt archiviert
(`dem Skript-Archiv`). Der geprueft Schutz — `clean_child_env` — ist NICHT
archiviert, sondern lebendig: `cli_adapter._spawn` ruft ihn bei JEDEM Start eines
fremden Modells. Darum wurde der Test auf den lebenden Aufrufer UMGEBAUT statt
mit dem Alt-Adapter geloescht; sonst waere die Abdeckung eines aktiven
Geheimnis-Schutzes still verschwunden.
"""
import os
import subprocess
import sys

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import clean_child_env as cce  # noqa: E402
import cli_adapter as ca  # noqa: E402
from _ort_hilfe import PROBE_ORT  # noqa: E402


# --- Helfer: Allowlist / Secret-Entfernung ---------------------------------

def test_secrets_removed():
    base = {
        "ANTHROPIC_API_KEY": "sk-x", "OPENAI_API_KEY": "sk-y", "FAL_KEY": "z",
        "GOOGLE_API_KEY": "g", "MY_TOKEN": "t", "AWS_SECRET_ACCESS_KEY": "s",
        "PATH": "/usr/bin",
    }
    out = cce.clean_child_env(base=base)
    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "FAL_KEY", "GOOGLE_API_KEY",
              "MY_TOKEN", "AWS_SECRET_ACCESS_KEY"):
        assert k not in out, f"{k} durfte nicht durchgereicht werden"
    assert out.get("PATH") == "/usr/bin"


def test_windows_allowlist_kept():
    base = {k: "v" for k in (
        "PATH", "SystemRoot", "SystemDrive", "COMSPEC", "PATHEXT",
        "TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CODEX_HOME",
        "PYTHONIOENCODING", "LANG", "LC_ALL",
    )}
    out = cce.clean_child_env(base=base)
    missing = [k for k in base if k not in out]
    assert not missing, f"Allowlist-Var(en) verloren: {missing}"


def test_unknown_var_dropped_allowlist_default():
    # Allowlist-Default: was nicht bekannt-harmlos ist, faellt raus.
    assert "RANDOM_UNKNOWN" not in cce.clean_child_env(base={"RANDOM_UNKNOWN": "x"})


def test_prefix_collision_secrets_removed():
    # Codex-Bau-Audit 2026-07-11: LANGCHAIN_API_KEY beginnt mit "LANG", darf aber
    # NICHT durch die Locale-Allowlist rutschen. Denylist als letzte Instanz.
    base = {
        "LANGCHAIN_API_KEY": "sk-LEAK", "LANGSMITH_API_KEY": "sk",
        "LC_MESSAGES_TOKEN": "t", "LANG": "de_DE.UTF-8", "LC_ALL": "C",
    }
    out = cce.clean_child_env(base=base)
    assert "LANGCHAIN_API_KEY" not in out
    assert "LANGSMITH_API_KEY" not in out
    assert "LC_MESSAGES_TOKEN" not in out
    # echte Locale bleibt:
    assert out.get("LANG") == "de_DE.UTF-8"
    assert out.get("LC_ALL") == "C"


def test_keep_cannot_force_secret():
    # keep/extra sind keine Escape-Hatch fuer Secrets (Codex-Befund 3).
    assert "ANTHROPIC_API_KEY" not in cce.clean_child_env(
        base={"ANTHROPIC_API_KEY": "x"}, keep=("ANTHROPIC_API_KEY",))
    assert "OPENAI_API_KEY" not in cce.clean_child_env(
        base={}, extra={"OPENAI_API_KEY": "x"})


def test_keep_allows_non_secret_ks_var():
    # Ein Kindprozess bekommt KS_MAIN_ROOT durchgereicht (Nicht-Secret) — muss erhalten bleiben.
    assert cce.clean_child_env(base={"KS_MAIN_ROOT": PROBE_ORT},
                               keep=("KS_MAIN_ROOT",)).get("KS_MAIN_ROOT") == PROBE_ORT


def test_non_string_values_skipped():
    # Popen-Vertrag: nur str. None/Nicht-str werden uebersprungen, nicht durchgereicht.
    out = cce.clean_child_env(base={"PATH": None, "TEMP": r"C:\t"}, keep=())
    assert "PATH" not in out          # None uebersprungen
    assert out.get("TEMP") == r"C:\t"
    assert all(isinstance(v, str) for v in out.values())


def test_case_insensitive():
    assert "path" in cce.clean_child_env(base={"path": "x"})
    assert "UserProfile" in cce.clean_child_env(base={"UserProfile": "x"})


def test_extra_and_keep():
    assert cce.clean_child_env(base={}, extra={"PYTHONIOENCODING": "utf-8"}) \
        .get("PYTHONIOENCODING") == "utf-8"
    assert "MY_SPECIAL" in cce.clean_child_env(base={"MY_SPECIAL": "1"}, keep=("MY_SPECIAL",))


# --- OpenCode-Ausgabegrenze: exakte oeffentliche Zahlen-Ausnahme -------------

_OC = "OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX"


@pytest.mark.parametrize("wert", ["128000", "1", "64000", "0128000"])
def test_opencode_output_max_positive_decimal_passes_unchanged(wert):
    assert cce.clean_child_env(base={_OC: wert}).get(_OC) == wert


@pytest.mark.parametrize("wert", ["0", "-1", "", " ", "abc", "12.5", "1e5", " 128000",
                                  "128000 ", "²", "١٢", None, 128000, 1.5])
def test_opencode_output_max_invalid_values_blocked(wert):
    assert _OC not in cce.clean_child_env(base={_OC: wert})


@pytest.mark.parametrize("wert", ["0", "000", "0" * 10])
def test_opencode_output_max_zero_variants_blocked(wert):
    assert _OC not in cce.clean_child_env(base={_OC: wert})


def test_opencode_output_max_nul_value_blocked():
    assert _OC not in cce.clean_child_env(base={_OC: "128000\x00"})
    assert _OC not in cce.clean_child_env(base={_OC: "\x00"})


def test_opencode_output_max_overlong_decimal_blocked_fail_closed():
    # Laenge ueber dem Laufzeitlimit fuer int(str): int() wirft ValueError ->
    # Wert wird verworfen statt den Aufrufer crashen zu lassen. Das globale Limit
    # bleibt unveraendert; ist es abgeschaltet (0), gibt es diesen Fall nicht.
    limit = sys.get_int_max_str_digits()
    if limit == 0:
        pytest.skip("int-Stringlimit der Laufzeit abgeschaltet")
    lang = "1" * (limit + 1)
    with pytest.raises(ValueError):
        int(lang)
    assert cce._is_positive_decimal(lang) is False
    assert _OC not in cce.clean_child_env(base={_OC: lang})
    # Gegenprobe: ein Wert genau am Limit bleibt eine gueltige positive Zahl.
    am_limit = "1" * limit
    assert cce.clean_child_env(base={_OC: am_limit}).get(_OC) == am_limit


@pytest.mark.parametrize("name", ["OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX_X",
                                  "XOPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX",
                                  "OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MIN",
                                  "OPENCODE_OUTPUT_TOKEN_MAX", "MAX_TOKENS", "SOME_TOKEN",
                                  "OPENCODE_API_KEY", "GITHUB_TOKEN"])
def test_opencode_output_max_similar_names_stay_blocked(name):
    assert name not in cce.clean_child_env(base={name: "128000"})
    assert name not in cce.clean_child_env(base={name: "128000"}, keep=(name,))


def test_opencode_output_max_no_bypass_via_extra_or_keep():
    assert _OC not in cce.clean_child_env(base={}, extra={_OC: "128000"})
    assert _OC not in cce.clean_child_env(base={_OC: "abc"}, keep=(_OC,))
    assert cce.clean_child_env(base={_OC: "128000", "X_TOKEN": "t"}, keep=("X_TOKEN",)) \
        == {_OC: "128000"}


def test_opencode_output_max_does_not_open_other_secrets():
    out = cce.clean_child_env(base={_OC: "128000", "ANTHROPIC_API_KEY": "k",
                                    "OPENAI_API_KEY": "k", "RANDOM_VAR": "x"})
    assert out == {_OC: "128000"}


# --- Integration: der Child des LEBENDEN Adapters bekommt ein key-freies Env --

class _FakeStrom:
    """Binaerer Strom-Ersatz fuer den inkrementellen _spawn-Vertrag."""

    def __init__(self, stuecke=()):
        self._stuecke = list(stuecke)

    def read(self, n=-1):
        return self._stuecke.pop(0) if self._stuecke else b""

    def write(self, daten):
        return len(daten)

    def flush(self):
        pass

    def close(self):
        pass


class _FakeProc:
    """Prozess-Attrappe.

    ANGEPASST in W-NEU-ADAPTER-ZUSTAND-1: `cli_adapter._spawn` ruft kein
    `communicate()` mehr, sondern liest die Stroeme inkrementell mit (das ist der
    Gegenstand der Welle). Die Attrappe modelliert deshalb Stroeme + `poll()`.
    Die geprueften Zusicherungen sind unveraendert: Env-Scrub + Prompt via stdin.
    """

    returncode = 0

    def __init__(self, *a, **k):
        self.captured_env = k.get("env")
        self.stdin = _FakeStrom()
        self.stdout = _FakeStrom([b"VERDIKT: GO"])
        self.stderr = _FakeStrom()

    def poll(self):
        return 0            # Kind ist bereits fertig

    def wait(self, timeout=None):
        return 0


def test_cli_adapter_spawn_scrubs_env(monkeypatch):
    """`cli_adapter._spawn` muss `env=clean_child_env()` an Popen geben — der
    Child eines fremden Modells darf KEINEN Schluessel erben."""
    captured = {}

    def _fake_popen(*args, **kwargs):
        captured["env"] = kwargs.get("env")
        captured["stdin"] = kwargs.get("stdin")
        return _FakeProc(*args, **kwargs)

    # KS-Env mit einem Geheimnis simulieren (wie config.py es setzt).
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("PATH", os.environ.get("PATH", "/usr/bin"))
    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)

    out, err, rc = ca._spawn(["opencode", "run"], "prompt", 5)

    env = captured["env"]
    assert env is not None, "Popen wurde ohne env= aufgerufen (Env-Scrub fehlt)"
    assert "ANTHROPIC_API_KEY" not in env, "Secret ist an den Modell-Child geleakt!"
    assert "PATH" in env, "PATH muss durchgereicht werden (sonst findet node nichts)"
    # Der Prompt geht via stdin (feed + EOF) — nicht als Positional-Argument,
    # sonst kaeme mehrzeiliger Text verstuemmelt an.
    assert captured["stdin"] is subprocess.PIPE
    assert (out, rc) == ("VERDIKT: GO", 0)


def test_spawn_env_is_not_os_environ(monkeypatch):
    """Gegenprobe: der Test oben wuerde auch bestehen, wenn `clean_child_env`
    schlicht `os.environ` durchreichte und die Testumgebung zufaellig keinen
    Schluessel traegt. Darum zusaetzlich: das uebergebene Env ist nachweislich
    GEFILTERT — eine unbekannte Variable aus `os.environ` darf nicht ankommen."""
    captured = {}

    def _fake_popen(*args, **kwargs):
        captured["env"] = kwargs.get("env")
        return _FakeProc(*args, **kwargs)

    monkeypatch.setenv("KS_RANDOM_UNKNOWN_MARKER", "sichtbar-wenn-ungefiltert")
    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)

    ca._spawn(["opencode", "run"], "prompt", 5)

    assert "KS_RANDOM_UNKNOWN_MARKER" not in captured["env"], \
        "Env wurde ungefiltert durchgereicht (Allowlist greift nicht)"


def test_spawn_passes_opencode_output_max_but_no_secret(monkeypatch):
    captured = {}

    def _fake_popen(*args, **kwargs):
        captured["env"] = kwargs.get("env")
        return _FakeProc(*args, **kwargs)

    monkeypatch.setenv(_OC, "128000")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("SOME_OTHER_TOKEN", "t")
    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)

    ca._spawn(["opencode", "run"], "prompt", 5)

    assert captured["env"].get(_OC) == "128000"
    assert "ANTHROPIC_API_KEY" not in captured["env"]
    assert "SOME_OTHER_TOKEN" not in captured["env"]


def test_spawn_drops_invalid_opencode_output_max(monkeypatch):
    captured = {}

    def _fake_popen(*args, **kwargs):
        captured["env"] = kwargs.get("env")
        return _FakeProc(*args, **kwargs)

    monkeypatch.setenv(_OC, "0")
    monkeypatch.setattr(ca.subprocess, "Popen", _fake_popen)
    ca._spawn(["opencode", "run"], "prompt", 5)
    assert _OC not in captured["env"]


@pytest.mark.parametrize("wert", ["system-ort-probe", "", None])
def test_6051_spawn_reicht_system_ort_ohne_geheimnis_weiter(monkeypatch, wert):
    """Echtes Kind: `KS_SYSTEM_ORT` kommt an (leer/ungesetzt: fehlt), der Schluessel nie."""
    if wert is None:
        monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    else:
        monkeypatch.setenv("KS_SYSTEM_ORT", wert)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    code = ("import os; print(repr(os.environ.get('KS_SYSTEM_ORT')), "
            "repr(os.environ.get('ANTHROPIC_API_KEY')))")

    out, err, rc = ca._spawn([sys.executable, "-c", code], "", 60)

    assert rc == 0, err
    assert out.strip() == "%r None" % (wert or None)


def test_helper_selftest_green():
    assert cce._selftest() == 0


# --- W5 L7: HOME unter POSIX (Benutzer-Hooks mit "$HOME/..."), Windows unveraendert ---

def test_home_kommt_unter_posix_im_kind_an(monkeypatch):
    import types
    import clean_child_env as cce
    monkeypatch.setattr(cce, "os", types.SimpleNamespace(**{**vars(cce.os), "name": "posix"}))
    monkeypatch.setattr(cce, "_konto_home", lambda: None)   # Konto unbestimmbar -> HOME unveraendert
    out = cce.clean_child_env(base={"HOME": "/home/user", "home": "/klein", "ANTHROPIC_API_KEY": "s", "PATH": "/bin"})
    assert out.get("HOME") == "/home/user" and "home" not in out and "ANTHROPIC_API_KEY" not in out


def test_home_bleibt_unter_windows_draussen(monkeypatch):
    import types
    import clean_child_env as cce
    monkeypatch.setattr(cce, "os", types.SimpleNamespace(**{**vars(cce.os), "name": "nt"}))
    assert "HOME" not in cce.clean_child_env(base={"HOME": "/home/user", "PATH": "x"})


# --- #1301 PA-2: echtes Heim (Konto) statt Wegwerf-HOME ---

def test_kind_home_ist_konto_home_statt_fremd_home(monkeypatch, tmp_path):
    """Bei einem Wegwerf-HOME bekommt das Kind das Konto-Heim."""
    import types
    konto = tmp_path / "konto"
    konto.mkdir()
    monkeypatch.setattr(cce, "os", types.SimpleNamespace(**{**vars(cce.os), "name": "posix"}))
    monkeypatch.setattr(cce, "_konto_home", lambda: konto)
    out = cce.clean_child_env(base={"HOME": "/tmp/fremd-home-x", "PATH": "/bin"})
    assert out["HOME"] == str(konto)
    # ohne HOME in der Quelle bleibt das Kind ohne HOME
    assert "HOME" not in cce.clean_child_env(base={"PATH": "/bin"})


def test_env_mit_echtem_home_ersetzt_nur_home(monkeypatch, tmp_path):
    monkeypatch.setattr(cce, "_konto_home", lambda: tmp_path)
    out = cce.env_mit_echtem_home({"HOME": "/tmp/fremd", "FOO": "1"})
    assert out == {"HOME": str(tmp_path), "FOO": "1"}
    monkeypatch.setattr(cce, "_konto_home", lambda: None)
    assert cce.env_mit_echtem_home({"HOME": "/tmp/fremd"}) == {"HOME": "/tmp/fremd"}


@pytest.mark.skipif(os.name == "nt", reason="bewusst: pwd/getuid (Konto-Heim) gibt es nur unter POSIX")
def test_posix_echtes_home_aus_konto_nicht_aus_home(monkeypatch, tmp_path):
    import types
    konto = tmp_path / "konto"
    konto.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "wegwerf"))
    monkeypatch.setitem(sys.modules, "pwd", types.SimpleNamespace(
        getpwuid=lambda uid: types.SimpleNamespace(pw_dir=str(konto))))
    assert cce.echtes_home() == konto
    assert cce.clean_child_env()["HOME"] == str(konto)
    assert cce.env_mit_echtem_home()["HOME"] == str(konto)
    # Konto-Ordner fehlt -> kein Konto-Heim
    monkeypatch.setitem(sys.modules, "pwd", types.SimpleNamespace(
        getpwuid=lambda uid: types.SimpleNamespace(pw_dir=str(tmp_path / "gibtsnicht"))))
    assert cce._konto_home() is None


@pytest.mark.skipif(os.name != "nt", reason="bewusst: Windows-Zusicherung, unter POSIX gilt das Konto-Heim")
def test_windows_echtes_home_unveraendert(monkeypatch):
    from pathlib import Path
    assert cce._konto_home() is None
    assert cce.echtes_home() == Path.home()  # benutzerpfad-ok: nur Vergleichswert, kein Lesen
    base = {"HOME": "/tmp/x", "USERPROFILE": r"C:\Users\user"}  # benutzerpfad-ok: reine Eingabedaten
    assert "HOME" not in cce.clean_child_env(base=base)
    assert cce.env_mit_echtem_home(base) == base


# --- #1301 PA-2: fremde XDG-Basisordner nicht an Pruefer weitergeben ---

@pytest.mark.skipif(os.name == "nt", reason="bewusst: XDG-Behandlung gilt nur unter POSIX")
def test_posix_fremdes_xdg_wird_entfernt_eigenes_bleibt(monkeypatch, tmp_path):
    konto = tmp_path / "konto"
    konto.mkdir()
    monkeypatch.setattr(cce, "_konto_home", lambda: konto)
    base = {
        "HOME": "/tmp/fremd-home-x", "PATH": "/bin",
        "XDG_DATA_HOME": "/tmp/fremd-home-x/.local/share",   # fremd -> weg
        "XDG_CONFIG_HOME": str(konto / ".config"),             # unter Konto-Heim -> bleibt
        "XDG_CACHE_HOME": "relativ/cache",                     # relativ -> weg
        "XDG_STATE_HOME": str(tmp_path / "konto-nebenan"),     # Praefix-Falle -> weg
    }
    for out in (cce.clean_child_env(base=dict(base)), cce.env_mit_echtem_home(dict(base))):
        assert "XDG_DATA_HOME" not in out and "XDG_CACHE_HOME" not in out
        assert "XDG_STATE_HOME" not in out
        assert out["XDG_CONFIG_HOME"] == str(konto / ".config")
        assert out["HOME"] == str(konto)


@pytest.mark.skipif(os.name == "nt", reason="bewusst: Symlink-Pruefung gilt nur unter POSIX (XDG)")
def test_posix_xdg_symlink_im_heim_auf_fremdes_ziel_wird_entfernt(monkeypatch, tmp_path):
    """Ein Symlink unter dem Konto-Heim, der auf einen fremden Ordner zeigt, ist fremd;
    ein echter Unterordner des Heims bleibt."""
    konto = tmp_path / "konto"
    konto.mkdir()
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    (konto / "link").symlink_to(fremd, target_is_directory=True)
    (konto / "echt").mkdir()
    monkeypatch.setattr(cce, "_konto_home", lambda: konto)
    base = {
        "HOME": str(konto), "PATH": "/bin",
        "XDG_DATA_HOME": str(konto / "link"),     # Symlink -> fremd -> weg
        "XDG_CONFIG_HOME": str(konto / "echt"),   # echter Unterordner -> bleibt
    }
    for out in (cce.clean_child_env(base=dict(base)), cce.env_mit_echtem_home(dict(base))):
        assert "XDG_DATA_HOME" not in out
        assert out["XDG_CONFIG_HOME"] == str(konto / "echt")


def test_xdg_windows_unveraendert(monkeypatch):
    import types
    monkeypatch.setattr(cce, "os", types.SimpleNamespace(**{**vars(cce.os), "name": "nt"}))
    assert "XDG_DATA_HOME" not in cce.clean_child_env(base={"XDG_DATA_HOME": "/x", "PATH": "x"})
    assert cce.env_mit_echtem_home({"XDG_DATA_HOME": "/x"}) == {"XDG_DATA_HOME": "/x"}
