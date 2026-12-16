import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from import_navidad_pdfs import ROOT, build

SEASON = '2026-2027'
FOLDER = ROOT / 'pdfs-copa' / SEASON / 'navidad'


class CopaNavidadTests(unittest.TestCase):
    def test_real_pdfs_assign_each_final_to_its_division(self):
        result = build(FOLDER, SEASON, ROOT / 'data')
        self.assertEqual(result['competicion'], 'Copa Navidad 2026')
        finals = {f['division']: f for f in result['finales']}
        self.assertEqual(list(finals), ['1dvf7', '2dvf7', '3dvf7', '4dvf7', 'f11', 'fs'])
        first = finals['1dvf7']
        self.assertEqual((first['local'], first['visitante']), ('EL INTER NOVELLA & GARCIA OLD ROKERS', 'TEAM X REST KUNTUR WASI'))
        self.assertEqual((first['fecha'], first['hora'], first['campo']), ('2026-12-19', '19:00', 'Campo Patricia Chamorro F7 · C1'))
        self.assertEqual(finals['3dvf7']['local'], 'PAISES PLAJOS')
        self.assertEqual(finals['fs']['campo'], 'Pabellón Patricia Chamorro')
        self.assertTrue(all(f['estado'] == 'programado' and f['goles_local'] is None for f in result['finales']))

    def test_bad_name_and_wrong_sport_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            shutil.copy(FOLDER / 'HORARIOS_F11_FINALCOPANAVIDAD_20261216.pdf', folder / 'final.pdf')
            with self.assertRaisesRegex(ValueError, 'Nombre inválido'):
                build(folder, SEASON, ROOT / 'data')
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            shutil.copy(FOLDER / 'HORARIOS_F11_FINALCOPANAVIDAD_20261216.pdf', folder / 'HORARIOS_FSALA_FINALCOPANAVIDAD_20261216.pdf')
            with self.assertRaisesRegex(ValueError, 'deporte'):
                build(folder, SEASON, ROOT / 'data')

    def test_unknown_team_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            data = Path(td)
            for code in ('fs',):
                src = sorted((ROOT / 'data' / SEASON / code).glob('j*.json'))[0]
                d = json.loads(src.read_text(encoding='utf-8'))
                d['clasificacion'] = [r for r in d['clasificacion'] if r['equipo'] != 'JACHAL']
                (data / SEASON / code).mkdir(parents=True)
                (data / SEASON / code / src.name).write_text(json.dumps(d), encoding='utf-8')
            folder = data / 'pdfs'
            folder.mkdir()
            shutil.copy(FOLDER / 'HORARIOS_FSALA_FINALCOPANAVIDAD_20261216.pdf', folder)
            with self.assertRaisesRegex(ValueError, 'no reconocido'):
                build(folder, SEASON, data)

    def test_latest_revision_wins(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / 'HORARIOS_FSALA_FINALCOPANAVIDAD_20261201.pdf').write_bytes(b'old invalid')
            shutil.copy(FOLDER / 'HORARIOS_FSALA_FINALCOPANAVIDAD_20261216.pdf', folder / 'HORARIOS_FSALA_FINALCOPANAVIDAD_20261216_v02.pdf')
            result = build(folder, SEASON, ROOT / 'data')
            self.assertEqual(result['fuentes'], ['HORARIOS_FSALA_FINALCOPANAVIDAD_20261216_v02.pdf'])


if __name__ == '__main__':
    unittest.main()
