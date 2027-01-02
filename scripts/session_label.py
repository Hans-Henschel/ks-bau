"""SYS-SESSIONSICHT-01 W3 — gemeinsame Label-Engine (quellen-agnostisch).

Rechnet aus einer Claude-Session das sprechende Label `<main|??> | <Zeit Berlin>
[| <Initiative>]` (seit W-ABBAU-11 gibt es keine Set-Ordner mehr: der Hauptordner
heisst `main`, jeder andere Ordner `??`). **Ein-Werkzeug-Prinzip:** dieselbe Engine
speist den Viewer (W3, alte JSONL-Dateien) und die Live-Benennung (W1, ein
inzwischen entferntes Orientierungs-Skript).

Zwei Einstiege:
  * `compose_label(cwd, created_utc_iso, initiative=None)` — quellen-agnostischer
    Kern; baut das Label aus bereits extrahierten Roh-Werten.
  * `label_from_jsonl(path)` — Datei-Leser für W3: zieht `cwd` + ersten
    `timestamp` aus der JSONL und ruft `compose_label`.

Verbindliche Spike-Hinweise (aus dem GRÜNEN Feasibility-Spike, Bauplan H1–H3):
  * H1 `tzdata` ist harte Abhängigkeit — ohne sie findet `ZoneInfo` auf Windows
    keine Zeitzonen-DB. Hier **nicht** abgefangen: der Import-Fehler soll laut
    sein (der Viewer prüft zusätzlich beim Start). Kein stiller fester Offset.
  * H2 `cwd` steht NICHT auf Zeile 0 — `bridge-session`- (aus `/compact`/`resume`)
    und Queue-Operations-Zeilen gehen der ersten echten Ereigniszeile voraus.
    `cwd` + `timestamp` werden **getrennt** gesucht, führende Marker-Zeilen
    **übersprungen** (kein Früh-Abbruch), Abbruch erst wenn beide da sind (nicht
    die ganze Datei parsen).
  * H3 Echter `bridge-session`-Stub (Marker-Zeile, aber nirgends ein `cwd`) wird
    **übersprungen** (Skip-Sentinel), **nicht** per `mtime` beschriftet. Eine
    Bridge-**Präambel** mit nachfolgender Datenzeile (`cwd`) ist KEIN Stub und
    wird ganz normal gelistet.

Reine stdlib (+ `tzdata`-Datenpaket) — keine Agent-Laufzeit nötig.
"""

from __future__ import annotations

import datetime as _dt
import glob as _glob
import json as _json
import os as _os
import hashlib as _hashlib
import re as _re
from zoneinfo import ZoneInfo

# --- Konstanten -------------------------------------------------------------

# Titel-Längen-Budget (an Hans' bestehenden Titeln gemessen, max 50).
SOFT_BUDGET = 40
HARD_BUDGET = 48

# Trenner zwischen den Feldern.
SEP = " | "

# Klar geflaggter Skip-Sentinel für `bridge-session`-Stubs (H3). Der Viewer
# vergleicht per Identität/Gleichheit und listet solche Sessions nicht.
BRIDGE_SKIP_SENTINEL = "<<SKIP:bridge-session>>"

# Sichtbare Markierung, wenn der Zeitstempel nur aus der Datei-`mtime` stammt
# (letzter Ausweg, unter Windows unzuverlässig — daher geflaggt).
MTIME_FLAG = " [mtime]"

_ZONE_BERLIN = "Europe/Berlin"
_ZONE_UTC = "UTC"

# Fauler Deckel für den Metazeilen-Scan (FIX 4). `extract_meta` bricht spätestens
# nach MAX_SCAN_LINES Zeilen ODER MAX_SCAN_BYTES Bytes ab — was zuerst greift —,
# selbst wenn `cwd`/`timestamp` noch nicht beide gefunden sind. Verhindert den
# Voll-Parse einer mehrere-MB-Datei, wenn ein Feld fehlt (H2: `cwd` steht nicht
# auf Zeile 0, darf aber auch nicht die halbe Datei kosten). Gefundenes wird
# genutzt (fehlt `cwd` → ``??``; fehlt `timestamp` → mtime-Fallback, geflaggt).
MAX_SCAN_LINES = 400
MAX_SCAN_BYTES = 512 * 1024  # 512 KB

# Lese-Blockgröße für den byte-begrenzten Scan (FIX 2). Gelesen wird in Blöcken
# dieser Größe — NICHT zeilenweise —, damit auch eine einzelne mehrere-MB-Zeile
# ohne Zeilenumbruch nie ganz gelesen wird: der Byte-Deckel greift beim Lesen,
# nicht erst nach dem Verschlucken der ganzen Zeile.
SCAN_CHUNK_BYTES = 64 * 1024  # 64 KB

# Ein Pfad-Segment, das den Hauptordner benennt: `01_Agent` oder `Bau_System`.
# Robust gegen `\` und `/` (vorher normalisiert).
# W-BAUSYS-UMZUG-A (H1): FESTE Namensliste alt + neu (eigenstaendiges Bauteil,
# liest das Register nicht); Konsistenz gegen das Register prueft
# tests/test_namensliste_register_konsistenz.py.
BAU_SYSTEM_NAMEN = ("01_agent", "bau_system")
_NAMEN_RE = "|".join(_re.escape(n) for n in BAU_SYSTEM_NAMEN)
_SET_SEGMENT = _re.compile(r"^(?:%s)$" % _NAMEN_RE, _re.IGNORECASE)


# --- Set-Bestimmung aus cwd -------------------------------------------------

def set_from_cwd(cwd: str | None) -> str:
    """Hauptordner -> ``main`` · alles andere (auch Ticket-Ordner) -> ``??``.

    Robust gegen beide Slash-Stile und gegen tiefer geschachtelte Pfade.
    Unbekanntes / fehlendes cwd -> ``??``.
    """
    if not cwd:
        return "??"
    norm = cwd.replace("\\", "/")
    davor = prev = ""
    for comp in norm.split("/"):
        # Orca nestWorkspaces (#3202): `<X>.worktrees/<Repo>/<nr>` - das Repo-Segment dort ist kein main.
        if _SET_SEGMENT.match(comp.strip()) and not prev.lower().endswith(".worktrees"):
            return "main"
        # Umbenannte Grundkopien `<Ort>/<projekt>/_haupt`; die Klone unter `.fremd` sind es nicht.
        if (comp.strip().lower() == "_haupt" and prev.lower() in ("ks-bau", "kalter-stern")
                and not davor.lower().endswith(".fremd")):
            return "main"
        davor, prev = prev, comp.strip()
    return "??"


# --- Zeit UTC → Europe/Berlin (DST-bewusst, H1) -----------------------------

def _berlin_time(created_utc_iso: str | None) -> str | None:
    """ISO-8601 (evtl. endend auf ``Z`` = UTC) → ``%Y-%m-%d %H:%M`` Berlin-Zeit.

    Sommerzeit-bewusst über ``ZoneInfo('Europe/Berlin')`` — **kein** fester
    Offset. Gibt bei ``None`` oder unparsbarem Wert ``None`` zurück (fail-soft).
    """
    if not created_utc_iso:
        return None
    s = str(created_utc_iso).strip()
    if not s:
        return None
    # `...Z` ist gültiges ISO-UTC; fromisoformat versteht `+00:00`.
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    try:
        dt = _dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        # naiv → als UTC interpretieren (Session-Store schreibt UTC).
        dt = dt.replace(tzinfo=ZoneInfo(_ZONE_UTC))
    berlin = dt.astimezone(ZoneInfo(_ZONE_BERLIN))
    return berlin.strftime("%Y-%m-%d %H:%M")


# --- Budget-Kürzung (nur die Initiative) ------------------------------------

def _shorten_initiative(base: str, initiative: str) -> str:
    """Setzt ``base | initiative`` zusammen und kürzt bei Überlauf **nur** die
    Initiative: erst fällt das Präfix ``SYS-``, dann wird mit ``…`` getrunkt.
    Set und Datum (``base``) bleiben unangetastet.
    """
    label = base + SEP + initiative
    if len(label) <= SOFT_BUDGET:
        return label
    # 1) SYS-Präfix fallen lassen.
    init = initiative
    if init.startswith("SYS-"):
        init = init[4:]
        label = base + SEP + init
    if len(label) <= HARD_BUDGET:
        return label
    # 2) hart trunkieren, sodass das Gesamt-Label ≤ HARD_BUDGET bleibt.
    prefix = base + SEP
    avail = HARD_BUDGET - len(prefix)
    if avail <= 0:
        # base allein sprengt schon das Budget (kann bei normalem Set|Zeit
        # nicht passieren) — Set/Datum werden NIE gekürzt, also base pur.
        return base
    if avail == 1:
        return prefix + "…"
    return prefix + init[: avail - 1].rstrip() + "…"


# --- Kern: compose_label ----------------------------------------------------

def compose_label(cwd: str | None, created_utc_iso: str | None,
                  initiative: str | None = None) -> str:
    """Quellen-agnostischer Kern. Baut ``Set <ID> | <Zeit> [| <Initiative>]``.

    * Set aus ``cwd`` (``set_from_cwd``).
    * Zeit UTC→Berlin (``_berlin_time``); ist sie ``None``, entfällt das
      Zeit-Feld anmutig.
    * ``initiative`` nur angehängt, wenn angegeben; Überlauf kürzt **nur** die
      Initiative (``_shorten_initiative``).
    """
    set_part = set_from_cwd(cwd)
    time_part = _berlin_time(created_utc_iso)
    if time_part:
        base = set_part + SEP + time_part
    else:
        base = set_part
    if not initiative:
        return base
    return _shorten_initiative(base, str(initiative))


# --- Datei-Leser ------------------------------------------------------------

def extract_meta(path: str) -> dict:
    """Liest eine JSONL zeilenweise und zieht getrennt ``cwd`` + ersten
    ``timestamp`` (H2), mit Früh-Abbruch. Erkennt ``bridge-session``-Stubs (H3).

    Rückgabe-Dict: ``is_bridge`` (bool) · ``cwd`` (str|None) · ``timestamp``
    (str|None, ISO-UTC) · ``entrypoint`` (str, Wert des ``entrypoint``-Feldes der
    ``cwd``-Zeile — ``claude-desktop`` = echte interaktive Sitzung, ``sdk-cli``/
    ``cli`` = Sub-/Werkzeug-Lauf; fehlend → ``""``) · ``mtime`` (float|None,
    Datei-Änderungszeit epoch — IMMER gesetzt, Signal „zuletzt benutzt" für die
    Recency-Sortierung; None nur bei unlesbarer Datei) · ``mtime_used`` (bool,
    ANZEIGE-Zeit stammt aus der Datei-mtime — Fallback, getrennt von ``mtime``) ·
    ``scanned_lines`` (int) · ``scanned_bytes`` (int,
    tatsächlich gelesen — durch den Deckel MAX_SCAN_LINES/MAX_SCAN_BYTES begrenzt).
    Fail-soft: kaputte Zeile → übersprungen; unlesbare Datei → best effort.
    Harter Deckel (FIX 4 + FIX 2): der Scan liest nie mehr als MAX_SCAN_LINES
    Zeilen bzw. ~MAX_SCAN_BYTES Bytes, auch wenn `cwd`/`timestamp` fehlen — kein
    Voll-Parse. Der Byte-Deckel greift **während** des Lesens (Block-für-Block,
    `SCAN_CHUNK_BYTES`), sodass selbst eine einzelne mehrere-MB-Zeile ohne
    Zeilenumbruch nie ganz in den Speicher gezogen wird (höchstens Deckel + ein
    Block).
    """
    cwd = None
    ts = None
    entrypoint = ""
    saw_bridge_start = False
    scanned_lines = 0
    scanned_bytes = 0

    def _consume(line: str) -> bool:
        # Verarbeitet eine (bereits gestrippte) Zeile. Rückgabe True = fertig
        # (Früh-Abbruch NUR, wenn beide Felder `cwd`+`timestamp` da sind).
        # Eine `bridge-session`-Zeile bricht NICHT ab: Sessions aus `/compact`
        # oder `resume` beginnen mit einer `bridge-session`-Markerzeile, oft
        # gefolgt von `queue-operation`-Zeilen — die ECHTE Ereigniszeile mit
        # `cwd`/`timestamp`/`entrypoint` steht erst dahinter (H2/H3). Wir merken
        # den Bridge-Start nur vor und scannen weiter zur ersten Datenzeile.
        nonlocal cwd, ts, entrypoint, saw_bridge_start
        if not line:
            return False
        try:
            d = _json.loads(line)
        except (ValueError, _json.JSONDecodeError):
            d = None
        if isinstance(d, dict):
            if d.get("type") == "bridge-session":
                saw_bridge_start = True
            if cwd is None and d.get("cwd"):
                cwd = d["cwd"]
                # entrypoint ist co-lokalisiert mit cwd (dieselbe Kopf-Zeile) —
                # kein zweiter Lesepfad. Fehlt das Feld → "" (deterministisch).
                entrypoint = d.get("entrypoint") or ""
            if ts is None and d.get("timestamp"):
                ts = d["timestamp"]
            if cwd and ts:
                return True
        return False

    try:
        # Binär + selbst an ``\n`` trennen: nur so ist der Byte-Deckel wirksam,
        # bevor eine überlange Einzelzeile komplett gelesen wäre (FIX 2).
        with open(path, "rb") as fh:
            buf = b""
            done = False
            while not done:
                # Byte-Deckel VOR dem nächsten Block prüfen — nie mehr als
                # MAX_SCAN_BYTES aus der Datei ziehen (höchstens ein Block Überhang).
                if scanned_bytes >= MAX_SCAN_BYTES:
                    break
                chunk = fh.read(SCAN_CHUNK_BYTES)
                if not chunk:
                    # EOF — der Puffer-Rest ist die letzte (ungeterminierte) Zeile.
                    if buf:
                        scanned_lines += 1
                        _consume(buf.decode("utf-8", "replace").strip())
                    break
                scanned_bytes += len(chunk)
                buf += chunk
                # An Zeilenumbrüchen aufteilen; das letzte Segment kann eine
                # unvollständige Zeile sein → im Puffer belassen.
                parts = buf.split(b"\n")
                buf = parts.pop()
                for raw_b in parts:
                    scanned_lines += 1
                    if _consume(raw_b.decode("utf-8", "replace").strip()):
                        done = True
                        break
                    if scanned_lines >= MAX_SCAN_LINES:
                        done = True
                        break
    except OSError:
        # Unlesbar (Race, Rechte) — mit dem, was wir haben, weitermachen.
        pass

    # Datei-`mtime` IMMER mitgeben (W-SICHT-RECENCY-1): Signal für „zuletzt
    # benutzt" — die `.jsonl` wird bei JEDER neuen Nachricht angefasst, ihre
    # mtime steigt also mit der letzten Aktivität (kein teures Datei-Ende-Lesen).
    # STRIKT GETRENNT vom `mtime_used`-Flag unten: `mtime` ist ein Roh-Signal für
    # die Sortierung und bleibt gesetzt, auch wenn die ANZEIGE-Zeit ein echter
    # `timestamp` aus der Datei ist. `mtime_used` markiert dagegen NUR den
    # Zeit-FALLBACK (Anzeige stammt aus der mtime, weil kein `timestamp` da war).
    # Fehlt die Datei (Race/Rechte) → `mtime` = None (Sortierung: ans Ende).
    try:
        mtime_epoch = _os.path.getmtime(path)
    except OSError:
        mtime_epoch = None

    # Echter Bridge-Stub NUR am Scan-Ende festgestellt (analog zum mtime-
    # Fallback): eine Datei ist genau dann ein leerer Bridge-Stub, wenn sie eine
    # `bridge-session`-Startzeile trägt UND nirgends (bis zum Deckel) ein `cwd`
    # gefunden wurde. Bridge-Präambel + echte Datenzeile → kein Stub, wird gelistet.
    is_bridge = saw_bridge_start and cwd is None
    mtime_used = False
    if not is_bridge and ts is None and mtime_epoch is not None:
        # Letzter Ausweg für die ANZEIGE-Zeit: Datei-mtime als UTC-ISO, klar
        # geflaggt (nutzt dasselbe schon ermittelte `mtime_epoch`).
        ts = _dt.datetime.fromtimestamp(
            mtime_epoch, tz=ZoneInfo(_ZONE_UTC)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        mtime_used = True
    return {
        "is_bridge": is_bridge,
        "cwd": cwd,
        "timestamp": ts,
        "entrypoint": entrypoint,
        "mtime": mtime_epoch,
        "mtime_used": mtime_used,
        "scanned_lines": scanned_lines,
        "scanned_bytes": scanned_bytes,
    }


def label_from_jsonl(path: str) -> str:
    """Datei-Weg für W3. Liefert das fertige Label — oder
    ``BRIDGE_SKIP_SENTINEL`` für einen ``bridge-session``-Stub (nicht gelistet,
    **nicht** mtime-beschriftet). Alte Sessions bekommen bewusst nur
    ``Set | Zeit`` (kein verlässliches Initiative-Signal im Altbestand).
    """
    meta = extract_meta(path)
    if meta["is_bridge"]:
        return BRIDGE_SKIP_SENTINEL
    cwd = meta["cwd"] or "??"
    label = compose_label(cwd, meta["timestamp"])
    if meta["mtime_used"]:
        label += MTIME_FLAG
    return label


import wurzeln as _wurzeln  # noqa: E402 (W-BAUSYS-UMZUG-A: Ort aus der einen Quelle (Register-Zeile rolle=bau_system))
DEFAULT_MAIN_ROOT = _wurzeln.DEFAULT_MAIN_ROOT

# Bauplan-Verzeichnisse (relativ zu main_root), in denen die Welle-ID gesucht
# wird — read-only, fail-soft; die GLOBS-Menge kommt aus der einen Quelle
# `papier_pfade` (Hygiene-C24 liest dieselbe Menge).
import papier_pfade as _papier_pfade  # noqa: E402
_BAUPLAN_GLOBS = _papier_pfade.bauplan_globs()


def _bauplan_fingerprint(main_root):
    """Billiger Aggregat-Fingerabdruck der Bauplan-Glob-mtimes (nur ``stat``,
    KEINE Datei-Reads) — ändert sich, sobald eine Bauplan-Datei angefasst/ergänzt/
    entfernt wird. STABIL über Prozesse (md5, nicht ``hash()`` — das ist pro
    Prozess gesalzen). Fehler → ``""``."""
    wurzel = main_root or DEFAULT_MAIN_ROOT
    teile = []
    try:
        for muster in _BAUPLAN_GLOBS:
            for pfad in sorted(_glob.glob(_os.path.join(wurzel, muster))):
                if not _papier_pfade.ist_papier_bauplan(_os.path.relpath(pfad, wurzel)):
                    continue
                try:
                    teile.append(pfad + ":" + str(_os.path.getmtime(pfad)))
                except OSError:
                    continue
    except Exception:
        return ""
    roh = "\n".join(teile)
    return str(len(teile)) + ":" + _hashlib.md5(roh.encode("utf-8")).hexdigest()  # noqa: S324 - mtime-Fingerabdruck fuer Bauplan-Cache, keine Sicherheit


# --- __-Ende-Ableitung (zustandslos aus Prompt + JSONL-Historie) ------------

def _marker_aus_zeile(raw_bytes):
    """Eine JSONL-Zeile (bytes) → ``orient``/``exit``, wenn sie ein user-Prompt
    (``type=="user"``) mit genau diesem String-Inhalt (getrimmt, klein) ist;
    sonst ``None``. Fail-soft."""
    if not raw_bytes:
        return None
    try:
        d = _json.loads(raw_bytes.decode("utf-8", "replace").strip())
    except Exception:
        return None
    if not isinstance(d, dict) or d.get("type") != "user":
        return None
    msg = d.get("message")
    if not isinstance(msg, dict):
        return None
    content = msg.get("content")
    if not isinstance(content, str):
        return None
    c = content.strip().lower()
    return c if c in ("orient", "exit") else None


def letzter_sitzungs_marker(jsonl_pfad):
    """Jüngster Sitzungs-Marker (``orient``/``exit``) aus der Session-JSONL,
    RÜCKWÄRTS blockweise gelesen (Datei vom Ende, ``SCAN_CHUNK_BYTES``-Blöcke, bis
    der erste = jüngste Treffer gefunden ist — im Normalfall kein Voll-Scan). Sucht
    NUR ``{"type":"user", "message":{"content": "orient"|"exit"}}`` (getrimmt,
    klein, exakt). SEPARATER Scanner — ``extract_meta`` bleibt unangetastet.
    Fail-soft: kein Pfad / Fehler / kein Marker → ``None``."""
    if not jsonl_pfad:
        return None
    try:
        with open(jsonl_pfad, "rb") as fh:
            fh.seek(0, _os.SEEK_END)
            pos = fh.tell()
            rest = b""
            while pos > 0:
                read_size = SCAN_CHUNK_BYTES if pos >= SCAN_CHUNK_BYTES else pos
                pos -= read_size
                fh.seek(pos)
                block = fh.read(read_size) + rest
                teile = block.split(b"\n")
                # Erstes Segment kann unvollständig sein (setzt sich im früheren
                # Block fort) → für die nächste (frühere) Iteration aufheben.
                if pos > 0:
                    rest = teile[0]
                    vollstaendig = teile[1:]
                else:
                    rest = b""
                    vollstaendig = teile
                for raw in reversed(vollstaendig):
                    marker = _marker_aus_zeile(raw)
                    if marker:
                        return marker
    except Exception:
        return None
    return None


def _soll_inaktiv_praefix(prompt, jsonl=None):
    """Zustandslose ``__``-Ableitung: aktueller Prompt ZUERST (``exit``→True,
    ``orient``→False), sonst Rückfall auf den jüngsten JSONL-Marker
    (``letzter_sitzungs_marker``). Neutraler Prompt + kein Marker → False.
    Fail-soft → False."""
    try:
        p = (prompt or "").strip().lower()
        if p == "exit":
            return True
        if p == "orient":
            return False
        return letzter_sitzungs_marker(jsonl) == "exit"
    except Exception:
        return False


# --- CLI (W-TITEL-RESOLVE): dünner Einstieg für den globalen Hook -----------

def compute_live_label(initiative=None, sid=None, jsonl=None, cwd=None,
                       zeit_override_iso=None,
                       prompt=None):
    """**EINE** Live-Label-Kette `Set | Zeit [| Initiative]` (Ein-Werkzeug-
    Prinzip): ``env CLAUDE_CODE_SESSION_ID → glob ~/.claude/projects/*/<sid>.jsonl
    → extract_meta → compose_label``. **Beide** Aufrufer nutzen diese eine
    Implementierung — die CLI/der Hook (via ``main``) UND
    das frühere Orientierungs-Skript (gelöscht; ``session_label`` ist der
    gemeinsame, kopplungsfreie Wohnort).

    **Fail-soft in jedem Miss:** kein sid / keine Datei / kein **echter**
    timestamp (mtime-Fallback zählt nicht) → Label ohne Zeit-Feld. ``cwd`` ist
    die Set-Basis (reno reicht ``setr``); fehlt sie, greift ``os.getcwd()``. Eine
    aus der JSONL gelesene ``cwd`` überschreibt die Basis (Set aus der echten
    Session). ``zeit_override_iso`` gewinnt als Injektionspunkt über die
    JSONL-Zeit und überspringt die Datei-Auflösung ganz (Basis-cwd bleibt).
    ``sid``/``jsonl``/``cwd`` sind weitere Injektionspunkte (Test). Nie eine
    Exception nach außen. Rückgabe: das Label (str) oder ``None`` nur, wenn die
    Rechnung gänzlich scheitert.

    **SYS-TITEL-AUTO-01 (W-HOOK-VOLL):** ``prompt`` (der
    aktuelle Hook-Prompt) steuert das ``__``-Ende-Zeichen zustandslos: ist
    ``prompt`` gesetzt und die Ableitung (``_soll_inaktiv_praefix``: Prompt zuerst,
    sonst jüngster JSONL-Marker) inaktiv, wird dem Label ``__`` vorangestellt.
    Ohne ``prompt`` (heutige Direkt-Aufrufer) bleibt das Label unverändert."""
    try:
        base_cwd = cwd or _os.getcwd()
        timestamp = None
        if zeit_override_iso:
            # Injektionspunkt: gesetzte Zeit gewinnt, KEINE JSONL-Zeit/-cwd.
            timestamp = zeit_override_iso
        else:
            if sid is None:
                sid = _os.environ.get("CLAUDE_CODE_SESSION_ID")
            if jsonl is None and sid:
                treffer = _glob.glob(_os.path.join(
                    _os.path.expanduser("~/.claude/projects/*/"),
                    sid + ".jsonl"))
                jsonl = treffer[0] if treffer else None
            if jsonl:
                meta = extract_meta(jsonl)
                if meta.get("cwd"):
                    base_cwd = meta["cwd"]
                # mtime-Fallback ist KEINE echte Startzeit → dann kein Zeit-Feld.
                if meta.get("timestamp") and not meta.get("mtime_used"):
                    timestamp = meta["timestamp"]
        label = compose_label(base_cwd, timestamp, initiative)
        # __-Ende-Zeichen NUR im CLI/Hook-Weg (prompt gesetzt); zustandslos.
        if label and prompt is not None and _soll_inaktiv_praefix(prompt, jsonl):
            label = label if label.startswith("__") else "__" + label
        return label
    except Exception:
        return None


def main(argv=None):
    """CLI-Einstieg: druckt das Live-Label auf stdout (Exit 0). Kann kein Label
    gerechnet werden, bleibt stdout leer und der Exit ist ungleich 0 — so bleibt
    der aufrufende Hook fail-soft (er nutzt dann sein bisheriges Verhalten)."""
    import argparse as _argparse
    p = _argparse.ArgumentParser(
        description="Rechnet das Live-Session-Label 'Set | Zeit [| Initiative]'.")
    p.add_argument("--initiative", default=None,
                   help="Optionales drittes Feld (Initiative/Welle).")
    p.add_argument("--sid", default=None,
                   help="Session-ID; Default: env CLAUDE_CODE_SESSION_ID.")
    p.add_argument("--jsonl", default=None,
                   help="Direkter JSONL-Pfad (Test/Vorberechnung).")
    p.add_argument("--cwd", default=None,
                   help="cwd-Basis für das Set; Default: JSONL-cwd bzw. os.getcwd().")
    p.add_argument("--prompt", default=None,
                   help="Aktueller Hook-Prompt; steuert das __-Ende-Zeichen "
                        "(exit→__, orient→kein __, sonst JSONL-Historie).")
    p.add_argument("--zeit-override", dest="zeit_override", default=None,
                   help="Zeit-Feld direkt setzen (ISO-UTC; W-OC-TITEL-VOLLFORM-1: "
                        "OpenCode liefert die Sitzungs-Startzeit, hier gibt es "
                        "keine Claude-JSONL). Fail-soft: fehlt/unparsbar → "
                        "heutiges Verhalten ohne Zeit-Feld. Nur der Live-Label-"
                        "Weg (--cwd); --set-cwd bleibt unverändert.")
    p.add_argument("--set-cwd", dest="set_cwd", default=None,
                   help="Dünne Exposition (W-OC-ALLTAG-1): druckt GENAU den "
                        "Rückgabewert von set_from_cwd(<verzeichnis>) als eine "
                        "Zeile stdout — kein Label, keine Zusatzlogik.")
    args = p.parse_args(argv)
    # Dünner Transport-Weg: der Wert wird nur durchgereicht (1:1, W-OC-ALLTAG-1
    # §3.3); keine Whitelist, keine Revalidierung, keine eigene Fehlerpolitik.
    if args.set_cwd is not None:
        print(set_from_cwd(args.set_cwd))
        return 0
    # CLI/Hook-Weg: --prompt steuert das __-Ende-Zeichen;
    # --zeit-override reicht die gesetzte Zeit an den bestehenden
    # Injektionspunkt weiter (compute_live_label docstring) — keine neue
    # Validierung: fail-soft bleibt in compute_live_label/_berlin_time.
    label = compute_live_label(sid=args.sid, jsonl=args.jsonl, cwd=args.cwd,
                               zeit_override_iso=args.zeit_override,
                               initiative=args.initiative,
                               prompt=args.prompt)
    if not label:
        return 1
    print(label)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
