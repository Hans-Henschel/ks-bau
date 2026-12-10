"""W-Disz-StashGuard-1 - Tests fuer den Erkennungs-Kern checks/git_stash.py.

Import-Weg (Codex-Auflage 1, explizit festgelegt): `scripts/hooks/` und
`scripts/hooks/checks/` haben KEIN __init__.py fuer `scripts`/`scripts.hooks`
(implizite Namespace-Pakete, Python 3), `checks/__init__.py` existiert (regulaeres
Paket). tests/conftest.py setzt den Repo-Root bereits in sys.path -> der Import
`from scripts.hooks.checks.git_stash import uses_git_stash` funktioniert direkt,
identisch zu jedem anderen `import scripts.x.y`-Pfad in dieser Suite.
"""
from scripts.hooks.checks.git_stash import evaluate, uses_git_stash

# Pflicht-Block-Faelle (Bauplan EBENE B, Codex-Auflage 5/6/2/9).
BLOCK_CASES = [
    "git stash",
    "git stash push -m x",
    "git -C /pfad/zu/repo stash pop",
    "git --git-dir=/pfad/.git stash pop",
    "sudo -u root git stash",
    "env -u FOO git stash",
    'bash -lc "git stash"',
    'pwsh -Command "git stash pop"',
    "git stash export",
    "git stash import",
    # weitere Schreib-Subcommands (Vollstaendigkeits-Abdeckung Bauplan Zeile 64).
    "git stash save 'wip'",
    "git stash apply",
    "git stash drop",
    "git stash clear",
    "git stash branch tmp",
    "git stash create",
    "git stash store <sha>",
    "git stash export --to-ref refs/x",
    "git stash export --print",
    # Wrapper/Interpreter/eval-Varianten ueber das Pflicht-Set hinaus.
    'sh -c "git stash pop"',
    'zsh -xc "git stash"',
    'eval "git stash pop"',
    'Invoke-Expression "git stash"',
    'iex "git stash pop"',
    "$(git stash pop)",
    "echo start; git stash",
    "true && git stash pop",
    "git.exe stash",
    "nice -n 5 git stash",
    "timeout 5 git stash pop",
]

# Pflicht-Pass-Faelle (duerfen NICHT blockiert werden).
PASS_CASES = [
    "# Kommentar: git stash ist praktisch",
    'echo "denk an git stash irgendwann"',
    "echo stash",
    "grep stash README.md",
    'git commit -m "git stash"',
    "git config alias.x stash",
    "git log --grep=stash",
    "git show refs/stash",
    "git log refs/stash",
    "git -C stash status",
    "git stash list",
    "git stash --help",
    "git stash -h",
    "git stash show",
    "git --help stash",
    "ls -la",
    "git status",
    "git log --oneline",
    "git diff HEAD~1",
    # dokumentierte Guardrail-Grenzen (Modul-Docstring git_stash.py, Auflage 2/7) -
    # bewusst NICHT abgedeckt, hier als Beleg der Grenze festgehalten statt still
    # offen zu lassen.
    "git -c alias.x=stash x",  # Alias-Aufloesung nicht unterstuetzt
    "xargs -I {} git stash",   # xargs hat kein WRAPPER_OPT_ARITY-Eintrag
]


# --- Codex-Gegencheck 2. Runde (2026-07-19, gegen Commit 4a51f05a) -----------------
# 5 real gefundene Umgehungs-Luecken, je mit Block- + Pass-Testfall geschlossen.
# Fund-Nummern spiegeln den Codex-Bericht + den Modul-Docstring in git_stash.py.

# Fund 1: Zeilenumbruch war kein Befehls-Trenner (shlex-Whitespace verschluckte "\n").
BLOCK_CASES_FUND1_MEHRZEILIG = [
    "echo ok\ngit stash",
    "git status\ngit stash pop",
    "echo a\necho b\ngit stash",
]
PASS_CASES_FUND1_MEHRZEILIG = [
    "echo ok\ngit status",
    'echo "zeile1\nzeile2"',  # Zeilenumbruch INNERHALB einer Quote bleibt Teil des Strings
]

# Fund 2: vorangestellte Shell-Umleitung verschluckte das echte Kommandowort.
BLOCK_CASES_FUND2_REDIRECT_VORAN = [
    ">/tmp/out git stash",
    "> /tmp/out git stash pop",
    "<input git stash",
    "2>/tmp/err git stash",
]
PASS_CASES_FUND2_REDIRECT_VORAN = [
    ">/tmp/out echo hello",
    "< input.txt cat",
]

# Fund 3: env -S/--split-string ist ein STARTER fuer ein Sub-Kommando, kein
# harmloser Optionswert.
BLOCK_CASES_FUND3_ENV_SPLIT_STRING = [
    "env -S 'git stash'",
    "env --split-string='git stash pop'",
    "env --split-string 'git stash'",
]
PASS_CASES_FUND3_ENV_SPLIT_STRING = [
    "env -S 'echo hi'",
    "env --split-string='echo hi'",
]

# Fund 4: Interpreterdurchstieg pruefte nur EIN Token nach dem Flag - unquotierte
# Mehrwort-Formen rutschten durch. NUR fuer Windows-Interpreter (cmd/pwsh), die
# real den GESAMTEN Rest als Kommandozeile lesen - "bash -c git stash pop" gehoert
# NICHT hierher (s. Codex-Gegencheck 3. Runde Fund 2 unten: POSIX -c nimmt nur EIN
# Folge-Token, "stash"/"pop" werden real zu $0/$1 und nie ausgefuehrt).
BLOCK_CASES_FUND4_INTERPRETER_UNQUOTIERT = [
    "cmd /c git stash",
    "pwsh -Command git stash",
    "eval git stash",
]
PASS_CASES_FUND4_INTERPRETER_UNQUOTIERT = [
    "cmd /c git status",
    "pwsh -Command git status",
    "eval git status",
]

# Fund 5 (Test-Matrix-Luecken): cmd /c, absoluter Git-Pfad, unquotierte
# Interpreterformen (oben in Fund 4 abgedeckt) + vollstaendige Globaloptions-Matrix.
BLOCK_CASES_FUND5_GLOBALOPTS_MATRIX = [
    "/usr/bin/git stash",                       # absoluter Pfad
    # absoluter Windows-Pfad mit Leerzeichen MUSS in der echten Shell (wie hier)
    # gequotet sein, sonst wuerde bereits die Shell selbst "C:\Program" und
    # "Files\...\git.exe" als zwei getrennte Woerter lesen - kein Parser-Fund.
    '"C:\\Program Files\\Git\\bin\\git.exe" stash',
    "git -c a=b -c c=d stash pop",              # Mehrfach-Optionen (-c wiederholt)
    "git --work-tree=/wt --git-dir=/wt/.git stash pop",  # --work-tree angehaengt
    "git --work-tree /wt stash pop",            # --work-tree separates Wert-Token
    "git --no-pager -p stash",                  # Pager-/Bare-Flag-Mix vor Subcommand
    "git --bare stash pop",                     # --bare-Flag
]
PASS_CASES_FUND5_GLOBALOPTS_MATRIX = [
    "git --namespace=foo stash list",           # --namespace angehaengt + list = pass
    "git --namespace foo stash show",           # --namespace separates Wert-Token + show
    "git -c a=b -c c=d stash list",             # Mehrfach-Optionen + list = pass
]


# --- Codex-Gegencheck 3. Runde (2026-07-19, gegen Commit 4d565f27) -----------------
# Hans-bestaetigte Entscheidung: NUR die 2 echten Fehlalarm-Bugs technisch
# geschlossen (BLOCK/PASS-Faelle unten). Die 5 restlichen Funde sind bewusst NICHT
# geschlossen (Guardrail-Grenzen, wie checks/secret.py sie hat) - dafuer je ein
# EXPLIZIT als "bekannte Grenze" markierter Test, der die aktuelle Realitaet
# festhaelt statt sie stillschweigend offenzulassen. Siehe Modul-Docstring
# git_stash.py fuer die volle Begruendung je Punkt.

# Fund 1 (Fehlalarm-Bug, GESCHLOSSEN): Heredoc-Text-Inhalt darf NIE blockieren.
PASS_CASES_R3_FUND1_HEREDOC_TEXT = [
    "cat <<'EOF'\nBeispiel: git stash ist praktisch\nEOF\necho done",
    "cat <<EOF\ngit stash\nEOF",
    "cat <<'EOF'\nzeile1\ngit stash pop\nzeile3\nEOF",
]
# Ein ECHTER Stash-Aufruf NACH einem abgeschlossenen Heredoc bleibt erkannt.
BLOCK_CASES_R3_FUND1_HEREDOC_DANACH = [
    "cat <<EOF\nsome text\nEOF\ngit stash",
]

# Fund 2 (Fehlalarm-Bug, GESCHLOSSEN): POSIX -c nimmt nur EIN Folge-Token; ein
# zweites, eigenstaendig gequotetes Argument ist $0 und wird NIE ausgefuehrt.
PASS_CASES_R3_FUND2_POSIX_C_NUR_ERSTES_ARG = [
    "bash -c 'exit 17' '; git stash'",
    "sh -c 'echo ok' 'git stash'",
    "bash -c git stash pop",  # unquotiert: real fuehrt bash nur "git" (ohne Args) aus
]
# Quotierte Einzel-Token-Form bleibt unveraendert erkannt (kein Regressionsrisiko).
BLOCK_CASES_R3_FUND2_POSIX_C_QUOTIERT_UNVERAENDERT = [
    'bash -lc "git stash"',
    'sh -c "git stash pop"',
]

# Funde 3-7 (Guardrail-Grenzen, NICHT geschlossen, Hans-bestaetigt): je ein Test,
# der die aktuelle - akzeptierte - Realitaet dokumentiert. KEIN offener Bug.

def test_r3_fund3_redirect_direkt_im_git_aufruf_bekannte_grenze():
    # "git >/dev/null stash" - Redirect INNERHALB der Git-Argumentliste wird von
    # _git_stash_verdict() nicht erkannt, ">" wird faelschlich als (unbekanntes)
    # Subcommand gelesen -> durchgelassen, obwohl "stash" real ausgefuehrt wuerde.
    assert uses_git_stash("git >/dev/null stash") is False


def test_r3_fund4_unvollstaendige_redirect_tokens_bekannte_grenze():
    # "<<<" (Herestring) ist NICHT in REDIRECT_TOKENS - vor dem Kommandowort
    # verwendet bleibt es unerkannt (wie der urspruengliche Fund 2, 2. Runde).
    assert uses_git_stash("<<<'x' git stash") is False


def test_r3_fund5_env_split_string_ohne_gleichheitszeichen_bekannte_grenze():
    # GNU-env-Kurzform "-S<wert>" ohne trennendes "=" wird von
    # _ENV_SPLIT_ATTACHED_RE nicht normalisiert -> keine Rekursion in den Wert.
    assert uses_git_stash("env -S'git stash'") is False


def test_r3_fund6_backslash_zeilenfortsetzung_bekannte_grenze():
    # Echte POSIX-Semantik: "echo <backslash><newline>git stash" ist EINE Zeile
    # ("echo git stash" - reiner Text-Print, keine Ausfuehrung). Dieser Kern kennt
    # keine Escape-Ausnahme fuer den Zeilenumbruch-Operator und blockiert daher
    # BEIDE Zeilen einzeln - bewusst akzeptierter Ueber- statt Unter-Erkennungs-Bias.
    assert uses_git_stash("echo \\\ngit stash") is True


def test_r3_fund7_rekursionstiefe_geerbte_guardrail_grenze():
    # "eval eval eval eval git stash" braucht 4 Rekursionsstufen (eval#1..#4) -
    # bei _depth > 3 wird abgebrochen (identisch zu checks/secret.py). Kein neuer
    # Fund, nur als Beleg festgehalten.
    assert uses_git_stash("eval eval eval eval git stash") is False
    assert uses_git_stash("eval eval eval git stash") is True  # 3 Stufen noch ok


def test_block_cases():
    bad = [c for c in BLOCK_CASES if not uses_git_stash(c)]
    assert not bad, "Nicht blockiert (sollte): %r" % bad


def test_pass_cases():
    bad = [c for c in PASS_CASES if uses_git_stash(c)]
    assert not bad, "Faelschlich blockiert (sollte durchlassen): %r" % bad


def test_fund1_mehrzeilige_befehle():
    bad = [c for c in BLOCK_CASES_FUND1_MEHRZEILIG if not uses_git_stash(c)]
    assert not bad, "Fund 1 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND1_MEHRZEILIG if uses_git_stash(c)]
    assert not bad, "Fund 1 Regression (sollte durchlassen): %r" % bad


def test_fund2_vorangestellte_umleitung():
    bad = [c for c in BLOCK_CASES_FUND2_REDIRECT_VORAN if not uses_git_stash(c)]
    assert not bad, "Fund 2 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND2_REDIRECT_VORAN if uses_git_stash(c)]
    assert not bad, "Fund 2 Regression (sollte durchlassen): %r" % bad


def test_fund3_env_split_string():
    bad = [c for c in BLOCK_CASES_FUND3_ENV_SPLIT_STRING if not uses_git_stash(c)]
    assert not bad, "Fund 3 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND3_ENV_SPLIT_STRING if uses_git_stash(c)]
    assert not bad, "Fund 3 Regression (sollte durchlassen): %r" % bad


def test_fund4_interpreterdurchstieg_unquotiert():
    bad = [c for c in BLOCK_CASES_FUND4_INTERPRETER_UNQUOTIERT if not uses_git_stash(c)]
    assert not bad, "Fund 4 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND4_INTERPRETER_UNQUOTIERT if uses_git_stash(c)]
    assert not bad, "Fund 4 Regression (sollte durchlassen): %r" % bad


def test_fund5_globaloptions_matrix():
    bad = [c for c in BLOCK_CASES_FUND5_GLOBALOPTS_MATRIX if not uses_git_stash(c)]
    assert not bad, "Globaloptions-Matrix-Luecke (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND5_GLOBALOPTS_MATRIX if uses_git_stash(c)]
    assert not bad, "Globaloptions-Matrix-Regression (sollte durchlassen): %r" % bad


def test_r3_fund1_heredoc_text_ist_kein_befehl():
    bad = [c for c in PASS_CASES_R3_FUND1_HEREDOC_TEXT if uses_git_stash(c)]
    assert not bad, "Fehlalarm-Bug 1 nicht geschlossen (Heredoc-Text blockiert faelschlich): %r" % bad
    bad = [c for c in BLOCK_CASES_R3_FUND1_HEREDOC_DANACH if not uses_git_stash(c)]
    assert not bad, "Echter Stash-Aufruf nach Heredoc wird uebersehen: %r" % bad


def test_r3_fund2_posix_c_nimmt_nur_erstes_argument():
    bad = [c for c in PASS_CASES_R3_FUND2_POSIX_C_NUR_ERSTES_ARG if uses_git_stash(c)]
    assert not bad, "Fehlalarm-Bug 2 nicht geschlossen ($0-Argument wird mitgeprueft): %r" % bad
    bad = [c for c in BLOCK_CASES_R3_FUND2_POSIX_C_QUOTIERT_UNVERAENDERT if not uses_git_stash(c)]
    assert not bad, "Regression: quotierte Einzel-Token-Form nicht mehr erkannt: %r" % bad


def test_evaluate_reason_nennt_root_cause():
    blocked, reason = evaluate("git stash")
    assert blocked is True
    assert "geteilt" in reason
    assert "git diff" in reason


def test_evaluate_pass_leere_reason():
    blocked, reason = evaluate("git status")
    assert blocked is False
    assert reason == ""


def test_leerer_befehl_faellt_fail_open():
    assert uses_git_stash("") is False
    assert uses_git_stash("   ") is False


def test_unbalancierte_quotes_fail_open():
    assert uses_git_stash('git stash "unclosed') is False


def test_rekursionstiefe_begrenzt():
    # Kuenstlich tief verschachtelt - darf nicht crashen, liefert False jenseits der
    # Rekursionsgrenze (Guardrail 1:1 zu checks/secret.py).
    assert uses_git_stash("git stash", _depth=10) is False
