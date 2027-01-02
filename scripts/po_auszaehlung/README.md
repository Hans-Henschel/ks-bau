# po_auszaehlung — Auszähl-Skripte der Messgrößen (I-PO, Probe P7)

**Zweck:** Sicherung der Skripte, mit denen die Ausgangswerte der Ziel-Karte der Initiative I-PO (Produktions-Ordnung, Renovierung) ausgezählt wurden — Anteil der Korrektur-Nachrichten je Job und Bild-/Notion-Last im Hauptchat. Damit ist der Messweg nachlesbar.

**Herkunft:** unverändert kopiert aus `C:/Users/<Name>/AppData/Local/Temp/po_analyse_c1`, `po_analyse_c2`, `po_analyse_d`, `po_analyse_f` (Analysen C1, C2, D, F). Nur die `.py`; Auszüge mit Chat-Text (`*.txt`) und Zwischenspeicher (`*.pkl`) sind bewusst nicht gesichert.

**Stand:** 2026-10-08 · Welle `W-PO-33-PROBEN-1` · 46 Dateien.

**Hinweis: Wegwerf-Skripte, ungeprüft, nicht Teil des Bau-Systems.** Benutzer-Wurzeln werden seit W-KSBAU-3.3 aus `Path.home()` abgeleitet (gleiche Unterordner `.claude/projects` und `AppData/Local/Temp`); Job-Liste und Analyse-Unterordner stehen weiter fest im Code; die Skripte schreiben ihre Ausgaben neben sich selbst. Hier nicht ausgeführt, nur auf Syntax geprüft. Nicht „mitverbessern".

| Ordner | Dateien | Was |
|---|---|---|
| `po_analyse_c1/` | 9 | Analyse C1: Auszug und Zählung der Hans-Nachrichten in den Job-Chats BKW, BMUKN und Test; `ex3.py` ist die maßgebliche Fassung und zählt eingeworfene Nachrichten mit (`patch.py`, `patch3.py` erzeugen `ex2.py`/`ex3.py` aus dem Vorgänger). |
| `po_analyse_c2/` | 8 | Analyse C2: dieselbe Zählung für RSYM_DHL und RSYM_IU3; maßgeblich `extract.py` und `metrics.py` — sie zählen eingeworfene Nachrichten nicht mit (Befund Probe P7); dazu Fehler-Kategorien und Such-Helfer. |
| `po_analyse_d/` | 8 | Analyse D: Kontextlast je Sitzung aus den Claude-Code-Protokollen (`measure.py` misst, `analyse*.py` werten aus). |
| `po_analyse_f/` | 21 | Analyse F: Bild-Last (`img1.py`–`img10.py`) und Notion-Last (`not1.py`–`not6.py`) im Hauptchat und in Hilfs-Agenten; `extract.py` erweitert `measure.py` aus D. |

Plan-Bezug: Konzept `KONZEPT_Produktions_Ordnung_Renovierung` (#872) (Ziel-Karte, Feld „Woran gemessen"; Proben-Liste P7) · Bericht `plan/_runtime/W-PO-33-PROBEN-1_schub2_sub_bericht.md`.
