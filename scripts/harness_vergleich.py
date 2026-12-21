"""E7a: offline admission and translation to the existing PR2 loader.

Snapshot schema: items (beispiele_lesen output), scores (go_scores_lesen
output), huellen (historical observations, including extra.metadata).
Only the explicit schnappschuss command fetches data through existing readers.
Manifest admission and execution consume frozen local files. E7b reuses PR2's single-attempt runner with frozen bytes,
not its retry loop or prompt wrapper/line-ending conversion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

if __name__ == '__main__':
    # Direct entry needs the repository package before importing score helpers.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Source: BAUPLAN_SYS-TELEMETRIE-LANGFUSE-01_W-HARNESS-VERGLEICH, E7a.
# 60000 is provisional BAUCH admission, not a measured safe context limit.
# Consequence: reject >= limit; never shorten input or raise limit for admission.
PROMPT_ZEICHEN_GRENZE = 60_000
FAELLE_JE_ROLLE = 30
ZIEL_JE_REFERENZ = 15  # desired 15/15, not a mandatory observed distribution
# Score names/identity formatting are owned by the existing score producer.
from scripts.langfuse_bewertung import (
    AUDIT_GO_NAME,
    FUND_NAME,
    GO_NACHPRUEFUNG,
    GO_SICHTUNG,
    _go_kennung,
    audit_zuordnung,
)
from scripts.start_hilfe import verborgen_kwargs

SCORE_NAMEN = (FUND_NAME, GO_NACHPRUEFUNG, GO_SICHTUNG, AUDIT_GO_NAME)
# Source: E7a role contract (plan, audit, kontra, bau); other roles are rejected.
ROLLEN = ('plan', 'audit', 'kontra', 'bau')


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def schnappschuss_lesen(datensaetze, huellen_lesen, *, beispiel_leser=None, score_leser=None):
    """Use existing readers once, injection at the network boundary only.

    huellen_lesen(items) must return the complete historical observation pool,
    never the latest observation per task. The caller serializes datetimes.
    """
    if beispiel_leser is None:
        from scripts.experiment_backend import beispiele_lesen
        beispiel_leser = beispiele_lesen
    if score_leser is None:
        from scripts.langfuse_bewertung import go_scores_lesen
        score_leser = go_scores_lesen
    items = [i for name in datensaetze for i in beispiel_leser(name)]
    # The existing reader returns datetime, offline JSON uses ISO-8601.
    items = [dict(i, created_at=i['created_at'].isoformat())
             if isinstance(i.get('created_at'), datetime) else i for i in items]
    return {'items': items, 'scores': [s for n in SCORE_NAMEN for s in score_leser(n)],
            'huellen': huellen_lesen(items)}


def schnappschuss_schreiben(datensaetze, ausgabe, *, beispiel_leser=None,
                            score_leser=None, huellen_leser=None):
    """Freeze existing readers' full observation pools; no latest-only lookup."""
    from scripts import spuren_backend

    # Source: cr-1, E7d export/rights proof is absent; no build reader is supported.
    datensaetze = list(datensaetze)
    if 'ks-bau-aufgaben' in datensaetze:
        raise ValueError('Bau-Datensatz gesperrt: Export-/Rechtenachweis fehlt (E7d)')
    target = Path(ausgabe)
    if target.exists() or target.is_symlink():
        raise FileExistsError('Schnappschussziel existiert bereits: ' + str(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    ausgeschlossen = []

    if huellen_leser is None:
        huellen_leser = spuren_backend.huellen_zu_pruefung

    def huellen(items):
        cache = {}
        for item in items:
            meta = item.get('metadata')
            if not isinstance(meta, dict):
                ausgeschlossen.append({'item_id': item.get('id'),
                                      'grund': 'Metadaten fehlen oder sind kein Objekt'})
                continue
            pid = meta.get('pruefung_id')
            if not isinstance(pid, str) or not pid.strip():
                ausgeschlossen.append({'item_id': item.get('id'),
                                      'grund': 'pruefung_id fehlt oder ist ungueltig'})
                continue
            if pid not in cache:
                # Source: existing backend page size; vollstaendig rejects truncation.
                cache[pid] = huellen_leser(
                    pid, spuren_backend.LANGFUSE_MAX_LAUFE, vollstaendig=True)
        return [h for pool in cache.values() for h in pool]

    def datum(value):
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        raise TypeError('Nicht serialisierbarer Schnappschusswert: ' + type(value).__name__)

    # Source: cr-3/cr-6: test local writability before readers, publish complete bytes.
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name + '.',
                                     suffix='.tmp', delete=False) as handle:
        temporary = Path(handle.name)
    try:
        snapshot = schnappschuss_lesen(datensaetze, huellen, beispiel_leser=beispiel_leser,
                                      score_leser=score_leser)
        if ausgeschlossen:
            snapshot['ausgeschlossen'] = ausgeschlossen
        data = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, indent=2,
                          default=datum).encode('utf-8')
        temporary.write_bytes(data)
        if target.exists() or target.is_symlink():
            raise FileExistsError('Schnappschussziel existiert bereits: ' + str(target))
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    if ausgeschlossen:
        print(f'Schnappschuss: {len(ausgeschlossen)} Ausschluesse im Huellenpool', file=sys.stderr)
        for entry in ausgeschlossen:
            print(f"{entry['item_id']}: {entry['grund']}", file=sys.stderr)
    return snapshot


def _fallauswahl(values):
    """CLI role counts are explicit, positive and unique (E7 probe contract)."""
    result = {}
    for value in values:
        role, sep, count = value.partition('=')
        if not sep or role not in ROLLEN or role in result:
            raise argparse.ArgumentTypeError('Fallauswahl braucht eindeutige bekannte ROLLE=N')
        # Source: cr-5, explicit positive ASCII decimal syntax, no int extensions.
        if re.fullmatch(r'[1-9][0-9]*', count) is None:
            raise argparse.ArgumentTypeError('Fallzahl muss eine positive ASCII-Dezimalzahl sein')
        result[role] = int(count)
    return result


def prompt_bauen(item):
    """Only historical input fields; expected/score/reference never enter prompt."""
    inp = item['input']
    if not isinstance(inp.get('prompt'), str) or not inp['prompt'].strip():
        raise ValueError('Kontext: Prompt fehlt')
    if 'papier' not in inp or not isinstance(inp['papier'], list):
        raise ValueError('Kontext: eingefrorene Papierliste fehlt')
    text = inp['prompt']
    for paper in inp['papier']:
        if not isinstance(paper.get('text'), str) or not isinstance(paper.get('name'), str):
            raise TypeError('Kontext: Papiertext/Name fehlt')
        if paper.get('sha256') != _sha(paper['text'].encode('utf-8')):
            raise ValueError('Hashabweichung: Papier')
        text += '\n\n--- eingefrorenes Papier: ' + paper['name'] + ' ---\n' + paper['text']
    return text


def _bound_score(scores, sid, huelle):
    matches = [s for s in scores if s['id'] == sid]
    if len(matches) != 1:
        raise ValueError('Wertung fehlt oder uneindeutige Korrektur: ' + sid)
    score = matches[0]
    # v3 subject can carry additional fields; identity fields are contractual.
    subject = score.get('subject') or {}
    if subject.get('kind') != 'observation' or subject.get('id') != huelle['id']:
        raise ValueError('Bindung: Score-Subject passt nicht zum historischen Versuch')
    return score


def _reference(item, scores, huellen):
    meta = item['metadata']
    origin = item['expected']['verdict']
    if origin not in ('GO', 'NO-GO'):
        raise ValueError('unentscheidbar: Ursprungsurteil')
    role = meta['pruef_art']
    if role == 'bau':
        # _trace_felder() has no aufgabe_id: task identity belongs to the
        # reconstructed snapshot, not historical adapter metadata. Bind that
        # explicit assignment to the exact observation, wave and model here.
        keys = ('welle_id', 'model')
        sid = f"{meta['welle_id']}-{meta['huelle_id']}-{AUDIT_GO_NAME}"
    else:
        keys = ('pruefung_id', 'pruef_platz', 'pruef_versuch', 'model')
        name = FUND_NAME if origin == 'NO-GO' else GO_NACHPRUEFUNG
        sid = _go_kennung(meta, name)
    if any(meta.get(k) is None for k in keys):
        raise ValueError('Bindung: Versuch/Modell/Aufgabe fehlt')
    candidates = [h for h in huellen if all(
        str(h.get('extra', {}).get('metadata', {}).get(k)) == str(meta[k]) for k in keys)]
    if role == 'bau':
        candidates = [h for h in candidates if h['id'] == meta['huelle_id']]
    if len(candidates) != 1:
        raise ValueError('Bindung: historische Huelle fehlt oder Versuchsdublette')
    huelle = candidates[0]
    score = _bound_score(scores, sid, huelle)
    used = [score]
    value = score['value']
    if role == 'bau' or origin == 'NO-GO':
        if type(value) not in (int, float, bool) or value not in (0, 1):
            raise ValueError('unentscheidbar: binaere Router-Wertung fehlt')
        ref = ('GO' if value else 'NO-GO') if role == 'bau' else ('NO-GO' if value else 'GO')
    elif value == 'stimmte':
        ref = 'GO'
    elif value == 'uebersehen':
        correction = _bound_score(scores, _go_kennung(meta, GO_SICHTUNG), huelle)
        used.append(correction)
        if correction['value'] not in ('bestaetigt', 'verworfen'):
            raise ValueError('unentscheidbar: Korrektur nicht abgeschlossen')
        ref = 'NO-GO' if correction['value'] == 'bestaetigt' else 'GO'
    else:
        raise ValueError('unentscheidbar: Router-Wertung')
    # beispiel_bauen() stores verdict/begruendung, no befundreferenz.
    # Kontra reference provenance is the bound router score, just as for plan.
    return origin, ref, used, huelle


def _zeit(item):
    value = item['created_at']
    if not isinstance(value, str):
        raise TypeError('Ablagezeit fehlt')
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError('Ablagezeit ohne Zeitzone')
    return dt.timestamp()


def manifest_bauen(schnappschuss, ausgabe):
    """Admit before dedup/balance; report every rejected/unselected item.

    Output must be empty: frozen evidence is never overwritten. Item hash covers
    the entire JSON snapshot as serialized here (not an unavailable server wire
    representation). Raw expected/score/observation remain separate from prompt.
    """
    # The existing loader's block dimensions remain authoritative.
    from scripts.bench.gobias.gobias_messung import (
        PR2_BLOCK_FEHLER,
        PR2_BLOCK_SAUBER,
    )
    root = Path(ausgabe)
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError('Ausgabeordner muss leer sein; eingefrorene Belege nicht ueberschreiben')
    items, scores, huellen = (schnappschuss[k] for k in ('items', 'scores', 'huellen'))
    rejected, valid = [], defaultdict(list)
    # This is the external snapshot boundary: malformed metadata must remain
    # visible in exclusions, including when admission itself rejects the role.
    def metadata(item):
        value = item.get('metadata')
        return value if isinstance(value, dict) else {}

    roles = sorted({metadata(i).get('pruef_art') for i in items
                    if metadata(i).get('pruef_art') in ROLLEN})
    # Audit subrows for the SAME historical slot must agree before selection.
    audit = defaultdict(list)
    for it in items:
        m = metadata(it)
        if m.get('pruef_art') == 'audit':
            audit[tuple(str(m.get(k)) for k in ('pruefung_id', 'pruef_platz', 'pruef_versuch', 'model'))].append(it)
    conflicts = {key for key, rows in audit.items() if len({
        _sha(_json_bytes({'input': r['input'], 'expected': r['expected']}))
        for r in rows if 'input' in r and 'expected' in r}) > 1}
    for item in items:
        try:
            # Validate mandatory payload inside the admission boundary, including
            # audit rows excluded from the conflict pre-scan above.
            item['input'], item['expected']
            meta = item['metadata']
            role = meta['pruef_art']
            if role not in ROLLEN:
                raise ValueError('Rolle nicht zugelassen')
            key = tuple(str(meta.get(k)) for k in ('pruefung_id', 'pruef_platz', 'pruef_versuch', 'model'))
            if role == 'audit' and key in conflicts:
                raise ValueError('Referenzkonflikt: Audit-Unterzeilen widersprechen sich')
            if not meta.get('commit') or meta.get('stand') != 'sauber' or meta.get('rekonstruierbar') != 'voll':
                raise ValueError('Kontext: historischer Eingabestand nicht vollstaendig')
            independent = meta.get('aufgabe_id' if role == 'bau' else 'pruefung_id')
            if not independent:
                raise ValueError('Unabhaengige Fall-ID fehlt')
            prompt = prompt_bauen(item)
            if len(prompt) >= PROMPT_ZEICHEN_GRENZE:
                raise ValueError('Prompt-Grenze: fertig zusammengesetzt nicht unter 60000 Zeichen')
            origin, ref, used, huelle = _reference(item, scores, huellen)
            valid[role].append({'item': item, 'prompt': prompt, 'origin': origin, 'referenz': ref,
                                    'scores': used, 'huelle': huelle, 'independent': str(independent), 'zeit': _zeit(item)})
        except (ValueError, KeyError, TypeError) as exc:
            rejected.append({'item_id': item.get('id'), 'rolle': metadata(item).get('pruef_art'),
                             'grund': str(exc)})
    result = {'schema': 'e7a-1', 'faelle': [], 'ausgeschlossen': rejected, 'rollen': {},
              'ausfuehrung': 'Nur Loader-Vertrag; E7b muss finalen Prompt ohne PR2-Vorspann starten'}
    for role in roles:
        # Descending date, ascending ID for ties. Never let invalid newest item hide valid old input.
        rows = sorted(valid[role], key=lambda r: (-r['zeit'], r['item']['id']))
        unique, seen = [], set()
        for row in rows:
            if row['independent'] in seen:
                rejected.append({'item_id': row['item']['id'], 'rolle': role,
                                 'grund': 'Doppeltes unabhaengiges Ereignis'})
            else:
                seen.add(row['independent'])
                unique.append(row)
        counts = Counter()
        chosen = []
        for row in unique:
            if counts[row['referenz']] < ZIEL_JE_REFERENZ:
                chosen.append(row)
                counts[row['referenz']] += 1
        for row in unique:
            if len(chosen) >= FAELLE_JE_ROLLE:
                break
            if row not in chosen:
                chosen.append(row)
        chosen.sort(key=lambda r: (-r['zeit'], r['item']['id']))
        for row in unique:
            if row not in chosen:
                rejected.append({'item_id': row['item']['id'], 'rolle': role,
                                 'grund': 'Nicht ausgewaehlt: Fallzahl/Schichtung'})
        distribution = Counter(r['referenz'] for r in chosen)
        startbar = (len(chosen) == FAELLE_JE_ROLLE and distribution['NO-GO'] >= PR2_BLOCK_FEHLER
                    and distribution['GO'] >= PR2_BLOCK_SAUBER)
        result['rollen'][role] = {'anzahl': len(chosen), 'verteilung': dict(distribution),
                                 'startbar': startbar, 'zugelassen_vor_dedup': len(rows),
                                 'unabhaengig': len(unique),
                                 'eingang': dict(Counter((i.get('expected') or {}).get('verdict', 'unbekannt')
                                                        for i in items if metadata(i).get('pruef_art') == role)),
                                 'entscheidbar_vor_dedup': dict(Counter(r['referenz'] for r in rows)),
                                 'ausfaelle': dict(Counter(r['grund'] for r in rejected if r['rolle'] == role)),
                                 'grund': None if startbar else 'Zulassungsluecke: Fallzahl oder PR2-Anfangsblock'}
        for row in chosen:
            fid = role + '-' + _sha(row['independent'].encode())
            folder = root / 'eingaben' / fid
            folder.mkdir(parents=True)
            item_data, prompt_data = _json_bytes(row['item']), row['prompt'].encode('utf-8')
            item_path = root / 'items' / (fid + '.json')
            item_path.parent.mkdir(exist_ok=True)
            item_path.write_bytes(item_data)
            (folder / 'prompt.txt').write_bytes(prompt_data)
            result['faelle'].append({
                'fall': fid, 'rolle': role, 'unabhaengige_id': row['independent'], 'item_id': row['item']['id'],
                'item_datei': item_path.relative_to(root).as_posix(), 'item_sha256': _sha(item_data),
                'prompt_datei': (folder / 'prompt.txt').relative_to(root).as_posix(),
                'prompt_sha256': _sha(prompt_data), 'prompt_zeichen': len(row['prompt']), 'prompt_bytes': len(prompt_data),
                'ursprung': row['origin'], 'referenz': row['referenz'], 'wertung': row['scores'],
                'huelle': row['huelle'], 'eingabestand': row['item']['metadata'],
                'blobs': [{'name': p['name'], 'sha256': p['sha256']} for p in row['item']['input']['papier']]})
    for role, status in result['rollen'].items():
        cases = [f for f in result['faelle'] if f['rolle'] == role]
        block = [f for f in cases if f['referenz'] == 'NO-GO'][:PR2_BLOCK_FEHLER]
        block += [f for f in cases if f['referenz'] == 'GO'][:PR2_BLOCK_SAUBER]
        status['fruehabbruch_block'] = [f['fall'] for f in block]
        status['reihenfolge'] = [f['fall'] for f in block + [f for f in cases if f not in block]]
    data = _json_bytes(result)
    (root / 'manifest.json').write_bytes(data)
    (root / 'manifest.sha256').write_bytes((_sha(data) + '\n').encode('ascii'))
    return result


def prompt_pruefen(root, fall):
    """Call before EACH harness start; no text-mode newline normalization."""
    root = Path(root)
    for field in ('item', 'prompt'):
        data = (root / fall[field + '_datei']).read_bytes()
        if _sha(data) != fall[field + '_sha256']:
            raise ValueError('Hashabweichung: ' + field)
    return data


def pruefgut_exportieren(manifest, root, rolle):
    """Translate to Kennliste/Schluessel, then validate with the REAL loader.

    Frozen input directories are evidence, not runnable repository exports.
    No error locations are invented for the historical binary reference.
    """
    from scripts.bench.gobias.gobias_messung import pr2_lade_pruefgut
    from scripts.bench.pruefreihe2.pruefgut_bau import stand_manifest
    root = Path(root).resolve()
    data = (root / 'manifest.json').read_bytes()
    if (_sha(data) != (root / 'manifest.sha256').read_bytes().decode('ascii').strip()
            or json.loads(data) != manifest):
        raise ValueError('Hashabweichung: Manifest')
    if not manifest['rollen'][rolle]['startbar']:
        raise ValueError(manifest['rollen'][rolle]['grund'])
    cases = {f['fall']: f for f in manifest['faelle'] if f['rolle'] == rolle}
    status = manifest['rollen'][rolle]
    order = [cases[fid] for fid in status['reihenfolge']]
    kenn, sch = [], []
    for f in order:
        prompt_pruefen(root, f)
        folder = (root / f['prompt_datei']).parent
        stand_hash, _n = stand_manifest(folder)
        kenn.append({'fall': f['fall'], 'pruef_art': rolle, 'traeger': f['unabhaengige_id'],
                     'stand_ordner': str(folder), 'stand_manifest_sha256': stand_hash,
                     'fall_datei': str(root / f['prompt_datei']), 'fall_sha256': f['prompt_sha256']})
        sch.append({'fall': f['fall'], 'soll': f['referenz']})
    target = root / ('pr2-' + rolle)
    target.mkdir()  # immutable: no overwrite
    (target / 'kennliste_r1.json').write_bytes(_json_bytes({
        'faelle': kenn, 'reihenfolge': [f['fall'] for f in order],
        'fruehabbruch_block': status['fruehabbruch_block'], 'rauschblock': []}))
    (target / 'schluessel_r1.json').write_bytes(_json_bytes({'faelle': sch}))
    return pr2_lade_pruefgut(1, belege=target)


# Source: experiment_backend.MAX_NEBENLAEUFIGKEIT and E7b: serial starts only.
E7_NEBENLAEUFIGKEIT = 1
# Source: E7b Zeitgrenze: comparison display, NEVER a kill deadline.
E7_VERGLEICH_S = 1198.45
# Source: E7b Zeitgrenze: --timeout 0, existing adapter heartbeat supervision.
E7_TIMEOUT_S = 0


def _sichern(pfad, wert):
    """Caller holds the journal OS lock; flush before atomic publication."""
    temp = pfad.with_name(pfad.name + '.tmp')
    with temp.open('wb') as fh:
        fh.write(_json_bytes(wert))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(temp, pfad)


def _geld(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _adapter(cli, modell, prompt, *, slot, timeout_s, effort, workspace_root,
             prompt_ordner, **_):
    """Transport only; PR2 owns workspace, execution and evaluation.

    Reuse the adapter argv contract; only E7 identity/role flags are replaced.
    No parent timeout: the existing adapter owns heartbeat supervision.
    """
    from scripts.langstack_probe import adapter_argv
    pfad = Path(prompt_ordner) / 'e7-prompt.txt'
    pfad.write_bytes(prompt)
    argv = adapter_argv(cli, modell, pfad, rolle='ks-pruefer', effort=effort,
                        workspace_root=workspace_root, timeout_s=timeout_s,
                        kennung=('3583', slot['welle_id']))
    for flag, value in (('--anlass', slot['anlass']), ('--lauf-rolle', slot['lauf_rolle'])):
        argv[argv.index(flag) + 1] = value
    argv += ['--pruefung-id', slot['pruefung_id'], '--pruef-art', slot['rolle'],
             '--pruef-versuch', str(slot['versuch']), '--pruef-platz', slot['harness']]
    cp = subprocess.run(argv, capture_output=True, stdin=subprocess.DEVNULL, check=False,
                        **verborgen_kwargs())
    # Preserve bytes before parsing, also on nonzero exit or malformed output.
    Path(slot['roh_stdout']).write_bytes(cp.stdout)
    Path(slot['roh_stderr']).write_bytes(cp.stderr)
    envelopes = []
    for line in cp.stdout.splitlines():
        try:
            value = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(value, dict):
            envelopes.append(value)
    if len(envelopes) != 1:
        raise ValueError('Adapter-Huelle fehlt oder mehrdeutig; kein neuer Start')
    huelle = envelopes[0]
    huelle.setdefault('meta', {})['adapter_exit'] = cp.returncode
    return huelle.get('raw_output', ''), huelle


def _anreichern(slot, leser):
    """Reader must return ALL matching observations with complete measured cost.

    None/missing is not zero. Identity ambiguity blocks even if costs are known.
    """
    rows = leser(dict(slot)) if leser is not None else []
    history = slot.setdefault('messung_historie', [])
    if rows not in history:
        history.append(rows)
    if not rows:
        # A missing new measurement does not retract a persisted observation.
        return
    old = {k: slot.get(k) for k in ('huelle_id', 'trace_id', 'kosten_usd')}
    conflict = len(rows) != 1
    if not conflict:
        row = rows[0]
        conflict = any(old[k] is not None and row.get(k) is not None
                       and old[k] != row[k] for k in old)
        conflict = conflict or not row.get('huelle_id') or not row.get('trace_id')
    if conflict:
        slot['messkonflikt'] = {'bisher': old, 'neu': rows}
        return  # Keep measured costs; ambiguity is a visible starts barrier.
    slot['messung'] = rows
    for k in ('huelle_id', 'trace_id'):
        slot[k] = row[k]
    if _geld(row.get('kosten_usd')):
        slot['kosten_usd'] = row['kosten_usd']


def _pr2_versuch(fall, prompt, slot, root, *, modell, effort, adapter, sitzung_leser,
                 arbeitsbasis):
    """Use PR2's actual single-attempt primitive, NOT ein_aufruf's retry loop.

    E7 must supply frozen bytes (no pr2_prompt wrapper/newline normalization),
    bind identity and reserve before this call. Existing PR2 stays unchanged.
    """
    from scripts.bench.gobias.gobias_messung import (
        PR2_ROLLE,
        Pr2Laeufer,
        pr2_pruefgut_modul,
        pr2_sitzung_lesen,
    )
    rollen_bytes = PR2_ROLLE.read_bytes()
    transportfehler = []

    def rufen(cli, model, _text, **options):
        options['timeout_s'] = E7_TIMEOUT_S
        try:
            answer, envelope = adapter(cli, model, prompt, slot=slot, **options)
        except Exception as exc:
            transportfehler.append(str(exc))
            raise
        _sichern(Path(slot['roh_datei']), {'antwort': answer, 'huelle': envelope})
        return answer, envelope

    laeufer = Pr2Laeufer(
        cli=slot['harness'], modell=modell, effort=effort, pg=pr2_pruefgut_modul(),
        ziel=root / 'pr2.jsonl', antworten_log=root / 'antworten.jsonl',
        fehler_log=root / 'fehler.jsonl', ausfaelle=root / 'ausfaelle.md',
        rollen_bytes=rollen_bytes, rollen_sha=_sha(rollen_bytes), rufe_fn=rufen,
        sitzung_fn=sitzung_leser or pr2_sitzung_lesen, lauf_basis=arbeitsbasis)
    laeufer.texte[fall['fall']] = prompt.decode('utf-8')
    laeufer.prompts[fall['fall']] = prompt.decode('utf-8')
    satz, antwort, fehler, aussen = laeufer._ein_versuch(fall, 1, slot['versuch'])
    if transportfehler:
        raise RuntimeError('Unklarer Adapter-Start: ' + '; '.join(transportfehler))
    satz['endgueltig'] = True  # this explicit E7 attempt, no automatic retry
    laeufer.schreibe(satz, antwort=antwort, fehlertext=fehler, aussen_roh=aussen)
    return satz


def lauf(manifest_datei, journal, *, budget_usd=None, reservierung_usd=None,
         harness_paar=('pi', 'opencode'), modell, effort, versionen,
         steuercommit, versuch=1, adapter=None, sitzung_leser=None,
         messung_leser=None, prozess_leser=None, arbeitsbasis=None, rollen=None,
         freigaben=None, faelle_je_rolle=None):
    """Serial E7 reservation/resume; injected readers never start a model.

    Journal directory defaults at the CLI to _runtime/3583/e7/. A missing
    budget/estimate/cost or ambiguous earlier start blocks EVERY new start.
    Version/effort/control commit are caller-supplied preflight facts, frozen in
    the head. No provider fallback, no best-of/last-result selection.
    """
    from filelock import FileLock

    from scripts.bench.gobias.gobias_messung import (
        _PR2_LAUFAUSFALL_KAT,
        PR2_SERIEN_STOPP,
        pr2_lade_pruefgut,
    )
    if set(harness_paar) != {'pi', 'opencode'} or len(harness_paar) != 2:
        raise ValueError('Harness-Paar muss genau pi/opencode enthalten')
    if type(versuch) is not int or versuch < 1:
        raise ValueError('Versuch muss ausdruecklich positiv sein')
    if not modell or not effort or not steuercommit or any(not versionen.get(h) for h in harness_paar):
        raise ValueError('Modell/Denkstufe/Steuercommit/CLI-Version fehlen')
    manifest_datei = Path(manifest_datei).resolve()
    root = manifest_datei.parent
    data = manifest_datei.read_bytes()
    mh = _sha(data)
    if mh != (root / 'manifest.sha256').read_text(encoding='ascii').strip():
        raise ValueError('Hashabweichung: Manifest')
    manifest = json.loads(data)
    # Source: E7e probe selection; omitted switch retains the complete role set.
    if faelle_je_rolle is not None:
        if not faelle_je_rolle or any(r not in manifest['rollen'] for r in faelle_je_rolle):
            raise ValueError('Fallauswahl: unbekannte Rolle oder leere Auswahl')
        for role, count in faelle_je_rolle.items():
            if (type(count) is not int or count < 1
                    or count > len(manifest['rollen'][role]['reihenfolge'])):
                raise ValueError('Fallauswahl: Fallzahl ungueltig oder zu gross fuer ' + role)
        if rollen is not None and set(rollen) != set(faelle_je_rolle):
            raise ValueError('Fallauswahl und Rollen muessen uebereinstimmen')
    selected = (list(faelle_je_rolle) if faelle_je_rolle is not None else
                list(manifest['rollen'])) if rollen is None else list(rollen)
    if not selected or len(selected) != len(set(selected)) or any(r not in manifest['rollen'] for r in selected):
        raise ValueError('Rollen fehlen oder sind nicht eindeutig im Manifest')
    if faelle_je_rolle is not None:
        # Source: cr-4; selection is a set, canonical role order must survive resume.
        selected = [r for r in ROLLEN if r in selected]
    if not all(manifest['rollen'][r]['startbar'] for r in selected):
        raise ValueError('Zulassungsluecke: Manifest nicht startbar')
    # E7d owns the write/worktree/diff contract; never run build as a reviewer.
    if 'bau' in selected:
        raise ValueError('❓ Bau: Export-/Rechtenachweis fehlt; E7d ist nur offline angebunden; '
                         'Pruefrollen ausdruecklich mit --rollen waehlen')
    target = Path(journal).resolve()
    target.mkdir(parents=True, exist_ok=True)
    # Zero is a nonblocking OS-lock acquisition, NOT a running-model deadline.
    with FileLock(str(target / 'journal.lock'), timeout=0):
        jp = target / 'journal.json'
        kopf = {'manifest_sha256': mh, 'harness_paar': list(harness_paar),
                'modell': modell, 'effort': effort, 'versionen': versionen, 'rollen': selected,
                'steuercommit': steuercommit, 'nebenlaeufigkeit': E7_NEBENLAEUFIGKEIT,
                'timeout_s': E7_TIMEOUT_S, 'vergleich_s': E7_VERGLEICH_S,
                'arbeitsbasis': str(Path(arbeitsbasis).resolve()) if arbeitsbasis else None}
        if faelle_je_rolle is not None:
            kopf['faelle_je_rolle'] = dict(faelle_je_rolle)
        state = json.loads(jp.read_bytes()) if jp.exists() else {'kopf': kopf, 'slots': []}
        if state['kopf'] != kopf:
            raise ValueError('Journal gehoert zu anderen Bedingungen')
        _sichern(jp, state)
        # Reconcile disk evidence and process state BEFORE considering any spawn.
        for slot in state['slots']:
            if slot['status'] != 'abgeschlossen':
                slot['prozesszustand'] = prozess_leser(dict(slot)) if prozess_leser else 'unbestimmbar'
                slot['roh_vorhanden'] = Path(slot['roh_datei']).exists()
                end = Path(slot['abschluss_datei'])
                if end.exists():
                    slot['ergebnis'] = json.loads(end.read_bytes())
                    slot['status'] = 'abgeschlossen'
                else:
                    slot['status'] = 'unbekannt'
            _anreichern(slot, messung_leser)
        for key, reason in (freigaben or {}).items():
            matches = [s for s in state['slots'] if s['schluessel'] == key]
            if (len(matches) != 1 or not isinstance(reason, str) or not reason.strip()
                    or matches[0]['status'] != 'unbekannt' or versuch <= matches[0]['versuch']
                    or matches[0].get('prozesszustand') == 'lebt'):
                raise ValueError('Freigabe braucht unbekannten alten Slot, neuen Versuch und Ursachen-Grund; kein lebender Prozess')
            approval = {'grund': reason.strip(), 'neuer_versuch': versuch}
            if approval not in matches[0].setdefault('freigaben', []):
                matches[0]['freigaben'].append(approval)
        _sichern(jp, state)

        def blockgrund(*, vor_start=True):
            state['kosten_fehlend'] = sum(s['kosten_usd'] is None for s in state['slots'])
            if any(s['status'] == 'unbekannt' and not any(
                    f['neuer_versuch'] == versuch for f in s.get('freigaben', []))
                    for s in state['slots']):
                return 'Unbekannter Startstatus'
            if any(s.get('messkonflikt') for s in state['slots']):
                return 'Widerspruechliche Messung; Ursachen klaeren'
            if state['kosten_fehlend']:
                return 'Kosten oder eindeutiger Huellen-Link fehlen'
            # Keep the existing PR2 consecutive-outage rule; no retry loop.
            for harness in harness_paar:
                history = [s for s in state['slots'] if s['harness'] == harness]
                if len(history) >= PR2_SERIEN_STOPP and all(
                        s.get('ergebnis', {}).get('kat') in _PR2_LAUFAUSFALL_KAT
                        for s in history[-PR2_SERIEN_STOPP:]):
                    return 'PR2 Serien-Stopp: ' + harness
            if not vor_start:
                return None
            if not _geld(budget_usd) or not _geld(reservierung_usd):
                return 'Ausdrueckliches Budget oder Reservierung fehlt'
            gemessen = sum(s['kosten_usd'] for s in state['slots'])
            offen = sum(max(s['reserviert_usd'] - s['kosten_usd'], 0)
                        for s in state['slots'] if s['status'] != 'abgeschlossen')
            if gemessen + offen + reservierung_usd > budget_usd:
                return 'Dollarbudget erschoepft'
            return None

        by_id = {f['fall']: f for f in manifest['faelle']}
        for role in selected:
            status = manifest['rollen'][role]
            order = status['reihenfolge']
            if faelle_je_rolle is not None:
                order = order[:faelle_je_rolle[role]]
            for i, fid in enumerate(order):
                paar = harness_paar if i % 2 == 0 else harness_paar[::-1]
                for harness in paar:
                    key = _sha(_json_bytes([mh, fid, harness, versuch]))
                    if any(s['schluessel'] == key for s in state['slots']):
                        continue
                    state['stoppgrund'] = blockgrund()
                    if state['stoppgrund']:
                        _sichern(jp, state)
                        return state
                    prompt = prompt_pruefen(root, by_id[fid])
                    # Consume the REAL loader, including head/block validation.
                    pgroot = root / ('pr2-' + role)
                    if not pgroot.exists():
                        pruefgut_exportieren(manifest, root, role)
                    pg = pr2_lade_pruefgut(1, belege=pgroot)
                    fall = next(f for f in pg['faelle'] if f['fall'] == fid)
                    ident = 'e7-' + uuid.uuid4().hex
                    slot = {'schluessel': key, 'manifest_sha256': mh, 'fall': fid,
                            'harness': harness, 'versuch': versuch, 'rolle': role,
                            'kennung': ident, 'pruefung_id': ident, 'welle_id': ident,
                            'anlass': 'pruefung', 'lauf_rolle': {'plan': 'pruefer-plan',
                            'audit': 'pruefer-audit', 'kontra': 'kontra'}[role],
                            'status': 'reserviert', 'reserviert_usd': reservierung_usd,
                            'budget_usd': budget_usd,
                            'kosten_usd': None, 'huelle_id': None, 'trace_id': None,
                            'roh_datei': str(target / (key + '.roh.json')),
                            'roh_stdout': str(target / (key + '.stdout')),
                            'roh_stderr': str(target / (key + '.stderr')),
                            'abschluss_datei': str(target / (key + '.abschluss.json'))}
                    state['slots'].append(slot)
                    _sichern(jp, state)  # reservation BEFORE any spawn
                    slot['status'] = 'gestartet'
                    _sichern(jp, state)
                    try:
                        result = _pr2_versuch(fall, prompt, slot, target, modell=modell,
                                             effort=effort, adapter=adapter or _adapter,
                                             sitzung_leser=sitzung_leser, arbeitsbasis=arbeitsbasis)
                        _sichern(Path(slot['abschluss_datei']), result)
                        slot['ergebnis'], slot['status'] = result, 'abgeschlossen'
                        _sichern(jp, state)  # result survives reader/network failure
                        _anreichern(slot, messung_leser)
                    except BaseException:
                        if slot['status'] != 'abgeschlossen':
                            slot['status'] = 'unbekannt'
                        _sichern(jp, state)
                        raise
                    _sichern(jp, state)
        state['stoppgrund'] = blockgrund(vor_start=False)
        _sichern(jp, state)
        return state


def _bau_ziel(ticket, laufwurzel):
    """Fresh ordinary directories only; never resolve away a link/junction."""
    ticket = Path(ticket).absolute()
    root = Path(laufwurzel).absolute()
    if ('..' in ticket.parts or '..' in root.parts
            or not ticket.is_dir() or root == ticket or not root.is_relative_to(ticket)
            or '.git' in root.relative_to(ticket).parts):
        raise ValueError('Ziel muss frisch unter der Ticket-Laufwurzel liegen')
    for path in (ticket, *ticket.parents, root, *root.parents):
        if (path.is_symlink() or path.is_junction()
                or (path / '.git').is_dir()):
            raise ValueError('Ziel enthaelt Link/Junction oder fremden Git-Hauptbaum')
    if root.exists():
        raise ValueError('Ziel ist nicht frisch; keine Wiederholung oder Loeschung')
    return root


def _bau_stand(workspace):
    """Byte inventory including binary files; reject outward filesystem links."""
    if workspace.is_symlink() or workspace.is_junction() or not workspace.is_dir():
        raise ValueError('Ziel/Stand ist kein gewoehnlicher Laufordner')
    files = {}
    for path in sorted(workspace.rglob('*')):
        if path.is_symlink() or path.is_junction() or path.name == '.git':
            raise ValueError('Ziel/Stand enthaelt Link oder Git-Verwaltung')
        if path.is_file():
            files[path.relative_to(workspace).as_posix()] = path.read_bytes()
        elif not path.is_dir():
            raise ValueError('Ziel/Stand enthaelt Spezialdatei')
    return files


def _bau_hashes(files):
    return {name: _sha(data) for name, data in files.items()}


def _bau_erstaudit(slot, *, huellen_leser, bewerter, score_leser):
    """Validate one isolated wave BEFORE the existing scorer can write to it.

    audit_zuordnung owns temporal/round-book semantics, not the adapter exit.
    The injected bewerter has werte_fuer_welle's signature; no second scorer.
    """
    from scripts.langfuse_bewertung import AUDIT_ZUORDNUNG_MARKE
    rows = huellen_leser(slot['welle_id'])
    if (not rows or any(h['extra']['metadata'].get('welle_id') != slot['welle_id']
                        for h in rows)
            or len({h['id'] for h in rows}) != len(rows)):
        raise ValueError('Audit: fremde Welle oder doppelte Huelle')
    builds = [h for h in rows if h['extra']['metadata'].get('anlass') == 'bau']
    if (len(builds) != 1 or builds[0]['id'] != slot['huelle_id']
            or builds[0]['extra']['metadata'].get('model') != slot['modell']):
        raise ValueError('Audit: nicht genau diese Bau-Huelle')
    audits = [h for h in rows if h['extra']['metadata'].get('pruef_art') == 'audit']
    if any(h['extra']['metadata'].get('pruefung_id') != slot['audit_id'] for h in audits):
        raise ValueError('Audit: fremdes Rundenbuch')
    expected_models = {str(i): p['modell'] for i, p in enumerate(slot['audit_fassung']['pruefer'])}
    for h in audits:
        meta = h['extra']['metadata']
        if (meta.get('model') != expected_models.get(meta.get('pruef_platz'))
                or str(meta.get('pruef_versuch')) != '1'):
            raise ValueError('Audit: fremde Prueferfassung oder kein Erstaudit')
    value, reason = audit_zuordnung(rows)[slot['huelle_id']]
    slot['audit_go_runde1'], slot['audit_grund'] = None, reason
    slot['audit_scores'] = []
    if value is None:
        return  # Missing slots/outage are unknown, NEVER zero or historical GO.
    bewerter(slot['welle_id'])
    scores = score_leser(slot['welle_id'])
    own = [s for s in scores if s.get('name') == AUDIT_GO_NAME]
    if (len(own) != 1
            or (own[0].get('subject') or {}).get('kind') != 'observation'
            or (own[0].get('subject') or {}).get('id') != slot['huelle_id']
            or type(own[0].get('value')) is not bool
            or int(own[0]['value']) != value
            or AUDIT_ZUORDNUNG_MARKE not in (own[0].get('comment') or '').split('; ')):
        raise ValueError('Audit: Score gehoert nicht eindeutig zur Bau-Huelle')
    slot['audit_go_runde1'] = value
    slot['audit_scores'] = own


def baupaar(*, ticket, laufwurzel, vorher_commit, auftrag, modell, bauer_familie,
            effort, audit_fassung, export_rechte_nachweis, exporteur, adapter,
            gegencheck, huellen_leser, bewerter, score_leser=None,
            manifest_sha256=None, fall=None, versuch=1, offline=True, patcher=None):
    """E7d offline consumer seam; NOT evidence of a working live export.

    exporteur(commit, ziel) wraps exportiere_stand only AFTER its location/right
    contract is proven. Until then tests supply a fake; no default calls the
    destructive exporter. adapter uses build.run_adapter's keyword contract;
    gegencheck is an injected bridge to the existing audit invocation/round book.
    bewerter is werte_fuer_welle; readers are complete wave/score snapshots.
    A string label is provenance, NOT an OS isolation proof. Live stays locked.
    """
    if not export_rechte_nachweis or not callable(exporteur):
        raise ValueError('Export-/Rechtenachweis fehlt; Bau-Livepaar bleibt unbekannt')
    if not offline:
        raise ValueError('❓ Export-/Rechteweg nicht live nachgewiesen; Bau-Livepaar bleibt unbekannt')
    root = _bau_ziel(ticket, laufwurzel)
    reviewers = audit_fassung['pruefer']
    # Source: E7d, stage mittel requires two approved independent families.
    if len(reviewers) != 2 or len({p['familie'] for p in reviewers}) != 2:
        raise ValueError('Audit braucht zwei verschiedene Familien')
    if bauer_familie in {p['familie'] for p in reviewers}:
        raise ValueError('Audit: Selbstpruefung verboten')
    if (not all(p['modell'] and p['familie'] for p in reviewers)
            or not all(audit_fassung[k] for k in ('auftrag', 'lesefassung', 'freigabe_beleg'))
            or not all(callable(f) for f in (adapter, gegencheck, huellen_leser, bewerter,
                                            score_leser))):
        raise ValueError('Audit: feste freigegebene Fassung/Schnittstelle fehlt')
    if not vorher_commit or not isinstance(auftrag, bytes) or not auftrag:
        raise ValueError('Vorher-Commit und Auftrag als Bytes erforderlich')
    frozen_audit = _json_bytes(audit_fassung)
    prompt_hash = _sha(auftrag)
    # Reuse E7b's manifest/fall/harness/attempt key, never a new pair calculator.
    mh = manifest_sha256 or _sha(_json_bytes([vorher_commit, prompt_hash]))
    fid = fall or _sha(_json_bytes([vorher_commit, prompt_hash]))
    root.mkdir(parents=True, exist_ok=False)
    state = {'kopf': {'manifest_sha256': mh, 'vorher_commit': vorher_commit,
                      'modell': modell, 'effort': effort, 'offline': True,
                      'export_rechte_nachweis': export_rechte_nachweis,
                      'audit_fassung_sha256': _sha(frozen_audit)}, 'slots': []}
    journal = root / 'journal.json'
    _sichern(journal, state)
    starts = []
    # Export BOTH before either build, so a changed source cannot bias side B.
    for harness in ('pi', 'opencode'):
        side = root / harness
        side.mkdir()
        workspace = side / 'baum'
        workspace.mkdir()
        exporteur(vorher_commit, workspace)
        starts.append(_bau_stand(workspace))
    if starts[0] != starts[1]:
        raise ValueError('Startbaum nicht bytegleich')
    for harness, before in zip(('pi', 'opencode'), starts):
        side = root / harness
        workspace = side / 'baum'
        prompt_file = side / 'auftrag.txt'
        prompt_file.write_bytes(auftrag)
        wid = 'e7-bau-' + uuid.uuid4().hex
        slot = {'schluessel': _sha(_json_bytes([mh, fid, harness, versuch])),
                'manifest_sha256': mh, 'fall': fid, 'harness': harness, 'versuch': versuch,
                'rolle': 'bau', 'modell': modell, 'welle_id': wid, 'kennung': wid,
                'audit_id': 'e7-audit-' + uuid.uuid4().hex,
                'vorher_commit': vorher_commit, 'prompt_sha256': prompt_hash,
                'start_hashes': _bau_hashes(before), 'status': 'reserviert',
                'kosten_usd': None, 'audit_go_runde1': None,
                'audit_fassung': json.loads(frozen_audit)}
        slot['startbaum_sha256'] = _sha(_json_bytes(slot['start_hashes']))
        state['slots'].append(slot)
        _sichern(journal, state)  # reservation precedes any adapter invocation
        try:
            if _bau_stand(workspace) != before or prompt_file.read_bytes() != auftrag:
                raise ValueError('Startbaum/Prompt vor Start veraendert')
            slot['status'] = 'gestartet'
            _sichern(journal, state)
            envelope = adapter(cli=harness, model=modell, prompt_file=prompt_file,
                               timeout=E7_TIMEOUT_S, effort=effort, welle_id=wid,
                               set_id='3583', workspace_root=workspace,
                               control_root=side, rolle='ks-maschine', lauf_rolle='bauer')
            slot['adapter_huelle'] = envelope
            _sichern(side / 'adapter.json', envelope)
            if 'patch' in envelope:
                if patcher is None:
                    from scripts.bench.pruefreihe2.pruefgut_bau import wende_patch_an
                    patcher = wende_patch_an
                patcher(workspace, envelope['patch'])
            after = _bau_stand(workspace)
            import difflib
            diff = b''.join(
                line for name in sorted(before.keys() | after.keys())
                for line in difflib.diff_bytes(
                    difflib.unified_diff, before.get(name, b'').splitlines(keepends=True),
                    after.get(name, b'').splitlines(keepends=True),
                    fromfile=('a/' + name).encode(), tofile=('b/' + name).encode()))
            (side / 'ergebnis.diff').write_bytes(diff)
            slot['end_hashes'] = _bau_hashes(after)
            slot['endbaum_sha256'] = _sha(_json_bytes(slot['end_hashes']))
            slot['diff_sha256'] = _sha(diff)
            slot['status'] = 'gebaut'
            _sichern(side / 'kontrollstand.json', slot)
            _sichern(journal, state)
            # Reader binds the actual observation, not an invented envelope ID.
            rows = huellen_leser(wid)
            builds = [h for h in rows if h['extra']['metadata'].get('anlass') == 'bau'
                      and h['extra']['metadata'].get('welle_id') == wid]
            if len(builds) != 1:
                raise ValueError('Audit: Bau-Huelle fehlt oder mehrdeutig')
            slot['huelle_id'] = builds[0]['id']
            slot['trace_id'] = builds[0]['trace_id']
            if any(s.get('huelle_id') == slot['huelle_id']
                   or s.get('trace_id') == slot['trace_id'] for s in state['slots'][:-1]):
                raise ValueError('Audit: Bau-Huelle/Trace gehoert schon zur anderen Seite')
            gegencheck(welle_id=wid, pruefung_id=slot['audit_id'], stufe='mittel',
                       fassung=json.loads(frozen_audit), workspace_root=workspace,
                       rundenbuch=side / 'rundenbuch' / (slot['audit_id'] + '.json'),
                       diff=side / 'ergebnis.diff')
            if _bau_stand(workspace) != after:
                raise ValueError('Audit hat Ergebnis veraendert; keine Nachbesserung vor Wertung')
            _bau_erstaudit(slot, huellen_leser=huellen_leser,
                          bewerter=bewerter, score_leser=score_leser)
            slot['status'] = 'abgeschlossen'
        except (OSError, ValueError, RuntimeError) as exc:
            slot['status'] = 'unbekannt'
            slot['audit_go_runde1'] = None
            slot['audit_grund'] = str(exc)
            _sichern(journal, state)
            # No retry or side-B start after ambiguous adapter/audit failure.
            return state
        _sichern(journal, state)
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    snapshot = sub.add_parser('schnappschuss', help='Bestandsleser einmal lesen und als UTF-8 einfrieren')
    snapshot.add_argument('--datensatz', action='append', required=True,
                          help='Nur ausdruecklich genannte Pruefdatensaetze lesen; Bau gesperrt (E7d)')
    snapshot.add_argument('--ausgabe', type=Path, required=True)
    manifest = sub.add_parser('manifest', help='Offline-Schnappschuss zulassen und PR2-Vertrag exportieren')
    manifest.add_argument('--schnappschuss', type=Path, required=True)
    manifest.add_argument('--ausgabe', type=Path, required=True)
    runner = sub.add_parser('lauf', help='E7b: serieller PR2-Anschluss mit Reservierung/Resume')
    runner.add_argument('--manifest', type=Path, required=True)
    runner.add_argument('--journal', type=Path, default=Path('_runtime/3583/e7'))
    runner.add_argument('--budget-usd', type=float, help='Ohne Budget kein Start; kein Echtzeit-Spend-Cap')
    runner.add_argument('--reservierung-usd', type=float, help='Explizite Preisschaetzung je Start; fehlt = Sperre')
    runner.add_argument('--harness-paar', nargs=2, default=['pi', 'opencode'])
    runner.add_argument('--rollen', nargs='+', choices=ROLLEN,
                        help='Explizite Rollenauswahl; Bau bleibt ohne Export-/Rechtenachweis gesperrt')
    runner.add_argument('--faelle-je-rolle', nargs='+', metavar='ROLLE=N',
                        help='Nur die ersten N zugelassenen Faelle je genannter Rolle; im Journal eingefroren')
    runner.add_argument('--modell', required=True)
    runner.add_argument('--effort', required=True)
    runner.add_argument('--pi-version', required=True)
    runner.add_argument('--opencode-version', required=True)
    runner.add_argument('--steuercommit', required=True)
    runner.add_argument('--versuch', type=int, default=1)
    runner.add_argument('--freigabe', action='append', nargs=2, metavar=('SLOT', 'GRUND'),
                        help='Nach Ursachenklärung unbekannten alten Slot für diesen neuen Versuch freigeben')
    runner.add_argument('--arbeitsbasis', type=Path,
                        help='PR2-Tempbasis auf Nicht-Repo-Laufwerk; PR2-Abdichtung unveraendert')
    runner.add_argument('--messungen', type=Path, help='Offline-Join: Kennung -> Liste eindeutiger Messungen')
    args = parser.parse_args(argv)
    if args.command == 'schnappschuss':
        schnappschuss_schreiben(args.datensatz, args.ausgabe)
        return 0
    if args.command == 'lauf':
        try:
            auswahl = _fallauswahl(args.faelle_je_rolle) if args.faelle_je_rolle is not None else None
        except argparse.ArgumentTypeError as exc:
            parser.error(str(exc))

        def messungen(slot):
            # Re-read per completion/resume: ingestion enrichment is not a spawn.
            return json.loads(args.messungen.read_bytes()).get(slot['kennung'], []) if args.messungen else []
        state = lauf(args.manifest, args.journal, budget_usd=args.budget_usd,
                     reservierung_usd=args.reservierung_usd, harness_paar=tuple(args.harness_paar),
                     modell=args.modell, effort=args.effort,
                     versionen={'pi': args.pi_version, 'opencode': args.opencode_version},
                     steuercommit=args.steuercommit, versuch=args.versuch, messung_leser=messungen,
                     arbeitsbasis=args.arbeitsbasis, rollen=args.rollen,
                     freigaben=dict(args.freigabe or []), faelle_je_rolle=auswahl)
        print(json.dumps({'stoppgrund': state['stoppgrund'], 'kosten_fehlend': state['kosten_fehlend'],
                          'vergleich_s': E7_VERGLEICH_S}))
        return 2 if state['stoppgrund'] else 0
    result = manifest_bauen(json.loads(args.schnappschuss.read_bytes()), args.ausgabe)
    for role, status in result['rollen'].items():
        if status['startbar']:
            pruefgut_exportieren(result, args.ausgabe, role)
        else:
            print(f"{role}: {status['grund']} ({status['anzahl']}/{FAELLE_JE_ROLLE})")
    return 0 if result['rollen'] and all(s['startbar'] for s in result['rollen'].values()) else 2


if __name__ == '__main__':
    raise SystemExit(main())
