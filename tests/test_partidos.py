import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_site import env
from match_pages import league_page, cup_page, match_path, position_series, side


def row(tid, pos, pts, pj, pg, pe, pp, gf, gc, sancion=0):
    return {'equipo_id': tid, 'equipo': tid.upper(), 'pos': pos, 'pts': pts, 'pj': pj, 'pg': pg, 'pe': pe, 'pp': pp,
            'gf': gf, 'gc': gc, 'sancion': sancion, 'ultimos': ['G']}


def match(a, b, ga, gb, estado='jugado'):
    return {'local_id': a, 'visitante_id': b, 'local': a.upper(), 'visitante': b.upper(), 'goles_local': ga, 'goles_visitante': gb, 'estado': estado}


class MatchPageTests(unittest.TestCase):
    def rounds(self):
        j1 = {'jornada': 1, 'fecha': '2026-10-03', 'clasificacion': [row('a', 1, 3, 1, 1, 0, 0, 3, 1), row('b', 2, 0, 1, 0, 0, 1, 1, 3)],
              'partidos': [match('a', 'b', 3, 1)]}
        j2 = {'jornada': 2, 'fecha': '2026-10-10', 'clasificacion': [row('b', 1, 3, 2, 1, 0, 1, 3, 3), row('a', 2, 0, 2, 1, 0, 1, 3, 3, sancion=3)],
              'partidos': [match('b', 'a', 2, 0)]}
        return {1: j1, 2: j2}

    def test_postpartido_compares_before_and_after(self):
        rounds = self.rounds()
        m = league_page(2, rounds[2]['partidos'][0], None, rounds, rounds[2], 'Liga')
        self.assertEqual(m['tipo'], 'postpartido')
        self.assertEqual(m['marcador'], {'local': 2, 'visitante': 0})
        self.assertEqual(m['ganador'], 'local')
        self.assertEqual([s['titulo'] for s in m['secciones']], ['Cómo llegaban', 'Cómo quedan'])
        after = {l['label']: l for l in m['secciones'][1]['lineas']}
        self.assertEqual(after['Posición']['cambio']['local'], {'texto': '▲1', 'clase': 'up'})
        # Effectiveness counts points won on the pitch, not sanctions.
        self.assertEqual(after['Efectividad']['visitante'], '50 %')
        self.assertEqual([e['jornada'] for e in m['enfrentamientos']], [1])
        self.assertEqual(m['enfrentamientos'][0]['href'], '../' + match_path(1, 'a', 'b'))

    def test_previa_uses_latest_table_and_timetable(self):
        rounds = self.rounds()
        timed = {'local_id': 'a', 'visitante_id': 'b', 'local': 'A', 'visitante': 'B', 'fecha': '2026-10-17', 'hora': '10:00', 'campo': 'Campo', 'pista': 'C1'}
        m = league_page(3, None, timed, rounds, rounds[2], 'Liga')
        self.assertEqual(m['tipo'], 'previa')
        self.assertEqual((m['hora'], m['fecha']), ('10:00', '2026-10-17'))
        lines = {l['label']: l for l in m['secciones'][0]['lineas']}
        self.assertEqual(lines['Posición']['mejor'], 'visitante')
        self.assertEqual(len(m['enfrentamientos']), 2)

    def test_cup_across_leagues_does_not_rank_positions(self):
        sides = [side('a', 'A', 'A', '#'), side('b', 'B', 'B', '#')]
        p = {'goles_local': 1, 'goles_visitante': 1, 'penaltis_local': 4, 'penaltis_visitante': 3, 'estado': 'jugado'}
        m = cup_page(p, 'Final', 'Copa', sides, [{**row('a', 1, 9, 3, 3, 0, 0, 9, 1), 'liga': 'Primera'}, {**row('b', 2, 6, 3, 2, 0, 1, 5, 4), 'liga': 'Segunda'}], False)
        lines = {l['label']: l for l in m['secciones'][0]['lineas']}
        self.assertIsNone(lines['Posición']['mejor'])
        self.assertEqual(lines['Liga']['local'], 'Primera')
        self.assertEqual(m['ganador'], 'local')
        self.assertNotIn('enfrentamientos', m)

    def test_series(self):
        self.assertEqual(position_series(self.rounds(), 'a'), [{'n': 1, 'pos': 1}, {'n': 2, 'pos': 2}])

    def test_legend_lists_only_seen_states(self):
        macros = env.get_template('_macros.html').module
        html = str(macros.leyenda([{'ultimos': ['G', 'D']}]))
        self.assertIn('descansa', html)
        self.assertNotIn('suspendido', html)
        self.assertNotIn('zone-promotion', html)


if __name__ == '__main__':
    unittest.main()
