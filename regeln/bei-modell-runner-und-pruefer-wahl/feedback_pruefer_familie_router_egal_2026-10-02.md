---
name: Prüfer-Familie — Router-Familie ist egal, Selbstprüfung vermeiden
description: "Prüfer nach Prüf-Stufe: mittel/schwer zwei Familien, leicht einer (im Plan-Gegencheck andere Familie als der Autor); Selbstprüfung nur bei `familien=aus` und Mangel, Router-Familie egal."
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

# Prüfer-Familie — Router-Familie ist egal

**Regel:** Zwei freigegebene Prüfer-Modelle aus zwei verschiedenen Familien (bei Prüf-Stufe leicht ein Prüfer, `regel_pruef_stufe`). Die Familie des Routers ist egal; ausgeschlossen ist nur das Modell, das die Arbeit gebaut oder geplant hat (Selbstprüfung). Ausnahme: Im Plan-Gegencheck bei Prüf-Stufe leicht gilt ein Prüfer aus einer anderen Familie als der Autor (Kern `AGENTS.md` §„Plan-Gegencheck statt Solo-Plan“, `regel_pruef_stufe` Tabelle „Tor“). Ausnahme: Halte-Tafel `familien=aus` bei Mangel (`regel_pruef_stufe`).

**Why:** Der Kern (`AGENTS.md` P0 Plan-Gegencheck) verlangt Prüfer nach Prüf-Stufe: bei mittel und schwer zwei aus zwei Hersteller-Familien, im Plan-Gegencheck bei leicht einen aus anderer Familie als der Autor — nicht fremd zum Router. `scripts/gegencheck.py:628` (`assert_pairing_fremd`) prüft Paargröße, Freigabe und verschiedene Familien; die Router-Familie ist keine Ausschlussbedingung.

**How to apply:** Bei `--pruefer-override` Claude-Prüfer zulassen, sofern bei mittel und schwer (ab W3) das Paar zwei verschiedene freigegebene Familien enthält; nur das Modell meiden, das die geprüfte Arbeit gebaut oder geplant hat. Den Relikt-Begriff „nativ-fremd" in Altpapieren nicht als geltende Regel lesen. Die Selbstprüfung ist technisch ausgeschlossen, wenn `--bau-modell` gesetzt ist und der Name in der Modellkarte steht: Dann nimmt das Basismodell (alle Zugänge) aus Prüfer-Wahl, Reserve und Paar-Check (`scripts/gegencheck.py`); bleiben bei mittel und schwer (ab W3) auch mit der Zen-Notfall-Reserve keine zwei Familien, endet der Lauf laut an der Paar-Sperre, außer bei Halte-Tafel `familien=aus`. Ein Name ohne bekannte Familie wird abgelehnt; ein Name ohne Treffer in der Modellkarte wirkt nicht (kein Ausschluss, keine Meldung); ohne Namen gibt es keinen Ausschluss. Der Graph setzt den Namen beim Audit und, wenn er den Plan selbst schrieb (`--plan-auftrag`), beim Plan-Gegencheck (`scripts/graph_prototype_w_graph2.py`); wer von Hand prüft, nennt ihn selbst. Nur das letzte Bau-Modell eines Laufs ist bekannt. Die Familie des Bauers bleibt zugelassen (Audit, mittel und schwer); im Plan-Gegencheck bei Prüf-Stufe leicht gilt ein Prüfer aus einer anderen Familie als der Autor (`regel_pruef_stufe`).

**Herkunft (Entscheidung mit Begründung, 2026-10-02):**
Prüfer-Familie — Router-Familie ist egal (2026-10-02)
Hans 2026-10-02: „Welches Modell der Router nutzt ist scheiß egal. Das blockiert nicht mehr."
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Zweifel B 13, Ausnahme (d)): „bis dahin immer" hinter „ab W3" (zwei Stellen; „ab W3" selbst steht im Kern `AGENTS.md` §„Plan-Gegencheck statt Solo-Plan“ und bleibt).
Abgelöst am 2026-12-02 (W8), Grund: `grep -n "def assert_pairing_fremd" scripts/gegencheck.py` zeigt Zeile 628; alter Wortlaut: „`scripts/gegencheck.py:626` (`assert_pairing_fremd`) prüft Paargröße, Freigabe und verschiedene Familien; die Router-Familie ist keine Ausschlussbedingung.“
Zusatz am 2026-12-02 (W8), Grund: „ausgeschlossen ist nur das Modell“ ließ die Ausnahme der Quelle aus (Kern `AGENTS.md` §„Plan-Gegencheck statt Solo-Plan“: bei leicht ein Prüfer „andere Familie als der Autor“; `regel_pruef_stufe`, Tabelle „Tor“, Zeile Plan-Gegencheck); ein Satz angefügt, kein Satz ersetzt.
