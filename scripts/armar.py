#!/usr/bin/env python3
"""
Pasos 4 y 5 del diario del sábado [DET]: arma el HTML y lo verifica.

Lee:
  state/semana.json          (de juntar.py: ediciones, links con id, versión web)
  state/destilado/<slug>.json (paso 2, un subagente por fuente)
  state/diario.json          (paso 3, la redacción)
  state/lecturas_semana.json (lecturas.py: links que guardaste a mano, sección «Lecturas destacadas»)
  state/ciencia_semana.json  (opcional, ciencia.py bajar: solo si activaste «ciencia» en config.json)

Escribe:
  ediciones/YYYY-MM-DD.html  (estilos inline: es el cuerpo del mail tal cual)
  state/verificacion.json    (lo que encontró el chequeo)

Los textos citan links por id (`nyt:2:5`, `every:1:web`). Este script los
resuelve contra semana.json. Un id que no existe NO se publica: el ítem sale
sin link y queda anotado en verificacion.json. Sale con código 1 si hubo
ids inventados, para que la corrida lo reporte.

Esquema de state/diario.json:
{
  "tapa": {"titulo": "...", "bajada": "...", "panorama": ["Mundo. ...", "AI y ciencia. ...", "Negocios. ...", "Ideas. ..."]},
  "secciones_intro": {"Internacional": "2 frases: qué tiene en común la sección esta semana y qué pesa más"},
  "temas": [{"seccion": "Internacional", "titulo": "...", "resumen": "2 frases",
             "difieren": "opcional: qué cuenta distinto cada fuente (solo si 2+ fuentes difieren de verdad; si no, omitir)",
             "articulos": [{"titulo": "el ángulo de ese artículo, en español", "fuente": "nyt", "link": "nyt:2:5",
                            "ancla": "opcional: 3 a 10 palabras copiadas LITERAL del texto de la edición donde se habla del tema"}]}],
             (articulos[0] = el recomendado; el resto = otras posturas)
             El título del artículo lleva a la versión web de la edición, al párrafo del texto a buscar: `ancla` si viene,
             si no el texto del link (`slug:n:k`). Un id `:web` sin `ancla` lleva a la edición entera. «fuente ↗» = la nota citada.
  "opinion": {"titulo": "...", "parrafos": ["...", "..."]},
  "como_te_afecta": [{"frente": "Trabajo", "texto": "..."}],
  "numeros": [{"cifra": "3,1%", "que": "...", "fuente": "cenital", "link": "cenital:2:4"}],
  "proximos": [{"cuando": "mar 14/10", "que": "...", "fuente": "intrigue", "link": "intrigue:2:3"}],
  "leer_completo": [{"titulo": "...", "por_que": "...", "fuente": "every", "link": "every:3:web"}],
  "ciencia": [{"link": "every:3:5", "fuente": "every", "titulo": "en español", "resumen": "2 frases",
               "por_que": "1 frase: por qué importa", "evidencia": "qué la respalda"}]   (solo si config.ciencia.activa)
}
Los destacados por fuente salen de state/destilado/<slug>.json (campo "destacados").
«lo_que_paso» (hechos sueltos) y «coinciden» son el formato viejo: «Qué pasó» va por temas y cada tema
trae sus diferencias. Un diario.json viejo con lo_que_paso se arma igual (un tema por hecho).

«ciencia» del diario es la lista que escribe el paso 4; lo que arma el mail es state/ciencia_semana.json
(el paso 4b: solo las que bajaron, con n, url, minutos). La sección sale después de «Qué pasó».
Está apagada por defecto: se prende con {"ciencia": {"activa": true}} en config.json (o con --ciencia).

Uso: armar.py [--fecha YYYY-MM-DD] [--salida DIR] [--diario PATH] [--ciencia PATH]
  --salida   escribe el HTML y verificacion.json en DIR (default: ediciones/ y state/), para probar sin pisar nada
  --diario   lee ese diario.json en vez de state/diario.json (para probar con un fixture)
  --ciencia  lee ese ciencia_semana.json en vez de state/ciencia_semana.json (y prende la sección)
Si el mail pasa los 98 KB (Gmail lo corta arriba de ~102 KB), se achica solo: primero menos destacados en
«Por fuente», después «fuente ↗» solo en los artículos que entran (recomendados y URLs cortas primero).
Queda anotado en verificacion.json como «recortes».
Todas las rutas son relativas a DIARIO_HOME (ver comun.py).
"""
import argparse
import base64
import datetime as dt
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

from comun import HOME as BASE, config, secciones

MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']

# Paleta: diario sobrio. Tinta, papel, un rojo de acento.
TINTA, GRIS, LINEA, PAPEL, ACENTO, SUAVE = '#1b1b1b', '#5f5f5f', '#e4dfd5', '#fbf9f4', '#9c2b1f', '#f3eee4'
# Orden y emoji de las secciones de noticias: salen de config.json. Una sección nueva va al final con 📰.
ORDEN_SECCIONES, EMOJI_SECCION = secciones()
EMOJI = {**EMOJI_SECCION,
         'Cómo te afecta': '🎯', 'Opinión': '✍️', 'Números de la semana': '🔢',
         'Qué mirar en las próximas semanas': '📅', 'Para leer completo': '📖', 'Por fuente': '📬', 'Lecturas destacadas': '⭐',
         'Ciencia y avances': '🔭'}


def con_emoji(titulo):
    if titulo and not titulo[0].isalnum() and titulo[0] not in '¿¡«"':
        return titulo                     # la redacción ya le puso uno
    return f'{EMOJI.get(titulo, "📰")} {titulo}'


TECHO = 98000   # bytes: Gmail corta el mail arriba de ~102 KB
SERIF = "Georgia,serif"   # fallbacks cortos: el mail tiene techo de 98 KB (Georgia está en Mac, iOS y Windows)
SANS = "-apple-system,Helvetica,Arial,sans-serif"


def e(t):
    return html.escape(str(t or ''), quote=True)


def norm(t):
    """Para comparar textos: sin mayúsculas, espacios colapsados, comillas y guiones normalizados."""
    t = re.sub('[\u200b-\u200f\u034f\u00ad\u2060\ufeff]', '', str(t or '')).replace('\xa0', ' ')
    t = re.sub('[‘’‚`´]', "'", t)
    t = re.sub('[“”„«»]', '"', t)
    t = re.sub('[–—]', '-', t)
    t = re.sub(r'\s*\[\d+\]', '', t).replace('*', '')
    return re.sub(r'\s+', ' ', t).strip().casefold()


def buscar_texto(ar, texto_link):
    """Texto a buscar en la edición: `ancla` si viene; si no, el texto del link (`slug:n:k`).
    Vacío (sin búsqueda) si mide menos de 4 caracteres o si el id es `:web` sin ancla."""
    t = (ar.get('ancla') or '').strip()
    if not t:
        lid = str(ar.get('link') or '').strip()
        if lid.endswith(':web'):
            return ''
        t = (texto_link or {}).get(lid, '')
    t = re.sub(r'\s+', ' ', str(t)).strip()
    return t if len(t) >= 4 else ''


def fragmento(texto, tope=70):
    """Text fragment (#:~:text=) con el principio del texto, cortado en palabra."""
    t = texto if len(texto) <= tope else texto[:tope].rsplit(' ', 1)[0]
    return '#:~:text=' + urllib.parse.quote(t.strip(' .,;:'), safe='').replace('-', '%2D')


def desenvolver(u):
    """Every envuelve algunos links en un redirect de tracking (every.to/emails/click/<hash>/<base64 con la URL real>).
    Se decodifica para achicar el mail (techo de 98 KB) y para que el fragmento caiga en la página real."""
    if u and 'every.to/emails/click/' in u:
        try:
            seg = u.split('/click/', 1)[1].split('/', 1)[1].split('?')[0]
            real = json.loads(base64.urlsafe_b64decode(seg + '=' * (-len(seg) % 4)))['url']
            return real if real.startswith('http') else u
        except Exception:
            return u
    return u


class Links:
    """Resuelve ids a URLs y anota los que no existen."""

    def __init__(self, semana):
        self.url, self.min, self.malos, self.usados = {}, {}, [], set()
        self.texto, self.eds, self.fuentes_posibles = {}, {}, []
        for f in semana['fuentes']:
            for ed in f['ediciones']:
                web_id = f'{f["slug"]}:{ed["n"]}:web'
                web = desenvolver(ed['web'])
                self.url[web_id] = web or ed['gmail']
                self.min[web_id] = ed['minutos']
                self.eds[(f['slug'], str(ed['n']))] = (web, ed['gmail'])
                for l in ed['links']:
                    self.url[l['id']] = desenvolver(l['url'])
                    self.texto[l['id']] = l.get('texto', '')

    def __call__(self, lid, donde):
        if not lid:
            return None
        u = self.url.get(lid.strip())
        if u is None:
            self.malos.append({'id': lid, 'donde': donde})
        else:
            self.usados.add(lid)
        return u

    def minutos(self, lid):
        """Minutos de la edición a la que lleva el link (los ids son slug:n:…)."""
        partes = str(lid or '').strip().split(':')
        return self.min.get(f'{partes[0]}:{partes[1]}:web') if len(partes) >= 2 else None

    def articulo(self, ar, donde):
        """(href del título, href de «fuente ↗» o None) de un artículo de un tema.
        Título: versión web de la edición con text fragment (sin web: el hilo de Gmail, sin fragmento).
        «fuente ↗»: la URL externa del link citado."""
        lid = str(ar.get('link') or '').strip()
        u = self(lid, donde)
        if u is None:
            return None, None
        partes = lid.split(':')
        web, gmail = self.eds.get((partes[0], partes[1] if len(partes) > 1 else ''), (None, None))
        if not web and not gmail:
            return u, None
        if web:
            t = buscar_texto(ar, self.texto)
            href = web.split('#')[0] + (fragmento(t) if t else '')
        else:
            href = gmail
        fuente = u if (not lid.endswith(':web') and u not in (web, gmail)) else None
        return href, fuente


def temas_de(diario):
    """«temas» del diario; un diario viejo con lo_que_paso pasa a un tema por hecho."""
    if diario.get('temas'):
        return diario['temas']
    return [{'seccion': it.get('seccion'), 'titulo': it.get('titulo'), 'resumen': it.get('texto'),
             'articulos': [{'titulo': it.get('titulo'), 'fuente': it.get('fuente'), 'link': it.get('link')}]}
            for it in diario.get('lo_que_paso', [])]


def a(url, texto, color=ACENTO):
    if not url:
        return e(texto)
    return (f'<a href="{e(url)}" style="color:{color};text-decoration:none;'
            f'border-bottom:1px solid {LINEA};">{e(texto)}</a>')


def seccion(titulo, cuerpo, kicker=None):
    k = (f'<div style="font:600 11px/1 {SANS};letter-spacing:.14em;text-transform:uppercase;'
         f'color:{ACENTO};margin:0 0 6px;">{e(kicker)}</div>') if kicker else ''
    return (f'<tr><td style="padding:28px 28px 4px;">{k}'
            f'<h2 style="font:700 22px/1.25 {SERIF};color:{TINTA};margin:0 0 14px;'
            f'padding-bottom:8px;border-bottom:2px solid {TINTA};">{e(con_emoji(titulo))}</h2>'
            f'{cuerpo}</td></tr>')


def p(texto, size=16, color=TINTA, margen='0 0 12px', fam=SANS):
    return f'<p style="font:400 {size}px/1.6 {fam};color:{color};margin:{margen};">{texto}</p>'


def fecha_larga(d):
    return f'{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}'


def cargar_ciencia(path=None):
    """Las notas de ciencia de la semana, o [] si la sección está apagada o no hay archivo.
    Apagada por defecto: con `--ciencia PATH` se lee ese archivo; sin él, solo si config.json
    trae {"ciencia": {"activa": true}} se lee state/ciencia_semana.json."""
    if not path and not (config().get('ciencia') or {}).get('activa'):
        return []
    try:
        return json.loads(Path(path or BASE / 'state' / 'ciencia_semana.json').read_text()).get('ciencia') or []
    except Exception:
        return []


def texto_ciencia(n, path=None):
    """Texto entero de la nota n: ciencia-<n>.txt en <dir del json>/completo/ si existe, si no state/completo/."""
    nombre = f'ciencia-{n}.txt'
    if path:
        c = Path(path).parent / 'completo' / nombre
        if c.exists():
            return c.read_text()
    c = BASE / 'state' / 'completo' / nombre
    return c.read_text() if c.exists() else ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fecha', help='fecha de la edición YYYY-MM-DD (default: hoy)')
    ap.add_argument('--salida', help='carpeta donde escribir el HTML y verificacion.json (default: ediciones/ y state/)')
    ap.add_argument('--diario', help='diario.json alternativo (default: state/diario.json)')
    ap.add_argument('--ciencia', help='ciencia_semana.json alternativo (default: state/ciencia_semana.json, si está activa)')
    args = ap.parse_args()

    semana = json.loads((BASE / 'state' / 'semana.json').read_text())
    diario = json.loads(Path(args.diario or BASE / 'state' / 'diario.json').read_text())
    destilado = {}
    for f in (BASE / 'state' / 'destilado').glob('*.json'):
        try:
            destilado[f.stem] = json.loads(f.read_text())
        except json.JSONDecodeError:
            print(f'⚠ destilado ilegible: {f.name}', file=sys.stderr)
    hoy = dt.date.fromisoformat(args.fecha) if args.fecha else dt.date.today()
    ciencia = cargar_ciencia(args.ciencia)

    # Si pasa los 98 KB (Gmail corta arriba de ~102 KB) se achica solo y queda anotado en verificacion.json:
    # 1) menos destacados en «Por fuente»; 2) «fuente ↗» solo en los artículos que entran: primero los
    # recomendados, después los de URL más corta (hay redirects de tracking que no se pueden achicar)
    def tam(r):
        return len(r[0].encode())
    recorte = ''
    for dest in (2, 1, 0):
        r = construir(semana, diario, destilado, ciencia, hoy, {'dest': dest, 'fuente': None})
        if tam(r) <= TECHO:
            recorte = f'destacados por fuente: {dest} de 2' if dest < 2 else ''
            break
    else:
        base = construir(semana, diario, destilado, ciencia, hoy, {'dest': 0, 'fuente': set()})
        pos = sorted(base[1].fuentes_posibles, key=lambda x: (not x[1], x[2]))
        margen, ok, usado = TECHO - tam(base), [], 0
        for donde, reco, costo in pos:
            if usado + costo <= margen:
                ok.append(donde)
                usado += costo
        while True:
            r = construir(semana, diario, destilado, ciencia, hoy, {'dest': 0, 'fuente': set(ok)})
            if tam(r) <= TECHO or not ok:
                break
            ok.pop()
        recorte = f'sin destacados en «Por fuente»; «fuente ↗» en {len(ok)} de {len(pos)} artículos'
    cuerpo, L, vacias, n_ed, con = r

    salida_dir = Path(args.salida) if args.salida else BASE / 'ediciones'
    salida_dir.mkdir(parents=True, exist_ok=True)
    salida = salida_dir / f'{hoy.isoformat()}.html'
    salida.write_text(cuerpo)
    verif = {'archivo': str(salida.relative_to(BASE)) if salida.is_relative_to(BASE) else str(salida),
             'ediciones_leidas': n_ed,
             'fuentes_con_material': len(con), 'links_usados': len(L.usados),
             'ids_inexistentes': L.malos, 'secciones_vacias_omitidas': vacias,
             'bytes': len(cuerpo.encode())}
    if recorte:
        verif['recortes'] = recorte
    if verif['bytes'] > TECHO:  # Gmail corta el mail arriba de ~102 KB y esconde el final
        verif['aviso'] = 'pesa más de 98 KB: Gmail puede recortarlo. Sacar ítems de «Por fuente» o de los temas.'
    vpath = (salida_dir / 'verificacion.json') if args.salida else BASE / 'state' / 'verificacion.json'
    vpath.write_text(json.dumps(verif, ensure_ascii=False, indent=1))
    print(json.dumps(verif, ensure_ascii=False))
    sys.exit(1 if L.malos else 0)


def construir(semana, diario, destilado, ciencia, hoy, cfg):
    """Arma el HTML del mail. Devuelve (html, Links, secciones vacías, n ediciones, fuentes con material).
    `cfg`: {'dest': cuántos destacados por fuente, 'fuente': None (en todos) o set de artículos con «fuente ↗»}."""
    L = Links(semana)
    nombre = {f['slug']: f['nombre'] for f in semana['fuentes']}
    desde = dt.datetime.fromisoformat(semana['desde']).date()
    hasta = dt.datetime.fromisoformat(semana['hasta']).date() - dt.timedelta(days=1)
    con = [f for f in semana['fuentes'] if f['ediciones']]
    sin = [f for f in semana['fuentes'] if not f['ediciones']]
    n_ed = sum(len(f['ediciones']) for f in con)
    vacias = []

    def fuente_tag(slug):
        return f'<span style="font:600 11px/1 {SANS};letter-spacing:.06em;text-transform:uppercase;color:{GRIS};">{e(nombre.get(slug, slug))}</span>'

    filas = []
    filas_sec, filas_op, filas_nums = [], [], []   # se acomodan después de la tapa: números, opinión, secciones

    # 1. Tapa
    tapa = diario.get('tapa', {})
    filas.append(
        f'<tr><td style="padding:30px 28px 22px;border-bottom:1px solid {LINEA};text-align:center;">'
        f'<div style="font:600 11px/1 {SANS};letter-spacing:.2em;text-transform:uppercase;color:{GRIS};">'
        f'{e(fecha_larga(hoy))} · semana del {desde.day}/{desde.month} al {hasta.day}/{hasta.month}</div>'
        f'<div style="font:700 40px/1.05 {SERIF};color:{TINTA};margin:12px 0 4px;letter-spacing:-.5px;">El diario del sábado</div>'
        f'<div style="font:400 13px/1.4 {SANS};color:{GRIS};">{n_ed} newsletters de {len(con)} fuentes que te llegaron esta semana</div>'
        f'</td></tr>')
    idx_tras_tapa = len(filas) + (1 if tapa.get('titulo') else 0)
    if tapa.get('titulo'):
        filas.append(
            f'<tr><td style="padding:26px 28px 8px;">'
            f'<div style="font:700 30px/1.15 {SERIF};color:{TINTA};margin:0 0 10px;">{e(tapa["titulo"])}</div>'
            + p(e(tapa.get('bajada', '')), 18, GRIS, '0 0 14px', SERIF)
            + ''.join(p(e(x), 15, TINTA, '0 0 10px') for x in tapa.get('panorama', [])) + '</td></tr>')

    # 1b. Lecturas destacadas: los links que guardaste a mano (state/lecturas_semana.json).
    # Van arriba de todo, en caja resaltada. No pasan por Links(): la URL la pusiste vos, no el modelo.
    from lecturas import cargar_semana
    filas_lect = []
    lects = cargar_semana()
    if lects:
        items = []
        for x in lects:
            meta = ' · '.join(t for t in (x.get('autor'), x.get('publicado'),
                                          f'{x["minutos"]} min' if x.get('minutos') else None) if t)
            items.append(f'<div style="margin:0 0 14px;">'
                         f'<div style="font:700 18px/1.3 {SERIF};margin:0 0 4px;">{a(x.get("url"), x.get("titulo") or x.get("url"), TINTA)}</div>'
                         + p(e(x.get('resumen')), 15, TINTA, '0 0 4px')
                         + f'<div style="font:400 12px/1.4 {SANS};color:{GRIS};">{e(meta)}</div></div>')
        filas_lect.append(f'<tr><td style="padding:22px 28px 0;"><div style="background:#fff7e0;padding:18px 20px 6px;'
                          f'border:2px solid {ACENTO};">'
                          f'<div style="font:600 11px/1 {SANS};letter-spacing:.14em;text-transform:uppercase;color:{ACENTO};margin:0 0 6px;">Lo que guardaste</div>'
                          f'<div style="font:700 22px/1.25 {SERIF};color:{TINTA};margin:0 0 12px;">{e(con_emoji("Lecturas destacadas"))}</div>'
                          + ''.join(items) + '</div></td></tr>')
    else:
        vacias.append('lecturas')

    # 2. Qué pasó, por sección y por tema: resumen, en qué difieren, recomendado y otras posturas
    def etiqueta(t, color):
        return (f'<div style="font:700 10px/1 Arial,sans-serif;letter-spacing:.14em;color:{color};margin:10px 0 6px;">'
                f'{t.upper()}</div>')

    def articulo(ar, donde, reco):
        href, fuente = L.articulo(ar, donde)
        mins = L.minutos(ar.get('link'))
        meta = ' · '.join(x for x in (f'{mins} min' if mins else None, nombre.get(ar.get('fuente'), ar.get('fuente'))) if x)
        meta = e(meta)
        if fuente:
            chico = f' · <a href="{e(fuente)}" style="color:{GRIS}">fuente ↗</a>'
            L.fuentes_posibles.append((donde, reco, len(chico.encode())))
            if cfg['fuente'] is None or donde in cfg['fuente']:    # None = en todos
                meta += chico
        # Markup corto a propósito: con 30-40 artículos por semana, cada byte de estilo cuenta para el techo de 98 KB
        tit = f'<a href="{e(href)}" style="color:{TINTA}">{e(ar.get("titulo"))}</a>' if href else e(ar.get('titulo'))
        return (f'<p style="font:{700 if reco else 400} 16px/1.4 Georgia,serif;margin:0 0 6px;">{tit} '
                f'<span style="font:12px Arial,sans-serif;color:{GRIS}">· {meta}</span></p>')

    grupos = {}
    for i, t in enumerate(temas_de(diario), 1):
        arts = t.get('articulos') or []
        if len(arts) == 1 and not t.get('difieren'):
            # Una sola fuente: el título del tema es el link, con minutos y fuente al lado (sin repetirlo abajo)
            grupos.setdefault((t.get('seccion') or 'Otros').strip(), []).append(
                f'<div style="margin:0 0 24px;">' + articulo(dict(arts[0], titulo=t.get('titulo')), f'temas[{i}].articulos[1]', True)
                .replace('16px/1.4', '19px/1.3', 1) + p(e(t.get('resumen')), 15, TINTA, '0') + '</div>')
            continue
        cuerpo = (f'<div style="font:700 19px/1.3 {SERIF};color:{TINTA};margin:0 0 6px;">{e(t.get("titulo"))}</div>'
                  + p(e(t.get('resumen')), 15, TINTA, '0 0 8px'))
        if t.get('difieren') and len(arts) > 1:
            cuerpo += (f'<div style="border-left:3px solid {TINTA};padding:0 0 0 12px;margin:0 0 4px;">'
                       + p(f'<b>En qué difieren.</b> {e(t["difieren"])}', 15, TINTA, '0') + '</div>')
        if arts:
            cuerpo += etiqueta('Recomendado', ACENTO) + articulo(arts[0], f'temas[{i}].articulos[1]', True)
        if len(arts) > 1:
            cuerpo += etiqueta('Otras posturas', GRIS) + ''.join(
                articulo(ar, f'temas[{i}].articulos[{j}]', False) for j, ar in enumerate(arts[1:], 2))
        grupos.setdefault((t.get('seccion') or 'Otros').strip(), []).append(
            f'<div style="margin:0 0 24px;">{cuerpo}</div>')
    secciones = sorted(grupos, key=lambda k: (ORDEN_SECCIONES.index(k) if k in ORDEN_SECCIONES
                                              else len(ORDEN_SECCIONES), list(grupos).index(k)))
    if secciones:
        intros = diario.get('secciones_intro') or {}
        for k in secciones:
            intro = (p(e(intros[k]), 16, TINTA, '0 0 16px', SERIF).replace('color:', 'font-style:italic;color:', 1)
                     if intros.get(k) else '')
            filas_sec.append(seccion(k, intro + ''.join(grupos[k]), 'La semana'))
    else:
        vacias.append('lo_que_paso')

    # 2b. Ciencia y avances (opcional, después de «Qué pasó»): las notas que bajó ciencia.py, el título va a la nota
    filas_cien = []
    if ciencia:
        notas = []
        for x in ciencia:
            L(x.get('link'), f'ciencia[{x.get("n")}]')
            meta = ' · '.join(t for t in (f'{x["minutos"]} min' if x.get('minutos') else None,
                                          nombre.get(x.get('fuente'), x.get('fuente'))) if t)
            notas.append(f'<div style="margin:0 0 22px;">'
                         f'<p style="font:700 19px/1.3 Georgia,serif;margin:0 0 6px;">{a(x.get("url"), x.get("titulo"), TINTA)} '
                         f'<span style="font:12px Arial,sans-serif;color:{GRIS}">· {e(meta)}</span></p>'
                         + p(e(x.get('resumen')), 15, TINTA, '0 0 6px')
                         + p(f'Por qué importa: {e(x.get("por_que"))}', 14, GRIS, '0') + '</div>')
        filas_cien.append(seccion('Ciencia y avances', ''.join(notas), 'Con evidencia'))
    else:
        vacias.append('ciencia')

    # 3. Opinión
    op = diario.get('opinion') or {}
    if op.get('parrafos'):
        cuerpo = (f'<div style="font:italic 700 20px/1.3 {SERIF};color:{TINTA};margin:0 0 12px;">{e(op.get("titulo"))}</div>'
                  + ''.join(p(e(x), 17, TINTA, '0 0 14px', SERIF) for x in op['parrafos'])
                  + p('Opinión de Claude, escrita a partir de tus newsletters. Discutila.', 12, GRIS, '4px 0 0'))
        filas_op.append(f'<tr><td style="padding:8px 28px 0;"><div style="background:{SUAVE};padding:22px 22px 10px;'
                     f'border-left:4px solid {ACENTO};">'
                     f'<div style="font:600 11px/1 {SANS};letter-spacing:.14em;text-transform:uppercase;color:{ACENTO};margin:0 0 8px;">✍️ Opinión</div>'
                     f'{cuerpo}</div></td></tr>')
    else:
        vacias.append('opinion')

    # 4. Cómo te afecta
    items = [f'<tr><td valign="top" style="padding:0 12px 14px 0;white-space:nowrap;font:700 12px/1.6 {SANS};'
             f'color:{ACENTO};text-transform:uppercase;letter-spacing:.06em;">{e(x.get("frente"))}</td>'
             f'<td valign="top" style="padding:0 0 14px;font:400 15px/1.55 {SANS};color:{TINTA};">{e(x.get("texto"))}</td></tr>'
             for x in diario.get('como_te_afecta', [])]
    if items:
        filas.append(seccion('Cómo te afecta', f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%">{"".join(items)}</table>', 'Para vos'))
    else:
        vacias.append('como_te_afecta')

    # 5. Números de la semana
    nums = []
    for i, n in enumerate(diario.get('numeros', []), 1):
        if not n.get('fuente'):
            L.malos.append({'id': '(sin fuente)', 'donde': f'numeros[{i}]'})
            continue
        url = L(n.get('link'), f'numeros[{i}]')
        nums.append(
            f'<td valign="top" width="50%" style="padding:0 8px 16px 0;">'
            f'<div style="font:700 28px/1.1 {SERIF};color:{ACENTO};">{e(n["cifra"])}</div>'
            f'<div style="font:400 14px/1.45 {SANS};color:{TINTA};margin:4px 0 2px;">{e(n.get("que"))}</div>'
            f'<div style="font:400 12px/1.4 {SANS};color:{GRIS};">{a(url, nombre.get(n["fuente"], n["fuente"]), GRIS)}</div></td>')
    if nums:
        grid = ''.join('<tr>' + ''.join(nums[k:k + 2]) + '</tr>' for k in range(0, len(nums), 2))
        filas_nums.append(seccion('Números de la semana', f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%">{grid}</table>'))
    else:
        vacias.append('numeros')
    # Índice del número (mismo orden que el EPUB del Kindle): lista las partes que existen
    partes = ([] if 'lecturas' in vacias else ['Lecturas destacadas'])
    partes += ([] if 'numeros' in vacias else ['Números de la semana'])
    partes += ([] if 'opinion' in vacias else ['Opinión']) + list(secciones if 'lo_que_paso' not in vacias else [])
    partes += [] if 'ciencia' in vacias else ['Ciencia y avances']
    partes += [t for t, k in (('Cómo te afecta', 'como_te_afecta'),
                              ('Qué mirar en las próximas semanas', 'proximos'), ('Para leer completo', 'leer_completo')) if k not in vacias]
    partes.append('Por fuente')
    fila_indice = (f'<tr><td style="padding:14px 28px 0;font:400 13px/1.6 {SANS};color:{GRIS};">'
                   f'<b style="color:{TINTA};">En este número:</b> {e(" · ".join(con_emoji(t) for t in partes))}</td></tr>')
    # orden canónico (igual al EPUB): tapa, índice, números, opinión, qué pasó por sección, cómo te afecta, ...
    filas[idx_tras_tapa:idx_tras_tapa] = [fila_indice] + filas_lect + filas_nums + filas_op + filas_sec + filas_cien

    # 6. Qué mirar en las próximas semanas (solo el mundo: la agenda personal no va acá)
    items = []
    for i, x in enumerate(diario.get('proximos', []), 1):
        url = L(x.get('link'), f'proximos[{i}]')
        items.append(f'<tr><td valign="top" style="padding:0 14px 12px 0;white-space:nowrap;font:700 14px/1.5 {SERIF};color:{ACENTO};">{e(x.get("cuando"))}</td>'
                     f'<td valign="top" style="padding:0 0 12px;font:400 15px/1.5 {SANS};color:{TINTA};">{a(url, x.get("que"), TINTA)} '
                     f'<span style="color:{GRIS};font-size:12px;">· {e(nombre.get(x.get("fuente"), x.get("fuente")))}</span></td></tr>')
    if items:
        filas.append(seccion('Qué mirar en las próximas semanas', f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%">{"".join(items)}</table>'))
    else:
        vacias.append('proximos')

    # 7. Para leer completo
    items = []
    for i, x in enumerate(diario.get('leer_completo', []), 1):
        url = L(x.get('link'), f'leer_completo[{i}]')
        mins = L.min.get((x.get('link') or '').strip())
        meta = nombre.get(x.get('fuente'), x.get('fuente')) + (f' · {mins} min' if mins else '')
        items.append(f'<div style="margin:0 0 16px;padding:14px 16px;border:1px solid {LINEA};background:#fff;">'
                     f'<div style="font:700 17px/1.3 {SERIF};margin:0 0 4px;">{a(url, x.get("titulo"), TINTA)}</div>'
                     + p(e(x.get('por_que')), 14, TINTA, '0 0 6px')
                     + f'<div style="font:400 12px/1 {SANS};color:{GRIS};">{e(meta)}</div></div>')
    if items:
        filas.append(seccion('Para leer completo', ''.join(items), 'Si tenés un rato'))
    else:
        vacias.append('leer_completo')

    # 8. Por fuente: ediciones con su versión web + destacados del destilado
    bloques = []
    orden = {'noticias': 0, 'tech-ai': 1, 'negocio': 2, 'ideas': 3}
    for f in sorted(con, key=lambda f: orden.get(f['tipo'], 9)):
        eds = ' · '.join(
            a(ed['web'] or ed['gmail'], f'{ed["asunto"][:70]}' + ('' if ed['web'] else ' (Gmail)'), GRIS)
            for ed in f['ediciones'])
        dest = []
        # Hasta 2 destacados por fuente (eran 3), sin los que ya salen como artículo en «Qué pasó»:
        # desde que va por temas, repetirlos solo suma peso al mail (techo de 98 KB)
        ya = {str(ar.get('link') or '').strip() for t in temas_de(diario) for ar in t.get('articulos') or []}
        frescos = [d for d in (destilado.get(f['slug']) or {}).get('destacados', [])
                   if str(d.get('link') or '').strip() not in ya]
        for i, d in enumerate(frescos[:cfg['dest']], 1):
            url = L(d.get('link'), f'destacados.{f["slug"]}[{i}]')
            dest.append(f'<li style="margin:0 0 6px;font:400 14px/1.5 {SANS};color:{TINTA};">'
                        f'<b>{a(url, d.get("titulo"), TINTA)}</b>. {e(d.get("linea"))}</li>')
        bloques.append(
            f'<div style="margin:0 0 20px;padding:0 0 14px;border-bottom:1px solid {LINEA};">'
            f'<div style="font:700 16px/1.3 {SERIF};color:{TINTA};margin:0 0 6px;">{e(f["nombre"])} '
            f'<span style="font:400 12px {SANS};color:{GRIS};">· {len(f["ediciones"])} ediciones</span></div>'
            + (f'<ul style="margin:0 0 8px;padding-left:18px;">{"".join(dest)}</ul>' if dest else '')
            + f'<div style="font:400 12px/1.6 {SANS};color:{GRIS};">Versiones web: {eds}</div></div>')
    if bloques:
        filas.append(seccion('Por fuente', ''.join(bloques), 'Todo lo que llegó'))

    # 9. Pie
    pie = f'Fuentes leídas: {", ".join(f["nombre"] for f in con)}.'
    if sin:
        pie += f' Sin ediciones esta semana: {", ".join(f["nombre"] for f in sin)}.'
    filas.append(f'<tr><td style="padding:22px 28px 30px;border-top:1px solid {LINEA};">'
                 + p(e(pie), 12, GRIS, '0 0 6px')
                 + p(f'El diario del sábado · {hoy.isoformat()} · lo arma Claude con tus newsletters de la semana.', 12, GRIS, '0')
                 + '</td></tr>')

    cuerpo = (f'<!doctype html><html lang="es"><head><meta charset="utf-8">'
              f'<meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<meta name="color-scheme" content="light only">'
              f'<title>El diario del sábado · {hoy.isoformat()}</title></head>'
              f'<body style="margin:0;padding:0;background:{SUAVE};">'
              f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="background:{SUAVE};">'
              f'<tr><td align="center" style="padding:16px 8px;">'
              f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%" '
              f'style="max-width:640px;background:{PAPEL};border:1px solid {LINEA};">'
              + ''.join(filas) + '</table></td></tr></table></body></html>')

    return cuerpo, L, vacias, n_ed, con


if __name__ == '__main__':
    main()
