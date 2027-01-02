# SYS-NEUTRAL-01 W-NEU-2 - Paket der isolierten, harness-neutralen Erkennungs-Kerne.
#
# Zweck: Die reine Prüf-/Erkennungs-Logik der Sicherheits-Wächter liegt hier an EINEM Ort,
# damit die Claude-`.sh`->`.py`-Hooks und die Adapter der anderen Werkzeuge (OpenCode, Codex, pi)
# DENSELBEN Kern aufrufen — kein zweites Zuhause, keine Kopie (Ein-Werkzeug-Prinzip).
#
# Grundsatz der Kerne: IO-arm + KONTEXT-EXPLIZIT. Kein Kern rät über `os.getcwd()`/`os.environ`;
# wo ein Basis-Pfad nötig ist (relative Ziele), wird er als `base`-Argument HEREINGEREICHT.
# Die Herkunft des `base` (tool_input.cwd -> CLAUDE_PROJECT_DIR -> getcwd) ist Sache des jeweiligen
# Adapters (der Hook-`main()`), NICHT des Kerns. So liefert derselbe Kern am Git-Backstop
# (anderes cwd) dasselbe Verdikt wie im Claude-Kontext.
#
# Explizites reguläres Paket (leeres __init__), damit der importlib-Loader der check_*.sh-Tests
# und die `.sh`-Wrapper `from checks.X import ...` eindeutig auflösen (kein Namespace-Paket).
