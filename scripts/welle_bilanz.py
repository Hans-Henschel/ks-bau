#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""welle_bilanz.py — Geruest-Erzeuger der Hans-Welle-Bilanz (set-familien-blind).

Kanonischer Vertrag: BAUPLAN_SYS-ABSCHLUSS-DIRIGENT-01.md, Bau-Etappe D2
(D2.3 "Der Vertrag", D2.4 "Ein-/Ausgang", D2.4a "dreistufiger Bilanz-Vertrag",
Nr.3 Feld-Zonen, Nr.4 Geruest-Erzeuger — Hans-Entscheid 2026-08-19).

WAS DIESES MODUL IST
--------------------
Eine reine Bibliotheks-Funktion (kein IO, kein Schreiben, CLI optional und NICHT
abnahme-relevant). Sie nimmt EINEN dict mit Lauf-Zustand entgegen und gibt EINEN
dict zurueck — dieselbe Bauart wie `buchhaltung_planen` im früheren Abschluss-Skript
(damit ein spaeterer Adapter beide gleich behandelt).

Der Erzeuger schreibt KEINE Bilanz-Prosa. Er liefert (Nr.4, D2.2b Zuschnitt (i)):
  * das Feld-Geruest in Vorlagen-Reihenfolge (vier Felder unter dem Blockkopf),
    jedes Feld als markierte Router-Leerstelle `[ROUTER: ...]`;
  * an "Was wurde gebaut"/"Warum" die belegbaren Zahlen + geschlossenen Tickets
    als markierte Beleg-Zuarbeit (`[BELEG] ...`) — Zitat, keine Prosa;
  * die `nicht_belegt`-Liste (jede nicht belegbare Tatsache ausgeschrieben,
    niemals weggelassen — Kern-P0 "keine stillen Limits");
  * getrennt vom Text den woertlich zitierten `rohstoff`
    (`claimed_substance`, Commit-Betreffzeilen, geschlossene Tickets,
    Archiv-Ziele, Zahlen) — bewusst NICHT im `text` (D2.2b).
Die verstaendlichen Saetze schreibt der Router.

SET-BLINDHEIT (Abnahme a, HART)
-------------------------------
Kein set-abhaengiger Sonderweg im Kontrollfluss (kein `if`-Zweig auf eine
Set-Familie). Die Set-Kennung darf im Text als Wert erscheinen, nie den Ablauf
steuern. Gegenprobe: identischer Blockkopf + identische Feldnamen fuer zwei
Wellen verschiedener Set-Arten.

STUFE 1 VON 3 (D2.4a); STUFE 3 NOCH NICHT VERORTET
--------------------------------------------------
Dieser Erzeuger baut NUR Stufe 1 (Maschinen-Entwurf) und prueft NUR die Teile,
die er selbst fuellt — mit den syntaktischen Regeln (A) aus D2.3, Urteil 0/2.
  * Maschinell durchgesetzt (koennen `exit=2` ausloesen): A2, A3, A4, A5, A6, A7.
  * A1 (Satz-Anzahl je Feld) hat auf dem Leerstellen-Entwurf leere Domaene —
    der Erzeuger fuellt keine Prosa-Saetze, also gibt es nichts zu zaehlen.
    A1 ist implementiert (`_pruefe_satzanzahl`), feuert aber nur auf real
    gefuellte Felder und gehoert damit sachlich zu Stufe 3.
  * B1-B3 (Laien-Verstaendlichkeit, EINE konkrete Wurzel, Traegt die
    Uebersetzung) sind menschlicher/Sprachmodell-Massstab und laufen NIE in
    den Exit (D2.3, sonst toter Gruen-Zustand).
Stufe 2 (Router fuellt die Leerstellen) und Stufe 3 (Pruefung des fertigen
Gesamt-Blocks: Vollstaendigkeit + A am ganzen Block + B als menschlicher
Massstab) sieht der Erzeuger nie — Stufe 3 ist ein benannter, noch nicht
verorteter Schritt (D2.4a).
"""
from __future__ import annotations

import re
from typing import Any

# --- Vertrags-Konstanten ----------------------------------------------------

BLOCKKOPF = "**Hans-Welle-Bilanz:**"

# Vier Felder, Reihenfolge exakt (Nr.3-Tabelle; viertes Feld Hans-Entscheid Nr.3).
FELD_WAS = "Was wurde gebaut"
FELD_WARUM = "Warum"
FELD_AENDERT = "Was ändert sich für Dich"
FELD_LIEGT = "Was jetzt bei Dir liegt"
FELDER = [FELD_WAS, FELD_WARUM, FELD_AENDERT, FELD_LIEGT]

# Markierte Router-Leerstellen. Bewusst ziffern-, klammer- und unterstrich-frei,
# damit die eigene Selbstpruefung (A2/A4) am fixen Maschinen-Text nicht anschlaegt.
_LEERSTELLE = {
    FELD_WAS: "[ROUTER: Laien-Sätze — welches Verhalten ist jetzt anders. "
              "Beleg unten NICHT wörtlich übernehmen, sondern in Klartext fassen.]",
    FELD_WARUM: "[ROUTER: eine konkrete Wurzel — welcher Schmerz, welche Lücke. "
                "Maschinen-Vorschlag unten prüfen, nicht kopieren.]",
    FELD_AENDERT: "[ROUTER: Anwender-Wirkung — reine Router-Leerstelle, "
                  "keine Maschinen-Zuarbeit.]",
    FELD_LIEGT: "[ROUTER: welche Entscheidung oder Aktion jetzt bei Hans liegt — "
                "reine Router-Leerstelle, keine Maschinen-Zuarbeit.]",
}

# Nur "Was wurde gebaut" und "Warum" bekommen Maschinen-Beleg-Zuarbeit (Nr.3).
_FELDER_MIT_ZUARBEIT = {FELD_WAS, FELD_WARUM}

_BELEG = "[BELEG]"   # Praefix einer Zitat-/Rohstoff-Zeile: Code-Spuren hier erlaubt.
_ROUTER = "[ROUTER:"  # Praefix einer markierten Leerstelle.

# --- Syntaktische Regeln A2-A7 (D2.3) ---------------------------------------

# A2 Code-Spuren (feedback:62-64, WORKFLOW_BUILD_INHALT.md:67-68): verbotene
# Variablen-/Funktions-/Klassennamen UND Code-Pfade im „Was"-Feld. Deckt ab:
#   * Datei-Pfad mit ODER ohne :Zeile — `scripts/bilanz.py`, `datei.py:123`;
#   * `funktion()`;
#   * snake_case / fuehrender `_unterstrich` — `variable_name`, `_privat`;
#   * CamelCase mit internem Gross-nach-Klein — `BilanzErzeuger`, `erzeugeBilanz`.
# Die fixen Maschinen-Texte (`_LEERSTELLE`, Feld-/Blockkopf) sind bewusst frei
# von Unterstrich-, CamelCase- und Pfad-Mustern zu halten, damit A2 nicht am
# eigenen Ausgang anschlaegt; `[BELEG]`-Zeilen werden ohnehin uebersprungen.
_A2_CODE_SPUR = re.compile(
    r"[\w/.-]+\.py\b"               # Datei-Pfad (mit/ohne :Zeile), z.B. scripts/bilanz.py
    r"|\b[a-zA-Z_]\w*\(\)"          # funktion()
    r"|\b\w*_\w+\b"                 # snake_case / _unterstrich
    r"|\b[A-Za-z]*[a-z][A-Z]\w*\b"  # CamelCase (BilanzErzeuger, erzeugeBilanz)
)
# A3 Herkunfts-Kennungen: Commit-Hash (>=7 hex, min. eine Ziffer), Branch, PR.
_A3_KENNUNG = re.compile(
    r"(?=[0-9a-f]*[0-9])\b[0-9a-f]{7,40}\b"  # Commit-Hash
    r"|\bwelle/[\w./-]+"                       # Branch-Name
    r"|#\d+\b"                                  # PR-/Issue-Nummer
)
# A4 Zahlen-Sperre (nur im "Was"-Feld): Bytes/Token/Zeilen.
_A4_ZAHL = re.compile(r"\b\d+\b")
# A5 englische Tech-Wort-Stoppliste (Wortliste, ob Uebersetzung danebensteht: B3).
_A5_ENGLISCH = ("merged", "pushed", "released", "committed", "refactored")
# A6 Floskel-Stoppwortliste (antwort_disziplin.md:38-42).
_A6_FLOSKEL = ("du hast recht", "guter punkt", "gerne")
# A7 Klasse-0-Formel — bei Klasse 1+ per Stringvergleich verboten.
_A7_KLASSE0_WENDUNG = "nichts wesentliches"


# --- Selbstpruefung (Stufe 1, nur A-Regeln, nur eigener Ausgang) ------------

def _zaehle_saetze(prosa: str) -> int:
    """Grobe Satzzaehlung ueber Satzende-Zeichen (A1-Hilfe)."""
    return len([s for s in re.split(r"[.!?]+", prosa) if s.strip()])


def _ist_leerstelle(feld_prosa: str) -> bool:
    """True, wenn das Feld nur eine markierte Router-Leerstelle traegt."""
    return _ROUTER in feld_prosa


def _pruefe_satzanzahl(feld: str, feld_prosa: str) -> list[str]:
    """A1 — Satz-Anzahl je Feld (3-5 / 1-2 / 1-2).

    Leere Domaene auf dem Leerstellen-Entwurf: eine markierte Leerstelle ist
    keine Prosa und wird uebersprungen. Feuert erst, wenn ein Feld real gefuellt
    ist — das ist sachlich Stufe 3, nicht Stufe 1.
    """
    if _ist_leerstelle(feld_prosa):
        return []
    n = _zaehle_saetze(feld_prosa)
    grenzen = {FELD_WAS: (3, 5)}.get(feld, (1, 2))
    lo, hi = grenzen
    if not (lo <= n <= hi):
        return [f"A1: Feld „{feld}“ hat {n} Sätze, erlaubt {lo}-{hi}."]
    return []


def pruefe_bilanz_block(text: str, klasse: int) -> tuple[int, list[str]]:
    """Stufe-1-Selbstpruefung eines Bilanz-Textes gegen die A-Regeln aus D2.3.

    GELTUNGSBEREICH je Regel — strikt nach dem Vertrags-Wortlaut, nicht nach
    Annahme:
      * A2/A3/A4/A5 — nur im Feld „Was wurde gebaut". Beleg: die A-Tabelle
        (BAUPLAN :752-754) sagt fuer A2/A3/A4 woertlich „im Was-Feld"; A5 nennt
        in der Tabellen-Zeile (:755) keinen Scope, aber ihre Fundstelle
        `feedback_welle_bilanz_an_hans.md:67` ist die Zeile
        „Was-wurde-gebaut-Feld" unter der Ueberschrift „Anti-Pattern" (:65) — derselbe Scope. Damit feuert keine
        dieser Regeln auf der maschinen-erzeugten Kopfzeile (die ist kein Feld)
        oder auf einem Router-Feld ausserhalb „Was".
      * A6 (Floskel) — BLOCK-WEIT. Fundstelle `antwort_disziplin.md:38-42` ist
        eine allgemeine Antwort-Disziplin-Regel ohne Feld-Bindung.
      * A7 (Klasse-0-Formel) — BLOCK-WEIT, per Stringvergleich am ganzen Text.

    Zitat-/Rohstoff-Zeilen (`[BELEG] ...`) werden nur fuer A2/A3/A4/A5
    uebersprungen — dort sind Code-Spuren/Zahlen ausdruecklich erlaubt
    (D2.3 A2). Die block-weiten Regeln A6/A7 greifen auch auf Belegzeilen.
    `rohstoff` steht ohnehin nicht im `text`.

    Rueckgabe: (exit, meldungen). exit=2, sobald eine A-Regel bricht, sonst 0.
    Wiederverwendbar: der Erzeuger ruft sie auf seinem eigenen Ausgang auf;
    ein spaeterer Stufe-3-Schritt kann sie am fertigen Block wiederverwenden.
    """
    meldungen: list[str] = []
    aktuelles_feld: str | None = None

    for zeile in text.splitlines():
        s = zeile.strip()
        if not s:
            continue
        low = zeile.lower()

        # A6 — Floskel, BLOCK-WEIT: laeuft auf JEDER Zeile, auch auf
        # `[BELEG]`-Zeilen. Der Beleg-Skip darf nur die zitat-erlaubten Regeln
        # (A2/A3, und die zahl-/wort-sensiblen A4/A5) aussparen, nicht die
        # block-weiten Antwort-Disziplin-Regeln (Gegencheck-Runde-2 Punkt B).
        for f in _A6_FLOSKEL:
            if f in low:
                meldungen.append(f"A6: Floskel „{f}“: {s}")

        kopf = re.match(r"-\s+\*\*(.+?):\*\*", s)
        if kopf:
            aktuelles_feld = kopf.group(1)

        if s.startswith(_BELEG):
            continue  # Zitat-Zone — A2/A3/A4/A5 ausgespart (Code-Spuren/Zahlen
            #           dort erlaubt, D2.3 A2). A6 lief oben schon.

        # A2/A3/A4/A5 — nur im „Was wurde gebaut"-Feld (Vertrags-Scope).
        if aktuelles_feld == FELD_WAS:
            if _A2_CODE_SPUR.search(zeile):
                meldungen.append(f"A2: Code-Spur im „{FELD_WAS}“-Feld: {s}")
            if _A3_KENNUNG.search(zeile):
                meldungen.append(
                    f"A3: Herkunfts-Kennung im „{FELD_WAS}“-Feld: {s}")
            if _A4_ZAHL.search(zeile):
                meldungen.append(f"A4: Zahl im „{FELD_WAS}“-Feld: {s}")
            for w in _A5_ENGLISCH:
                if re.search(rf"\b{re.escape(w)}\b", low):
                    meldungen.append(f"A5: englisches Tech-Wort „{w}“: {s}")

    # A7 — Klasse-0-Formel nur bei Klasse 0, block-weit.
    if klasse != 0 and _A7_KLASSE0_WENDUNG in text.lower():
        meldungen.append(
            f"A7: Wendung „{_A7_KLASSE0_WENDUNG}“ ist bei Klasse {klasse} (≥1) verboten.")

    return (2 if meldungen else 0), meldungen


# --- Rohstoff-/Beleg-Aufbereitung -------------------------------------------

def _ticket_ids(geschlossen: Any) -> list[str]:
    ids = []
    for e in geschlossen or []:
        tid = e.get("id") if isinstance(e, dict) else e
        if tid:
            ids.append(str(tid))
    return ids


def _archiv_ziele(verschiebungen: Any, schon_archiviert: Any) -> list[Any]:
    """Verbatim gesammelte Archiv-Ziele aus dem D1-Buchhaltungsplan."""
    ziele = []
    for eintrag in (verschiebungen or []):
        ziele.append(eintrag)
    for eintrag in (schon_archiviert or []):
        ziele.append(eintrag)
    return ziele


def _delta_text(zeilen_delta: Any) -> str | None:
    """Rendert das Zeilen-Delta als `+P / -M`. None -> None (Aufrufer setzt
    `nicht belegt`). Ein leerer/None-Wert wird NIE als „0" gelesen."""
    if zeilen_delta is None:
        return None
    if isinstance(zeilen_delta, (tuple, list)) and len(zeilen_delta) == 2:
        plus, minus = zeilen_delta
        if plus is None or minus is None:
            return None
        return f"+{plus} / -{minus}"
    if isinstance(zeilen_delta, dict):
        plus = zeilen_delta.get("plus")
        minus = zeilen_delta.get("minus")
        if plus is None or minus is None:
            return None
        return f"+{plus} / -{minus}"
    return str(zeilen_delta)


# --- Der Erzeuger -----------------------------------------------------------

def erzeuge_bilanz(lauf_zustand: dict) -> dict:
    """Baut den Stufe-1-Entwurf der Hans-Welle-Bilanz aus dem Lauf-Zustand.

    Eingang (EIN dict): `welle_id`, `set_id`, `klasse`, `base_sha`, `head_sha`,
    `dateien`, `zeilen_delta`, `commits`, `geschlossen`, `verschiebungen`,
    `schon_archiviert`, `test_nachweis` (optional). Optional fuer den Rohstoff:
    `claimed_substance`, `commit_subjects`. `None` bei einem Wert heisst
    „nicht belegt" und wird NIE als „0/keine Aenderung" gelesen.

    Ausgang (dict, Bauart wie `buchhaltung_planen`):
      `text`        — Blockkopf + vier Felder als markierte Leerstellen,
                       Beleg-Zuarbeit an Feld 1/2, `nicht belegt`-Zeilen.
      `exit`        — 0/2 aus der Stufe-1-Selbstpruefung (nur A-Regeln).
      `grund`       — Kurzbegruendung bei `exit=2`, sonst None.
      `meldungen`   — Liste der Selbstpruefungs-Meldungen.
      `nicht_belegt`— Liste der ausgewiesenen Luecken.
      `rohstoff`    — woertlich zitierter Rohstoff, GETRENNT vom `text`.
    """
    z = lauf_zustand
    klasse = z.get("klasse")

    # --- Luecken sammeln (Kern-P0 „keine stillen Limits"): None -> ausweisen.
    nicht_belegt: list[str] = []

    dateien = z.get("dateien")
    if dateien is None:
        nicht_belegt.append(
            "Datei-Liste: nicht belegt (git-Delta lieferte None — NICHT als "
            "„keine Änderung“ zu lesen).")

    delta_text = _delta_text(z.get("zeilen_delta"))
    if delta_text is None:
        nicht_belegt.append(
            "Zeilen-Delta: nicht belegt (git lieferte None — kein Null-Delta "
            "annehmen).")

    commits = z.get("commits")
    if commits is None:
        nicht_belegt.append(
            "Commit-Anzahl: nicht belegt (kein Null-Wert annehmen).")

    geschlossen = z.get("geschlossen")
    if geschlossen is None:
        nicht_belegt.append(
            "Geschlossene Tickets: nicht belegt (Erhebung lieferte None).")
    elif len(geschlossen) == 0:
        # Leere Liste ist eine Aussage, kein Loch: ausschreiben (D2.2 c).
        nicht_belegt.append(
            "Geschlossene Tickets: keine — diese Welle schließt kein Ticket.")

    # Jede Quelle EINZELN pruefen (Kern-P0 „keine stillen Limits"): `None` ist
    # eine Luecke, eine leere Liste `[]` eine belegte Aussage (kein Loch) — genau
    # so wie `geschlossen` oben. Beide zusammen zu pruefen verstecken das eine
    # None hinter dem anderen `[]` (Gegencheck-Defekt 1).
    if z.get("verschiebungen") is None:
        nicht_belegt.append(
            "Archiv-Zug (Verschiebungen): nicht belegt (D1-Buchhaltungsplan "
            "nicht durchgereicht).")
    if z.get("schon_archiviert") is None:
        nicht_belegt.append(
            "Archiv-Zug (schon archiviert): nicht belegt (D1-Buchhaltungsplan "
            "nicht durchgereicht).")

    if z.get("test_nachweis") is None:
        nicht_belegt.append(
            "Test-Nachweis: nicht belegt (am Abschluss-Punkt nicht erhebbar, "
            "D2.2 b).")

    # Strukturell im Trockenlauf nicht vorhersagbar (D2.3 Ehrlichkeits-Vertrag).
    nicht_belegt.append(
        "Prüf-Runden / Gegencheck-Ergebnis: nicht belegt (der Abschluss sieht "
        "weder Audit-Tor noch Gegencheck).")
    nicht_belegt.append(
        "Blob-Verify / Push-Divergenz: nicht belegt (im Trockenlauf strukturell "
        "nicht vorhersagbar).")

    # --- Beleg-Zuarbeit fuer Feld 1/2 (markierte Zitat-Zeilen) --------------
    ticket_ids = _ticket_ids(geschlossen)
    zuarbeit_was: list[str] = []
    if ticket_ids:
        zuarbeit_was.append(
            f"{_BELEG} geschlossene Tickets: " + ", ".join(ticket_ids))
    if delta_text is not None:
        zuarbeit_was.append(
            f"{_BELEG} Zeilen-Delta: {delta_text} (Beleg, nicht ins Laien-Feld).")
    if commits is not None:
        zuarbeit_was.append(
            f"{_BELEG} Commit-Anzahl: {commits} (Beleg, nicht ins Laien-Feld).")
    if dateien is not None:
        zuarbeit_was.append(
            f"{_BELEG} geänderte Dateien: {len(dateien)} (Beleg, nicht ins "
            "Laien-Feld).")

    zuarbeit_warum: list[str] = []
    if ticket_ids:
        zuarbeit_warum.append(
            f"{_BELEG} Bau-Bezug (Vorschlag): geschlossenes Ticket "
            + ", ".join(ticket_ids) + " — Wurzel vom Router formulieren.")

    zuarbeit = {FELD_WAS: zuarbeit_was, FELD_WARUM: zuarbeit_warum}

    # --- Text bauen (set-blind: keine set-abhaengige Verzweigung) -----------
    welle_id = z.get("welle_id")
    set_id = z.get("set_id")
    zeilen: list[str] = [BLOCKKOPF, ""]
    # Set-Kennung erscheint als Wert im Text, nie im Kontrollfluss.
    kopf_zeile = "*Welle:* " + str(welle_id) + " · *Set:* " + str(set_id)
    zeilen.append(kopf_zeile)
    zeilen.append("")

    for feld in FELDER:
        zeilen.append(f"- **{feld}:** {_LEERSTELLE[feld]}")
        if feld in _FELDER_MIT_ZUARBEIT:
            for bel in zuarbeit.get(feld, []):
                zeilen.append("  " + bel)

    zeilen.append("")
    zeilen.append("nicht belegt:")
    for luecke in nicht_belegt:
        zeilen.append(f"- {luecke}")

    if z.get("unter_schwelle"):
        zeilen += ["", "### Unter der Schwelle geblieben"]
        for eintrag in z["unter_schwelle"]:
            zeilen.append("- {einwand} · {klasse} · {grund}".format(**eintrag))
    text = "\n".join(zeilen)

    # --- Stufe-1-Selbstpruefung (nur A-Regeln, eigener Ausgang) -------------
    exit_code, meldungen = pruefe_bilanz_block(text, klasse if klasse is not None else 1)
    # A1 zusaetzlich je Feld (leere Domaene auf dem Leerstellen-Entwurf).
    for feld in FELDER:
        meldungen.extend(_pruefe_satzanzahl(feld, _LEERSTELLE[feld]))
    if meldungen and exit_code == 0:
        exit_code = 2
    grund = None
    if exit_code == 2:
        grund = "Stufe-1-Selbstprüfung: " + "; ".join(meldungen)

    # --- Rohstoff, woertlich zitiert, GETRENNT vom text (D2.2b) -------------
    rohstoff = {
        "claimed_substance": z.get("claimed_substance"),   # verbatim, ggf. None
        "commit_subjects": list(z.get("commit_subjects") or []),  # verbatim
        "geschlossene_tickets": ticket_ids,
        "archiv_ziele": _archiv_ziele(z.get("verschiebungen"),
                                      z.get("schon_archiviert")),
        "zahlen": {
            "zeilen_delta": delta_text,          # None = nicht belegt
            "commits": commits,                   # None = nicht belegt
            "dateien_anzahl": (len(dateien) if dateien is not None else None),
            "base_sha": z.get("base_sha"),
            "head_sha": z.get("head_sha"),
        },
    }

    return {
        "text": text,
        "exit": exit_code,
        "grund": grund,
        "meldungen": meldungen,
        "nicht_belegt": nicht_belegt,
        "rohstoff": rohstoff,
    }


# --- CLI (optional, NICHT abnahme-relevant) ---------------------------------

def _main(argv: list[str]) -> int:
    import json
    import sys
    roh = sys.stdin.read()
    lauf_zustand = json.loads(roh) if roh.strip() else {}
    erg = erzeuge_bilanz(lauf_zustand)
    print(erg["text"])
    print()
    print(f"[exit={erg['exit']}]")
    if erg["grund"]:
        print(erg["grund"])
    return erg["exit"]


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv[1:]))
