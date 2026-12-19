#!/usr/bin/env python3
"""Genera la web estática en site/ a partir de data/."""
import json, shutil, hashlib
from datetime import date, timedelta
from pathlib import Path
from notices import load_notices, active_notices, apply_schedule_hold
from calendar_order import load_calendar, select_upcoming
from match_pages import match_path, position_series, league_page, cup_page, side as team_side
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT / "site"

env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))
env.globals["identity_version"] = hashlib.sha256((ROOT / "assets/identidad.css").read_bytes()).hexdigest()[:12]
env.filters["fecha"] = lambda iso: "/".join(reversed(iso.split("-"))) if iso else ""

def load(path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default

def fix_ids(d, al):
    """Aplica data/alias.json ({"NOMBRE EN EL PDF": "id-canonico"}) para unificar nombres."""
    for r in d["clasificacion"]:
        r["equipo_id"] = al.get(r["equipo"], r["equipo_id"])
    for p in d["partidos"]:
        p["local_id"] = al.get(p["local"], p["local_id"])
        p["visitante_id"] = al.get(p["visitante"], p["visitante_id"])
    if d.get("descansa"):
        d["descansa_id"] = al.get(d["descansa"], d.get("descansa_id"))

def set_display_names(d, display_names):
    """Short labels are presentation-only; canonical team names and IDs stay unchanged."""
    for row in d["clasificacion"]:
        row["equipo_corto"] = display_names.get(row["equipo_id"], row["equipo"])
    for p in d["partidos"]:
        p["local_corto"] = display_names.get(p["local_id"], p["local"])
        p["visitante_corto"] = display_names.get(p["visitante_id"], p["visitante"])
    if d.get("descansa"):
        d["descansa_corto"] = display_names.get(d["descansa_id"], d["descansa"])

def prepare_schedule(schedule, aliases, display_names):
    for p in schedule["partidos"]:
        for side in ("local", "visitante"):
            p[side + "_id"] = aliases.get(p[side], p[side + "_id"])
            p[side + "_corto"] = display_names.get(p[side + "_id"], p[side])
        if schedule.get("jornada") is not None:
            p["pagina"] = match_path(schedule["jornada"], p["local_id"], p["visitante_id"])
    if schedule.get("descansa"):
        schedule["descansa_id"] = aliases.get(schedule["descansa"], schedule["descansa_id"])
    return schedule

def upcoming_for_team(schedule, tid):
    if not schedule or schedule.get("suspendida"):
        return None
    if schedule.get("descansa_id") == tid:
        return {"descansa": True, "jornada": schedule["jornada"], "fecha": schedule["fecha"]}
    for p in schedule["partidos"]:
        if tid in (p["local_id"], p["visitante_id"]):
            return {"descansa": False, "jornada": schedule["jornada"], **p}
    return None

def add_rest_form(jornadas):
    """Show five recent round entries, including rests and unplayed fixtures."""
    pending = {'suspendido': 'S', 'aplazado': 'A'}
    for n in sorted(jornadas):
        for row in jornadas[n]['clasificacion']:
            tid = row['equipo_id']
            form = []
            for k in sorted((x for x in jornadas if x <= n), reverse=True):
                prior = jornadas[k]
                if prior.get('descansa_id') == tid:
                    form.append('D')
                else:
                    for p in prior['partidos']:
                        if tid not in (p['local_id'], p['visitante_id']):
                            continue
                        a, b = p['goles_local'], p['goles_visitante']
                        if a is None or b is None:
                            form.append(pending.get(p.get('estado'), '?'))
                        else:
                            gf, gc = (a, b) if tid == p['local_id'] else (b, a)
                            form.append('G' if gf > gc else 'P' if gf < gc else 'E')
                        break
                if len(form) == 5:
                    break
            row['ultimos'] = form or row.get('ultimos', [])[:5]


def render(tpl, path, **ctx):
    path.parent.mkdir(parents=True, exist_ok=True)
    depth = len(path.relative_to(OUT).parts) - 1
    ctx["root"] = "../" * depth if depth else "./"
    path.write_text(env.get_template(tpl).render(**ctx), encoding="utf-8")

def team_history(jornadas, tid):
    hist = []
    for n in sorted(jornadas):
        j = jornadas[n]
        if j.get("descansa_id") == tid:
            hist.append({"n": n, "fecha": j["fecha"], "descansa": True})
        for p in j["partidos"]:
            if tid not in (p["local_id"], p["visitante_id"]):
                continue
            home = p["local_id"] == tid
            gf, gc = (p["goles_local"], p["goles_visitante"]) if home else (p["goles_visitante"], p["goles_local"])
            res = None if gf is None else ("G" if gf > gc else "P" if gf < gc else "E")
            hist.append({"n": n, "fecha": j["fecha"], "descansa": False, "casa": home, "gf": gf, "gc": gc, "res": res,
                         "rival": p["visitante"] if home else p["local"],
                         "rival_id": p["visitante_id"] if home else p["local_id"],
                         "rival_corto": p["visitante_corto"] if home else p["local_corto"], "estado": p.get("estado", "jugado"), "fecha_aplazada": p.get("fecha_aplazada"), "hora_aplazada": p.get("hora_aplazada"), "pagina": match_path(n, p["local_id"], p["visitante_id"])})
    return hist

NAVIDAD_LABELS = {"1dvf7": "Primera F7 · Oro", "2dvf7": "Segunda F7 · Plata", "3dvf7": "Tercera F7 · Bronce",
                  "4dvf7": "Cuarta F7 · Zinc", "f11": "Primera F11", "fs": "Fútbol Sala"}

def build_navidad(seasons):
    """Render the Copa Navidad page per season. League pages and data stay untouched."""
    summary, titles = {}, {}
    for path in sorted(DATA.glob("copa-navidad/*/finales.json")):
        cup = load(path, {})
        temp = cup["temporada"]
        for f in cup["finales"]:
            division = seasons[temp][f["division"]]
            last = division["jornadas"][max(division["jornadas"])]
            ids = {r["equipo"]: (r["equipo_id"], r.get("equipo_corto", r["equipo"])) for r in last["clasificacion"]}
            for side in ("local", "visitante"):
                f[side + "_id"], f[side + "_corto"] = ids[f[side]]
            f["etiqueta"] = NAVIDAD_LABELS[f["division"]]
            winner = None
            if f.get("estado") == "jugado":
                a, b = f["goles_local"], f["goles_visitante"]
                if a == b and f.get("penaltis_local") is not None:
                    a, b = f["penaltis_local"], f["penaltis_visitante"]
                winner = "local" if a > b else "visitante" if b > a else f.get("ganador")
            f["campeon"] = winner
            if winner:
                titles.setdefault((temp, f["division"], f[winner + "_id"]), []).append(
                    {"titulo": cup["competicion"], "url": f"../../copa-navidad/partidos/{f['division']}.html"})
            f["pagina"] = f"partidos/{f['division']}.html"
            rows = {r["equipo_id"]: r for r in last["clasificacion"]}
            sides = [team_side(f[k + "_id"], f[k], f[k + "_corto"], f"../../{f['division']}/equipos/{f[k + '_id']}.html") for k in ("local", "visitante")]
            ctx = cup_page(f, "Final", f"{cup['competicion']} · {f['etiqueta']}", sides, [rows.get(x["id"]) for x in sides], True,
                           division["jornadas"], f"../../{f['division']}/", len(last["clasificacion"]))
            if winner:
                ctx["resumen"] = f"Campeón: {f[winner]}"
            render("partido.html", OUT / temp / "copa-navidad" / f["pagina"], temporada=temp, m=ctx,
                   crumbs=[("Inicio", "../../../index.html"), (cup["competicion"], "../index.html")])
        f7 = [f for f in cup["finales"] if f["division"].endswith("dvf7")]
        others = [f for f in cup["finales"] if not f["division"].endswith("dvf7")]
        groups = [g for g in (("Fútbol 7", f7), (" y ".join(NAVIDAD_LABELS[f["division"]].replace("Primera F11", "Fútbol 11") for f in others), others)) if g[1]]
        dates = sorted({f["fecha"] for f in cup["finales"]})
        days = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
        single = f"{days[date.fromisoformat(dates[0]).weekday()]} {env.filters['fecha'](dates[0])}" if len(dates) == 1 else None
        render("copa_navidad.html", OUT / temp / "copa-navidad" / "index.html", temporada=temp, cup=cup, groups=groups, single_date=single)
        # Lead the home page from publication until a week after the last final.
        featured = date.today() <= date.fromisoformat(dates[-1]) + timedelta(days=7)
        summary[temp] = {"titulo": cup["competicion"], "finales": len(cup["finales"]), "dia": single, "destacada": featured}
    return summary, titles

def write_manifest():
    """Lets visitors add the site to their phone's home screen. No service worker: data always comes fresh."""
    manifest = {"name": "Liga Social Pinto", "short_name": "Liga Pinto", "lang": "es",
                "description": "Clasificaciones, resultados y horarios de la Liga Social de Pinto.",
                "start_url": "./index.html", "scope": "./", "display": "standalone",
                "background_color": "#f5f8f6", "theme_color": "#0b7a43",
                "icons": [{"src": f"assets/icons/icono-{s}.png", "sizes": f"{s}x{s}", "type": "image/png", "purpose": "any maskable"} for s in (192, 512)]}
    (OUT / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

def build_copa_f7_pages(seasons, display_names):
    """One PREVIA or POSTPARTIDO page per official Copa F7 match with both teams known.
    Ids follow OfficialCup.matches in assets/copa-f7/motor.js."""
    for source in sorted((DATA / "copa").glob("*/competicion.json")):
        cup = load(source, {})
        temp = cup["temporada"]
        teams = {}
        for code, division in seasons.get(temp, {}).items():
            if code in ("f11", "fs"):
                continue
            last = division["jornadas"][max(division["jornadas"])]
            for r in last["clasificacion"]:
                teams[r["equipo"]] = (code, {**r, "liga": NAVIDAD_LABELS[code]})
        for stage, rnd in enumerate(cup["rondas"]):
            for i, m in enumerate(rnd.get("partidos") or []):
                if m.get("local") not in teams or m.get("visitante") not in teams:
                    continue
                mid = f"O{i + 1}" if stage == 0 else f"O{stage}-{i + 1}"
                (lc, lr), (vc, vr) = teams[m["local"]], teams[m["visitante"]]
                sides = [team_side(r["equipo_id"], r["equipo"], display_names.get(r["equipo_id"], r["equipo"]), f"../../{c}/equipos/{r['equipo_id']}.html") for c, r in ((lc, lr), (vc, vr))]
                same = lc == vc
                jornadas = seasons[temp][lc]["jornadas"]
                ctx = cup_page({**m, "fecha": m.get("fecha") or rnd.get("fecha")}, rnd["nombre"], f"Copa F7 · {rnd['nombre']}", sides, [lr, vr], same,
                               jornadas if same else None, f"../../{lc}/", len(jornadas[max(jornadas)]["clasificacion"]))
                if ctx["marcador"] and m.get("clasificado"):
                    ctx["resumen"] = ("Campeón: " if stage == len(cup["rondas"]) - 1 else "Clasificado: ") + m["clasificado"]
                render("partido.html", OUT / temp / "copa-f7" / "partidos" / f"{mid}.html", temporada=temp, m=ctx,
                       crumbs=[("Inicio", "../../../index.html"), ("Fútbol 7", "../../../index.html#f7"), ("Copa F7", "../index.html")])

def main():
    aliases = load(DATA / "alias.json", {})
    display_names = load(DATA / "display_names.json", {})
    notices_config = load_notices(ROOT)
    calendar_config = load_calendar(ROOT)
    seasons = {}
    for f in sorted(DATA.glob("*/*/j*.json")):
        d = json.loads(f.read_text("utf-8"))
        fix_ids(d, aliases)
        set_display_names(d, display_names)
        div = seasons.setdefault(d["temporada"], {}).setdefault(d["division"], {"jornadas": {}})
        div["jornadas"][d["jornada"]] = d
        div["nombre"] = d.get("nombre_division") or d["division"]

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    # Copy static images into the published GitHub Pages artifact.
    assets = ROOT / "assets"
    if assets.exists():
        shutil.copytree(assets, OUT / "assets", ignore=shutil.ignore_patterns(".gitkeep", "copa-f7"))

    # Before the team pages, so each champion's page can show its trophy badge.
    navidad, titles = build_navidad(seasons)
    index = []
    for temp in sorted(seasons, reverse=True):
        for code in sorted(seasons[temp]):
            div = seasons[temp][code]
            jornadas = div["jornadas"]
            add_rest_form(jornadas)
            last = jornadas[max(jornadas)]
            schedules = []
            for path in sorted((DATA / temp / code / "proximas").glob("j*.json")):
                schedule = apply_schedule_hold(prepare_schedule(load(path, {}), aliases, display_names), notices_config)
                schedules.append(schedule)
            upcoming = select_upcoming(schedules, jornadas, calendar_config)
            base = OUT / temp / code
            names = {}
            for j in jornadas.values():
                for r in j["clasificacion"]:
                    names[r["equipo_id"]] = r["equipo"]
            names.update({r["equipo_id"]: r["equipo"] for r in last["clasificacion"]})
            index.append({"temporada": temp, "code": code, "nombre": div["nombre"], "ultima": last})

            for n, j in jornadas.items():
                for p in j["partidos"]:
                    p["pagina"] = match_path(n, p["local_id"], p["visitante_id"])
            render("division.html", base / "index.html", temporada=temp, div=div, last=last, jornadas=sorted(jornadas), upcoming=upcoming, avisos=active_notices(notices_config, temp, code))
            for n, j in jornadas.items():
                render("jornada.html", base / f"jornada-{n:02d}.html", temporada=temp, div=div, j=j)
            rows = {r["equipo_id"]: r for r in last["clasificacion"]}
            for tid, name in names.items():
                extra = load(DATA / temp / code / "equipos" / f"{tid}.json", {})
                render("equipo.html", base / "equipos" / f"{tid}.html", temporada=temp, div=div, nombre=name,
                       row=rows.get(tid), hist=team_history(jornadas, tid), extra=extra,
                       upcoming=upcoming_for_team(select_upcoming(schedules, jornadas, calendar_config, tid), tid),
                       serie=position_series(jornadas, tid), equipos=len(last["clasificacion"]),
                       titulos=titles.get((temp, code, tid), []))
            # One page per match: results from each round's PDF, kick-off details from the timetables.
            by_round = {s["jornada"]: s for s in schedules}
            pages = {}
            for n in sorted(jornadas):
                for p in jornadas[n]["partidos"]:
                    timed = next((m for m in by_round.get(n, {}).get("partidos", []) if m.get("pagina") == p["pagina"]), None)
                    pages[p["pagina"]] = (n, p, timed)
            for s in schedules:
                for m in s["partidos"]:
                    if m.get("pagina"):
                        pages.setdefault(m["pagina"], (s["jornada"], None, {**m, "fecha": m.get("fecha") or s.get("fecha")}))
            for path, (n, result, timed) in pages.items():
                if timed and not timed.get("fecha"):
                    timed = {**timed, "fecha": by_round.get(n, {}).get("fecha")}
                render("partido.html", base / path, temporada=temp, div=div, liga=True,
                       m=league_page(n, result, timed, jornadas, last, div["nombre"]))
    build_copa_f7_pages(seasons, display_names)
    render("index.html", OUT / "index.html", items=index, navidad=navidad)
    from build_unified import integrate
    integrate(ROOT, OUT, seasons, index, team_history, upcoming_for_team, prepare_schedule, aliases, display_names, navidad=navidad)
    write_manifest()
    (OUT / ".nojekyll").write_text("")
    print(f"Web generada: {sum(1 for _ in OUT.rglob('*.html'))} páginas")

if __name__ == "__main__":
    main()
