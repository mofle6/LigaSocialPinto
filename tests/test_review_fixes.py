"""Lectores tolerantes con partidos sin resultado, sanciones y alias de equipos."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import import_pdfs as imp
import parse_f11
import parse_fs
from build_site import env


class FakePage:
    def __init__(self, text):
        self.text = text

    def extract_text(self):
        return self.text


class FakePdf:
    def __init__(self, text):
        self.pages = [FakePage(text)]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


F11_TEXT = """DELEGACIÓN ZONAL DE PINTO R.F.F.M.
PRIMERA AFICIONADOS F11, PRIMERA AFICIONADOS F11 Temporada 2026-2027
Jornada 1 (03-10-2026)
EQUIPO A 2 - 1 EQUIPO B
EQUIPO C 0 - 0 EQUIPO D
EQUIPO E 3 - 1 EQUIPO F
EQUIPO G S - EQUIPO H
EQUIPO I - EQUIPO J
Equipos Partidos Goles Últimos Sanción
J. G. E. P. F. C. Puntos
1 EQUIPO A 3 1 1 0 0 2 1 G 0
2 EQUIPO E 3 1 1 0 0 3 1 G 0
3 EQUIPO C 1 1 0 1 0 0 0 E 0
4 EQUIPO D 1 1 0 1 0 0 0 E 0
5 EQUIPO G 0 0 0 0 0 0 0 0
6 EQUIPO H 0 0 0 0 0 0 0 0
7 EQUIPO I 0 0 0 0 0 0 0 0
8 EQUIPO B 0 1 0 0 1 1 2 P 0
9 EQUIPO F 0 1 0 0 1 1 3 P 0
10 EQUIPO J -1 0 0 0 0 0 0 1
"""


class ReviewFixesTests(unittest.TestCase):
    def test_f11_pending_suspended_negative_points_and_empty_form(self):
        with patch.object(parse_f11.pdfplumber, 'open', return_value=FakePdf(F11_TEXT)):
            d = parse_f11.parse('fake.pdf')
        states = [p['estado'] for p in d['partidos']]
        self.assertEqual(states, ['jugado'] * 3 + ['suspendido', 'sin_resultado'])
        self.assertEqual(d['partidos'][3]['goles_local'], None)
        rows = {r['equipo']: r for r in d['clasificacion']}
        self.assertEqual((rows['EQUIPO J']['pts'], rows['EQUIPO J']['sancion']), (-1, 1))
        self.assertEqual(rows['EQUIPO G']['ultimos'], [])
        self.assertEqual(rows['EQUIPO A']['ultimos'], ['G'])
        imp.check_results(d)

    def test_real_f11_pdfs_still_read_every_played_match(self):
        for pdf in sorted((ROOT / 'pdfs/2026-2027').glob('CLASIFICACION_F11_*.pdf')):
            d = parse_f11.parse(pdf)
            self.assertEqual(len(d['partidos']), 5, pdf.name)
            self.assertTrue(all(r['ultimos'] for r in d['clasificacion']), pdf.name)

    def test_fs_row_without_form(self):
        row = parse_fs.ROW.match('14 EQUIPO X 0,0000 0 0 0 0 0 0 0 0')
        self.assertIsNotNone(row)
        self.assertIsNone(row[10])
        self.assertEqual(parse_fs.ROW.match('1 EQUIPO Y 3,0000 3 1 1 0 0 4 1 G 0')[10].split(), ['G'])

    def test_schedule_teams_checked_with_same_aliases_as_standings(self):
        standings = {'clasificacion': [{'equipo': 'EQUIPO VIEJO', 'equipo_id': 'equipo-viejo'},
                                       {'equipo': 'OTRO', 'equipo_id': 'otro'}]}
        aliases = {'EQUIPO VIEJO': 'equipo-nuevo'}
        schedule = {'partidos': [{'local_id': 'equipo-nuevo', 'visitante_id': 'otro'}]}
        imp.check_teams(schedule, imp.standing_ids(standings, aliases))
        self.assertEqual(imp.standing_ids(standings, {}), {'equipo-viejo', 'otro'})

    def test_suspension_banner_names_its_own_division(self):
        tpl = env.get_template('division.html')
        for code, label in (('fs', 'Fútbol Sala'), ('f11', 'F11'), ('3dvf7', 'Tercera F7')):
            html = tpl.render(temporada='2026-2027', div={'nombre': 'X'}, jornadas=[1], root='../../', avisos=[],
                              last={'division': code, 'jornada': 1, 'fecha': '2026-10-03', 'partidos': [], 'clasificacion': []},
                              upcoming={'suspendida': True, 'jornada': 2})
            self.assertIn(f'Jornada 2 de {label} suspendida.', html)


if __name__ == '__main__':
    unittest.main()
