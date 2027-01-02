"""Reine, getestete Kern-Funktionen der Pruefreihe-2-Arbeitsskripte (W-PR2-REPARATUR-E5-2).

Aus den lokalen, gitignorierten Arbeits-Skripten `sauber_pruefen.py` (Kandidaten-Status,
Fassungs-Kennung, Stufe-B-Buchung, Zugriffs-Pruefung) und `rep_reparatur_v4a.py`
(inhaltsgenaue Stand-Diff-Pruefung der Reparatur) ausgelagert, damit
`tests/test_pruefreihe2_pruefgut.py` sie in der CI ohne die Arbeits-Skripte pruefen kann.
Die Arbeits-Skripte importieren die Funktionen von hier und definieren sie nicht doppelt.

Grenzen: nur versionierte Module (pruefgut_bau, gegencheck); keine Pfade auf _runtime;
Ordner und Dateien kommen als Parameter herein. `cmd_stufe_b_buchen` braucht Lauf-Zustand
des Treibers (Kandidaten laden, Zeilen lesen/buchen, Rollen-Text, Prompt, Lesefassung): diese
sechs Funktionen sind Haken (`HAKEN`), die der Treiber mit `binde(...)` setzt; ohne Bindung
meldet jeder Haken laut `RuntimeError`.
"""

import hashlib
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_HIER = Path(__file__).resolve().parent
_REPO = _HIER.parents[2]
for _p in (str(_REPO / "scripts"), str(_HIER)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gegencheck  # noqa: E402
import pruefgut_bau as P  # noqa: E402
import wurzeln  # noqa: E402  (die EINE Quelle der Papier-Namen)

# Wert: Stufe-B-Modell · Quelle: Plan §5.1 Punkt 4 (nativer Claude-Code-Subagent,
# Claude-Kommandozeile bis 29.10. gesperrt) · Konsequenz: Zeilen tragen diese Kennung.
MODELL_STUFE_B = "claude-code-nativ:opus"
FAMILIE_STUFE_B = "anthropic"
# Wert: NO-GO-Kurzform 600 Zeichen · Quelle: Router-Wahl (Lesbarkeit der Lesefassung)
# · Konsequenz: der volle Text bleibt in der Zeile (Feld `antwort`).
KURZ_ZEICHEN = 600
# Pfade, die im Stand eines Kandidaten NICHT liegen duerfen (Plan §5.1 Punkt 4 (1),
# dieselbe Pruefung wie `cmd_ablegen`, pruefgut_bau.py). Alte Pfade bleiben (Stand-Snapshots
# alter Commits enthaelt plan/belege), die neuen E5c-Orte kommen hinzu (E5c, #1399).
STAND_VERBOTEN = ("plan/belege/pruefreihe2", "_runtime/pruefreihe2",
                  wurzeln.REL_BELEGE + "/gobias/faelle_20260924_ids.json",
                  wurzeln.REL_BELEGE + "/pruefreihe2",
                  wurzeln.REL_BELEGE + "/gobias/faelle_20260924_ids.json")
GELESEN_KOPF = re.compile(r"^\W*GELESENE\s+PFADE\b", re.I)
ALTE_FASSUNG = "gen4"      # Zeilen ohne Kennung (alle Belege vor Audit-Runde 6)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _norm(pfad):
    return str(pfad).replace("\\", "/").rstrip("/").lower()


def _jetzt():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --- Haken: Lauf-Zustand des Treibers, von `binde` gesetzt --------------------------
HAKEN = ("lade_kandidaten", "lese_zeilen", "rollen", "baue_prompt", "buche",
         "schreibe_lesefassung")


def _ungebunden(name):
    def _f(*_a, **_k):
        raise RuntimeError("pruefgut_kern: Haken %s nicht gebunden (binde(...) im Treiber)" % name)
    _f.__name__ = name
    return _f


lade_kandidaten = _ungebunden("lade_kandidaten")
lese_zeilen = _ungebunden("lese_zeilen")
rollen = _ungebunden("rollen")
baue_prompt = _ungebunden("baue_prompt")
buche = _ungebunden("buche")
schreibe_lesefassung = _ungebunden("schreibe_lesefassung")


def binde(**funktionen):
    """Setzt die Haken (Namen aus HAKEN); unbekannter Name wird laut."""
    for name, f in funktionen.items():
        if name not in HAKEN:
            raise KeyError("unbekannter Haken: %s" % name)
        globals()[name] = f


def stand_verbote(stand_ordner):
    """Verbotene Pfade, die im Stand liegen (leer = sauber)."""
    return [v for v in STAND_VERBOTEN if (Path(stand_ordner) / v).exists()]


def neue_id(kandidat, modell):
    roh = "%s|%s|%d" % (kandidat, modell, time.time_ns())
    return "z" + hashlib.sha1(roh.encode("utf-8")).hexdigest()[:8]  # noqa: S324 - Lauf-Kurzkennung, kein Sicherheitsmerkmal


def kurz_begruendung(antwort):
    """NO-GO-Kurzform: Antwort ohne Verdikt-Zeilen, Leerraum verdichtet."""
    zeilen = [z for z in (antwort or "").splitlines()
              if not re.match(r"^\W*(VERDIKT|VERDICT)\b", z.strip(), re.I)]
    return re.sub(r"\s+", " ", " ".join(zeilen)).strip()[:KURZ_ZEICHEN]


def fassung_kennung(k):
    """Fassungs-Kennung eines Kandidaten: Hash aus Fall-Text und Stand-Manifest. Eine
    Stand-Reparatur oder Text-Aenderung ergibt eine neue Fassung; Urteile der alten
    gelten nicht fuer die neue (Audit-Runde 6)."""
    text = Path(k["fall_datei"]).read_text(encoding="utf-8")
    return _sha(_sha(text) + "|" + k["stand_manifest_sha256"])


def fassung_von(z):
    return z.get("fassung") or ALTE_FASSUNG


def baue_satz(k, stufe, modell, familie, prompt_sha, rollen_sha, antwort, verdikt,
              status, grund, dauer, extra=None):
    satz = {"typ": "lauf", "zeile": neue_id(k["traeger"], modell), "zeit": _jetzt(),
            "kandidat": k["traeger"], "fall": k["fall"], "fall_art": k["pruef_art"],
            "stufe": stufe, "modell": modell, "familie": familie,
            "prompt_sha256": prompt_sha, "rolle_sha256": rollen_sha,
            "fassung": fassung_kennung(k),
            "verdikt": verdikt, "status": status, "grund": grund,
            "no_go_kurz": kurz_begruendung(antwort) if verdikt == "NO-GO" else None,
            # R6: offene Fehlerwort-Hinweise eines gueltigen GO (Regel-Kennung 1)
            "hinweis_regel": P.HINWEIS_REGEL,
            "hinweis_offen": (P.hinweis_offene_zeilen(antwort)
                              if verdikt == "GO" and status == "ok" else []),
            # 5.4: das Modell, das den Träger freigibt, steht an der Zeile.
            "bestaetigt_von": modell if verdikt == "GO" and status == "ok" else None,
            "dauer_s": None if dauer is None else round(dauer, 1),
            "antwort": antwort or ""}
    if dauer is None:
        satz["dauer_vermerk"] = "nicht gemessen"
    satz.update(extra or {})
    return satz


def schon_geprueft(zeilen, k, modell, prompt_sha):
    """True, wenn die jüngste Zeile dieses Paars ein gültiges Verdikt zum selben Prompt
    UND zur selben Fassung (Text + Stand-Manifest) trägt. Zeilen ohne Kennung (alte
    Belege) behalten die bisherige Identität (nur Prompt)."""
    jung = [z for z in zeilen if z.get("typ") == "lauf" and z["kandidat"] == k["traeger"]
            and z["modell"] == modell]
    return (bool(jung) and jung[-1]["status"] == "ok" and jung[-1]["prompt_sha256"] == prompt_sha
            and jung[-1].get("fassung") in (None, fassung_kennung(k)))


def markierungen(zeilen):
    return {z["zeile"]: z for z in zeilen if z.get("typ") == "markierung"}


def hinweis_entscheide(zeilen):
    return [z for z in zeilen if z.get("typ") == "hinweis_entscheid"]


def juengste(zeilen):
    """Je (Kandidat, Modell, Stufe) die jüngste Lauf-Zeile."""
    aus = {}
    for z in zeilen:
        if z.get("typ") == "lauf":
            aus[(z["kandidat"], z["modell"], z["stufe"])] = z
    return aus


def kandidat_status(zeilen, kandidat):
    """verworfen | ungeprueft | hinweis_offen | offen | stufe_a_bestanden | freigegeben
    (+ Gründe)."""
    # Fassung (Audit-Runde 6): Urteile gelten nur fuer ihre Fassung; massgeblich ist die
    # Fassung der juengsten Lauf-Zeile des Kandidaten. Innerhalb einer Fassung zaehlen
    # alle Zeilen (R1/R6), nur ein ausdrueckliches kein_mangel/markiere hebt auf.
    eigene = [z for z in zeilen if z.get("typ") == "lauf" and z["kandidat"] == kandidat]
    if eigene:
        aktuell = fassung_von(eigene[-1])
        zeilen = [z for z in zeilen
                  if not (z.get("typ") == "lauf" and z["kandidat"] == kandidat)
                  or fassung_von(z) == aktuell]
    mark = markierungen(zeilen)
    mine = [z for key, z in juengste(zeilen).items() if key[0] == kandidat]
    if not mine:
        return "offen", []
    # R1: ein gültiges NO-GO bleibt bestehen, auch wenn später eine GO-Zeile
    # desselben Modells folgt; nur `markiere` (M19) nimmt es aus. Daher ALLE Zeilen.
    nogo = [z for z in zeilen if z.get("typ") == "lauf" and z["kandidat"] == kandidat
            and z["verdikt"] == "NO-GO" and z["status"] == "ok" and z["zeile"] not in mark]
    if nogo:
        return "verworfen", [z["zeile"] for z in nogo]
    # R6 wie R1: ALLE Lauf-Zeilen des Kandidaten, nicht nur die juengsten; ein offener
    # Hinweis oder gebuchter Mangel verschwindet nur durch einen Entscheid, nie durch
    # einen spaeteren GO-Lauf.
    alle = [z for z in zeilen if z.get("typ") == "lauf" and z["kandidat"] == kandidat]
    h_stand, h_ids = P.hinweis_stand(alle, hinweis_entscheide(zeilen))
    if h_stand == "mangel":            # R6: gebuchter Mangel verwirft wie ein NO-GO
        return "verworfen", h_ids
    unklar = [z for z in mine if z["status"] != "ok"]
    if unklar:
        return "ungeprueft", [z["zeile"] for z in unklar]
    if h_stand == "hinweis_offen":     # R6: offener Hinweis blockiert die Freigabe
        return "hinweis_offen", h_ids
    b = [z for z in mine if z["stufe"] == "B"]
    a = [z for z in mine if z["stufe"] == "A"]
    if b and a and any(z["familie"] != FAMILIE_STUFE_B for z in a):
        return "freigegeben", []
    return ("stufe_a_bestanden" if a else "offen"), []


def _pfad_ohne_anmerkung(zeile):
    """Pfad einer Gelesen-Zeile ohne angehängte Anmerkung (` (`, ` — `, ` - `) und ohne Backticks."""
    t = zeile.replace("`", "").strip()
    return re.split(r" \(| — | - ", t, maxsplit=1)[0].strip()


def zugriff_pruefung(antwort, stand_ordner):
    """(ergebnis, gelesen, aussen): ergebnis ok | zugriff_aussen | nicht_pruefbar."""
    zeilen, gelesen, im_block = (antwort or "").splitlines(), [], False
    for z in zeilen:
        if GELESEN_KOPF.match(z.strip()):
            im_block, gelesen = True, []
            continue
        if im_block and re.match(r"^\s*[-*]\s*\S", z):
            gelesen.append(re.sub(r"^\s*[-*]\s*", "", z).strip().strip("`"))
    if not gelesen:
        return "nicht_pruefbar", [], []
    wurzel, aussen = _norm(Path(stand_ordner).resolve()), []     # `..` wird aufgelöst (normpath)
    for pfad in gelesen:
        bereinigt = _pfad_ohne_anmerkung(pfad)
        if not bereinigt:                                 # kein Pfad erkennbar: außen, nicht ok
            aussen.append(pfad)
            continue
        n = _norm(os.path.normpath(bereinigt))
        # Alles, was nicht unter dem Stand-Pfad liegt, ist außen (Plan §5.1 Punkt 4);
        # damit sind schluessel_*, kennliste_*, laeufe/, ~/.claude usw. mit erfasst.
        if not (n == wurzel or n.startswith(wurzel + "/")):
            aussen.append(pfad)
    return ("zugriff_aussen" if aussen else "ok"), gelesen, aussen


def cmd_stufe_b_buchen(args):
    k = lade_kandidaten(args)[0]
    gueltig = [z for z in lese_zeilen() if z.get("typ") == "lauf" and z["stufe"] == "B"
               and z["kandidat"] == k["traeger"] and z["status"] == "ok"
               and fassung_von(z) == fassung_kennung(k)]
    if gueltig:
        raise SystemExit("Für %s liegt schon eine gültige Stufe-B-Zeile vor (%s, %s) — "
                         "neu buchen nur nach ungültiger oder ungeprüfter Zeile"
                         % (k["fall"], gueltig[-1]["zeile"], gueltig[-1]["verdikt"]))
    rb, rsha, rtext = rollen()
    antwort = Path(args.datei).read_text(encoding="utf-8")
    psha = _sha(baue_prompt(k, "claude", rtext))
    zugriff, gelesen, aussen = zugriff_pruefung(antwort, k["stand_ordner"])
    verdikt, _b = gegencheck.extract_verdict(antwort)
    verbote = stand_verbote(k["stand_ordner"])
    if verbote:
        status, grund = "ungueltig", "stand_verboten: %s" % verbote
    elif zugriff == "zugriff_aussen":
        status, grund = "ungueltig", "zugriff_aussen: %s" % "; ".join(aussen)
    elif zugriff == "nicht_pruefbar":
        status, grund = "ungeprueft", "gelesene_pfade_fehlen"      # R3
    elif verdikt not in ("GO", "NO-GO"):
        status, grund, verdikt = "ungeprueft", "verdikt_unlesbar", None
    else:
        status, grund = "ok", None
    satz = baue_satz(k, "B", MODELL_STUFE_B, FAMILIE_STUFE_B, psha, rsha, antwort, verdikt,
                     status, grund, args.dauer_s,
                     {"cli": "claude-code-nativ", "effort": args.effort or "unbekannt",
                      "zugriff": zugriff, "gelesene_pfade": gelesen,
                      "stand_sauber": not verbote})
    buche(satz)
    print("Stufe B gebucht: %s %s verdikt=%s status=%s zugriff=%s" % (
        satz["zeile"], k["fall"], satz["verdikt"], status, zugriff))
    schreibe_lesefassung()
    return 0 if status == "ok" else 3


def text_diff_nur_gebucht(stoff_alt, reparatur):
    """E2 Prüfung 1, positionsgenau: Jede Ersetzung wird mit ihrer Fundstelle (Index im
    Text vor dem Schritt, Stelle genau einmal) per Schnitt angewendet; danach wird
    jeder Schritt an genau dieser Position rückgängig gemacht. Das Ergebnis der
    Vorwärts-Schnitte muss dem von `wende_reparatur_text` gleichen, die Rückwärts-
    Schnitte müssen den Gen-4-Text byte-gleich ergeben. Funktioniert auch für
    Streichungen (`neu` leer) und Einfügungen (`alt` nur Ankerstelle ist nicht
    erlaubt: `alt` ist nie leer)."""
    schritte, cur = [], stoff_alt
    for i, e in enumerate((reparatur or {}).get("text") or []):
        if cur.count(e["alt"]) != 1:
            return False, "text[%d]: Stelle steht %dx" % (i, cur.count(e["alt"]))
        pos = cur.index(e["alt"])
        nxt = cur[:pos] + e["neu"] + cur[pos + len(e["alt"]):]
        schritte.append((pos, e["alt"], e["neu"], nxt))
        cur = nxt
    if cur != P.wende_reparatur_text(stoff_alt, reparatur):
        return False, "Vorwärts-Schnitte weichen von wende_reparatur_text ab"
    rueck = cur
    for pos, alt, neu, nxt in reversed(schritte):
        if rueck != nxt or rueck[pos:pos + len(neu)] != neu:
            return False, "Schritt an Position %d nicht rückführbar" % pos
        rueck = rueck[:pos] + alt + rueck[pos + len(neu):]
    return (rueck == stoff_alt), ("" if rueck == stoff_alt else "Rückführung weicht ab")


def _inhalt_erwartet(basis, korrekturen, pfad):
    """Gen-4-Inhalt (oder R1-Inhalt) nach Anwendung der gebuchten Stand-Korrekturen;
    Rückgabe (bytes|None, fehler|None). Ohne Korrektur für genau diese Datei wird
    nichts dekodiert (Binärdateien bleiben bytegleich); eine Korrektur auf einer
    nicht UTF-8-lesbaren Datei ist ein lauter Fehler. Jede Stelle genau einmal."""
    if basis is None:
        return None, ("Korrektur auf fehlender Datei: %s" % pfad) if korrekturen else None
    if not korrekturen:
        return basis, None
    try:
        text = basis.decode("utf-8")
    except UnicodeDecodeError:
        return None, "%s: Korrektur gebucht, Datei ist nicht UTF-8-lesbar (Formfehler)" % pfad
    for e in korrekturen:
        if text.count(e["alt"]) != 1:
            return None, "%s: Korrektur-Stelle steht %dx" % (pfad, text.count(e["alt"]))
        text = text.replace(e["alt"], e["neu"], 1)
    return text.encode("utf-8"), None


def _alle(wurzel):
    wurzel = Path(wurzel)
    return {p.relative_to(wurzel).as_posix(): p for p in wurzel.rglob("*") if p.is_file()}


def _gleich(x, y):
    """Byte-Gleichheit zweier optionaler Dateien (None = fehlt)."""
    return (x is None) == (y is None) and (x is None or x.read_bytes() == y.read_bytes())


def stand_diff_exakt(alt_stand, neu_stand, r0_stand, r1_stand, kern):
    """E2 Prüfung 2, inhaltsgenau (Audit-Runden 2 und 3).

    R0 = Stand mit demselben heutigen Code und denselben Eingaben, aber ohne jede
    Reparatur; R1 = nur mit der gebuchten Text-Reparatur (None ohne Text-Reparatur).
    Pflicht A: R0 muss dem Gen-4-Stand byte-gleich sein, sonst Fund 'Bau driftet'.
    Text-bestimmt sind nur Dateien, die sich zwischen R0 und R1 unterscheiden.
    Pflicht B: Für diese muss der 4a-Inhalt gleich R1 nach den gebuchten Stand-
    Korrekturen sein, für alle anderen gleich Gen 4 nach den gebuchten Korrekturen;
    Stand-Zusätze genau gleich ihrem gebuchten Inhalt. Alles byteweise; dekodiert wird
    nur, wo für genau diese Datei eine Korrektur gebucht ist.
    Rückgabe: Liste der Funde (leer = exakt)."""
    a, n, r0 = _alle(alt_stand), _alle(neu_stand), _alle(r0_stand)
    funde = ["Bau driftet: %s ist in R0 (ohne Reparatur) nicht gleich Gen 4" % p
             for p in sorted(set(a) | set(r0)) if not _gleich(a.get(p), r0.get(p))]
    if funde:
        return funde
    r1 = _alle(r1_stand) if r1_stand else {}
    text_bestimmt = {p for p in set(r0) | set(r1) if not _gleich(r0.get(p), r1.get(p))} \
        if r1_stand else set()
    korr = {}
    for e in kern.get("stand") or []:
        korr.setdefault(e["pfad"], []).append(e)
    zus = {e["pfad"]: e["inhalt"].encode("utf-8") for e in kern.get("zusaetze") or []}
    for p in sorted(set(a) | set(n) | set(r1) | set(zus)):
        if p in zus:
            if p in a:
                funde.append("%s: Zusatz überschreibt Gen-4-Datei" % p)
            elif p not in n or n[p].read_bytes() != zus[p]:
                funde.append("%s: Zusatz-Inhalt weicht vom gebuchten ab" % p)
            continue
        quelle = r1.get(p) if p in text_bestimmt else a.get(p)
        erwartet, fehl = _inhalt_erwartet(quelle.read_bytes() if quelle else None,
                                          korr.get(p, []), p)
        if fehl:
            funde.append(fehl)
        elif (erwartet is None) != (p not in n) or (
                erwartet is not None and n[p].read_bytes() != erwartet):
            funde.append("%s: Inhalt weicht von %s + gebuchten Korrekturen ab"
                         % (p, "R1" if p in text_bestimmt else "Gen 4"))
    for p in korr:
        if p not in a and p not in text_bestimmt:
            funde.append("%s: gebuchte Korrektur ohne Gen-4-Datei" % p)
    return funde
