---
name: feedback_standalone_mockups_self_contained
description: "Standalone-HTML-Mockups voll self-contained (kein CDN) bauen + durch echtes Rendern/Logik verifizieren, nicht nur Datei-Vollständigkeit"
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---

Standalone-HTML-Mockups werden voll self-contained gebaut (kein CDN) und durch echtes Rendern bzw. Logik verifiziert, nicht nur per Datei-Vollständigkeit.

**Why:** Standalone-Mockups in `docs/vorhaben/<bereich>/<nr>-<name>/mockups/` werden lokal per Doppelklick geöffnet — eine externe CDN-Abhängigkeit ist ein Single-Point-of-Failure, der offline ALLES tötet; und „Datei vollständig" ≠ „funktioniert". Ein früher Throw killt das ganze Skript inkl. aller Event-Handler.

**How to apply:**
1. Builder-Sub-Briefs für Mockups verlangen **voll self-contained** (alles inline, KEIN CDN) — der robuste Default.
2. Verifizieren heißt **echt im Browser rendern**, nicht Marker zählen. `node --check` (Syntax) + 0 externe Deps sind NÖTIG, aber NICHT HINREICHEND — ein Laufzeit-/Layout-Bug besteht ALLE statischen Checks und macht die Karte trotzdem leer. Wahre Prüfung: im echten Browser laden (Preview-/Chrome-MCP) und bestätigen: die Datei öffnet ohne Netz, alle Inhalte sind sichtbar, die Interaktion läuft wie spezifiziert.
3. Fix-Muster: eine CDN-Abhängigkeit durch eine selbst enthaltene Umsetzung ersetzen (alles inline, keine externen CDN-Abhängigkeiten) → restliche Logik unverändert.
4. Zwei Klick-Gotchas (Chrome, Preview-MCP): **(a)** `svg.setPointerCapture()` im `pointerdown` lenkt in Chrome den folgenden `click` auf die SVG um → Knoten-Klicks lösen NIE aus (kein Auswählen, kein Drill), während Pannen scheinbar noch geht. Fix: NICHT im pointerdown capturen, erst beim echten Drag (in `pointermove`, sobald die Bewegungs-Schwelle überschritten ist). **(b)** `preview_click` (Preview-MCP) meldet „Successfully clicked", dispatcht aber NICHTS, wenn der Preview-Viewport 0 hoch ist — KEIN verlässlicher Interaktions-Test. Stattdessen die echte Event-Kette per eval dispatchen (`pointerdown→pointerup→click` aufs Kind-`rect` mit echten clientX/Y) und `selected`/`liveView()` prüfen. (Beobachtet 2026-06-27 in den Mockup-Runden 2/3, siehe Herkunft; das Verhalten von Chrome und Preview-MCP ist hier nicht neu gemessen.)

Schwester zu [[feedback_subagent_berichte_grep_verifizieren]] (konkrete Behauptung vor Weitergabe prüfen) + [[feedback_keine_pflaster_niemals_still]] (Wurzel-Fix: Dependency raus, nicht try/catch drum).

**Herkunft (ungeprüfte Praxis, 2026-06-27):**
Lektion 2026-06-27: Ein Landkarten-Mockup hing an `svg-pan-zoom` per CDN. Lädt die Lib nicht (offline/blockiert), wirft die eine Init-Zeile `svgPanZoom(...)` einen ReferenceError → das GANZE IIFE bricht ab → weder Zoom NOCH Klicks gingen (alles hing am selben Skript). Mein Check „Datei vollständig" (DOCTYPE/Größe/Marker via grep+wc) hat das nicht gefangen — Hans sah ein totes Mockup. Entfernt 2026-11-29 (Hans' Go, Löschungs-Tor #664): `plan/mockups/landkarte_v1_semantic_zoom.html` — Ziel existiert nicht mehr.
Aus dem Regelteil hierher verschoben (Punkt 2, Belegfall): Beleg 2026-06-27 (Runde 2): das C-Mockup teilte in `setViewBox` durch die Container-Höhe; misst die beim Boot 0 (Layout noch nicht fertig / Grid-Container kollabiert) → `viewBox="-Infinity 0 Infinity …"` → leere, „nicht interaktive" Karte, obwohl die Klick-Handler intakt waren (Hans: „nicht interaktiv").
Aus dem Regelteil hierher verschoben (Punkt 4, alte Beschriftung): „Zwei Klick-Gotchas (2026-06-27 Runde 2/3, C-Mockup):“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Fall): „(V2/V3 dieser Runde hatten das, liefen sofort)“ · Punkt 3 „Fix-Muster hier: … ersetzt“ (jetzt als Anweisung „ersetzen“).
Aus dem Regelteil hierher verschoben (Audit R1 2026-12-01, Fall): „CDN-Engine durch **viewBox-basierte Vanilla-Zoom/Pan-Engine** ersetzen, die dieselbe Mini-API (`getZoom/getSizes/getPan/zoom/pan/zoomBy/reset`) bietet → … 0 Abhängigkeiten“ (so wurde das Landkarten-Mockup repariert).
Aus dem Regelteil hierher verschoben (Audit R2 2026-12-01, Landkarten-Fall, Punkt 2): „im echten Browser laden (Preview-/Chrome-MCP), **echte Viewport-Höhe** sicherstellen (der Preview-Viewport kann `innerHeight=0` haben → `100vh`=0 → alles kollabiert; Höhe dann per `document.querySelector('.app').style.height` simulieren) und bestätigen, dass die SVG **sichtbare Knoten mit Fläche** zeigt + Interaktion über ALLE Zoom-Ebenen läuft. Fix-Muster: Division-durch-0 guarden (Maß ≤0 → viewBox=box) + Re-Fit per `requestAnimationFrame` + `window 'load'`. Grid-Kollaps separat: `.main` braucht `grid-template-rows:minmax(0,1fr)`, sonst kollabiert ein Container mit nur absolut-positionierten Kindern auf Höhe 0.“
