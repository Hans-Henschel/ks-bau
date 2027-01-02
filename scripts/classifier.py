"""classifier.py -- gemeinsamer Classifier (SYS-DECISION-LAYER-01, W-RG-6, Ticket #1417).

Zweck: EINE Form fuer alle Abnehmer. Ein Abnehmer stellt eine Frage mit erlaubten
Werten samt je einem Kriterium-Satz und bekommt genau einen erlaubten Wert,
Sicherheit, Modell, Version, Latenz zurueck. Faellt das Modell aus, meldet der
Classifier nur den Ausfall -- was daraus folgt, regelt der Abnehmer.

Wichtig: dieses Modul ruft Modelle; der Regel-Kern ruft dieses Modul nicht.
`scripts/einordnung.py` kennt weder diesen Classifier noch einen Modell-Weg
(Abnahme-Beispiel 17). Der Classifier kennt keine Regel und kein Urteil; er
empfiehlt nur.

Quelle der Form: Praxisbeleg E1p (Belege 903_classifier, `e1p_skripte/form.py`
und `backends.py`). Kein eigener Form-Code: `Frage`/`Antwort` sind Pydantic-Modelle,
die Backend-Zeile und die Ausfall-Meldung sind der duenne Rest.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import tempfile
import time
from importlib.metadata import version as _paket_version
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError, field_validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from start_hilfe import verborgen_kwargs  # noqa: E402  (Fenster-Verbot: Kindprozess ohne Konsolenfenster)

# Pfad-Bezug ueber die eigene Datei -- keine festen Laufwerks-Pfade.
_SKRIPT_ORDNER = Path(__file__).resolve().parent
_CLI_ADAPTER = _SKRIPT_ORDNER / "cli_adapter.py"

# Fremd-CLI-Weg: der Namens-Vorsatz des Modells (`<cli>/<modell>`) bestimmt `--cli`
# (SYS-WORKER-01 W2-E2b Punkt 1). Erlaubt ist jede CLI, die der Adapter kennt (`cli_adapter.CLIS`,
# zur Laufzeit gelesen, nicht abgeschrieben); es gibt keine eigene Liste und keine Sperre (Hans-Wort
# 2026-11-15: keine festen Modelle, Modell aus der Rotation). Antwortet eine CLI nicht im erwarteten
# JSON-Format, ist das ein Ausfall dieses Aufrufs (`fehler`), nie ein falsches Urteil.
# Gesendeter Text wird vor jedem Senden auf Secret-Muster geprueft (wie E1p
# `backends.SECRET_INHALT`): Treffer = kein Senden.
SECRET_INHALT = re.compile(
    r"(?i)(sk-[a-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_|"
    r"BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}|"
    r"api[_-]?key\s*[=:]\s*\S{12,}|bearer\s+[a-z0-9._-]{20,})"
)

# Kriterium-Kopf aus E1p; fuer beide Backends derselbe Auftrag.
KOPF = "Ordne die Lage ein. Waehle genau einen Wert aus der Menge."


class Frage(BaseModel):
    """Eine Frage eines Abnehmers. Weniger als zwei erlaubte Werte = ValidationError."""

    abnehmer: str
    frage_id: str
    werte: dict[str, str] = Field(min_length=2)  # erlaubter Wert -> ein Kriterium-Satz
    lage: str


class Antwort(BaseModel):
    """Eine Antwort (oder ein Ausfall) auf genau eine Frage."""

    abnehmer: str
    frage_id: str
    wert: str | None = None          # None = Ausfall
    sicherheit: float | None = None  # 0..1, sonst None
    modell: str
    version: str
    latenz_s: float
    fehler: str | None = None        # gesetzt genau dann, wenn wert None
    # Optional, nur auf dem CLI-Weg gefuellt (SYS-WORKER-01 W2-E2b); sonst None.
    pruefpunkt: str | None = None    # Kennung des Pruefpunkts, den das Modell nennt (bei `nein`)
    beleg: str | None = None         # woertlicher Beleg aus der Lage (bei `nein`)

    @field_validator("wert")
    @classmethod
    def _wert_erlaubt(cls, v, info):
        """Die Antwort-Pruefung sitzt im Modell (wie E1p `form.Antwort`).

        Mit gesetzter Wertemenge gilt nur ein Text-Wert aus der Menge; `None`
        und Nicht-Text sind dort ebenfalls keine gueltigen Werte. Ohne Kontext
        (Ausfall-Pfad) bleibt `None` erlaubt.
        """
        erlaubt = (info.context or {}).get("werte")
        if erlaubt is not None and (not isinstance(v, str) or v not in erlaubt):
            raise ValueError("wert ausserhalb der erlaubten Menge")
        return v


def _cli_prompt(frage: Frage) -> str:
    """Der exakt zusammengesetzte Prompt fuer den CLI-Weg (eine Quelle)."""
    krit = "\n".join("- %s: %s" % (k, v) for k, v in frage.werte.items())
    return (
        KOPF
        + "\nFrage: %s\nErlaubte Werte:\n%s\n\nLage:\n%s\n\n"
        "Antworte ausschliesslich mit einer JSON-Zeile: "
        '{"wert": <einer der erlaubten Werte>, "sicherheit": Zahl 0 bis 1, '
        '"pruefpunkt": <bei nein: Kennung des Pruefpunkts aus der Frage, sonst "-">, '
        '"beleg": <bei nein: woertlicher Beleg aus der Lage, sonst "">}. '
        "Keine Werkzeuge, keine Dateien lesen, kein weiterer Text."
    ) % (frage.frage_id, krit, frage.lage)


def _gesendeter_text(frage: Frage) -> str:
    """Alles, was ans Modell geht -- in der Form, in der es gesendet wird.

    Geprueft wird der zusammengesetzte Text, nicht die Einzelteile: Schluessel
    und Kriterium werden im Prompt als `- Schluessel: Kriterium` verbunden, und
    erst diese Verbindung kann ein Secret-Muster ergeben (`api_key: <wert>`).
    Jev bekommt Lage, Kennung und die Kriterien als Paare; der CLI-Weg den
    ganzen Prompt. Beides wird geprueft, damit kein Weg ungeprueft bleibt.
    """
    jev_teil = "\n".join("%s: %s" % (k, v) for k, v in frage.werte.items())
    return "\n".join([frage.frage_id, frage.lage, jev_teil, _cli_prompt(frage)])


def _sicherheit_pruefen(roh) -> float | None:
    """0..1 und echte Zahl -> Wert; sonst None (der Wert bleibt erhalten)."""
    if isinstance(roh, bool) or not isinstance(roh, (int, float)):
        return None
    try:
        zahl = float(roh)
    except (OverflowError, ValueError, TypeError):  # z. B. sehr grosse Ganzzahl
        return None
    if zahl != zahl or not 0.0 <= zahl <= 1.0:  # NaN oder ausserhalb
        return None
    return zahl


def _antwort_bauen(frage: Frage, wert, sicherheit, modell: str, version,
                   latenz_s: float, fehler: str | None = None,
                   pruefpunkt=None, beleg=None) -> Antwort:
    """Baut die Antwort. Kein oder fremder Wert = Ausfall, nie stiller Erfolg.

    `fehler` ist gesetzt genau dann, wenn `wert` None ist: Ein Backend, das
    stumm keinen Wert liefert, wird hier zum Ausfall. Ein Wert ausserhalb der
    erlaubten Menge (auch eine Liste oder ein Objekt) ebenfalls. `pruefpunkt` und
    `beleg` sind optional und gelten nur als Text; sonst None.
    """
    if fehler is not None:
        wert = None
        sicherheit = None
    elif wert is None:
        fehler = "ausfall: kein wert"
        sicherheit = None
    elif not isinstance(wert, str) or wert not in frage.werte:
        fehler = "ausfall: wert ausserhalb der erlaubten Menge (%r)" % (
            str(wert)[:40],)
        wert = None
        sicherheit = None
    else:
        sicherheit = _sicherheit_pruefen(sicherheit)
    roh = dict(
        abnehmer=frage.abnehmer,
        frage_id=frage.frage_id,
        wert=wert,
        sicherheit=sicherheit,
        modell=modell,
        version="" if version is None else str(version),
        latenz_s=round(max(float(latenz_s), 0.0), 2),
        fehler=fehler,
        pruefpunkt=pruefpunkt if isinstance(pruefpunkt, str) else None,
        beleg=beleg if isinstance(beleg, str) else None,
    )
    try:
        # Der Kontext (Werte-Menge) gilt nur fuer den Erfolgs-Pfad; ein schon
        # gemeldeter Ausfall traegt `wert=None` und darf nicht neu gedeutet werden.
        kontext = None if fehler is not None else {"werte": frage.werte}
        return Antwort.model_validate(roh, context=kontext)
    except ValidationError:
        roh.update(
            wert=None,
            sicherheit=None,
            fehler="ausfall: wert ausserhalb der erlaubten Menge (%r)"
                   % (str(wert)[:40],),
        )
        return Antwort.model_validate(roh)


def _ausfall_text(exc: BaseException) -> str:
    """Jede Backend-Ausnahme wird eine Ausfall-Meldung, nie verschluckt."""
    meldung = str(exc).strip()
    if meldung:
        return "ausfall: %s: %s" % (type(exc).__name__, meldung[:160])
    return "ausfall: %s" % type(exc).__name__


def _jev_importieren():
    """Importiert `jev_client`; ein Fehlschlag wird Ausfall-Grund, kein Wurf.

    Fehlt eine Abhaengigkeit (z. B. `langchain_typesafe`), entweicht der
    ImportError sonst aus `frage_stellen`. Rueckgabe: (Modul, None) oder
    (None, Ausnahme). Der CLI-Weg braucht diesen Import nicht.
    """
    try:
        import jev_client
    except Exception as exc:  # noqa: BLE001 -- Ausfall wird gemeldet, nicht geworfen
        return None, exc
    return jev_client, None


def _jev_default_aus_quelle() -> str | None:
    """Liest `DEFAULT_MODEL` statisch aus `jev_client.py` -- ohne Import.

    Der Import von `jev_client` zieht `langchain_typesafe` mit. Fehlt die
    Abhaengigkeit, scheitert er, obwohl der Default als Konstante in der Quelle
    steht. Fuer die Backend-Zeile genuegt der Wert; geladen wird das Modul erst
    im Jev-Aufruf. Rueckgabe: Wert oder None, wenn nicht statisch lesbar.
    """
    quelle = _SKRIPT_ORDNER / "jev_client.py"
    try:
        baum = ast.parse(quelle.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None
    for knoten in baum.body:
        if not isinstance(knoten, ast.Assign) or len(knoten.targets) != 1:
            continue
        ziel = knoten.targets[0]
        if not isinstance(ziel, ast.Name) or ziel.id != "DEFAULT_MODEL":
            continue
        if isinstance(knoten.value, ast.Constant) and isinstance(knoten.value.value, str):
            return knoten.value.value
    return None


def _jev_standard_modell() -> tuple[str | None, BaseException | None]:
    """Der Wert von `jev_client.DEFAULT_MODEL`, notfalls ueber den Import.

    Zuerst die Quelle lesen (kein Import noetig); erst wenn das nicht geht, das
    Modul importieren. Rueckgabe: (Wert, None) oder (None, Importfehler).
    """
    wert = _jev_default_aus_quelle()
    if wert is not None:
        return wert, None
    jev, jev_fehler = _jev_importieren()
    if jev_fehler is not None:
        return None, jev_fehler
    return jev.DEFAULT_MODEL, None


def _jev_aufruf(frage: Frage, modell: str) -> tuple[object, object, str]:
    """Jev-Weg (wie E1p `backends.jev`); wirft bei jedem Fehler."""
    import jev_client
    from langchain_typesafe import Choice

    fragen = {frage.frage_id: Choice(instructions=KOPF, criteria=dict(frage.werte))}
    version = "langchain-typesafe " + _paket_version("langchain-typesafe")
    antwort = jev_client.frage(frage.lage, fragen, model=modell)[frage.frage_id]
    return antwort.choice, antwort.confidence, version


def _cli_name(modell) -> str | None:
    """Der CLI-Name aus dem Vorsatz `<cli>/<modell>`, nur wenn der Adapter die CLI kennt (`cli_adapter.CLIS`)."""
    if not isinstance(modell, str) or "/" not in modell:
        return None
    cli = modell.split("/", 1)[0]
    try:
        from cli_adapter import CLIS
    except Exception:  # noqa: BLE001 -- ohne Adapter gibt es keinen CLI-Weg
        return None
    return cli if cli in CLIS else None


def _text_schwaerzen(text) -> str:
    """Fremder Adapter-Text vor der Ausgabe im Ausfall-Grund: Geheimnis-Riegel
    wie im Starter (`worker_start.fehlertext_schwaerzen`, T2-I #3028). Der
    Import ist lazy und wirft nie: ohne den Riegel bleibt nur der Hinweis, nie
    ein ungepruefter Text."""
    try:
        from worker_start import fehlertext_schwaerzen
        return fehlertext_schwaerzen(text)[0]
    except Exception:   # noqa: BLE001 — der Riegel selbst darf nicht knacken
        return "(Fehlertext zurückgehalten: Geheimnis-Prüfung nicht möglich)"


def _adapter_umschlag(stdout, exit_code, stderr_text) -> dict:
    """Der Adapter-Umschlag aus der stdout (Reparatur #3028 Runde 2).

    Toleranz wie `worker_start._adapter_json`: erst die ganze stdout, dann die
    letzte `{`-Zeile — ein Umschlag bleibt lesbar, wenn etwas anderes
    davorliegt. Als Umschlag gilt nur ein Objekt mit `meta`. Kein lesbarer
    Umschlag: ValueError mit Exit-Code und den Anfaengen von stdout und stderr
    (Beleg statt dem frueheren stillen "keine JSON-Antwort des Adapters",
    dessen Rohantwort unverwendbar verloren ging); Anfaenge laufen durch den
    Geheimnis-Riegel.
    """
    text = (stdout or "").strip()
    kandidaten = []
    if text:
        kandidaten.append(text)
        for zeile in reversed(text.splitlines()):
            zeile = zeile.strip()
            if zeile.startswith("{"):
                kandidaten.append(zeile)
                break
    for kandidat in kandidaten:
        try:
            objekt = json.loads(kandidat)
        except ValueError:
            continue
        if isinstance(objekt, dict) and "meta" in objekt:
            return objekt
    raise ValueError(
        "keine JSON-Antwort des Adapters (Exit %s): stdout-Anfang %r · stderr-Anfang %r"
        % (exit_code, _text_schwaerzen(text)[:200],
           _text_schwaerzen((stderr_text or "").strip())[:200]))


def _antwort_objekt(roh) -> dict:
    """Das erste JSON-Objekt mit `wert` aus der Modell-Antwort (Text oder Code-Zaun davor/danach).

    `raw_decode` ab jeder `{`-Stelle statt Regex: geschweifte Klammern im Beleg (`{...}` in
    einem Zitat) brechen das Auslesen nicht. Kein lesbares Objekt = Fehler dieses Aufrufs.
    """
    if not isinstance(roh, str):
        raise ValueError("keine JSON-Antwort")
    deko = json.JSONDecoder()
    gesehen = False
    for treffer in re.finditer(r"\{", roh):
        try:
            obj, _ = deko.raw_decode(roh, treffer.start())
        except ValueError:
            continue
        if isinstance(obj, dict):
            gesehen = True
            if "wert" in obj:
                return obj
    raise ValueError("JSON-Antwort ohne wert" if gesehen else "keine JSON-Antwort")


def _cli_aufruf(frage: Frage, modell: str, *, wahl_grund: str | None = None) -> tuple[object, object, str, dict]:
    """Fremd-CLI-Weg (`cli_adapter.py run --cli <cli> --model <modell>` wie E1p).

    Die CLI steht als Vorsatz im Modellnamen (`agy/...`, `claude/...`, `opencode/...`,
    `pi/...`, jede CLI aus `cli_adapter.CLIS`). agy reicht den Namen unveraendert durch (der Adapter
    schneidet `agy/` selbst ab, `cli_adapter.py:1615`); bei den anderen CLIs wird der
    Vorsatz abgeschnitten (opencode und pi nehmen `provider/modell`).
    Keine eigene Stoppuhr: der Lauf endet ueber die Lebenszeichen-Erkennung des
    Adapters. `papier_stoff` prueft die Prompt-Datei vor dem Senden.
    Rueckgabe: (wert, sicherheit, version, extra) -- `extra` traegt `pruefpunkt` und `beleg`.
    """
    from cli_adapter import papier_stoff

    cli = _cli_name(modell)
    if cli is None:
        raise ValueError("unbekannter CLI-Vorsatz")
    adapter_modell = modell if cli == "agy" else modell.split("/", 1)[1]
    # Werkzeug-Sperre wie im Starter (`worker_start.adapter_argv`): nur claude kennt einen Schalter
    # (`cli_adapter.py:4958`, `_werkzeug_satz_pruefen` weist ihn bei anderen CLIs ab); pi laeuft ohne Rolle
    # und ohne Bau-Modus auf `--tools read,grep,find,ls` (`cli_adapter.py:1921`); opencode und agy haben
    # keinen Schalter, dort sperrt nur der Prompt-Text ("Keine Werkzeuge").
    sperre = ["--claude-werkzeuge", ""] if cli == "claude" else []
    prompt = _cli_prompt(frage)

    with tempfile.TemporaryDirectory(prefix="ks_classifier_") as tmp:
        pfad = Path(tmp) / "prompt.txt"
        pfad.write_text(prompt, encoding="utf-8")
        papier_stoff(pfad)
        # cwd = Repo-Wurzel (Reparatur #3028 Runde 2, Messung 2026-12-01): der
        # einzige Aufrufer, der den Adapter in einem Fremd-Ordner laufen liess,
        # war der Classifier; der Starter (`worker_start.Aussen.adapter`) und
        # die Probe mit demselben Modell laufen im Repo-Wurzel-Ordner und
        # lieferten einen gueltigen Umschlag (opencode/opencode-go/
        # deepseek-v4.1-flash, run_status ok, 46,7 s). Der cwd-Fremd-Lauf der
        # Fehl-Reparatur ging ohne Beleg verloren — dieser Weg ist geschlossen.
        import verteiler
        lauf = verteiler.lauf_vertreter(
            [sys.executable, str(_CLI_ADAPTER), "run",
             "--cli", cli, "--model", adapter_modell, "--prompt-file", str(pfad), *sperre,
             # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
             "--lauf-rolle", "klassifikator",
             *(["--wahl-grund", wahl_grund] if wahl_grund is not None else [])],
            cwd=str(_SKRIPT_ORDNER.parent), capture_output=True, text=True,
            encoding="utf-8", errors="replace", **verborgen_kwargs(),
        )

    umschlag = _adapter_umschlag(lauf.stdout, lauf.returncode, lauf.stderr)

    meta = umschlag.get("meta", {}) if isinstance(umschlag, dict) else {}
    if lauf.returncode != 0 or meta.get("run_status") != "ok":
        raise RuntimeError(
            "adapter run_status=%s abbruch=%s (Exit %s, stderr-Anfang %r)"
            % (meta.get("run_status"), meta.get("abbruch_grund"), lauf.returncode,
               _text_schwaerzen((lauf.stderr or "").strip())[:160])
        )
    daten = _antwort_objekt(umschlag.get("raw_output", ""))
    extra = {"pruefpunkt": daten.get("pruefpunkt"), "beleg": daten.get("beleg")}
    return daten["wert"], daten.get("sicherheit"), "%s-cli" % cli, extra


def _protokoll_anhaengen(pfad, antwort: Antwort) -> None:
    """Eine JSON-Zeile je Aufruf, UTF-8, auch bei Ausfall."""
    zeile = json.dumps(antwort.model_dump(), ensure_ascii=False)
    with Path(pfad).open("a", encoding="utf-8") as fh:
        fh.write(zeile + "\n")


def frage_stellen(frage: Frage, modell: str,
                  protokoll: Path | None = None, *, wahl_grund: str | None = None) -> Antwort:
    """Stellt eine Frage ueber das Backend der Zeile und liefert eine Antwort.

    Backend-Zeile: `jev_client.DEFAULT_MODEL` -> Jev; `<cli>/...` mit einer CLI aus
    `cli_adapter.CLIS` -> cli_adapter. Ein Backend liefert 3 Elemente
    (wert, sicherheit, version) oder 4 (dazu ein Dict mit `pruefpunkt`, `beleg`).
    Jeder Ausfall (Ausnahme, unbekanntes Modell, Wert ausserhalb, Riegel) wird
    als `fehler` in der Antwort gemeldet; diese Funktion wirft deswegen nie.
    """
    start = time.monotonic()
    wert = sicherheit = None
    version = ""
    fehler = None
    extra = {}

    if _cli_name(modell) is not None:
        # Der CLI-Weg haengt nicht am Jev-Import: kein Import, keine Abhaengigkeit.
        aufruf = _cli_aufruf
    else:
        standard, jev_fehler = _jev_standard_modell()
        if jev_fehler is not None:
            # Ohne bekannten Default ist die Herkunft nicht pruefbar: Importfehler.
            aufruf = None
            fehler = _ausfall_text(jev_fehler)
        elif modell == standard:
            aufruf = _jev_aufruf
        else:
            # Unbekannt bleibt unbekannt, auch wenn der Jev-Import scheitert.
            aufruf = None
            fehler = "ausfall: unbekanntes modell"

    if aufruf is not None:
        if SECRET_INHALT.search(_gesendeter_text(frage)):
            fehler = "ausfall: riegel_inhalt"
        else:
            try:
                if aufruf is _cli_aufruf and wahl_grund is not None:
                    rueck = aufruf(frage, modell, wahl_grund=wahl_grund)
                else:
                    rueck = aufruf(frage, modell)
                wert, sicherheit, version = rueck[:3]
                if len(rueck) > 3 and isinstance(rueck[3], dict):
                    extra = rueck[3]
            except Exception as exc:  # noqa: BLE001 -- Ausfall wird gemeldet, nicht geworfen
                fehler = _ausfall_text(exc)
                wert = sicherheit = None
                extra = {}

    antwort = _antwort_bauen(
        frage, wert, sicherheit, str(modell), version,
        time.monotonic() - start, fehler,
        extra.get("pruefpunkt"), extra.get("beleg"),
    )
    if protokoll is not None:
        _protokoll_anhaengen(protokoll, antwort)
    return antwort
