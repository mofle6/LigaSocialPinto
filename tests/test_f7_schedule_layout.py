import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from parse_horarios import parse, parse_f7_field


class F7ScheduleLayout(unittest.TestCase):
    def test_pending_field_keeps_teams_and_time(self):
        schedule = parse(ROOT / 'pdfs/2026-2027/HORARIOS_2DVF7_J08_20261213.pdf')
        game, = [p for p in schedule['partidos'] if p['campo'] == 'Campo pendiente de asignar']
        self.assertEqual((game['local'], game['visitante'], game['fecha'], game['hora'], game['pista']),
                         ('KAMIKAZES-PANPINTAO', 'FAVELA SEVEN', '2027-01-09', '17:10', ''))
        self.assertEqual(parse_f7_field('Campo: Campo pendiente de asignar'), (game['campo'], ''))
        with self.assertRaises(ValueError):
            parse_f7_field('Campo: Campo desconocido')

    def test_wrapped_rest(self):
        schedule = parse(ROOT / 'pdfs/2026-2027/HORARIOS_3DVF7_J08_20261213.pdf')
        self.assertEqual(schedule['descansa'], 'LA ESPERANZA ESTRELLA COJA CF')
        self.assertEqual(schedule['descansa_id'], 'la-esperanza-estrella-coja-cf')


class FSScheduleLayout(unittest.TestCase):
    def test_pending_field(self):
        schedule = parse(ROOT / 'pdfs/2026-2027/HORARIOS_FS_J11_20261218.pdf')
        self.assertEqual(len(schedule['partidos']), 7)
        game, = [p for p in schedule['partidos'] if p['campo'] == 'Campo pendiente de asignar']
        self.assertEqual((game['local'], game['visitante'], game['fecha'], game['hora']),
                         ('FERRETERIA TEIDE CARPINTERIA', 'CASA PALMI FC', '2027-01-12', '20:30'))
