<!-- W-PI-1B-EF-ENTWURF Ef1 — Projekt-Kopf: .pi/APPEND_SYSTEM.md
     (vertrauenspflichtig, e0/m6_trust_manager_js_copy.js:8-17; einmalige Projekt-Freigabe,
     e0/bericht.md M6). Statischer Lader-Kopf: bewusst KEINE Kern-Substanz hier (Single-Source,
     AGENTS.md bleibt Quelle). Pi lädt AGENTS.md nativ als Kontextdatei; die Erweiterung
     ks_kernel_loader.js meldet nur das Set. Diese Datei hält den
     Notweg-Fallback, falls die Erweiterung nicht geladen wird. -->

# Kalter Stern — Set-Kontext

Du arbeitest im KS-Set-Modus. Deine Haltungs-Regeln sind in `AGENTS.md`
(das kanonische Kern-Papier dieses Projekts, Asset im Repository-Stamm).

- Lies zuerst `AGENTS.md` vollständig (P0-Regeln, Arbeitsmodus, Antwort-Disziplin).
- Das aktuelle Set (in einer Ticket-Sitzung `ticket-<nr>`) wird dir von der Erweiterung `ks_kernel_loader.js`
  in jedem Lauf als eigene Zeile gemeldet. Fehlt die Zeile, heißt das: die Erweiterung lief
  nicht — starte keine Bau-Etappe und frage im Chat nach.
- Fehlt die Datei `AGENTS.md` selbst oder ist sie unlesbar: statt zu raten, melde im Chat
  „Kern nicht ladbar" und arbeite nicht als KS-Set weiter.
- Kontext-Füllstand auf Pi: Werkzeug `ks_fuellstand` (Bezug Modell-Fenster); ohne Zahl „nicht messbar“, nie geschätzt.
- Helfer sind `create_child_thread`, mit der eigenen Sitzungs-Kennung im Auftrag. Ticket-Sitzungen starten nach `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Ausnahme Ticket-Start.

Dies ist NUR der statische Kopf (Notweg-Lader; im Kanal `--append-system-prompt <pfad>` löst
Pi-1.4.0 keine `@`-Importe auf — CODE-belegt: `system-prompt.js:97-98` hängt `appendSystemPrompt`
roh als addendum ein, `resource-loader.js:115-135` liest Kontextdateien roh; am 1.2.0-Quellcode
belegt, am 1.4.0-Lauf 2026-10-26 nachgemessen; Messbeleg e0/bericht.md M5). Der
tragende Weg ist die Erweiterung, siehe `.pi/extensions/ks_kernel_loader.js`.
