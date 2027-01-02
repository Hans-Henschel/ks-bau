> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T22: Fallstricke und Rückblicke

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Post-Mortems, wiederkehrende Fehler, Zahlen ohne Primärquelle.

**Suchbegriffe (2026-12-26):** ⟨video game postmortem dataset⟩; ⟨game development problems study postmortems⟩; ⟨what went wrong indie game postmortem⟩; ⟨solo developer postmortem⟩; ⟨bugs in video games taxonomy study⟩; ⟨game engine migration postmortem⟩; ⟨save data loss game launch bug official statement⟩; ⟨floating point time precision long uptime game bug⟩; ⟨frame rate dependent physics bug⟩; ⟨game launch server failure postmortem⟩; ⟨game development statistics myth no source⟩; ⟨half of players never finish game statistic source⟩; ⟨wishlist conversion myth Steam rule of thumb source⟩; ⟨"90% of players" never finish game CNN Keith Fuller Raptr 2011 why most people don't finish video games⟩; ⟨game demos cut sales in half EEDAR Jesse Schell 2013 statistic origin correlation⟩; ⟨empirical study urgent updates popular games Steam platform Lin Bezemer Hassan⟩; ⟨MDN requestAnimationFrame high refresh rate screens animation runs faster timestamp warning⟩; ⟨"only one in five" OR "90 percent" indie games never make money statistic original source debunk⟩; ⟨game crunch postmortem study indie team scope cut lessons research paper 2023 2024 arxiv game development challenges⟩; ⟨Destiny 2 PC frame rate damage bug Bungie statement high FPS⟩; ⟨Google Cloud blog bringing Pokemon GO to life on Google Cloud traffic worst case estimate 10x⟩; ⟨7,000 wishlists rule Popular Upcoming origin howtomarketagame Zukowski where does number come from⟩; ⟨ninety-ninety rule origin Tom Cargill Bentley programming pearls 1985⟩; ⟨game developer switched engine mid development postmortem Unity to Godot port lessons 2024⟩; ⟨MDN storage quotas and eviction criteria Safari deletes script-writable storage after 7 days web game save lost⟩; ⟨Boxleiter method Steam reviews to sales multiplier origin who is Boxleiter⟩; ⟨"the game industry makes more money than movies and music combined" fact check source⟩; ⟨Valve Steamworks documentation wishlists visibility Popular Upcoming official⟩.

Was in Spiel-Projekten immer wieder schiefgeht und welche Zahlen man nicht verwenden sollte.

## Post-Mortems

```spielwissen
kennung: SW-T22-02
art: erkenntnis
was: Eine Auswertung von 200 Postmortems (1997–2019) fand 927 Probleme in 20 Typen; die meisten Hauptursachen betreffen Menschen statt Technik.
wofuer: Risiko-Blick vor dem Projektstart.
quelle: https://arxiv.org/abs/2009.02440v2
abruf: 2026-12-29
beleg: stark
fallstricke: Die Daten stammen aus Studio-Rückblicken, nicht aus Solo-KI-Projekten.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T22-03
art: erkenntnis
was: In der Auswertung von 200 Postmortems (Rückblicke nach einem Projekt) verteilen sich 927 Probleme auf Produktion (46 %), Management (45 %) und Geschäft (9 %); die häufigsten Ursachen-Untertypen sind zu wenig Leute (49 Fälle), Probleme im Arbeitsumfeld (48), falsche Werbe-Strategie (35) und unterschätzter Aufwand (34).
wofuer: Risiko-Liste vor dem Projektstart, jede Gattung.
quelle: https://arxiv.org/pdf/2009.02440v2
abruf: 2026-12-26
beleg: stark
fallstricke: Die Autoren nennen selbst: nur veröffentlichte und meist gewinnbringende Spiele von Gamasutra, gescheiterte Projekte fehlen; die Einordnung ist Deutung der Forscher.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-04
art: erkenntnis
was: In derselben Auswertung (1997–2019) nahmen Marketing-Probleme von allen Problemarten am stärksten zu, Team-Probleme stiegen im letzten Jahrzehnt, Technik- und Entwurfs-Probleme gingen zurück.
wofuer: Planung: Werbung als eigene Aufgabe mit Zeit einplanen (letzter Halbsatz ist eigener Schluss).
quelle: https://arxiv.org/pdf/2009.02440v2
abruf: 2026-12-26
beleg: stark
fallstricke: Trend aus Rückblicken, die bis 2019 reichen; über spätere Jahre sagt die Studie nichts.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-05
art: arbeitsweg
was: Eine offene Datensammlung listet 1.035 Probleme in 20 Typen aus über 200 Postmortems (1998–2018), jeweils mit Verweis auf den Ursprungs-Rückblick.
wofuer: Vor dem Start gezielt nach Problemen ähnlicher Projekte suchen.
quelle: https://arxiv.org/pdf/2001.00491 ; https://github.com/game-dev-database/postmortem-problems ; https://api.github.com/repos/game-dev-database/postmortem-problems
abruf: 2026-12-26
beleg: mittel
fallstricke: Das Repository hat laut GitHub-Schnittstelle keine erkannte Lizenz, letzter Push 2020-07-19; vor Weiterverwendung der Daten die Rechte klären.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-06
art: erkenntnis
was: Eine zweite Studie wertete 155 auf Gamasutra veröffentlichte Postmortems aus und leitet daraus bewährte Vorgehen und Fallstricke ab.
wofuer: Einstieg in die Forschung zu wiederkehrenden Stärken und Schwächen von Spiel-Projekten.
quelle: https://www.microsoft.com/en-us/research/publication/what-went-right-and-what-went-wrong-an-analysis-of-155-postmortems-from-game-development/
abruf: 2026-12-26
beleg: mittel
fallstricke: Gelesen wurde nur die Zusammenfassung, nicht der Volltext; Einzelergebnisse sind hier nicht belegt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-07
art: fallstrick
was: Ein Solo-Entwickler berichtet, dass Platzhalter-Grafik und fehlender Ton ihm helfen, zuerst die Kern-Systeme (Speichern, Oberfläche, Fortschritt, Level-Aufbau) zu bauen, während früh poliertes Aussehen über den wahren Reststand täuschen kann.
wofuer: Solo-Projekte, wenn der Fertigstand geschätzt wird.
quelle: https://www.gamedeveloper.com/business/hang-line-postmortem-part-2-ten-lessons-i-learnt-making-my-first-indie-game
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Bericht über ein Handy-Spiel (Stand 2020).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-08
art: arbeitsweg
was: Derselbe Entwickler behob Fehler sofort statt in einer Schluss-Phase, hielt stets eine spielbare Fassung bereit und sah anderen beim Spielen zu, weil ihm als Einzelnem eine Prüf-Abteilung fehlte.
wofuer: Kleine Teams ohne eigene Tester.
quelle: https://www.gamedeveloper.com/business/hang-line-postmortem-part-2-ten-lessons-i-learnt-making-my-first-indie-game
abruf: 2026-12-26
beleg: schwach
fallstricke: Er räumt ein, dass man seine Null-Fehler-Regel für Zeitverschwendung halten kann, vielleicht zum Teil zu Recht; Einzelbericht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-09
art: fallstrick
was: Der Entwickler eines als Zweier-Team begonnenen Spiels berichtet, dass frühe Spieltests mit Leuten, die die Mechanik schon kannten, verzerrte Rückmeldung gaben und dass das Team eindeutige Messdaten aus dem Spiel nicht in Änderungen umsetzte.
wofuer: Spieltests planen, jede Gattung.
quelle: https://www.gamedeveloper.com/business/-quot-find-yo-nuts-quot-how-i-screwed-up-my-game-release-
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht über ein kostenloses Handy-Spiel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-10
art: fallstrick
was: Derselbe Entwickler testete Werbe-Einblendungen nur mit den Test-Einstellungen (etwa 10 Sekunden) und wurde von den echten Anzeigen (30 Sekunden und länger) überrascht.
wofuer: Jedes Spiel mit Fremd-Diensten, deren Test-Modus sich vom Echtbetrieb unterscheiden kann (Übertragung ist eigener Schluss).
quelle: https://www.gamedeveloper.com/business/-quot-find-yo-nuts-quot-how-i-screwed-up-my-game-release-
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht; die Zeiten gelten für den damals genutzten Werbe-Dienst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-11
art: fallstrick
was: Butterscotch Shenanigans rät nach dem Start von Crashlands, Presse-Mitteilungen mit Spiel-Schlüsseln höchstens 10 Tage vor dem Start zu verschicken, die Sperrfrist groß zu kennzeichnen und für die Nachrichtenflut zum Start einen festen Hauptkanal zu haben.
wofuer: Veröffentlichungs-Vorbereitung mit Presse und Videomachern.
quelle: https://www.gamedeveloper.com/business/postmortem-butterscotch-shenanigans-i-crashlands-i-
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Studio, ein Start; die 10 Tage sind seine Erfahrung, keine Messung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-12
art: fallstrick
was: Dasselbe Studio empfiehlt, für jede Plattform von Anfang an mehrere Steuerungs-Schemata und Einstellungen anzubieten, nachdem viele PC-Spieler das Spiel wegen fehlender PC-üblicher Steuerung und Einstellungen für eine schlechte Handy-Portierung hielten.
wofuer: Spiele, die auf mehr als eine Plattform sollen.
quelle: https://www.gamedeveloper.com/business/postmortem-butterscotch-shenanigans-i-crashlands-i-
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht über ein Spiel, das gleichzeitig für PC und Handy erschien.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Wiederkehrende Fehler

```spielwissen
kennung: SW-T22-13
art: erkenntnis
was: Eine Literatur-Auswertung (189 wissenschaftliche und nicht-wissenschaftliche Quellen, Befragung mit 168 Antworten) ordnet Spiel-Fehler in 63 Arten unter acht Obergruppen: Balance, fehlerhafte Reaktion des Spiels, Netz, Ton, zeitabhängige Fehler, unerwarteter Absturz, Navigation und zeitunabhängige Fehler.
wofuer: Als Prüfliste beim Planen der Tests.
quelle: https://arxiv.org/pdf/2311.16645
abruf: 2026-12-26
beleg: stark
fallstricke: Vorabdruck auf arXiv (2023); Häufigkeiten stammen nur aus der Befragung (welche Fehler die Befragten schon erlebt haben), nicht aus einer Zählung von Fehlern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-14
art: erkenntnis
was: In 12.122 Fehlerbehebungen aus 723 Updates von 30 beliebten Steam-Spielen waren Informations-Fehler (das Spiel vermittelt Angaben über die Spielwelt nicht richtig) am häufigsten; Abstürze kehrten am häufigsten wieder und wurden oft als schwerer behandelt.
wofuer: Nachsorge nach der Veröffentlichung; Absturz-Fixes mit einem Wiederholungs-Test absichern (eigener Schluss).
quelle: https://arxiv.org/pdf/2103.03997
abruf: 2026-12-26
beleg: stark
fallstricke: Gezählt wird, was in Update-Notizen steht, nicht jeder Fehler; 47 befragte Entwickler verbinden das Fortbestehen von Fehlern mit Testen, Code-Qualität und Nachstellbarkeit.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-15
art: erkenntnis
was: Eine Untersuchung der 50 beliebtesten Steam-Spiele fand: Wer häufig aktualisiert, hat tendenziell einen höheren Anteil an Nachbesserungen am selben Tag (0-day-Updates) als bei herkömmlichem Update-Rhythmus.
wofuer: Update-Plan nach der Veröffentlichung.
quelle: https://asgaard.ece.ualberta.ca/publications/?tgid=86
abruf: 2026-12-26
beleg: stark
fallstricke: Nur Zusammenfassung gelesen (Lin, Bezemer, Hassan, 2017); Anteil der schnelleren Updates und selbst benannter Hotfixes hing laut Studie nicht sichtbar von der Strategie ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-16
art: erkenntnis
was: Von 23.485 untersuchten Steam-Spielen verschoben 48 % den ersten Veröffentlichungstermin, im Median um 14 Tage.
wofuer: Terminangaben auf Store-Seiten und in Ankündigungen.
quelle: https://arxiv.org/pdf/2204.11191
abruf: 2026-12-26
beleg: stark
fallstricke: Release-Daten vom 2016-01-01 bis 2020-04-01, also vor der Corona-Zeit; verschobene Spiele waren laut Studie nur vernachlässigbar schlechter bewertet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-17
art: fallstrick
was: Wird die verstrichene Spielzeit in Sekunden als float (32-Bit-Kommazahl) gespeichert, ist sie nach einem Tag nur noch auf 7,8 Millisekunden genau und nach einer Woche auf 62,5 Millisekunden; der Autor rät zu double (64 Bit).
wofuer: Jedes Spiel mit langer Laufzeit: Server, Leerlauf-Spiele, Ausstellungs-Aufbauten (Beispiele sind eigener Schluss).
quelle: https://randomascii.wordpress.com/2012/02/13/dont-store-that-in-a-float/
abruf: 2026-12-26
beleg: mittel
fallstricke: Rechnung eines erfahrenen Programmierers (2012), gilt für das Zahlenformat unabhängig von der Engine.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-18
art: fallstrick
was: Riot fand in League of Legends acht Uhr-Instanzen mit sechs verschiedenen Umsetzungen, viele davon mit 32-Bit-float als Summen-Speicher, und ersetzte sie beim Umbau auf reproduzierbare Abläufe durch eine gemeinsame Uhr.
wofuer: Spiele mit Wiedergabe oder Netz-Abgleich: von Anfang an eine Uhr-Quelle.
quelle: https://www.riotgames.com/en/news/determinism-league-legends-unified-clock
abruf: 2026-12-26
beleg: mittel
fallstricke: Bericht eines Studios über ein großes Online-Spiel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-19
art: fallstrick
was: Alter Zeit-Code kann erst nach langer Rechner-Laufzeit versagen: Ein Entwickler beschreibt ein Spiel, das nach einem Compiler-Wechsel auf Rechnern mit hoher Laufzeit stark ruckelte, und nutzte ein Werkzeug, das hohe Laufzeit vortäuscht.
wofuer: Tests mit künstlich hoher Laufzeit, vor allem bei nativen PC-Spielen.
quelle: https://silentsblog.com/2018/08/07/high-resolution-timers-and-uptime-headaches/
abruf: 2026-12-26
beleg: schwach
fallstricke: Windows-Fall von 2018; laut Autor setzt der Schnellstart von Windows die Zähler beim Herunterfahren nicht zurück.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-20
art: fallstrick
was: Die Windows-Funktion GetTickCount zählt Millisekunden seit Systemstart in 32 Bit und springt nach 49,7 Tagen Dauerlauf auf null; Microsoft nennt GetTickCount64 oder eine Überlauf-Prüfung als Abhilfe.
wofuer: Native Windows-Spiele und Server.
quelle: https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-gettickcount
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für diese Windows-Funktion; andere Zähler haben eigene Grenzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-21
art: fallstrick
was: Im Browser läuft eine Animation mit requestAnimationFrame auf Bildschirmen mit hoher Bildrate schneller, wenn der Fortschritt nicht aus dem Zeitstempel berechnet wird; in den meisten Browsern pausiert der Aufruf außerdem in Hintergrund-Tabs.
wofuer: Jedes Web-Spiel.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame
abruf: 2026-12-26
beleg: stark
fallstricke: Nach einer Pause kann der Zeitsprung groß sein; das ist eigener Schluss aus der Pause.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-22
art: fallstrick
was: performance.now() soll laut Spezifikation auch während des Ruhezustands weiterzählen, laut MDN tun das aber offenbar nur Browser unter Windows.
wofuer: Web-Spiele mit Abklingzeiten oder Wartezeiten über lange Spannen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Performance/now
abruf: 2026-12-26
beleg: stark
fallstricke: MDN schlägt für lange Zeitspannen Date.now() vor; Stand des Abrufs, Browser-Fehler können inzwischen behoben werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-23
art: arbeitsweg
was: Ein fester Physik-Zeitschritt, den das Bild verbraucht, braucht Reserve oder eine Obergrenze für Schritte je Bild, sonst kann die Simulation immer weiter zurückfallen (spiral of death).
wofuer: Spiele mit Physik oder reproduzierbarer Simulation.
quelle: https://gafferongames.com/post/fix_your_timestep/
abruf: 2026-12-26
beleg: mittel
fallstricke: Mit Obergrenze läuft das Spiel unter Last sichtbar langsamer, statt festzuhängen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-24
art: fallstrick
was: In Destiny 2 nahmen Spieler 2021 bei hoher Bildrate von bestimmten Gegnern mehr Schaden als bei niedriger (laut Bericht nur im Kampf gegen Computer-Gegner); eine Korrektur war laut Bericht für Dezember 2021 angekündigt.
wofuer: Schadens- und Spielwerte bei verschiedenen Bildraten testen.
quelle: https://www.ibtimes.com/destiny-2-how-bad-fps-based-damage-bug-3331772
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Nachrichten-Artikel vom 2021-11-05, gestützt auf Spieler-Tests; ob die Korrektur alles behob, wurde nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-25
art: fallstrick
was: Konami warnte bei Castlevania: Belmont's Curse, dass Spielstände nach dem Wechsel zwischen Xbox Series X|S und Xbox auf PC fehlen konnten und ein dann neu angelegter Stand den alten unwiederbringlich überschreiben konnte.
wofuer: Cloud- oder plattformübergreifende Spielstände: fehlenden Stand nicht stillschweigend als neues Spiel behandeln (eigener Schluss).
quelle: https://www.konami.com/games/castlevania/belmonts_curse/eu/en/noti_261014
abruf: 2026-12-26
beleg: mittel
fallstricke: Offizielle Hinweis-Seite, dort als behoben markiert (Eintrag vom 2026-10-21).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-26
art: fallstrick
was: Dieselbe Hinweis-Seite führt Startfehler (Steam und Xbox auf PC) bei ausgeschaltetem V-Sync mit unbegrenzter Bildrate und ein Hängen am Titelbild nach dem Speichern bei bestimmten Systemsprachen (vor allem Arabisch).
wofuer: Prüfmatrix vor der Veröffentlichung: ungewöhnliche Grafik-Einstellungen und Systemsprachen.
quelle: https://www.konami.com/games/castlevania/belmonts_curse/eu/en/noti_261014
abruf: 2026-12-26
beleg: mittel
fallstricke: Zwei Fälle eines Spiels (Oktober 2026), beide als behoben markiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-27
art: fallstrick
was: Safari löscht bei eingeschaltetem Schutz vor seitenübergreifendem Tracking alle per Skript angelegten Daten einer Website, wenn sieben Tage Browser-Nutzung lang keine Interaktion mit ihr stattfand (vom Server gesetzte Cookies ausgenommen); betroffen ist damit auch ein nur im Browser gespeicherter Spielstand (letzter Halbsatz eigener Schluss).
wofuer: Web-Spiele mit Speicherstand im Browser.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria ; https://webkit.org/blog/14403/updates-to-storage-policy/
abruf: 2026-12-26
beleg: stark
fallstricke: Dauerhafter Speicher lässt sich mit navigator.storage.persist() anfragen; WebKit gewährt ihn nach eigenen Kriterien. WebKit löscht in der Regel alle Daten einer Herkunft (Adresse aus Protokoll, Rechnername und Port) als Ganzes.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-28
art: fallstrick
was: Zum Start von Pokémon GO lag der Spieler-Andrang beim 50-Fachen des Planziels und beim Zehnfachen der schlimmsten Annahme (Ziel 1x, schlimmster Fall etwa 5x).
wofuer: Online-Spiele: vorab festlegen, was bei weit über der Schätzung liegender Last passiert.
quelle: https://cloud.google.com/blog/products/containers-kubernetes/bringing-pokemon-go-to-life-on-google-cloud
abruf: 2026-12-26
beleg: mittel
fallstricke: Bericht des Cloud-Anbieters selbst (2016); Ausnahme-Erfolg, nicht der Regelfall (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-29
art: fallstrick
was: Beim Start von Outriders fiel laut Entwickler die fremd gehostete Datenbank durch bestimmte Messdaten-Aufrufe aus, ein Problem, das in der Demo nicht aufgetreten war.
wofuer: Online-Spiele: auch Telemetrie (Messdaten aus dem Spiel) unter Last testen.
quelle: https://www.gamedeveloper.com/game-platforms/-i-outriders-i-devs-offer-an-inside-look-at-launch-server-issues-and-the-eventual-fix
abruf: 2026-12-26
beleg: schwach
fallstricke: Presse-Wiedergabe der Studio-Erklärung (2021-04-09).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-30
art: fallstrick
was: Beim Early-Access-Start von Torchlight III kamen zwei Ursachen zusammen (Dienste nicht genug hochskaliert, belegte Spiel-Server wurden fälschlich abgeräumt); das Team schreibt, der erste Eindruck von der Ursache sei selten der richtige.
wofuer: Fehlersuche bei Online-Ausfällen.
quelle: https://www.gamebanshee.com/news/123963-torchlight-iii-launch-weekend-postmortem.html
abruf: 2026-12-26
beleg: schwach
fallstricke: Nachdruck der Studio-Meldung auf einer Fan-Seite (2020).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-31
art: fallstrick
was: Das Studio von Stalker 2 beschreibt den Engine-Wechsel nach Veröffentlichung (Unreal 5.1 auf 5.5.4) als sehr schwer, weil es viel eigenen Code in die Engine eingebaut hatte; nah am Originalstand sei es viel leichter.
wofuer: Entscheidung, ob man den Engine-Code selbst ändert.
quelle: https://www.pcgamer.com/games/fps/can-i-cry-stalker-2-devs-say-its-2-0-updates-engine-overhaul-was-a-nightmare-but-worth-the-effort/
abruf: 2026-12-26
beleg: schwach
fallstricke: Interview eines Studios; dasselbe Studio hält den Wechsel für lohnend.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-32
art: fallstrick
was: Das Umstellungs-Werkzeug von Godot 3 auf Godot 4 legt keine Sicherung des Projekts an, und manche Umbenennungen müssen von Hand nachgezogen werden.
wofuer: Vor jedem Engine-Versionssprung: Stand in der Versionsverwaltung sichern.
quelle: https://docs.godotengine.org/en/stable/tutorials/migrating/upgrading_to_godot_4.html
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für diesen Sprung laut Doku „stable“ (Godot 4.8) am Abruftag.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-33
art: arbeitsweg
was: Ein Entwickler berichtet, sein 2D-Spiel an einem Wochenende von Unity nach Godot übertragen zu haben, weil Unity-Abhängigkeiten auf 3 Quelldateien begrenzt und die Karten außerhalb der Engine erstellt waren.
wofuer: Wenn ein späterer Engine-Wechsel denkbar ist.
quelle: https://www.gamedeveloper.com/programming/from-unity-to-godot-in-a-weekend
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht (C# auf beiden Seiten); der Autor nennt den Weg selbst nicht für jedes Projekt machbar.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Zahlen ohne Primärquelle

```spielwissen
kennung: SW-T22-01
art: fallstrick
was: Oft zitierte Zahlen wie „90 % der Indie-Spiele werden nie fertig“ oder „70 % der Solo-Projekte scheitern“ sind nicht belegt: Für sie ließ sich bei einer Suche im November 2026 keine Primärquelle finden; wo die Zitierkette endet, ist offen.
wofuer: Planung und Umfangs-Argumente.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-25
beleg: schwach
fallstricke: Auch „die letzten 10 % dauern 90 % der Zeit“ ist ungemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-34
art: erkenntnis
was: „90 % der Spieler beenden ein Spiel nie“ geht in der ältesten hier gefundenen Stelle (CNN, 2011) auf eine mündliche Aussage zurück: Der Produktions-Berater Keith Fuller sagt, ihm sei als pauschale Erwartung gesagt worden, 90 % der Spieler, die ein Spiel beginnen, sähen dessen Ende nie, außer sie schauten ein Video davon an.
wofuer: Nicht als Messwert verwenden.
quelle: https://www.cnn.com/2011/TECH/gaming.gadgets/08/17/finishing.videogames.snow/index.html
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Kette endet bei dem Zitat; derselbe Artikel nennt 10 % Abschluss für Red Dead Redemption aus den Nutzerdaten des Dienstes Raptr, also eine andere Zahl mit eigener, enger Grundgesamtheit.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-35
art: erkenntnis
was: Abschlussquoten hängen stark vom Spiel ab: MIDiA nennt aus Erfolgs-Daten als Anteil der Spieler, die die Hauptgeschichte beendeten, 15–17 % für Assassin’s Creed Valhalla, 15–22 % für Baldur’s Gate 3, 25–52 % für Diablo IV je Plattform und etwa 50 % für kürzere Titel wie Spider-Man.
wofuer: Statt einer Pauschalzahl die Werte vergleichbarer Spiele ansehen.
quelle: https://www.midiaresearch.com/blog/gamers-arent-finishing-games-and-thats-a-problem
abruf: 2026-12-26
beleg: schwach
fallstricke: Marktforschungs-Anbieter, Blog vom 2024-07-24; Rechenweg dort nicht offengelegt, nur große Titel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-36
art: erkenntnis
was: Die 90-90-Regel („die letzten 10 % des Codes brauchen die anderen 90 % der Zeit“) wird Tom Cargill (Bell Labs) zugeschrieben und wurde durch Jon Bentleys Kolumne vom September 1985 bekannt, dort unter „Rule of Credibility“.
wofuer: Als Merkspruch zitierbar, nicht als Kennzahl für Schätzungen.
quelle: https://en.wikipedia.org/wiki/Ninety%E2%80%93ninety_rule
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Kette endet hier bei Wikipedia; Bentleys Original wurde nicht geöffnet, und die Seite nennt keine Messung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-37
art: erkenntnis
was: „Nur 4 % der Spiele machen Gewinn“ (2008 als EEDAR-Ergebnis verbreitet) ist laut EEDARs eigener Richtigstellung keine eigene Forschung, sondern anekdotisch aus einem Lehrbuch von 2003: 4 % der in Produktion gegangenen Spiele brächten einen bedeutenden Gewinn, von den veröffentlichten 20 %.
wofuer: Nicht zitieren; Beispiel dafür, wie eine Zahl beim Weitergeben ihre Grundgesamtheit verliert.
quelle: https://www.gamedeveloper.com/game-platforms/eedar-96-percent-of-games-unprofitable-
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Kette endet bei einem Lehrbuch von 2003, das nicht geöffnet wurde (namentlich nennt EEDAR Laramee, Secrets of the Game Business, für die 20-%-Angabe); die Zahlen sind über zwanzig Jahre alt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-38
art: erkenntnis
was: „Eine Demo halbiert den Verkauf“ stammt aus EEDAR-Daten zu Xbox-360-Spielen, 2013 von Jesse Schell vorgetragen (in sechs Monaten im Schnitt etwa 525.000 Stück mit Trailer gegen 250.000 mit Trailer und Demo); der Bericht sagt nicht, dass die Demo die Ursache ist.
wofuer: Nicht auf heutige Plattformen oder Demos allgemein übertragen.
quelle: https://mcvuk.com/development-news/game-demos-cut-sales-by-half-study-claims/ ; https://www.pcgamer.com/analyst-game-demos/
abruf: 2026-12-26
beleg: mittel
fallstricke: Zusammenhang, keine Ursache; der EEDAR-Bericht selbst wurde nicht geöffnet, und die Vorträge werden je Quelle verschieden verortet (Gamelab, DICE 2013).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-39
art: erkenntnis
was: „80 % der Steam-Spiele brauchen kritische Updates“ steht in der Einleitung der Postmortem-Studie mit Verweis auf eine Arbeit über die 50 beliebtesten Steam-Spiele, die laut der Dissertation eines ihrer Autoren 80 % nur so zählt: 40 der 50 untersuchten Spiele hatten dringende Updates (außer der Reihe, auch Regel-Änderungen).
wofuer: Die Zahl nicht auf alle Steam-Spiele übertragen.
quelle: https://arxiv.org/pdf/2009.02440v2 ; https://asgaard.ece.ualberta.ca/publications/?tgid=86 ; https://sail.cs.queensu.ca/data/pdfs/PhD_Thesis_Defense_Dayi.pdf
abruf: 2026-12-26
beleg: mittel
fallstricke: Gelesen wurden die Dissertation (2019) und die Zusammenfassung der zitierten Zeitschriften-Arbeit, nicht deren Volltext; die übrigen 10 Spiele hatten weniger als 7 Updates.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-40
art: erkenntnis
was: Die „7.000 Wunschlisten vor dem Start“ sind eine Erfahrungs-Schätzung von Chris Zukowski für den Steam-Kasten „Popular Upcoming“, keine Valve-Vorgabe; Valves Doku nennt für den Kasten keine Zahl und sagt, abgesehen von wenigen Ausnahmen wie diesem Kasten seien Wunschlisten kein Faktor für die Sichtbarkeit durch den Algorithmus.
wofuer: Veröffentlichungs-Planung auf Steam.
quelle: https://howtomarketagame.com/2022/09/25/archive-how-many-wishlists-should-i-have-when-i-launch-my-game/ ; https://partner.steamgames.com/doc/marketing/visibility?l=english ; https://howtomarketagame.com/about/
abruf: 2026-12-26
beleg: mittel
fallstricke: Der Autor markiert die Seite seit Juni 2026 als veraltet (Valve führte den „Personalized Calendar“ ein); nach seiner Erklärung ist es ein Wettbewerb um die Top 10 der Woche, keine feste Schwelle.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-41
art: erkenntnis
was: Für Verkäufe je Wunschliste in der ersten Woche nannte eine Umfrage von GameDiscoverCo (2020, 50 Antworten) einen Median von 0,2, mit Werten von 0,05 bis über 1.
wofuer: Grobe Größenordnung mit sehr weiter Streuung, keine Vorhersage.
quelle: https://newsletter.gamediscover.co/p/steam-the-new-wishlists-to-first
abruf: 2026-12-26
beleg: schwach
fallstricke: Freiwillige Selbstauskunft, Stand 2020, einige Ausreißer mit sehr wenigen Wunschlisten ausgeschlossen; gezählt sind alle Verkäufe der Woche, nicht nur die von der Wunschliste.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T22-42
art: erkenntnis
was: Der Faktor „Verkäufe je Steam-Rezension“ (Boxleiter-Zahl) ist nicht fest: Jake Birkett nennt 30–100 (2014) und Median 77 aus über 50 Indie-Spielen (2018), eine Auswertung von 2021 nennt für jene Zeit etwa 30.
wofuer: Fremde Verkaufsschätzungen nur als Spanne und mit Jahr lesen.
quelle: https://greyaliengames.com/blog/using-steam-reviews-to-estimate-sales/ ; https://greyaliengames.com/blog/how-to-estimate-how-many-sales-a-steam-game-has-made/ ; https://www.gamedeveloper.com/business/how-to-estimate-steam-video-game-sales-in-2021-
abruf: 2026-12-26
beleg: schwach
fallstricke: Birkett warnt selbst vor Geschäfts-Entscheidungen auf dieser Grundlage; zum Namen schreibt Birkett, laut Ryan Clark stamme die Idee von Mike Boxleiter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Grafik nicht auf dem Prototyp-Kern aufbauen: SW-T02-03.
- Prüf-Rechner prüft Node nicht: SW-T04-05.
