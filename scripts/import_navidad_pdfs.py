#!/usr/bin/env python3
"""Importa horarios y resultados de las finales de la Copa Navidad. Nunca escribe datos de Liga.

Lee pdfs-copa/<temporada>/navidad/{HORARIOS,RESULTADOS}_{F7,F11,FSALA}_FINALCOPANAVIDAD_AAAAMMDD[_vNN].pdf
y genera data/copa-navidad/<temporada>/finales.json. Cada final se asigna a su división
buscando a los dos equipos en las clasificaciones de Liga (el PDF de F7 no la indica).
Las tandas de penaltis no vienen en el PDF: se anotan a mano en penaltis.json, en la misma
carpeta, como {"f11": {"local": 3, "visitante": 4}}, y deben cuadrar con el «(Clasificado)» del PDF.
"""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

import pdfplumber

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r'(HORARIOS|RESULTADOS)_(F7|F11|FSALA)_FINALCOPANAVIDAD_(\d{8})(?:_v(\d{2}))?\.pdf$')
SPORTS = {
    'F7': {'divisiones': ['1dvf7', '2dvf7', '3dvf7', '4dvf7'], 'finales': 4,
           'marca': r'FINAL(ES)? F7\b|COPA NAVIDAD F7\b'},
    'F11': {'divisiones': ['f11'], 'finales': 1, 'marca': r'FINAL F11\b|COPA NAVIDAD F11\b'},
    'FSALA': {'divisiones': ['fs'], 'finales': 1, 'marca': r'FINAL (COPA NAVIDAD )?FS\b|FUTBOL SALA\b'},
}
ORDER = ['1dvf7', '2dvf7', '3dvf7', '4dvf7', 'f11', 'fs']


def normalize(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', s.upper()) if not unicodedata.combining(c)).split())


def league_teams(data_dir, season, codes):
    """{nombre normalizado: (division, nombre)} from the latest league table of each division."""
    teams = {}
    for code in codes:
        files = sorted((data_dir / season / code).glob('j*.json'))
        if not files:
            raise ValueError(f'Faltan datos de Liga de {code} para asignar las finales')
        last = max((json.loads(f.read_text(encoding='utf-8')) for f in files), key=lambda d: d['jornada'])
        for row in last['clasificacion']:
            teams[normalize(row['equipo'])] = (code, row['equipo'])
    return teams


def pretty_field(raw):
    """'CAMPO PATRICIA CHAMORRO F7 C1 - Hierba Artificial' -> 'Campo Patricia Chamorro F7 · C1'."""
    name = raw.split(' - ')[0].strip()
    words = []
    for w in name.split():
        words.append(w if re.fullmatch(r'(F\d+|C\d+)', w) else w.capitalize())
    text = ' '.join(words).replace('Pabellon', 'Pabellón')
    return re.sub(r' (C\d+)$', r' · \1', text)


def parse_pdf(path, sport, season, teams, results=False):
    matches = []
    with pdfplumber.open(path) as pdf:
        full = '\n'.join(p.extract_text() or '' for p in pdf.pages)
        norm = normalize(full)
        edition = re.search(r'COPA (?:DE )?NAVIDAD (?:F7 |F11 |FS )?(\d{4})', norm)
        if not edition or season not in full:
            raise ValueError(f'{path.name}: no es un PDF de la Copa Navidad de la temporada {season}')
        if not re.search(SPORTS[sport]['marca'], norm):
            raise ValueError(f'{path.name}: el deporte del documento no coincide con el nombre del archivo')
        for page in pdf.pages:
            words = page.extract_words()
            for date in [w for w in words if re.fullmatch(r'\d{2}-\d{2}-\d{4}', w['text'])]:
                y = date['top']
                # Results PDFs print the score above the date and the names up to two lines higher.
                block = [w for w in words if y - (26 if results else 12) <= w['top'] <= y + 30]
                names = [w for w in block if w['top'] < y + 9 and w['text'] != '(Clasificado)'
                         and (not results or w['top'] >= y - 18)]
                left = ' '.join(w['text'] for w in names if w['x0'] < page.width * .44)
                right = ' '.join(w['text'] for w in names if w['x0'] > page.width * .56)
                home, away = teams.get(normalize(left)), teams.get(normalize(right))
                if not home or not away:
                    raise ValueError(f'{path.name}: equipo no reconocido en la Liga: {left} / {right}')
                if home[0] != away[0]:
                    raise ValueError(f'{path.name}: {home[1]} y {away[1]} no son de la misma división')
                times = [w['text'] for w in block if re.fullmatch(r'\d{2}:\d{2}', w['text'])]
                field = ' '.join(w['text'] for w in block if w['top'] > y + 17)
                if len(times) != 1 or not field.startswith('Campo:'):
                    raise ValueError(f'{path.name}: hora o campo incompletos')
                datetime.strptime(times[0], '%H:%M')
                match = {
                    'division': home[0], 'local': home[1], 'visitante': away[1],
                    'fecha': datetime.strptime(date['text'], '%d-%m-%Y').date().isoformat(),
                    'hora': times[0], 'campo': pretty_field(field.removeprefix('Campo:').strip()),
                    'estado': 'programado', 'goles_local': None, 'goles_visitante': None,
                    'fuente': path.name,
                }
                if results:
                    score = [w for w in block if w['top'] < y - 18 and page.width * .44 <= w['x0'] <= page.width * .56]
                    goals = re.fullmatch(r'(\d+)-(\d+)', ''.join(w['text'] for w in score))
                    marks = [w for w in block if w['text'] == '(Clasificado)']
                    if not goals or len(marks) != 1:
                        raise ValueError(f'{path.name}: marcador o clasificado ilegibles en {home[1]} - {away[1]}')
                    match.update(estado='jugado', goles_local=int(goals[1]), goles_visitante=int(goals[2]),
                                 ganador='local' if marks[0]['x0'] < page.width / 2 else 'visitante')
                    a, b = match['goles_local'], match['goles_visitante']
                    if a != b and match['ganador'] != ('local' if a > b else 'visitante'):
                        raise ValueError(f'{path.name}: el clasificado no coincide con el marcador de {home[1]} - {away[1]}')
                matches.append(match)
    expected = SPORTS[sport]['finales']
    if len(matches) != expected:
        raise ValueError(f'{path.name}: se esperaban {expected} finales y hay {len(matches)}')
    divisions = [m['division'] for m in matches]
    if len(set(divisions)) != len(divisions):
        raise ValueError(f'{path.name}: una división aparece en dos finales')
    return int(edition[1]), matches


def latest(items, label):
    items.sort(key=lambda x: x[0])
    newest = items[-1][0]
    candidates = [p for v, p in items if v == newest]
    if len({hashlib.sha256(p.read_bytes()).hexdigest() for p in candidates}) != 1:
        raise ValueError(f'{label}: versiones con misma fecha y revisión pero distinto contenido')
    return candidates[0]


def load_penalties(folder):
    path = folder / 'penaltis.json'
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding='utf-8'))
    for code, shootout in data.items():
        if code not in ORDER or set(shootout) != {'local', 'visitante'} \
                or not all(isinstance(v, int) and v >= 0 for v in shootout.values()) \
                or shootout['local'] == shootout['visitante']:
            raise ValueError(f'penaltis.json: entrada inválida para {code}')
    return data


def apply_penalties(finals, penalties):
    by_division = {f['division']: f for f in finals}
    for code, shootout in penalties.items():
        f = by_division.get(code)
        if not f or f['estado'] != 'jugado' or f['goles_local'] != f['goles_visitante']:
            raise ValueError(f'penaltis.json: la final de {code} no acabó en empate')
        if f['ganador'] != ('local' if shootout['local'] > shootout['visitante'] else 'visitante'):
            raise ValueError(f'penaltis.json: la tanda de {code} no coincide con el clasificado del PDF')
        f['penaltis_local'], f['penaltis_visitante'] = shootout['local'], shootout['visitante']


def build(folder, season, data_dir):
    versions = {}
    for path in sorted(folder.rglob('*.pdf')):
        m = NAME.fullmatch(path.name)
        if not m:
            raise ValueError(f'Nombre inválido: {path.name}; usa HORARIOS_F7_FINALCOPANAVIDAD_AAAAMMDD.pdf '
                             'o RESULTADOS_F7_FINALCOPANAVIDAD_AAAAMMDD.pdf')
        kind, sport, stamp, rev = m.groups()
        datetime.strptime(stamp, '%Y%m%d')
        versions.setdefault(sport, {}).setdefault(kind, []).append(((stamp, int(rev or 1)), path))
    if not versions:
        return None
    finals, editions, sources = [], set(), []
    for sport, kinds in sorted(versions.items()):
        teams = league_teams(data_dir, season, SPORTS[sport]['divisiones'])
        parsed = {}
        for kind in ('HORARIOS', 'RESULTADOS'):
            if kind in kinds:
                path = latest(kinds[kind], f'{kind} {sport}')
                edition, matches = parse_pdf(path, sport, season, teams, results=kind == 'RESULTADOS')
                editions.add(edition)
                parsed[kind] = {f['division']: f for f in matches}
                sources.append(path.name)
        scheduled, played = parsed.get('HORARIOS', {}), parsed.get('RESULTADOS', {})
        for code, f in played.items():
            plan = scheduled.get(code)
            if plan and (plan['local'], plan['visitante']) != (f['local'], f['visitante']):
                raise ValueError(f'{sport}: los equipos de la final de {code} no coinciden entre horarios y resultados')
        finals.extend({**scheduled, **played}.values())
    if len(editions) != 1:
        raise ValueError('Los PDFs son de ediciones distintas de la Copa Navidad')
    apply_penalties(finals, load_penalties(folder))
    finals.sort(key=lambda f: ORDER.index(f['division']))
    edition = editions.pop()
    return {'competicion': f'Copa Navidad {edition}', 'edicion': edition, 'temporada': season,
            'fuentes': sources, 'finales': finals}


def main():
    data_dir = ROOT / 'data'
    total = 0
    for folder in sorted((ROOT / 'pdfs-copa').glob('*/navidad')):
        season = folder.parent.name
        result = build(folder, season, data_dir)
        if not result:
            continue
        target = data_dir / 'copa-navidad' / season / 'finales.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        total += len(result['finales'])
    print(f'Copa Navidad validada: {total} finales; datos de Liga intactos.')


if __name__ == '__main__':
    try:
        main()
    except ValueError as exc:
        sys.exit(f'Error en Copa Navidad: {exc}')
