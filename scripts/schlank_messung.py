#!/usr/bin/env python3
"""Messweg der Ziel-Karte (SYS-SCHLANK-01 E4.2): wie viel Arbeit landet schon schlank?

Rein lesend am Repo: kein Lock/Commit. --ci-wege laedt Artefakte nur in Wegwerf-Temp.
Netz ueber `gh pr list` / `gh api` GET bzw. `gh run download`.
Je Kalenderwoche (ISO, Montag-Sonntag, Zeitzone UTC wie `mergedAt`) aus gemergten PRs nach main:
  Landungen gesamt · Anteil ticket/ gegen welle/ im Zweignamen · Gegenprobe (PR-Marke weg:*,
  historische Stellung aus `historische_weg_stellung` oder injizierter Lesung) · Rebase-Wiederholungen (Marke rebase:<n>)
  · Halte an Hans (Standard: nicht messbar; --halte-per-events: labeled-Ereignisse + grund:<wert>)
dazu Zeilen in `scripts/*.py` und Byte des Kerns `AGENTS.md`.

Halte-Quelle (Audit-Nacharbeit 2026-10-22): die Ereignis-Spur wird ueber ALLE PR-Zustaende gelesen
(merged, offen, ungemergt geschlossen), Kandidaten aus `gh pr list --state all --search updated:...`.
Ein Halt zaehlt nach seinem Ereignisdatum, egal was spaeter mit dem PR passiert; wer nur `--state
merged` liest, sieht den Halt eines noch offenen oder verworfenen PRs nie und zeigte dann eine
falsche 0. Fehlt eine dieser Spuren (Abruf, Kuerzung), steht "nicht messbar" samt Grund da.

Definition "Landung" = ein gemergter Pull-Request nach main (gh `mergedAt`). Nur der PR traegt
Zweigname und Marken; der First-Parent-Merge-Commit wird mit `--ausgang` daneben gestellt (Ausgangswert).
Kein stilles Abschneiden: je `gh pr list`-Anfrage wird bis zu --limit+1 Treffer geholt. Kommt die
volle Anfragezahl zurueck, ist das der Beleg fuer weitere Treffer (volles Zeitfenster wird halbiert
und neu geholt; bleibt ein Einzeltag voll, steht GEKUERZT als Meldung im Ergebnis). Liegen genau
--limit oder weniger Treffer vor, ist die Zahl vollstaendig - kein Fehlalarm ohne Beleg.

  python scripts/schlank_messung.py [--wochen 4 | --von JJJJ-MM-TT --bis JJJJ-MM-TT] [--json]
                                    [--ausgang] [--halte-per-events] [--limit 1000] [--basis main] [--repo O/R]
Ereignisse: maximal --limit PR-Abrufe, je PR eine Seite mit bis zu 100 Ereignissen (GitHub-Maximum).
Weitere Seiten / fehlende Abrufe: keine Wochenzahl, laut nicht messbar statt Teilzahl.
Exit: 0 ok · 2 Fehler (gh/git/Argument, auch ein git-Fehler beim Ausgangswert) · 3 Ergebnis
gekuerzt/unvollstaendig (auch unlesbare scripts-Datei oder unlesbarer Kern-Byte-Zugriff).
"""
import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import ci_testweg, runner_namen, wurzeln

WURZEL = Path(__file__).resolve().parents[1]
LIMIT_VORGABE = 1000                      # Quelle: Bauplan B8 / gh-Manual (Vorgabe 30 schneidet still ab)
BASIS_VORGABE = "main"
KERN_DATEI = "AGENTS.md"
SCRIPTS_MUSTER = "scripts/*.py"           # git-Pfadmuster: `*` schliesst Unterordner ein
AUSGANG_VON, AUSGANG_BIS, AUSGANG_ZIEL = date(2026, 10, 5), date(2026, 10, 19), 426
# Bauplan B0 (Stand 2026-10-19): 465 First-Parent-Commits auf origin/main 05.-19.10.;
# Zaehlungsweise abweichend, Abgrenzung zur Ziel-Zahl unbelegt -> nur Groessenordnung.
BAUPLAN_MESSUNG = {"first_parent": 465, "fenster": "05.10.-19.10.", "abgrenzung": "unbelegt",
                   "nur_groessenordnung": True,
                   "quelle": wurzeln.REL_VORHABEN + "/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01.md, B0-Belege (2026-10-19)"}
LABEL_HALT = "wartet-auf-hans"
HALT_STANDARD_GRUND = "Marke wird vor der Landung entfernt"
EVENTS_PRO_SEITE = 100                    # GitHub REST List issue events: Maximum pro Seite
HALT_EVENT_QUELLE = ("gh api GET repos/OWNER/REPO/issues/NR/events; Kandidaten aus gh pr list --state all "
                     "(--search updated:A..B und updated:>B), also merged, offen und ungemergt geschlossen; "
                     "labeled wartet-auf-hans, Gruende aus grund:<wert> im Halt-Abschnitt; created_at (UTC), "
                     "nur Halte im Fenster")
LABEL_SCHLANK, LABEL_ALT = "weg:schlank", "weg:alt"
FELDER = "number,mergedAt,headRefName,labels"
FELDER_HALTE = "number,state,mergedAt,updatedAt"   # alle Zustaende: state/updatedAt fuer die Halte-Spur


class MessFehler(Exception):
    """gh/git nicht lesbar oder Antwort unbrauchbar - endet laut (Exit 2), nie mit Teilergebnis."""


def _lauf(cmd, cwd):
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
    except OSError as exc:
        raise MessFehler("%s nicht startbar: %s" % (cmd[0], exc))
    if p.returncode != 0:
        raise MessFehler("%s %s fehlgeschlagen (Exit %d): %s" % (
            cmd[0], " ".join(cmd[1:4]), p.returncode, (p.stderr or p.stdout).strip()[:300]))
    return p.stdout


def _gh(args, cwd=WURZEL):
    return _lauf(["gh", *args], cwd)


def _git(args, cwd=WURZEL):
    return _lauf(["git", *args], cwd)


def _utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def _tag(text):
    return _utc(text).date()


def woche_von(tag):
    jahr, nr, _ = tag.isocalendar()
    return "%d-W%02d" % (jahr, nr)


def montag(tag):
    return tag - timedelta(days=tag.weekday())


# ---------------------------------------------------------------- PRs holen (ohne Abschneiden)
def _pr_liste(gh, suche, limit, basis, repo, state="merged", felder=FELDER):
    """Genau ein `gh pr list`; Rueckgabe ist die unveraenderte Liste. Der Aufrufer fragt limit+1 ab
    und erkennt den Beleg fuer weitere Treffer an len(roh) > limit."""
    # #6506: ohne `repo` gilt wie bei `gh pr list` ein gesetztes `GH_REPO`, sonst das Repo der Arbeitskopie.
    repo = wurzeln.repo_name_aktuell(repo or os.environ.get("GH_REPO") or None, gh,
                                     ordner=WURZEL, fehler=MessFehler)
    args = ["pr", "list", "--state", state, "--base", basis, "--limit", str(limit),
            "--search", suche, "--json", felder, "--repo", repo]
    try:
        roh = json.loads(gh(args))
    except ValueError as exc:
        raise MessFehler("gh pr list lieferte kein JSON (%s): %s" % (suche, exc))
    if not isinstance(roh, list):
        raise MessFehler("gh pr list: Liste erwartet (%s)" % suche)
    return roh


def holen_prs(von, bis, limit, basis, repo, meldungen, gh=None):
    """Gemergte PRs mit mergedAt in [von, bis] (Tage, UTC). Je Anfrage bis zu limit+1 Treffer:
    die volle Anfragezahl zurueck ist der Beleg fuer mehr Treffer (volles Fenster -> halbieren;
    Einzeltag voll -> Meldung `GEKUERZT`). Weniger zurueck = vollstaendig, kein Fehlalarm bei genau
    --limit Treffern. Gibt {nummer: pr} zurueck."""
    gh = gh or _gh
    ergebnis, gekuerzt = {}, []
    anfrage = limit + 1

    def fenster(a, b):
        roh = _pr_liste(gh, "merged:%s..%s" % (a.isoformat(), b.isoformat()), anfrage, basis, repo)
        if len(roh) > limit:
            if a < b:
                mitte = a + (b - a) // 2
                fenster(a, mitte)
                fenster(mitte + timedelta(days=1), b)
                return
            gekuerzt.append((a, len(roh)))
        for pr in roh:
            ergebnis[pr.get("number")] = pr

    fenster(von, bis)
    for tag, zahl in gekuerzt:
        meldungen.append("GEKUERZT: Tag %s lieferte %d PRs (mehr als --limit %d, Anfrage voll) - weitere "
                         "PRs dieses Tages koennen fehlen. Mit groesserem --limit oder Hand-Nachzaehlung "
                         "pruefen." % (tag, zahl, limit))
    return ergebnis, bool(gekuerzt)


def holen_prs_alle_zustaende(von, bis, limit, basis, repo, meldungen, gh=None):
    """PRs JEDES Zustands (merged, offen, ungemergt geschlossen) mit Aktivitaet ab `von`.

    Warum: ein `wartet-auf-hans`-Ereignis auf einem PR, der beim Lauf noch offen oder ungemergt
    geschlossen ist, ist bei `--state merged` unsichtbar - die Wochenzeile zeigte dann eine falsche 0.
    `updated` ist die einzige Zustands-uebergreifende Zeitmarke; jedes Halt-Ereignis setzt sie.
    Der Abruf laeuft einmal fuer [von, bis] (bei vollem Ergebnis nach Tagen halbiert) und einmal fuer
    `updated > bis` (PRs, die im Fenster standen und spaeter noch Aktivitaet hatten; nicht halbierbar,
    weil eine Tagesgrenze nach oben fehlt). Beleg wie in holen_prs: je Anfrage limit+1 Treffer,
    die volle Anfragezahl zurueck = Beleg fuer mehr; jede Kuerzung wird laut gemeldet.
    """
    gh = gh or _gh
    ergebnis, gekuerzt, ohne_nr = {}, [], 0
    anfrage = limit + 1

    def fenster(a, b):
        roh = _pr_liste(gh, "updated:%s..%s" % (a.isoformat(), b.isoformat()), anfrage, basis, repo,
                        state="all", felder=FELDER_HALTE)
        if len(roh) > limit:
            if a < b:
                mitte = a + (b - a) // 2
                fenster(a, mitte)
                fenster(mitte + timedelta(days=1), b)
                return
            gekuerzt.append("%s..%s" % (a.isoformat(), b.isoformat()))
        for pr in roh:
            merken(pr)

    def merken(pr):
        nonlocal ohne_nr
        if isinstance(pr.get("number"), int):
            ergebnis[pr["number"]] = pr
        else:
            ohne_nr += 1

    fenster(von, bis)
    roh = _pr_liste(gh, "updated:>%s" % bis.isoformat(), anfrage, basis, repo, state="all",
                    felder=FELDER_HALTE)
    if len(roh) > limit:
        gekuerzt.append("updated > %s" % bis.isoformat())
    for pr in roh:
        merken(pr)
    if ohne_nr:
        gekuerzt.append("%d PRs ohne lesbare Nummer" % ohne_nr)
    for ort in gekuerzt:
        meldungen.append("GEKUERZT: Halte-PR-Quelle gekuerzt (%s) - weitere PRs mit Aktivitaet im Fenster "
                         "fehlen, also koennen Halte verdeckt sein." % ort)
    return ergebnis, bool(gekuerzt)


def offene_halte(limit, basis, repo, meldungen, gh=None):
    """Aktuell offene PRs mit wartet-auf-hans (Stand jetzt, nicht wochengenau) oder None bei Fehler.
    Beleg wie in holen_prs: Anfrage bis zu limit+1 Treffer; len > limit = Beleg fuer weitere."""
    gh = gh or _gh
    args = ["pr", "list", "--state", "open", "--base", basis, "--label", LABEL_HALT,
            "--limit", str(limit + 1), "--json", "number,labels,createdAt"]
    try:
        # #6506: wie `_pr_liste` unter dem aktuellen Namen, sonst liefert gh still `[]`.
        args += ["--repo", wurzeln.repo_name_aktuell(repo or os.environ.get("GH_REPO") or None, gh,
                                                     ordner=WURZEL, fehler=MessFehler)]
        roh = json.loads(gh(args))
        if not isinstance(roh, list):
            raise ValueError("Liste erwartet")
    except (MessFehler, ValueError) as exc:
        meldungen.append("FEHLT: offene Halte nicht lesbar (%s) - Zeile 'offen jetzt' ohne Wert." % exc)
        return None
    if len(roh) > limit:
        meldungen.append("GEKUERZT: offene Halte liefern %d Treffer (mehr als --limit %d, Anfrage voll) - "
                         "weitere offene Halte koennen fehlen." % (len(roh), limit))
    return roh


def holen_ereignisse(nr, repo, gh):
    """Genau ein GET; Header machen auch eine kurze Teilseite mit Link rel=next erkennbar."""
    ziel = repo if repo else "{owner}/{repo}"
    roh = gh(["api", "repos/%s/issues/%s/events?per_page=%d" % (ziel, nr, EVENTS_PRO_SEITE),
              "--method", "GET", "--include"])
    kopf, trenner, rumpf = roh.replace("\r\n", "\n").partition("\n\n")
    if not trenner or not re.match(r"HTTP/\S+ 200\b", kopf):
        raise MessFehler("Ereignisse: HTTP-200-Header und JSON-Rumpf erwartet")
    for zeile in kopf.splitlines():
        if zeile.lower().startswith("link:") and re.search(r'rel="?next\b', zeile):
            raise MessFehler("GEKUERZT: weitere Ereignis-Seite (Link rel=next); nur ein Abruf je PR")
    try:
        events = json.loads(rumpf)
    except ValueError as exc:
        raise MessFehler("Ereignisse: kein vollstaendiges JSON: %s" % exc)
    if not isinstance(events, list):
        raise MessFehler("Ereignisse: Liste erwartet")
    return events


def halte_aus_ereignissen(events, von, bis):
    """Zaehlt jedes Setzen der Halt-Marke. Gruende vor/im Halt gelten bis zu dessen Entfernung.

    Alle Ereignisse werden abgespielt, auch ausserhalb des Fensters; die Woche richtet sich nur
    nach dem Halt-Ereignis. Getrennte labeled-Ereignisse fuer grund: duerfen danach eintreffen.
    """
    try:
        for ev in events:
            if not isinstance(ev["event"], str) or not isinstance(ev["id"], int):
                raise ValueError("Ereignistyp/ID unbrauchbar")
            zeit = datetime.fromisoformat(ev["created_at"].replace("Z", "+00:00"))
            if zeit.utcoffset() is None:
                raise ValueError("Ereignisdatum ohne Zeitzone")
            if ev["event"] in ("labeled", "unlabeled") and not isinstance(ev["label"]["name"], str):
                raise ValueError("Markenname fehlt")
        geordnet = sorted(events, key=lambda ev: (_utc(ev["created_at"]), ev["id"]))
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise MessFehler("Ereignisse unbrauchbar: %s" % exc)
    halte, gruende, aktiv = [], set(), None
    for ev in geordnet:
        art = ev["event"]
        if art not in ("labeled", "unlabeled"):
            continue
        name = ev["label"]["name"]
        if name == LABEL_HALT:
            if art == "labeled":
                aktiv = {"tag": _tag(ev["created_at"]), "gruende": set(gruende)}
                halte.append(aktiv)
            else:
                aktiv = None
        elif name.startswith("grund:"):
            grund = name[len("grund:"):]
            if art == "labeled":
                gruende.add(grund)
                if aktiv is not None:
                    aktiv["gruende"].add(grund)
            else:
                gruende.discard(grund)
    return [h for h in halte if von <= h["tag"] <= bis]


def messen_halte(wochen, prs, von, bis, limit, basis, repo, meldungen, gh, prs_gekuerzt):
    """Halte ueber ALLE PR-Zustaende (merged, offen, ungemergt geschlossen).

    Fehlt eine PR-Spur, sind ALLE Wochen unbekannt: ihr Ereignisdatum ist gerade nicht sichtbar.
    Was die Quelle nicht sieht, ist nicht messbar, nicht 0.
    """
    fehlt, halte, abrufe, gruende = [], [], 0, []
    try:
        bekannt, halte_gekuerzt = holen_prs_alle_zustaende(von, bis, limit, basis, repo, meldungen, gh)
        kandidaten = sorted(set(bekannt) | {
            nr for nr, p in prs.items() if p.get("mergedAt") and von <= _tag(p["mergedAt"]) <= bis})
    except MessFehler as exc:
        bekannt, halte_gekuerzt, kandidaten = {}, True, []
        meldungen.append("FEHLT: PR-Liste aller Zustaende nicht lesbar (%s) - Halte nicht messbar." % exc)
        gruende.append("PR-Quelle gekuerzt: PR-Liste ueber alle Zustaende nicht lesbar (%s)" % exc)
    for nr in kandidaten:
        if abrufe >= limit:
            fehlt.append({"pr": nr, "grund": "GEKUERZT: Abrufbudget --limit %d erreicht" % limit})
            continue
        abrufe += 1
        try:
            halte.extend(halte_aus_ereignissen(holen_ereignisse(nr, repo, gh), von, bis))
        except MessFehler as exc:
            fehlt.append({"pr": nr, "grund": str(exc)})
    if fehlt:
        gruende.append("nicht messbar für %d von %d PRs" % (len(fehlt), len(kandidaten)))
        for f in fehlt:
            meldungen.append("FEHLT: PR #%s Ereignisse: %s" % (f["pr"], f["grund"]))
    if halte_gekuerzt:
        gruende.append("PR-Quelle gekuerzt: nicht alle PR-Zustaende im Fenster abrufbar")
    if prs_gekuerzt:
        gruende.append("PR-Quelle gekuerzt bei den Landungen (gh pr list --state merged)")
    grund = "; ".join(gruende) or None
    if grund:
        meldungen.append("FEHLT: Halte: %s - keine Teilzahl als Wochenzahl ausgegeben." % grund)
    nach_woche = {w["woche"]: w for w in wochen}
    for w in wochen:
        w.update(halte=None if grund else 0, halte_grund=None if grund else {},
                 halte_nicht_messbar=grund, halte_quelle=HALT_EVENT_QUELLE)
    if not grund:
        for h in halte:
            w = nach_woche[woche_von(h["tag"])]
            w["halte"] += 1
            for g in h["gruende"] or {"ohne-grund"}:
                w["halte_grund"][g] = w["halte_grund"].get(g, 0) + 1
    return {"modus": "events", "quelle": HALT_EVENT_QUELLE, "abrufe": abrufe, "limit": limit,
            "ereignisse_pro_seite": EVENTS_PRO_SEITE, "prs": len(kandidaten),
            "prs_quelle": "gh pr list --state all (merged, offen, ungemergt geschlossen), "
                          "Kandidaten updated >= %s" % von.isoformat(),
            "nicht_messbar_prs": fehlt, "grund": grund}


# ---------------------------------------------------------------- Einordnung je Landung
def _labels(pr):
    namen = []
    for l in pr.get("labels") or []:
        n = l.get("name") if isinstance(l, dict) else l
        if n:
            namen.append(str(n))
    return namen


def zweig_art(kopf):
    if kopf.startswith("ticket/"):
        return "ticket"
    if kopf.startswith("welle/"):
        return "welle"
    return "sonstige"


def _set_aus_zweig(kopf):
    teile = kopf.split("/")
    return teile[1] if kopf.startswith("welle/") and len(teile) >= 3 and teile[1] else None


def marke_von(namen):
    s, a = LABEL_SCHLANK in namen, LABEL_ALT in namen
    return "beide" if s and a else "schlank" if s else "alt" if a else "ohne"


def rebase_n(namen, meldungen, nr):
    """Maximaler Markenwert plus Anzahl unlesbarer Marken; jede unlesbare Marke entwertet den Wert."""
    wert, unlesbar = 0, 0
    for n in namen:
        m = re.fullmatch(r"rebase:(\d+)", n)
        if m:
            wert = max(wert, int(m.group(1)))
        elif n.startswith("rebase:"):
            unlesbar += 1
            meldungen.append("FEHLT: PR #%s Marke %r keine nichtnegative ganze Zahl - Rebase nicht messbar."
                             % (nr, n))
    return (None if unlesbar else wert), unlesbar


def historische_weg_stellung(set_id):
    """Ohne historischen Beleg ist eine Set-Stellung unbekannt, nie aus heutigem CWD."""
    return {"set": set_id, "stellung": "unbekannt", "quelle": "historisch-unbekannt",
            "gesetzt": None}


class Stellungen:
    """Historische Set-Stellung je Set einmal lesen; Ticket-Zweige fest schlank.

    Injizierte historische Belege samt `gesetzt`-Vergleich bleiben nutzbar."""

    def __init__(self, meldungen, lesen=None):
        self.meldungen, self.lesen, self.cache = meldungen, lesen or historische_weg_stellung, {}

    def _set(self, set_id):
        if set_id not in self.cache:
            res = self.lesen(set_id)
            if res.get("quelle") == "historisch-unbekannt":
                self.meldungen.append("FEHLT: historische Weg-Stellung von %s nicht ableitbar - "
                                      "als 'unbekannt' gezaehlt." % set_id)
            if res.get("quelle") == "kaputt":
                self.meldungen.append("FEHLT: Weg-Stellung von %s nicht lesbar (Weg nicht ableitbar) - "
                                      "als 'unbekannt' gezaehlt." % set_id)
            self.cache[set_id] = res
        return self.cache[set_id]

    def am_tag(self, kopf, tag):
        art = zweig_art(kopf)
        if art == "ticket":
            return "schlank"                      # Ticket-Ordner = schlanker Weg (set_schalter: Ticket-Ordner)
        set_id = _set_aus_zweig(kopf)
        if set_id is None:
            return "unbekannt"
        res = self._set(set_id)
        if res.get("quelle") == "kaputt":
            return "unbekannt"
        if res["stellung"] == "schlank" and res.get("gesetzt") and tag.isoformat() < res["gesetzt"]:
            return "alt"
        return res["stellung"]


def leere_woche(kennung, anfang):
    return {"woche": kennung, "von": anfang.isoformat(), "bis": (anfang + timedelta(days=6)).isoformat(),
            "landungen": 0, "landungen_nicht_messbar": None,
            "zweig": {"ticket": 0, "welle": 0, "sonstige": 0},
            "marke": {"schlank": 0, "alt": 0, "ohne": 0, "beide": 0},
            "stellung": {"schlank": 0, "alt": 0, "unbekannt": 0},
            "marke_widerspricht_stellung": 0, "rebase_summe": 0, "rebase_wiederholungen": 0,
            "prs_mit_rebase": 0, "rebase_unlesbare_marken": 0, "rebase_nicht_messbar": None,
            "halte": None, "halte_grund": None,
            "halte_nicht_messbar": HALT_STANDARD_GRUND,
            "halte_quelle": "aktuelle PR-Marken (gh pr list); keine Ereignis-Spur abgerufen"}


def auswerten(prs, von, bis, stellungen, meldungen):
    """Gruppiert PRs nach ISO-Woche (mergedAt, UTC); leere Wochen bleiben sichtbar."""
    wochen, tag = {}, montag(von)
    while tag <= bis:
        ende = tag + timedelta(days=6)
        w = leere_woche(woche_von(tag), tag)
        w.update(von=max(tag, von).isoformat(), bis=min(ende, bis).isoformat(),
                 teilwoche=von > tag or bis < ende)
        wochen[woche_von(tag)] = w
        tag += timedelta(days=7)
    ohne_datum = ausserhalb = 0
    for nr, pr in sorted(prs.items(), key=lambda kv: str(kv[0])):
        if not pr.get("mergedAt"):
            ohne_datum += 1
            continue
        landetag = _tag(pr["mergedAt"])
        if not von <= landetag <= bis:
            ausserhalb += 1
            continue
        w = wochen[woche_von(landetag)]
        kopf, namen = pr.get("headRefName") or "", _labels(pr)
        if not kopf:
            meldungen.append("FEHLT: PR #%s ohne headRefName - zaehlt als 'sonstige'." % nr)
        marke, stellung = marke_von(namen), stellungen.am_tag(kopf, landetag)
        w["landungen"] += 1
        w["zweig"][zweig_art(kopf)] += 1
        w["marke"][marke] += 1
        w["stellung"][stellung] += 1
        if marke in ("schlank", "alt") and stellung in ("schlank", "alt") and marke != stellung:
            w["marke_widerspricht_stellung"] += 1
        n, unlesbar = rebase_n(namen, meldungen, nr)
        w["rebase_unlesbare_marken"] += unlesbar
        if n is not None:
            w["rebase_summe"] += n
            w["rebase_wiederholungen"] += max(n - 1, 0)
            w["prs_mit_rebase"] += 1 if n else 0
    if ohne_datum:
        meldungen.append("FEHLT: %d PRs ohne mergedAt - nicht gezaehlt." % ohne_datum)
    if ausserhalb:
        meldungen.append("HINWEIS: %d PRs der Suche lagen nach mergedAt (UTC) ausserhalb %s..%s - nicht "
                         "gezaehlt (Tagesgrenze der Suche)." % (ausserhalb, von, bis))
    for w in wochen.values():
        if w["rebase_unlesbare_marken"]:
            rebase_unmessbar(w)
    return [wochen[k] for k in sorted(wochen)]


def rebase_unmessbar(w):
    w.update(rebase_summe=None, rebase_wiederholungen=None, prs_mit_rebase=None,
             rebase_nicht_messbar="%d unlesbare rebase:<n>-Marken" % w["rebase_unlesbare_marken"])


def landungen_unmessbar(w, grund):
    """Ohne gueltige PR-Liste sind auch alle davon abgeleiteten Zahlen unbekannt."""
    w.update(landungen=None, landungen_nicht_messbar=grund, marke_widerspricht_stellung=None,
             rebase_summe=None, rebase_wiederholungen=None, prs_mit_rebase=None,
             rebase_unlesbare_marken=None, rebase_nicht_messbar=grund)
    for gruppe in ("zweig", "marke", "stellung"):
        w[gruppe] = dict.fromkeys(w[gruppe])


def _add(a, b):
    return None if a is None or b is None else a + b


def summe(wochen):
    g = leere_woche("gesamt", date.min)
    g.update(von=None, bis=None)
    if wochen:
        g.update(halte_quelle=wochen[0]["halte_quelle"],
                 halte_nicht_messbar=wochen[0]["halte_nicht_messbar"])
    if wochen and all(w["halte"] is not None for w in wochen):
        g.update(halte=0, halte_grund={})
    for w in wochen:
        for k in ("landungen", "marke_widerspricht_stellung", "rebase_summe", "rebase_wiederholungen",
                  "prs_mit_rebase", "rebase_unlesbare_marken"):
            g[k] = _add(g[k], w[k])
        for gruppe in ("zweig", "marke", "stellung"):
            for k, v in w[gruppe].items():
                g[gruppe][k] = _add(g[gruppe][k], v)
        if g["halte"] is not None:
            g["halte"] += w["halte"]
            for k, v in w["halte_grund"].items():
                g["halte_grund"][k] = g["halte_grund"].get(k, 0) + v
    landungs_gruende = list(dict.fromkeys(w["landungen_nicht_messbar"] for w in wochen
                                        if w["landungen_nicht_messbar"]))
    if landungs_gruende:
        landungen_unmessbar(g, "; ".join(landungs_gruende))
    elif g["rebase_unlesbare_marken"]:
        rebase_unmessbar(g)
    return g


def anteil(zaehler, nenner):
    return round(zaehler / nenner, 4) if nenner else None


# ---------------------------------------------------------------- Ausgangswert / Wachstum
def first_parent(von, bis, ref, git=None):
    """First-Parent-Commits auf `ref` mit Committer-Zeit (UTC) in [von, bis]: gesamt und davon Merge-Commits."""
    git = git or _git
    ab = datetime.combine(von, datetime.min.time(), timezone.utc)
    bis_ex = datetime.combine(bis + timedelta(days=1), datetime.min.time(), timezone.utc)
    try:
        # Git-Datumsfilter laeuft in Ortszeit: einen Tag Rand holen, genau wird unten nach %ct (UTC) gefiltert.
        roh = git(["log", "--first-parent", ref, "--format=%H %ct %P",
                   "--since=" + (von - timedelta(days=1)).isoformat(),
                   "--until=" + (bis + timedelta(days=2)).isoformat()])
    except MessFehler as exc:
        return {"fehler": str(exc)}
    gesamt = merges = 0
    for zeile in roh.splitlines():
        teile = zeile.split()
        if len(teile) < 2:
            continue
        zeit = datetime.fromtimestamp(int(teile[1]), timezone.utc)
        if ab <= zeit < bis_ex:
            gesamt += 1
            merges += 1 if len(teile) > 3 else 0
    return {"gesamt": gesamt, "merge_commits": merges, "einzel_commits": gesamt - merges, "ref": ref}


def zaehle_prs(prs, von, bis):
    return sum(1 for pr in prs.values()
               if pr.get("mergedAt") and von <= _tag(pr["mergedAt"]) <= bis)


def scripts_zeilen(wurzel, git=None):
    """`git ls-files 'scripts/*.py'` + Zeilen wie `wc -l` (Anzahl \\n) der Arbeitskopie."""
    git = git or _git
    dateien = [z for z in git(["ls-files", SCRIPTS_MUSTER], cwd=wurzel).splitlines() if z.strip()]
    zeilen, fehlend = 0, []
    for d in dateien:
        try:
            zeilen += (Path(wurzel) / d).read_bytes().count(b"\n")
        except OSError:
            fehlend.append(d)
    return {"dateien": len(dateien), "zeilen": zeilen, "fehlend": fehlend,
            "quelle": "git ls-files '%s' im Ordner %s, Zeilen = Zeilenumbrueche aus der Arbeitskopie, nicht origin/main" % (
                SCRIPTS_MUSTER, wurzel)}


def kern_byte(wurzel):
    pfad = Path(wurzel) / KERN_DATEI
    try:
        return {"bytes": pfad.stat().st_size, "quelle": "%s (wc -c) aus der Arbeitskopie im Ordner %s" % (KERN_DATEI, wurzel)}
    except OSError as exc:
        return {"bytes": None, "quelle": "%s nicht lesbar: %s" % (KERN_DATEI, exc)}


# ---------------------------------------------------------------- Messung + Ausgabe
def _ci_seiten(gh, endpoint, feld):
    """Alle Seiten bis total_count; 100 = REST-Hoechstwert, nie still abschneiden."""
    ergebnis, ids, seite, gesamt = [], set(), 1, None
    while True:
        trenner = "&" if "?" in endpoint else "?"
        try:
            daten = json.loads(gh(["api", f"{endpoint}{trenner}per_page=100&page={seite}",
                                  "--method", "GET"]))
            total = daten["total_count"]
            werte = daten[feld]
            if isinstance(total, bool) or not isinstance(total, int) or total < 0 or not isinstance(werte, list):
                raise ValueError("total_count/Liste unlesbar")
            if gesamt is not None and total != gesamt:
                raise ValueError("total_count waehrend Seitenzaehlung geaendert")
            gesamt = total
            if any(w["id"] in ids for w in werte) or len({w["id"] for w in werte}) != len(werte):
                raise ValueError("doppelte IDs in Seitenzaehlung")
            ids.update(w["id"] for w in werte)
            ergebnis.extend(werte)
            if len(ergebnis) == gesamt:
                return ergebnis
            if not werte or len(ergebnis) > gesamt:
                raise ValueError(f"Seiten unvollstaendig: {len(ergebnis)} von {gesamt}")
            seite += 1
        except (ValueError, KeyError, TypeError) as exc:
            raise MessFehler(f"GEKUERZT/unvollstaendig {feld}: {exc}") from exc


def _ci_weg(jobs):
    teile = [j for j in jobs if ci_testweg._TEIL_NAME.fullmatch(j["name"])]
    if not teile:
        return "unklar", "keine Teile (z. B. reiner Text-Lauf)"
    lokal = []
    for job in teile:
        eigen = "self-hosted" in job["labels"]
        name = job["runner_name"]
        if not isinstance(name, str) or (eigen and not runner_namen.ist_eigener_runner(name)) or (
                not eigen and not name.startswith("GitHub Actions")):
            return "unklar", "runner_name widerspricht labels oder fehlt"
        lokal.append(eigen)
    return ("lokal" if all(lokal) else "kombi" if any(lokal) else "github"), "labels, Gegenprobe runner_name"


def _ci_befund(gh, ziel, run, artefakte):
    passend = [a for a in artefakte if a["name"] == "ks-weg-befund" and not a["expired"]]
    if not passend:
        raise MessFehler("Befund fehlt (kein nicht abgelaufenes Artefakt)")
    # run download ist der im Repo erprobte Transport; Versuch im Inhalt wird geprueft.
    with tempfile.TemporaryDirectory(prefix="ci-wege-") as temp:
        download = ["run", "download", str(run["id"]), "--name", "ks-weg-befund", "--dir", temp]
        if ziel != "{owner}/{repo}":
            download += ["--repo", ziel]
        gh(download)
        dateien = list(Path(temp).rglob("ks-weg-befund.json"))
        if len(dateien) != 1:
            raise MessFehler("Befund fehlt (keine eindeutige ks-weg-befund.json)")
        try:
            b = json.loads(dateien[0].read_text(encoding="utf-8"))
            pflicht = {"format", "lauf", "versuch", "ereignis", "zweig", "schalter", "weg", "auto_wunsch",
                       "last_zustand", "last_prozent", "last_grund", "stand_fehler", "teile", "teile_schwer",
                       "buendel", "buendel_grund"}
            if not pflicht <= b.keys() or b["format"] != 1:
                raise ValueError("Befund-Schema unlesbar")
            if str(b["lauf"]) != str(run["id"]) or b["versuch"] != run["run_attempt"]:
                raise ValueError("Befund nicht vom letzten Versuch")
            # W3-E6: Der Wunsch gilt zur Laufzeit; heutige Schwellen duerfen
            # Alt-Befunde nicht neu bewerten. Nur schwellenunabhaengige Form pruefen.
            if (b["auto_wunsch"] not in ("lokal", "kombi", "github", "unbekannt")
                    or b["last_zustand"] not in ("gelesen", "unbekannt")
                    or (b["auto_wunsch"] == "unbekannt") != (b["last_zustand"] == "unbekannt")):
                raise ValueError("Wunsch/Last widersprechen sich")
            prozent = b["last_prozent"]
            # 0–100 % | Last-Schema ci_testweg.last_bewerten | nur endliche
            # Zahlen (kein bool/null) bei gelesen, ausschliesslich null bei unbekannt.
            if b["last_zustand"] == "gelesen":
                if (isinstance(prozent, bool) or not isinstance(prozent, (int, float))
                        or not math.isfinite(prozent) or not 0 <= prozent <= 100):
                    raise ValueError("Last kein endlicher Zahlenwert von 0–100")
            elif prozent is not None:
                raise ValueError("Unbekannte Last muss null sein")
            if b["buendel"] is not None and (isinstance(b["buendel"], bool)
                    or not isinstance(b["buendel"], int) or b["buendel"] < 0):
                raise ValueError("Buendel keine ganze Zahl >= 0/null")
            return b
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise MessFehler(f"Befund fehlt (unlesbar: {exc})") from exc


def messen_ci_wege(von, bis, repo=None, *, gh=None):
    """W3-E4: Jobs sind Weg-/Minutenquelle; Befund liefert nur Last/Wunsch/Buendel."""
    gh = _gh if gh is None else gh
    ziel = "{owner}/{repo}" if repo is None else repo
    ergebnis = {"laeufe": [], "wege": {}, "wunsch_gegen_weg": {
        w: dict.fromkeys(("lokal", "kombi", "github", "unklar"), 0)
        for w in ("lokal", "kombi", "github", "unbekannt")},
        "gekuerzt": False, "meldungen": [], "befund_fehlt": 0,
        "handlaeufe": 0, "quelle": "Jobs-API filter=all, labels/runner_name; ks-weg-befund; Rechnung, keine Abrechnung"}
    try:
        runs = _ci_seiten(gh, f"repos/{ziel}/actions/workflows/ks-tests-pc.yml/runs?"
                          f"created={von.isoformat()}..{bis.isoformat()}", "workflow_runs")
    except MessFehler as exc:
        runs = []
        ergebnis["gekuerzt"] = True
        ergebnis["meldungen"].append(str(exc))
    for run in runs:
        try:
            jobs = _ci_seiten(gh, f"repos/{ziel}/actions/runs/{run['id']}/jobs?filter=all", "jobs")
            letzte = [j for j in jobs if j["run_attempt"] == run["run_attempt"]]
            if not letzte:
                raise MessFehler("keine Jobs des letzten Versuchs")
            weg, grund = _ci_weg(letzte)
            minuten = ci_testweg.rohminuten({"jobs": jobs})
            if any(j["completed_at"] is None for j in letzte):
                raise MessFehler("letzter Versuch noch nicht vollstaendig beendet")
            ende = max(_utc(j["completed_at"]) for j in letzte)
            wand = (ende - _utc(run["run_started_at"])).total_seconds()
            if wand < 0:
                raise MessFehler("Wanduhr negativ")
            zeile = dict(lauf=run["id"], ereignis=run["event"], start=run["run_started_at"],
                         weg=weg, weg_grund=grund, rohminuten=minuten,
                         usd=minuten * ci_testweg.SATZ_USD_JE_MIN, wand_sekunden=wand,
                         runner_namen=[j["runner_name"] for j in letzte], befund=None, befund_grund="")
        except (MessFehler, ci_testweg.WegFehler, KeyError, TypeError, ValueError) as exc:
            ergebnis["gekuerzt"] = True
            ergebnis["meldungen"].append(f"Lauf {run['id']} unvollstaendig: {exc}")
            # Keine Null-Minuten/kein erfundener Weg aus nicht lesbaren Jobs.
            continue
        try:
            artefakte = _ci_seiten(gh, f"repos/{ziel}/actions/runs/{run['id']}/artifacts", "artifacts")
        except MessFehler as exc:
            ergebnis["gekuerzt"] = True
            ergebnis["meldungen"].append(f"Lauf {run['id']} Artefakt-Seiten unvollstaendig: {exc}")
            zeile["befund_grund"] = f"Befund fehlt: {exc}"
            ergebnis["befund_fehlt"] += 1
        else:
            try:
                zeile["befund"] = _ci_befund(gh, ziel, run, artefakte)
            except MessFehler as exc:
                zeile["befund_grund"] = f"Befund fehlt: {exc}"
                ergebnis["befund_fehlt"] += 1
        ergebnis["laeufe"].append(zeile)
    for weg in ("lokal", "kombi", "github", "unklar"):
        gruppe = [r for r in ergebnis["laeufe"] if r["weg"] == weg]
        befunde = [r["befund"] for r in gruppe if r["befund"] is not None]
        buendel = [b["buendel"] for b in befunde if b["buendel"] is not None]
        wand = [r["wand_sekunden"] for r in gruppe]
        ergebnis["wege"][weg] = dict(
            laeufe=len(gruppe), rohminuten=sum(r["rohminuten"] for r in gruppe),
            usd=sum(r["usd"] for r in gruppe),
            wand_median_sekunden=statistics.median(wand) if wand else None,
            wand_max_sekunden=max(wand) if wand else None,
            buendel_mittel=statistics.mean(buendel) if buendel else None,
            buendel_median=statistics.median(buendel) if buendel else None,
            buendel_ohne_wert=len(gruppe) - len(buendel),
            unbekannt=sum(b["last_zustand"] == "unbekannt" for b in befunde),
            stand_fehler=sum(bool(b["stand_fehler"]) for b in befunde),
            befund_fehlt=len(gruppe) - len(befunde))
        for b in befunde:
            ergebnis["wunsch_gegen_weg"][b["auto_wunsch"]][weg] += 1
    alle_buendel = [r["befund"]["buendel"] for r in ergebnis["laeufe"]
                    if r["befund"] is not None and r["befund"]["buendel"] is not None]
    ergebnis["pr_je_lauf"] = dict(mittel=statistics.mean(alle_buendel) if alle_buendel else None,
                                   median=statistics.median(alle_buendel) if alle_buendel else None,
                                   ohne_wert=len(ergebnis["laeufe"]) - len(alle_buendel))
    folge = sorted((r for r in ergebnis["laeufe"] if r["ereignis"] == "pull_request"),
                   key=lambda r: (_utc(r["start"]), r["lauf"]))
    paare = max(0, len(folge) - 1)
    wechsel = sum(a["weg"] != b["weg"] for a, b in zip(folge, folge[1:]))
    ergebnis["wegwechsel"] = dict(anzahl=wechsel, paare=paare, anteil=wechsel / paare if paare else None)
    ergebnis["handlaeufe"] = sum(r["ereignis"] == "workflow_dispatch" for r in ergebnis["laeufe"])
    return ergebnis


def text_ci_wege(e):
    z = ["CI-WEGE — " + e["quelle"]]
    for weg, g in e["wege"].items():
        wand = ("nicht messbar" if g["wand_median_sekunden"] is None else
                f"Median {g['wand_median_sekunden'] / 60:.1f}, Maximum {g['wand_max_sekunden'] / 60:.1f} min")
        z.append(f"{weg}: {g['laeufe']} Laeufe | {g['rohminuten']} Rohminuten | {g['usd']:.3f} $ (Rechnung) | "
                 f"Wanduhr {wand} | Buendel Mittel {g['buendel_mittel']}, Median {g['buendel_median']}, "
                 f"ohne Wert {g['buendel_ohne_wert']} | unbekannt {g['unbekannt']} | "
                 f"Stand-Fehler {g['stand_fehler']} | Befund fehlt {g['befund_fehlt']}")
    z.append(f"PR je Lauf: {e['pr_je_lauf']}; Handlaeufe getrennt: {e['handlaeufe']}")
    z.append("Wunsch gegen Weg: " + json.dumps(e["wunsch_gegen_weg"], ensure_ascii=False))
    w = e["wegwechsel"]
    anteil_text = ("Anteil nicht berechenbar (weniger als 2 Laeufe)" if w["anteil"] is None
                   else f"Anteil {w['anteil']:.1%}")
    z.append(f"Wegwechsel: {w['anzahl']} von {w['paare']} Paaren, {anteil_text}")
    z.extend(f"Lauf {r['lauf']}: {r['befund_grund']}" for r in e["laeufe"] if r["befund_grund"])
    z.extend(f"Lauf {r['lauf']}: Buendel ohne Wert ({r['befund']['buendel_grund']})"
             for r in e["laeufe"] if r["befund"] is not None and r["befund"]["buendel"] is None)
    z.extend(e["meldungen"])
    if e["gekuerzt"]:
        z.append("ERGEBNIS GEKUERZT / UNVOLLSTAENDIG — CI-Zahlen nicht vollstaendig; Exit 3")
    return "\n".join(z)


def messen(von, bis, *, limit=LIMIT_VORGABE, basis=BASIS_VORGABE, repo=None, ausgang=False,
           wurzel=WURZEL, gh=None, git=None, lesen=None, heute=None, halte_per_events=False):
    meldungen = []
    landungs_fehler = None
    try:
        prs, pr_gekuerzt = holen_prs(von, bis, limit, basis, repo, meldungen, gh)
    except MessFehler as exc:
        landungs_fehler = str(exc)
        prs, pr_gekuerzt = {}, True
        meldungen.append("FEHLT: Landungen nicht messbar (%s) - keine Teilzahl ausgegeben." % exc)
    gekuerzt = pr_gekuerzt
    wochen = auswerten(prs, von, bis, Stellungen(meldungen, lesen), meldungen)
    if landungs_fehler:
        for w in wochen:
            landungen_unmessbar(w, landungs_fehler)
    halt_messung = {"modus": "standard", "quelle": wochen[0]["halte_quelle"],
                    "grund": HALT_STANDARD_GRUND, "abrufe": 0, "limit": limit}
    if halte_per_events:
        halt_messung = messen_halte(wochen, prs, von, bis, limit, basis, repo, meldungen, gh or _gh,
                                    gekuerzt)
        gekuerzt = gekuerzt or halt_messung["grund"] is not None
    gekuerzt = gekuerzt or any(w["rebase_nicht_messbar"] is not None for w in wochen)
    heute = heute or datetime.now(timezone.utc).date()
    for w in wochen:
        w["laufend"] = date.fromisoformat(w["bis"]) >= heute
        w["anteil_ticket"] = anteil(w["zweig"]["ticket"], w["landungen"])
        w["anteil_schlank_nach_stellung"] = anteil(w["stellung"]["schlank"], w["landungen"])
    gesamt = summe(wochen)
    gesamt["anteil_ticket"] = anteil(gesamt["zweig"]["ticket"], gesamt["landungen"])
    gesamt["anteil_schlank_nach_stellung"] = anteil(gesamt["stellung"]["schlank"], gesamt["landungen"])
    ergebnis = {
        "fenster": {"von": von.isoformat(), "bis": bis.isoformat(), "zeitzone": "UTC", "basis": basis,
                    "limit": limit, "prs_geholt": None if landungs_fehler else len(prs)},
        "wochen": wochen, "gesamt": gesamt, "gekuerzt": gekuerzt,
        "halte_messung": halt_messung,
        "quellen": {"landungen": "gh pr list --state merged: mergedAt (UTC)",
                    "zweig_und_anteil_ticket": "gh pr list: headRefName, Anteil an Landungen",
                    "marke": "gh pr list: labels weg:schlank / weg:alt",
                    "stellung": "headRefName + historische_weg_stellung (Standard: Set unbekannt ohne historischen Beleg; injizierte Lesung moeglich); "
                                "ticket/-PRs fest schlank (feste Regel, keine Gegenprobe)",
                    "rebase": "gh pr list: Marke rebase:<n> am gemergten PR",
                    "halte_offen_jetzt": "gh pr list --state open --label wartet-auf-hans (Stand Abruf)"},
        "halte_offen_jetzt": None, "scripts": scripts_zeilen(wurzel, git), "kern": kern_byte(wurzel),
        "meldungen": meldungen,
    }
    ergebnis["anteile_gekuerzt"] = pr_gekuerzt
    offen = offene_halte(limit, basis, repo, meldungen, gh)
    if offen is not None:
        grund = Counter(g[len("grund:"):] for pr in offen for g in _labels(pr) if g.startswith("grund:"))
        ergebnis["halte_offen_jetzt"] = {"anzahl": len(offen), "grund": dict(grund)}
        ergebnis["gekuerzt"] = ergebnis["gekuerzt"] or len(offen) > limit
    else:
        ergebnis["gekuerzt"] = True
    if ergebnis["scripts"]["fehlend"]:
        meldungen.append("FEHLT: %d von git gelistete scripts-Dateien nicht lesbar - nicht gezaehlt: %s" % (
            len(ergebnis["scripts"]["fehlend"]), ", ".join(ergebnis["scripts"]["fehlend"][:5])))
        ergebnis["gekuerzt"] = True
    if ergebnis["kern"]["bytes"] is None:
        meldungen.append("FEHLT: Kern-Byte nicht lesbar (%s) - Zahl ohne Wert." % KERN_DATEI)
        ergebnis["gekuerzt"] = True
    meldungen.append("HINWEIS: Rebase = Marke rebase:<n> am gemergten PR (landen-Werkzeug E3.2); der Status "
                     "'BLOCKED rebase noetig' (E2.1) hinterlaesst keine GitHub-Spur und fehlt in der Zahl.")
    if not halte_per_events:
        meldungen.append("HINWEIS: Halte: nicht messbar (%s); --halte-per-events liest die Ereignis-Spur."
                         % HALT_STANDARD_GRUND)
    if wochen and gesamt["marke"]["alt"] == 0:
        meldungen.append("HINWEIS: Keine Landung traegt weg:alt; die Marke wird heute von keinem Werkzeug "
                         "gesetzt. 'ohne Marke' wird deshalb NICHT als 'alt' gezaehlt, sondern eigen ausgewiesen.")
    if ausgang:
        ergebnis["ausgang"] = ausgangswert(limit, basis, repo, meldungen, gh, git, wurzel)
        ergebnis["gekuerzt"] = ergebnis["gekuerzt"] or ergebnis["ausgang"]["gekuerzt"]
        if ergebnis["ausgang"]["git_fehler"]:
            ergebnis["git_fehler"] = ergebnis["ausgang"]["git_fehler"]
    return ergebnis


def ausgangswert(limit, basis, repo, meldungen, gh, git, wurzel):
    """Ziel-Karte 426 in 14 Tagen. Die Karte nennt dazu 05.-19.10.; einschliesslich sind das 15 Tage.
    Deshalb stehen beide Fenster da, mit ihrer Tageszahl - Zahl und Datum passen zusammen."""
    grund = None
    try:
        prs, gekuerzt = holen_prs(AUSGANG_VON, AUSGANG_BIS, limit, basis, repo, meldungen, gh)
    except MessFehler as exc:
        grund = str(exc)
        prs, gekuerzt = {}, True
        meldungen.append("FEHLT: Ausgangswert-PRs nicht messbar (%s)." % exc)
    zeitraeume = {}
    for bis in (AUSGANG_BIS - timedelta(days=1), AUSGANG_BIS):
        tage = (bis - AUSGANG_VON).days + 1
        name = "%s-%s (%d %s)" % (
            AUSGANG_VON.strftime("%d.%m."), bis.strftime("%d.%m."), tage,
            "volle Tage = Ziel-Fenster" if tage == 14 else "Tage, 19.10. eingeschlossen")
        zeitraeume[name] = {"tage": tage, "prs": None if grund else zaehle_prs(prs, AUSGANG_VON, bis),
                            "nicht_messbar": grund,
                            "first_parent": first_parent(AUSGANG_VON, bis, "origin/%s" % basis, git)}
    git_fehler = next((v["first_parent"]["fehler"] for v in zeitraeume.values()
                       if "fehler" in v["first_parent"]), None)
    return {"ziel_karte": AUSGANG_ZIEL,
            "bauplan_messung": BAUPLAN_MESSUNG,
            "zeitraeume": zeitraeume, "gekuerzt": gekuerzt, "git_fehler": git_fehler,
            "hinweis_fenster": "Ziel-Karte nennt 14 Tage und 05.-19.10.; 05.10.-19.10. sind einschliesslich "
                               "15 Tage. Beide Fenster stehen mit ihrer Tageszahl da.",
            "definition": "Landung = gemergter PR (gh mergedAt, UTC); daneben First-Parent-Commits auf "
                          "origin/%s (lokale Ref, kein fetch)" % basis}


def _pro(wert, gekuerzt=False):
    """Anteil in Prozent; bei gekuerzter PR-Quelle ausdruecklich nicht belastbar (Stichprobe gekuerzt):
    ein gekuerzter Zaehler und Nenner koennen den wahren Anteil ueber- wie unterschreiten, keine Untergrenze."""
    if wert is None:
        return "-"
    txt = "%.0f %%" % (wert * 100)
    return "%s (nicht belastbar: Stichprobe gekuerzt)" % txt if gekuerzt else txt


def _halte_text(w):
    if w["halte"] is None:
        return "nicht messbar (%s)" % w["halte_nicht_messbar"]
    return "%d %s" % (w["halte"], w["halte_grund"] or "")


def _zahl(wert):
    return "nicht messbar" if wert is None else str(wert)


def _rebase_text(w):
    if w["rebase_nicht_messbar"]:
        return "nicht messbar (%s; Rebase-Summe, Wiederholungen und PRs mit Rebase)" % w["rebase_nicht_messbar"]
    return "%d Rebases in %d PRs, davon Wiederholungen (ab dem 2.) %d (Marke rebase:<n>)" % (
        w["rebase_summe"], w["prs_mit_rebase"], w["rebase_wiederholungen"])


def text(e):
    f, g = e["fenster"], e["gesamt"]
    gk = e.get("anteile_gekuerzt", False)
    z = ["SCHLANK-MESSUNG (SYS-SCHLANK-01 E4.2) - lesend",
         "Fenster %s .. %s (UTC), PRs nach %s gemergt, aus %s gemergten PRs (gh pr list --state merged, "
         "je Anfrage bis zu --limit %d +1 Treffer, Zeitfenster halbiert wenn voll)" % (
             f["von"], f["bis"], f["basis"], _zahl(f["prs_geholt"]), f["limit"]),
          "Landung = gemergter PR; Anteil ticket = ticket/-PRs durch alle Landungen im gezaehlten Zeitraum je Woche.",
         "Quellen: Zweig/Anteil aus gh headRefName; Marken aus gh labels; Stellung aus headRefName + "
          "historische_weg_stellung (Standard: Set unbekannt ohne historischen Beleg; injizierte Lesung moeglich).",
         "Feste Regel, keine unabhaengige Gegenprobe: ticket/-PRs zaehlen als schlank (die Ticket-Sitzung IST "
          "der schlanke Weg); welle/-PRs brauchen historische Belege aus einer injizierten Lesung.",
          "Vorbehalt Stellung: Ohne historischen Beleg bleiben Set-Landungen unbekannt; "
          "der heutige Arbeitsordner wird nicht zur historischen Stellung umgedeutet.",
         "Halte-Messweg: %s (%s)" % (e["halte_messung"]["modus"], e["halte_messung"]["quelle"])]
    h = e["halte_messung"]
    if h["modus"] == "events":
        z.append("Ereignis-Abrufe: %d für %d PRs, Budget --limit %d; je GET eine Seite mit maximal %d "
                 "Ereignissen (GitHub-Maximum), weitere Seite => nicht messbar. PR-Menge: %s." % (
                     h["abrufe"], h["prs"], h["limit"], h["ereignisse_pro_seite"], h["prs_quelle"]))
    z.append("")
    for w in e["wochen"]:
        kopf = "%s (%s..%s%s)%s" % (
            w["woche"], w["von"], w["bis"], ", Teilwoche" if w["teilwoche"] else "",
            " - laufend" if w["laufend"] else "")
        if w["landungen_nicht_messbar"]:
            z += [kopf,
                  "  Landungen gesamt: nicht messbar (%s); Zweig, Marken, Stellung, Anteile und Rebase "
                  "ebenfalls nicht messbar." % w["landungen_nicht_messbar"],
                  "  Halte: " + _halte_text(w)]
            continue
        z += [kopf,
              "  Landungen gesamt:   %d   (aus %d gemergten PRs im Zeitraum %s..%s)" % (
                  w["landungen"], w["landungen"], w["von"], w["bis"]),
              "  Zweig:              ticket/ %d · welle/ %d · sonstige %d   -> Anteil ticket %s" % (
                  w["zweig"]["ticket"], w["zweig"]["welle"], w["zweig"]["sonstige"],
                  _pro(w["anteil_ticket"], gk)),
              "  Gegenprobe Marke:   weg:schlank %d · weg:alt %d · ohne Marke %d · beide %d" % (
                  w["marke"]["schlank"], w["marke"]["alt"], w["marke"]["ohne"], w["marke"]["beide"]),
              "  Gegenprobe Stellung:schlank %d · alt %d · unbekannt %d   -> Anteil schlank nach Stellung %s"
              "   (Marke widerspricht Stellung: %d; ticket/-PRs fest schlank, s. feste Regel)" % (
                  w["stellung"]["schlank"], w["stellung"]["alt"], w["stellung"]["unbekannt"],
                  _pro(w["anteil_schlank_nach_stellung"], gk), w["marke_widerspricht_stellung"]),
              "  Rebase:             " + _rebase_text(w),
              "  Halte: " + _halte_text(w)]
    z += ["", "GESAMT (%d Wochen): Landungen %s · ticket/ %s (%s) · welle/ %s · sonstige %s · Rebase: "
              "%s · Halte: %s" % (len(e["wochen"]), _zahl(g["landungen"]), _zahl(g["zweig"]["ticket"]),
                                  _pro(g["anteil_ticket"], gk), _zahl(g["zweig"]["welle"]),
                                  _zahl(g["zweig"]["sonstige"]), _rebase_text(g), _halte_text(g))]
    o = e["halte_offen_jetzt"]
    z.append("Halte offen jetzt (Stand Abruf, nicht wochengenau): %s" % (
        "nicht messbar (Abriss; Grund siehe Meldungen)" if o is None else
        "%d offene PRs mit wartet-auf-hans %s%s" % (
            o["anzahl"], o["grund"] or "",
            " (Beleg fuer mehr als --limit %d: Anfrage voll)" % f["limit"]
            if o["anzahl"] > f["limit"] else "")))
    s, k = e["scripts"], e["kern"]
    z += ["scripts/-Zeilen: %d in %d .py-Dateien (%s)%s" % (
              s["zeilen"], s["dateien"], s["quelle"],
              " (Untergrenze — %d Datei(en) unlesbar)" % len(s["fehlend"]) if s["fehlend"] else ""),
          "Kern-Byte: %s (%s)" % (k["bytes"], k["quelle"])]
    if "ausgang" in e:
        a = e["ausgang"]
        bp = a["bauplan_messung"]
        eigene = "/".join(
            str(v["first_parent"]["gesamt"]) if "gesamt" in v["first_parent"] else "nicht messbar"
            for v in a["zeitraeume"].values())
        z += ["", "AUSGANGSWERT (Ziel-Karte: %d Landungen in 14 Tagen, bleibt unveraendert)" % a["ziel_karte"],
              "  " + a["hinweis_fenster"],
              "  Definition: " + a["definition"],
              "  Drei Zahlen: Ziel-Karte %d Landungen · Bauplan-Messung %d First-Parent-Commits (%s) · "
              "eigene Messung %s First-Parent-Commits (die beiden Zeitraeume unten, 14/15 Tage)." % (
                  a["ziel_karte"], bp["first_parent"], bp["fenster"], eigene),
              "  Vergleichbarkeit: nur die First-Parent-Zahlen waeren mit der Ziel-Zahl vergleichbar, aber "
              "die Abgrenzung ist unbelegt (Bauplan B0: Zaehlungsweise abweichend) - sie taugen deshalb nur "
              "zur Groessenordnung, nicht als direkter Vergleich mit der Ziel-Zahl."]
        for name, v in a["zeitraeume"].items():
            fp = v["first_parent"]
            fps = ("Fehler: " + fp["fehler"]) if "fehler" in fp else (
                "%d First-Parent-Commits (davon %d Merge-Commits, %d Einzel-Commits)" % (
                    fp["gesamt"], fp["merge_commits"], fp["einzel_commits"]))
            z.append("  %s: %s gemergte PRs · %s%s" % (
                name, _zahl(v["prs"]), fps, " · Grund: " + v["nicht_messbar"] if v["nicht_messbar"] else ""))
            if v["prs"] == 0 and fp.get("gesamt"):
                z.append("    -> kein PR in diesem Zeitraum: Arbeit landete damals lokal per Merge (vor dem "
                         "PR-Weg).")
    if e["meldungen"]:
        z += ["", "MELDUNGEN"] + ["  - " + m for m in e["meldungen"]]
    if e["gekuerzt"]:
        z.append("ERGEBNIS GEKUERZT / UNVOLLSTAENDIG - Abrisse und unlesbare Rebase-Marken bleiben nicht "
                 "messbar; andere gekuerzte Anzahl-Zahlen sind Untergrenzen, Anteile sind bei gekuerzter "
                 "PR-Quelle dagegen nicht belastbar (Stichprobe gekuerzt); Exit 2 bei Landungs-Abriss oder "
                 "git-Fehler, sonst 3 - auch bei unlesbaren scripts-Dateien oder Kern-Byte-Zugriff.")
    return "\n".join(z)


def _datum(wert):
    try:
        return date.fromisoformat(wert)
    except ValueError:
        raise argparse.ArgumentTypeError("Datum JJJJ-MM-TT erwartet: %r" % wert)


def main(argv=None, heute=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--wochen", type=int, default=4, help="Anzahl Kalenderwochen bis heute (Vorgabe 4)")
    ap.add_argument("--von", type=_datum)
    ap.add_argument("--bis", type=_datum)
    ap.add_argument("--limit", type=int, default=LIMIT_VORGABE)
    ap.add_argument("--basis", default=BASIS_VORGABE)
    ap.add_argument("--repo", help="OWNER/REPO (sonst das Repo des Arbeitsordners)")
    ap.add_argument("--ausgang", action="store_true", help="Ausgangswert 05.-19.10. neben die Ziel-Zahl 426")
    ap.add_argument("--halte-per-events", action="store_true",
                    help="Halte aus labeled-Ereignissen nach Ereignisdatum (UTC); max. --limit GETs, "
                         "eine Seite mit bis zu 100 Ereignissen je PR; Teilspur => nicht messbar")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ci-wege", action="store_true", help="CI-Wege aus Jobs/Befund messen (Standardlauf unveraendert)")
    a = ap.parse_args(argv)
    heute = heute or datetime.now(timezone.utc).date()
    bis = a.bis or heute
    von = a.von or montag(bis - timedelta(weeks=max(a.wochen, 1) - 1))
    if von > bis or a.limit < 1:
        print("FEHLER: von muss <= bis und limit >= 1 sein.", file=sys.stderr)
        return 2
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if a.ci_wege:
            ci = messen_ci_wege(von, bis, a.repo)
            print(json.dumps({"ci_wege": ci}, ensure_ascii=False, indent=2) if a.json else text_ci_wege(ci))
            return 3 if ci["gekuerzt"] else 0
        e = messen(von, bis, limit=a.limit, basis=a.basis, repo=a.repo, ausgang=a.ausgang, heute=heute,
                   halte_per_events=a.halte_per_events)
    except MessFehler as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(e, ensure_ascii=False, indent=2) if a.json else text(e))
    if e.get("git_fehler"):
        print("FEHLER: git (Ausgangswert): %s" % e["git_fehler"], file=sys.stderr)
        return 2
    if e["gesamt"]["landungen_nicht_messbar"]:
        print("FEHLER: %s" % e["gesamt"]["landungen_nicht_messbar"], file=sys.stderr)
        return 2
    return 3 if e["gekuerzt"] else 0


if __name__ == "__main__":
    sys.exit(main())
