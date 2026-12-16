"""Match pages: PREVIA before a match, POSTPARTIDO once it has a result.

Only team data from the official PDFs is used: never names of people."""
import re


def match_path(jornada, local_id, visitante_id):
    """Page of a league match, relative to its division folder."""
    return f"partidos/j{int(jornada):02d}-{local_id}-{visitante_id}.html"


def position_series(jornadas, tid):
    """League position after every round, for the evolution chart."""
    series = []
    for n in sorted(jornadas):
        row = next((r for r in jornadas[n]["clasificacion"] if r["equipo_id"] == tid), None)
        if row:
            series.append({"n": n, "pos": row["pos"]})
    return series


def dmy(iso):
    return "/".join(reversed(iso.split("-"))) if iso else ""


def decimal(value):
    return f"{value:.1f}".replace(".", ",")


def figures(row):
    if not row or not row.get("pj"):
        return {}
    return {"gpp": row["gf"] / row["pj"], "gcpp": row["gc"] / row["pj"],
            # Points won on the pitch over points available; sanctions are not counted.
            "efectividad": round(100 * (3 * row["pg"] + row["pe"]) / (3 * row["pj"]))}


def compare(lr, vr, same_league=True, before=None):
    """Rows of the side-by-side comparison. `before` holds the rows prior to the match, to show changes."""
    lr, vr = lr or {}, vr or {}
    lf, vf = figures(lr), figures(vr)
    lines = []

    def line(label, a, b, better=None, fmt=str, change=None):
        win = None
        if better and a is not None and b is not None and a != b:
            win = "local" if (a < b) == (better == "low") else "visitante"
        item = {"label": label, "local": "—" if a is None else fmt(a), "visitante": "—" if b is None else fmt(b), "mejor": win}
        if change:
            item["cambio"] = change
        lines.append(item)

    def moved(key, side, row, lower_is_up=False):
        prior = (before or {}).get(side) or {}
        if not before or prior.get(key) is None or row.get(key) is None:
            return None
        diff = prior[key] - row[key] if lower_is_up else row[key] - prior[key]
        if diff == 0:
            return {"texto": "=", "clase": "same"}
        return {"texto": ("▲" if diff > 0 else "▼") + str(abs(diff)) if lower_is_up else f"{diff:+d}", "clase": "up" if diff > 0 else "down"}

    if not same_league:
        line("Liga", lr.get("liga"), vr.get("liga"))
    line("Posición", lr.get("pos"), vr.get("pos"), "low" if same_league else None, lambda v: f"{v}.º")
    if before:
        lines[-1]["cambio"] = {"local": moved("pos", "local", lr, True), "visitante": moved("pos", "visitante", vr, True)}
    line("Puntos", lr.get("pts"), vr.get("pts"), "high" if same_league else None)
    if before:
        lines[-1]["cambio"] = {"local": moved("pts", "local", lr), "visitante": moved("pts", "visitante", vr)}
    lines.append({"label": "Forma", "forma": True, "local": lr.get("ultimos", []), "visitante": vr.get("ultimos", [])})
    line("Partidos jugados", lr.get("pj"), vr.get("pj"))
    wdl = lambda r: f"{r['pg']} · {r['pe']} · {r['pp']}" if r else None
    line("Ganados · Empatados · Perdidos", wdl(lr), wdl(vr))
    line("Goles por partido", lf.get("gpp"), vf.get("gpp"), "high", decimal)
    line("Goles encajados por partido", lf.get("gcpp"), vf.get("gcpp"), "low", decimal)
    line("Efectividad", lf.get("efectividad"), vf.get("efectividad"), "high", lambda v: f"{v} %")
    return lines


def side(tid, name, short, href):
    return {"id": tid, "nombre": name, "corto": short or name, "href": href}


def score(p):
    """Score block, or the reason a match has none."""
    if p.get("estado") == "jugado" and p.get("goles_local") is not None:
        s = {"local": p["goles_local"], "visitante": p["goles_visitante"]}
        if p.get("penaltis_local") is not None:
            s["penaltis"] = f"{p['penaltis_local']}–{p['penaltis_visitante']}"
        return s
    return None


def winner(s):
    if not s:
        return None
    a, b = s["local"], s["visitante"]
    if a == b and s.get("penaltis"):
        a, b = (int(x) for x in s["penaltis"].split("–"))
    return "local" if a > b else "visitante" if b > a else None


STATE_LABEL = {"suspendido": "Suspendido", "aplazado": "Aplazado", "sin_resultado": "Pendiente de resultado"}


def league_page(n, result, scheduled, jornadas, last, div_name):
    """Context of a league match page. `result` comes from the round's PDF, `scheduled` from the timetable."""
    p = result or scheduled
    sched = scheduled or {}
    played = score(result or {})
    tables = {k: {r["equipo_id"]: r for r in jornadas[k]["clasificacion"]} for k in jornadas}
    lid, vid = p["local_id"], p["visitante_id"]
    ctx = {"tipo": "postpartido" if played else "previa", "jornada": n, "competicion": div_name,
           "titulo": f"{'Postpartido' if played else 'Previa'} · Jornada {n}",
           "local": side(lid, p["local"], p.get("local_corto"), f"../equipos/{lid}.html"),
           "visitante": side(vid, p["visitante"], p.get("visitante_corto"), f"../equipos/{vid}.html"),
           "marcador": played, "estado": STATE_LABEL.get((result or {}).get("estado")) if result and not played else None,
           "fecha": sched.get("fecha") or (jornadas[n]["fecha"] if n in jornadas else None),
           "hora": sched.get("hora"), "campo": sched.get("campo"), "pista": sched.get("pista"),
           "secciones": [], "equipos": len(last["clasificacion"])}
    ctx["ganador"] = winner(played)
    if result and result.get("estado") == "aplazado" and result.get("fecha_aplazada"):
        ctx.update(fecha=result["fecha_aplazada"], hora=result.get("hora_aplazada") or ctx["hora"])
    if played:
        prior = max((k for k in jornadas if k < n), default=None)
        if prior is not None:
            ctx["secciones"].append({"titulo": "Cómo llegaban", "nota": f"Clasificación tras la jornada {prior} ({dmy(jornadas[prior]['fecha'])}).",
                                     "lineas": compare(tables[prior].get(lid), tables[prior].get(vid))})
        before = {"local": tables[prior].get(lid), "visitante": tables[prior].get(vid)} if prior is not None else None
        ctx["secciones"].append({"titulo": "Cómo quedan", "nota": f"Clasificación tras la jornada {n} ({dmy(jornadas[n]['fecha'])}).",
                                 "lineas": compare(tables[n].get(lid), tables[n].get(vid), before=before)})
    else:
        ctx["secciones"].append({"titulo": "Cómo llegan", "nota": f"Clasificación tras la jornada {last['jornada']} ({dmy(last['fecha'])}).",
                                 "lineas": compare(tables[last["jornada"]].get(lid), tables[last["jornada"]].get(vid))})
    ctx["enfrentamientos"] = meetings(jornadas, lid, vid, match_path(n, lid, vid), "../")
    ctx["series"] = [position_series(jornadas, lid), position_series(jornadas, vid)]
    return ctx


def meetings(jornadas, a, b, current, base):
    """Other league matches between two teams this season, with links to their pages."""
    found = []
    for n in sorted(jornadas):
        for p in jornadas[n]["partidos"]:
            if {p["local_id"], p["visitante_id"]} != {a, b}:
                continue
            path = match_path(n, p["local_id"], p["visitante_id"])
            if path == current:
                continue
            found.append({"jornada": n, "fecha": jornadas[n]["fecha"], "local": p["local"], "visitante": p["visitante"],
                          "marcador": score(p), "estado": STATE_LABEL.get(p.get("estado")), "href": base + path})
    return found


def cup_page(p, titulo, competicion, sides, rows, same_league, jornadas=None, base=None, equipos=None):
    """Context of a cup match page: the league tables say how each team arrives."""
    played = score(p)
    ctx = {"tipo": "postpartido" if played else "previa", "titulo": f"{'Postpartido' if played else 'Previa'} · {titulo}",
           "competicion": competicion, "local": sides[0], "visitante": sides[1], "marcador": played,
           "ganador": winner(played), "estado": STATE_LABEL.get(p.get("estado")) if not played and p.get("estado") in ("aplazado", "suspendido") else None,
           "fecha": p.get("fecha"), "hora": p.get("hora"), "pista": p.get("pista"), "secciones": [],
           "campo": re.sub(r"\s*-\s*Hierba Artificial\s*$", "", p.get("campo") or "", flags=re.I).title() or None}
    ctx["secciones"].append({"titulo": "Cómo llegan en liga" if not played else "Cómo están en liga",
                             "nota": "Clasificación vigente de cada equipo en su liga." if not same_league else "Clasificación vigente de su liga.",
                             "lineas": compare(rows[0], rows[1], same_league)})
    if same_league and jornadas:
        ctx["enfrentamientos"] = meetings(jornadas, sides[0]["id"], sides[1]["id"], None, base)
        ctx["series"] = [position_series(jornadas, sides[0]["id"]), position_series(jornadas, sides[1]["id"])]
        ctx["equipos"] = equipos
    return ctx
