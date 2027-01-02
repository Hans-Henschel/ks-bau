"""Gemeinsame Schema-Proben ohne Glance- oder Browser-Start."""

import cockpit_erzeuger as ce


def schema_probe(schema):
    """Gültige Attrappen aus dem bereits vorhandenen §4-Schema, keine Fach-Defaults."""
    if isinstance(schema, tuple):
        return schema_probe(schema[0])
    if isinstance(schema, dict):
        return {} if str in schema else {k: schema_probe(v) for k, v in schema.items()}
    if isinstance(schema, list):
        return [schema_probe(schema[0])]
    if schema == ce.ISO:
        return "2026-11-29T12:00:00+01:00"
    if schema == ce.TAG:
        return "2026-11-29"
    if schema is int:
        return 1
    if schema is float:
        return 1.0
    if schema is bool:
        return False
    if schema is str:
        return "Probe <script>alert('kein HTML')</script> & Zeichen"
    return schema


def probedaten():
    daten = {q: schema_probe(ce.SCHEMATA[q]) for q in ce.QUELLEN}
    # E3d: gefuellte Schema-Probe ist lesbar; Inhaltsvertrag bleibt unveraendert.
    daten['limits'].update(lesbar=True, hinweis='')
    # W13 E4d: ausgeschriebene Schema-Probe ist gefuellt, also lesbar.
    for name in ('preisliste', 'claude', 'uebrige', 'indiz'):
        daten['realkosten'][name].update(lesbar=True, hinweis='')
    # E8b-6: neue wahlfreie Felder gehoeren zur aktuellen Ausgabe.
    daten['realkosten']['uebrige'].update(cache_fehlt={}, aufschlag_offen_usd={},
                                         aufschlag_unbekannt={}, token_arten_tage={})
    # W13 E5c: Schema-Probe allein ist kein fachlicher Zahlenblock. Die drei
    # umgestellten Kacheln durch dieselbe Projektion wie im Sammler erzeugen.
    import cockpit_realkosten_quelle as rq
    daten['realkosten']['kacheln'].update(rq.verbrauchskacheln(daten['realkosten']))
    import cockpit_quellen as cq
    k = cq.tafel_konstanten()
    daten['tafel'] = {'stellungen': [dict(schluessel=s, stellung='aus', herkunft='Tafel',
        bezeichnung=cq.HALT_BEZEICHNUNG[s]) for s in k['SCHLUESSEL']], 'fest_an': list(k['FESTE_SCHLUESSEL'])}
    daten["halte"]["offen_gesamt"] = 2
    daten["halte"]["nicht_lesbar"] = []
    daten["wiedervorlagen"]["nach_quelle"] = {"bauplan": 1, "ticket": 0, "register": 0}
    daten["wiedervorlagen"]["nach_art"] = {"review_faellig": 1, "messweg_fehlt": 1,
        "review_fehlt": 0, "review_unlesbar": 0, "ausloeser_fehlt": 0,
        "messweg_unlesbar": 0, "messweg_ungemessen": 0}
    # W18: Teilzahlen der Schema-Probe müssen zueinander passen (je 1 Frage und 1 Marke, nichts außerhalb).
    daten["leitstand"].update(wartet_grund=None)
    daten["leitstand"]["wartet"].update(anzahl=2, frage=1, marke=1, aussen_frage=0, aussen_marke=0, alle={})
    daten["leitstand"]["datei"]["fehler"] = None
    # SYS-REVIEWBOT-01 B6: widerspruchsfreie Probedaten für `review_bot`.
    import review_antrag as ra
    rb_zeit = "2026-11-29T12:00:00+01:00"
    daten["review_bot"] = {
        "schalter": {"lesbar": True, "grund": "", "geprueft_um": rb_zeit, "stand": "an", "seit": rb_zeit},
        "zuletzt": {"lesbar": True, "grund": "", "geprueft_um": rb_zeit, "zeit": rb_zeit,
                    "schritt": "Beleg geschrieben", "antrag_id": "4984-probe-1"},
        "github": {"lesbar": True, "grund": "", "geprueft_um": rb_zeit, "tickets": 1},
        "entscheide": {
            "lesbar": True, "grund": "", "geprueft_um": rb_zeit, "fenster_tage": 30,
            "nicht_lesbar": 0, "aeltere": 0,
            "zahlen": {"liegt_bei_dir": 1, "wartet": 0, "freigegeben": 0, "abgenommen": 0,
                       "art_offen": 0, "zurueckgewiesen": 0, "lag_bei_dir": 0},
            "eintraege": [{
                "antrag_id": "4984-probe-1", "ticket": 4984, "ticket_offen": True,
                "art": "admin", "gegenstand": "Probe <script>alert('kein HTML')</script> & Zeichen",
                "lage": "liegt_bei_dir", "wort": "liegt bei Dir · Sperrliste",
                "zeit": rb_zeit, "url": f"https://github.com/{ra.REPO}/issues/4984#issuecomment-1",
            }],
        },
    }
    daten["tests_ci"]["zaehlung"] ={"success": 1, "failure": 0, "skipped": 0, "sonstige": 0}
    daten["routinen"]["gesamt_ampel"] = "rot"
    daten["routinen"].update(orca_erreichbar=True, orca_grund=None, drift=[])
    daten["mutation_trend"]["ziele"][0]["aelter"] = 0  # E20: Zeilenzahlen müssen zueinander passen
    # W14 E8: additive flache Verlaufsliste samt Gruppen wie vom Sammler erzeugt.
    daten["mutation_trend"]["verlauf"], daten["mutation_trend"]["gruppen"] = cq.mutation_verlauf(
        daten["mutation_trend"]["ziele"])
    # E19b: generische 1/1-Seiten sind kein strikt getrenntes Paar (V7: gültige Probe).
    mh = daten['modell_hinweise']
    p, r, h = mh['paare'][0], mh['gruppen'][0], mh['hinweise'][0]
    mh['min_faelle'] = 4
    for seite, modell, k, prozent in [('staerker', 'Probe-stark', 3, 75), ('schwaecher', 'Probe-schwach', 1, 25)]:
        p[seite].update(modell=modell, kurz=modell, k=k, n=4, prozent=prozent,
                       treffer=f'{prozent} % [0–100] n=4')
    h.update(modell='Probe-schwach', k=1, n=4, richtung='faellt_ab', treffer=p['schwaecher']['treffer'])
    h['gegen'][0].update(modell='Probe-stark', n=4, treffer=p['staerker']['treffer'])
    r.update(rolle=p['rolle'], aufgabenart=p['aufgabenart'], anzahl_paare=1,
             rolle_wort=p['rolle_wort'])
    r['modelle'] = [{**{k: p[s][k] for k in ('modell', 'kurz', 'k', 'n', 'prozent')},
        'von': 0, 'bis': 1, 'zu_wenig': False, 'farbe': s,
        'stark_in': int(s == 'staerker'), 'schwach_in': int(s == 'schwaecher'),
        'tipp': f'{p[s]["modell"]}: {p[s]["k"]} von 4 bestätigt'}
        for s in ('staerker', 'schwaecher')]
    mh.update(anzahl_modelle=2, anzahl_paare=1)
    mh['kennzahlen'] = {'rollen': 1, 'spanne_von': 25, 'spanne_bis': 75,
                       'achse_ab': 20, 'achse_ab_detail': 20, 'zu_wenig': 0}
    daten["modelle"]["je_programm"] = {"opencode": 12, "claude": 3}
    daten["modelle"]["je_zugang"] = {"Konto A": 4, "Konto B": 7}
    daten["tickets"]["marken_zaehlung"] = {"notwendigkeit:muss": 9, "notwendigkeit:soll": 4,
        "dringlichkeit:d1": 2, "dringlichkeit:d2": 6, "laeuft": 99}
    daten["routinen"]["faelle"] *= 2
    for fall in daten["routinen"]["faelle"]:
        fall["text"] = "Vollständiger Falltext <script>kein HTML</script> · konkrete Handlung"
        fall["seit"] = "2026-11-20T12:00:00+00:00"
    daten["vergessen"]["ideen"] = [{"nr": 7, "titel": "Idee Probe", "kurz_text": None, "kurz_aktuell": None, "angelegt": "2026-11-19T12:00:00+00:00",
        "alter_tage": 10, "url": "https://github.com/Hans-Henschel/kalter-stern/issues/7"}]
    daten["hooks_skripte"]["hooks"] *= 2
    daten["graph"]["laeufe"] *= 2
    # W12 E1: generische Schema-Werte ergäben Fehler UND Punkte zugleich.
    # Ein gültiger leerer Quellenstand ist Voraussetzung aller Seiten-Proben.
    daten['system']['cpu_je_tag_14d'] = dict(fehler='', punkte=[])
    daten["system"]["cpu_prozent"] = None
    daten["system"]["speicher_commit_prozent"] = 25.891403802137713
    daten["system"]["top_cpu"] = [{"gruppe": f"CPU-{i}", "kerne": 7 - i + 0.7493490046306583}
                                  for i in range(7)]
    daten["system"]["top_ram"] = [{"gruppe": f"RAM-{i}", "gb": 7 - i + 0.7493490046306583}
                                  for i in range(7)]
    daten["system"]["dienste"] = [{"name": "Grafana", "lage": "oben", "info": "Probe"}]
    daten["leistung"]["ziele"] = [{"dienst": "Prometheus", "oben": True}]
    t = daten["tickets"]["zuletzt"][0]
    t["nr"] = 2818
    t["url"] = "https://github.com/Hans-Henschel/kalter-stern/issues/2818"
    for row in (daten["wartende"]["eintraege"][0], daten["halte"]["handgriffe"][0], daten["halte"]["protokolle"][0]):
        row["nr"], row["url"] = t["nr"], t["url"]
    daten["halte"]["handgriffe"][0]["alter_tage"] = 9
    daten["halte"]["protokolle"][0]["alter_tage"] = 3
    for key in ('handgriffe', 'protokolle'):
        daten['halte'][key][0]['ticket_offen'] = True
    cq.halte_auswahl(daten['halte'])
    daten['halte']['ticketzustand_fehler'] = None
    t["kommentare"] = [{"id": "K" + str(i), "zeit": f"2026-11-29T12:0{i}:00+01:00",
                        "autor": "Probe", "text": "Kommentar " + str(i)} for i in (1, 3, 2)]
    for q, obj in daten.items():
        cq.diagramm_anteile(q, obj)  # W9 D: echter Sammler-Zusatz vor Rendering.
        ce.schema_pruefen(q, obj)
    return daten
