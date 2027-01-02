#!/usr/bin/env python3
"""clean_child_env — geteilter Helfer: gesaeubertes Env fuer Kindprozesse.

SYS-NEUTRAL-01 Bau-Linie 1a (Env-Scrub, [DESIGN Rev.4] K-Rev4-3/-4).

Problem: KS laedt seine App-Keys in ``os.environ`` — heute aus Benutzer-
Umgebungsvariablen (``LANGFUSE_*``, ``ANTHROPIC_API_KEY`` u.a.); die fruehere
Quelle ``config.txt`` ist laut Hans (2026-12-18) laengst geloescht. Ein Router-Kindprozess
(heute
``codex`` in ``codex_review_adapter``), der per ``Popen`` OHNE ``env=`` startet,
erbt damit das volle ``os.environ`` inkl. dieser Keys und kann sie ueber seinen
eigenen Env-Block / Netz abfliessen lassen (K-Rev4-4-(b)).

Loesung — ZWEI Linien (default-deny):
  1. ALLOWLIST: das Kind bekommt nur bekannt-harmlose Variablen (Windows-Konsole
     + node/npm-CLI-Grundbedarf). Allowlist statt Blacklist, weil eine Blacklist
     neue Key-Namen uebersieht.
  2. SECRET-DENYLIST als LETZTE Instanz: was nach Allowlist + ``extra``/``keep``
     uebrig bleibt, wird nochmal gegen Secret-Muster (KEY/TOKEN/SECRET/PASSWORD/
     CREDENTIAL) geprueft und geworfen. Das faengt (a) Prefix-Kollisionen ab
     (``LANGCHAIN_API_KEY`` beginnt mit ``LANG`` — Codex-Bau-Audit 2026-07-11)
     UND (b) macht ``extra``/``keep`` unfaehig, versehentlich ein Secret
     durchzureichen (ein Aufrufer kann kein ``keep=("ANTHROPIC_API_KEY",)`` erzwingen).

Windows-realistische Basis (Codex-Pre-Welle 2026-07-11, empirisch gemessen):
  * ohne ``PATH`` scheitert ``codex.cmd`` (node nicht auffindbar);
  * ohne ``USERPROFILE``/``CODEX_HOME`` findet ``codex doctor`` seine gespeicherte
    Auth (``~/.codex/auth.json``) nicht.
codex braucht KEINEN Modell-Key aus dem Env (nutzt die gespeicherte CLI-Auth).

REST-KANAELE (ehrlich, keine stillen Limits):
  * Datei-Direkt-Lesen: laeuft das Kind im Repo-cwd, kann es ``.env``
    weiterhin DIREKT lesen — das schliesst erst Bau-Linie 1b (OS-User/ACL).
  * Proxy: ``HTTP_PROXY``/``HTTPS_PROXY``/``NO_PROXY`` sind BEWUSST NICHT
    allowlisted — sie koennen Credentials tragen. Auf dieser Maschine kein Proxy
    (Live-Smoke gruen). Laeuft KS je hinter einem Corporate-Proxy, muss der
    Proxy-Host (ohne Cred-Anteil) explizit als ``keep=`` durchgereicht werden.
"""
import os
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# --- Linie 1: Allowlist (nicht-geheime Windows/CLI-Grundvars, case-insensitiv) ---
_ALLOW_UPPER = frozenset({
    # Prozess-/Shell-Grundlage
    "PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PATHEXT",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER",
    "PROCESSOR_LEVEL", "PROCESSOR_REVISION", "OS",
    # Programm-Pfade (npm/node-Postinstall, Tool-Discovery)
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "PROGRAMW6432",
    # Benutzer-Identitaet (harmlos, manche Tools erwarten sie)
    "USERNAME", "USERDOMAIN",
    # Temp
    "TEMP", "TMP",
    # Profil/Home — codex-Auth (~/.codex/auth.json) braucht USERPROFILE oder CODEX_HOME
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA",
    "CODEX_HOME",
    # Python-IO (harmlos; von einigen Kind-Skripten genutzt)
    "PYTHONIOENCODING", "PYTEST_CURRENT_TEST",
    # Locale (exakt; Prefix nur fuer LC_ unten — NICHT LANG-startswith, sonst
    # rutscht LANGCHAIN_API_KEY durch)
    "LANG", "LANGUAGE",
})

# POSIX: ``HOME`` (exakter Name). Ohne HOME loest ein Benutzer-Hook wie
# ``"$HOME/.amux/hooks/..."`` zu ``/.amux/...`` auf und bricht jeden Lese-Zugriff des
# Pruefers ab (W5 L7, gemessen). Unter Windows bleibt die Allowlist unveraendert
# (USERPROFILE); ``HOME`` ist kein Secret-Muster.
# XDG-Basisordner (#1301 PA-2, gemessen): opencode liest Anmeldung/Katalog aus
# ``$XDG_DATA_HOME/opencode``; zeigt ``XDG_DATA_HOME`` auf einen Wegwerf-Ordner,
# fehlen alle ``openai/*``-Ziele. Darum: liegt der Wert unter ``echtes_home()``, bleibt er;
# sonst (fremd oder relativ) wird er entfernt und es gelten die Standardorte unter dem
# echten Home. Nur POSIX; Windows unveraendert.
_XDG_BASIS = ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")
_ALLOW_POSIX_EXAKT = frozenset({"HOME", *_XDG_BASIS})

_ALLOW_PREFIX = ("LC_",)  # LC_ALL, LC_CTYPE, ... (echte Locale)


def _konto_home():
    """Heim-Ordner laut Benutzerkonto (POSIX ``pwd.getpwuid(os.getuid()).pw_dir``) als
    ``Path`` — oder ``None`` (Windows, Konto nicht lesbar, Ordner fehlt).

    Grund (Ticket #1301, PA-2): Ein Worker kann als der echte Benutzer mit
    ``HOME`` auf einem Wegwerf-Ordner je Lauf starten. Dort fehlen CLI-Anmeldungen
    (``~/.local/share/opencode``), Katalog (``~/.cache/opencode``) und Zugangslisten. Das
    Konto-Heim ist unabhaengig von ``HOME`` und zeigt auf die echte Anmeldung — dasselbe
    Heim, das ein Programm ohne ``HOME`` selbst faende. Windows: immer ``None``."""
    if os.name == "nt":
        return None
    try:
        import pwd
        heim = pwd.getpwuid(os.getuid()).pw_dir
    except (ImportError, AttributeError, KeyError, OSError):
        return None
    if not heim:
        return None
    pfad = Path(heim)
    try:
        return pfad if pfad.is_dir() else None
    except OSError:
        return None


def echtes_home():
    """Das echte Heim des Benutzers fuer KS-Werkzeuge: unter POSIX das Konto-Heim (nicht
    das ``HOME`` der Umgebung, das auf einen Wegwerf-Ordner zeigen kann), sonst
    ``Path.home()``. Windows: unveraendert ``Path.home()``. Es gibt keine eigene
    Umgebungsvariable dafuer — wer ein anderes Heim will, setzt es im Benutzerkonto."""
    return _konto_home() or Path.home()


def _unter_heim(wert, heim):
    """True, wenn ``wert`` ein absoluter Pfad ist, dessen echtes Ziel gleich ``heim`` ist oder
    darunter liegt. Beide Seiten gehen ueber ``os.path.realpath``: ein Symlink im Heim, der auf
    einen fremden Ordner zeigt, zaehlt als fremd (#1301 Audit)."""
    if not isinstance(wert, str) or not wert:
        return False
    try:
        if not os.path.isabs(wert):
            return False
        w = os.path.normcase(os.path.realpath(wert))
        h = os.path.normcase(os.path.realpath(str(heim)))
        return w == h or w.startswith(h.rstrip(os.sep) + os.sep)
    except (ValueError, OSError):
        return False


def _fremde_xdg_entfernen(out):
    """POSIX: entfernt XDG-Basisordner aus ``out`` (in place), die nicht unter dem echten
    Home liegen. Gross-/Kleinschreibung der Namen wird nicht gedeutet (POSIX exakt)."""
    if os.name == "nt":
        return
    heim = echtes_home()
    for name in _XDG_BASIS:
        if name in out and not _unter_heim(out[name], heim):
            del out[name]


def env_mit_echtem_home(env=None):
    """Kopie von ``env`` (Default ``os.environ``). Windows: unveraenderte Kopie. POSIX: ``HOME``
    wird durch das Konto-Heim ersetzt, nur wenn es bestimmbar ist; sonst bleibt ``HOME`` stehen.
    Fremde ``XDG_*_HOME`` (nicht unter dem echten Home) werden unter POSIX in jedem Fall entfernt;
    ist das Konto-Heim unbestimmbar, gilt als Massstab ``echtes_home()`` (Fallback ``Path.home()``).
    Fuer Kindprogramme, die OHNE ``clean_child_env`` starten (z. B. ``opencode models``)."""
    out = dict(os.environ if env is None else env)
    heim = _konto_home()
    if heim is not None:
        out["HOME"] = str(heim)
    _fremde_xdg_entfernen(out)
    return out

# --- Linie 2: Secret-Denylist (letzte Instanz, greift NACH allow/extra/keep) ---
# Absichtlich aggressiv: alles mit diesen Mustern faellt, egal wie es reinkam.
# Kein Allowlist-Mitglied enthaelt eines dieser Muster (geprueft) -> kein Fehlwurf.
_SECRET_RE = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL", re.IGNORECASE)


# Einzige benannte Ausnahme von Linie 2: OpenCode-Ausgabegrenze (oeffentliche
# Zahlen-Einstellung, kein Secret; OpenCode v1.19.0 effect/runtime-flags.ts
# validiert sie als positive Ganzzahl). Der Name enthaelt "TOKEN" und wuerde sonst
# von _SECRET_RE geworfen. Greift NUR fuer den exakten Namen, NUR aus ``base``
# (nie ueber ``extra``/``keep``) und NUR bei positivem Dezimalwert; der Wert
# wird unveraendert uebernommen, KS setzt keinen Default.
_PUBLIC_NUMERIC_SETTING = "OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX"


def _is_positive_decimal(v):
    if not (isinstance(v, str) and v.isascii() and v.isdigit()):
        return False
    try:
        return int(v) > 0
    except ValueError:
        # Python-Laufzeitgrenze fuer Dezimal-Strings (sys.get_int_max_str_digits):
        # ein extrem langer Wert ist keine verwertbare Zahl -> fail-closed verwerfen.
        return False


def _allowed_by_allowlist(name, extra_upper):
    up = name.upper()
    if os.name != "nt" and name in _ALLOW_POSIX_EXAKT:
        return True
    if up in _ALLOW_UPPER or up in extra_upper:
        return True
    return any(up.startswith(p) for p in _ALLOW_PREFIX)


def clean_child_env(base=None, extra=None, keep=None):
    """Baue ein gesaeubertes Env-Dict fuer einen Kindprozess (default-deny).

    base:  Quelle (Default ``os.environ``).
    extra: zusaetzliche name->value Paare, die IMMER gesetzt werden (z.B.
           ``{"PYTHONIOENCODING": "utf-8"}``) — nach der Allowlist angewandt.
    keep:  zusaetzliche erlaubte Variablennamen (case-insensitiv) fuer belegte
           Nicht-Secret-Sonderfaelle (z.B. ``KS_MAIN_ROOT``). Kann KEIN Secret
           erzwingen — die Denylist wirft es trotzdem.

    Rueckgabe: dict[str, str] — nur Allowlist/keep/extra MINUS Secret-Muster.
    Werte, die keine str sind (z.B. None), werden uebersprungen (Popen-Vertrag).
    """
    src = os.environ if base is None else base
    extra_upper = {k.upper() for k in (keep or ())}
    out = {}

    def _put(k, v):
        if not isinstance(v, str):          # Popen-Vertrag: nur str-Werte
            return
        if _SECRET_RE.search(k):            # Linie 2: Secret faellt IMMER
            return
        out[k] = v

    for k, v in src.items():
        if k == _PUBLIC_NUMERIC_SETTING:    # exakte Ausnahme, nur aus base
            if _is_positive_decimal(v):
                out[k] = v
            continue
        if _allowed_by_allowlist(k, extra_upper):
            _put(k, v)
    if extra:
        for k, v in extra.items():
            _put(k, v)
    # POSIX: ein durchgereichtes HOME zeigt auf das Konto-Heim, nie auf ein Wegwerf-HOME
    # (#1301 PA-2). Ohne HOME in der Quelle bleibt es ohne HOME.
    if "HOME" in out and os.name != "nt":
        heim = _konto_home()
        if heim is not None:
            out["HOME"] = str(heim)
    _fremde_xdg_entfernen(out)
    return out


# ---------------------------------------------------------------------------
# Selbsttest — reine Logik, kein Subprozess.
# ---------------------------------------------------------------------------

def _selftest():
    fails = []

    def check(name, ok, detail=""):
        print(f"  {'🟢' if ok else '🔴'} {name}{(' — ' + detail) if detail else ''}")
        if not ok:
            fails.append(name)

    base = {
        "PATH": "/usr/bin", "SystemRoot": r"C:\Windows", "TEMP": r"C:\tmp",
        "USERPROFILE": r"C:\Users\user", "APPDATA": r"C:\Users\user\AppData",
        "PROGRAMFILES": r"C:\PF", "USERNAME": "x", "CODEX_HOME": r"C:\c",
        "PYTHONIOENCODING": "utf-8", "LANG": "de_DE.UTF-8", "LC_ALL": "C",
        # Secrets — ALLE muessen weg (klassisch + Prefix-Kollision):
        "ANTHROPIC_API_KEY": "sk", "OPENAI_API_KEY": "sk", "FAL_KEY": "z",
        "GOOGLE_API_KEY": "g", "SOME_TOKEN": "t", "AWS_SECRET_ACCESS_KEY": "s",
        "LANGCHAIN_API_KEY": "sk-LEAK", "LANGSMITH_API_KEY": "sk",
        "LC_MESSAGES_TOKEN": "t", "DB_PASSWORD": "p",
        "RANDOM_UNKNOWN_VAR": "keep-me?",
    }
    out = clean_child_env(base=base)

    for k in ("PATH", "SystemRoot", "TEMP", "USERPROFILE", "APPDATA",
              "PROGRAMFILES", "USERNAME", "CODEX_HOME", "PYTHONIOENCODING",
              "LANG", "LC_ALL"):
        check(f"Allowlist behaelt {k}", k in out)

    for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "FAL_KEY", "GOOGLE_API_KEY",
              "SOME_TOKEN", "AWS_SECRET_ACCESS_KEY", "DB_PASSWORD"):
        check(f"Secret {k} entfernt", k not in out)

    check("Prefix-Kollision LANGCHAIN_API_KEY entfernt (Codex-Bau-Audit)",
          "LANGCHAIN_API_KEY" not in out)
    check("Prefix-Kollision LANGSMITH_API_KEY entfernt", "LANGSMITH_API_KEY" not in out)
    check("Prefix-Kollision LC_MESSAGES_TOKEN entfernt", "LC_MESSAGES_TOKEN" not in out)
    check("Unbekannte Nicht-Allowlist-Var entfernt (Allowlist-Default)",
          "RANDOM_UNKNOWN_VAR" not in out)
    check("case-insensitiv (lowercase 'path')",
          "path" in clean_child_env(base={"path": "x"}))
    check("extra wird gesetzt",
          clean_child_env(base={}, extra={"PYTHONIOENCODING": "utf-8"})
          .get("PYTHONIOENCODING") == "utf-8")
    check("keep erlaubt Nicht-Secret-Sonderfall (KS_MAIN_ROOT)",
          "KS_MAIN_ROOT" in clean_child_env(base={"KS_MAIN_ROOT": "X:/x"},
                                            keep=("KS_MAIN_ROOT",)))
    check("keep kann KEIN Secret erzwingen",
          "ANTHROPIC_API_KEY" not in clean_child_env(
              base={"ANTHROPIC_API_KEY": "x"}, keep=("ANTHROPIC_API_KEY",)))
    check("extra kann KEIN Secret erzwingen",
          "OPENAI_API_KEY" not in clean_child_env(
              base={}, extra={"OPENAI_API_KEY": "x"}))
    _oc = _PUBLIC_NUMERIC_SETTING
    check("OpenCode-Ausgabegrenze 128000 passiert unveraendert",
          clean_child_env(base={_oc: "128000"}).get(_oc) == "128000")
    check("OpenCode-Ausgabegrenze: 0/leer/nichtnumerisch/negativ blockiert",
          all(_oc not in clean_child_env(base={_oc: bad})
              for bad in ("0", "", "abc", "-5", "12.5", " 7")))
    _grenze = sys.get_int_max_str_digits()
    check("OpenCode-Ausgabegrenze: ueberlanger Dezimalstring fail-closed blockiert",
          _grenze == 0 or _oc not in clean_child_env(base={_oc: "1" * (_grenze + 1)}))
    check("OpenCode-Ausnahme nicht ueber extra/keep",
          _oc not in clean_child_env(base={}, extra={_oc: "128000"})
          and _oc not in clean_child_env(base={_oc: "bad"}, keep=(_oc,)))
    check("None-Wert wird uebersprungen (Popen-Vertrag)",
          "X" not in clean_child_env(base={"PATH": None, "X": None}, keep=("X",)))
    check("alle Rueckgabe-Werte sind str",
          all(isinstance(v, str) for v in clean_child_env(base=base).values()))

    print(f"[selftest] {'🟢 alle Tests gruen' if not fails else '🔴 FEHLER: ' + ', '.join(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(_selftest())
    print("clean_child_env — Helfer. Nutzung: python clean_child_env.py selftest")
