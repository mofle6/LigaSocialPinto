import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from calendar_order import select_upcoming,load_calendar
from import_pdfs import protect_history

ROOT=Path(__file__).resolve().parents[1]

def schedule(n,date,origin='',home='a',away='b'):
 return {'temporada':'2026-2027','division':'f11','jornada':n,'fecha':date,'origen':origin,'partidos':[{'local_id':home,'visitante_id':away,'fecha':date,'hora':'16:00'}]}

class CalendarOrderTests(unittest.TestCase):
 def test_round_eight_before_seven_and_seven_returns_after_eight(self):
  j7=schedule(7,'2027-02-13');j8=schedule(8,'2026-12-12');rounds={6:{'fecha':'2026-11-29','partidos':[]}}
  before=copy.deepcopy([j7,j8,rounds])
  self.assertEqual(select_upcoming([j7,j8],rounds)['jornada'],8)
  self.assertEqual([j7,j8,rounds],before)
  rounds[8]={'fecha':'2026-12-12','partidos':[{'local_id':'a','visitante_id':'b','estado':'jugado'}]}
  self.assertEqual(select_upcoming([j7,j8],rounds)['jornada'],7)

 def test_retired_pdf_stays_hidden_until_new_version(self):
  config=load_calendar(ROOT);old=config['horarios_retirados'][0]
  j7=schedule(7,'2026-12-06',old);j8=schedule(8,'2026-12-12')
  self.assertEqual(select_upcoming([j7,j8],{},config)['jornada'],8)
  j7.update(origen='pdfs/2026-2027/HORARIOS_F11_J07_20270207.pdf',fecha='2027-02-13')
  j7['partidos'][0]['fecha']='2027-02-13'
  self.assertEqual(select_upcoming([j7],{8:{'fecha':'2026-12-12'}},config)['jornada'],7)

 def test_completed_and_stale_games_excluded_and_team_specific(self):
  rounds={8:{'fecha':'2026-12-12','partidos':[{'local_id':'a','visitante_id':'b','estado':'jugado'}]}}
  old=schedule(5,'2026-11-01');j8=schedule(8,'2026-12-12');j9=schedule(9,'2026-12-19',home='c',away='d');j7=schedule(7,'2027-02-13')
  self.assertEqual(select_upcoming([old,j8,j9,j7],rounds)['jornada'],9)
  self.assertEqual(select_upcoming([old,j8,j9,j7],rounds,team_id='a')['jornada'],7)
  self.assertIsNone(select_upcoming([old,j8],rounds))

 def test_real_j8_teams_dates_and_fields(self):
  data=json.loads((ROOT/'data/2026-2027/f11/proximas/j08.json').read_text(encoding='utf-8'))
  self.assertEqual(data['jornada'],8);self.assertEqual(len(data['partidos']),5)
  self.assertEqual({m['fecha'] for m in data['partidos']},{'2026-12-12','2026-12-13'})
  self.assertEqual(len({m[k] for m in data['partidos'] for k in ('local_id','visitante_id')}),10)
  self.assertTrue(all(m['campo'] and m['hora'] for m in data['partidos']))

 def test_recovered_j7_requires_consistent_later_official_standings(self):
  def snapshot(n,played):
   rows=[{'equipo_id':t,'equipo':t,'pj':played,'pg':played if t=='a' else 0,'pe':0,'pp':played if t=='b' else 0,'gf':played if t=='a' else 0,'gc':played if t=='b' else 0} for t in ('a','b')]
   return {'jornada':n,'clasificacion':rows,'partidos':[{'local_id':'a','visitante_id':'b','local':'a','visitante':'b','estado':'jugado','goles_local':1,'goles_visitante':0}]}
  with tempfile.TemporaryDirectory() as td:
   before=Path(td)/'before';after=Path(td)/'after'
   for root in (before,after):(root/'2026-2027/f11').mkdir(parents=True)
   def write(root,n,d):(root/f'2026-2027/f11/j{n:02}.json').write_text(json.dumps(d),encoding='utf-8')
   write(after,7,snapshot(7,1));write(after,8,snapshot(8,1))
   key=('2026-2027','f11',7,'CLASIFICACION');later=('2026-2027','f11',8,'CLASIFICACION')
   choices={key:(('20270214',1),None,None),later:(('20261213',1),None,None)}
   with self.assertRaisesRegex(ValueError,'clasificación oficial actualizada J08'):protect_history(before,after,{key},choices)
   choices[later]=(('20270214',1),None,None)
   with self.assertRaisesRegex(ValueError,'incompatible'):protect_history(before,after,{key},choices)
   write(after,8,snapshot(8,2))
   protect_history(before,after,{key},choices)
   self.assertEqual(json.loads((after/'2026-2027/f11/j08.json').read_text())['clasificacion'][0]['pj'],2)
