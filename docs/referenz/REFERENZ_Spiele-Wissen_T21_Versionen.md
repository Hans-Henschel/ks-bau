> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T21: Versions-Pflege

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Pins, Lockfiles, Update-Werkzeuge, Lebensende von Versionen.

**Suchbegriffe (2026-12-26):** npm save-exact package-lock npm ci | engines field packageManager corepack | Unity ProjectVersion.txt packages-lock.json | Godot version pinning project upgrade | Git LFS game assets | Renovate vs Dependabot | minimum release age supply chain npm | Node.js release schedule end of life | endoflife.date API | Unity LTS end of support | Godot support policy | Unity 6.7 LTS release December 2026 long-term support

Wie Versionen festgehalten und aktuell gehalten werden.

## Pins

```spielwissen
kennung: SW-T21-01
art: arbeitsweg
was: Werkzeug-Versionen einfrieren: je Werkzeug Wert und Messbefehl maschinenlesbar ablegen und per Prüfbefehl gegen den Rechner vergleichen; nicht Messbares steht mit Grund als „nicht messbar“.
wofuer: Spiele, deren Ergebnisse von Werkzeug- und Rechnerständen abhängen.
quelle: https://mise.jdx.dev/dev-tools/mise-lock.html (trägt nur das maschinenlesbare Festhalten der Versionen) | eigene Erfahrung, nicht öffentlich
abruf: 2026-12-29
beleg: schwach
fallstricke: Ein Betriebssystem-Update ändert den Stand und verlangt eine neue Fassung.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T21-03
art: arbeitsweg
was: npm schreibt Abhängigkeiten ohne Zusatz-Einstellung als Bereich mit „^“ in die package.json (erlaubt Minor-Updates, also neue Funktions-Versionen); mit der Einstellung save-exact wird die genaue Version eingetragen.
wofuer: Web-Spiele und Werkzeug-Skripte mit npm.
quelle: https://docs.npmjs.com/cli/v12/using-npm/config | https://docs.renovatebot.com/dependency-pinning/
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für das, was beim Speichern in die package.json geschrieben wird; was Pakete selbst nachziehen, hält erst das Lockfile fest (siehe Unterthema Lockfiles).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-04
art: fallstrick
was: Das Feld engines in der package.json (verlangte Node- oder npm-Version) ist nur ein Hinweis, solange engine-strict nicht gesetzt ist; devEngines prüft dagegen vor install, ci und run und bricht ohne Angabe von onFail mit Fehler ab.
wofuer: Projekte, die auf mehreren Rechnern oder von mehreren Helfern gebaut werden.
quelle: https://docs.npmjs.com/cli/v12/configuring-npm/package-json
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne engine-strict ist engines laut npm nur beratend und führt nur zu Warnungen, wenn das Paket als Abhängigkeit installiert wird.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-05
art: werkzeug
was: Corepack liest das Feld packageManager in der package.json (Paketmanager mit genauer Version, wahlweise mit Prüfsumme) und stellt Yarn oder pnpm in dieser Version bereit (nach „corepack enable“).
wofuer: JavaScript-Spiele, die den Paketmanager selbst festhalten wollen.
version: 0.37.0
versionsdatum: 2026-12-05
lizenz: MIT
quelle: https://raw.githubusercontent.com/nodejs/corepack/main/README.md | https://registry.npmjs.org/corepack
abruf: 2026-12-26
beleg: stark
fallstricke: Corepack liegt Node.js nur bis vor Version 25 bei; ab Node 25 muss es eigens installiert werden (eigener Schluss aus der Angabe „bis ausschließlich 25.0.0“).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-06
art: werkzeug
was: Eine Datei .nvmrc im Projekt nennt die Node-Version, die der Versionsverwalter nvm dort verwendet; die GitHub-Action setup-node kann dieselbe Datei über node-version-file lesen.
wofuer: Gleiche Node-Version auf Entwickler-Rechner und Prüf-Rechner.
version: 0.42.0
versionsdatum: 2026-12-12
lizenz: MIT
quelle: https://raw.githubusercontent.com/nvm-sh/nvm/master/README.md | https://raw.githubusercontent.com/actions/setup-node/main/README.md | https://github.com/nvm-sh/nvm/releases/tag/v0.42.0 | https://raw.githubusercontent.com/nvm-sh/nvm/master/LICENSE.md
abruf: 2026-12-26
beleg: stark
fallstricke: Sind in setup-node node-version und node-version-file gesetzt, gewinnt node-version.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-07
art: arbeitsweg
was: GitHub nennt als stärksten Schutz für fremde Actions (Bausteine der Prüf-Läufe) eine Sperrdatei (Lockfile) der Workflows; wo sie nicht möglich ist, rät GitHub, auf die volle Commit-Kennung festzulegen, denn ein Tag kann verschoben oder gelöscht werden.
wofuer: Spiele mit automatischen Prüf- oder Bau-Läufen auf GitHub.
quelle: https://docs.github.com/en/actions/reference/security/secure-use
abruf: 2026-12-26
beleg: stark
fallstricke: Die Kennung muss aus dem Original-Repository der Action stammen, nicht aus einer Kopie (Fork).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-08
art: erkenntnis
was: Godot rät in seiner Upgrade-Anleitung allgemein davon ab, ein laufendes Projekt auf eine neue Hauptversion zu heben; zwischen Neben- und Patch-Versionen wird Verträglichkeit angenommen.
wofuer: Godot-Projekte: die Hauptversion zu Beginn festlegen.
quelle: https://docs.godotengine.org/en/stable/tutorials/migrating/index.html | https://docs.godotengine.org/en/stable/about/release_policy.html
abruf: 2026-12-26
beleg: stark
fallstricke: Auch Neben-Versionen haben eine Liste brechender Änderungen (Beispiel 4.4 auf 4.5: https://docs.godotengine.org/en/stable/tutorials/migrating/upgrading_to_godot_4.5.html).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-09
art: erkenntnis
was: Unity-Projekte halten die Editor-Version in ProjectSettings/ProjectVersion.txt fest (zwei Angaben, mit und ohne Revision); Renovate kann beide gemeinsam anheben.
wofuer: Unity-Spiele: die Datei gehört in die Versionsverwaltung (eigener Schluss).
quelle: https://docs.renovatebot.com/modules/manager/unity3d/
abruf: 2026-12-26
beleg: mittel
fallstricke: Belegt aus der Renovate-Doku, nicht aus der Unity-Doku.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-10
art: arbeitsweg
was: Git LFS legt statt der großen Datei eine kleine Zeiger-Datei mit Prüfsumme ins Repository; Godot rät, LFS vor dem ersten Commit von Dateien einzurichten.
wofuer: Spiele mit großen Bildern, Modellen oder Ton im Repository.
quelle: https://raw.githubusercontent.com/git-lfs/git-lfs/main/docs/spec.md | https://docs.godotengine.org/en/stable/tutorials/best_practices/version_control_systems.html
abruf: 2026-12-26
beleg: stark
fallstricke: Schon eingecheckte Dateien erfasst „git lfs track“ nicht rückwirkend; „git lfs migrate import“ (ohne „--no-rewrite“) schreibt die Geschichte um und verlangt danach ein erzwungenes Hochladen; mit „--no-rewrite“ entsteht stattdessen ein neuer Commit (https://raw.githubusercontent.com/git-lfs/git-lfs/main/docs/man/git-lfs-migrate.adoc).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-11
art: fallstrick
was: Bei GitHub ist Git LFS nach Verbrauch bezahlt: Ist das Freikontingent für Speicher oder Datenverkehr überschritten und das Budget auf 0 gesetzt, ist LFS bis zum Monatsende gesperrt; jede geänderte Fassung einer Datei zählt als ganze Datei zum Speicher.
wofuer: Spiele mit oft geänderten großen Dateien.
quelle: https://docs.github.com/en/billing/concepts/product-billing/git-lfs
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne LFS weist GitHub Dateien über 100 MiB ab (https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github). Freikontingent je Abrechnungszeitraum: GitHub Free und Pro je 10 GiB Speicher und 10 GiB Bandbreite, Team und Enterprise Cloud je 250 GiB Speicher und 250 GiB Bandbreite.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Lockfiles

```spielwissen
kennung: SW-T21-12
art: arbeitsweg
was: package-lock.json beschreibt den genau installierten Abhängigkeits-Baum und ist laut npm dafür gedacht, ins Repository eingecheckt zu werden.
wofuer: Jedes Spiel mit npm: gleiche Pakete bei allen und im Prüf-Lauf.
quelle: https://docs.npmjs.com/cli/v12/configuring-npm/package-lock-json | https://docs.npmjs.com/cli/v12/configuring-npm/package-json
abruf: 2026-12-26
beleg: stark
fallstricke: package-lock.json wird nie in ein veröffentlichtes npm-Paket aufgenommen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-13
art: arbeitsweg
was: „npm ci“ installiert streng nach dem Lockfile: Es bricht ab, wenn package.json und Lockfile nicht zusammenpassen, ändert keine der beiden Dateien und löscht ein vorhandenes node_modules vorher.
wofuer: Prüf- und Bau-Läufe.
quelle: https://docs.npmjs.com/cli/v12/commands/npm-ci
abruf: 2026-12-26
beleg: stark
fallstricke: Wurde das Lockfile mit Schaltern wie --legacy-peer-deps erzeugt, braucht npm ci dieselben Schalter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-14
art: erkenntnis
was: Renovate empfiehlt für Anwendungen, die nicht von anderen Paketen eingebunden werden, feste Versionen in der package.json und zusätzlich ein Lockfile (hält auch indirekte Abhängigkeiten fest); Browser-Bibliotheken, die andere einbinden, sollen für ihre Abhängigkeiten bei Bereichen bleiben.
wofuer: Entscheidung „Bereich oder feste Version“ zu Projektbeginn.
quelle: https://docs.renovatebot.com/dependency-pinning/
abruf: 2026-12-26
beleg: mittel
fallstricke: Feste Versionen schützen nur die direkten Abhängigkeiten; Anbieter-Doku eines Update-Werkzeugs, „It is your choice“ steht dort ausdrücklich.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-15
art: arbeitsweg
was: Der Unity Package Manager speichert das Ergebnis seiner Auflösung in Packages/packages-lock.json und hält Pakete auf dem dort vermerkten Stand, solange dieser die verlangten Versionen erfüllt; das Lockfile ist standardmäßig eingeschaltet (enableLockFile) und gehört laut Unity in die Versionsverwaltung.
wofuer: Unity-Spiele mit Paketen.
quelle: https://docs.unity.com/en-us/engine/6000.0/manual/packages-list/dependencies-lp/upm-conflicts-auto | https://docs.unity.com/en-us/engine/6000.0/manual/packages-list/managing-packages-manifest/upm-manifest-prj | https://docs.unity.com/en-us/engine/6000.7/manual/packages-list/dependencies-lp/upm-conflicts-auto
abruf: 2026-12-26
beleg: stark
fallstricke: Nicht von Hand ändern, Unity überschreibt die Datei; Änderungen am Manifest können eine Neu-Auflösung auslösen. Gelesen ist die Doku zu Unity 6.0 und 6.7.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Update-Werkzeuge

```spielwissen
kennung: SW-T21-02
art: erkenntnis
was: Kandidaten für automatische Updates: Renovate (selbst gehostet oder Mend-App, AGPL-3.0-only) und Dependabot (GitHub, dependabot.yml, npm unterstützt, Standard-Wartezeit 3 Tage).
wofuer: Versions-Pflege von Spiel-Projekten.
quelle: https://docs.renovatebot.com | https://docs.github.com/en/code-security/dependabot/dependabot-version-updates/about-dependabot-version-updates | https://docs.github.com/en/code-security/dependabot/ecosystems-supported-by-dependabot/supported-ecosystems-and-repositories
abruf: 2026-12-29
beleg: stark
fallstricke: Nur benannt, nicht verglichen und nicht auf Eignung geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T21-16
art: werkzeug
was: Renovate öffnet Änderungs-Vorschläge (Pull Requests) für neue Versionen; es läuft auf mehreren Plattformen (u. a. GitHub, GitLab, Azure), braucht auf GitHub eine App oder Selbstbetrieb und führt eine Übersichts-Seite (Dependency Dashboard).
wofuer: Versions-Pflege von Spiel-Projekten; kennt auch Unity (ProjectVersion.txt) und nvm.
version: 45.54.2
versionsdatum: 2026-12-26
lizenz: AGPL-3.0-only
quelle: https://docs.renovatebot.com/bot-comparison/ | https://docs.renovatebot.com/modules/manager/ | https://registry.npmjs.org/renovate | https://docs.renovatebot.com/modules/manager/unity3d/
abruf: 2026-12-26
beleg: mittel
fallstricke: Der Vergleich stammt von Renovate selbst. Ein Godot-Verwalter steht nicht in der Verwalter-Liste (gelesen 2026-12-26).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-17
art: werkzeug
was: Dependabot ist in GitHub eingebaut; Versions-Updates schaltet man durch eine Datei dependabot.yml ein, Sicherheits-Updates (bei bekannten Lücken) sind eine eigene Art.
wofuer: Versions-Pflege von Spiel-Projekten auf GitHub.
version: 0.409.0 (dependabot-core)
versionsdatum: 2026-12-14
lizenz: MIT
quelle: https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-version-updates | https://docs.github.com/en/code-security/reference/supply-chain-security/supported-ecosystems-and-repositories | https://github.com/dependabot/dependabot-core/releases | https://docs.renovatebot.com/bot-comparison/ | https://raw.githubusercontent.com/dependabot/dependabot-core/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: In der Liste der unterstützten Ökosysteme stehen weder Godot noch Unity (gelesen 2026-12-26).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-18
art: werkzeug
was: npm-check-updates hebt die Versionen in der package.json auf den neuesten Stand, ohne die bisherigen Grenzen zu beachten; „ncu -u“ schreibt die Datei um.
wofuer: Gelegentliches Aktualisieren von Hand ohne Dienst.
version: 23.1.1
versionsdatum: 2026-10-10
lizenz: Apache-2.0
quelle: https://raw.githubusercontent.com/raineorshine/npm-check-updates/main/README.md | https://registry.npmjs.org/npm-check-updates
abruf: 2026-12-26
beleg: stark
fallstricke: Schlägt auch Hauptversions-Sprünge vor.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-19
art: arbeitsweg
was: Eine Wartezeit für frisch veröffentlichte Pakete (Schutz vor vergifteten Versionen in der Lieferkette) lässt sich in npm mit min-release-age in Tagen setzen; Standard ist keine Wartezeit.
wofuer: Jedes Spiel mit npm-Paketen.
quelle: https://docs.npmjs.com/cli/v12/using-npm/config | https://raw.githubusercontent.com/pnpm/pnpm.io/main/docs/settings/dependency-resolution.md
abruf: 2026-12-26
beleg: stark
fallstricke: Eine zu junge Sicherheits-Korrektur wird dann auch von „npm audit fix“ nicht installiert; Ausnahmen gehen über min-release-age-exclude.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-20
art: werkzeug
was: pnpm wartet standardmäßig 1440 Minuten (ein Tag), bevor es eine neu veröffentlichte Version installiert (minimumReleaseAge), auch bei indirekten Abhängigkeiten; bei dieser Vorgabe nimmt pnpm aber eine jüngere Version, wenn im verlangten Bereich keine alt genug ist (streng erst mit minimumReleaseAgeStrict oder selbst gesetztem Wert).
wofuer: Spiele, die pnpm statt npm nutzen.
version: 12.31.0
versionsdatum: 2026-12-25
lizenz: MIT
quelle: https://raw.githubusercontent.com/pnpm/pnpm.io/main/docs/settings/dependency-resolution.md | https://registry.npmjs.org/pnpm | https://docs.npmjs.com/cli/v12/using-npm/config
abruf: 2026-12-26
beleg: stark
fallstricke: Die Vorgaben der Paketmanager unterscheiden sich (npm: keine, pnpm: ein Tag).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-21
art: fallstrick
was: Bei Dependabot und Renovate gilt die Wartezeit in der Vorgabe nicht für Sicherheits-Updates: Dependabots Standard-Wartezeit von 3 Tagen und seine cooldown-Einstellung betreffen nur Versions-Updates, und auch Renovate übergeht minimumReleaseAge bei Sicherheits-Updates.
wofuer: Wer sich auf die Wartezeit als Schutz verlässt.
quelle: https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference | https://docs.renovatebot.com/key-concepts/minimum-release-age/ | https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-version-updates
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Renovate wendet der Paketmanager beim Aktualisieren des Lockfiles seine eigene Wartezeit trotzdem an; ist die korrigierte Version jünger, schlägt das Lockfile-Update fehl, sofern keine Ausnahme greift.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Lebensende von Versionen

```spielwissen
kennung: SW-T21-22
art: erkenntnis
was: Node.js 24 (Wartungs-Phase) endet am 2028-04-30, Node.js 22 am 2027-04-30, Node.js 26 (aktive Langzeit-Pflege) am 2029-04-30; Node.js 20 ist seit 2026-04-30 und 25 seit 2026-06-01 ohne Pflege.
wofuer: Wahl der Node-Version für Bau-Werkzeuge und Spiel-Server.
quelle: https://raw.githubusercontent.com/nodejs/Release/main/schedule.json | https://raw.githubusercontent.com/nodejs/Release/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Termine können sich ändern. Nach dem Ende gibt es auch keine Sicherheits-Korrekturen mehr (https://nodejs.org/en/about/eol).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-23
art: erkenntnis
was: Ab Version 27 erscheint von Node.js nur noch eine Hauptversion im Jahr, jede wird Langzeit-Version (LTS), mit 36 Monaten Pflege ab der ersten Current-Ausgabe.
wofuer: Planung von Upgrades bei Spielen mit langer Laufzeit.
quelle: https://nodejs.org/en/blog/announcements/evolving-the-nodejs-release-schedule
abruf: 2026-12-26
beleg: stark
fallstricke: Die alte Regel „nur gerade Nummern werden LTS“ gilt nur bis Version 26.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-24
art: erkenntnis
was: Unity pflegt eine LTS-Version (Langzeit-Version) zwei Jahre lang, mit einem weiteren Jahr für Enterprise- und Industry-Kunden; eine Update-Version nur bis zur nächsten.
wofuer: Wahl der Unity-Version zu Projektbeginn.
quelle: https://unity.com/releases/unity-6/support | https://unity.com/blog/unity-6.7-lts-is-now-available
abruf: 2026-12-26
beleg: stark
fallstricke: Widerspruch am Abruftag: Die Support-Seite nennt noch 6.3 als neueste LTS (bis Dezember 2027; 6.0 bis Oktober 2026), der Unity-Blog meldet schon 6.7 LTS.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-25
art: erkenntnis
was: Godot bietet keine LTS-Versionen; ein Neben-Stand wird mindestens gepflegt, bis der nächste erschienen ist und seine erste Korrektur-Ausgabe hat, danach nach Bedarf; Godot rät, Patch-Versionen bald zu übernehmen.
wofuer: Godot-Spiele: Upgrades einplanen statt auf einer alten Version zu bleiben.
quelle: https://docs.godotengine.org/en/stable/about/release_policy.html
abruf: 2026-12-26
beleg: stark
fallstricke: Am Abruftag: 4.8 und 4.7 mit Fehler-, Sicherheits- und Plattform-Korrekturen, 4.6 nur Sicherheit und Plattform, 4.5 und älter in der 4er-Reihe ohne Pflege.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-26
art: arbeitsweg
was: Unity rät, vor einem Versions-Upgrade das Projekt zu sichern, am besten über die Versionsverwaltung; wer von Hand kopiert, kann den Ordner Library weglassen, weil Unity ihn neu erzeugt.
wofuer: Jedes Engine-Upgrade; der Gedanke „erst sichern, dann heben“ gilt auch ohne Unity (eigener Schluss).
quelle: https://docs.unity.com/en-us/engine/6000.0/manual/upgrade-guides/upgrade-project
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T21-27
art: werkzeug
was: endoflife.date sammelt Ende-Termine vieler Produkte (darunter Node.js, Godot, Unity) und liefert sie als JSON über eine Schnittstelle (/api/v1/products/<name>), die ein Prüf-Lauf abfragen kann.
wofuer: Automatische Warnung, wenn eine genutzte Version das Ende erreicht.
version: Schnittstelle v1, Schema 1.2.1
versionsdatum: nicht erhoben
lizenz: MIT
quelle: https://endoflife.date/api/v1/products/nodejs | https://endoflife.date/docs/api/v1/ | https://raw.githubusercontent.com/endoflife-date/endoflife.date/master/README.md | https://endoflife.date/api/v1/products/godot | https://endoflife.date/api/v1/products/unity
abruf: 2026-12-26
beleg: mittel
fallstricke: Sammlung aus zweiter Hand, keine Hersteller-Angabe; vor einer Entscheidung beim Hersteller nachsehen. Die Schnittstelle ist laut Projekt noch Beta und kann sich brechend ändern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Kopplung postprocessing an three: SW-T05-04.
- rapier nur über npm: SW-T05-05.
