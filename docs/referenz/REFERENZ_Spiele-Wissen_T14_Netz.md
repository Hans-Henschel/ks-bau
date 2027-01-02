> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T14: Mehrspieler und Netz

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Netzmodelle, Dienste, Synchronität.

**Suchbegriffe (2026-12-26):** `Gaffer on Games deterministic lockstep state synchronization snapshot interpolation` | `Hathora game server hosting shutting down 2026` | `Unity Multiplay game server hosting end of support 2026 Amazon GameLift end of support` | `Azure PlayFab multiplayer servers retirement 2026 announcement` | `Photon Fusion PUN end of life pricing CCU free plan 2026` | `Epic Online Services lobbies P2P NAT relay documentation free any engine` | `WebRTC TURN server required percentage of connections NAT traversal games measurement` | `Chrome background tab timer throttling requestAnimationFrame multiplayer game WebSocket disconnect` | `desync postmortem game reconnect host migration protocol version mismatch multiplayer lessons learned shipped indie netcode retrofitting` | `Unity Netcode for GameObjects 2 host migration not supported documentation WebGL Unity Transport WebSockets required`

Netzmodelle und Dienste für Mehrspieler.

## Netzmodelle

```spielwissen
kennung: SW-T14-01
art: erkenntnis
was: Beim Lockstep (Gleichschritt: jeder Rechner rechnet das ganze Spiel und bekommt nur die Befehle der anderen) wartet jeder Schritt, bis die Befehle aller Spieler da sind; die Verzögerung richtet sich damit nach dem am schlechtesten angebundenen Spieler.
wofuer: Wahl des Netzmodells vor dem ersten Code, für jedes Spiel mit mehr als einem Rechner.
quelle: https://gafferongames.com/post/what_every_programmer_needs_to_know_about_game_networking/
abruf: 2026-12-26
beleg: schwach
fallstricke: Laut derselben Quelle müssen alle vom gleichen Startzustand ausgehen; Einsteigen in eine laufende Partie ist möglich, aber unüblich und schwierig.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-02
art: erkenntnis
was: Deterministischer Lockstep überträgt nur Eingaben, darum hängt die Bandbreite an der Größe der Eingaben und nicht an der Zahl der Objekte; dafür muss die Simulation auf allen Rechnern bitgenau gleich rechnen.
wofuer: Spiele mit sehr vielen bewegten Objekten und wenig Eingaben.
quelle: https://gafferongames.com/post/deterministic_lockstep/ | https://gafferongames.com/post/snapshot_interpolation/
abruf: 2026-12-26
beleg: schwach
fallstricke: Der Autor empfiehlt das Verfahren für höchstens 2 bis 4 Spieler (seine Faustregel zu einer Physik-Simulation, 2014). Determinismus als Test-Frage: SW-T04-20, SW-T04-24, SW-T04-25.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-03
art: erkenntnis
was: Age of Empires bewegte viele Einheiten über Lockstep: Befehle wurden zwei Netz-Runden im Voraus eingeplant, eine Runde dauerte typisch 200 ms; schon wenige Daten je Einheit (Position, Zustand, Aktion, Blickrichtung, Schaden) zu übertragen, hätte laut den Entwicklern höchstens 250 bewegte Einheiten erlaubt.
wofuer: Spiele mit vielen Einheiten; zeigt, wie Befehlsverzögerung bewusst eingeplant wird.
quelle: https://www.gamedeveloper.com/programming/1500-archers-on-a-28-8-network-programming-in-age-of-empires-and-beyond
abruf: 2026-12-26
beleg: schwach
fallstricke: Entwicklung ab Anfang 1996, Ziel war ein 28,8-Modem; abweichende Rechnungen („out of sync“) waren laut Bericht sehr schwer zu finden, und die Partie lief nur so schnell wie der langsamste Rechner.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-04
art: erkenntnis
was: Ein autoritativer Server (er allein entscheidet, was im Spiel gilt; Clients schicken Eingaben und zeigen das Ergebnis) verhindert viele Cheats, etwa selbst gesetzte Lebenspunkte; ohne weitere Techniken kann sich ein schnelles Spiel über das Internet aber träge anfühlen.
wofuer: Wettbewerbs-Spiele und alles, wo ein Schummler anderen schadet.
quelle: https://www.gabrielgambetta.com/client-server-game-architecture.html | https://www.riotgames.com/en/news/peeking-valorants-netcode
abruf: 2026-12-26
beleg: mittel
fallstricke: Der Server selbst kann laut Gambetta Schwachstellen haben; das behandelt seine Reihe nicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-05
art: arbeitsweg
was: Client-seitige Vorhersage (der Client zeigt die eigene Aktion sofort) wird mit Abgleich kombiniert: Jede Eingabe bekommt eine laufende Nummer, der Server meldet die zuletzt verarbeitete, und der Client rechnet die noch offenen Eingaben auf dem Serverstand erneut.
wofuer: Direkt gesteuerte Figuren mit autoritativem Server.
quelle: https://www.gabrielgambetta.com/client-side-prediction-server-reconciliation.html | https://gafferongames.com/post/what_every_programmer_needs_to_know_about_game_networking/
abruf: 2026-12-26
beleg: mittel
fallstricke: Der Client braucht dafür einen Teil der Spiellogik selbst; laut Fiedler liegt die Schwierigkeit in der Korrektur, nicht in der Vorhersage.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-06
art: arbeitsweg
was: Entity-Interpolation zeigt fremde Figuren absichtlich leicht in der Vergangenheit und blendet zwischen zwei bekannten Serverständen über, statt bei jedem Update zu springen.
wofuer: Server, die seltener senden als der Bildschirm zeichnet.
quelle: https://www.gabrielgambetta.com/entity-interpolation.html
abruf: 2026-12-26
beleg: schwach
fallstricke: Jeder sieht die anderen verspätet; zeitkritische Treffer brauchen dann einen Ausgleich (siehe SW-T14-07).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-07
art: arbeitsweg
was: Lag-Kompensation: Der Server rechnet beim Treffer-Prüfen die Welt auf den Stand zurück, den der Schütze beim Abdrücken sah; Riot begrenzt für Valorant, wie weit zurückgerechnet wird.
wofuer: Spiele mit Zielen und Treffern in Echtzeit.
quelle: https://www.gabrielgambetta.com/lag-compensation.html | https://www.riotgames.com/en/news/peeking-valorants-netcode
abruf: 2026-12-26
beleg: mittel
fallstricke: Laut Riot könnte ohne Grenze ein Spieler mit 500 ms Verzögerung jemanden noch eine halbe Sekunde treffen, nachdem dieser hinter Deckung gegangen ist.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-08
art: erkenntnis
was: Snapshot-Interpolation schickt Zustands-Momentaufnahmen und rechnet beim Empfänger nicht mit; verlorene Pakete werden übersprungen, dafür kostet es Bandbreite und einen Puffer, der die Anzeige verzögert.
wofuer: Spiele, deren Simulation nicht deterministisch ist oder die mehr Spieler brauchen, als Lockstep verträgt.
quelle: https://gafferongames.com/post/snapshot_interpolation/
abruf: 2026-12-26
beleg: schwach
fallstricke: Im Beispiel der Quelle (10 Sendungen je Sekunde) und 2–5 % Paketverlust wählte der Autor rund 350 ms Puffer; höhere Senderate senkt ihn, braucht aber mehr Bandbreite (10 ungepackte Sendungen mit 900 Würfeln: rund 2 Megabit je Sekunde).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-09
art: erkenntnis
was: Zustands-Synchronisation lässt beide Seiten rechnen und schickt Eingaben plus Zustand; ein Prioritäten-Speicher je Objekt entscheidet, welche Objekte ins nächste Paket passen.
wofuer: Viele Objekte, begrenzte Bandbreite, keine bitgenaue Simulation.
quelle: https://gafferongames.com/post/state_synchronization/
abruf: 2026-12-26
beleg: schwach
fallstricke: Der Autor nennt das Verfahren näherungsweise und verlustbehaftet: Man sucht viel Zeit nach Abweichungen und sichtbaren Sprüngen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-10
art: erkenntnis
was: Rollback (sofort mit vermuteten fremden Eingaben weiterrechnen und bei Abweichung zurückspulen und neu rechnen) verlangt laut GGPO-Leitfaden eine voll deterministische Simulation, einen vollständig speicherbaren Spielzustand und das Rechnen eines Einzelschritts ohne Zeichnen.
wofuer: Spiele, bei denen Eingaben sofort wirken müssen; die drei Bedingungen gehören von Anfang an in die Architektur.
quelle: https://raw.githubusercontent.com/pond3r/ggpo/master/doc/DeveloperGuide.md | https://snapnet.dev/blog/netcode-architectures-part-2-rollback/
abruf: 2026-12-26
beleg: stark
fallstricke: Der nachträgliche Einbau trifft die ganze Spielschleife (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-11
art: arbeitsweg
was: GGPO bringt einen „SyncTest“-Modus mit: eine Sitzung mit einem Spieler, die Fehler im Determinismus aufdecken soll; der Leitfaden rät, ihn viel zu benutzen.
wofuer: Rollback- und Lockstep-Spiele, früh im Projekt und ohne zweiten Rechner.
quelle: https://raw.githubusercontent.com/pond3r/ggpo/master/doc/DeveloperGuide.md
abruf: 2026-12-26
beleg: stark
fallstricke: Passt zu den Wiedergabe-Tests in Thema T04 (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-12
art: werkzeug
was: GGPO ist ein SDK für Rollback-Netcode; der Bau wird laut README nur unter Windows unterstützt.
wofuer: Zwei bis wenige Spieler mit deterministischer Simulation, C/C++.
version: nicht angegeben
versionsdatum: nicht angegeben
lizenz: MIT
quelle: https://raw.githubusercontent.com/pond3r/ggpo/master/README.md | https://raw.githubusercontent.com/pond3r/ggpo/master/LICENSE | https://api.github.com/repos/pond3r/ggpo | https://api.github.com/repos/pond3r/ggpo/releases
abruf: 2026-12-26
beleg: stark
fallstricke: GitHub führt kein Release; letzter Push laut GitHub am 2024-06-26.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-13
art: werkzeug
was: GGRS ist eine Neufassung von GGPO in Rust; statt Rückruf-Funktionen liefert es eine Liste von Aufträgen, die das Spiel abarbeitet.
wofuer: Rust-Spiele mit Rollback.
version: 0.13.0
versionsdatum: 2026-06-26
lizenz: MIT OR Apache-2.0
quelle: https://crates.io/api/v1/crates/ggrs/0.13.0 | https://raw.githubusercontent.com/gschup/ggrs/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README ist der gehostete Vermittlungs-Server der Demos derzeit abgeschaltet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-14
art: werkzeug
was: netfox ist eine Addon-Sammlung für Godot 4 mit Takt, Rollback, Vorhersage mit Server-Abgleich und Interpolation.
wofuer: Godot-Spiele, die mehr als die eingebaute Replikation brauchen.
version: 1.49.12
versionsdatum: 2026-11-23
lizenz: MIT
quelle: https://api.github.com/repos/foxssake/netfox/releases/latest | https://raw.githubusercontent.com/foxssake/netfox/main/README.md | https://raw.githubusercontent.com/foxssake/netfox/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die Beispiele sind laut README gegen Godot 4.1 geschrieben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-15
art: erkenntnis
was: Auch mit autoritativem Server braucht das Spiel im Code eine klare Regel, wer was bestimmt: Godot rät, Eingaben oder Bewegungswunsch an den Server zu schicken und dort zu prüfen, statt Endpositionen der Clients zu übernehmen.
wofuer: Jedes Spiel mit Server, unabhängig von der Engine.
quelle: https://docs.godotengine.org/en/stable/tutorials/networking/high_level_multiplayer.html | https://gafferongames.com/post/what_every_programmer_needs_to_know_about_game_networking/
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Godot-Doku kostet das Server-Leistung und macht das Spiel durch die nötige Vorhersage auf dem Client aufwendiger.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-16
art: erkenntnis
was: Unreal unterscheidet Listen-Server (ein Spieler hostet und spielt mit) und Dedicated Server (läuft ohne eigenen Spieler); in beiden Fällen hält der Server den gültigen Spielzustand.
wofuer: Früh entscheiden, ob jemand aus der Runde hosten soll oder ein eigener Server läuft.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/networking-overview-for-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku nennt Listen-Server für lockere Koop- und Wettbewerbs-Spiele und Dedicated Server für dauerhaftere, sicherere oder größere.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Dienste

```spielwissen
kennung: SW-T14-17
art: erkenntnis
was: Browser geben keinen direkten Zugriff auf UDP-Verbindungen; Unity Transport weicht für WebGL auf WebSocket aus, und Godot unterstützt im Web-Export nur HTTP, WebSocket (Client) und WebRTC als Netzwege.
wofuer: Jedes Spiel, das auch im Browser laufen soll; vor Wahl der Netz-Bibliothek prüfen.
quelle: https://docs.unity3d.com/Packages/com.unity.transport@2.5/manual/websockets.html | https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Unity verbindet der WebSocket-Weg nur Unity Transport mit Unity Transport, nicht beliebige WebSocket-Server.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-18
art: erkenntnis
was: WebRTC-Datenkanäle können so eingestellt werden, dass sie ungeordnet und mit begrenzten Wiederholungen senden (`ordered`, `maxRetransmits`); ohne Angabe ist ein Kanal geordnet.
wofuer: Browser-Spiele mit schnell veraltenden Daten.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/RTCDataChannel
abruf: 2026-12-26
beleg: stark
fallstricke: Die Voreinstellung muss man für Positions-Daten bewusst ändern (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-19
art: erkenntnis
was: WebRTC stützt sich beim Verbindungsaufbau auf Hilfsdienste: STUN ermittelt die öffentliche Adresse, und wenn der Router keine direkte Verbindung zulässt, leitet ein TURN-Server den Verkehr weiter; dazu kommt in der Regel ein Signalisierungs-Server zum Austausch der Verbindungsdaten.
wofuer: Jedes Peer-to-Peer-Spiel im Browser; ganz „ohne Server“ geht es meist nicht (eigener Schluss).
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebRTC_API/Protocols | https://docs.godotengine.org/en/stable/tutorials/networking/webrtc.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laufende Kosten für TURN einplanen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-20
art: werkzeug
was: coturn ist ein freier TURN-Server.
wofuer: Eigener Relay-Dienst für WebRTC-Spiele.
version: 4.19.2
versionsdatum: 2026-11-18
lizenz: BSD-3-Klausel-Text laut LICENSE-Datei
quelle: https://github.com/coturn/coturn/releases/tag/4.19.2 | https://raw.githubusercontent.com/coturn/coturn/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Betrieb, Bandbreite und Absicherung liegen beim Betreiber (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-21
art: erkenntnis
was: WebTransport bietet im Browser über HTTP/3 sowohl zuverlässige Streams als auch unzuverlässige Datagramme; MDN führt es als „Baseline 2026“, und es geht nur über HTTPS.
wofuer: Browser-Spiele mit Server, die UDP-ähnliches Verhalten brauchen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebTransport_API | https://caniuse.com/webtransport
abruf: 2026-12-26
beleg: stark
fallstricke: Der Server muss HTTP/3 sprechen; ältere Browser fehlen, darum Verfügbarkeit bei den eigenen Zielgeräten prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-22
art: erkenntnis
was: Die WebSocket-Schnittstelle des Browsers kennt keinen Rückstau-Mechanismus: Kommen Nachrichten schneller an, als das Programm sie verarbeitet, wächst der Speicher oder die Seite reagiert nicht mehr.
wofuer: Browser-Spiele mit häufigen Zustands-Nachrichten.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API | https://www.rfc-editor.org/rfc/rfc6455.html
abruf: 2026-12-26
beleg: stark
fallstricke: WebSocket setzt auf TCP auf; zu den Folgen bei Paketverlust siehe SW-T14-41.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-23
art: werkzeug
was: Colyseus ist ein Node.js-Framework für autoritative Spiel-Server mit Räumen, Spieler-Vermittlung und automatischer Zustands-Synchronisation; der Server schickt je Takt nur geänderte Felder.
wofuer: Web- und andere Spiele mit eigenem Server in TypeScript.
version: 0.18.12
versionsdatum: 2026-11-07
lizenz: MIT
quelle: https://registry.npmjs.org/colyseus | https://docs.colyseus.io/ | https://docs.colyseus.io/state
abruf: 2026-12-26
beleg: stark
fallstricke: Für den Umstieg auf 0.18 gibt es laut Doku einen Leitfaden; Version beim Start festlegen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-24
art: werkzeug
was: Nakama ist ein freier Spiel-Backend-Server mit Konten, Speicher, Freunden, Chat, Bestenlisten, Spieler-Vermittlung und Mehrspieler; die Datenbank ist CockroachDB oder ein anderer Postgres-kompatibler Server.
wofuer: Spiele, die Konten und Vermittlung selbst betreiben wollen.
version: 3.43.1
versionsdatum: 2026-12-19
lizenz: Apache-2.0
quelle: https://api.github.com/repos/heroiclabs/nakama/releases/latest | https://raw.githubusercontent.com/heroiclabs/nakama/master/README.md | https://raw.githubusercontent.com/heroiclabs/nakama/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Autoritative Partien brauchen eigenen Server-Code (siehe SW-T14-25); Datenbank und Server müssen betrieben werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-25
art: erkenntnis
was: Nakama kennt autoritative Partien, bei denen der Server alle Spieldaten prüft und verteilt und in einem festen Takt eine Match-Schleife aufruft; die Regeln dafür schreibt man selbst.
wofuer: Wer ein Backend-Produkt wählt: prüfen, ob es nur weiterleitet oder mitrechnet.
quelle: https://heroiclabs.com/docs/nakama/concepts/multiplayer/authoritative/
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-26
art: werkzeug
was: Photon Fusion ist eine Zustands-Synchronisations-Bibliothek für Unity mit Vorhersage und Lag-Kompensation; sie kennt Dedicated Server, Client-Host und geteilte Autorität (Shared Authority).
wofuer: Unity-Spiele, die Netz-Infrastruktur mieten wollen.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: nicht erhoben
quelle: https://doc.photonengine.com/fusion/current/getting-started/fusion-intro | https://doc.photonengine.com/photon/current/pricing
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Angaben. Laut Preisseite sind 100 gleichzeitige Nutzer (CCU) für kommerzielle Nutzung frei, nur für Fusion/Quantum und eine App je Konto; die Stufe „Dev“ (20 CCU) ist nur für Entwicklung und Test.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-27
art: werkzeug
was: Netcode for GameObjects ist Unitys Netz-Paket für den GameObject-Ablauf.
wofuer: Unity-Spiele mit GameObjects.
version: 3.3.0
versionsdatum: 2026-12-13
lizenz: Unity Companion License
quelle: https://github.com/Unity-Technologies/com.unity.netcode.gameobjects/releases/tag/ngo%2F3.3.0 | https://raw.githubusercontent.com/Unity-Technologies/com.unity.netcode.gameobjects/ngo/3.3.0/com.unity.netcode.gameobjects/LICENSE.md | https://docs.unity3d.com/Packages/com.unity.netcode.gameobjects@2.0/manual/index.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Lizenz gilt für Unity-abhängige Projekte, sie ist damit keine freie Lizenz für beliebige Nutzung (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-28
art: werkzeug
was: Mirror ist eine freie Netz-Bibliothek für Unity.
wofuer: Unity-Spiele ohne Bindung an einen Mietdienst.
version: 96.11.6
versionsdatum: 2026-11-18
lizenz: MIT
quelle: https://api.github.com/repos/MirrorNetworking/Mirror/releases/latest | https://api.github.com/repos/MirrorNetworking/Mirror | https://raw.githubusercontent.com/MirrorNetworking/Mirror/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-29
art: werkzeug
was: LiteNetLib ist eine schlanke Bibliothek für zuverlässiges UDP in Mono und .NET.
wofuer: C#-Spiele, die den Transport selbst wählen.
version: 2.1.6
versionsdatum: 2026-12-22
lizenz: MIT
quelle: https://api.github.com/repos/RevenantX/LiteNetLib/releases/latest | https://raw.githubusercontent.com/RevenantX/LiteNetLib/master/LICENSE.txt | https://api.github.com/repos/RevenantX/LiteNetLib
abruf: 2026-12-26
beleg: stark
fallstricke: Kein Browser-Weg, da UDP (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-30
art: werkzeug
was: GameNetworkingSockets ist Valves Transport-Schicht für Spiele: nachrichtenweise, zuverlässig und unzuverlässig, verschlüsselt, mit NAT-Durchquerung per ICE; den Signalisierungs-Dienst schließt man selbst an.
wofuer: Native Spiele mit C++, auch ohne Steam.
version: 1.6.1
versionsdatum: 2026-10-03
lizenz: BSD-3-Clause
quelle: https://api.github.com/repos/ValveSoftware/GameNetworkingSockets/releases/latest | https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/README.md | https://raw.githubusercontent.com/ValveSoftware/GameNetworkingSockets/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die freie Fassung hat keinen Zugang zum Relay-Netz von Steam (siehe SW-T14-31).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-31
art: erkenntnis
was: Steam Datagram Relay leitet Spielverkehr über Valves Netz und verbirgt dabei IP-Adressen; Spieler anderer Plattformen dürfen es laut Valve nur unter Bedingungen nutzen, etwa wenn eine Fassung auf Steam erscheint, und ohne Zusage, dass das so bleibt oder dass alle Partner und Spiele diesen Zugang bekommen.
wofuer: Spiele mit Steam-Fassung, die plattformübergreifend spielen sollen.
quelle: https://partner.steamgames.com/doc/features/multiplayer/steamdatagramrelay | https://partner.steamgames.com/doc/api/ISteamNetworkingSockets
abruf: 2026-12-26
beleg: stark
fallstricke: Die Open-Source-Bibliothek greift nicht auf das Relay zu; einen Rückfall auf direkte Verbindung mitplanen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-32
art: werkzeug
was: Epic Online Services ist eine kostenlos angebotene Sammlung von Online-Diensten (unter anderem Lobbys), die laut Epic mit jeder Engine und auf beliebigen Stores nutzbar ist.
wofuer: Crossplay und Lobbys ohne eigenes Backend.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: nicht erhoben
quelle: https://onlineservices.epicgames.com/ | https://onlineservices.epicgames.com/multiplayer
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Aussage; Nutzungsbedingungen und die P2P-Relay-Doku wurden hier nicht gelesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-33
art: werkzeug
was: PeerJS vereinfacht Peer-to-Peer-Verbindungen über WebRTC; die Vermittlung läuft über einen PeerServer, den man auch selbst betreiben kann.
wofuer: Kleine Browser-Spiele, Prototypen.
version: 1.5.5
versionsdatum: 2025-06-07
lizenz: MIT
quelle: https://registry.npmjs.org/peerjs | https://peerjs.com/client/getting-started
abruf: 2026-12-26
beleg: stark
fallstricke: Vermittlung ist nicht Spiel-Server: Autorität und Cheat-Schutz fehlen damit (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-34
art: werkzeug
was: Trystero verbindet Browser direkt per WebRTC und nutzt für das Auffinden in der Voreinstellung vorhandene öffentliche Netze statt eines eigenen Vermittlungs-Servers.
wofuer: Prototypen und kleine Koop-Spiele ohne eigenen Server.
version: 0.27.0
versionsdatum: 2026-11-11
lizenz: MIT
quelle: https://registry.npmjs.org/trystero | https://raw.githubusercontent.com/dmotz/trystero/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Für strenge Firewalls verweist die README auf die Einrichtung von TURN-Servern; Abhängigkeit von fremden Vermittlungs-Netzen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-35
art: werkzeug
was: geckos.io bietet Client-Server-Verkehr über WebRTC mit Node.js, also UDP-ähnlich statt WebSocket.
wofuer: Browser-Spiele mit Node-Server, die Datenpakete ohne Reihenfolge-Zwang brauchen.
version: 3.1.0
versionsdatum: 2026-03-27
lizenz: BSD-3-Clause
quelle: https://registry.npmjs.org/@geckos.io%2Fserver | https://api.github.com/repos/geckosio/geckos.io
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-36
art: werkzeug
was: Agones hostet und skaliert Dedicated Game Server auf Kubernetes (Verwaltungs-System für Container).
wofuer: Viele parallele Partien auf eigener Infrastruktur.
version: 1.63.0
versionsdatum: 2026-12-17
lizenz: Apache-2.0
quelle: https://api.github.com/repos/googleforgames/agones/releases/latest | https://agones.dev/site/docs/overview/ | https://raw.githubusercontent.com/agones-dev/agones/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Setzt Kubernetes-Betrieb voraus; für kleine Spiele oft zu viel (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-37
art: werkzeug
was: Open Match ist ein freies Gerüst für Spieler-Vermittlung, bei dem die Paarungs-Regeln selbst geschrieben werden.
wofuer: Eigene Vermittlung ab größeren Spielerzahlen.
version: 1.8.1
versionsdatum: 2023-12-13
lizenz: Apache-2.0
quelle: https://api.github.com/repos/googleforgames/open-match/releases/latest | https://raw.githubusercontent.com/googleforgames/open-match/main/README.md | https://raw.githubusercontent.com/googleforgames/open-match/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Das letzte Release ist von Ende 2023; Pflegestand vor Einsatz prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-38
art: erkenntnis
was: Gehostete Server-Dienste für Spiele können wegfallen: Unity Multiplay wurde zum 1. April 2026 abgekündigt, und Hathora kündigte nach einer Übernahme durch Fireworks AI an, das Spiele-Geschäft aufzugeben und die Kunden an Nitrado zu übergeben (Ankündigung 2026).
wofuer: Vor Bindung an einen Mietdienst: Umzugsweg und eigene Server-Fassung bereithalten.
quelle: https://status.unity.com/info_notices/362941 | https://gamesbeat.com/hathora-acquired-will-exit-game-infrastructure-biz-and-hand-over-customers-to-nitrado/ | https://www.gamespress.com/Nitrado-and-Hathora-collaborate-on-customer-transition-to-GameFabric | https://docs.unity.com/en-us/multiplay-hosting | https://www.rocketscience.gg/services/hosting
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Unity-Meldung geht das Angebot als „Multiplay by Rocket Science“ weiter; https://docs.unity.com/en-us/multiplay-hosting leitet auf die Seite von Rocket Science weiter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-39
art: erkenntnis
was: Zwei weitere Miet-Angebote für Spiel-Server sind Amazon GameLift Servers (verwaltete oder eigene Flotten) und PlayFab Multiplayer Servers (Container auf Azure, mit begrenztem Gratis-Kontingent zum Testen).
wofuer: Vergleich vor der Wahl des Betriebs.
quelle: https://docs.aws.amazon.com/gameliftservers/latest/developerguide/gamelift-intro.html | https://learn.microsoft.com/en-us/gaming/playfab/multiplayer/servers/
abruf: 2026-12-26
beleg: stark
fallstricke: Preise wurden hier nicht erhoben. Die gelesene PlayFab-Seite ist laut eigenem Hinweis ein Archiv und wird nicht mehr gepflegt; sie verweist auf docs.xbox.com (dort nicht gelesen).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-40
art: erkenntnis
was: Cloudflare Durable Objects können mit ihrer Hibernation-WebSocket-API untätige WebSocket-Räume in den Ruhezustand versetzen, ohne die Verbindungen zu trennen; in der Ruhe fällt keine Laufzeit-Gebühr an.
wofuer: Rundenbasierte oder gemächliche Mehrspieler mit vielen ruhenden Räumen.
quelle: https://developers.cloudflare.com/durable-objects/best-practices/websockets/
abruf: 2026-12-26
beleg: stark
fallstricke: Der Zustand im Speicher muss nach dem Aufwachen wiederhergestellt werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Synchronität

```spielwissen
kennung: SW-T14-41
art: erkenntnis
was: TCP stellt verlorene Pakete erneut zu und liefert in Reihenfolge; bei zeitkritischen Spieldaten wartet dadurch alles Nachfolgende auf das verlorene Paket.
wofuer: Wahl des Transports.
quelle: https://gafferongames.com/post/udp_vs_tcp/
abruf: 2026-12-26
beleg: schwach
fallstricke: Für Spiele, die Wartezeit vertragen, ist der Aufwand mit UDP nicht nötig (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-42
art: erkenntnis
was: QUIC vermeidet das Blockieren zwischen verschiedenen Streams (Paketverlust bremst nur die betroffenen) und kann eine Verbindung über einen Wechsel der Netz-Adresse hinweg halten.
wofuer: Mobile Spiele mit Wechsel zwischen WLAN und Mobilfunk; Grundlage von WebTransport.
quelle: https://www.rfc-editor.org/rfc/rfc9000.html
abruf: 2026-12-26
beleg: stark
fallstricke: Innerhalb eines Streams wird weiter auf Verlorenes gewartet; der Wechsel ist erst nach bestätigtem Verbindungsaufbau erlaubt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-43
art: erkenntnis
was: Wie viel Verzögerung stört, hängt von der Art der Aktion ab: Eine Übersichtsarbeit nennt als Schwellen etwa 100 ms (Ich-Perspektive), 500 ms (Figur von außen) und 1000 ms (Überblick über viele Einheiten).
wofuer: Latenz-Ziel festlegen, bevor das Netzmodell gewählt wird.
quelle: https://web.cs.wpi.edu/~claypool/papers/precision-deadline/final.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Studie von 2006 (Claypool und Claypool, Communications of the ACM); die Grenzen hängen laut Autoren auch von Spiel und Spieler ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-44
art: arbeitsweg
was: Die Entwickler von Age of Empires spielten Befehlsverzögerung früh im Einzelspieler nach: Bis 250 ms fiel sie nicht auf, und eine gleichmäßig langsame Reaktion war besser als eine schwankende.
wofuer: Früh prüfen, wie sich das eigene Spiel mit Verzögerung anfühlt, noch ohne Netz-Code.
quelle: https://www.gamedeveloper.com/programming/1500-archers-on-a-28-8-network-programming-in-age-of-empires-and-beyond
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Zahlen gelten für Echtzeit-Strategie dieser Zeit.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-45
art: arbeitsweg
was: Unter Linux fügt `tc netem` ausgehenden Paketen Verzögerung, Schwankung, Verlust, Verdopplung und Verfälschung hinzu.
wofuer: Schlechtes Netz im Test nachstellen, auch automatisiert.
quelle: https://man7.org/linux/man-pages/man8/tc-netem.8.html
abruf: 2026-12-26
beleg: stark
fallstricke: Wirkt auf ausgehenden Verkehr; die Genauigkeit hängt an der Zeitauflösung des Kernels.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-46
art: werkzeug
was: clumsy verschlechtert unter Windows gezielt das Netz (Verzögerung, Verlust, Drosseln, Doppeln, Umsortieren, Verfälschen), ohne Änderung am Spiel und auch zwischen zwei Programmen auf demselben Rechner.
wofuer: Netz-Tests auf dem Entwickler-PC; Factorio fand damit einen Mehrspieler-Fehler.
version: 0.3
versionsdatum: 2023-10-21
lizenz: MIT
quelle: https://jagt.github.io/clumsy/ | https://api.github.com/repos/jagt/clumsy/releases/latest | https://raw.githubusercontent.com/jagt/clumsy/master/LICENSE | https://factorio.com/blog/post/fff-302
abruf: 2026-12-26
beleg: stark
fallstricke: Wirkt systemweit auf alles, was der Filter trifft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-47
art: werkzeug
was: Toxiproxy ist ein TCP-Proxy, mit dem sich Netzfehler und Verzögerungen in Tests und CI einschalten lassen.
wofuer: Tests für Verbindungen zu Backend, Datenbank oder WebSocket-Server.
version: 2.13.0
versionsdatum: 2026-10-14
lizenz: MIT
quelle: https://api.github.com/repos/shopify/toxiproxy/releases/latest | https://raw.githubusercontent.com/Shopify/toxiproxy/main/README.md | https://raw.githubusercontent.com/Shopify/toxiproxy/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Nur TCP: UDP- und WebRTC-Verkehr lässt sich damit nicht stören (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-48
art: fallstrick
was: Ein verdeckter Browser-Tab bekommt `requestAnimationFrame` meist nicht mehr, und Zeitgeber werden gedrosselt; eine Spielschleife oder ein Lebenszeichen auf dieser Basis bleibt dann stehen oder kommt spät.
wofuer: Jedes Browser-Spiel mit Netz; Tab-Wechsel im Test durchspielen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame | https://developer.chrome.com/blog/timer-throttling-in-chrome-88 | https://developer.chrome.com/blog/background_tabs
abruf: 2026-12-26
beleg: stark
fallstricke: Chrome drosselt verkettete Zeitgeber auf einen Lauf je Minute, wenn die Seite länger als 5 Minuten verdeckt und seit 30 Sekunden stumm ist, die Kette mindestens 5 Glieder hat und kein WebRTC offen ist (Stand Chrome 88).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-49
art: arbeitsweg
was: Zum Wiederverbinden hält bei Colyseus der Server den Platz per `allowReconnection` frei (für eine gesetzte Zeit, im Modus `manual` unbegrenzt), und beim automatischen Weg versucht es der Client mit wachsenden Abständen erneut.
wofuer: Jedes Mehrspieler-Spiel; Abbrüche passieren auch bei gutem Code.
quelle: https://docs.colyseus.io/room/reconnection
abruf: 2026-12-26
beleg: stark
fallstricke: Der Mechanismus ist Colyseus-eigen; bei anderen Bibliotheken prüfen, ob es ihn gibt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-50
art: arbeitsweg
was: Verbindungen beim Aufbau auf gleiche Protokoll- oder Bauteil-Version prüfen und bei Abweichung trennen; O3DE tut das von Haus aus und rät, es so zu lassen.
wofuer: Jedes Spiel, das nach dem Start Updates bekommt.
quelle: https://docs.o3de.org/docs/user-guide/networking/multiplayer/versionmismatch/
abruf: 2026-12-26
beleg: stark
fallstricke: Schon kleine Versions-Unterschiede können laut O3DE zu unerwartetem Verhalten führen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-51
art: fallstrick
was: Ein 16-Bit-Zähler für Nachrichten lief in Blightbound nach etwa einer Stunde über, und das Spiel verwarf danach alle Nachrichten; in einem früheren Spiel desselben Studios fiel das nicht auf, weil die Verbindung nach jeder Partie neu begann.
wofuer: Eigene Protokolle mit Folgenummern; lange Sitzungen testen.
quelle: https://www.gamedeveloper.com/programming/three-nasty-netcode-bugs-we-fixed-around-blightbound-s-launch
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht (2020). Das Studio sah als Versäumnis, keine automatischen Dauer-Tests für das neue Spiel gefahren zu haben, obwohl der Netz-Code wiederverwendet war.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-52
art: arbeitsweg
was: Factorio (deterministischer Lockstep) erzeugt bei einem Auseinanderlaufen (Desync) einen Bericht mit Spielzustand von Server und Client, um die Abweichung durch Vergleich zu finden.
wofuer: Lockstep- und Rollback-Spiele: diese Diagnose früh einbauen.
quelle: https://factorio.com/blog/post/fff-188
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Entwickler nennen volle Determinismus-Treue ausdrücklich nicht leicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-53
art: erkenntnis
was: Bei Age of Empires fielen abweichende Zustände als „out of sync“ auf und stoppten das Spiel, was Manipulation erschwerte; das Ausspähen verborgener Information auf dem eigenen Rechner blieb möglich, ließ sich laut den Entwicklern aber in späteren Updates recht leicht absichern.
wofuer: Lockstep-Spiele mit verdeckter Information (Sicht, Karten, Handkarten).
quelle: https://www.gamedeveloper.com/programming/1500-archers-on-a-28-8-network-programming-in-age-of-empires-and-beyond
abruf: 2026-12-26
beleg: schwach
fallstricke: Der Schluss für heutige Spiele: Was der Client rechnet, kann der Spieler sehen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T14-54
art: arbeitsweg
was: Die Netz-Schicht von Anfang an messbar machen (Zahl und Länge der Nachrichten) und nach dem Endausbau erneut prüfen; bei Age of Empires führte das zu frühe Entfernen der Messung zu Problemen.
wofuer: Jedes Mehrspieler-Spiel.
quelle: https://www.gamedeveloper.com/programming/1500-archers-on-a-28-8-network-programming-in-age-of-empires-and-beyond
abruf: 2026-12-26
beleg: schwach
fallstricke: Telemetrie im Betrieb gehört zu Thema T16.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
