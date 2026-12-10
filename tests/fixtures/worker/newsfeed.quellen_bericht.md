# W7-E2 — Anbieter-Feeds, Nachbesserung Beispiel 6

Stand/Abruf: **2026-11-15 UTC**. Alle unten genannten URLs wurden einzeln per HTTP GET abgerufen; RSS/Atom wurde aus den Antwort-Bytes mit `feedparser` geprüft (Version erkannt, kein Parsefehler). Die Eintragszahl zählt den gesamten Feed, nicht nur Kandidaten im Nachrichtenfenster. HTML mit HTTP 200 ist kein Feed.

Gesucht wurde je Anbieter nach `<Anbieter> blog changelog RSS Atom feed` (Anbieternamen wie in der Tabelle). Google-Suche lieferte nur die Consent-Seite, also keinen Suchbeleg; für die sechs Anbieter ohne Feed wurde zusätzlich Bing mit demselben Suchtext gelesen. Entscheidend sind die direkt abgerufenen Anbieter-Seiten: RSS/Atom-`link`-Elemente und Feed-Links geprüft, gefundene URLs und die unten dokumentierten Feed-Pfade einzeln abgerufen. „Kein Feed gefunden“ heißt nur: in diesen Seiten/Pfaden nicht gefunden, keine Behauptung über sämtliche Anbieter-Seiten. Keine Anmeldung, keine Schlüssel-Dateien, Web-Inhalte nur als Daten.

| Anbieter | Einzelbefund und Quellenlisten-Entscheid |
| --- | --- |
| Google | abgerufen am 2026-11-15, https://blog.google/rss/, Status HTTP 200 / RSS gültig, 20 Einträge; https://deepmind.google/blog/rss.xml, Status HTTP 200 / RSS gültig, 100 Einträge. Beide behalten. |
| OpenAI | abgerufen am 2026-11-15, https://openai.com/news/rss.xml, Status HTTP 200 / RSS gültig, 1387 Einträge. Behalten. |
| Runway | kein Feed gefunden (gesucht: `Runway blog changelog RSS Atom feed`; abgerufen am 2026-11-15: https://runwayml.com/research und https://runwayml.com/changelog sowie https://runway.com/research und https://runway.com/changelog: HTTP 200, HTML ohne RSS/Atom-Verweis; https://runwayml.com/research/rss.xml, https://runwayml.com/rss.xml und https://runway.com/rss.xml: HTTP 404). Nicht aufgenommen. |
| Luma | kein Feed gefunden (gesucht: `Luma blog changelog RSS Atom feed`; abgerufen am 2026-11-15: https://lumalabs.ai/blog → https://lumalabs.ai/news: HTTP 200, HTML ohne RSS/Atom-Verweis; https://lumalabs.ai/changelog und https://lumalabs.ai/blog/rss.xml: HTTP 200, kein RSS/Atom; https://lumalabs.ai/rss.xml: HTTP 404). Nicht aufgenommen. |
| Pika | abgerufen am 2026-11-15, https://pika.art/blog/feed.xml, Status HTTP 200 / RSS gültig, 15 Einträge. Über RSS-Verweis auf https://pika.art/blog gefunden. Neu aufgenommen. |
| Kling | kein Feed gefunden (gesucht: `Kling blog changelog RSS Atom feed`; abgerufen am 2026-11-15: https://klingai.com/blog und https://kling.ai/blog: HTTP 200, HTML ohne RSS/Atom-Verweis; https://klingai.com/rss.xml, https://klingai.com/blog/rss.xml und https://kling.ai/rss.xml: HTTP 200, kein RSS/Atom). Nicht aufgenommen. |
| Seedance | kein Feed gefunden (gesucht: `Seedance blog changelog RSS Atom feed`; abgerufen am 2026-11-15: https://seed.bytedance.com/en/blog: HTTP 200, HTML ohne RSS/Atom-Verweis; https://seed.bytedance.com/en/rss.xml und https://seed.bytedance.com/rss.xml: HTTP 200, kein RSS/Atom). Nicht aufgenommen; keine fremden Seedance-Wrapper als Anbieter ausgegeben. |
| Black Forest Labs | kein Feed gefunden (gesucht: `Black Forest Labs blog changelog RSS Atom feed`; abgerufen am 2026-11-15: https://bfl.ai/blog: HTTP 200, HTML ohne RSS/Atom-Verweis; https://bfl.ai/blog/rss.xml und https://bfl.ai/rss.xml: HTTP 404). Nicht aufgenommen. |
| MiniMax | kein Feed gefunden (gesucht: `MiniMax blog changelog RSS Atom feed`; abgerufen am 2026-11-15: https://www.minimax.io/news: HTTP 200, HTML ohne RSS/Atom-Verweis; https://www.minimax.io/news/rss.xml: HTTP 500; https://www.minimax.io/rss.xml: HTTP 200, kein RSS/Atom). Nicht aufgenommen. |
| Higgsfield | abgerufen am 2026-11-15, https://higgsfield.ai/blog/rss.xml, Status HTTP 200 / RSS gültig, 313 Einträge. Behalten. |
| fal.ai | abgerufen am 2026-11-15, https://blog.fal.ai/rss/, Status HTTP 200 / RSS gültig, 15 Einträge. RSS-Verweis auf https://blog.fal.ai/ bestätigt. Nicht leer; neuester Eintrag vom 2026-10-20, damit außerhalb des Erstfensters 2026-11-08 bis 2026-11-15. Behalten als erreichbaren Anbieter-Feed mit Einträgen; 0 Kandidaten sind kein Abruffehler und keine Garantie künftiger Aktualisierung. |
| Replicate | abgerufen am 2026-11-15, https://replicate.com/blog/rss, Status HTTP 200 / RSS gültig, 125 Einträge. Feed-Link auf https://replicate.com/blog bestätigt. Nicht leer; neuester Eintrag vom 2026-11-03, damit außerhalb des Erstfensters 2026-11-08 bis 2026-11-15. Behalten als erreichbaren Anbieter-Feed mit Einträgen; 0 Kandidaten bedeuten hier nur: kein Eintrag im Erstfenster. |
| Midjourney-Wrapper | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Midjourney-Wrapper blog changelog RSS Atom feed` und `"Midjourney" wrapper RSS`; die Treffer identifizierten keinen Wrapper-Feed). Zusätzlich https://www.imagineapi.dev/blog und https://www.imagineapi.dev/rss.xml einzeln per GET versucht: ConnectTimeout, kein Feed belegbar. Midjourneys eigener Updates-Blog ist kein Wrapper-Nachweis. Nicht aufgenommen; keine Aussage, dass sämtliche Wrapper geprüft wären. |
| Fable | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Fable blog changelog RSS Atom feed` und `"Fable" creative AI blog RSS`; überwiegend namensgleiche Spiele/Buchangebote, kein belegbarer Creative-Feed). Zusätzlich die Kandidatenpfade https://fable.app/blog, https://fable.app/rss.xml und https://fable.app/blog/rss.xml einzeln per GET versucht: ConnectionError, kein HTTP-Status/Feed belegbar. Anbieterzuordnung damit nicht gesichert; nicht aufgenommen, kein erfolgreicher Abruf behauptet. |
| Agent One | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Agent One blog changelog RSS Atom feed` und `"Agent One" creative AI blog RSS`; sachfremde Agent-Treffer, kein zuordenbarer Creative-Anbieter-Feed). Kein Anbieter-Endpunkt identifiziert, daher kein direkter Feed-Abruf möglich; nicht aufgenommen. |
| Artlist Studio | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Artlist Studio blog changelog RSS Atom feed` und `"Artlist Studio" blog RSS`; Artlist-Anbieter gefunden). Abgerufen am 2026-11-15: https://artlist.io/blog/ HTTP 200 / HTML, 0 Feed-Einträge, kein RSS/Atom-Verweis; https://artlist.io/blog/feed/ HTTP 404 / kein Feed. Nicht aufgenommen. |
| Utopai Studios | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Utopai Studios blog changelog RSS Atom feed` und `"Utopai Studios" blog RSS`; sachfremde Windows-Treffer, kein zuordenbarer Anbieter-Endpunkt). Kein direkter Feed-Abruf möglich; nicht aufgenommen, keine Vollständigkeit der Websuche behauptet. |
| Uisato Studio | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Uisato Studio blog changelog RSS Atom feed` und `"Uisato Studio" blog RSS`; sachfremde Treffer, kein zuordenbarer Anbieter-Endpunkt). Schreibweise aus Hans' Vorlage unverändert, keine stillschweigende Umdeutung; kein direkter Feed-Abruf möglich, nicht aufgenommen. |
| Sequencer.media | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Sequencer.media blog changelog RSS Atom feed` und `"Sequencer.media" blog RSS`; Treffer zu anderen Sequenzern nicht übernommen). Abgerufen am 2026-11-15: https://sequencer.media HTTP 200 / HTML, 0 Feed-Einträge, kein RSS/Atom-Verweis; https://sequencer.media/blog und https://sequencer.media/rss.xml HTTP 404 / kein Feed. Nicht aufgenommen. |
| Morphic | kein Feed gefunden (gesucht am 2026-11-15 über Bing: `Morphic blog changelog RSS Atom feed` und `"Morphic" creative AI blog RSS`; Creative-Anbieter morphic.com von gleichnamiger Suchsoftware unterschieden). Abgerufen am 2026-11-15: https://morphic.com/blog HTTP 200 / HTML, 0 Feed-Einträge, kein RSS/Atom-Verweis; https://morphic.com/rss.xml und https://morphic.com/blog/rss.xml HTTP 404 / kein Feed. Nicht aufgenommen. |
| Reddit / Product Hunt | **Product Hunt:** aufgenommen auf Hans-Entscheid 2026-11-15 ([Wortlaut am Ticket](https://github.com/Hans-Henschel/kalter-stern/issues/1902#issuecomment-6896817380)). Bedingungslage: Product-Hunt-ToS nicht lesbar (übernommener Befund aus dem Auftrag, Bedingungen hier nicht erneut gelesen); Hans' Entscheid ist keine Nutzungserlaubnis der Plattform. Nur öffentliche Feeds ohne Anmeldung, Token oder Artikel-Seitenabrufe; 70 s Mindestabstand je Host, auch vor der einmaligen Wiederholung bei 429; danach offener Fehler statt stiller Auslassung. **Reddit: entfernt am 2026-11-19 (#2585)** — Reddit hat die RSS-Feeds zum 2026-11-13 abgeschaltet. Messung 2026-11-19: `www.reddit.com/r/LocalLLaMA/.rss` und `/new/.rss` HTTP 404, `old.reddit.com` 302 auf die Anmeldung; Quellen: [techrepublic.com](https://www.techrepublic.com/article/news-reddit-rss-public-api-shutdown/), [aiweekly.co](https://aiweekly.co/alerts/reddit-to-shut-rss-feeds-nov-13-close-public-api-by-march-2027). Ein Ersatz ohne Konto wurde nicht gefunden; der frühere Entscheid vom 2026-11-15, Reddit aufzunehmen, ist damit überholt (geht in der Bilanz an Hans). |

Die acht ergänzten Vorlage-Namen wurden in dieser Nachbesserungsrunde separat gesucht (Bing, HTTP 200 je Suchanfrage); die direkten GET-Proben stehen pro Zeile. Suchtreffer waren teilweise sachfremd: das begrenzt den Nachweis, statt einen nicht identifizierten Anbieter als erfolgreich geprüft auszugeben. Bei den beiden ConnectTimeouts war die Recherche-Probe auf 45 s pro Anfrage begrenzt (Wert dieser Handprobe, nicht der Sammel-Pipeline); belegt ist nur der fehlende Abruf innerhalb dieser Grenze. Keiner der acht Namen liefert hier einen belegten erreichbaren Feed mit Einträgen, daher keine Ergänzung der JSON-Quellenliste.

## Nachbesserung Runde 2 — Bildpfad und Nachweise

`worker_newsfeed.py` liest je ausgewähltem Kandidaten die Artikel-Seite per GET und übernimmt ausschließlich das `og:image`-Metafeld als HTTPS-Hotlink; kein Bild wird heruntergeladen. Seit der unten dokumentierten Prüf-Nachbesserung sind Artikel-GETs einschließlich Redirects auf HTTPS und den effektiven Port beschränkt; erlaubt sind der Host der konfigurierten Quelle, deren `www.`-Zwilling und die Hosts aller konfigurierten Quellen, nie Hosts aus Feed-Daten; Product Hunt bleibt vollständig ohne Artikelabrufe (Reddit seit 2026-11-19 entfernt). Ohne Metafeld bleibt `bild=null`; ein Artikel-Abruffehler oder ungültiger Bild-Link bleibt als offener Fehler sichtbar, ohne den Kandidaten oder andere Quellen zu verlieren. Die bestehenden Retry-/Host-Abstandsregeln gelten auch hier, keine neue Obergrenze.

Schema-Beleg am 2026-11-15: https://ogp.me/ per GET gelesen, `<meta property="og:image" content="https://ogp.me/logo.png">` bestätigt. Echter Konsumenten-Aufruf mit `Http.get` → `feed_daten` → `artikel_bild`: Google-RSS → https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/ → `https://storage.googleapis.com/gweb-uniblog-publish-prod/images/AI_Studio_hero.width-1300.png`, Fehlerliste leer. Nur Artikel und Feed gelesen, Bild nicht abgerufen.

Beispiel 6 prüft nun den vollständigen Zehner-Release-Kreis samt URL/ID-Zuordnung und den Ausschluss sämtlicher fünf belegten Alt-Namen in allen Quellenfeldern. Der Quellen-Nachtrag prüft zusätzlich die fünf Reddit-/Product-Hunt-Feed-URLs, den Hans-Entscheid und die Bedingungslage. Attrappen-Uhr-Tests belegen 70 s je Host einschließlich Wiederholung bei 429, den Fehlerblock nach zwei Fehlversuchen und keine Artikel-Seitenabrufe für diese Quellen; sie behaupten keinen eigenen Live-Nachweis der Nutzungsbedingungen. Die Anbieter-Einzelbefunde oben bleiben unverändert.

## Abgleich mit `newsfeed.quellen.json`

Nur der belegte Pika-Feed ergänzt die Anbieter-Liste; alle bisherigen Anbieter-Feeds bleiben erreichbar und enthalten Einträge. Kein leerer Feed wurde als erfolgreiche Nachrichtenquelle ausgegeben. Pikas jüngste Einträge sind vom 2026-10-29: wie bei fal.ai/Replicate sind null Kandidaten im Erstfenster kein leerer Feed.

Zusätzlich wurden am 2026-11-15 alle bereits konfigurierten übrigen Quellen einzeln abgerufen: alle HTTP 200. Die zehn GitHub-Release-Feeds sind gültiges Atom (je 10 Einträge, `modelcontextprotocol/modelcontextprotocol` 9); Latent Space und TLDR AI sind gültiges RSS mit je 20 Einträgen. Der HN-Algolia-Endpunkt ist HTTP 200 / JSON, kein Feed; es bleibt ein Endpunkt ohne feste Suchvorgabe. Die fünf geforderten aktuellen Repo-Namen bleiben unverändert. Reddit/Product Hunt wurden anschließend auf Hans-Entscheid ergänzt (Einzelmessung unten).

Auswirkung: Die Quellenbilanz unterscheidet nun klar zwischen einem nicht gefundenen Feed, einem Abruffehler und einem erreichbaren Feed ohne aktuelle Nachrichten. Die Suche ist auf die dokumentierten Seiten/Pfade begrenzt; nicht gefundene Anbieter werden nicht als geprüft laufende Nachrichtenquellen behauptet.

## Quellen-Nachtrag auf Hans-Entscheid 2026-11-15

Echte Einzelprobe am 2026-11-15 UTC über `Http.get` → `feed_daten`, User-Agent `KS-worker-newsfeed/1.0 (RSS reader)`. Nur öffentliche Feed-GETs; keine Anmeldung, Token, Artikel-Seiten oder Bild-Downloads. Alle Antworten: HTTP 200, gültiges Atom, kein Parsefehler. Die Anzahl zählt alle Feed-Einträge, nicht nur Kandidaten im Zeitfenster.

| Feed | Abruf UTC | Status / Einträge |
| --- | --- | --- |
| https://www.producthunt.com/feed | 2026-11-15 15:28:35 | HTTP 200 / Atom / 50 |
| https://www.producthunt.com/feed?category=artificial-intelligence | 2026-11-15 15:29:45 | HTTP 200 / Atom / 50 |

Die drei Reddit-Feeds, die an dieser Stelle am 2026-11-15 mit HTTP 200 / Atom / 25 nachgewiesen waren, sind seit 2026-11-19 entfernt (Abschaltung durch Reddit, siehe Tabelle oben, #2585); ihre Zeilen stehen hier nicht mehr.

Abstand: benannte Konstante `REDDIT_ABSTAND = 70` Sekunden, Quelle Hans-Auftrag W7-E2 / Beispiel 6; Konfiguration für www- und Nicht-www-Host von Product Hunt (Reddit-Hosts seit 2026-11-19 entfernt). Gemessen wird vor jedem GET mit monotoner Uhr, auch bei Redirect und Wiederholung; verschiedene Hosts dürfen unmittelbar nacheinander laufen. `RETRIES = 1`, Quelle Plan / Hans-Auftrag: auch bei HTTP 429 genau einmal nach Host-Abstand wiederholen, danach Fehlerblock und übrige Quellen weiter verarbeiten. Keine neuen Timeout-/Anzahl-Limits. Die vorhandenen Sammel-Limits bleiben unverändert; Product Hunt macht keinen Artikelabruf, erhält aber ein Feed-Bild, wenn der Feed-Eintrag selbst eines trägt, sonst `bild=null`.

### Verifikation des Nachtrags

`python -m pytest tests/test_worker_newsfeed.py tests/test_worker_start.py -q`: **84 passed in 16.39s**. `python -m pyflakes scripts/worker_newsfeed.py tests/test_worker_newsfeed.py`: Exit 0, keine Ausgabe / kein Befund.

Echter `python scripts/worker_newsfeed.py --json`, Stand 2026-11-15T15:31:54.973320+00:00: Exit 0, 9 Repos, 219 Kandidaten, **0 offene Fehler**; `git status --porcelain` vor/nach dem Sammellauf identisch. Ohne Suchliste kein HN-Abruf. Rohausgabe temporär außerhalb des Repos, Zählung je Quelle hier:

| Quelle | Feed-Einträge gelesen | Kandidaten | Nicht gelesen (gezählter Überhang) |
| --- | ---: | ---: | ---: |
| anthropics/claude-code | 10 | 4 | 0 |
| openai/codex | 10 | 10 | 0 |
| anomalyco/opencode | 10 | 4 | 0 |
| aaif-goose/goose | 10 | 4 | 0 |
| OpenHands/OpenHands | 10 | 3 | 0 |
| google-gemini/gemini-cli | 10 | 2 | 0 |
| earendil-works/pi | 10 | 2 | 0 |
| agentclientprotocol/agent-client-protocol | 10 | 9 | 0 |
| modelcontextprotocol/modelcontextprotocol | 9 | 0 | 0 |
| a2aproject/A2A | 10 | 0 | 0 |
| Latent Space | 20 | 13 | 0 |
| TLDR AI | 20 | 5 | 0 |
| HN-Algolia | 0 (keine Suche) | 0 | 0 |
| Google | 20 | 20 | 0 |
| Google DeepMind | 100 | 6 | 0 |
| OpenAI | 1387 | 19 | 0 |
| Higgsfield | 313 | 18 | 0 |
| Pika | 15 | 0 | 0 |
| fal.ai | 15 | 0 | 0 |
| Replicate | 125 | 0 | 0 |
| Reddit LocalLLaMA | 25 | 20 | 5 |
| Reddit ClaudeAI | 25 | 20 | 5 |
| Reddit StableDiffusion | 25 | 20 | 4 |
| Product Hunt | 50 | 20 | 16 |
| Product Hunt AI | 50 | 20 | 18 |

Der Überhang zählt gültige Meldungen oberhalb des vorhandenen 20-Kandidaten-Limits, nicht alle verworfenen Datensätze. Zusätzlich außerhalb des Fensters: Reddit StableDiffusion 1, Product Hunt 14, Product Hunt AI 12. Kein Feed-Eintrag ohne Datum bei diesen fünf Quellen.

## Prüf-Nachbesserung — CLI-Nachweise und Artikel-Ursprungssperre

CWD bestätigt: `<werkstatt>/Bau_System.worktrees/1902`. Geändert: Sammelskript, dessen Tests und dieser Bericht; Quellenkonfiguration bereits vollständig, keine Änderung nötig. E3-Dateien und Plan-Papiere unverändert.

Die Tests zu Beispiel 4 prüfen Repo-Kreis und Fehlerblock nun direkt an der echten `main --json`-Ausgabe. Beispiel 7 ruft ebenfalls `main --json` auf und prüft Exit 0, zweimal 503, Fehlerblock und die erfolgreiche weitere Quelle.

Fremde Feed-Artikel dürfen kein neues Abrufziel bestimmen: `pruefe_artikel_ziel` erlaubt (seit #2585 E3) den HTTPS-Host und effektiven Port der konfigurierten Quelle, deren `www.`-Zwilling und die Hosts aller anderen Quellen aus `newsfeed.quellen.json` (als Parameter aus der geladenen Liste durchgereicht, nie aus Feed-Daten), ohne Zugangsdaten oder Subdomain-Wildcards; die Bindung an HTTPS und den effektiven Port bleibt. Zuvor bevorzugt `feed_daten` ein Bild aus dem Feed-Eintrag selbst (`media_thumbnail`, `media_content`, `enclosure` image/*, erstes `<img>`), erst ohne Feed-Bild folgt der Artikelabruf. Die Prüfung läuft vor dem Artikel-GET und in `Http.get` vor jedem Redirect-GET. Abweichende Artikel-Hosts, Loopback, private/link-local IPs, andere Ports, Zugangsdaten und fremde Redirect-Ziele sind durch Attrappen-Tests abgedeckt; ein Redirect innerhalb desselben Ursprungs bleibt möglich. Keine DNS-basierte Heuristik: die erlaubten Ursprünge stammen aus der lokalen Quellenkonfiguration, nicht aus Feed-Daten. Das Bild selbst wird weiterhin nicht abgerufen.

Sichtbare Wirkung: Ein Artikel außerhalb dieses Ursprungs bleibt als Kandidat erhalten, aber `bild=null` und ein offener Fehler erklären den ausgelassenen Bildabruf. Automatisch erlaubt wird nur der `www.`-Zwilling des Quellenhosts; weitere Aliasse werden nicht vertraut. Der echte Lauf hatte deshalb **15 offene Bild-Fehler**: 13 Latent-Space-Artikel auf `latent.space` statt des konfigurierten `www.latent.space` sowie zwei DeepMind-Artikel, deren Redirect den Ursprung verlässt. Kein Quellenabruf ausgefallen; kein Kandidat dadurch verloren. Das ist eine bewusste Einschränkung der Bildabrufe zur Behebung des Prüfeinwands, keine Behauptung eines fehlerfreien Gesamtlaufs.

Verifikation: `python -m pytest -q tests/test_worker_newsfeed.py tests/test_worker_start.py`: **99 passed in 4.47s**. `python -m pyflakes scripts/worker_newsfeed.py tests/test_worker_newsfeed.py`: Exit 0, keine Ausgabe.

Erneute echte Einzelprobe, ausschließlich öffentliche Feeds, derselbe User-Agent und dieselbe monotone Host-Abstandsmechanik:

| Feed | Abruf UTC 2026-11-15 | Status / Einträge |
| --- | --- | --- |
| Reddit LocalLLaMA | 15:52:22.473595 | HTTP 200 / gültiges Atom / 25 |
| Reddit ClaudeAI | 15:53:32.508806 | HTTP 200 / gültiges Atom / 25 |
| Reddit StableDiffusion | 15:54:42.472152 | HTTP 200 / gültiges Atom / 25 |
| Product Hunt | 15:54:44.216157 | HTTP 200 / gültiges Atom / 50 |
| Product Hunt AI | 15:55:54.216396 | HTTP 200 / gültiges Atom / 50 |

Echter `python scripts/worker_newsfeed.py --json`, Stand **2026-11-15T15:44:53.148136+00:00**: Exit 0, 9 Repos, 219 Kandidaten, 15 offene Bild-Fehler wie oben. `git status --porcelain` vor/nach dem Lauf identisch. Rohausgabe temporär außerhalb des Repos; keine Anmeldung oder Schlüssel-Datei gelesen. Zählung je Quelle:

| Quelle | Gelesen | Kandidaten | Nicht gelesen |
| --- | ---: | ---: | ---: |
| anthropics/claude-code | 10 | 4 | 0 |
| openai/codex | 10 | 10 | 0 |
| anomalyco/opencode | 10 | 4 | 0 |
| aaif-goose/goose | 10 | 4 | 0 |
| OpenHands/OpenHands | 10 | 3 | 0 |
| google-gemini/gemini-cli | 10 | 2 | 0 |
| earendil-works/pi | 10 | 2 | 0 |
| agentclientprotocol/agent-client-protocol | 10 | 9 | 0 |
| modelcontextprotocol/modelcontextprotocol | 9 | 0 | 0 |
| a2aproject/A2A | 10 | 0 | 0 |
| Latent Space | 20 | 13 | 0 |
| TLDR AI | 20 | 5 | 0 |
| HN-Algolia (ohne Suchliste kein Abruf) | 0 | 0 | 0 |
| Google | 20 | 20 | 0 |
| Google DeepMind | 100 | 6 | 0 |
| OpenAI | 1387 | 19 | 0 |
| Higgsfield | 313 | 18 | 0 |
| Pika | 15 | 0 | 0 |
| fal.ai | 15 | 0 | 0 |
| Replicate | 125 | 0 | 0 |
| Reddit LocalLLaMA | 25 | 20 | 4 |
| Reddit ClaudeAI | 25 | 20 | 5 |
| Reddit StableDiffusion | 25 | 20 | 5 |
| Product Hunt | 50 | 20 | 16 |
| Product Hunt AI | 50 | 20 | 18 |

## Prüf-Nachbesserung Runde 2 — vollständige Nachweis-Zuordnung

Die folgende Tabelle ordnet die oben dokumentierten echten Einzelabrufe vom 2026-11-15 jeder konfigurierten Feed-URL eindeutig zu. Sie ist ein strukturierter Nachtrag aus diesen Messungen, keine neue Live-Messung. HN-Algolia ist ein JSON-Suchendpunkt und kein RSS-/Atom-Feed; ohne Suchliste erfolgt kein Abruf.

| Feed-URL | Abrufdatum UTC | Status | Format | Einträge |
| --- | --- | --- | --- | ---: |
| https://github.com/anthropics/claude-code/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/openai/codex/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/anomalyco/opencode/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/aaif-goose/goose/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/OpenHands/OpenHands/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/google-gemini/gemini-cli/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/earendil-works/pi/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/agentclientprotocol/agent-client-protocol/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://github.com/modelcontextprotocol/modelcontextprotocol/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 9 |
| https://github.com/a2aproject/A2A/releases.atom | 2026-11-15 | HTTP 200 | Atom gültig | 10 |
| https://www.latent.space/feed | 2026-11-15 | HTTP 200 | RSS gültig | 20 |
| https://tldr.tech/api/rss/ai | 2026-11-15 | HTTP 200 | RSS gültig | 20 |
| https://blog.google/rss/ | 2026-11-15 | HTTP 200 | RSS gültig | 20 |
| https://deepmind.google/blog/rss.xml | 2026-11-15 | HTTP 200 | RSS gültig | 100 |
| https://openai.com/news/rss.xml | 2026-11-15 | HTTP 200 | RSS gültig | 1387 |
| https://higgsfield.ai/blog/rss.xml | 2026-11-15 | HTTP 200 | RSS gültig | 313 |
| https://pika.art/blog/feed.xml | 2026-11-15 | HTTP 200 | RSS gültig | 15 |
| https://blog.fal.ai/rss/ | 2026-11-15 | HTTP 200 | RSS gültig | 15 |
| https://replicate.com/blog/rss | 2026-11-15 | HTTP 200 | RSS gültig | 125 |
| https://www.producthunt.com/feed | 2026-11-15 | HTTP 200 | Atom gültig | 50 |
| https://www.producthunt.com/feed?category=artificial-intelligence | 2026-11-15 | HTTP 200 | Atom gültig | 50 |

`test_6_anbieterbilanz_und_alle_feed_urls_belegt` verlangt alle 20 benannten Bild-/Video-/Creative-Anbieter mit Einzelbefund (datierter erfolgreicher Feed-Abruf oder „kein Feed gefunden“) und für jede konfigurierte Feed-URL genau einen datierten HTTP-200-Nachweis mit gültigem RSS/Atom und Eintragszahl. Negative Proben entfernen eine Anbieterzeile, entleeren ihren Befund, ergänzen eine unbelegte Feed-URL, entfernen einen URL-Nachweis oder ersetzen HTTP 200 durch HTTP 503; jede dieser Lücken muss den Test scheitern lassen. Die Prüfung vergleicht dokumentierte Nachweise, sie ersetzt keine Live-Erreichbarkeitsmessung.

Verifikation dieser Nachbesserung: `python -m pytest tests/test_worker_newsfeed.py tests/test_worker_start.py -q`: **105 passed in 3.62s**. `python -m pyflakes scripts/worker_newsfeed.py tests/test_worker_newsfeed.py` und `git diff --check`: jeweils Exit 0, keine Ausgabe. Keine erneuten Netzabrufe in dieser reinen Test-/Nachweis-Nachbesserung; die echten Feed- und `--json`-Läufe samt Zählungen stehen oben.
