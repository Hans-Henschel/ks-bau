#!/usr/bin/env python3
"""Wartet-Liste (Ticket #2082, SYS-AQ-MOD-01 W1): offene Tickets, die auf Hans warten, als JSON.

  python scripts/wartet_liste.py                     alle wartenden Tickets als JSON-Liste auf stdout
  python scripts/wartet_liste.py --seit <kennung>    zusaetzlich je Ticket die neuen Kommentare (Kennung > N)
  python scripts/wartet_liste.py --repo OWNER/REPO   gh spricht mit diesem Repo statt mit dem des Arbeitsordners

Quelle ist `gh api graphql` (offene Issues mit Marke wartet-auf-hans; nur lesend; dieses Skript schreibt nie an
GitHub). Je Ticket entscheidet dieselbe Lesung wie `wartet_marke.wartet_zeile`: juengste Wartet-Zeile aus den
Kommentaren, sonst der Abschnitt `## Wartet auf Hans` im Ticket-Text; Inhalt mit "Nichts" = nichts, sonst offen.
In die Liste kommt genau ein Ticket mit dem Zustand OFFEN; traegt ein Ticket die Marke, aber die juengste Zeile
ist "Nichts" oder fehlt, erscheint es nicht und eine Zeile `WARNUNG: #<nr> ...` auf stderr nennt den Widerspruch
Marke/Zeile. Ausnahme wie bei `wartet_marke._ein_ticket`: `grund:aktivierung` als einziger `grund:`-Wert bleibt
bis zur Landung ohne Warnung.

Stand-Notiz: der juengste Kommentar, dessen erste Zeile `Stand` beginnt (`ticket_sitzung._STAND_ZEILE`), sonst
der Abschnitt `## Stand` im Ticket-Text (`ticket_sitzung._stand_aus_text`), sonst null. Kein zweiter Parser:
beide Muster und Helfer kommen aus `ticket_sitzung`; dessen Import ist ohne Seiteneffekt belegt (nur
Konstanten, Regexe, Module und ein `sys.path`-Eintrag, kein Netz, kein Unterprozess, kein Schreiben).

Ausgabe stdout: JSON-Liste (`ensure_ascii=True`, nach `nr` aufsteigend), je Ticket `nr` (int), `titel` (str),
`frage` (str, Inhalt der Wartet-Zeile), `frage_echt` (str oder null: erster offener Grund, dessen Kennung nicht
mit `halt-` beginnt; null = nur Marke), `stand_notiz` (str oder null), `letzter_kommentar_id` (int oder null
ohne Kommentare). Mit `--seit N` zusaetzlich `neue_kommentare`: alle Kommentare mit Kennung > N, aelteste
zuerst, je `id` (int), `autor` (login oder "?"), `zeit` (createdAt), `text` (body). Die Kennung ist die Zahl aus
`url` hinter `#issuecomment-` (die Knoten-`id` von gh ist nicht ordnungsfaehig). stderr traegt nur Meldungen,
stdout bleibt reine JSON-Liste.

Grenzen (Wert + Quelle + Folge stehen in `wartet_marke`; hier nur der Verweis):
- Ticket-Liste: `wartet_marke.LISTE_GRENZE` = 1000. Liefert gh genau so viele Eintraege, bricht der Lauf laut
  ab (Exit 1), weil die Liste abgeschnitten sein kann.
- GraphQL-Seiten: `wartet_marke.TICKET_SEITE` = 20; Labels vollständig bis 50, darüber lauter Fehler.
- Kommentare je Ticket: die letzten `wartet_marke.KOMMENTAR_GRENZE` = 100; nur bei mehr als 100 insgesamt
  wird einzeln per `gh issue view` vollständig nachgelesen (E214), auch für alte Wartet-Zeilen und --seit.
- gh-Aufruf: `wartet_marke._gh_cli` mit `wartet_marke.GH_ZEITLIMIT` = 60 s je Aufruf, kein Wiederholen.

Exit-Codes: 0 ohne Fehler, auch bei Warnungen und leerer Liste (`[]`) . 1 bei Lese-Fehler der Liste (kein
stdout-JSON) oder mindestens einem unlesbaren Einzel-Ticket (die lesbaren erscheinen trotzdem, je Fehler eine
Zeile `FEHLER: #<nr> ...` auf stderr).
"""
import argparse
import json
import re
import sys
from dataclasses import dataclass, field

import ticket_sitzung as ts
import wartet_marke as wm

# Kommentar-Kennung aus der Kommentar-URL: `...#issuecomment-6902202527` (gemessen 2026-11-17 an #2082).
# Folge: fehlt die Zahl, ist das Ticket ein Lese-Fehler; es wird keine Kennung geraten.
_KENNUNG = re.compile(r"#issuecomment-(\d+)\s*$")


@dataclass
class Ergebnis:
    """Ausgang eines Listen-Laufs. `warnungen`/`fehler` sind Textzeilen fuer stderr."""
    eintraege: list = field(default_factory=list)   # je Ticket ein dict (Vertrag im Modul-Docstring)
    warnungen: list = field(default_factory=list)   # "WARNUNG: ..."
    fehler: list = field(default_factory=list)      # (nr, Ursache)

    @property
    def ok(self):
        return not self.fehler


def _kommentar_kennung(k):
    """int aus der Kommentar-URL; ValueError, wenn sie fehlt oder nicht lesbar ist (kein Raten)."""
    url = k.get("url") if isinstance(k, dict) else None
    treffer = _KENNUNG.search(url) if isinstance(url, str) else None
    if not treffer:
        raise ValueError("Kommentar ohne lesbare Kennung (url fehlt oder traegt kein '#issuecomment-<zahl>')")
    return int(treffer.group(1))


def _titel(t):
    titel = t.get("title")
    if not isinstance(titel, str):
        # Lese-Fehler des Tickets, kein Programmierfehler: der Aufrufer sammelt ihn als "FEHLER: #<nr>".
        raise ValueError("Titel fehlt oder ist kein Text")  # noqa: TRY004
    return titel


def _stand_notiz(body, kommentare):
    """Juengster Stand-Kommentar, sonst Abschnitt `## Stand` im Text, sonst None (wie `ticket_sitzung` `wieder`)."""
    stellen = [i for i, k in enumerate(kommentare)
               if ts._STAND_ZEILE.match(ts._erste_zeile(k.get("body")))]
    if stellen:
        text = (kommentare[stellen[-1]].get("body") or "").replace("\r\n", "\n").strip()
        return text or None
    return ts._stand_aus_text(body)


def _autor(k):
    a = k.get("author")
    return (a.get("login") if isinstance(a, dict) else None) or "?"


def _ein_ticket(t, seit, historie=None):
    """(eintrag oder None, warnung oder None, kennungen) fuer ein gelesenes Ticket; ValueError = nicht lesbar."""
    nr = t["number"]
    marken = [l["name"] for l in t.get("labels") or []]
    hat = wm.MARKE in marken
    # Ausnahme nur, wenn grund:aktivierung der EINZIGE grund:-Wert ist (wie `wartet_marke._ein_ticket`).
    gruende = {m.lower() for m in marken if m.lower().startswith("grund:")}
    aktiv = gruende == {wm.GRUND_AKTIVIERUNG}

    kommentare = t.get("comments") or []
    kennungen = [_kommentar_kennung(k) for k in kommentare]
    zustand, _ort, inhalt = wm.wartet_zeile(t.get("body"), kommentare, historie=historie)
    if zustand != wm.OFFEN:
        if hat and not aktiv:
            warnung = (f"WARNUNG: #{nr}: Marke {wm.MARKE} gesetzt, juengste Zeile ist "
                       f"{'NICHTS' if zustand == wm.NICHTS else 'keine Wartet-Zeile'} - Ticket erscheint nicht "
                       "(Widerspruch Marke/Zeile; Zeile nachtragen oder Marke von Hand entfernen).")
            return None, warnung, kennungen
        return None, None, kennungen

    # W18: `halt-<Stempel>` schreibt die Maschine beim Lauf-Abbruch; jede andere offene Zeile ist eine Frage.
    gruende = wm.offene_gruende(t.get("body"), kommentare, historie=historie)
    eintrag = {
        "nr": nr,
        "titel": _titel(t),
        "frage": inhalt,
        "frage_echt": next((text for kennung, _, text in gruende
                            if not (kennung or "").startswith("halt-")), None),
        "stand_notiz": _stand_notiz(t.get("body"), kommentare),
        "letzter_kommentar_id": kennungen[-1] if kennungen else None,
    }
    if seit is not None:
        neu = sorted(((kid, k) for kid, k in zip(kennungen, kommentare) if kid > seit), key=lambda p: p[0])
        eintrag["neue_kommentare"] = [{"id": kid, "autor": _autor(k), "zeit": k.get("createdAt"),
                                       "text": k.get("body") or ""} for kid, k in neu]
    return eintrag, None, kennungen


def liste(gh, seit=None):
    """Werkzeug-Einstieg. `gh(*args)` liefert den Standardausgabe-Text oder endet mit SystemExit (wie
    `wartet_marke.abgleichen`). Lese-Fehler der Liste und der Abbruch an LISTE_GRENZE gehen an den Aufrufer,
    bevor etwas ausgegeben ist; ein unlesbares Einzel-Ticket stoppt die anderen nicht und steht in `fehler`.
    Es wird nur gelesen, nie geschrieben."""
    daten, fehler = wm.tickets_lesen(gh, marke=wm.MARKE)
    erg = Ergebnis()
    erg.fehler.extend(fehler)
    for t in daten:
        nr = t.get("number", "?") if isinstance(t, dict) else "?"
        try:
            wm._lesbar(t)
            historie = wm.historie_fuer(gh, nr, t.get("body"), t.get("comments"))
            eintrag, warnung, _kennungen = _ein_ticket(t, seit, historie=historie)
        except (SystemExit, OSError, ValueError) as exc:
            erg.fehler.append((nr, f"nicht lesbar: {wm._ursache(exc)}"))
            continue
        if warnung:
            erg.warnungen.append(warnung)
        if eintrag is not None:
            erg.eintraege.append(eintrag)
    erg.eintraege.sort(key=lambda e: e["nr"])
    return erg


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seit", type=int, metavar="KOMMENTAR_ID",
                    help="zusaetzlich die Kommentare mit Kennung groesser als N ausgeben")
    ap.add_argument("--repo", help="OWNER/REPO fuer gh (Vorgabe: Repo des Arbeitsordners)")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        erg = liste(wm._gh_cli(args.repo), seit=args.seit)
    except (SystemExit, ValueError, OSError) as exc:
        print(f"ABBRUCH: Wartet-Liste: {wm._ursache(exc)}", file=sys.stderr)
        return 1
    for zeile in erg.warnungen:
        print(zeile, file=sys.stderr)
    for nr, ursache in erg.fehler:
        print(f"FEHLER: #{nr} {ursache}", file=sys.stderr)
    print(json.dumps(erg.eintraege, ensure_ascii=True))
    return 0 if erg.ok else 1


if __name__ == "__main__":
    sys.exit(main())
