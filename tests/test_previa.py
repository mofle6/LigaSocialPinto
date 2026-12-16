import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_site import build_preview, position_series, preview_path, env


def row(tid, pos, pts, pj, pg, pe, pp, gf, gc, sancion=0):
    return {'equipo_id': tid, 'equipo': tid.upper(), 'pos': pos, 'pts': pts, 'pj': pj, 'pg': pg, 'pe': pe, 'pp': pp,
            'gf': gf, 'gc': gc, 'sancion': sancion, 'ultimos': ['G']}


class PreviewTests(unittest.TestCase):
    def rounds(self):
        j1 = {'jornada': 1, 'fecha': '2026-10-03', 'descansa_id': None,
              'clasificacion': [row('a', 1, 3, 1, 1, 0, 0, 3, 1), row('b', 2, 0, 1, 0, 0, 1, 1, 3)],
              'partidos': [{'local_id': 'a', 'visitante_id': 'b', 'local': 'A', 'visitante': 'B', 'local_corto': 'A', 'visitante_corto': 'B',
                            'goles_local': 3, 'goles_visitante': 1, 'estado': 'jugado'}]}
        j2 = {'jornada': 2, 'fecha': '2026-10-10', 'descansa_id': None,
              'clasificacion': [row('b', 1, 1, 2, 0, 1, 1, 2, 4), row('a', 2, 1, 2, 1, 0, 1, 3, 3, sancion=3)],
              'partidos': []}
        return {1: j1, 2: j2}

    def test_figures_and_meetings(self):
        rounds = self.rounds()
        match = {'local': 'B', 'visitante': 'A', 'local_id': 'b', 'visitante_id': 'a', 'hora': '10:00', 'campo': 'Campo', 'pista': 'C1'}
        pv = build_preview(match, {'jornada': 3, 'fecha': '2026-10-17'}, rounds[2], rounds)
        lines = {l['label']: l for l in pv['lineas']}
        self.assertEqual(lines['Posición']['local'], '1.º')
        self.assertEqual(lines['Posición']['mejor'], 'local')
        # Effectiveness counts points won on the pitch, not sanctions.
        self.assertEqual(lines['Efectividad']['visitante'], '50 %')
        self.assertEqual(lines['Goles por partido']['visitante'], '1,5')
        self.assertIsNone(lines['Partidos jugados']['mejor'])
        self.assertEqual(len(pv['enfrentamientos']), 1)
        self.assertEqual(pv['fecha'], '2026-10-17')

    def test_series_and_path(self):
        self.assertEqual(position_series(self.rounds(), 'a'), [{'n': 1, 'pos': 1}, {'n': 2, 'pos': 2}])
        self.assertEqual(preview_path(8, 'x', 'y'), 'previas/j08-x-y.html')

    def test_legend_lists_only_seen_states(self):
        macros = env.get_template('_macros.html').module
        html = str(macros.leyenda([{'ultimos': ['G', 'D']}]))
        self.assertIn('Descansa', html)
        self.assertNotIn('Suspendido', html)
        self.assertNotIn('zone-promotion', html)


if __name__ == '__main__':
    unittest.main()
