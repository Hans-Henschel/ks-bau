---
name: project_zwei_magnific_konten
description: "Hans hat zwei Magnific-Konten; das Skript `zeit_kosten.py` (Plugin Produktions-Ordnung, nicht in diesem Repo; Beleg: Bauplan W-PO-48) liest nur eines, also sind Zeit und Kosten bei Jobs über beide Konten Untergrenzen."
metadata:
  type: project
lagen:
  - Bei Bild- und Video-Generierung (Modellkarten, Clips)
bindung: P2
maschinell geprüft: ""
---

Hans hat zwei Magnific-Konten. Über `mcporter` (Weg von `zeit_kosten.py`) ist nur eines lesbar.
In Orca sind beide Konten als eigene Anbindungen eingetragen: `magnific-job` (Firmenkonto rysm, früher `magnific`) und `magnific-hans` (privat); Stand 2026-12-01, geprüft per `account_profile`.

**How to apply:** Magnific-Summen und Zeit-Marker je Job gelten als Untergrenze, solange `zeit_kosten.py` nur ein Konto liest (`description` und :12; die zwei Orca-Anbindungen aus :13 sind der Weg der Generierung, nicht der von `zeit_kosten.py`); „Magnific vollständig" in `quellen_stand` heißt nur das von `zeit_kosten.py` gelesene Konto. Bei Generierung wird das Konto über den Anbindungs-Namen gewählt: Job-Arbeit `magnific-job`, Privates `magnific-hans`. Quelle: Bauplan `docs/vorhaben/produktions-ordnung/872-po/BAUPLAN_Produktions_Ordnung_W-PO-48.md`, Abschnitt „Befund S8 RYSM_Amore“.

**Herkunft (ungeprüfte Praxis, 2026-10-30):**
Aus dem Regelteil hierher verschoben:
Hans konnte das Konto am 2026-10-30 nicht anbinden.
Hans 2026-10-30: (Datum der Hans-Aussage, dass er zwei Magnific-Konten hat; stand als Label vor dem Sachverhalt.)
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Fall): „RYSM_Amore lief über beide.“
Übergabe ticket-867 → #1729, 2026-12-01: Anbindungen benannt (Kommentar 7313949880).
Abgelöst am 2026-12-02 (W8), Grund: der Satz setzte „angebunden“ gegen Zeile :13 (beide Konten sind in Orca angebunden); gemeint ist, welches Konto `zeit_kosten.py` liest (`description`, :12); alter Wortlaut: „solange das zweite Konto nicht angebunden ist; „Magnific vollständig" in `quellen_stand` heißt nur das angebundene Konto.“
