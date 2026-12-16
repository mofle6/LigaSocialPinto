"""Validate league and team output against the latest available data."""
import json
from pathlib import Path
from html import escape
from calendar_order import load_calendar, select_upcoming

ROOT = Path(__file__).resolve().parents[1]


def check(code, count):
    # Check the most recent season that has this division.
    season = max(p.parent.name for p in ROOT.glob(f'data/*/{code}') if p.is_dir())
    directory = ROOT / 'data' / season / code
    site = ROOT / 'site' / season / code
    rounds = [json.loads(p.read_text('utf-8')) for p in directory.glob('j*.json')]
    latest = max(rounds, key=lambda d: d['jornada'])
    for d in rounds:
        assert len(d['clasificacion']) == count
        assert sum(r['gf'] for r in d['clasificacion']) == sum(r['gc'] for r in d['clasificacion'])
        assert all(r['pj'] == r['pg'] + r['pe'] + r['pp'] and r['pts'] == 3*r['pg'] + r['pe'] - r['sancion'] for r in d['clasificacion'])
        assert (site / f'jornada-{d["jornada"]:02d}.html').is_file()
    league = (site / 'index.html').read_text('utf-8')
    assert 'Clasificación' in league
    schedules = [json.loads(p.read_text('utf-8')) for p in (directory / 'proximas').glob('j*.json')]
    by_round={d['jornada']:d for d in rounds}
    config=load_calendar(ROOT)
    upcoming=select_upcoming(schedules,by_round,config)
    if upcoming:
        assert f'Próxima jornada · J{upcoming["jornada"]}' in league
    for row in latest['clasificacion']:
        assert (site / 'equipos' / (row['equipo_id'] + '.html')).is_file()
        next_round=select_upcoming(schedules,by_round,config,row['equipo_id'])
        if next_round and not next_round.get('suspendida'):
            match=next((m for m in next_round['partidos'] if row['equipo_id'] in (m['local_id'],m['visitante_id'])),None)
            if match:
                page=(site/'equipos'/(row['equipo_id']+'.html')).read_text('utf-8')
                assert 'Próxima jornada' in page and match['hora'] in page
    print(code, 'histórico, clasificación vigente y fichas OK')
