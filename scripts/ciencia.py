#!/usr/bin/env python3
"""
Sección opcional «Ciencia y avances» del diario del sábado. Está APAGADA por defecto.

Se prende en config.json:
  {"ciencia": {"activa": true, "temas": ["clima", "energía"]}}
`temas` es una guía para el modelo (qué buscar); vacío = lo que tenga evidencia (paper, ensayo, prueba hecha).

Uso:
  ciencia.py bajar [--diario <path>] [--max 3] [--minimo 300]
      # paso 4b [DET]: recorre diario.json["ciencia"] en orden (la mejor primero), resuelve cada
      #   `link` contra state/semana.json, baja la página y saca el texto (a_texto de lecturas.py).
      #   Se queda con las primeras --max que bajan con >= --minimo palabras (menos = muro o error).
      #   → state/ciencia_semana.json + state/completo/ciencia-<n>.txt
      #   Si bajan menos de --max, completa con las que tenían muro: `sin_texto: true` (resumen + link).

El paso 4 elige hasta 6 notas y las escribe en diario.json["ciencia"]:
  {"link": "every:3:9", "fuente": "every", "titulo": "en español", "resumen": "2 frases",
   "por_que": "1 frase", "evidencia": "paper, ensayo, prueba hecha"}

ciencia_semana.json: {"ciencia": [{...campos del diario..., n, url, palabras, minutos, titulo_original}],
                      "descartadas": [{"link", "motivo"}]}
Nunca rompe la corrida: si no baja ninguna, deja `ciencia: []` y sale con código 0.
Con la sección apagada no hace nada (a menos que pases --diario, para probar).
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

import lecturas                    # a_texto y bajar
from comun import HOME as BASE, config

SEMANA = BASE / 'state' / 'semana.json'
SALIDA = BASE / 'state' / 'ciencia_semana.json'
PALABRAS_POR_MIN = 230


def url_de_link(semana, link):
    """El id `slug:n:k` (o `slug:n:web`) → url, según semana.json. None si no existe."""
    try:
        slug, n, k = link.split(':')
        ed = next(e for f in semana['fuentes'] if f['slug'] == slug for e in f['ediciones'] if e['n'] == int(n))
    except (ValueError, StopIteration):
        return None
    if k == 'web':
        return ed.get('web') or ed.get('gmail')
    return next((l['url'] for l in ed['links'] if l['id'] == link), None)


def titulo_de(crudo):
    m = re.search(r'<title[^>]*>(.*?)</title>', crudo, re.S | re.I)
    return re.sub(r'\s+', ' ', html.unescape(m.group(1))).strip() if m else None


def bajar(a):
    semana = json.loads(SEMANA.read_text())
    ruta = Path(a.diario) if a.diario else BASE / 'state' / 'diario.json'
    try:
        cand = json.loads(ruta.read_text()).get('ciencia') or []
    except Exception as e:
        print(f'⚠ ciencia: no pude leer {ruta}: {e}', file=sys.stderr)
        cand = []
    (BASE / 'state' / 'completo').mkdir(parents=True, exist_ok=True)
    for viejo in (BASE / 'state' / 'completo').glob('ciencia-*.txt'):
        viejo.unlink()
    ok, descartadas, bloqueadas = [], [], []
    for c in cand:
        if len(ok) >= a.max:
            break
        link = c.get('link', '')
        url = url_de_link(semana, link)
        if not url or not url.startswith('http'):
            descartadas.append({'link': link, 'motivo': 'id inexistente en semana.json'})
            continue
        try:
            crudo = lecturas.bajar(url)
            texto = lecturas.a_texto(crudo)
        except Exception as e:
            descartadas.append({'link': link, 'motivo': f'no bajó: {str(e)[:120]}'})
            bloqueadas.append({**c, 'url': url})
            continue
        palabras = len(texto.split())
        if palabras < a.minimo:
            descartadas.append({'link': link, 'motivo': f'{palabras} palabras (< {a.minimo}): muro o página vacía'})
            bloqueadas.append({**c, 'url': url})
            continue
        n = len(ok) + 1
        (BASE / 'state' / 'completo' / f'ciencia-{n}.txt').write_text(texto)
        ok.append({**c, 'n': n, 'url': url, 'palabras': palabras,
                   'minutos': max(1, round(palabras / PALABRAS_POR_MIN)), 'titulo_original': titulo_de(crudo)})
    # Si no llegan a --max las que bajan enteras (muro, 403), se completa con las bloqueadas: salen con
    # resumen y link a la nota, sin texto en el libro (`sin_texto`).
    for c in bloqueadas:
        if len(ok) >= a.max:
            break
        ok.append({**c, 'n': len(ok) + 1, 'sin_texto': True, 'palabras': 0, 'minutos': None, 'titulo_original': None})
    SALIDA.write_text(json.dumps({'ciencia': ok, 'descartadas': descartadas}, ensure_ascii=False, indent=1))
    print(json.dumps({'bajaron': len(ok), 'palabras': [x['palabras'] for x in ok],
                      'descartadas': descartadas}, ensure_ascii=False))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('accion', choices=['bajar'])
    ap.add_argument('--diario', help='diario.json alternativo (para probar; salta el chequeo de config)')
    ap.add_argument('--max', type=int, default=3)
    ap.add_argument('--minimo', type=int, default=300, help='palabras mínimas para aceptar la nota')
    a = ap.parse_args()
    if not a.diario and not (config().get('ciencia') or {}).get('activa'):
        print(json.dumps({'activa': False, 'aviso': 'la sección de ciencia está apagada (config.json → ciencia.activa)'}))
        sys.exit(0)
    try:
        bajar(a)
    except Exception as e:           # el diario no depende de esto
        print(f'⚠ ciencia: {e}', file=sys.stderr)
        SALIDA.write_text(json.dumps({'ciencia': [], 'descartadas': [{'link': None, 'motivo': str(e)[:200]}]}))
