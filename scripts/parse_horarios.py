#!/usr/bin/env python3
"""Extract future F7 fixtures from RFFM schedule PDFs, separately from standings."""
import json
import re
import sys
import pdfplumber
from parse_jornada import slug

HEADER = re.compile(r"AFICIONADO F7,\s*(\dDVF7)\s+(.+?)\s+Temporada\s+(\d{4}-\d{4})", re.I)
DATE = re.compile(r"^\d{2}-\d{2}-\d{4}$")
TIME = re.compile(r"^\d{2}:\d{2}$")
FIELD = re.compile(r"Campo:\s*(?:CAMPO|ESTADIO)\s+(.+?)\s+F7\s+(C[123])\s*-", re.I)
F7_FIELDS = {
    'principes-de-asturias': ('Príncipes De Asturias', {'C1', 'C2', 'C3'}),
    'patricia-chamorro': ('Patricia Chamorro', {'C1', 'C2'}),
    'rafael-mendoza': ('Estadio Rafael Mendoza', {'C1', 'C2'}),
}

def parse_f7_field(text):
    if re.fullmatch(r"Campo:\s*Campo pendiente de asignar", text, re.I):
        return "Campo pendiente de asignar", ""
    match = FIELD.search(text)
    if not match:
        raise ValueError('Formato de campo F7 no reconocido')
    field = F7_FIELDS.get(slug(match[1]))
    court = match[2].upper()
    if not field or court not in field[1]:
        raise ValueError('Campo o pista F7 no configurados')
    return field[0], court

def parse_f11(lines):
    header = next((m for line in lines if (m := re.search(r"PRIMERA AFICIONADOS F11,.*?Temporada\s+(\d{4}-\d{4})", line))), None)
    jornada = next((m for line in lines if (m := re.match(r"Jornada\s+(\d+)$", line))), None)
    if not header or not jornada:
        raise ValueError("No se encontró temporada o jornada F11")
    match_line = re.compile(r"^(.+?)\s+(\d{2}-\d{2}-\d{4})\s+(.+)$")
    games = []
    for i, line in enumerate(lines):
        m = match_line.match(line)
        if not m:
            continue
        if i + 2 >= len(lines) or not TIME.fullmatch(lines[i + 1]) or not lines[i + 2].startswith("Campo:"):
            continue
        local, raw_date, visitante = m.groups()
        campo = lines[i + 2].split("Campo:", 1)[1].split(" - ", 1)[0].strip()
        if campo == "ESTADIO RAFAEL MENDOZA":
            campo = "Estadio Rafael Mendoza"
        elif campo == "CAMPO PRINCIPES DE ASTURIAS F11":
            campo = "Campo Príncipes de Asturias F11"
        else:
            raise ValueError("Campo F11 desconocido: " + campo)
        games.append({"local": local, "local_id": slug(local), "visitante": visitante, "visitante_id": slug(visitante), "fecha": "-".join(reversed(raw_date.split("-"))), "hora": lines[i + 1], "campo": campo, "pista": ""})
    if len(games) != 5:
        raise ValueError(f"Se esperaban 5 partidos F11, encontrados {len(games)}")
    return {"temporada": header[1], "division": "f11", "jornada": int(jornada[1]), "fecha": min(g["fecha"] for g in games), "descansa": None, "descansa_id": None, "partidos": games}

def parse_fs(lines):
    header = next((m for line in lines if (m := re.search(r"TORNEO APERTURA F\.SALA,.*?Temporada\s+(\d{4}-\d{4})", line))), None)
    jornada = next((m for line in lines if (m := re.match(r"Jornada\s+(\d+)$", line))), None)
    if not header or not jornada:
        raise ValueError("No se encontró temporada o jornada F.SALA")
    match_line = re.compile(r"^(.+?)\s+(\d{2}-\d{2}-\d{4})\s+(.+)$")
    games = []
    for i, line in enumerate(lines):
        # The PDF may wrap a long home-team name onto the preceding line.
        if i and lines[i - 1] == "FERRETERIA TEIDE" and line.startswith("CARPINTERIA "):
            line = "FERRETERIA TEIDE " + line
        m = match_line.match(line)
        if not m or i + 2 >= len(lines) or not TIME.fullmatch(lines[i + 1]):
            continue
        if not lines[i + 2].startswith("Campo:"):
            continue
        local, raw_date, visitante = m.groups()
        field = lines[i + 2].split("Campo:", 1)[1].strip()
        if re.fullmatch(r"Campo\s+pendiente\s+de\s+asignar", field, re.I):
            campo = "Campo pendiente de asignar"
        elif "PABELLON PATRICIA CHAMORRO" in field:
            campo = "Pabellón Patricia Chamorro"
        else:
            raise ValueError("Campo de F.SALA desconocido: " + field)
        games.append({"local": local, "local_id": slug(local), "visitante": visitante,
                      "visitante_id": slug(visitante), "fecha": "-".join(reversed(raw_date.split("-"))),
                      "hora": lines[i + 1], "campo": campo, "pista": ""})
    if len(games) != 7:
        raise ValueError(f"Se esperaban 7 partidos F.SALA, encontrados {len(games)}")
    return {"temporada": header[1], "division": "fs", "jornada": int(jornada[1]),
            "fecha": min(g["fecha"] for g in games), "descansa": None, "descansa_id": None, "partidos": games}

def parse(path):
    with pdfplumber.open(path) as pdf:
        pages = [(p.extract_text() or "", p.extract_words()) for p in pdf.pages]
    lines = [line.strip() for text, _ in pages for line in text.splitlines() if line.strip()]
    if any("TORNEO APERTURA F.SALA" in line for line in lines):
        return parse_fs(lines)
    if any("PRIMERA AFICIONADOS F11" in line for line in lines):
        return parse_f11(lines)
    head = next((m for line in lines if (m := HEADER.search(line))), None)
    jorn = next((m for line in lines if (m := re.search(r"^Jornada\s+(\d+)$", line))), None)
    if not head or not jorn:
        raise ValueError("No se encontró división, temporada o jornada")
    games = []
    for _, words in pages:
        field_rows = sorted((w for w in words if w["text"] in ("Campo:", "Campo:Campo")), key=lambda w: w["top"])
        previous = 0
        for fw in field_rows:
            top = fw["top"]
            segment = [w for w in words if previous < w["top"] < top - 1]
            previous = top
            dates = [w for w in segment if DATE.fullmatch(w["text"])]
            times = [w for w in segment if TIME.fullmatch(w["text"])]
            if len(dates) != 1 or len(times) != 1:
                raise ValueError("Partido sin fecha u hora única")
            left = sorted((w for w in segment if 55 < w["x0"] < 260 and w["top"] >= dates[0]["top"] - 15 and not DATE.fullmatch(w["text"]) and not TIME.fullmatch(w["text"])), key=lambda w: (round(w["top"] / 8), w["x0"]))
            right = sorted((w for w in segment if w["x0"] >= 370 and w["top"] >= dates[0]["top"] - 15), key=lambda w: (round(w["top"] / 8), w["x0"]))
            local = " ".join(w["text"] for w in left)
            visitante = " ".join(w["text"] for w in right)
            field_words = sorted((w for w in words if top - 1 <= w["top"] <= top + 2 and w["x0"] >= fw["x0"]), key=lambda w: w["x0"])
            field_text = " ".join(w["text"] for w in field_words)
            if not local or not visitante:
                raise ValueError("No se pudieron leer equipos o campo: " + field_text)
            field, court = parse_f7_field(field_text)
            date = "-".join(reversed(dates[0]["text"].split("-")))
            games.append({"local": local, "local_id": slug(local), "visitante": visitante, "visitante_id": slug(visitante), "fecha": date, "hora": times[0]["text"], "campo": field, "pista": court})
    if len(games) != 6:
        raise ValueError(f"Se esperaban 6 encuentros, encontrados {len(games)}")
    # Read the opposite team column, including both lines of a wrapped name.
    rests = []
    for _, words in pages:
        for marker in (w for w in words if w["text"] == "Descansa"):
            parts = [w for w in words if abs(w["top"] - marker["top"]) <= 13
                     and (55 < w["x0"] < 260 if marker["x0"] > 300 else w["x0"] >= 370)]
            rests.append(" ".join(w["text"] for w in parts))
    if len(rests) > 1:
        raise ValueError("Más de un descanso en la jornada")
    rest = rests[0] if rests else None
    return {"temporada": head[3], "division": head[1].lower(), "jornada": int(jorn[1]), "fecha": min(g["fecha"] for g in games), "descansa": rest, "descansa_id": slug(rest) if rest else None, "partidos": games}

if __name__ == "__main__":
    print(json.dumps(parse(sys.argv[1]), ensure_ascii=False, indent=2))
