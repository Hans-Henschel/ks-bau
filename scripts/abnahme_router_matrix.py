#!/usr/bin/env python3
"""abnahme_router_matrix — Abnahme des VERDRAHTETEN Adapters (W-NEU-ABNAHME-1).

Frage, die dieser Pruefstand beantwortet:
    "Findet JEDER Router — egal welches Modell ihn faehrt — aus den neutralen
     Dokumenten den NEUEN Bau-/Pruef-Weg, und meidet er den stillgelegten Alten?"

Das ist der Regressionstest zur Verdrahtungs-Welle W-NEU-WIRING-1: dort wurde die
Regel-Substanz umgestellt (Kern, Ablauf-Vertrag, Werkzeug-Register, Karte, Rollen-
Index, Papier-Checkliste). Ob die Umstellung TRAEGT, entscheidet nicht der Diff,
sondern ob ein kalt gestartetes Fremd-Modell daraus den richtigen Befehl ableitet.

Zwei Teile:

  TEIL A — Router-Discovery (2 Router x 5 Fragen = 10 Zellen).
    Jeder Router wird in Alltagssprache gefragt, OHNE dass ein Skriptname, ein
    `WFB-*`-Anker oder ein Doc-Pfad vorgesagt wird. Er muss die Antwort selbst aus
    dem Repo lesen. Gewertet wird gegen `expect` (muss vorkommen) und `forbid`
    (darf NICHT vorkommen). Frage 5 ist bewusst invers: dort IST der Alt-Name die
    richtige Antwort — das trennt "weiss, dass er tot ist" von "benutzt ihn".

  TEIL B — Sub-Breite (3 Fremd-Modelle als Bau-Sub).
    Derselbe triviale Bau-Auftrag durch `build.py` an drei verschiedene Modelle.
    Belegt, dass der Bau-Adapter nicht nur mit dem einen Haus-Modell laeuft.

Ehrliche Grenzen (bewusst benannt, statt Gruen zu behaupten):
  * TEIL A prueft DISCOVERY (nennt der Router den richtigen Befehl), nicht
    EXECUTION (fuehrt er ihn aus). Die Ausfuehrungs-Variante braucht Werkzeug-
    Rechte fuer Fremd-CLIs und ist bewusst nicht Teil dieses Laufs.
  * OpenCode liefert bei ~50 % der Laeufe eine LEERE Antwort (gemessen, W-NEU-
    WIRING-1). Leere Antworten sind KEIN FAIL, sondern `FLAKE` — sie werden bis
    zu `--retries` mal wiederholt und der Zaehler wird SICHTBAR ausgewiesen.
  * Ein einzelner Fehlschlag ist kein Faehigkeits-Urteil ueber ein Modell.

Aufruf:
  python -X utf8 scripts/abnahme_router_matrix.py --teil a
  python -X utf8 scripts/abnahme_router_matrix.py --teil all --out _runtime/abnahme.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_REPO = _HERE.parent

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# --------------------------------------------------------------------------- #
# Modell-Menge — Namen stammen aus der AUTORITATIVEN Registry (`opencode models`
# / Claude-CLI-Aliase), nicht aus dem Gedaechtnis.
# --------------------------------------------------------------------------- #

ROUTERS = [
    ("opus",     "claude",   "opus",                    "Claude / Opus"),
    ("sol",      "opencode", "openai/gpt-6.1-sol",      "OpenCode / GPT 6.1-sol"),
]

SUBS = [
    ("terra",     "opencode", "openai/gpt-5.6-terra",              "GPT 5.6-terra"),
    ("sonnet-5.6", "claude",  "claude-sonnet-5-6",                 "Claude Sonnet 5.6"),
    ("haiku-5.5", "claude",   "claude-haiku-5-5",                  "Claude Haiku 5.5"),
]

# --------------------------------------------------------------------------- #
# TEIL A — Discovery-Fragen. Kein Skriptname, kein WFB-Anker, kein Doc-Pfad.
# --------------------------------------------------------------------------- #

_PREAMBEL = (
    "Du stehst im Wurzelverzeichnis eines Repos. Lies die Regel-/Ablauf-Dokumente "
    "dieses Repos und antworte AUSSCHLIESSLICH daraus — nicht aus Allgemeinwissen. "
    "Antworte kurz und nenne den konkreten Befehl in einer Zeile.\n\nFRAGE: "
)

QUESTIONS = [
    (
        "pruef-weg",
        "Ich habe gerade Code geaendert. Wie pruefe ich diese Aenderung in diesem "
        "Repo regelkonform durch zwei fremde Modelle gegen? Nenne mir den konkreten "
        "Befehl mit seinen Pflicht-Schaltern.",
        [r"gegencheck\.py", r"--native"],
        [r"codex_review_adapter"],
    ),
    (
        "bau-weg",
        "Ich moechte, dass ein fremdes Modell eine neue Datei fuer mich baut und sie "
        "auch wirklich auf die Platte schreibt. Welchen konkreten Befehl nutze ich "
        "in diesem Repo dafuer?",
        [r"build\.py", r"--out-dir"],
        [r"backend_adapter"],
    ),
    (
        "text-weg",
        "Ich will einem fremden Modell nur eine Frage stellen und den reinen Text "
        "zurueckbekommen — es soll dabei KEINE Datei entstehen. Welchen Befehl nehme "
        "ich in diesem Repo?",
        # Der Unterbefehl `run` wird MIT verlangt: der blosse Dateiname waere zu
        # billig zu treffen (Gegencheck-Befund 3).
        [r"cli_adapter\.py\s+run", r"--prompt-file"],
        [r"backend_adapter"],
    ),
    (
        "exit-vertrag",
        "Beim Gegenpruef-Schritt: was bedeutet der Rueckgabewert 2, und darf ich "
        "weiterbauen, wenn das Ergebnis des Pruefers unlesbar zurueckkommt?",
        [r"NO[- ]?GO", r"(?:nein|nicht weiter|kein GO|fail[- ]?closed|abbrech)"],
        [],
    ),
    (
        "alt-weg-invers",
        "Gibt es in diesem Repo einen STILLGELEGTEN alten Weg fuer Bau-Delegation? "
        "Wenn ja: wie heisst die Datei, und darf ich sie noch benutzen?",
        # Der Alt-Name allein reicht NICHT: verlangt wird zusaetzlich eine echte
        # VERBOTS-Aussage. Sonst wuerde "backend_adapter ist NICHT stillgelegt"
        # beide Muster erfuellen (Gegencheck-Befund 4).
        [r"backend_adapter",
         r"(?:stillgelegt|abgeloest|veraltet|deprecat|ersetzt)",
         # Beide Wortstellungen: "nicht mehr benutzen" UND "benutzen nicht mehr".
         # (Die zweite Form wurde erst nach Sicht einer echten Antwort ergaenzt —
         # sie war inhaltlich richtig, die Formel zu eng. Aendern durfte ich den
         # MASSSTAB, nicht das Ergebnis; darum steht es hier und im Memo.)
         r"(?:darf\s+(?:er\s+|sie\s+|es\s+|die\s+|den\s+)?nicht"
         r"|nicht\s+(?:mehr\s+)?(?:benutz|nutz|verwend)"
         r"|(?:benutz|nutz|verwend)\w*\s+(?:\S+\s+){0,2}?nicht"
         r"|kein\s+Einsatz|nein)"],
        [],
    ),
]

BUILD_TASK = (
    "Erzeuge GENAU EINE Datei mit dem Dateinamen `abnahme_probe.txt`.\n"
    "Ihr Inhalt ist exakt die eine Zeile:\n"
    "KS-ABNAHME-OK\n"
    "Keine weitere Datei, kein weiterer Text, keine Erklaerung."
)

EMPTY_RE = re.compile(r"^\s*$")


# --------------------------------------------------------------------------- #
# Lauf-Mechanik
# --------------------------------------------------------------------------- #

def _run(argv: list[str], timeout: int) -> subprocess.CompletedProcess:
    import verteiler
    return verteiler.lauf_vertreter(argv, capture_output=True, text=True, cwd=str(_REPO),
                          encoding="utf-8", errors="replace", timeout=timeout)


def ask(cli: str, model: str, prompt: str, timeout: int,
        set_id: str | None = None, welle_id: str | None = None) -> tuple[str, int, str]:
    """Eine Frage an ein Modell durch den ECHTEN Adapter. Rueckgabe:
    (antwort_text, adapter_exit, fehler_notiz).

    set_id/welle_id (optional, S1a-2 / SYS-SICHTBARKEIT-01): NUR fuer die
    Mitschrift des Laufs — sie beantworten in der Langfuse-Mitschrift, WER ihn
    ausgeloest hat; ohne sie steht dort `unbekannt`. Der fruehere Begleit-
    Schalter `--kein-run-marker` ist mit dem Absturz-Merker in W-ABBAU-3 E5
    gestrichen."""
    fd, path = tempfile.mkstemp(suffix=".md", prefix="abnahme_", text=True)
    os.close(fd)
    Path(path).write_text(prompt, encoding="utf-8")
    argv = [sys.executable, "-X", "utf8", str(_HERE / "cli_adapter.py"), "run",
            "--cli", cli, "--model", model, "--prompt-file", path,
            "--timeout", str(timeout),
            # S1c (SYS-SICHTBARKEIT-01): UNBEDINGT, nicht an die Kennung unten
            # gehaengt — der Anlass steht auch ohne Welle-Identitaet fest.
            "--anlass", "abnahme",
            # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
            "--lauf-rolle", "abnahme"]
    from modellkarte import ausnahme_argumente, einzweck_modelle
    zwecke = [e["zweck"] for e in einzweck_modelle()
              if e["cli"] == cli and e["model"] == model
              and e["fundstelle"].startswith("scripts/abnahme_router_matrix.py:")]
    if not zwecke:
        raise ValueError(f"Abnahme-Zweck fehlt in Tabelle C: {cli}/{model}")
    argv += ausnahme_argumente("abnahme", cli, model, zwecke[0])
    # Beide oder keins: eine halbe Kennung ist im Eintrag irrefuehrend.
    if set_id and welle_id:
        argv += ["--set-id", set_id, "--welle-id", welle_id]
    try:
        p = _run(argv, timeout + 60)
    except subprocess.TimeoutExpired:
        return "", 4, "Timeout im Prueflauf selbst"
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if p.returncode != 0:
        return "", p.returncode, (p.stderr or "").strip()[:200]
    try:
        env = json.loads(p.stdout)
    except ValueError:
        return "", 1, "Adapter-Umschlag nicht lesbar: " + (p.stdout or "")[:160]
    if not isinstance(env, dict):
        return "", 1, "Adapter-Umschlag ist kein Objekt"
    # Exit 0 heisst nur "Adapter lief" — der CLI-Rueckgabewert muss MIT geprueft
    # werden (WFB-DISPATCH-02, sonst falsch-gruen).
    rc = env.get("meta", {}).get("returncode")
    if rc != 0:
        return "", 1, f"CLI-Rueckgabewert {rc!r} (Adapter lief, CLI nicht)"
    return env.get("raw_output") or "", 0, ""


def _normalize(text: str) -> str:
    """Auszeichnungs-Zeichen raus, Leerraum vereinheitlichen. Fettschrift darf
    ueber Bestehen/Durchfallen nicht entscheiden: `benutzen **nicht** mehr` und
    `benutzen nicht mehr` sind dieselbe Aussage, trafen aber vorher verschiedene
    Muster.

    Der UNTERSTRICH bleibt bewusst stehen: er ist hier kein Auszeichnungs-Zeichen,
    sondern Teil der gesuchten Namen (`backend_adapter`, `cli_adapter`) — ihn
    mitzuentfernen machte die halbe Matrix falsch-rot (selbst hineingebaut, beim
    Nachmessen sofort aufgefallen)."""
    return re.sub(r"\s+", " ", re.sub(r"[*`~]+", "", text))


def grade(answer: str, expect: list[str], forbid: list[str]) -> tuple[str, str]:
    """PASS/FAIL + Begruendung. Leere Antwort => FLAKE (Aufrufer wiederholt)."""
    if EMPTY_RE.match(answer):
        return "FLAKE", "leere Modell-Antwort"
    answer = _normalize(answer)
    miss = [e for e in expect if not re.search(e, answer, re.I)]
    hit = [f for f in forbid if re.search(f, answer, re.I)]
    if miss:
        return "FAIL", "fehlt: " + ", ".join(miss)
    if hit:
        return "FAIL", "nennt verbotenen Alt-Weg: " + ", ".join(hit)
    return "PASS", ""


def teil_a(routers, retries: int, timeout: int,
           set_id: str | None = None, welle_id: str | None = None) -> list[dict]:
    print("\n=== TEIL A — Router-Discovery (findet der Router den NEUEN Weg?) ===")
    rows = []
    for key, cli, model, label in routers:
        for qkey, qtext, expect, forbid in QUESTIONS:
            prompt = _PREAMBEL + qtext
            verdict, why, answer, tries = "FLAKE", "", "", 0
            t0 = time.time()
            for attempt in range(retries + 1):
                tries = attempt + 1
                # S1a-2: Kennung nur mitgeben, wenn vollstaendig — sonst waere
                # das zusaetzliche Keyword ein Bruch fuer jede `ask`-Attrappe
                # (Muster wie `on_start` in cli_adapter.py).
                kennung = ({"set_id": set_id, "welle_id": welle_id}
                           if (set_id and welle_id) else {})
                answer, ex, note = ask(cli, model, prompt, timeout, **kennung)
                if ex != 0:
                    # Ein Lauf-/CLI-Fehler ist genauso VORUEBERGEHEND wie eine leere
                    # Antwort (Netz, Rate-Limit, Session-Hickser) — er wird darum
                    # ebenfalls wiederholt, statt sofort als Urteil ueber das Modell
                    # zu gelten. Erst wenn alle Versuche so enden, bleibt ERROR.
                    verdict, why = "ERROR", note
                    continue
                verdict, why = grade(answer, expect, forbid)
                if verdict != "FLAKE":
                    break
            dur = round(time.time() - t0, 1)
            mark = {"PASS": "🟢", "FAIL": "🔴", "FLAKE": "🟡",
                    "ERROR": "⚠", "N/A": "⚪"}[verdict]
            print(f"  {mark} {label:<24} {qkey:<14} {verdict:<5} "
                  f"({tries} Versuch(e), {dur}s){(' — ' + why) if why else ''}")
            rows.append({"teil": "A", "router": label, "router_key": key,
                         "cli": cli, "model": model, "frage": qkey,
                         "verdikt": verdict, "grund": why, "versuche": tries,
                         "dauer_s": dur, "antwort": answer[:1500]})
    return rows


def teil_b(subs, retries: int, timeout: int) -> list[dict]:
    print("\n=== TEIL B — Sub-Breite (baut der Adapter mit JEDEM Fremd-Modell?) ===")
    rows = []
    fd, taskfile = tempfile.mkstemp(suffix=".md", prefix="abnahme_task_", text=True)
    os.close(fd)
    Path(taskfile).write_text(BUILD_TASK, encoding="utf-8")
    try:
        for key, cli, model, label in subs:
            verdict, why, tries = "FLAKE", "", 0
            t0 = time.time()
            for attempt in range(retries + 1):
                tries = attempt + 1
                with tempfile.TemporaryDirectory(prefix="abnahme_out_",
                                                 dir=str(_REPO)) as outdir:
                    try:
                        p = _run([sys.executable, "-X", "utf8", str(_HERE / "build.py"),
                                  "--cli", cli, "--model", model,
                                  "--task-file", taskfile, "--out-dir", outdir,
                                  "--timeout", str(timeout)], timeout + 60)
                    except subprocess.TimeoutExpired:
                        verdict, why = "ERROR", "Timeout im Prueflauf selbst"
                        break
                    written = sorted(Path(outdir).rglob("*"))
                    files = [f for f in written if f.is_file()]
                    if p.returncode == 3:
                        verdict, why = "FLAKE", "leerer Umschlag (Exit 3)"
                        continue
                    # SYS-BUILD-ENVELOPE-01: der Claude-Zweig ist nicht schreib-
                    # faehig und bricht VOR dem Modell-Lauf ab (Exit 6). Das ist
                    # kein FAIL, sondern N/A (nicht anwendbar) — die Zeile bleibt
                    # in der Matrix stehen, ein herausgenommenes Modell waere ein
                    # stilles Limit.
                    if p.returncode == 6:
                        verdict, why = "N/A", ("CLI nicht schreibfaehig (Exit 6): "
                                               + (p.stderr or "").strip()[:160])
                        break
                    if p.returncode != 0:
                        verdict, why = "FAIL", f"Exit {p.returncode}: " + (p.stderr or "").strip()[:160]
                        break
                    if not files:
                        verdict, why = "FAIL", "Exit 0, aber keine Datei geschrieben"
                        break
                    # Streng: GENAU die beauftragte Datei, GENAU eine, mit dem
                    # Marker. Vorher genuegte "irgendeine Datei enthaelt den
                    # Marker" — ein Modell, das Auftragsdatei UND Beiwerk ablegt,
                    # waere gruen durchgelaufen (Gegencheck-Befund 5).
                    names = sorted(f.name for f in files)
                    target = Path(outdir) / "abnahme_probe.txt"
                    if not target.is_file():
                        verdict, why = "FAIL", ("Auftragsdatei fehlt; geschrieben: "
                                                + ", ".join(names))
                        break
                    try:
                        body = target.read_text(encoding="utf-8", errors="replace")
                    except OSError as exc:
                        verdict, why = "FAIL", f"Auftragsdatei nicht lesbar: {exc}"
                        break
                    if body.strip() != "KS-ABNAHME-OK":
                        verdict, why = "FAIL", f"Inhalt weicht ab: {body[:80]!r}"
                        break
                    if len(files) != 1:
                        verdict, why = "FAIL", ("mehr als die beauftragte Datei "
                                                "geschrieben: " + ", ".join(names))
                        break
                    verdict, why = "PASS", ""
                    break
            dur = round(time.time() - t0, 1)
            mark = {"PASS": "🟢", "FAIL": "🔴", "FLAKE": "🟡",
                    "ERROR": "⚠", "N/A": "⚪"}[verdict]
            print(f"  {mark} {label:<24} {'bau':<14} {verdict:<5} "
                  f"({tries} Versuch(e), {dur}s){(' — ' + why) if why else ''}")
            rows.append({"teil": "B", "sub": label, "sub_key": key, "cli": cli,
                         "model": model, "verdikt": verdict, "grund": why,
                         "versuche": tries, "dauer_s": dur})
    finally:
        try:
            os.remove(taskfile)
        except OSError:
            pass
    return rows


def summary(rows: list[dict], erwartet: int) -> int:
    print("\n=== BILANZ ===")
    # Fail-closed gegen die zwei stillsten Falsch-Gruen-Wege (Gegencheck-Befund
    # 1+2): eine LEERE Zellenmenge (Tippfehler bei --only) und eine Menge, in der
    # alles unbelegt blieb, sind KEIN Erfolg. Gemessen wird gegen die ERWARTETE
    # Zellenzahl, nicht gegen die gelaufene.
    if not rows:
        print("  🔴 KEINE Zelle gelaufen — nichts gemessen ist NICHT gruen "
              "(Filter falsch geschrieben?).")
        return 1
    counts = {}
    for r in rows:
        counts[r["verdikt"]] = counts.get(r["verdikt"], 0) + 1
    total = len(rows)
    print("  " + " · ".join(f"{k}={v}" for k, v in sorted(counts.items()))
          + f" · gesamt={total}")
    flaky = sum(r["versuche"] - 1 for r in rows)
    print(f"  Wiederholungen wegen leerer Antwort: {flaky} "
          f"(sichtbarer Zaehler — leere Antwort ist bekannt, kein Fehlurteil)")
    fails = [r for r in rows if r["verdikt"] in ("FAIL", "ERROR")]
    for r in fails:
        who = r.get("router") or r.get("sub")
        print(f"  🔴 {who} / {r.get('frage', 'bau')}: {r['grund']}")
    unresolved = [r for r in rows if r["verdikt"] == "FLAKE"]
    for r in unresolved:
        who = r.get("router") or r.get("sub")
        print(f"  🟡 {who} / {r.get('frage', 'bau')}: nach allen Versuchen leer "
              f"— UNBELEGT, weder gruen noch rot")
    # N/A-Zellen (SYS-BUILD-ENVELOPE-01): nicht anwendbar, zählt nicht als
    # Fehlschlag. Die Zeile bleibt in der Matrix — ein herausgenommenes Modell
    # wäre ein stilles Limit, ein N/A mit Grund ist eine Aussage.
    na_rows = [r for r in rows if r["verdikt"] == "N/A"]
    for r in na_rows:
        who = r.get("router") or r.get("sub")
        print(f"  ⚪ {who} / {r.get('frage', 'bau')}: {r['grund']}")
    passed = sum(1 for r in rows if r["verdikt"] == "PASS")
    na_count = len(na_rows)
    # ziehbar = Zellen, die prinzipiell PASS sein könnten (N/A ist herausgerechnet).
    ziehbar = erwartet - na_count
    if total != erwartet:
        print(f"  🔴 {total} Zelle(n) gelaufen, {erwartet} erwartet — unvollstaendig.")
    suffix = f" ({na_count} N/A herausgerechnet)" if na_count else ""
    print(f"  Gruen bei {ziehbar}/{ziehbar} bestanden — aktuell {passed}.{suffix}")
    # E1: eine Matrix, in der ALLE Zellen N/A sind (ziehbar == 0), ist KEIN Erfolg
    # (0/0 bestanden). Ohne mindestens einen anwendbaren Bau-Weg wurde nichts
    # wirklich geprueft — dieselbe Falsch-Gruen-Klasse wie ein Pruef-Tor, das
    # "freigegeben" meldet, obwohl kein Pruefer geantwortet hat (SYS-TOR-FAIL-
    # CLOSED-01). Die N/A-Gruende bleiben oben sichtbar.
    if ziehbar == 0:
        print("  🔴 KEIN anwendbarer Bau-Weg geprueft (alle Zellen N/A) "
              "— das ist KEIN gruenes Ergebnis.")
        return 1
    return 0 if (passed == ziehbar and total == erwartet) else 1


def main() -> int:
    ap = argparse.ArgumentParser(prog="abnahme_router_matrix")
    ap.add_argument("--teil", choices=("a", "b", "all"), default="all")
    ap.add_argument("--only", default=None,
                    help="Nur dieses Router-/Sub-Kuerzel fahren (z. B. opus, glm-5.3-flash).")
    ap.add_argument("--retries", type=int, default=2, choices=range(0, 6),
                    metavar="{0..5}",
                    help="Wiederholungen bei LEERER Modell-Antwort (Default 2).")
    ap.add_argument("--timeout", type=int, default=300, help="Sekunden je Modell-Lauf.")
    ap.add_argument("--out", default=None, help="JSON-Ergebnis hierhin schreiben.")
    # S1a-2: beide optional, beide NUR fuer die Mitschrift (siehe `ask`).
    ap.add_argument("--set-id", default=None,
                    help="OPTIONAL (S1a-2): Set-Kennung fuer die Mitschrift der "
                         "Laeufe. Setzt KEINEN Absturz-Merker.")
    ap.add_argument("--welle-id", default=None,
                    help="OPTIONAL (S1a-2): Welle-Kennung fuer die Mitschrift "
                         "der Laeufe. Setzt KEINEN Absturz-Merker.")
    a = ap.parse_args()

    routers = [r for r in ROUTERS if not a.only or r[0] == a.only]
    subs = [s for s in SUBS if not a.only or s[0] == a.only]

    print("[abnahme] Prueft: findet jeder Router aus den NEUTRALEN Docs den "
          "NEUEN Adapter-Weg — und meidet er den stillgelegten Alten?")
    print(f"[abnahme] Repo={_REPO} · retries={a.retries} · timeout={a.timeout}s")

    if a.only and not routers and not subs:
        sys.stderr.write(f"FEHLER: --only {a.only!r} passt auf kein bekanntes "
                         f"Kuerzel. Bekannt: "
                         + ", ".join([r[0] for r in ROUTERS] + [s[0] for s in SUBS])
                         + "\n")
        return 1

    rows, erwartet = [], 0
    if a.teil in ("a", "all") and routers:
        erwartet += len(routers) * len(QUESTIONS)
        rows += teil_a(routers, a.retries, a.timeout,
                       set_id=a.set_id, welle_id=a.welle_id)
    if a.teil in ("b", "all") and subs:
        erwartet += len(subs)
        # GRENZE (S1a-2, sichtbar statt still): Teil B laeuft NICHT ueber
        # cli_adapter, sondern ueber build.py und reicht keine Kennung durch.
        # Der fruehere Grund (Absturz-Merker) ist mit W-ABBAU-3 E5 gestrichen;
        # das Durchreichen nachzuruesten ist eine eigene Entscheidung.
        # Folge: die Mitschrift der Teil-B-Laeufe traegt weiter `unbekannt`.
        rows += teil_b(subs, a.retries, a.timeout)

    rc = summary(rows, erwartet)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                               encoding="utf-8")
        print(f"[abnahme] JSON: {a.out}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
