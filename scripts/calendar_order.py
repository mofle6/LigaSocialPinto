"""Choose pending schedules by match date, independently of round numbering."""
import copy
import json


def load_calendar(root):
    path=root/'data/calendario.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def select_upcoming(schedules, rounds, config=None, team_id=None):
    retired=set((config or {}).get('horarios_retirados',[]))
    # Historical pending fixtures need a newly dated schedule to become upcoming.
    cutoff=max((r.get('fecha','') for r in rounds.values()),default='')
    candidates=[]
    for source in schedules:
        if source.get('origen') in retired:
            continue
        known=rounds.get(source['jornada'],{})
        played={(m['local_id'],m['visitante_id']) for m in known.get('partidos',[]) if m.get('estado')=='jugado'}
        games=[m for m in source['partidos'] if (m['local_id'],m['visitante_id']) not in played
               and m['fecha']>=cutoff]
        rest=source.get('descansa_id')
        if not games:
            continue
        if team_id and team_id!=rest and not any(team_id in (m['local_id'],m['visitante_id']) for m in games):
            continue
        schedule=copy.deepcopy(source)
        schedule['partidos']=games
        schedule['fecha']=min(m['fecha'] for m in games)
        relevant=[m for m in games if not team_id or team_id in (m['local_id'],m['visitante_id'])]
        when=min((m['fecha'],m['hora']) for m in (relevant or games))
        candidates.append((when,source['jornada'],schedule))
    return min(candidates,key=lambda x:(x[0],x[1]))[2] if candidates else None
