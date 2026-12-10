# Produkt-Dokumentation: ks-bau

## Einstieg

- [README](../../README.md) beschreibt Zweck, Vorbereitung, erste Befehle und Grenzen des heutigen Produkts.
- [Lizenzentwurf](../../LICENSE) enthält den MIT-Text mit noch offenem Inhabernamen.
- [Regelkern](../../AGENTS.md) legt Rollen, Haltepunkte und verbindliche Abläufe fest.
- [Rollen-Übersicht](../../agents/_overview.md) ordnet Aufgaben den Rollen und ihren kanonischen Beschreibungen zu.
- [Regel-Wegweiser](../../regeln/_wegweiser/) erschließen die ausführlichen Regeln nach Situation; Einstieg ist `gilt-immer.md`. Der zusätzliche Index `regeln/MEMORY.md` ist nicht eingecheckt und wird mit `python scripts/regeln_index.py erzeugen` lokal erzeugt.
- [Skript-Katalog](SCRIPTS.md) beschreibt Aufrufe, Prüfungen und Einsatzzeitpunkte der Werkzeuge.
- [Architekturentscheidungen](../decisions/) dokumentieren die begründeten Architekturentscheidungen des Systems.

## Dauerhafte Referenzen

Diese Auswahl folgt den Produkt-Einzelurteilen der [Sortier-Liste](../../config/ks_bau_sortierung.json).
Die Zuordnung als Produkt bestätigt nicht die Aktualität jedes historischen Abschnitts.

- [ECC-Architektur](../referenz/REFERENZ_ECC-Architektur.md) erläutert die Referenzarchitektur zum Nachschlagen.
- [Fremd-Integrität](../referenz/REFERENZ_Fremd-Integritaet.md) definiert den Integritätsvertrag für fremde Projekte.
- [Graph-Betriebsbeobachtung](../referenz/REFERENZ_Graph-Betriebsbeobachtung.md) enthält Dauerwissen und den Bau-Freigabe-Vertrag des Graphen.
- [LLM-Neutralität](../referenz/REFERENZ_LLM-Neutralitaet_Landkarte.md) kartiert die Unabhängigkeit von einzelnen KI-Werkzeugen.
- [Mitschrift-Vertrag](../referenz/REFERENZ_Mitschrift-Vertrag.md) definiert die Mitschrift pro Modellstart.
- [Modell-Kategorien](../referenz/REFERENZ_Modell-Kategorien-v0.md) begründet Kategorien und Freigaben der Modellwahl.
- [Prüfer-Auswahl und Wechsel](../referenz/REFERENZ_Pruefer-Auswahl-und-Wechsel.md) beschreibt die Architektur der Prüferwahl und Wechselmechanik.
- [Runner-Zustand](../referenz/REFERENZ_Runner-Zustand.md) enthält den Soll-Vertrag für Runner-Zustand und CI-Kontrolllauf.
- [Artefakte und Dokumentfluss](../referenz/REFERENZ_Runtime-Artefakte-und-Doc-Fluss.md) beschreibt Lebenszyklus und Landung von Artefakten und Dokumenten.
- [Runner-Kartierung](../referenz/REFERENZ_SYS-BAUMODELLWAHL-01_Runner-Kartierung.md) ordnet Rollen und Runner samt Durchsetzungsnaht zu.
- [CLI-Betrieb](../referenz/REFERENZ_SYS-BENCH-01_CLI-Betrieb.md) dokumentiert Aufruf- und Lieferverträge der Kommandozeilen-Werkzeuge.
- [CLI-Modelle und Kosten](../referenz/REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten.md) beschreibt Bedienung und Modellfähigkeiten, wobei Preise vor Nutzung neu zu prüfen sind.
- [Controlplane-Landkarte](../referenz/REFERENZ_SYS-CONTROLPLANE-01_Landkarte.md) grenzt die Ebenen der Steuerung voneinander ab.
- [Auswahl-Listen und Modelltausch](../referenz/REFERENZ_SYS-MODELLWAHL-01_Auswahl-Listen-und-Modelltausch.md) erklärt die Modellwahl und ihre Austausch-Nahtstellen.
- [CLI-Landkarte](../referenz/REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md) beschreibt CLI-Haken und Ein-/Ausgabeverträge.
- [Enforcement-Matrix](../referenz/REFERENZ_SYS-NEUTRAL-01_Enforcement-Matrix.md) kartiert die Durchsetzung der Regeln über die Werkzeuge hinweg.
- [Router-Vertrag](../referenz/REFERENZ_SYS-NEUTRAL-01_Router-Vertrag.md) definiert die werkzeugneutrale Zuständigkeit des Routers.
- [Gate-Architektur](../referenz/REFERENZ_SYS-NEUTRAL-01_ks-gate-Architektur.md) erläutert den neutralen Kern der Regeldurchsetzung.
- [Lastmessungs-Quellen](../referenz/REFERENZ_SYS-PCLAST-01_Lastmessung-Quellen.md) legt Quellen und Entscheidungsverträge für Lastmessungen fest.
- [Testbaum-Erfassung](../referenz/REFERENZ_SYS-PCLAST-01_Testbaum-Erfassung.md) beschreibt die Erfassung des Testbaums und die Semantik der Job-Handles.
- [Informations-Linie](../referenz/REFERENZ_SYS-SCHLANK-01_Informations-Linie.md) bewahrt Dauerwissen zur Informationsablage.
- [Notwendigkeits-Marke](../referenz/REFERENZ_SYS-TRIAGE-01_Notwendigkeits-Marke.md) definiert die Kennzeichnung der Notwendigkeit von Bau-Bestandteilen.
- [Codex-Enforcement](../referenz/REFERENZ_W-NEU-5_Codex-Hook-Enforcement.md) beschreibt Durchsetzung und Vertrauensvertrag des Codex-Adapters.
- [Wurzel-Vertrag](../referenz/REFERENZ_Wurzel-Vertrag.md) definiert Wurzel und Ortsklassen für die Produkt-Konsumenten.
- [Agy-Betriebsvertrag](../referenz/REFERENZ_agy-Betriebsvertrag.md) beschreibt den Betriebsvertrag des Agy-Adapters.
