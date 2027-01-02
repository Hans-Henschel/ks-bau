#!/usr/bin/env python3
"""W-INTEGRITY-WEGB-1 E4 - Schrumpf-Pruefung im Pull-Request (ersetzt das Foto in integrity_check.py).

Vertrag wie scripts/ks_gate.py: liest die GESTAGTEN Aenderungen gegen HEAD (der Job `ks-gate` setzt
vorher `git reset --soft <merge-base>`, dann ist der Index = Kopf des PR und HEAD = Abzweig-Basis).
Rot (Exit 1), wenn eine Datei im Umfang schrumpft: alt > SCHRUMPF_MIN_ALT und neu < alt * SCHRUMPF_FAKTOR.
Loeschung = neu 0. Umbenennung (git mv) vergleicht alten gegen neuen Pfad. Binaerdateien werden
uebergangen und genannt. Ausnahme: Zeile `Schrumpf-gewollt: <pfad> · <grund>` in einer Commit-Nachricht
des Bereichs (--bereich BASE..HEAD). Fehler beim Lesen von git -> rot (fail-closed).

CLI: python scripts/schrumpf_pruefung.py --bereich BASE..HEAD [--ohne-index]
Mit --ohne-index werden BASE und HEAD aus dem Bereich direkt verglichen, ohne den Index zu aendern.
"""
import argparse
import fnmatch
import re
import subprocess
import sys
from collections import Counter

import verschiebung_erkennen as ve

# Wert 100 Zeilen: dieselbe Regel wie die fruehere Foto-Pruefung (integrity_check.py check_drift, Commit 23a4b7bf8).
SCHRUMPF_MIN_ALT = 100
# Wert 0,5: dieselbe 50-%-Grenze wie das Loeschungs-Tor des Kerns (frueher auch persona.py CUT_THRESHOLD, entfernt in W-SPERRABRISS-E3B1).
SCHRUMPF_FAKTOR = 0.5

# Umfang (Wahl 1 im Bauplan W-INTEGRITY-WEGB-1): feste Liste, kein Schalter. Ordner-Muster sind einstufig
# (fnmatch-"*" wuerde sonst auch "/" schlucken; im_umfang vergleicht darum die Ordnertiefe).
UMFANG_ENDUNG = (".py",)
UMFANG_EXAKT = ("AGENTS.md",)
UMFANG_MUSTER = ("agents/*.md", ".opencode/agent/*.md", "regeln/*.md", "regeln/*/*.md")

AUSNAHME_RE = re.compile(r"^\s*Schrumpf-gewollt:\s*(?P<pfad>.+?)\s*·\s*(?P<grund>\S.*?)\s*$")


class GitFehler(Exception):
    pass


def _git(*args):
    r = subprocess.run(["git", *args], capture_output=True)
    if r.returncode != 0:
        raise GitFehler(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def im_umfang(pfad):
    if pfad.endswith(UMFANG_ENDUNG) or pfad in UMFANG_EXAKT:
        return True
    return any(fnmatch.fnmatchcase(pfad, m) and pfad.count("/") == m.count("/") for m in UMFANG_MUSTER)


def zeilen(blob):
    return len(blob.decode("utf-8", "replace").splitlines())


def lies_aenderungen(vergleich=None):
    """[(alter_pfad|None, neuer_pfad|None, binaer)] aus `git diff --cached --numstat -M -z`."""
    refs = ["--cached"] if vergleich is None else list(vergleich)
    teile = _git("diff", "--numstat", "-M", "-z", *refs).decode("utf-8", "replace").split("\0")
    ergebnis, i = [], 0
    while i < len(teile):
        kopf = teile[i]
        i += 1
        if not kopf:
            continue
        add, loesch, pfad = kopf.split("\t", 2)
        binaer = add == "-" and loesch == "-"
        if pfad == "":                       # Umbenennung: es folgen alter und neuer Pfad
            alt, neu = teile[i], teile[i + 1]
            i += 2
            ergebnis.append((alt, neu, binaer))
        else:
            ergebnis.append((pfad, pfad, binaer))
    return ergebnis


def hat_kopf(pfad):
    r = subprocess.run(["git", "cat-file", "-e", f"HEAD:{pfad}"], capture_output=True)
    return r.returncode == 0


def hat_index(pfad):
    r = subprocess.run(["git", "cat-file", "-e", f":{pfad}"], capture_output=True)
    return r.returncode == 0


def lies_ausnahmen(bereich):
    text = _git("log", "--format=%B", bereich).decode("utf-8", "replace")
    ausnahmen = {}
    for zeile in text.splitlines():
        m = AUSNAHME_RE.match(zeile)
        if m:
            ausnahmen[m.group("pfad")] = m.group("grund")
    return ausnahmen


class _Weggezogen:
    """Ticket #4260 (E25.6): Zeilen, die beim Aufteilen nur in eine andere Datei gezogen sind (lazy gelesen).

    Je echtem Umzug (Funktion unveraendert, Ursprung fehlt im Kopf) in eine ANDERE Datei als die geschrumpfte
    gilt: jede Kopf-Fundstelle deckt ueber den ganzen Lauf (alle Dateien des Bereichs, in fester Pfad-Reihenfolge)
    genau eine Basis-Fundstelle (Multimenge; eine Kopie zaehlt nicht, ueberzaehlige Fundstellen bleiben Schrumpf;
    eine im Kopf schon an anderer Stelle stehende Fundstelle deckt genau eine Loeschung). Angerechnet werden nur die tatsaechlich erhaltenen Zeilen: die Zeilen der
    Basis-Funktion, die als identische Zeile (Text ohne Rand-Leerraum, Multimengen-Abgleich) in der Kopf-Funktion
    stehen, denn der Hash ignoriert Kommentare und Leerzeilen; geloeschte oder ersetzte Kommentare zaehlen als
    Schrumpf. Nicht angerechnet wird Nicht-Funktions-Inhalt (Konstanten, Kommentare, Imports) einer geteilten Datei."""

    def __init__(self, aenderungen, basis_stand, kopf_stand):
        self.pfade = sorted({p for alt, neu, _b in aenderungen for p in (alt, neu) if p.endswith(".py")})
        self.stand = (basis_stand, kopf_stand)
        self._sicht = None
        self._texte = {}
        self._belegt: set[str] = set()   # ueber den ganzen Lauf: jede Kopf-Fundstelle deckt hoechstens eine Basis-Fundstelle

    def _lade(self):
        if self._sicht is None:
            basis = ve.lies_funktionen(".", self.stand[0], self.pfade)
            kopf = ve.lies_funktionen(".", self.stand[1], self.pfade)
            self._sicht = (basis, kopf, ve.verschoben(basis, kopf).weggezogen)
        return self._sicht

    def _zeilen(self, seite, pfad):
        if (seite, pfad) not in self._texte:
            self._texte[(seite, pfad)] = ve.lies_texte(".", self.stand[seite], [pfad]).get(pfad, "").splitlines()
        return self._texte[(seite, pfad)]

    def gutschrift(self, alt_pfad, neu_pfad):
        if not alt_pfad.endswith(".py"):
            return 0
        basis, kopf, weggezogen = self._lade()
        summe = 0
        belegt = self._belegt
        for ursprung, ziele in sorted(weggezogen.items()):
            if ve.datei_von(ursprung) != alt_pfad:
                continue
            frei = [z for z in ziele if z not in belegt
                    and ve.datei_von(z) not in (neu_pfad, alt_pfad)]
            if not frei:
                continue
            kopf_schluessel = frei[0]
            belegt.add(kopf_schluessel)
            b, k = basis.funktionen[ursprung], kopf.funktionen[kopf_schluessel]
            alt_zeilen = Counter(z.strip() for z in self._zeilen(0, alt_pfad)[b.von - 1:b.bis])
            neu_zeilen = Counter(z.strip() for z in self._zeilen(1, ve.datei_von(kopf_schluessel))[k.von - 1:k.bis])
            summe += sum((alt_zeilen & neu_zeilen).values())
        return summe


def pruefe(bereich, ohne_index=False):
    """Returns (rc, ausgabezeilen)."""
    aus = []
    try:
        vergleich = None
        if ohne_index:
            if bereich.count("..") != 1 or "..." in bereich:
                raise ValueError("--ohne-index braucht BASE..HEAD")
            vergleich = tuple(bereich.split(".."))
            if not all(vergleich):
                raise ValueError("--ohne-index braucht beide Enden BASE..HEAD")
        aenderungen = lies_aenderungen(vergleich)
        ausnahmen = lies_ausnahmen(bereich)
        verstoesse, genutzt = [], []
        weggezogen = _Weggezogen(aenderungen, *((ve.Ref(vergleich[0]), ve.Ref(vergleich[1])) if vergleich
                                               else (ve.Ref("HEAD"), ve.INDEX)))
        for alt_pfad, neu_pfad, binaer in aenderungen:
            if not (im_umfang(alt_pfad) or im_umfang(neu_pfad)):
                continue
            if binaer:
                aus.append(f"uebergangen (Binaerdatei): {neu_pfad}")
                continue
            if vergleich is not None:
                alt_ref = f"{vergleich[0]}:{alt_pfad}"
                neu_ref = f"{vergleich[1]}:{neu_pfad}"
                if subprocess.run(["git", "cat-file", "-e", alt_ref], capture_output=True).returncode != 0:
                    continue
                alt = zeilen(_git("show", alt_ref))
                vorhanden = subprocess.run(["git", "cat-file", "-e", neu_ref], capture_output=True)
                neu = zeilen(_git("show", neu_ref)) if vorhanden.returncode == 0 else 0
            elif hat_kopf(alt_pfad):
                alt = zeilen(_git("show", f"HEAD:{alt_pfad}"))
                neu = zeilen(_git("show", f":{neu_pfad}")) if hat_index(neu_pfad) else 0
            else:
                continue                     # neue Datei: nichts, was schrumpfen koennte
            if alt > SCHRUMPF_MIN_ALT and neu < alt * SCHRUMPF_FAKTOR:
                gut = weggezogen.gutschrift(alt_pfad, neu_pfad)
                if neu + gut >= alt * SCHRUMPF_FAKTOR:
                    aus.append(f"Aufteilung: {alt_pfad} ({alt} -> {neu} Zeilen) "
                               f"({gut} Zeilen als verschoben-unveraendert gerechnet)")
                    continue                # Aufteilung: das Weggezogene steht unveraendert in anderen Dateien
                if neu_pfad in ausnahmen or alt_pfad in ausnahmen:
                    key = neu_pfad if neu_pfad in ausnahmen else alt_pfad
                    genutzt.append((key, ausnahmen[key], alt, neu))
                else:
                    verstoesse.append((alt_pfad, alt, neu))
    except (GitFehler, OSError, ValueError, IndexError, ve.VerschiebungsFehler) as e:
        aus.append(f"ROT (fail-closed): git nicht lesbar: {e}")
        return 1, aus
    for pfad, grund, alt, neu in genutzt:
        aus.append(f"Ausnahme genutzt: {pfad} ({alt} -> {neu} Zeilen) · {grund}")
    for pfad, alt, neu in verstoesse:
        aus.append(f"ROT: {pfad} schrumpft von {alt} auf {neu} Zeilen (Grenze: neu >= {alt * SCHRUMPF_FAKTOR:g}). "
                   f"Gewollt? Dann eine Commit-Nachricht des Pull-Requests mit der Zeile "
                   f"`Schrumpf-gewollt: {pfad} · <Grund>` versehen.")
    if verstoesse:
        return 1, aus
    aus.append(f"Schrumpf-Pruefung gruen ({len(genutzt)} Ausnahme(n) genutzt).")
    return 0, aus


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bereich", required=True, help="BASE..HEAD des Pull-Requests (fuer die Ausnahme-Zeilen)")
    p.add_argument("--ohne-index", action="store_true", help="BASE..HEAD direkt lesen, Index unveraendert lassen")
    args = p.parse_args(argv)
    rc, aus = pruefe(args.bereich, args.ohne_index)
    for z in aus:
        print(z, file=sys.stderr if rc else sys.stdout)
    return rc


if __name__ == "__main__":
    sys.exit(main())
