# -*- coding: utf-8 -*-
"""#5577 Testuhr fuer die Lebenszeichen-Tests: ersetzt nur Uhr und Takt.

Warum: `_mit_lebenszeichen()` in `scripts/quarantaene_eintrag.py` misst die
Lebenszeichen ab dem Prozessstart. Die Tests setzen eine kleine Grenze; mit der
echten Uhr waeren sie immer rot, weil jeder innere pytest-Start laenger als die
Grenze dauert und der Abbruch dann den Start trifft, nicht die Ausgabe oder die
Stille des Testkoerpers.

#5577: Vor `begonnen()` steht die Uhr, auch bei Startausgabe. Danach bewegt
nur echte Ausgabe die Uhr (0,4 * G je Stueck), bei `stille=True` stattdessen
nur der Takt-Sleep der Ueberwachung. Lesefaeden halten ihren Zug bis nach der
Zeitstempel-Zuweisung. Nur eine Messung der Ueberwachung darf das Kind freigeben.
`sleep` schlaeft dabei echt. Prozessstart, Lesefaeden, Abbruch und Auswertung
laufen unveraendert echt; ersetzt werden nur Uhr und Takt des Moduls.
"""
from __future__ import annotations

import threading
import time as _echte_zeit
from pathlib import Path


class _NurZeit:
    """Genau die zwei Zeit-Aufrufe, die `_mit_lebenszeichen` aus `time` nutzt."""

    __slots__ = ("monotonic", "sleep")

    def __init__(self, monotonic, sleep):
        self.monotonic = monotonic
        self.sleep = sleep


class LebenszeichenUhr:
    """#5577 Stehende Testuhr fuer `quarantaene_eintrag._mit_lebenszeichen()`.

    Grenze G = 0.1 s: Mit der echten Uhr waere der Test immer rot, weil jeder
    Prozessstart laenger als 0.1 s dauert und der Abbruch schon den Start traefe.
    """

    GRENZE = 0.1
    SCHRITT = 0.4 * GRENZE
    FREIGABE_AB = 3 * GRENZE

    def __init__(self, modul, monkeypatch, *, freigabe, begonnen=lambda: True, stille=False):
        self.modul = modul
        self.grenze = self.GRENZE
        self.freigabe = Path(freigabe)
        self.begonnen = begonnen
        self.stille = stille
        self._ueberwachung = threading.get_ident()
        self._zug = threading.Lock()
        self._faden = threading.local()
        self._sperre = threading.Lock()
        self._wert = 0.0
        self._leser_bezug = 0.0
        self._freigegeben = False
        self._original_stueck_lesen = modul._stueck_lesen
        monkeypatch.setattr(modul, "time", _NurZeit(self.monotonic, self.sleep))
        monkeypatch.setattr(modul, "_stueck_lesen", self._stueck_lesen)
        monkeypatch.setattr(modul, "MAIN_LAUF_LEBENSZEICHEN_SECONDS", self.grenze)

    @property
    def stand(self):
        """Aktueller Stand der Testuhr in Sekunden."""
        with self._sperre:
            return self._wert

    def _vorruecken(self, betrag):
        with self._sperre:
            self._wert += betrag

    def monotonic(self):
        with self._sperre:
            wert = self._wert
            if threading.get_ident() == self._ueberwachung:
                # #5577: Nur die echte Ueberwachung bestaetigt die Messung > 3 G;
                # im stillen Fall zaehlt die Zeit seit dem letzten Leser-Stempel.
                bezug = self._leser_bezug if self.stille else 0.0
                if not self._freigegeben and wert - bezug > self.FREIGABE_AB:
                    self.freigabe.touch()
                    self._freigegeben = True
            else:
                self._leser_bezug = wert
            return wert

    def sleep(self, sekunden):
        if self.stille and self.begonnen():
            self._vorruecken(self.SCHRITT)
        _echte_zeit.sleep(sekunden)

    def _stueck_lesen(self, strom):
        # #5577: Den vorigen Zug erst hier freigeben: `letzte["t"]` wurde
        # inzwischen zugewiesen. Nie das blockierende Lesen unter dem Zug halten.
        if getattr(self._faden, "im_zug", False):
            self._faden.im_zug = False
            self._zug.release()
        stueck = self._original_stueck_lesen(strom)
        if stueck:
            self._zug.acquire()
            self._faden.im_zug = True
            if not self.stille and self.begonnen():
                self._vorruecken(self.SCHRITT)
        return stueck

    def neue_runde(self):
        """Naechster innerer Lauf beginnt bei null und ohne alte Freigabe."""
        with self._sperre:
            self._wert = 0.0
            self._leser_bezug = 0.0
            self._freigegeben = False
            if self.freigabe.exists():
                self.freigabe.unlink()
