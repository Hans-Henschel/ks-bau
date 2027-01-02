"""W-MW-1a: Kosten-Art und lokale Kontingent-Messstaende, ohne Schreibweg.

Abhaengigkeiten (lazy): cockpit_orca_limits.VERLAUF_PFAD/_verlauf/_konto.
Konsument: cli_adapter, keine Anmeldung, kein Orca- oder Netz-Aufruf.
"""
import json
from pathlib import Path
import sys
import time


# stderr-Protokoll von build.run_adapter fuer den Graphen; ganze ASCII-Zeile.
# Ein Bau-Lauf ist ein gestarteter Adapter-Lauf, genau eine Huelle an der Spur,
# auch wenn cmd_run vor dem Modellstart abbricht.
BAU_LAUF_GESTARTET = "[build] BAU-LAUF GESTARTET"


ABO_KONTEN = frozenset({
    # model_registry.konto(): claude-CLI ueber Router-eigenes Anthropic-Abo.
    "claude:anthropic",
    # cockpit_orca_limits.ANDERE: codex weekly = ChatGPT/Codex-Kontingent.
    "openai",
    # cockpit_orca_limits.ANDERE: opencode-go Wochen-/Monatskontingent.
    "opencode-go",
    # model_registry.DURCHREICHER: ausdruecklich Command-Code-Abo.
    "commandcode",
    # model_registry.konto(): agy = ein Login; cockpit_orca_limits.ANDERE: Agy-Woche.
    "agy",
})
ANBIETER = {"claude:anthropic": "claude", "openai": "codex",
            "opencode-go": "opencode-go", "agy": "antigravity"}


def kostenart(konto):
    """Nur belegte Abo-Routen; keine Null und keine Verbrauchs-Vermutung."""
    return "abo" if konto in ABO_KONTEN else "ungewiss"


def _sekunden(zeit):
    wert = zeit.timestamp()
    return str(int(wert)) if wert.is_integer() else str(wert)


def kontingent_stand(konto, pfad=None, jetzt=None, modell=None):
    """Juengster nicht zukuenftiger Punkt je Konto/Fenster, sortiert als Text.

    Bei Claude stehen ALLE Konten dort: welches Login ein Helfer benutzt,
    ist nicht belegt. Kuerzel kommen allein aus _konto(), nie Rohkennungen.
    Der bestehende _verlauf()-Vertrag bestimmt die bekannten Fenster.
    Ein Punkt ohne Reset behaelt seinen Prozentwert; seine Ruecksetz-Zeit
    steht als `unbekannt` im Text. Fehlende Messung bleibt leer, nie Null.
    `jetzt` ist fuer Tests als Epoch-Sekunden oder datetime uebergebbar.
    Optionales `modell`: bei agy ist gemini-weekly nur fuer Gemini belegt;
    fuer ein angegebenes Nicht-Gemini-Modell bleibt die Messung leer.
    Nur lokale JSON-Lesung; fehlende Datei (hans-mini) still, andere
    Datei-/Formatfehler mit genau einer inhaltsfreien stderr-Zeile.
    """
    from cockpit_orca_limits import VERLAUF_PFAD, FormatFehler, _konto, _verlauf

    if konto == "agy" and modell is not None and "gemini" not in modell.lower():
        return ""
    anbieter = ANBIETER.get(konto)
    if anbieter is None:
        return ""
    try:
        reihen = _verlauf(json.loads(Path(VERLAUF_PFAD if pfad is None else pfad)
                                    .read_text(encoding="utf-8")))
        grenze = time.time() if jetzt is None else (
            jetzt.timestamp() if hasattr(jetzt, "timestamp") else jetzt)
        stand = []
        for (provider, ident, fenster), punkte in reihen.items():
            if provider != anbieter:
                continue
            vergangen = [p for p in punkte if p[0].timestamp() <= grenze]
            if not vergangen:
                continue
            zeit, prozent, reset = max(vergangen, key=lambda p: p[0])
            kuerzel = _konto(ident).removeprefix("Konto ")
            reset_text = "unbekannt" if reset is None else _sekunden(reset)
            stand.append(f"{kuerzel}:{fenster}={prozent:g}@{_sekunden(zeit)}/{reset_text}")
        return ";".join(sorted(stand))
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError, ValueError, FormatFehler):
        # Systemgrenze Orca-Datei: keine fremden Inhalte/Pfade im Fehlerkanal.
        sys.stderr.write("[lauf_kosten] Kontingent-Verlauf nicht lesbar oder Format ungueltig.\n")
        return ""
