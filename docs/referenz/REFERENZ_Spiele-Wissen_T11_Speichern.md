> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T11: Speichern und Einstellungen

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Spielstand-Formate, Versionierung von Spielständen, Einstellungs-Muster.

**Suchbegriffe (2026-12-26):** `IndexedDB vs localStorage limits games storage quota eviction MDN` | `WebKit Safari 7 day cap script-writable storage` | `Godot docs saving games JSON resources security arbitrary code execution` | `Unity persistentDataPath JsonUtility BinaryFormatter security save data` | `Unreal Engine saving and loading your game SaveGame object versioning` | `save file versioning migration games schema evolution protobuf flatbuffers` | `atomic write rename save file corruption fsync game saves` | `Steam Cloud Auto-Cloud Steamworks documentation save files cross-platform` | `game settings PlayerPrefs Godot ConfigFile XDG base directory AppData Known Folders` | `Godot resource save file malicious code execution .tres loading official issue` | `game lost player save files postmortem patch corrupted saves backup lesson`

Spielstände und Einstellungen.

## Spielstand-Formate

```spielwissen
kennung: SW-T11-01
art: luecke
was: Eigene Erprobung einer Spielstand-Speicherung fehlt noch; gesucht mit ⟨localStorage, sessionStorage, indexedDB⟩ in einem eigenen Spiel, nichts gefunden. Belegte Wege stehen in den übrigen Einträgen dieses Themas.
wofuer: Jedes Spiel mit Fortschritt.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T11-03
art: erkenntnis
was: In Browsern fasst Web Storage (`localStorage` und `sessionStorage`, einfache Schlüssel-Text-Speicher) laut MDN höchstens 5 MiB je Art und Herkunft (Origin: Protokoll, Rechnername, Port); für IndexedDB (Datenbank im Browser) gelten weit größere, je Browser verschiedene Grenzen.
wofuer: Web-Spiele: Wahl des Speicherorts für Spielstände.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/storage_api/storage_quotas_and_eviction_criteria/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ist die Grenze erreicht, wirft der Browser `QuotaExceededError`, den das Spiel abfangen sollte; im privaten Modus können andere Grenzen gelten, und die Daten werden meist am Ende gelöscht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-04
art: fallstrick
was: `localStorage` arbeitet synchron, hält also den übrigen JavaScript-Code an, bis Lesen oder Schreiben fertig ist; MDN nennt IndexedDB als Alternative für größere Datenmengen.
wofuer: Web-Spiele, die während des Spiels speichern.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/web_storage_api/index.md | https://web.dev/articles/storage-for-the-web
abruf: 2026-12-26
beleg: stark
fallstricke: web.dev sagt zudem, dass `localStorage` nur Zeichenketten fasst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-05
art: fallstrick
was: Browser dürfen die gespeicherten Daten einer Herkunft im Vorgabe-Modus („best effort“) bei Platzmangel ohne Rückfrage löschen, und dann alles zusammen; `navigator.storage.persist()` bittet um dauerhafte Speicherung, der Browser muss die Bitte nicht erfüllen.
wofuer: Web-Spiele mit Fortschritt, der nur im Browser liegt.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/storage_api/storage_quotas_and_eviction_criteria/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/storagemanager/persist/index.md | https://web.dev/articles/persistent-storage | https://webkit.org/blog/14403/updates-to-storage-policy/
abruf: 2026-12-26
beleg: stark
fallstricke: Firefox fragt den Nutzer, Chrome entscheidet ohne Rückfrage nach eigenen Regeln (etwa wie oft die Seite besucht wird), WebKit nach Merkmalen wie „vom Home-Bildschirm geöffnet“.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-06
art: fallstrick
was: Safari löscht bei eingeschaltetem Tracking-Schutz die per Skript geschriebenen Daten einer Seite (darunter IndexedDB und `localStorage`), wenn in den letzten sieben Tagen der Safari-Nutzung keine Bedienung auf der Seite stattfand.
wofuer: Web-Spiele, zu denen Spieler nach längerer Pause zurückkehren.
quelle: https://webkit.org/blog/10218/full-third-party-cookie-blocking-and-more/ | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/storage_api/storage_quotas_and_eviction_criteria/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Gezählt werden Tage mit Safari-Nutzung, nicht Kalendertage; Web-Apps auf dem Home-Bildschirm haben laut WebKit (Beitrag von 2020) einen eigenen Zähler.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-07
art: fallstrick
was: Alle Seiten derselben Herkunft teilen sich Speicher-Grenze und Löschung, auch wenn unter einer Herkunft mehrere Websites laufen.
wofuer: Web-Spiele, die mit anderen Spielen unter derselben Adresse liegen.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/storage_api/storage_quotas_and_eviction_criteria/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ein eigenes Präfix je Spiel für Schlüssel und Datenbank-Namen vermeidet Namens-Zusammenstöße (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-08
art: fallstrick
was: Unity legt im Web `Application.persistentDataPath` in IndexedDB ab, in einem Pfad, der aus der Adresse des Ordners mit der Webseite berechnet wird.
wofuer: Unity-Spiele im Browser.
quelle: https://docs.unity3d.com/ScriptReference/Application-persistentDataPath.html
abruf: 2026-12-26
beleg: stark
fallstricke: Zieht das Spiel in einen anderen Adress-Ordner um, ändert sich der Pfad; alte Spielstände werden dann dort nicht gefunden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-09
art: fallstrick
was: Emscripten (Übersetzer von C/C++ nach WebAssembly) hält Dateien standardmäßig nur im Arbeitsspeicher; auch beim Dateisystem IDBFS landen sie erst durch `FS.syncfs()` oder die Option `autoPersist` in IndexedDB.
wofuer: Web-Spiele aus C oder C++.
quelle: https://emscripten.org/docs/api_reference/Filesystem-API.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne diesen Abgleich ist der Spielstand nach dem Neuladen der Seite weg.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-10
art: fallstrick
was: Im Godot-Web-Export braucht dauerhaftes Speichern in `user://` erlaubte Cookies beziehungsweise IndexedDB; privates Surfen verhindert es, und die Prüfung `OS.is_userfs_persistent()` kann fälschlich „ja“ melden.
wofuer: Godot-Spiele im Browser.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/export/exporting_for_web.rst
abruf: 2026-12-26
beleg: stark
fallstricke: In einem eingebetteten Rahmen (iframe) müssen laut Doku auch Dritt-Cookies erlaubt sein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-11
art: werkzeug
was: idb ist eine kleine Hülle um IndexedDB, die deren Schnittstelle weitgehend nachbildet und Anfragen als Promises (Versprechen auf ein späteres Ergebnis) liefert.
wofuer: Web-Spiele, die IndexedDB selbst verwenden wollen.
version: 8.0.4
versionsdatum: 2026-10-06
lizenz: ISC
quelle: https://registry.npmjs.org/idb | https://raw.githubusercontent.com/jakearchibald/idb/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-12
art: werkzeug
was: idb-keyval ist ein einfacher Schlüssel-Wert-Speicher auf IndexedDB mit Promises.
wofuer: Web-Spiele, denen Ablegen und Holen unter einem Schlüssel reicht.
version: 6.3.0
versionsdatum: 2026-07-08
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/idb-keyval | https://raw.githubusercontent.com/jakearchibald/idb-keyval/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README ist es nur ein Schlüssel-Wert-Speicher; für Durchlaufen und Indizes verweist es auf idb.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-13
art: werkzeug
was: localForage bietet eine Schnittstelle wie `localStorage`, aber asynchron, auf IndexedDB oder WebSQL, mit Rückfall auf `localStorage`.
wofuer: Web-Spiele, die auch alte Browser bedienen müssen.
version: 1.10.0
versionsdatum: 2021-08-18
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/localforage | https://raw.githubusercontent.com/localForage/localForage/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die neueste Version im Register stammt von 2021.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-14
art: fallstrick
was: `JSON.stringify` wirft bei `BigInt`-Werten (außer sie haben eine eigene `toJSON`-Methode), lässt `undefined` und Funktionen in Objekten weg und macht aus `NaN` und `Infinity` den Wert `null`; `Date` wird zur Zeichenkette.
wofuer: Spiele in JavaScript oder TypeScript mit JSON-Spielständen.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/javascript/reference/global_objects/json/stringify/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Einen Spielstand im Test speichern, laden und mit dem Ausgangszustand vergleichen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-15
art: fallstrick
was: Der Kopier-Algorithmus, mit dem der Browser Objekte etwa in IndexedDB ablegt (structured clone), kann keine Funktionen und DOM-Knoten kopieren und übernimmt die Prototyp-Kette und private Klassen-Felder nicht.
wofuer: Web-Spiele, die Spiel-Objekte direkt in IndexedDB ablegen.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/web_workers_api/structured_clone_algorithm/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Geladene Objekte sind keine Instanzen der eigenen Klasse mehr; reine Daten speichern und beim Laden neu aufbauen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-16
art: fallstrick
was: Godots JSON-Weg kennt laut Doku nur wenige Datentypen (etwa `Vector2`, `Vector3` und `Color` nicht), und beim Umwandeln werden alle Zahlen zu Fließkommazahlen.
wofuer: Godot-Spiele mit JSON-Spielständen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/io/saving_games.rst | https://raw.githubusercontent.com/godotengine/godot-docs/stable/classes/class_json.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku nennt als Alternative die binäre Ablage mit `store_var` und `get_var`, die kleinere Dateien ergeben soll.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-17
art: fallstrick
was: Godot kann beim Einlesen von Binärdaten Objekte mit ausführbarem Code erzeugen, wenn `get_var` mit `allow_objects = true` aufgerufen wird; die Doku warnt davor bei Daten aus unsicherer Quelle.
wofuer: Godot-Spiele, deren Spielstände geteilt oder heruntergeladen werden können.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/classes/class_fileaccess.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Die Vorgabe ist `allow_objects = false`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-18
art: fallstrick
was: Godot-Ressourcen-Dateien können Skripte enthalten, die beim Laden laufen; ein offener Vorschlag im Godot-Projekt verlangt deshalb einen Lader ohne Skript-Ausführung.
wofuer: Godot-Spiele, die Spielstände als `.tres` oder `.res` ablegen.
quelle: https://github.com/godotengine/godot-proposals/issues/4925 | https://github.com/derkork/godot-safe-resource-loader
abruf: 2026-12-26
beleg: mittel
fallstricke: Fremde Spielstände nicht als Ressource laden; der Stand des Vorschlags wurde am Abruftag als „offen“ gelesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-19
art: werkzeug
was: Godot Safe Resource Loader durchsucht eine `.tres`-Datei nach eingebetteten GDScripts und lädt sie laut README nur, wenn keine gefunden werden.
wofuer: Godot-Spiele, in denen Spieler Spielstände austauschen.
version: 0.3.0
versionsdatum: 2025-06-24
lizenz: MIT
quelle: https://github.com/derkork/godot-safe-resource-loader | https://github.com/derkork/godot-safe-resource-loader/releases/tag/v0.3.0 | https://api.github.com/repos/derkork/godot-safe-resource-loader
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Schutzwirkung ist die Angabe des Autors und wurde nicht geprüft; das README nennt nur `.tres` und sagt selbst, der Schutz arbeite im Kern mit einer Sperrliste, die sich womöglich umgehen lässt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-20
art: fallstrick
was: Microsoft nennt `BinaryFormatter` unsicher und nicht absicherbar; ab .NET 9 wirft die eingebaute Fassung beim Benutzen eine Ausnahme.
wofuer: Spiele in C#, auch Unity-Projekte, die alte Speicher-Beispiele übernehmen.
quelle: https://learn.microsoft.com/en-us/dotnet/standard/serialization/binaryformatter-security-guide | https://unity.com/blog/games/persistent-data-how-to-save-your-game-states-and-settings
abruf: 2026-12-26
beleg: stark
fallstricke: Die .NET-9-Aussage gilt für .NET, nicht ohne Prüfung für Unitys Laufzeit; auch Unitys Blog rät von `BinaryFormatter` ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-21
art: erkenntnis
was: Unitys `JsonUtility` wandelt Objekte nach den Regeln des Unity-Serializers in JSON um: nur Felder, keine Eigenschaften, keine nackten Felder-Listen (Arrays) oder Einzelwerte als oberstes Objekt.
wofuer: Unity-Spiele mit JSON-Spielständen.
quelle: https://docs.unity3d.com/Manual/json-serialization.html
abruf: 2026-12-26
beleg: stark
fallstricke: Unbekannte Werte im JSON werden ignoriert, fehlende lassen den vorhandenen Wert des Felds stehen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-22
art: erkenntnis
was: Unreal speichert Spielstände über eigene `SaveGame`-Klassen in benannte Plätze (Slots); für große Daten oder Auto-Speichern während des Spiels empfiehlt die Doku die asynchrone Funktion `AsyncSaveGameToSlot`, um Ruckler zu vermeiden.
wofuer: Unreal-Spiele.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/saving-and-loading-your-game-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die asynchrone Funktion meldet Erfolg oder Fehlschlag über einen Rückruf; diesen auswerten (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-23
art: werkzeug
was: SQLite ist eine Datenbank in einer Datei, die das Projekt selbst als oft sehr gut geeignetes Dateiformat für Anwendungen beschreibt, mit unteilbaren Transaktionen (ganz oder gar nicht).
wofuer: Spiele mit großem oder stückweise geändertem Spielstand.
version: 3.55.0
versionsdatum: 2026-12-07
lizenz: gemeinfrei (Public Domain)
quelle: https://sqlite.org/appfileformat.html | https://sqlite.org/chronology.html | https://sqlite.org/copyright.html
abruf: 2026-12-26
beleg: stark
fallstricke: `PRAGMA synchronous=OFF` lässt die Sicherungs-Schritte weg; bei Stromausfall kann die Datei dann beschädigt werden (https://sqlite.org/howtocorrupt.html).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-24
art: arbeitsweg
was: Wird eine SQLite-Datei mit einem fremden Werkzeug kopiert, während eine Schreib-Transaktion läuft, kann die Kopie beschädigt sein; ein sicherer Weg ist die Online-Backup-Schnittstelle.
wofuer: Spiele mit SQLite-Spielstand und Sicherungs-Kopien.
quelle: https://sqlite.org/backup.html | https://sqlite.org/howtocorrupt.html
abruf: 2026-12-26
beleg: stark
fallstricke: Auch eine liegengebliebene Journal-Datei darf nach einem Absturz nicht verschoben oder gelöscht werden (https://sqlite.org/howtocorrupt.html).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-25
art: arbeitsweg
was: Eine bestehende Datei lässt sich sicherer ersetzen, indem man die neue Fassung in eine Hilfsdatei auf demselben Dateisystem schreibt und diese dann auf den Zielnamen umbenennt; unter Linux ersetzt `rename` das Ziel unteilbar.
wofuer: Spiele, die Spielstände selbst als Datei schreiben.
quelle: https://man7.org/linux/man-pages/man2/rename.2.html | https://docs.python.org/3/library/os.html | https://raw.githubusercontent.com/npm/write-file-atomic/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Über Dateisystem-Grenzen schlägt das Umbenennen fehl; die Zusage stammt aus Linux- und POSIX-Doku und ist für Windows und Konsolen gesondert zu prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-26
art: fallstrick
was: `fsync` auf eine Datei sichert nicht zwingend auch den Verzeichnis-Eintrag auf den Datenträger; dafür braucht es unter Linux ein zweites `fsync` auf das Verzeichnis.
wofuer: Native Spiele, deren Spielstand einen Stromausfall überstehen soll.
quelle: https://man7.org/linux/man-pages/man2/fsync.2.html
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-27
art: erkenntnis
was: Windows hat mit `ReplaceFileW` eine Funktion, die eine Datei durch eine andere ersetzt und dabei auf Wunsch eine Sicherungs-Kopie anlegt.
wofuer: Native Windows-Spiele, die die vorige Fassung eines Spielstands behalten wollen.
quelle: https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew
abruf: 2026-12-26
beleg: stark
fallstricke: Schlägt sie mit bestimmten Fehlern fehl, kann die alte Datei ohne Sicherungs-Angabe fehlen oder unter anderem Namen liegen; den Fehlerfall behandeln.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-28
art: werkzeug
was: write-file-atomic schreibt in Node Dateien erst in eine Hilfsdatei und benennt sie dann um, mit `fsync` als Vorgabe.
wofuer: Desktop-Spiele mit Node oder Electron, die Spielstände als Datei schreiben.
version: 8.0.0
versionsdatum: 2026-05-08
lizenz: ISC
quelle: https://registry.npmjs.org/write-file-atomic | https://raw.githubusercontent.com/npm/write-file-atomic/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Version 8.0.0 verlangt laut Register Node `^22.22.2 || ^24.15.0 || >=26.0.0`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-29
art: arbeitsweg
was: Meta rät, beim Speichern die vorige Datei eines Speicherplatzes erst zu löschen, wenn die neue vollständig geschrieben ist, mindestens zwei Dateien im Wechsel zu führen, beim Laden die Unversehrtheit zu prüfen und keinen neuen Auto-Speicher zu starten, solange der alte läuft.
wofuer: Spiele mit Auto-Speichern; die Seite ist für Meta-VR-Geräte geschrieben, der Rat ist allgemein (eigener Schluss).
quelle: https://developers.meta.com/horizon/documentation/unreal/ps-save-game-best-practices/
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Seite empfiehlt, den Spieler zu benachrichtigen, wenn auf eine ältere Fassung zurückgegriffen wird; Zahl der Kopien begrenzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-30
art: fallstrick
was: Auf iOS und Android darf man sich nach Unitys Doku nicht auf `OnApplicationQuit` zum Speichern verlassen; jeder Verlust des Fokus sollte wie ein Programm-Ende behandelt und über `OnApplicationFocus` gespeichert werden.
wofuer: Unity-Spiele auf Mobilgeräten.
quelle: https://docs.unity3d.com/ScriptReference/MonoBehaviour.OnApplicationQuit.html
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-31
art: fallstrick
was: Im Browser ist der Wechsel der Seite auf `hidden` (Ereignis `visibilitychange`) das letzte Ereignis, das die Seite verlässlich mitbekommt; dort sollte spätestens gespeichert werden.
wofuer: Web-Spiele, besonders auf Mobilgeräten.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/document/visibilitychange_event/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Speicher-Empfehlung ist aus der Aussage zum letzten Ereignis abgeleitet (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-32
art: erkenntnis
was: Lokal gespeicherte Spielstände sind laut Unity als nicht vertrauenswürdig anzusehen; Verschlüsselung ist leicht zu umgehen, und für echte Sicherheit nennt Unity als beste Lösung das Speichern auf einem Server, der die Änderungen selbst ausführt.
wofuer: Spiele mit Ranglisten, Käufen oder Wettbewerb.
quelle: https://unity.com/blog/games/persistent-data-how-to-save-your-game-states-and-settings
abruf: 2026-12-26
beleg: schwach
fallstricke: Eine Prüfsumme erkennt Beschädigung, schützt aber nicht gegen absichtliches Ändern (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-33
art: erkenntnis
was: Steam Cloud kann laut Valve ohne Programmcode (Auto-Cloud: Pfade werden auf der Partner-Seite eingetragen) oder über die Cloud-Schnittstelle Spielstände nach dem Spielende hochladen und auf anderen Rechnern vor dem Start herunterladen.
wofuer: Steam-Spiele.
quelle: https://partner.steamgames.com/doc/features/cloud
abruf: 2026-12-26
beleg: stark
fallstricke: Spieler können den Abgleich abschalten; laut Valve können viele kleine oder sehr große Dateien die Internet-Leitung spürbar belasten und das Beenden von Steam oder den Neustart des Spiels verzögern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-34
art: fallstrick
was: Valve rät, Auto-Cloud-Pfade mit der Vorgabe „Cross-Platform“ anzulegen, weil unter einer Regel für ein bestimmtes Betriebssystem hochgeladene Dateien später nicht sauber auf andere Systeme abgeglichen werden, und den Spielstand je Steam-Nutzer in einen eigenen Pfad zu legen.
wofuer: Steam-Spiele, die später weitere Systeme bedienen könnten.
quelle: https://partner.steamgames.com/doc/features/cloud
abruf: 2026-12-26
beleg: stark
fallstricke: Für andere Verzeichnisse je System dienen „Root Overrides“.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-35
art: fallstrick
was: Cloud-Spielstände können mit dem Stand auf dem Gerät in Widerspruch geraten; Googles Doku zu Play-Spieldiensten verlangt eine Regel dafür und rät, bei einem Gast-Konto nicht ungefragt Fortschritt zu überschreiben.
wofuer: Spiele mit Cloud-Speicherung auf mehreren Geräten.
quelle: https://developer.android.com/games/pgs/savedgames
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku gilt für Googles Saved-Games-Dienst; dass andere Cloud-Speicher dieselbe Frage stellen, ist ein eigener Schluss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-36
art: erkenntnis
was: Android sichert bei Apps ab Ziel-Version Android 6.0 standardmäßig App-Daten automatisch in die Cloud (Auto Backup); Cache-Verzeichnisse sind ausgenommen, und über Regel-Dateien lässt sich wählen, was gesichert wird.
wofuer: Android-Spiele.
quelle: https://developer.android.com/identity/data/autobackup
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku wird nur die jeweils letzte Sicherung aufbewahrt, und bei überschrittener Größen-Grenze wird nicht in die Cloud gesichert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Versionierung von Spielständen

```spielwissen
kennung: SW-T11-37
art: arbeitsweg
was: Meta rät, den Datenaufbau des Spielstands mit einer eigenen Schema-Version (Versionsnummer) zu versehen, die nicht dieselbe wie die Programm-Version sein muss, und ältere Stände möglichst Schritt für Schritt (4 nach 5, 5 nach 6) auf den neuen Aufbau zu bringen.
wofuer: Jedes Spiel, das nach der ersten Veröffentlichung weiter geändert wird.
quelle: https://developers.meta.com/horizon/documentation/unreal/ps-save-game-best-practices/
abruf: 2026-12-26
beleg: schwach
fallstricke: Meta rät, die Daten zuerst mit sinnvollen Vorgaben zu füllen und dann mit dem Spielstand zu überschreiben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-38
art: erkenntnis
was: IndexedDB hat eine ganzzahlige Datenbank-Version; nur im Ereignis `upgradeneeded`, das eine höhere Nummer auslöst, darf der Aufbau der Datenbank geändert werden.
wofuer: Web-Spiele mit IndexedDB.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/indexeddb_api/using_indexeddb/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Nachkomma-Versionen werden gerundet, 2.1 und 2.4 gelten beide als 2.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-39
art: fallstrick
was: Hat ein Spieler die alte Fassung in einem anderen Tab offen, wartet die Datenbank-Aufwertung von IndexedDB (`onblocked`), bis dort geschlossen oder neu geladen wird.
wofuer: Web-Spiele mit IndexedDB und Updates.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/indexeddb_api/using_indexeddb/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die alte Seite sollte auf `versionchange` reagieren und die Verbindung schließen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-40
art: werkzeug
was: Dexie ist eine Hülle um IndexedDB, in der jede Schema-Version deklariert wird und Umbau-Funktionen (`upgrade`) alte Daten auf die neue Version bringen.
wofuer: Web-Spiele mit mehreren Tabellen und wachsendem Datenaufbau.
version: 4.4.7
versionsdatum: 2026-10-19
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/dexie | https://dexie.org/docs/Tutorial/Design#database-versioning
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku darf eine Version mit Umbau-Funktion nach der Auslieferung nie mehr geändert werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-41
art: erkenntnis
was: SQLite hat mit `PRAGMA user_version` eine ganze Zahl im Datei-Kopf, die die Anwendung frei nutzen kann und SQLite selbst nicht auswertet.
wofuer: Spiele mit SQLite-Spielstand.
quelle: https://sqlite.org/pragma.html
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-42
art: fallstrick
was: Bei Protocol Buffers (binäres Format mit nummerierten Feldern) darf die Nummer eines entfernten Felds nie wieder verwendet werden; man sperrt sie mit `reserved`.
wofuer: Spiele, die Spielstände als Protocol Buffers speichern.
quelle: https://protobuf.dev/best-practices/dos-donts/ | https://protobuf.dev/programming-guides/proto3/
abruf: 2026-12-26
beleg: stark
fallstricke: Unbekannte Felder gehen verloren, wenn man nach JSON umwandelt oder Feld für Feld in eine neue Nachricht kopiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-43
art: werkzeug
was: Protocol Buffers ist Googles Format mit Schema-Datei, das unbekannte Felder neuerer Daten beim binären Lesen und Schreiben behält.
wofuer: Spiele, deren alte und neue Fassungen dieselben Daten lesen sollen.
version: 37.1
versionsdatum: 2026-12-18
lizenz: BSD-3-Clause (laut LICENSE-Datei)
quelle: https://protobuf.dev/programming-guides/proto3/ | https://github.com/protocolbuffers/protobuf/releases/tag/v37.1 | https://github.com/protocolbuffers/protobuf/blob/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die Angabe zu unbekannten Feldern stammt aus der Anleitung zu proto3.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-44
art: werkzeug
was: FlatBuffers erlaubt, Tabellen so zu ändern, dass alter und neuer Code die Daten lesen: neue Felder kommen ans Tabellen-Ende (oder alle Felder tragen eine `id`), alte werden nicht entfernt, sondern möglichst als `deprecated` markiert.
wofuer: Spiele mit binären Daten, die ohne Umpacken gelesen werden sollen.
version: 26.12.11
versionsdatum: 2026-12-12
lizenz: Apache-2.0
quelle: https://flatbuffers.dev/evolution/ | https://github.com/google/flatbuffers/releases/tag/v26.12.11 | https://api.github.com/repos/google/flatbuffers
abruf: 2026-12-26
beleg: stark
fallstricke: Ein neues Feld am Anfang ohne `id` oder ein gelöschtes Feld lässt alten und neuen Code falsche Felder lesen; auch geänderte Vorgabe-Werte nennt die Doku „nicht in Ordnung“, außer man kontrolliert alle Schreiber und Leser gemeinsam.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-45
art: erkenntnis
was: Unreal hat mehrere Versions-Systeme; bei Assets (Inhalts-Dateien) werden entfernte Felder ignoriert, und für eigene Umwandlungen gibt es eine Versionsverwaltung der Serialisierung.
wofuer: Unreal-Spiele.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/versioning-of-assets-and-packages-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die Seite beschreibt Assets; ob dasselbe für `SaveGame`-Dateien gilt, ist dort nicht gesagt und hier nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Einstellungs-Muster

```spielwissen
kennung: SW-T11-02
art: luecke
was: Eigene Erprobung einer Einstellungs-Verwaltung fehlt noch; gesucht mit ⟨einstellung, settings, lautstaerke, volume, optionen⟩ in einem eigenen Spiel, nichts gefunden. Belegte Wege stehen in den übrigen Einträgen dieses Themas.
wofuer: Jedes Spiel mit Lautstärke, Grafik- oder Bedien-Optionen.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T11-46
art: arbeitsweg
was: Die Game Accessibility Guidelines raten, Einstellungen zu speichern (im Spiel oder auf der Plattform) und in späteren Sitzungen wiederherzustellen, damit man sie nur einmal machen muss.
wofuer: Jedes Spiel mit Optionen.
quelle: https://gameaccessibilityguidelines.com/ensure-that-all-settings-are-saved-remembered/
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Richtlinie selbst gehört zum Thema Barrierefreiheit (T13).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-47
art: arbeitsweg
was: Valve rät, Grafik-Einstellungen je Gerät zu speichern und nicht über die Cloud mitzunehmen; vom Abgleich von Spiel-Konfiguration wie der Bildschirm-Auflösung zwischen Geräten rät Valve ab.
wofuer: PC-Spiele mit Cloud-Speicherung, auch Steam Deck.
quelle: https://partner.steamgames.com/doc/steamdeck/recommendations | https://partner.steamgames.com/doc/features/cloud
abruf: 2026-12-26
beleg: stark
fallstricke: Spielstände und Einstellungen deshalb in getrennte Dateien legen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-48
art: fallstrick
was: Unity speichert `PlayerPrefs` unverschlüsselt, unter Windows in der Registry und im Web bis 1 MB in IndexedDB; laut Unitys Blog sind sie nicht für Spielstände gedacht.
wofuer: Unity-Spiele: Lautstärke, Qualität und ähnliche Vorlieben.
quelle: https://docs.unity3d.com/ScriptReference/PlayerPrefs.html | https://unity.com/blog/games/persistent-data-how-to-save-your-game-states-and-settings
abruf: 2026-12-26
beleg: stark
fallstricke: Keine vertraulichen Daten darin ablegen; unterstützt werden laut Blog nur `float`, `int` und `string`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-49
art: fallstrick
was: Unity schreibt `PlayerPrefs` während `OnApplicationQuit()` (beim Programm-Ende) selbst; `PlayerPrefs.Save()` kann Ruckler auslösen und wird während des Spiels nicht empfohlen.
wofuer: Unity-Spiele.
quelle: https://docs.unity3d.com/ScriptReference/PlayerPrefs.Save.html | https://docs.unity3d.com/ScriptReference/MonoBehaviour.OnApplicationQuit.html
abruf: 2026-12-26
beleg: stark
fallstricke: `OnApplicationQuit` wird im Web nicht unterstützt und auf Mobilgeräten womöglich nicht aufgerufen; deshalb nach Änderungen im Optionen-Menü selbst speichern (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-50
art: erkenntnis
was: Godots `ConfigFile` legt Werte unter Abschnitt und Schlüssel in einer INI-artigen Datei ab; `get_value` kann beim Fehlen einen Vorgabe-Wert zurückgeben.
wofuer: Godot-Spiele: Einstellungen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/classes/class_configfile.rst | https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/io/saving_games.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Änderungen stehen erst nach `save()` in der Datei, handgeschriebene Kommentare gehen beim Speichern verloren, und Namen mit Leerzeichen werden abgeschnitten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-51
art: arbeitsweg
was: Godot-Exporte lassen sich über eine Datei `override.cfg` neben dem Programm in ihren Projekt-Einstellungen überschreiben.
wofuer: Godot-Spiele, die Vorgaben ohne neuen Export ändern wollen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/classes/class_projectsettings.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Spieler können so auch Einstellungen ändern (eigener Schluss); die Projekt-Einstellung `application/config/disable_project_settings_override` schaltet das Laden ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-52
art: arbeitsweg
was: Godot bietet `linear_to_db`, um den linearen Wert eines Lautstärke-Reglers in Dezibel umzurechnen; laut Doku lassen sich damit Regler bauen, die sich wie erwartet verhalten, weil Lautstärke normalerweise nicht linear ist.
wofuer: Spiele mit Lautstärke-Reglern (belegt am Beispiel Godot).
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/classes/class_@globalscope.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Gespeichert wird zweckmäßig der Regler-Wert, umgerechnet wird beim Anwenden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-53
art: erkenntnis
was: Unreals `UGameUserSettings` verwaltet Grafik-Einstellungen mit Konfigurations-Datei und kann den Bild-Modus auf den zuletzt vom Nutzer bestätigten Stand zurücksetzen (`RevertVideoMode`) sowie Ersatz-Werte für einen gescheiterten Leistungstest setzen.
wofuer: Unreal-Spiele mit Grafik-Menü.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/Engine/UGameUserSettings
abruf: 2026-12-26
beleg: stark
fallstricke: Bei Änderung der Auflösung eine Bestätigung mit Rücksprung vorsehen, damit ein schwarzes Bild nicht bleibt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-54
art: arbeitsweg
was: Im Browser meldet das Ereignis `storage` Änderungen an `localStorage` allen anderen Fenstern derselben Herkunft, nicht dem Fenster, das geändert hat.
wofuer: Web-Spiele, die in mehreren Tabs offen sein können.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/window/storage_event/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-55
art: erkenntnis
was: Die XDG-Regel für Linux trennt Verzeichnisse für Daten (`~/.local/share`), Konfiguration (`~/.config`), Zustand (`~/.local/state`) und Cache, jeweils über Umgebungs-Variablen änderbar.
wofuer: Native Spiele unter Linux.
quelle: https://specifications.freedesktop.org/basedir-spec/latest/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Variablen auswerten statt die Pfade fest einzubauen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-56
art: erkenntnis
was: Windows hat neben `%APPDATA%` (Roaming) einen eigenen bekannten Ordner „Saved Games“ (`%USERPROFILE%\Saved Games`).
wofuer: Native Windows-Spiele.
quelle: https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid
abruf: 2026-12-26
beleg: stark
fallstricke: Engines wählen andere Orte, etwa Unity `AppData\LocalLow` (https://docs.unity3d.com/ScriptReference/Application-persistentDataPath.html).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-57
art: erkenntnis
was: Godot legt `user://` auf dem Desktop je System unter eigenen Pfaden ab, unter Windows standardmäßig `%APPDATA%\Godot\app_userdata\[project_name]`; eine Projekt-Einstellung wählt einen eigenen Ordner-Namen.
wofuer: Godot-Spiele: Auffinden von Spielständen, Auto-Cloud-Einrichtung.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/io/data_paths.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Ein späterer Wechsel des Projekt- oder Ordner-Namens ändert den Pfad (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-58
art: fallstrick
was: Electron rät, keine großen Dateien in `userData` zu schreiben, weil manche Umgebungen das Verzeichnis in die Cloud sichern, und eigene Dateien in einem Unterordner abzulegen, um nicht mit Chromiums Ordnern zusammenzustoßen.
wofuer: Desktop-Spiele mit Electron.
quelle: https://raw.githubusercontent.com/electron/electron/main/docs/api/app.md
abruf: 2026-12-26
beleg: stark
fallstricke: Der Browser-Speicher (`sessionData`) liegt standardmäßig ebenfalls in `userData`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-59
art: werkzeug
was: electron-store speichert Einstellungen in Electron in einer Datei, schreibt unteilbar, kennt Vorgabe-Werte, Prüfung gegen ein JSON-Schema und Umbau-Schritte je Version.
wofuer: Desktop-Spiele mit Electron.
version: 12.0.0
versionsdatum: 2026-10-12
lizenz: MIT
quelle: https://registry.npmjs.org/electron-store | https://raw.githubusercontent.com/sindresorhus/electron-store/main/readme.md
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README hat die Umbau-Funktion bekannte Fehler ohne Betreuung; `clearInvalidConfig` leert bei unlesbarem, schema-widrigem oder nicht entschlüsselbarem Inhalt die Datei (Vorgabe: aus); zwei gleichzeitig schreibende Prozesse werden nicht unterstützt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-60
art: werkzeug
was: Das Store-Zusatzmodul von Tauri (Desktop-Hülle) ist ein dauerhafter Schlüssel-Wert-Speicher in einer Datei, aus der Webansicht und aus Rust nutzbar.
wofuer: Desktop-Spiele mit Tauri.
version: 2.5.1
versionsdatum: 2026-11-10
lizenz: MIT OR Apache-2.0
quelle: https://registry.npmjs.org/@tauri-apps/plugin-store | https://raw.githubusercontent.com/tauri-apps/tauri-docs/v2/src/content/docs/plugin/store.mdx
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne `save()` oder automatisches Speichern wird laut Doku erst beim sauberen Beenden geschrieben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-61
art: werkzeug
was: env-paths liefert in Node die üblichen Pfade für Daten, Konfiguration, Cache und Protokolle je Betriebssystem.
wofuer: Node-basierte Spiele und Werkzeuge ohne Engine-Vorgabe.
version: 4.0.0
versionsdatum: 2026-01-24
lizenz: MIT
quelle: https://registry.npmjs.org/env-paths | https://raw.githubusercontent.com/sindresorhus/env-paths/main/readme.md
abruf: 2026-12-26
beleg: stark
fallstricke: An den Namen wird standardmäßig `-nodejs` angehängt; das Modul legt keine Ordner an.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T11-62
art: werkzeug
was: platformdirs ist ein Python-Paket, das passende Verzeichnisse je Betriebssystem bestimmt, etwa für Nutzerdaten.
wofuer: Spiele und Werkzeuge in Python.
version: 4.16.0
versionsdatum: 2026-12-18
lizenz: MIT
quelle: https://pypi.org/pypi/platformdirs/json
abruf: 2026-12-26
beleg: stark
fallstricke: Version 4.16.0 verlangt laut Register Python ab 3.11.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
