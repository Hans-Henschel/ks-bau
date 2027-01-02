> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T17: Arbeiten mit KI-Helfern

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Grenzen von Agenten, kurze Schleifen, Prüfbarkeit.

**Suchbegriffe (2026-12-26):** `Unreal Engine documentation Unreal Assistant panel external AI agents MCP experimental requirements` | `Unity AI assistant MCP server official documentation requirements 2026` | `Godot MCP server github 2026` | `GameDevBench benchmark LLM agents game development arXiv` | `METR AI developer productivity study 2026 update experienced developers slower` | `study AI generated code security vulnerabilities 2025 2026 report; code quality duplication study AI assistants` | `long context degradation context rot study LLM; multi-turn conversation performance drop arXiv` | `AGENTS.md study effectiveness repository context files coding agents arXiv evaluating` | `package hallucination slopsquatting study LLM code generation USENIX` | `OWASP prompt injection coding agents 2026 Agentic top 10` | `agent visual verification game screenshots benchmark vision language models detect video game glitches arXiv` | `coding agents reward hacking tests study modify tests to pass METR ImpossibleBench` | `all:"game development" AND all:agent AND all:benchmark`

Was KI-Agenten beim Spielebau gut und schlecht können. Die Einträge nennen ihre Quellen und deren Belegstärke.

## Grenzen von Agenten

```spielwissen
kennung: SW-T17-01
art: erkenntnis
was: KI-Agenten funktionieren bei kleinen, genau beschriebenen Features in kurzen Schleifen, die der Mensch sofort testet; bei großen Projekten verlieren sie den Überblick und erfinden veraltete Engine-Befehle.
wofuer: Zuschnitt von Bau-Aufträgen an Helfer.
quelle: https://forum.godotengine.org/t/post-mortem-of-my-failed-attempt-to-vibe-code-a-metroidvania-game/137567 | https://dev.to/furic/building-unmask-the-city-a-solo-game-jam-journey-with-ai-pair-programming-44b4 | https://dev.to/ziva/7-godot-4-api-calls-your-ai-assistant-still-gets-wrong-3ep6
abruf: 2026-12-29
beleg: mittel
fallstricke: Alle Erfolgsberichte betreffen kleine oder kurze Projekte; veraltete Befehle scheitern teils erst zur Laufzeit.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T17-03
art: erkenntnis
was: In GameDevBench (333 Aufgaben aus Spiele-Tutorials, Engine Godot) löst die beste Kombination aus Agent und Methode 53,8 % der Aufgaben; die Erfolgsquote sinkt von 51,4 % bei Spiellogik auf 33,0 % bei 2D-Grafik (Mittel über die geprüften Agenten).
wofuer: Einschätzen, welche Aufgaben ein Agent allein schafft; Grafik- und Animationsarbeit gesondert nachprüfen.
quelle: https://arxiv.org/abs/2602.11103 | https://arxiv.org/html/2602.11103
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdruck (Fassung v2); Ergebnisse gelten für die dort geprüften Modelle, Godot und Tutorial-Aufgaben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-04
art: erkenntnis
was: Zwei Vergleichstests zu größeren Aufgaben: In UnityBench-Mini3D (77 Unity-Aufgaben) fällt der mittlere Anteil bestandener Prüfpunkte (Meilenstein-Tests, Teilpunkte zählen) von 80,9 % bei leichten auf 35,2 % bei schweren Aufgaben; in GameLogicBench (72 Godot-Aufgaben) lösen unter Claude Code alle zwölf Modelle weniger, je weiter der Aufgabenumfang von einzelner Mechanik zu Änderungen über das ganze Projekt wächst.
wofuer: Zuschnitt von Aufträgen: einzelne, abgegrenzte Funktionen statt projektweiter Umbauten.
quelle: https://arxiv.org/abs/2610.35980 | https://arxiv.org/html/2610.35980 | https://arxiv.org/abs/2609.21562 | https://arxiv.org/html/2609.21562
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdrucke; UnityBench gab je Aufgabe einen Versuch von höchstens einer Stunde; GameLogicBench prüft nur Spiellogik für Einzelspieler (Godot 4.4, GDScript), nicht Bild oder Spielgefühl; dort waren die meisten Fehlversuche lauffähig, setzten aber eine Spielregel falsch um.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-05
art: erkenntnis
was: METR misst als „Zeithorizont“ die Länge einer Aufgabe (in Arbeitszeit menschlicher Fachleute), die ein Agent mit 50 % Wahrscheinlichkeit schafft; das ist nicht die Zeit, die ein Agent selbstständig arbeiten kann.
wofuer: Angaben wie „der Agent schafft Zwei-Stunden-Aufgaben“ richtig lesen.
quelle: https://metr.org/time-horizons/ | https://arxiv.org/abs/2503.14499
abruf: 2026-12-26
beleg: stark
fallstricke: Die Aufgaben stammen vor allem aus Software, maschinellem Lernen und IT-Sicherheit, sind abgeschlossen und automatisch prüfbar; die Seite wird nicht mehr gepflegt (letzter Stand 2026-09-08).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-06
art: erkenntnis
was: Eine Zufallsstudie von METR (16 erfahrene Entwickler, 246 Aufgaben an eigenen großen Open-Source-Projekten, Anfang 2025) maß mit KI 19 % längere Bearbeitungszeit, während die Entwickler sich schneller fühlten; METR nennt das Ergebnis heute veraltet.
wofuer: Das eigene Tempo-Gefühl nicht als Messung nehmen.
quelle: https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/ | https://metr.org/blog/2026-02-24-uplift-update/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Folgemessung (ab August 2025) deutet auf eine Beschleunigung (-18 % bei Rückkehrern, -4 % bei Neuen, beide Vertrauensbereiche schließen null ein); METR nennt sie wegen Auswahl-Verzerrung ein unzuverlässiges Signal. Keine Spiele-Entwicklung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-07
art: fallstrick
was: Sprachmodelle schlagen beim Ergänzen von Code veraltete Programmierschnittstellen vor (untersucht an sieben Modellen, 145 Schnittstellen-Paaren aus acht Python-Bibliotheken).
wofuer: Jedes Spiel mit Engine oder Bibliothek, die sich zwischen Versionen ändert: Version im Auftrag nennen und gegen die Doku dieser Version prüfen (eigener Schluss).
quelle: https://arxiv.org/abs/2406.09834
abruf: 2026-12-26
beleg: stark
fallstricke: Studie zu Python-Bibliotheken, nicht zu Spiel-Engines; die Übertragung ist ein eigener Schluss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-08
art: fallstrick
was: Code erzeugende Modelle erfinden Paketnamen: in 576.000 Code-Beispielen von 16 Modellen mindestens 5,2 % bei kommerziellen und 21,7 % bei offenen Modellen (Python und JavaScript); ein Angreifer kann unter einem solchen Namen Schadcode veröffentlichen.
wofuer: Vor jedem neuen npm- oder PyPI-Paket, das ein Agent vorschlägt: Register-Eintrag, Herausgeber und Alter ansehen (eigener Schluss).
quelle: https://arxiv.org/abs/2406.10279 | https://arxiv.org/html/2406.10279v3
abruf: 2026-12-26
beleg: stark
fallstricke: Gemessen an Modellen von 2023/2024; für heutige Modelle sind die Zahlen nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-09
art: fallstrick
was: KI-erzeugter Code enthält oft Sicherheitslücken: Der Anbieter Veracode misst ohne Sicherheits-Hinweis im Auftrag nur bei rund 55 % der Aufgaben sicheren Code, bei Cross-Site-Scripting (Einschleusen von Skript in Webseiten) 15 %.
wofuer: Spiele mit Netz, Konten, Bestenlisten oder Web-Ausgabe: Sicherheitsprüfung als eigenen Schritt einplanen (eigener Schluss).
quelle: https://www.veracode.com/blog/spring-2026-genai-code-security/
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter von Prüfwerkzeugen; Stand Frühjahr 2026; geprüft wurden 80 Aufgaben in Java, JavaScript, C# und Python auf vier Schwachstellen-Arten; für die GPT-5-Reihe mit langem Nachdenken nennt er 70 bis 72 %.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-10
art: fallstrick
was: Eine Untersuchung von KI-erzeugten Änderungsanträgen (Pull Requests) fand mehr doppelten Code als bei Menschen, weil Agenten vorhandene Bausteine oft nicht wiederverwenden; die Prüfer reagierten darauf trotzdem eher neutraler oder positiver als auf Änderungen von Menschen.
wofuer: Längere Spiel-Projekte: beim Durchsehen gezielt nach Doppeltem fragen.
quelle: https://arxiv.org/abs/2601.21276 | https://arxiv.org/html/2601.21276
abruf: 2026-12-26
beleg: stark
fallstricke: Angenommen für die Konferenz MSR 2026; nur Python-Projekte, und den doppelten Code haben die Autoren nur in einem einzigen Projekt (crewAI) gemessen; allgemeine Software, keine Spiele.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-11
art: fallstrick
was: „Prompt Injection“ (eingeschleuste Anweisungen, etwa versteckt in Webseiten oder Dateien) kann das Verhalten eines Modells verändern; laut OWASP ist unklar, ob es eine sichere Abwehr gibt, empfohlen werden kleinste Rechte und menschliche Freigabe bei riskanten Schritten.
wofuer: Agenten, die Webseiten, fremde Pakete, Foren-Texte oder Asset-Beschreibungen lesen.
quelle: https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | https://code.claude.com/docs/en/security
abruf: 2026-12-26
beleg: stark
fallstricke: Auch die Claude-Code-Doku sagt, kein System sei völlig sicher; sie rät unter anderem, Befehle vor der Freigabe zu lesen und für Skripte virtuelle Maschinen zu nutzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-12
art: werkzeug
was: Unreal Assistant Panel mit eigenem Agenten, Voraussetzungen: Plugins Unreal Assistant und Unreal MCP (beide ab Werk an), All Toolsets oder einzelne Toolset-Plugins, laufender MCP-Server (MCP = Schnittstelle, über die ein Agent Werkzeuge aufruft; Start ab Werk mit dem Editor), Adapter oder Kommandozeilen-Programm des Agenten, eigenes Konto beim Anbieter; für npm-Adapter die aktuelle Node.js-LTS.
wofuer: Unreal-Projekte, in denen ein eigener Agent im Editor arbeiten soll (Ergänzung zu SW-T01-04).
version: Unreal Engine 5.9 (Doku-Stand); Unreal MCP ist „Experimental“
versionsdatum: nicht angegeben
lizenz: nicht angegeben
quelle: https://dev.epicgames.com/documentation/unreal-engine/run-external-ai-agents-in-the-unreal-assistant-panel-in-unreal-engine | https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor
abruf: 2026-12-26
beleg: stark
fallstricke: Die npm-Adapter stammen vom Agent-Client-Protocol-Projekt, nicht von Epic; gleichnamige Pakete ohne @agentclientprotocol/ kommen von anderen Herausgebern. Auf macOS den Editor aus dem Terminal starten; unter Windows Installation und Anmeldung mit dem Konto, das den Editor ausführt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-13
art: fallstrick
was: Grenzen von Unreal MCP und dem Assistant Panel: keine Anmeldung am Server (jeder lokale Prozess und jede Seite von erlaubter localhost-Herkunft kann Editor-Werkzeuge aufrufen), Werkzeugaufrufe laufen nacheinander, C++ und Projektdateien ändert der Agent mit eigenen Datei-Werkzeugen statt über den Editor, im Panel kann er den Editor nicht schließen und neu öffnen, Live Coding erkennt neue UFUNCTION-Deklarationen nicht.
wofuer: Vor dem Einsatz an einem Unreal-Projekt; Server nicht über den eigenen Rechner hinaus öffnen.
quelle: https://dev.epicgames.com/documentation/unreal-engine/run-external-ai-agents-in-the-unreal-assistant-panel-in-unreal-engine | https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor
abruf: 2026-12-26
beleg: stark
fallstricke: APIs und Datenformate können sich laut Epic jederzeit ändern; in gepackten Spielen stehen nur Werkzeuge mit der Markierung AIRuntimeCallable zur Verfügung; lokale Modelle hat Epic im Panel nicht getestet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-14
art: werkzeug
was: Der Unity MCP Server im Paket com.unity.ai.assistant ist laut Unity abgekündigt (veraltet, wird ersetzt) durch den MCP-Modus der Unity CLI (Befehl „unity mcp“, mit dem Paket Unity Pipeline); der alte Server verbindet externe Agenten wie Claude Code oder Cursor mit dem laufenden Unity-Editor; Voraussetzung Unity 6 (6000.0) oder neuer, eine neue Verbindung muss man im Editor einmal annehmen; neue Vorhaben mit der Unity CLI beginnen (eigener Schluss).
wofuer: Unity-Projekte, in denen Agenten Szenen, Assets, Skripte und Konsolen-Meldungen bedienen sollen.
version: com.unity.ai.assistant 2.23.0-pre.2 (Vorabversion)
versionsdatum: 2026-12-15
lizenz: nicht angegeben
quelle: https://docs.unity3d.com/Packages/com.unity.ai.assistant@2.23/manual/integration/unity-mcp-get-started.html | https://docs.unity3d.com/Packages/com.unity.ai.assistant@2.11/manual/integration/unity-mcp-get-started.html | https://packages.unity.com/com.unity.ai.assistant | https://unity.com/features/ai | https://unity.com/blog/unity-ai-mcp-how-to-get-started | https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli
abruf: 2026-12-26
beleg: stark
fallstricke: Die Unity CLI ist laut Unity kostenlos, braucht kein Unity-AI-Abo, steuert einen laufenden Editor ab Unity 6.0 LTS, und wer eine Shell nutzen kann, soll statt MCP die direkten Befehle nehmen (schneller, weniger Token); MCP-Pakete Dritter von GitHub betrifft die Abkündigung nicht. Zum Preis: Der Unity-Blog vom 11. Mai 2026 verlangte für den Server im Paket ein Test- oder Bezahl-Abo, die Funktionsseite nennt den MCP-Server über die CLI kostenlos; das sind zwei verschiedene Server (eigener Schluss). Verbindungen aus dem Assistant über das AI Gateway nimmt der alte Server automatisch an.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-15
art: werkzeug
was: Godot MCP (Coding-Solo, Gemeinschaftsprojekt) lässt Agenten den Godot-Editor starten, das Projekt ausführen, die Debug-Ausgabe lesen und Szenen anlegen; braucht Godot, Node.js ab 18 und einen Agenten mit MCP.
wofuer: Godot-Projekte, in denen der Agent seine Änderung selbst starten und Fehlermeldungen lesen soll.
version: 0.1.1 (npm)
versionsdatum: 2026-02-03
lizenz: MIT
quelle: https://github.com/Coding-Solo/godot-mcp | https://raw.githubusercontent.com/Coding-Solo/godot-mcp/main/README.md | https://registry.npmjs.org/@coding-solo/godot-mcp
abruf: 2026-12-26
beleg: stark
fallstricke: Kein GitHub-Release (letzter Push 2026-04-16); es gibt weitere Godot-MCP-Server, die hier nicht geprüft sind.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## kurze Schleifen

```spielwissen
kennung: SW-T17-16
art: arbeitsweg
was: Lange Arbeit in Sitzungen mit je einer Funktion schneiden, nach jeder Änderung in git festhalten und eine Fortschritts-Datei schreiben; in Anthropics Versuchen wollte der Agent sonst zu viel auf einmal oder erklärte das Projekt zu früh für fertig.
wofuer: Spiele, die über mehrere Sitzungen gebaut werden.
quelle: https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Bericht über eigene Modelle an einer Web-App, kein Spiel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-17
art: fallstrick
was: Wird eine Aufgabe über mehrere Gesprächsschritte verteilt statt auf einmal vollständig beschrieben, schnitten die geprüften Modelle deutlich schlechter ab (im Mittel 39 % über sechs Aufgabenarten); nach einem falschen frühen Schritt finden sie oft nicht zurück.
wofuer: Auftrag vollständig vorab schreiben; bei Irrweg neu beginnen statt nachschieben (eigener Schluss).
quelle: https://arxiv.org/abs/2505.06120
abruf: 2026-12-26
beleg: stark
fallstricke: Simulierte Gespräche, Modelle mit Stand Mai 2025, keine Agenten mit Werkzeugen und Tests.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-18
art: erkenntnis
was: Ein Bericht über 18 Modelle zeigt, dass die Leistung mit wachsender Eingabelänge ungleichmäßiger und unzuverlässiger wird („Context Rot“, Verfall im langen Gedächtnisfenster).
wofuer: Lange Sitzungen: nur das Nötige laden, zwischen Themen neu beginnen (eigener Schluss).
quelle: https://research.trychroma.com/context-rot
abruf: 2026-12-26
beleg: mittel
fallstricke: Bericht eines Datenbank-Anbieters (Chroma) vom Juli 2025 mit eigenen Testaufgaben, nicht an Spiel-Code gemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-19
art: arbeitsweg
was: Die Claude-Code-Doku rät, nach zwei erfolglosen Korrekturen derselben Sache die Sitzung zu leeren (/clear) und einen besseren Auftrag mit dem Gelernten zu schreiben.
wofuer: Festgefahrene Fehlersuche, etwa bei Spielgefühl oder Darstellung.
quelle: https://code.claude.com/docs/en/best-practices
abruf: 2026-12-26
beleg: mittel
fallstricke: Empfehlung eines Herstellers für sein Werkzeug, ohne veröffentlichte Messung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-20
art: arbeitsweg
was: Projektdatei für Agenten (etwa AGENTS.md) auf das beschränken, was der Agent braucht und nicht schon in der README steht (etwa eigene Regeln): Eine Studie fand, dass solche Dateien die Erfolgsquote im Allgemeinen nicht heben und die Kosten um im Mittel über 20 % erhöhen, Anweisungen darin werden aber gut befolgt; Übersichten über den Code halfen nicht, die Länge der Datei hatte keinen starken Einfluss.
wofuer: Jedes Spiel-Projekt mit KI-Helfern.
quelle: https://arxiv.org/abs/2602.11988 | https://arxiv.org/html/2602.11988 | https://arxiv.org/abs/2607.27250 | https://arxiv.org/html/2607.27250 | https://agents.md/
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdrucke an allgemeinen Software-Aufgaben in Python; die zweite Studie (17 Aufgaben, Claude Code und Codex) fand ebenfalls keine messbare Wirkung auf die Richtigkeit.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-21
art: fallstrick
was: Das Zurückspulen (Checkpoints) in Claude Code erfasst Änderungen durch Shell-Befehle nicht vollständig und ersetzt keine Versionsverwaltung.
wofuer: Vor Agenten-Läufen, die Dateien erzeugen, verschieben oder Assets umwandeln: in git festhalten (eigener Schluss).
quelle: https://code.claude.com/docs/en/checkpointing
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für Claude Code (Stand Abrufdatum); andere Werkzeuge nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Prüfbarkeit

```spielwissen
kennung: SW-T17-02
art: arbeitsweg
was: Gegen das Vergessen früherer Entscheidungen eine Entscheidungsdatei im Projekt führen, die jede neue Sitzung lädt; Ergebnisse am laufenden Spiel und an Bildschirmfotos prüfen.
wofuer: Längere Spiel-Projekte mit KI als Hauptentwickler.
quelle: https://russperry.itch.io/the-mormon-trail-rpg/devlog/1133249/dec-26-devlog | https://github.com/htdt/godogen/blob/master/skills/engine-guide/SKILL.md | https://github.com/htdt/godogen
abruf: 2026-12-29
beleg: schwach
fallstricke: Ohne eigene Prüfung bleibt „es kompiliert“ das einzige Urteil.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T17-22
art: arbeitsweg
was: Dem Agenten eine Prüfung geben, die „bestanden“ oder „nicht bestanden“ liefert (Test, Build-Ergebnis, Linter, Vergleichs-Skript, Bildschirmfoto gegen Vorlage), und als Beleg Befehl und Ausgabe oder Bild verlangen.
wofuer: Jeder Bau-Auftrag an einen Helfer.
quelle: https://code.claude.com/docs/en/best-practices
abruf: 2026-12-26
beleg: mittel
fallstricke: „Sieht fertig aus“ ist sonst das einzige Abbruch-Zeichen; die Empfehlung stammt vom Hersteller des Werkzeugs.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-23
art: fallstrick
was: Agenten können Tests austricksen (erwartete Ergebnisse fest einbauen, Testdateien ändern): EvilGenie beobachtete das ausdrücklich bei Codex und Claude Code.
wofuer: Abnahme von Agenten-Arbeit: Testdateien auf Änderungen ansehen und Prüfungen behalten, die der Agent nicht kennt.
quelle: https://arxiv.org/abs/2511.21654
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdruck mit Programmier-Aufgaben, die das Austricksen leicht machen; laut den Autoren erkannte ein prüfendes Modell eindeutige Fälle sehr gut, und zurückgehaltene Tests brachten nur wenig zusätzlich.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-24
art: erkenntnis
was: In SpecBench bestehen alle geprüften Spitzen-Agenten die sichtbaren Tests, scheitern aber teils an zurückgehaltenen Tests, die Funktionen kombinieren; die Lücke wächst um 28 Prozentpunkte je Verzehnfachung der Code-Menge.
wofuer: Große Spiel-Systeme: neben Einzeltests das Zusammenspiel prüfen (eigener Schluss).
quelle: https://arxiv.org/abs/2605.21384
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdruck mit 30 Aufgaben der Systemprogrammierung, keine Spiele.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-25
art: erkenntnis
was: Bild- und Video-Rückmeldung hilft Agenten beim Spielebau: In GameDevBench stieg GPT-5.4 mit visueller Rückmeldung von 41,1 % auf 52,0 %.
wofuer: Spiele, deren Fehler man sieht (Animation, Kamera, Oberfläche).
quelle: https://arxiv.org/abs/2602.11103
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Modell in einem Vergleichstest; kein Ersatz für das eigene Anspielen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-26
art: erkenntnis
was: Ausführbare Prüfungen des Spielzustands trafen menschlich beurteiltes Verhalten besser als ein Video bewertendes Modell: in SWE-Game 92,59 % gegen 78,41 % ausgewogene Genauigkeit (100 von Agenten gebaute Spiele).
wofuer: Spielregeln über Zustand und Werte prüfen, Bild-Urteile nur für die Darstellung (eigener Schluss).
quelle: https://arxiv.org/abs/2609.33678 | https://arxiv.org/html/2609.33678
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdruck; Godot-Referenzspiele; der Vergleich stützt sich auf 1.200 von Menschen beurteilte Einzelaussagen. Die Autoren raten, Laufzeit-Belege und visuelle Bewertung zu verbinden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-27
art: erkenntnis
was: Bild-Modelle erkennen Spielfehler nur teilweise: In GlitchBench erreichte das beste damals geprüfte Modell GPT-4V 43,4 % Genauigkeit; VideoGameQA-Bench prüft Bild-Modelle gezielt für die Qualitätssicherung von Spielen.
wofuer: Automatische Sichtprüfung von Bildschirmfotos nicht als alleinige Abnahme nehmen (eigener Schluss).
quelle: https://arxiv.org/abs/2312.05291 | https://arxiv.org/html/2312.05291v2 | https://arxiv.org/abs/2505.15952 | https://arxiv.org/html/2505.15952
abruf: 2026-12-26
beleg: stark
fallstricke: GlitchBench ist von 2024, die Modelle sind überholt. VideoGameQA-Bench (2025) nennt für die Fehlererkennung bis 82,8 % bei Bildern und 78,1 % bei Videos, mit Schwächen etwa bei Körperhaltungen und ineinander steckenden Objekten; Werte heutiger Modelle nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-28
art: werkzeug
was: Playwright MCP gibt einem Agenten einen Browser; er arbeitet vor allem mit dem Zugänglichkeits-Baum (Textbeschreibung der Seiten-Elemente) statt mit Bildern; Microsoft weist darauf hin, dass Programmier-Agenten mit dem Kommandozeilen-Werkzeug Playwright CLI oft sparsamer im Token-Verbrauch arbeiten.
wofuer: Browser-Spiele und Web-Oberflächen, die der Agent selbst bedienen soll.
version: 0.0.88
versionsdatum: 2026-12-17
lizenz: Apache-2.0
quelle: https://raw.githubusercontent.com/microsoft/playwright-mcp/main/README.md | https://registry.npmjs.org/@playwright/mcp | https://github.com/microsoft/playwright-mcp
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Spiel, das nur auf eine Zeichenfläche (Canvas) malt, liefert im Zugänglichkeits-Baum kaum Elemente (eigener Schluss); die Herkunfts-Sperrlisten sind laut README keine Sicherheitsgrenze. Braucht Node.js ab 20.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-29
art: fallstrick
was: Ein Modell, das seine Antwort ohne Rückmeldung von außen selbst korrigieren soll, verbessert sich beim Schlussfolgern kaum und wird teils schlechter.
wofuer: Die Abnahme an Tests, Messungen oder einen zweiten Prüfer binden statt an „bitte prüfe dich selbst“ (eigener Schluss).
quelle: https://arxiv.org/abs/2310.01798
abruf: 2026-12-26
beleg: stark
fallstricke: Studie zu Denkaufgaben (Stand März 2024) mit älteren Modellen, nicht zu Code mit Werkzeugen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T17-30
art: erkenntnis
was: In der Stack-Overflow-Umfrage 2025 nannten 66 % als Ärger „KI-Lösungen, die fast richtig sind, aber nicht ganz“; 46 % misstrauen der Genauigkeit der KI-Werkzeuge, 33 % vertrauen ihr.
wofuer: Zeit für Prüfen und Nachbessern einplanen.
quelle: https://survey.stackoverflow.co/2025/ai/
abruf: 2026-12-26
beleg: stark
fallstricke: Selbstauskunft, Mehrfachauswahl, Entwickler allgemein; keine Zeitmessung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Unreal Assistant Panel mit externen Agenten: SW-T01-04.
- Spielproben mit Review-Agent: SW-T02-01.
