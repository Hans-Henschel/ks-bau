# Prüf-Freigabe — Bestandsliste (Produkt-Konfiguration)

Auszug aus dem Werkstatt-Beleg Bestandsabgleich #3299 (Stichtag 2026-12-02), Etappe 5.1b #3547:
nur der Abschnitt, den `scripts/pruef_freigabe.py` liest. Abgleich, Quellen und Nachmessung bleiben in der Werkstatt.

## Bestand am Stichtag

Genau sechs Basismodelle mit Token `pruefung` in Tabelle A. Kein später hinzugekommenes Modell ist Bestand.
Wegliste aus Tabelle B (historische Wege oben erweitern die Bestandsliste nicht):

| Modell | Weg(e) | Karten-Zeile A / B | Stichtag |
|---|---|---|---|
| Claude Sonnet 5.5 | claude | 55 / 148 | 2026-12-02 |
| GPT-6.1 Sol | opencode, pi | 69 / 207,225 | 2026-12-02 |
| GPT-6.1 Terra | opencode, pi | 70 / 208,226 | 2026-12-02 |
| GPT-6 Luna | opencode, pi | 71 / 209,223 | 2026-12-02 |
| GLM-5.3 Flash | opencode (commandcode, opencode-go), pi (commandcode) | 77 / 154,174,215 | 2026-12-02 |
| DeepSeek V4.1 Flash | opencode (commandcode, direkt, Reserve, opencode-go), pi (commandcode) | 84 / 153,155,159,170,214 | 2026-12-02 |

Maschinenliste; Prüfziffer über das JSON-Objekt aus Stichtag und sortierter Basismodell-Liste,
ohne Schlüssel `pruefziffer`: `sha256(json.dumps(daten, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()[:12]`.
Der Stichtag ist damit ebenfalls gegen versehentliche Änderung gesichert.

```json
{"stichtag":"2026-12-02","basismodelle":["Claude Sonnet 5.5","DeepSeek V4.1 Flash","GLM-5.3 Flash","GPT-6 Luna","GPT-6.1 Sol","GPT-6.1 Terra"],"pruefziffer":"de2021e9099e"}
```
