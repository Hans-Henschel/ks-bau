"""Lokaler zweiter Bericht im gemeinsamen Audit-Weg (#3236 E9).

Kein Verdict-Geber, kein Review beim Landen. Der Adapter besitzt die
Lebenszeichen-Erkennung; hier gibt es weder Laufuhr noch Wiederholung.
"""
from __future__ import annotations

from datetime import date
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import subprocess
import sys

# #3236: ticket_sitzung importiert auch aus einem fremden Werkstueck heraus.
# utils liegt im Steuer-Root, nicht im scripts-Verzeichnis des Direktaufrufs.
SKRIPTE = Path(__file__).resolve().parent
if str(SKRIPTE.parent) not in sys.path:
    sys.path.insert(0, str(SKRIPTE.parent))
from utils import atomic_write_text as _atomic_write_text
import ausfall_beleg
import secret_scan
import pruef_zeilen
import start_hilfe

# E8 und E9.0 Runde 2; ein expliziter Aufruf, kein Modellwechsel.
REVIEW_MODELL = "claude-opus-5-6"  # Opus 5.5 raus, 5.6 rein: Hans 2026-12-21 (#5277)
REVIEW_STUFE = "medium"
QUELLBEREICH = ["."]  # gesamtes Werkstueck, Markdown im Baum ausgenommen


def atomic_write_text(*args, **kwargs):
    # Gegencheck stdout bleibt ausschliesslich sein JSON-Umschlag.
    with redirect_stdout(sys.stderr):
        return _atomic_write_text(*args, **kwargs)


def _lauf(repo, argv):
    return subprocess.run(argv, cwd=str(repo), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="strict", check=False, **start_hilfe.verborgen_kwargs())


def _git(repo, *args):
    res = subprocess.run(["git", "-C", str(repo), *args], stdin=subprocess.DEVNULL,
                         capture_output=True, text=True, encoding="utf-8",
                         errors="strict", timeout=15, check=False,
                         **start_hilfe.verborgen_kwargs())
    # 15 s: vorhandene technische Git-Systemgrenze, kein Modell-Zeitlimit.
    if res.returncode:
        raise pruef_zeilen.PruefZeilenFehler("Audit-Git: " + res.stderr.strip())
    return res.stdout.strip()


def kontext(repo, ticket, lauf, plan_docs, *, plan_wurzel=None):
    """Einmal vor den Quellen festhalten; kein HEAD des Steuerordners."""
    import ticket_sitzung as ts
    if not str(ticket).isdigit():
        raise pruef_zeilen.PruefZeilenFehler("Audit: ungueltige Ticketnummer")
    if not isinstance(lauf, str) or re.fullmatch(r"[A-Za-z0-9_-]+", lauf) is None:
        raise pruef_zeilen.PruefZeilenFehler("Audit: ungueltige Laufkennung")
    repo = Path(repo).resolve()
    basis = _git(repo, "merge-base", "origin/main", "HEAD")
    kopf = _git(repo, "rev-parse", "HEAD")
    # #3236: Der belegte /code-review-Aufruf liest basis..kopf, nicht den
    # Index/Arbeitsbaum. Vor jedem Quellenstart muss deshalb aller Code im
    # Kopf enthalten sein. Papiernachtraege bleiben wie beim Bau-Hash frei.
    # Kein Ausfall-Fallback: ungepruefter Code ist ein Audit-Vertragsfehler.
    # #3236: nur lesen; kein optionales Index-Refresh/Schloss im Audit.
    geaendert = _git(repo, "--no-optional-locks", "diff", "--name-only", "--no-renames", "-z",
                    "HEAD", "--", *QUELLBEREICH)
    neu = _git(repo, "ls-files", "--others", "--exclude-standard", "-z",
               "--", *QUELLBEREICH)
    if any(p and not p.lower().endswith(".md")
           for p in (geaendert + "\0" + neu).split("\0")):
        raise pruef_zeilen.PruefZeilenFehler(
            "Audit: uncommittierter Code liegt ausserhalb des Review-Bereichs; "
            "Bau vor dem Audit committen")
    daten = dict(schema=1, ticket=str(ticket), lauf=lauf, basis=basis, kopf=kopf,
                 bereich=list(QUELLBEREICH), baum=ts._audit_baum(repo, QUELLBEREICH),
                 baum_vertrag=pruef_zeilen.AUDIT_BAUM_VERTRAG,
                 abgeschlossen=False, quellen={})
    if plan_wurzel is None:
        plan_wurzel = SKRIPTE.parent
    docs = [os.path.relpath(p, plan_wurzel) if os.path.isabs(p) else p for p in plan_docs]
    fp, paare = pruef_zeilen.plan_stand(plan_wurzel, docs)
    daten.update(fingerabdruck=fp, plan_paare=[list(p) for p in paare])
    return daten


def letzte_fundantwort(stream):
    """Nur die letzte zugehoerige Fork-Antwort; nie result/aeusseres Resumee."""
    if not isinstance(stream, list) or not stream:
        raise ValueError("zugeordneter Review-Stream fehlt")
    antwort, identitaet, rezept = None, None, []
    for zeile in stream:
        event = json.loads(zeile)
        if not isinstance(event, dict):
            raise ValueError("Review-Stream: kein Ereignisobjekt")
        # Rezept wortgetreu aus dem vom Produkt gesendeten Auftrag erhalten.
        if (event.get("type") == "system" and event.get("subtype") == "task_started"
                and event.get("description") == "/code-review"):
            rezept.append(event["prompt"])
        if (event.get("type") != "assistant"
                or event.get("parent_tool_use_id") != "forked-command-code-review"):
            continue
        kennung = (event["session_id"], event["agent_id"])
        if identitaet is not None and identitaet != kennung:
            raise ValueError("fremde Review-Mitschrift: mehrere Fork-Identitaeten")
        identitaet = kennung
        texte = [b["text"] for b in event["message"]["content"] if b["type"] == "text"]
        if texte:
            antwort = "\n".join(texte)
    if antwort is None or not antwort.strip():
        raise ValueError("letzte zugehoerige Fundantwort fehlt/leer")
    return antwort, rezept


def funde_lesen(text):
    """Externe Grenze: gemessenes JSON, explizit (none), nummerierte Liste."""
    if not text.strip():
        raise ValueError("leere Fundantwort")
    if text.strip().casefold() == "(none)":
        return []
    bloecke = list(re.finditer(r"```json\s*\n(.*?)\n```", text, re.DOTALL))
    if len(bloecke) > 1:
        # E9.0 belegt EINEN JSON-Block. Mehrere sind ein unbekanntes Format;
        # keinesfalls nur den ersten uebernehmen und weitere Funde abschneiden.
        raise ValueError("mehrere JSON-Fundbloecke: unbekanntes Fundformat")
    kandidat = bloecke[0].group(1) if bloecke else text.strip()
    if kandidat.startswith("["):
        daten = json.loads(kandidat)
        if not isinstance(daten, list):
            raise ValueError("Fundantwort ist keine Liste")
        for fund in daten:
            if (not isinstance(fund, dict) or not isinstance(fund.get("summary"), str)
                    or not fund["summary"].strip()):
                raise ValueError("Fund ohne summary")
            if "severity" in fund and (not isinstance(fund["severity"], str)
                                       or not fund["severity"].strip()):
                raise ValueError("unlesbarer Schweregrad")
        return [{"text": json.dumps(f, ensure_ascii=False),
                 "schweregrad": f["severity"] if "severity" in f else "nicht geliefert"}
                for f in daten]
    muster = r"(?m)^\s*(\d+)[.)]\s+"
    treffer = list(re.finditer(muster, text))
    if treffer and not text[:treffer[0].start()].strip():
        if [int(m.group(1)) for m in treffer] != list(range(1, len(treffer) + 1)):
            raise ValueError("Fundaufzaehlung lueckenhaft")
        funde = [text[m.end():treffer[i + 1].start() if i + 1 < len(treffer)
                       else len(text)].strip() for i, m in enumerate(treffer)]
        if all(funde):
            return [{"text": f, "schweregrad": "nicht geliefert"} for f in funde]
    raise ValueError("unbekanntes Fundformat (kein Null-Fund-Ergebnis)")


def _ausfall(repo, ticket, grund, roh, runner, *, modell=REVIEW_MODELL,
             quelle="code-review"):
    print("[%s] Ausfall: %s" % (quelle, grund), file=sys.stderr)
    argv = [sys.executable, str(SKRIPTE / "befunde.py"), "add-ausfall",
            "--datum", date.today().isoformat(), "--set", "ticket-" + str(ticket),
            "--modell", modell, "--bild", "?", "--grund", grund,
            "--beleg", roh.relative_to(repo).as_posix()]
    try:
        res = runner(repo, argv)
        if res.returncode:
            raise ValueError("Exit %s: %s" % (res.returncode, res.stderr))
        if not res.stdout.strip():
            raise ValueError("Aktenstatus fehlt in Befund-Antwort")
        return res.stdout.strip()
    except (OSError, ValueError) as exc:
        meldung = "Ausfall-Akte fehlgeschlagen: %s" % exc
        print("[%s] %s" % (quelle, meldung), file=sys.stderr)
        return meldung


def _mit_ursache(grund, befund):
    """Ursache aus dem Rohtext an den Akten-Grund haengen (#5345 Runde 2).

    Text = `ausfall_beleg.akten_text(gegencheck.ausfall_rohtext(befund))[0]`;
    leer -> `kein Anbieter-Fehlertext`. Traegt der Rohtext ein Secret-Muster,
    wird es nicht durchgereicht, sondern als `gesperrte Ausgabe (Secret-Muster)`
    benannt; der Lauf bricht deswegen nicht ab. `gegencheck` erst hier
    importieren: es laedt `audit_code_review` (Kreis-Import).
    """
    import gegencheck
    roh = gegencheck.ausfall_rohtext(befund)
    if secret_scan.scan_text(roh, immer_fenster=True):
        text = "gesperrte Ausgabe (Secret-Muster)"
    else:
        text = ausfall_beleg.akten_text(roh)[0] or "kein Anbieter-Fehlertext"
    return grund + " · Ursache: " + text


def pruefen(repo, daten, *, runner=_lauf):
    """Bericht + Quell-Inventar, auch bei explizitem Ausfall. Keine Issue-Writes."""
    repo = Path(repo).resolve()
    ordner = repo / "_runtime" / "audit" / daten["ticket"] / daten["lauf"]
    ordner.mkdir(parents=True, exist_ok=True)
    bericht, roh = ordner / "code_review.md", ordner / "code_review_roh.txt"
    quelle = {"status": "nicht anwendbar", "fund_ids": [],
              "bericht": bericht.relative_to(repo).as_posix()}
    dateien = _git(repo, "--no-optional-locks", "diff", "--name-only", "--no-renames",
                   daten["basis"] + ".." + daten["kopf"]).splitlines()
    kopftext = ("# /code-review (#3236)\n\nBasis: %s\nKopf: %s\n"
                "Angeforderte Syntax-Stufe: %s (kein Beleg der Produkt-Rezeptwahl)\n"
                "Modell: %s\n\n" % (daten["basis"], daten["kopf"],
                                     REVIEW_STUFE, REVIEW_MODELL))
    if not dateien or all(p.lower().endswith(".md") for p in dateien):
        quelle["grund"] = "leerer Diff" if not dateien else "reiner Papier-Audit"
        atomic_write_text(bericht, kopftext + "Status: nicht anwendbar\nGrund: "
                          + quelle["grund"] + "\n", caller_hint="audit-code-review")
        return quelle
    prompt = ordner / "code_review_prompt.txt"
    atomic_write_text(prompt, "/code-review medium --max-findings all %s..%s\n"
                      % (daten["basis"], daten["kopf"]), caller_hint="audit-code-review")
    argv = [sys.executable, str(SKRIPTE / "cli_adapter.py"), "run", "--cli", "claude",
            "--lauf-rolle", "pruefer-audit", "--model", REVIEW_MODELL,
            "--prompt-file", str(prompt), "--claude-setting-sources", "user",
            "--workspace-root", str(repo), "--claude-code-review"]
    try:
        res = runner(repo, argv)
        # Auch lokale Rohbelege sind Ablagen: den gesamten Umschlag inklusive
        # stderr/Metadaten VOR dem ersten Writer pruefen, nicht erst die Funde.
        rohausgabe = res.stdout + "\nSTDERR:\n" + res.stderr
        if secret_scan.scan_text(rohausgabe, immer_fenster=True):
            raise ValueError("gesperrte Ausgabe: Secret-Muster; Text zurueckgehalten")
        atomic_write_text(roh, rohausgabe, caller_hint="audit-code-review-roh")
        envelope = json.loads(res.stdout)
        meta = envelope["meta"]
        if res.returncode != 0 or meta["returncode"] != 0 or meta["run_status"] != "ok":
            raise ValueError(_mit_ursache(
                "Adapter-/Prozessausfall: %s/%s/%s"
                % (res.returncode, meta["returncode"], meta["run_status"]), meta))
        text, rezept = letzte_fundantwort(meta["code_review_stream"])
        funde = funde_lesen(text)
        # Zusaetzlich die dekodierte Ausgabe pruefen, inkl. Rezept.
        if secret_scan.scan_text(text + "\n" + "\n".join(rezept), immer_fenster=True):
            raise ValueError("gesperrte Ausgabe: Secret-Muster; Text zurueckgehalten")
        ids = ["cr-%s-%s-%s" % (daten["lauf"], daten["kopf"][:7], i)
               for i in range(1, len(funde) + 1)]
        detail = "\n\n".join("## %s\nSchweregrad: %s\n%s" % (
            fid, fund["schweregrad"], fund["text"]) for fid, fund in zip(ids, funde))
        # #3392 S58: JSON-Escapes werden erst beim Dekodieren zu Klartext. Den
        # fertigen Berichtstext (inkl. dekodierter Fundtexte) vor dem Schreiben
        # scannen, nicht nur die Rohantwort.
        fertig = (kopftext + "Status: erfolgreich\n\nProdukt-Auftrag (wortgetreu):\n\n"
                  + ("\n\n".join(rezept) if rezept else "nicht geliefert")
                  + "\n\n" + detail
                  + "\n\n## Zugeordnete Rohantwort\n\n" + text)
        if secret_scan.scan_text("\n".join(f["text"] for f in funde) + "\n" + fertig,
                                 immer_fenster=True):
            raise ValueError("gesperrte Ausgabe: Secret-Muster; Text zurueckgehalten")
        quelle.update(status="erfolgreich", fund_ids=ids)
        text = fertig
    except (OSError, ValueError, KeyError, TypeError) as exc:
        grund = "Code-Review-Ausfall: %s" % exc
        # Auch Parserfehler koennen fremden Text tragen: nie ungeprueft ausgeben.
        if secret_scan.scan_text(grund, immer_fenster=True):
            grund = "Code-Review-Ausfall: gesperrte Ausgabe (Secret-Muster)"
        if not roh.exists():
            atomic_write_text(roh, grund, caller_hint="audit-code-review-startfehler")
        akte = _ausfall(repo, daten["ticket"], grund, roh, runner)
        if secret_scan.scan_text(akte, immer_fenster=True):
            akte = "Ausfall-Akte: Ausgabe gesperrt (Secret-Muster)"
        quelle.update(status="ausfall", grund=grund, akte=akte)
        text = kopftext + "Status: Ausfall\n" + grund + "\nAktenstatus: " + akte
    atomic_write_text(bericht, text + "\n\nRohbeleg: " + roh.relative_to(repo).as_posix()
                      + "\n", caller_hint="audit-code-review")
    return quelle


def fremde_quelle(repo, daten, finding, nummer):
    """Alle Hinweise/Einwaende erhalten, auch NO-GO und verworfene Vorlaeufe."""
    quelle = finding["cli"] + "/" + finding["model"]
    ordner = Path(repo) / "_runtime" / "audit" / daten["ticket"] / daten["lauf"]
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / ("fremd-%s.md" % nummer)
    texte = list(dict.fromkeys(finding["einwaende"] + finding["hinweise"]))
    ids = ["gc-%s-%s-%s" % (daten["lauf"], nummer, i)
           for i in range(1, len(texte) + 1)]
    text = "\n\n".join("%s\n%s" % (fid, t) for fid, t in zip(ids, texte))
    erfolgreich = (finding["adapter_exit"] == 0 and finding["returncode"] == 0
                    and finding["verdict"] in ("GO", "NO-GO"))
    if erfolgreich:
        inhalt = text if texte else "keine Funde\n"
    else:
        # E9.4/F2: Ein fehlendes Urteil ist kein erfolgreicher Leerlauf.
        # Den Ausfall schon im verlinkten Rohbeleg ausweisen, bevor die
        # Akte geschrieben wird; so belegt auch ein Aktenfehler den Versuch.
        grund = _mit_ursache(
            "Pflichtpruefer-Ausfall: Adapter-Exit=%s, Prozess-Exit=%s, Urteil=%s"
            % (finding["adapter_exit"], finding["returncode"], finding["verdict"]),
            finding)
        inhalt = ("Status: Ausfall\nGrund: " + grund + "\n\n"
                  + finding["raw_output"] + "\n\n" + text)
    if secret_scan.scan_text(inhalt, immer_fenster=True):
        raise pruef_zeilen.PruefZeilenFehler("fremdes Audit: Ausgabe gesperrt (Secret)")
    # Ein Resume benutzt dieselben IDs und Berichtpfade. Den unveraenderlichen
    # Rohbeleg vor dem Schreiben vergleichen, nicht erst danach die ID-Menge:
    # gleiche IDs koennen sonst unbemerkt einen anderen Fundtext bezeichnen.
    if pfad.exists():
        if pfad.read_text(encoding="utf-8") != inhalt:
            raise pruef_zeilen.PruefZeilenFehler(
                "Audit-Resume: widerspruechlicher Rohbeleg: " + pfad.name)
    else:
        atomic_write_text(pfad, inhalt, caller_hint="audit-fremd")
    q = dict(status="erfolgreich" if erfolgreich else "ausfall",
             bericht=pfad.relative_to(repo).as_posix(), fund_ids=ids)
    if not erfolgreich:
        # Der Pflichtpruefer sperrt weiterhin ueber den bestehenden Exit-Vertrag.
        akte = _ausfall(repo, daten["ticket"], grund, pfad, _lauf,
                        modell=finding["model"], quelle=quelle)
        if secret_scan.scan_text(akte, immer_fenster=True):
            raise pruef_zeilen.PruefZeilenFehler("fremdes Audit: Aktenausgabe gesperrt (Secret)")
        q.update(grund=grund, akte=akte)
        # #3236 E9.4/F1: Ausfall beschreibt das Urteil, nicht die bereits
        # gelieferten Funde. Auch diese IDs bleiben einzuordnen.
    return quelle, q


class AuditLauf:
    """Ein gemeinsamer Abschluss fuer Graph/Hand, Versand ab erster Quelle."""

    def __init__(self, repo, ticket, lauf, plan_docs, *, plan_wurzel=None):
        self.repo = Path(repo).resolve()
        self.daten = kontext(self.repo, ticket, lauf, plan_docs, plan_wurzel=plan_wurzel)
        self.urteile = []
        self.kommentar_id = None
        self.nummer = 0
        import ticket_sitzung as ts
        for kommentar in ts._audit_kommentare_lesen(ticket):
            alt = pruef_zeilen.audit_inventar_lesen(kommentar["body"], ticket)
            if alt is None or alt["lauf"] != lauf:
                continue
            if self.kommentar_id is not None:
                raise pruef_zeilen.PruefZeilenFehler("Audit: doppelte Laufkennung")
            if alt.get("baum_vertrag") != pruef_zeilen.AUDIT_BAUM_VERTRAG:
                raise pruef_zeilen.PruefZeilenFehler(
                    "Audit-Resume: Abdruckvertrag veraltet; neues Audit erforderlich")
            for feld in ("ticket", "basis", "kopf", "bereich", "baum"):
                if alt[feld] != self.daten[feld]:
                    raise pruef_zeilen.PruefZeilenFehler("Audit-Resume: anderer Bau")
            self.daten = alt
            self.kommentar_id = str(kommentar["id"])
            gelesen = pruef_zeilen.lies_kommentar(kommentar["body"])
            self.urteile = [tuple(z.removeprefix("Prüfer: ").split(" · Urteil: ", 1))
                            for z in gelesen["urteile"]]

    def _sichern(self):
        import ticket_sitzung as ts
        self.kommentar_id = ts.audit_inventar_sichern(
            self.daten["ticket"], self.daten, self.urteile)

    def sichern(self, finding, nummer=None):
        self.nummer += 1
        if nummer is None:
            nummer = str(self.nummer)
        quelle, q = fremde_quelle(self.repo, self.daten, finding, nummer)
        urteil = (quelle + " [Versuch %s]" % nummer,
                  finding["verdict"] if finding["verdict"] is not None else "Ausfall")
        if urteil in self.urteile and quelle in self.daten["quellen"]:
            alt = self.daten["quellen"][quelle]
            if (not set(q["fund_ids"]).issubset(alt["fund_ids"])
                    or q["bericht"] not in alt["bericht"].split("; ")):
                raise pruef_zeilen.PruefZeilenFehler("Audit-Resume: widerspruechliche Quelle")
            return
        if quelle in self.daten["quellen"]:
            alt = self.daten["quellen"][quelle]
            q["fund_ids"] = alt["fund_ids"] + q["fund_ids"]
            q["bericht"] = alt["bericht"] + "; " + q["bericht"]
        self.daten["quellen"][quelle] = q
        self.urteile.append(urteil)
        self._sichern()

    def abschliessen(self):
        if self.kommentar_id is None:
            raise pruef_zeilen.PruefZeilenFehler("Audit ohne geliefertes Quell-Inventar")
        if "code-review" not in self.daten["quellen"]:
            self.daten["quellen"]["code-review"] = pruefen(self.repo, self.daten)
            self._sichern()
        if not self.daten["abgeschlossen"]:
            self.daten["abgeschlossen"] = True
            self._sichern()
        return {"audit_inventar": self.daten, "audit_kommentar_id": self.kommentar_id,
                "code_review": self.daten["quellen"]["code-review"]}
