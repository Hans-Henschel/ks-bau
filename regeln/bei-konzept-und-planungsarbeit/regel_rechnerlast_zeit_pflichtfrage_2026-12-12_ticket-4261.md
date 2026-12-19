---
name: Rechnerlast und Zeit — Pflichtfrage bei jedem Bau
description: "[P1] Jeder Bau-Weg und jede Bau-Etappe beantwortet die Frage nach Rechnerlast und Zeit mit Wert, Quelle und Konsequenz; Kontra und Plan-Gegencheck fragen zweiseitig; der Bau-Auftrag trägt die Pflichtzeile."
metadata:
  type: regel
lagen:
  - Bei Konzept- und Planungsarbeit
  - Bevor ein Bau-Plan an Hans geht
bindung: P1
maschinell geprüft: ""
---

**Rechnerlast und Zeit sind eine Pflichtfrage jedes Baus.** Vor jedem Bau fragt die Sitzung, was der vorgesehene Weg im Bau, im Test und im Betrieb an Rechnerlast und Zeit kostet und ob ein leichterer Weg dasselbe Ziel erreicht. Ressourcen sind begrenzt (Hans 2026-12-12); schweres Zeug wird nicht gebaut, wenn Leichteres genügt.

**Wo gefragt wird:** (1) Kontra, `PFLICHTFRAGE_RECHNERLAST_ZEIT` in `scripts/kontra.py`. (2) Plan-Gegencheck, Frage 4 in `scripts/gegencheck.py`. (3) Der Bau-Auftrag trägt je Etappe die Zeile `Rechnerlast/Zeit: <Wert + Quelle + Konsequenz> | entfällt, weil <Grund>`; `brief_preflight.py self-check` (Punkt 22, BLOCK) und der Graph-Vorflug in `graph_starter.py starte()` verlangen sie. Der Plan führt die Zeile je Bau-Etappe.

**Leicht und zweiseitig:** Kein Grenzwert, kein Laufzeit-Tor (`regel_schwere_tests_quarantaene` (e)), keine neue Messung je Bau; Werte stammen aus Vorhandenem (Messakte, Lauf-Log, Plan), fehlt einer, steht „ungemessen, Messweg: …“ oder „Messweg fehlt“. Ein Einwand „zu schwer“ zählt nur mit konkret benanntem leichteren Weg und gleich erreichtem Ziel; ein Weg, der Last spart und das Ziel verfehlt, ist keiner („Weniger ist kein Ziel“). Geprüft wird die Präsenz der Zeile, nie ihre Güte; die Güte prüfen Kontra und Plan-Gegencheck.

**Abgrenzung zu „Aufwand“:** „Aufwand rechtfertigt keinen Ausschluss“ gilt für den Ausschluss von Fremdlösungs-Kandidaten (`regel_fremdloesung_vor_eigenbau`, Frage 2/3 des Plan-Gegenchecks) und bleibt unverändert; dort zählt „zu schwer“ ohne Messweg und Hans' Wort nicht. Die Rechnerlast/Zeit-Frage betrifft das Gewicht des eigenen Baus und die Zahl der Läufe, also die Wahl zwischen Bauwegen (Frage 4). Sie ist kein Ausschlussweg und keine neue Fakt-Art.

**Die Etappen dieser Regel selbst folgen ihr:** keine Mechanik, die selbst schwere Läufe verlangt.

**Herkunft (Entscheidung mit Begründung, 2026-12-12):** Hans' Wort im Ticket #4261: „Es kann nicht sein, dass immer wieder schweres Zeug gebaut wird, obwohl klar ist, dass es sehr begrenzte Ressourcen gibt.“ Bestandsaufnahme: Memo GL-37.
