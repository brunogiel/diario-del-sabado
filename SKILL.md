---
name: diario-del-sabado
description: >
  Cada sábado lee todos los newsletters de la semana del usuario (estén en la bandeja o archivados) y
  le manda por mail «El diario del sábado»: un HTML con lo que pasó por sección, una nota de opinión,
  cómo lo afecta, números, qué mirar la semana que viene, qué leer
  completo y los destacados de cada fuente. Opcional: el mismo diario como libro EPUB al Kindle.
  La primera vez corre un kickoff que escanea el Gmail, detecta los newsletters que ya recibe y
  ofrece sumar los sugeridos del autor. Usalo con «armame el diario», «el diario del sábado»,
  «qué dijeron mis newsletters esta semana», «configurá el diario», «cambiá mis newsletters»,
  «guardá este link para el diario».
---

# El diario del sábado

Lee los newsletters de la semana y arma un diario personal. Solo **lee** mails: no marca, no
archiva, no desuscribe.

- `SKILL` = la carpeta de este archivo (código).
- `DIARIO_HOME` = tus datos, por defecto `~/.diario-del-sabado/` (ver `scripts/comun.py`).
  Todas las rutas de `state/`, `ediciones/`, `config.json`, `fuentes.json` y `perfil.md` son relativas a `DIARIO_HOME`.
- **Al arrancar, fijá las dos rutas en cada comando de Bash** (no quedan exportadas entre llamadas):
  `SKILL="<ruta absoluta de esta carpeta>"; DIARIO_HOME="${DIARIO_HOME:-$HOME/.diario-del-sabado}"`.
- `[DET]` = lo hace un script, siempre igual. `[LATENT]` = lo hace el modelo, con criterio.

## Antes de nada: ¿hay kickoff?

Si **no existe** `DIARIO_HOME/config.json`, o el usuario pide «configurá el diario» / «cambiá mis
newsletters» / «volvé a escanear», leer [`kickoff.md`](kickoff.md) y seguirlo. No correr el diario
sin configuración.

Si el usuario pide **«guardá este link para el diario»**: `python3 "$SKILL/scripts/lecturas.py" agregar URL`
y listo. El sábado sale en «Lecturas destacadas».

## Archivos

| Archivo | Para qué |
|---|---|
| `DIARIO_HOME/fuentes.json` | Qué newsletters entran. Sumar una = sumar un objeto. `"activa": false` la apaga sin borrarla |
| `DIARIO_HOME/config.json` | Nombre, mail de destino, Kindle, zona horaria, secciones y áreas del panorama |
| `DIARIO_HOME/perfil.md` | Lo que «Cómo te afecta» necesita saber del lector |
| `DIARIO_HOME/state/lecturas.json` | Cola de links que el usuario guardó a mano en la semana |
| `SKILL/prompts/destilar.md` | El prompt del paso 3 (un Haiku por fuente) |
| `SKILL/scripts/juntar.py` | Paso 2 [DET]: Gmail → `state/semana.json` + `state/fuentes/<slug>.txt` + `state/completo/<slug>-<n>.txt` |
| `SKILL/scripts/armar.py` | Paso 5 [DET]: JSON → `ediciones/YYYY-MM-DD.html` + verificación de links |
| `SKILL/scripts/kindle.py` | Paso 6b [DET]: arma el EPUB desde los datos → `ediciones/kindle/<título>.epub` y chequea su estructura |
| `SKILL/scripts/ciencia.py` | Paso 4b [DET, opcional]: baja las notas de «Ciencia y avances». Apagado por defecto (`config.ciencia.activa`) |
| `SKILL/scripts/mandar.py` | Pasos 6 y 6b [DET]: manda con `gws` y confirma que quedó en SENT |
| `SKILL/scripts/escanear.py` | Kickoff [DET]: detecta los newsletters que ya te llegan |

## Flujo

Corre **sábados** (sugerido 9:30). Cubre del sábado anterior 00:00 a la hora de la corrida.

1. **[DET] Chequear doble envío.** Si la fecha de hoy ya está en `state/enviados.txt`, cortar y loggear `ya_enviado`.

2. **[DET] Juntar.** `python3 "$SKILL/scripts/juntar.py"`. Imprime un JSON con ediciones por fuente.
   - Al final corre solo `lecturas.py juntar`. Una página que no baja sale igual con título y link.
   - Si `ediciones` = 0: algo anda mal con `gws` o con Gmail. No mandar un diario vacío: mandar un mail corto al usuario avisando y cortar.
   - Si `gws` tira `invalid_grant`: el token venció. El usuario corre `gws auth login`. Avisar y cortar.

3. **[LATENT · Haiku] Destilar por fuente.** Borrar `state/destilado/*.json` viejos. Para cada archivo de `state/fuentes/`, lanzar **un subagente Haiku** (`Agent`, `model: haiku`, todos en el mismo mensaje, en paralelo) con este prompt:
   > Leé `{SKILL}/prompts/destilar.md` y seguí sus instrucciones al pie de la letra con SLUG={slug} y BASE="{DIARIO_HOME absoluto}". Solo leés ese archivo de fuente y escribís el JSON de salida; no toques nada más.

   Al volver, validar que cada `state/destilado/<slug>.json` exista y sea JSON válido. Si uno falta, relanzar ese solo una vez. Si vuelve a fallar, seguir sin esa fuente y anotarlo.

4. **[LATENT · este hilo] Redactar.** Leer todos los `state/destilado/*.json`, `perfil.md` y `config.json`. Escribir `state/diario.json` con el esquema del docstring de `scripts/armar.py`:
   - **tapa**: una **mezcla de áreas**, no solo el tema más grande. `titulo` junta 2-3 cosas de áreas distintas, `bajada` nombra 5-6 y `panorama` es una lista de 4 párrafos cortos que empiezan con cada área de `config.panorama` en una palabra («Mundo.», «AI y ciencia.»). Es lo primero que se lee: tiene que dar el panorama completo.
   - **secciones_intro**: `{sección: 2 frases}`. Abre cada sección con qué tienen en común sus hechos y qué pesa más. Una sola noticia = 1 frase corta.
   - **temas** (reemplaza a `lo_que_paso` y a `coinciden`): 12 a 20 **temas agrupados por sección** (campo `seccion`), usando los nombres de `config.secciones` en ese orden. Solo las que tengan material esa semana. Si un tema fuerte no entra, se crea una sección nueva con nombre corto (va al final). Un tema junta **todos los hechos de los destilados que hablan de lo mismo**, de cualquier fuente: primero se cruzan los destilados buscando el mismo hecho en varias fuentes, después se arma el tema. Priorizar `importancia` 3 y lo que aparece en más de una fuente. Cada tema:
     - `titulo`: el tema en una línea. `resumen`: 2 frases con lo que pasó.
     - `difieren` (opcional, solo con 2+ fuentes): va **solo si de verdad cuentan algo distinto** (un dato, una cifra, una postura), nombrando a cada una. Si no difieren, el campo se omite: nunca escribir relleno tipo «no se contradicen», «llegaron en días distintos» ni «miran otra cosa». Sin el campo, la parte no se imprime. Todo dato de `difieren` se verifica contra `state/fuentes/<slug>.txt`.
     - `articulos`: el **primero es el recomendado** (la versión más completa; si llegaron en días distintos, la más nueva); el resto son «otras posturas». Cada uno `{titulo, fuente, link}`, con `titulo` escrito en español diciendo **qué ángulo trae ese artículo** (no el asunto del mail).
     - Un tema de una sola fuente lleva un artículo y sin `difieren`: sale con el título como link, minutos y fuente al lado.
     - Un `diario.json` viejo con `lo_que_paso` se arma igual (un tema por hecho).
     - `ancla` (opcional, por artículo): 3 a 10 palabras copiadas **literal** del texto de esa edición (`state/completo/<slug>-<n>.txt`) donde se habla del tema. El título del artículo lleva a ese párrafo. Sin `ancla` se usa el texto del link citado; un id `:web` sin `ancla` lleva a la edición entera.
   - **opinion**: 250 a 350 palabras sobre el tema más fuerte. Una tesis clara, con disidencia si hace falta. No es un resumen: es un argumento. Tono de columnista.
   - **como_te_afecta**: 3-4 puntos según `perfil.md`. Concreto: qué cambia para el lector en cada frente. Sin consejos de inversión.
   - **numeros**: 4 a 6 cifras **copiadas** del campo `cifras` de los destilados, cada una con `fuente` y `link`.
   - **proximos**: lo que viene en el mundo (nunca la agenda personal), de los `proximos` de los destilados, ordenado por fecha.
   - **leer_completo**: 3 piezas de los `largas`. Preferir ids `:web` (dan los minutos de lectura).
   - **ciencia** (solo si `config.ciencia.activa`): hasta 6 notas con evidencia (paper, ensayo, prueba hecha), la mejor primero, de los links de los destilados y de `config.ciencia.temas` si hay. Cada una `{link, fuente, titulo, resumen, por_que, evidencia}`. Si la sección está apagada, no escribir el campo.
   - **Links**: solo ids que aparezcan en los destilados. Nunca una URL.
   - Idioma de `config.idioma` (default español), frases cortas.
   - **Verificar antes de escribir**: todo hecho que va a la tapa, la opinión o los números se chequea contra `state/fuentes/<slug>.txt`. Haiku a veces deforma hechos (ver Gotchas).

4b. **[DET] Ciencia (solo si `config.ciencia.activa`).** `python3 "$SKILL/scripts/ciencia.py" bajar` baja el texto de las notas de `diario.json["ciencia"]` y deja `state/ciencia_semana.json`. Las que tienen muro salen con resumen y link, sin texto en el libro. Con la sección apagada el script no hace nada.

5. **[DET] Armar y verificar.** `python3 "$SKILL/scripts/armar.py"`. Si el mail pasa los 98 KB, `armar.py` se achica solo (menos destacados en «Por fuente», después «fuente ↗» solo en los artículos que entran) y lo anota en `recortes` de `verificacion.json`. Si sale con código 1, hay ids inexistentes en `state/verificacion.json`: corregirlos en `diario.json` con un id real del destilado y volver a correr. Máximo 2 vueltas; si persisten, el ítem sale sin link (armar.py ya lo hace) y se anota.

6. **[DET] Mandar.**
   ```bash
   python3 "$SKILL/scripts/mandar.py" \
     --to "<config.email>" \
     --subject "El diario del sábado · DD/MM: <titular de tapa, corto>" \
     --body-file "$DIARIO_HOME/ediciones/YYYY-MM-DD.html" \
     --html --enviar
   ```
   Sin `--enviar` queda en borrador (así corre la prueba del kickoff). Si `problemas` no viene vacío, anotarlo.
   **Solo si salió con `--enviar`**: agregar una línea `YYYY-MM-DD` a `state/enviados.txt` (un borrador no cuenta: si no, bloquearía el envío real de ese día).
   Recién con el mail enviado OK: `python3 "$SKILL/scripts/lecturas.py" consumir` (si el mail falló, no correrlo: las lecturas quedan para el sábado siguiente).

6b. **[DET] Kindle (solo si `config.kindle` tiene una dirección).** `python3 "$SKILL/scripts/kindle.py"` arma el EPUB e imprime el título exacto. Orden del libro: portada · índice nativo del lector (el libro abre ahí) · números · tapa · lecturas destacadas (si hay: solo la mención, con salto al texto) · opinión · qué pasó (por sección, con intro; por temas con resumen, en qué difieren, recomendado y otras posturas; cada artículo con título · minutos · fuente en la misma línea) · cómo te afecta · próximos · leer completo (igual: título · minutos · fuente) · tus lecturas (el texto entero de cada lectura destacada, cada una en hoja nueva) · los newsletters completos (cada edición arranca en hoja nueva). Después:
   ```bash
   echo "<título>." > "$DIARIO_HOME/state/kindle-body.txt"
   python3 "$SKILL/scripts/mandar.py" --to "<config.kindle>" --subject "<título>" \
     --body-file "$DIARIO_HOME/state/kindle-body.txt" -a "$DIARIO_HOME/ediciones/kindle/<título>.epub" --enviar
   ```
   Si el Kindle falla, el diario por mail ya salió: anotarlo y seguir.

7. **[DET] Loggear.** Escribir `state/last_run.json` y sumar una línea a `state/runs.jsonl`:
   `{fecha, pasos[{nombre, ok, detalle}], ediciones, fuentes, fuentes_sin_material, links_usados, ids_inexistentes, message_id, timing_s}`.

## Formato

El mail y el libro llevan el mismo contenido, en este orden:

| # | Parte | Mail (HTML) | Libro (EPUB) |
|---|---|---|---|
| 1 | Índice | línea «En este número» | el índice nativo del lector; el libro abre ahí |
| 1b | Lecturas destacadas (si hay) | caja «Lo que guardaste»: título linkeado, resumen, autor · fecha · min | solo la mención (título que salta al texto, resumen, meta). El texto entero va en «Tus lecturas» |
| 2 | Tapa | titular + bajada + 4 párrafos de panorama | igual, va después de los números |
| 3 | Números de la semana | grilla de cifras con fuente y link | igual, va primero |
| 4 | Opinión | 250-350 palabras | igual |
| 5 | Qué pasó | una parte por sección, con intro de 2 frases y temas: título, resumen, «En qué difieren» (solo si 2+ fuentes cuentan algo distinto), Recomendado y Otras posturas. Cada artículo: título (lleva al párrafo del newsletter) · minutos · fuente · «fuente ↗» (la nota citada) | igual, el título salta al párrafo dentro del libro |
| 5b | Ciencia y avances (opcional, apagada por defecto) | hasta 3 notas con evidencia: título linkeado, resumen, por qué importa | resumen con salto al texto entero, que va en «Ciencia: las notas enteras» |
| 6 | Cómo te afecta | 3-4 puntos por frente | igual |
| 7 | Qué mirar en las próximas semanas | fechas del mundo | igual |
| 8 | Para leer completo | 3 piezas, con título · minutos · fuente | igual |
| 8b | Tus lecturas (si hay) | — | el texto entero de cada lectura destacada, cada una en hoja nueva |
| 9 | Por fuente | hasta 2 destacados por fuente que no estén ya en un tema, y versiones web | los newsletters enteros, cada edición en hoja nueva, sin boilerplate |

Reglas: el titular lleva al párrafo del newsletter y la nota citada va aparte como «fuente ↗». El libro va sin emojis en los títulos (`kindle.py --con-emoji` los pone). Título del libro: «Newsletter {día} de {mes} de {año}», con la fecha de la edición.

## Success metrics

- 0 ids inventados en el mail final (`verificacion.json`).
- Cada fuente con ediciones aparece en «Por fuente».
- Cada número tiene fuente y link.
- La opinión toma posición y tiene entre 250 y 350 palabras.
- «Cómo te afecta» nombra un frente real de `perfil.md` en cada punto.
- Todo hecho que contaron 2+ fuentes está en UN tema, con todos sus artículos; `difieren` va solo si cuentan algo distinto de verdad.
- Cada sección con 2+ temas trae `secciones_intro`.
- El EPUB pasa `validar_epub` (`problemas_epub` vacío en lo que imprime `kindle.py`).

## Gotchas

- **Muchos newsletters se archivan solos.** `juntar.py` busca por remitente sin filtro de carpeta. No agregar `in:inbox`.
- **Algunos (NYT) mandan un text/plain de 2 líneas.** `juntar.py` usa el texto del HTML cuando es más largo.
- **El mail no puede pasar los ~100 KB** o Gmail lo corta. `juntar.py` desenvuelve los links de tracking y `armar.py` avisa arriba de 98 KB: si pasa, recortar destacados de «Por fuente» (ya salen sin los que repiten un tema) o sacar otras posturas de los temas de menor peso.
- **Hay newsletters sin link de «ver en el navegador»** (ej: Cenital). Sus ediciones linkean al hilo de Gmail, marcado «(Gmail)».
- **Un medio puede mandar promos desde el mismo remitente.** Se filtran con `excluir_asunto` (regex) en `fuentes.json`.
- **Haiku no cita textual:** el diario parafrasea. Las cifras sí se copian, y el prompt exige que estén en el texto.
- **Haiku deforma hechos, no solo el texto:** puede atribuirle a una persona lo que dijo otra, o meter un dato que la fuente no trae. Por eso el paso 4 verifica contra `state/fuentes/<slug>.txt` todo lo que va a tapa, opinión y números. Los ids de link del destilado también se chequean.
- **Kindle:** el mail que manda tiene que estar aprobado en Amazon. El asunto NO lleva «Convert». Si Amazon rechaza, llega un mail de Amazon a tu Gmail.
- **Pandoc no indexa un título metido dentro de un `<div>`.** Si el `<h3>` de cada edición va envuelto en un `<div class="hoja">`, el índice del Kindle pierde esas ediciones. El salto de hoja (`.hoja`) va en la etiqueta de fuente que precede al título, nunca en un div que lo envuelva.
- **Pandoc descarta `class` en `<p>`.** Los estilos del EPUB van en `<div class>` o en `<strong>`/`<em>`.
- **Pandoc no sabe abrir el libro en el índice.** `kindle.py` reescribe el zip: portada `linear="no"`, nav en la lectura y la guía apunta a `nav.xhtml`. El `mimetype` va primero y sin comprimir.
- **Boilerplate de los mails:** `kindle.py` lo saca con `PIE`, `RUIDO` y `SPONSOR`. Si aparece ruido nuevo de una fuente, se suma ahí.
- **TLDR es todo links.** `tldr_a_html` arma cada ítem como titular + resumen; si no logra parsear 3 ítems, cae al texto limpio común.
- **Las flechas (→) no existen en las fuentes de la portada** (Avenir Next Condensed, Didot): salen como un cuadradito. En `portada.py` separar con `·`. En el mail y en el libro la flecha de «fuente ↗» sí se ve.
- **Un `ancla` que no es literal cae a la edición entera, sin error.** Si el texto no está tal cual en `state/completo/`, el título lleva al principio de la edición. Una palabra suelta puede caer en otro párrafo: usar entre 3 y 10 palabras seguidas. Con `kindle.py --salida DIR` queda `links_temas.json` con el destino de cada salto (`parrafo` o `edicion`).
- **`ediciones/` solo cuenta los `YYYY-MM-DD.html`.** Una maqueta o un `prueba.html` suelto ahí no rompe a `kindle.py` ni a `portada.py`. Para probar sin pisar nada: `armar.py --salida DIR --diario PATH` y `kindle.py --salida DIR`.
- **Un Kindle de tinta no dibuja emoji.** Por eso el libro va sin emojis en los títulos.
