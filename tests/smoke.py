#!/usr/bin/env python3
"""
Prueba de humo sin Gmail: arma una semana inventada en una carpeta temporal y corre
armar.py y kindle.py contra ella. Sirve para ver que el diario se arma en tu máquina
antes de conectar nada. Cubre también los links al párrafo, el recorte bajo 98 KB, los
flags --salida/--ciencia y el chequeo del EPUB.

Uso: python3 tests/smoke.py [--guardar CARPETA]   # con --guardar deja el HTML y el EPUB ahí
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

SEMANA = {
    'desde': '2026-10-17T00:00:00-03:00', 'hasta': '2026-10-24T09:30:00-03:00', 'generado': '2026-10-24T09:30:00-03:00',
    'fuentes': [
        {'slug': 'mundo', 'nombre': 'Diario Mundo', 'idioma': 'es', 'tipo': 'noticias', 'ediciones': [
            {'n': 1, 'message_id': 'a1', 'thread_id': 'a1', 'asunto': 'La cumbre del clima cierra sin acuerdo',
             'fecha': 'Mon, 19 Oct 2026 07:00:00 +0000', 'gmail': 'https://mail.google.com/mail/u/0/#all/a1',
             'web': 'https://example.com/mundo/1', 'minutos': 6,
             'links': [{'texto': 'La cumbre, en detalle', 'url': 'https://example.com/mundo/cumbre', 'id': 'mundo:1:1'}]}]},
        {'slug': 'techie', 'nombre': 'Techie Weekly', 'idioma': 'en', 'tipo': 'tech-ai', 'ediciones': [
            {'n': 1, 'message_id': 'b1', 'thread_id': 'b1', 'asunto': 'A new open model tops the charts',
             'fecha': 'Wed, 21 Oct 2026 12:00:00 +0000', 'gmail': 'https://mail.google.com/mail/u/0/#all/b1',
             'web': None, 'minutos': 4,
             'links': [{'texto': 'Benchmark results', 'url': 'https://example.com/tech/bench', 'id': 'techie:1:1'}]}]},
        {'slug': 'vacio', 'nombre': 'Newsletter Callado', 'idioma': 'en', 'tipo': 'ideas', 'ediciones': []},
    ]}

DESTILADO = {
    'mundo': {'fuente': 'mundo', 'hechos': [{'titulo': 'Cumbre sin acuerdo', 'resumen': 'Cerró sin metas nuevas. Pesa en 2027.', 'importancia': 3, 'link': 'mundo:1:1'}],
              'cifras': [{'cifra': '1,5 °C', 'que': 'el tope que nadie quiso firmar', 'link': 'mundo:1:1'}],
              'proximos': [{'cuando': 'mar 3/11', 'que': 'vuelve la negociación', 'link': 'mundo:1:web'}],
              'largas': [{'titulo': 'La cumbre, en detalle', 'por_que': 'explica quién frenó', 'link': 'mundo:1:web'}],
              'destacados': [{'titulo': 'Cumbre sin acuerdo', 'linea': 'Cerró sin metas.', 'link': 'mundo:1:1'}] * 3},
    'techie': {'fuente': 'techie', 'hechos': [{'titulo': 'Un modelo abierto lidera', 'resumen': 'Supera a los cerrados en dos pruebas. Baja precios.', 'importancia': 2, 'link': 'techie:1:1'}],
               'cifras': [{'cifra': '92%', 'que': 'el puntaje en la prueba principal', 'link': 'techie:1:1'}],
               'proximos': [], 'largas': [],
               'destacados': [{'titulo': 'Modelo abierto', 'linea': 'Lidera dos pruebas.', 'link': 'techie:1:1'}] * 3},
}

DIARIO = {
    'tapa': {'titulo': 'La cumbre se cae, un modelo abierto sube y el mundo mira', 'bajada': 'Clima, AI y precios.',
             'panorama': ['Mundo. La cumbre cerró sin acuerdo.', 'AI y ciencia. Un modelo abierto lidera.',
                          'Negocios. Bajan los precios de API.', 'Ideas. Semana tranquila.']},
    'secciones_intro': {'Internacional': 'Una semana de frenos.', 'AI': 'Lo abierto empuja.'},
    'temas': [
        {'seccion': 'Internacional', 'titulo': 'La cumbre del clima cierra sin acuerdo',
         'resumen': 'No hubo metas nuevas. Vuelve en noviembre.',
         'difieren': 'Diario Mundo habla de fracaso; Techie Weekly lo ve como un paso hacia lo que viene.',
         'articulos': [{'titulo': 'La cumbre, en detalle', 'fuente': 'mundo', 'link': 'mundo:1:1'},
                       {'titulo': 'Lo que cambia para el sector', 'fuente': 'techie', 'link': 'techie:1:1'}]},
        {'seccion': 'AI', 'titulo': 'Un modelo abierto lidera dos pruebas', 'resumen': 'Supera a los cerrados. Baja precios.',
         'articulos': [{'titulo': 'Un modelo abierto lidera dos pruebas', 'fuente': 'techie', 'link': 'techie:1:1'}]},
        {'seccion': 'AI', 'titulo': 'Un id inventado no se publica', 'resumen': 'Este link no existe.',
         'articulos': [{'titulo': 'Un id inventado no se publica', 'fuente': 'techie', 'link': 'techie:9:9'}]},
    ],
    'opinion': {'titulo': 'Lo abierto gana por precio', 'parrafos': ['Párrafo uno.', 'Párrafo dos.']},
    'como_te_afecta': [{'frente': 'Trabajo', 'texto': 'Tus costos de API pueden bajar.'}],
    'numeros': [{'cifra': '92%', 'que': 'puntaje del modelo abierto', 'fuente': 'techie', 'link': 'techie:1:1'}],
    'proximos': [{'cuando': 'mar 3/11', 'que': 'vuelve la negociación', 'fuente': 'mundo', 'link': 'mundo:1:web'}],
    'leer_completo': [{'titulo': 'La cumbre, en detalle', 'por_que': 'explica quién frenó', 'fuente': 'mundo', 'link': 'mundo:1:web'}],
}


# Formato viejo (hechos sueltos): un diario.json así tiene que seguir armándose
VIEJO = {k: v for k, v in DIARIO.items() if k != 'temas'}
VIEJO['lo_que_paso'] = [
    {'seccion': 'Internacional', 'titulo': 'La cumbre del clima cierra sin acuerdo', 'texto': 'No hubo metas nuevas.', 'fuente': 'mundo', 'link': 'mundo:1:1'},
    {'seccion': 'AI', 'titulo': 'Un modelo abierto lidera dos pruebas', 'texto': 'Supera a los cerrados.', 'fuente': 'techie', 'link': 'techie:1:1'}]


def correr(script, home, *args):
    r = subprocess.run([sys.executable, str(RAIZ / 'scripts' / script), *args], capture_output=True, text=True,
                       env={**os.environ, 'DIARIO_HOME': str(home)})
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def main():
    try:
        import PIL  # noqa: F401  (kindle.py arma la portada con Pillow)
    except ImportError:
        sys.exit('✗ Falta Pillow: python3 -m pip install --user Pillow (o en un venv) y volvé a correr.')
    guardar = Path(sys.argv[sys.argv.index('--guardar') + 1]) if '--guardar' in sys.argv else None
    fallas = []
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        (home / 'state' / 'destilado').mkdir(parents=True)
        (home / 'state' / 'completo').mkdir(parents=True)
        (home / 'config.json').write_text(json.dumps({'nombre': 'Ana', 'secciones': [
            {'nombre': 'Internacional', 'emoji': '🌍'}, {'nombre': 'AI', 'emoji': '🤖'}]}))
        (home / 'state' / 'semana.json').write_text(json.dumps(SEMANA))
        (home / 'state' / 'diario.json').write_text(json.dumps(DIARIO))
        for slug, d in DESTILADO.items():
            (home / 'state' / 'destilado' / f'{slug}.json').write_text(json.dumps(d))
        (home / 'state' / 'completo' / 'mundo-1.txt').write_text('La cumbre terminó sin acuerdo.\n\nOtro párrafo.')
        (home / 'state' / 'completo' / 'techie-1.txt').write_text('A new open model tops two benchmarks.')

        code, out, err = correr('armar.py', home, '--fecha', '2026-10-24')
        verif = json.loads(out) if out.startswith('{') else {}
        html = (home / 'ediciones' / '2026-10-24.html')
        if code != 1 or [x['id'] for x in verif.get('ids_inexistentes', [])] != ['techie:9:9']:
            fallas.append(f'armar.py debía cazar el id inventado y salir con 1: code={code} {out} {err[-300:]}')
        if not html.exists() or 'Diario Mundo' not in html.read_text() or 'example.com/mundo/cumbre' not in html.read_text():
            fallas.append('el HTML no trae la fuente o el link real')
        if html.exists() and 'techie:9:9' in html.read_text():
            fallas.append('el id inventado llegó al HTML')
        if html.exists():
            h = html.read_text()
            if h.count('En qué difieren') != 1:
                fallas.append('«En qué difieren» debía salir una sola vez (solo el tema con difieren)')
            if 'RECOMENDADO' not in h or 'OTRAS POSTURAS' not in h:
                fallas.append('el tema con 2 artículos debía traer Recomendado y Otras posturas')
            if 'Dónde coinciden' in h:
                fallas.append('«Dónde coinciden» ya no debería estar en el mail')

        if shutil.which('pandoc'):
            code, out, err = correr('kindle.py', home, '2026-10-24')
            if code != 0:
                fallas.append(f'kindle.py falló: {err[-400:]}')
            else:
                epub = Path(json.loads(out)['epub'])
                with zipfile.ZipFile(epub) as z:
                    if z.namelist()[0] != 'mimetype':
                        fallas.append('el EPUB no arranca con mimetype')
                    if 'linear="no"' not in z.read('EPUB/content.opf').decode():
                        fallas.append('la portada no quedó fuera de la lectura')
                if guardar:
                    guardar.mkdir(parents=True, exist_ok=True)
                    shutil.copy(epub, guardar)
        else:
            print('· pandoc no está: salteo el EPUB')

        # Un diario.json viejo (lo_que_paso) se arma igual, un tema por hecho
        (home / 'state' / 'diario.json').write_text(json.dumps(VIEJO))
        code, out, err = correr('armar.py', home, '--fecha', '2026-10-25')
        viejo = home / 'ediciones' / '2026-10-25.html'
        if code != 0 or not viejo.exists() or 'Un modelo abierto lidera dos pruebas' not in viejo.read_text():
            fallas.append(f'un diario.json viejo con lo_que_paso no se arma: code={code} {out[-200:]} {err[-300:]}')
        elif 'En qué difieren' in viejo.read_text():
            fallas.append('el formato viejo no debería traer «En qué difieren»')
        if shutil.which('pandoc'):
            code, out, err = correr('kindle.py', home, '2026-10-25')
            if code != 0:
                fallas.append(f'kindle.py no arma el formato viejo: {err[-300:]}')
        # --- 1.2.0: lo que sale de usar el diario de verdad ---
        # Un html suelto en ediciones/ (una maqueta) no rompe a kindle.py ni a portada.py: solo cuentan YYYY-MM-DD.html
        (home / 'ediciones' / 'zmaqueta.html').write_text('<html></html>')
        code, out, err = correr('portada.py', home)
        if code != 0:
            fallas.append(f'portada.py se rompe con un html suelto en ediciones/: {err[-200:]}')
        if shutil.which('pandoc'):
            (home / 'state' / 'diario.json').write_text(json.dumps(DIARIO))
            code, out, err = correr('kindle.py', home)
            if code != 0:
                fallas.append(f'kindle.py se rompe con un html suelto en ediciones/: {err[-300:]}')
            else:
                r = json.loads(out)
                if r['titulo'] != 'Newsletter 25 de octubre de 2026':
                    fallas.append(f'el título del libro debía ser la fecha de la edición: {r["titulo"]}')
                if r['problemas_epub']:
                    fallas.append(f'validar_epub encontró problemas: {r["problemas_epub"]}')
        (home / 'ediciones' / 'zmaqueta.html').unlink()

        # El título de un artículo salta al párrafo exacto (ancla + text fragment) y la nota citada va en «fuente ↗»
        con_ancla = json.loads(json.dumps(DIARIO))
        con_ancla['temas'][0]['articulos'][0]['ancla'] = 'terminó sin acuerdo'
        (home / 'state' / 'con_ancla.json').write_text(json.dumps(con_ancla))
        antes = sorted(p.name for p in (home / 'ediciones').iterdir())
        prueba = home / 'prueba'
        code, out, err = correr('armar.py', home, '--fecha', '2026-10-26', '--salida', str(prueba),
                                '--diario', str(home / 'state' / 'con_ancla.json'))
        h = (prueba / '2026-10-26.html').read_text() if (prueba / '2026-10-26.html').exists() else ''
        if 'https://example.com/mundo/1#:~:text=termin%C3%B3%20sin%20acuerdo' not in h:
            fallas.append('el título del artículo no lleva al párrafo (text fragment)')
        if 'fuente ↗' not in h or 'example.com/mundo/cumbre' not in h:
            fallas.append('falta «fuente ↗» con la nota citada')
        if sorted(p.name for p in (home / 'ediciones').iterdir()) != antes:
            fallas.append('--salida pisó ediciones/')
        if not (prueba / 'verificacion.json').exists():
            fallas.append('--salida no dejó verificacion.json en la carpeta de prueba')
        if shutil.which('pandoc'):
            code, out, err = correr('kindle.py', home, '2026-10-24', '--salida', str(prueba),
                                    '--diario', str(home / 'state' / 'con_ancla.json'))
            tipos = json.loads(out)['links_temas'] if code == 0 else {}
            if tipos.get('parrafo', 0) < 1:
                fallas.append(f'el libro no salta al párrafo: code={code} {tipos} {err[-200:]}')

        # Bajo 98 KB: si el mail pasa el techo, se achica solo y lo anota en `recortes`
        semana = json.loads(json.dumps(SEMANA))
        semana['fuentes'][0]['ediciones'][0]['links'].append(
            {'texto': 'Otra nota', 'url': 'https://example.com/mundo/otra', 'id': 'mundo:1:2'})
        (home / 'state' / 'semana.json').write_text(json.dumps(semana))
        grande = json.loads(json.dumps(DESTILADO['mundo']))
        grande['destacados'] = [{'titulo': f'Nota {i}', 'linea': 'palabra ' * 7500, 'link': 'mundo:1:2'} for i in range(2)]
        (home / 'state' / 'destilado' / 'mundo.json').write_text(json.dumps(grande))
        code, out, err = correr('armar.py', home, '--fecha', '2026-10-27', '--salida', str(prueba))
        verif = json.loads(out) if out.startswith('{') else {}
        if verif.get('bytes', 10 ** 9) > 98000 or not verif.get('recortes'):
            fallas.append(f'el mail debía achicarse solo bajo 98 KB: {verif.get("bytes")} {verif.get("recortes")}')
        (home / 'state' / 'semana.json').write_text(json.dumps(SEMANA))
        (home / 'state' / 'destilado' / 'mundo.json').write_text(json.dumps(DESTILADO['mundo']))

        # «Ciencia y avances» es opcional: sin activarla no sale; con --ciencia sale en el mail y en el libro
        cdir = home / 'ciencia'
        (cdir / 'completo').mkdir(parents=True)
        (cdir / 'ciencia_semana.json').write_text(json.dumps({'ciencia': [
            {'n': 1, 'link': 'techie:1:1', 'fuente': 'techie', 'titulo': 'Un hallazgo con evidencia',
             'resumen': 'Un ensayo mide el efecto.', 'por_que': 'Cambia la práctica.', 'url': 'https://example.com/ciencia', 'minutos': 3}]}))
        (cdir / 'completo' / 'ciencia-1.txt').write_text('El ensayo midió el efecto en 400 personas.')
        correr('armar.py', home, '--fecha', '2026-10-28', '--salida', str(prueba))
        if 'Ciencia y avances' in (prueba / '2026-10-28.html').read_text():
            fallas.append('«Ciencia y avances» no debería salir si no la activaste')
        correr('armar.py', home, '--fecha', '2026-10-29', '--salida', str(prueba), '--ciencia', str(cdir / 'ciencia_semana.json'))
        if 'Un hallazgo con evidencia' not in (prueba / '2026-10-29.html').read_text():
            fallas.append('con --ciencia la sección debía salir en el mail')
        if shutil.which('pandoc'):
            code, out, err = correr('kindle.py', home, '2026-10-24', '--salida', str(prueba), '--ciencia', str(cdir / 'ciencia_semana.json'))
            if code != 0 or json.loads(out)['ciencia'] != 1 or json.loads(out)['problemas_epub']:
                fallas.append(f'el libro con ciencia falló: {out[-200:]} {err[-300:]}')

        if guardar and html.exists():
            guardar.mkdir(parents=True, exist_ok=True)
            shutil.copy(html, guardar)

    if fallas:
        print('❌ ' + '\n❌ '.join(fallas))
        sys.exit(1)
    print('✅ el diario se arma: HTML sin ids inventados' + (' + EPUB' if shutil.which('pandoc') else ''))


if __name__ == '__main__':
    main()
