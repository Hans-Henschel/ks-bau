#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Plan-Pruefwert — der Inhalts-Fingerabdruck der Plan-Dokumente an EINER Stelle
(SYS-SCHLANK-01 W-ABBAU-3 E1; Bauplan
archivierter Bauplan SYS-SCHLANK-01_W-ABBAU-3).

Die Rechnung wohnte bisher im Sperrtafel-Modul. Sie zieht hierher, damit der
Graph sie ohne das Alt-Modul ruft; das Sperrtafel-Modul holte die Namen per
Rueck-Import von hier (Schnitt-Regel 1), Aufrufer dort bleiben unveraendert.

ZIRKEL-FREI: haengt nur an stdlib. Kein Konsument wird von hier importiert.
"""
from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re

#: V4: nur diese Zeilenende-Varianten werden normalisiert. BOM, Tabs und
#: Leerzeichen am Zeilenende bleiben BEWUSST unangetastet — jede andere
#: Inhaltsaenderung als das Zeilenende gilt als neue Fassung.
_ZEILENENDE_RE = re.compile(r"\r\n|\r")

#: Absolut = Laufwerksbuchstabe oder fuehrender Slash. Geprueft wird IMMER die
#: `/`-normierte Fassung, deshalb faengt der Slash-Zweig auch UNC (`\\srv\x`).
_ABSOLUT_RE = re.compile(r"^(?:[A-Za-z]:|/)")


def _canon_fs(pfad: str) -> str:
    """Dateisystem-Pfad kanonisieren (realpath + normcase) — loest Windows-
    Junctions/Symlinks/8.3-Kurznamen auf, sofern das Ziel existiert."""
    try:
        return os.path.normcase(os.path.realpath(str(pfad))).replace("\\", "/")
    except OSError:
        return os.path.normcase(str(pfad)).replace("\\", "/")


def _plan_doc_kanonisch(worktree_root: str, roh_pfad) -> tuple:
    """V4-Pfad-Kanonisierung, fail-closed. Liefert (schluessel, vollpfad, grund).

    `schluessel` ist repo-relativ, `/`-normiert, `.`/`..` aufgeloest und
    CASE-NORMALISIERT (`casefold()`) — sonst widerspraeche sich der Vertrag:
    zwei Schreibweisen desselben Pfads muessen denselben Fingerabdruck ergeben.
    Die Original-Schreibweise geht NICHT in den Hash ein (nur Anzeige).

    Blockt: leer, absolut, Root-Ausbruch (`..` aus dem Worktree heraus) und
    Symlink/Junction, deren Ziel ausserhalb des Set-Worktrees liegt."""
    if not isinstance(roh_pfad, str) or not roh_pfad.strip():
        return None, None, "leerer/ungueltiger Plan-Doc-Pfad %r" % (roh_pfad,)
    p = re.sub(r"/+", "/", roh_pfad.replace("\\", "/").strip())
    if _ABSOLUT_RE.match(roh_pfad.replace("\\", "/").strip()):
        return None, None, ("absoluter Plan-Doc-Pfad %r — nur repo-relative Pfade "
                            "sind fingerabdruck-faehig" % (roh_pfad,))
    norm = posixpath.normpath(p).strip("/")
    if not norm or norm == "." or norm == ".." or norm.startswith("../"):
        return None, None, ("Plan-Doc-Pfad %r zeigt aus dem Worktree heraus "
                            "(Root-Ausbruch)" % (roh_pfad,))
    if not worktree_root:
        return None, None, ("kein Worktree-Root uebergeben — ohne Wurzel ist kein "
                            "Plan-Fingerabdruck berechenbar (fail-closed)")
    voll = os.path.join(str(worktree_root), norm.replace("/", os.sep))
    wurzel_real = _canon_fs(worktree_root)
    ziel_real = _canon_fs(voll)
    if not (ziel_real == wurzel_real or ziel_real.startswith(wurzel_real.rstrip("/") + "/")):
        return None, None, ("Plan-Doc %r zeigt (nach Aufloesung von Symlink/Junction) "
                            "auf %s — ausserhalb des Worktrees %s"
                            % (roh_pfad, ziel_real, wurzel_real))
    return norm.casefold(), voll, ""


def plan_fingerprint(worktree_root: str, claimed_plan_docs) -> tuple:
    """V4: Inhalts-Fingerabdruck der Plan-Dokumente. Liefert (fp, grund, anzeige).

    `fp` ist None, wenn IRGENDETWAS nicht stimmt (fail-closed): leere Liste,
    Duplikat nach Normalisierung, fehlende Datei, Verzeichnis statt Datei,
    Lesefehler, Dekodier-Fehler, Root-Ausbruch, Junction aus dem Worktree.

    Inhalt wird UTF-8-strict dekodiert und die Zeilenenden normalisiert
    (`\\r\\n`/`\\r` -> `\\n`) — das Repo traegt CRLF im Arbeitsbaum und LF im
    Index; ohne Normierung entwertete ein reines Speichern im Editor eine
    gueltige Freigabe (Fehlalarm), obwohl sich inhaltlich nichts geaendert hat.

    Aggregation KANONISCH und kollisionsfrei: nicht `pfad + ":" + hash`
    verketten (ein `:` im Pfad waere mehrdeutig), sondern JSON ueber die nach
    Schluessel sortierte Paar-Liste `[[schluessel, hash], ...]`. Damit ist das
    Ergebnis reihenfolge-unabhaengig; eine UMBENENNUNG aendert den Fingerabdruck
    (gewollt: ein anderer Plan-Pfad ist eine andere Fassung)."""
    docs = list(claimed_plan_docs or [])
    if not docs:
        return None, ("keine claimed_plan_docs — ohne Plan-Dokument gibt es keine "
                      "Plan-Fassung, die eine Freigabe binden koennte (fail-closed)"), []
    paare = []
    anzeige = []
    gesehen = {}
    for roh in docs:
        schluessel, voll, grund = _plan_doc_kanonisch(worktree_root, roh)
        if schluessel is None:
            return None, grund, []
        if schluessel in gesehen:
            return None, ("Plan-Doc %r doppelt beansprucht (normalisiert %r, zuerst "
                          "als %r) — mehrdeutige Plan-Fassung, fail-closed"
                          % (roh, schluessel, gesehen[schluessel])), []
        gesehen[schluessel] = roh
        if os.path.isdir(voll):
            return None, "Plan-Doc %r ist ein Verzeichnis, keine Datei" % (roh,), []
        if not os.path.isfile(voll):
            return None, "Plan-Doc %r nicht gefunden (%s)" % (roh, voll), []
        try:
            with open(voll, "rb") as fh:
                rohbytes = fh.read()
        except OSError as exc:
            return None, "Plan-Doc %r nicht lesbar: %s" % (roh, exc), []
        try:
            text = rohbytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            return None, "Plan-Doc %r ist nicht UTF-8 (strict): %s" % (roh, exc), []
        text = _ZEILENENDE_RE.sub("\n", text)
        paare.append([schluessel, hashlib.sha256(text.encode("utf-8")).hexdigest()])
        anzeige.append(roh)
    paare.sort(key=lambda pz: pz[0])
    roh_agg = json.dumps(paare, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(roh_agg.encode("utf-8")).hexdigest(), "", anzeige
