"""Radio Almanach en vivo: el público pide canciones por el chat de TikTok LIVE.

Uso:
  python bot.py @usuario      se conecta al live de @usuario (tiene que estar en vivo)
  python bot.py --simular     sin TikTok: los eventos salen de http://localhost:8765/simulador
  python bot.py --fondo <enlace de YouTube o TikTok>   descarga un video y lo agrega a la lista de fondos
  python bot.py --regalos     baja de TikTok el catálogo de regalos (nombres en español, monedas e imágenes)
  python bot.py @usuario --red   además deja abrir el overlay desde el celular por el Wi-Fi
                                 (para transmitir con «Juegos móviles»; el panel y el simulador siguen solo en este PC)

El overlay (http://localhost:8765/) se carga en OBS como «Fuente de navegador» de 1080x1920.
Pone el video de fondo, reproduce las canciones y muestra la cola, los regalos y los likes.
El panel de administración (http://localhost:8765/admin) maneja el live mientras corre.

Comandos del chat:
  !play canción [- artista]    busca la canción en YouTube Music y la pone en la cola (el artista es opcional)
  !pedir 3 / !pedir nebulosa   pone una canción del catálogo en la cola
  !lista                       muestra el catálogo en pantalla
  (saltar canción: solo con el regalo que tenga el efecto «saltar», por defecto el Vinilo de DJ)
  !fondo / !fondo 2             pasa al siguiente video de fondo, o al número dado (con espera entre cambios)
Regalos: cualquier regalo adelanta tu canción; uno de `diamantes_ya` o más la pone a sonar ya.
Likes: llenan una barra; al llegar a la meta hay fiesta en pantalla.
"""
import asyncio, json, os, random, re, shutil, socket, sys, tempfile, time, unicodedata
from collections import deque
from urllib.parse import quote, quote_plus

from aiohttp import ClientError, ClientSession, ClientTimeout, web, WSMsgType

AQUI = os.path.dirname(os.path.abspath(__file__))
VERSION_OVERLAY = 2  # un overlay más viejo (otra pestaña olvidada) no puede saltar canciones
CFG = json.load(open(os.path.join(AQUI, 'config.json'), encoding='utf-8'))
EXTENSIONES = ('.mp3', '.ogg', '.wav', '.m4a')
CATALOGO_YT = os.path.join(AQUI, 'canciones-youtube.json')
FONDOS = os.path.join(AQUI, 'fondos.json')
REGALOS = os.path.join(AQUI, 'regalos.json')  # catálogo oficial: [{"id", "nombre", "monedas", "imagen"}]
# yt-dlp como módulo del mismo Python: funciona igual en Linux (.venv/bin) y en Windows (.venv\\Scripts)
YTDLP = (sys.executable, '-m', 'yt_dlp')
FFMPEG = shutil.which('ffmpeg') or os.path.join(AQUI, '..', 'herramientas', 'node_modules', 'ffmpeg-static', 'ffmpeg')
if hasattr(sys.stdout, 'reconfigure'):  # en la consola de Windows los emojis del registro rompen el print
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
# lo que el panel de administración puede cambiar y guardar en config.json
AJUSTES = {'cine_cada': int, 'cine_dura': int, 'mostrar_catalogo': bool, 'meta_likes': int, 'diamantes_ya': int,
           'max_por_persona': int, 'votos_saltar': int, 'fondo': str, 'volumen': int,
           'fondo_comando': bool, 'fondo_espera': int, 'fondo_auto_cada': int, 'play_comando': bool,
           'mostrar_letra': bool, 'letra_desfase': float, 'radio_auto': bool, 'cookies_navegador': str}


def guardar_config():
    with open(os.path.join(AQUI, 'config.json'), 'w', encoding='utf-8') as f:
        json.dump(CFG, f, ensure_ascii=False, indent=2)


def id_youtube(enlace):
    m = re.search(r'(?:v=|youtu\.be/|/shorts/|^)([\w-]{11})(?:[&?#]|$)', enlace.strip())
    return m.group(1) if m else None


def normalizar(texto):
    texto = unicodedata.normalize('NFD', texto.lower())
    return ''.join(c for c in texto if unicodedata.category(c) != 'Mn').strip()


def cargar_catalogo():
    if CFG.get('fuente') == 'youtube':
        return cargar_catalogo_youtube()
    carpeta = os.path.join(AQUI, 'canciones')
    archivos = sorted(f for f in os.listdir(carpeta) if f.lower().endswith(EXTENSIONES))
    catalogo = []
    for n, archivo in enumerate(archivos, 1):
        titulo = re.sub(r'^\d+\s*[-_.]*\s*', '', os.path.splitext(archivo)[0]).replace('_', ' ').strip()
        catalogo.append({'n': n, 'titulo': titulo, 'url': '/canciones/' + quote(archivo)})
    return catalogo


def cargar_catalogo_youtube():
    """Lee canciones-youtube.json: [{"titulo": ..., "enlace": enlace de YouTube o YouTube Music}]."""
    lista = json.load(open(CATALOGO_YT, encoding='utf-8'))
    catalogo = []
    for item in lista:
        yt = id_youtube(item['enlace'])
        if not yt:
            print(f'Enlace sin id de video, lo salto: {item["enlace"]}')
            continue
        catalogo.append({'n': len(catalogo) + 1, 'titulo': item['titulo'], 'yt': yt})
    return catalogo


def cargar_fondos():
    """fondos.json: [{"nombre", "archivo": "/fondo/x.mp4" o enlace de YouTube, "origen"}]."""
    if not os.path.exists(FONDOS):
        guardar_fondos([{'nombre': 'Espacio Almanach', 'archivo': '/fondo/fondo.mp4', 'origen': ''}])
    return json.load(open(FONDOS, encoding='utf-8'))


def sumar_fondo(fondos, fondo):
    """Agrega el fondo al final; si ese video ya estaba, lo deja en su lugar y con su nombre (no cambia los números)."""
    previo = next((f for f in fondos if f['archivo'] == fondo['archivo']), None)
    if previo:
        previo['origen'] = fondo['origen']
    else:
        fondos.append(fondo)
    return fondos


FONDOS_QUITADOS = os.path.join(AQUI, 'fondos-quitados.json')  # nombre y origen de los que salieron de la lista


def fondos_guardados(fondos):
    """Videos de fondo/ que no están en la lista (quitados con ✕ o puestos a mano): se pueden devolver desde el panel."""
    en_lista = {f['archivo'] for f in fondos}
    try:
        quitados = json.load(open(FONDOS_QUITADOS, encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        quitados = {}
    conocidos = {'/fondo/fondo.mp4': {'nombre': 'Espacio Almanach', 'origen': ''}, **quitados}
    carpeta = os.path.join(AQUI, 'fondo')
    guardados = []
    for archivo in sorted(os.listdir(carpeta), key=lambda a: -os.path.getmtime(os.path.join(carpeta, a))):
        ruta = f'/fondo/{archivo}'
        if not archivo.lower().endswith(('.mp4', '.webm', '.mov')) or ruta in en_lista:
            continue
        base = os.path.splitext(archivo)[0]
        dato = conocidos.get(ruta) or {'nombre': '', 'origen': f'https://www.youtube.com/watch?v={base}' if re.fullmatch(r'[\w-]{11}', base) else ''}
        guardados.append({'archivo': ruta, 'nombre': dato['nombre'], 'origen': dato['origen']})
    return guardados


async def titulo_youtube(url):
    """Título de un video por oEmbed (sin descargar nada), sin los #hashtags."""
    try:
        async with ClientSession() as sesion:
            async with sesion.get('https://www.youtube.com/oembed', params={'url': url, 'format': 'json'},
                                  timeout=ClientTimeout(total=8)) as r:
                titulo = (await r.json())['title'] if r.status == 200 else ''
    except Exception:
        titulo = ''
    return re.sub(r'#\S+', '', titulo).strip(' |-,')


def guardar_fondos(fondos):
    with open(FONDOS, 'w', encoding='utf-8') as f:
        json.dump(fondos, f, ensure_ascii=False, indent=2)


def enlace_de_video(enlace):
    """YouTube o TikTok (también los cortos vm.tiktok.com / vt.tiktok.com): devuelve la plataforma o None."""
    enlace = (enlace or '').strip()
    if re.search(r'https?://([\w-]+\.)*tiktok\.com/', enlace):
        return 'TikTok'
    return 'YouTube' if id_youtube(enlace) else None


async def descargar_fondo(enlace):
    """Baja solo la imagen del video (YouTube o TikTok), la recorta a vertical 1080x1920 a 30 fps y la deja en fondo/."""
    plataforma = enlace_de_video(enlace)
    if not plataforma:
        raise ValueError('El enlace no es de YouTube ni de TikTok')
    url = f'https://www.youtube.com/watch?v={id_youtube(enlace)}' if plataforma == 'YouTube' else enlace.strip()
    with tempfile.TemporaryDirectory() as tmp:
        async def bajar(*extra):
            p = await asyncio.create_subprocess_exec(
                *YTDLP, '--no-playlist', '--no-warnings', '-f', 'bv*[ext=mp4][height<=1920]/bv*/b',
                '--print', '%(.{id,title,uploader,webpage_url})j', '--no-simulate', *extra,
                '-o', os.path.join(tmp, 'video.%(ext)s'), url,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            salida, error = await p.communicate()
            return p.returncode == 0 and bool(os.listdir(tmp)), salida, error.decode(errors='ignore')
        bien, salida, error = await bajar()
        navegador = CFG.get('cookies_navegador', 'brave')
        # algunos videos de TikTok piden iniciar sesión: solo entonces se usa la sesión del navegador elegido en el panel
        if not bien and plataforma == 'TikTok' and navegador and re.search(r'cookies|log ?in|authentic', error, re.I):
            print(f'  🔑 TikTok pide sesión: reintento con las cookies de {navegador}', flush=True)
            bien, salida, error = await bajar('--cookies-from-browser', navegador)
        if not bien:
            print(f'  ✗ no se pudo bajar {url}: {error.strip()[-300:]}', flush=True)
            if plataforma == 'TikTok' and re.search(r'cookies|log ?in|authentic', error, re.I):
                raise RuntimeError('TikTok pide iniciar sesión para este video. Abre TikTok en el navegador elegido en el panel '
                                   f'({navegador or "ninguno"}), inicia sesión y vuelve a intentarlo. Detalle: ' + error.strip()[-120:])
            raise RuntimeError(f'{plataforma} no dejó descargarlo: ' + error.strip()[-160:])
        info = json.loads(salida.decode(errors='ignore').strip().splitlines()[-1])
        clave = info['id'] if plataforma == 'YouTube' else f'tt-{info["id"]}'
        # las descripciones de TikTok vienen llenas de #hashtags y saltos de línea
        titulo = re.sub(r'\s+', ' ', re.sub(r'#\S+', '', info.get('title') or '')).strip(' |-,')
        if not titulo and info.get('uploader'):
            titulo = f'{plataforma} de @{info["uploader"]}'
        destino = os.path.join(AQUI, 'fondo', f'{clave}.mp4')
        p = await asyncio.create_subprocess_exec(
            FFMPEG, '-y', '-loglevel', 'error', '-i', os.path.join(tmp, os.listdir(tmp)[0]), '-an',
            '-vf', 'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30',
            '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '26', '-preset', 'medium', '-movflags', '+faststart',
            destino, stderr=asyncio.subprocess.PIPE)
        _, error = await p.communicate()
        if p.returncode:
            raise RuntimeError('ffmpeg falló: ' + error.decode(errors='ignore').strip()[-160:])
    return {'nombre': titulo[:70] or clave, 'archivo': f'/fondo/{clave}.mp4',
            'origen': (info.get('webpage_url') or url).split('?')[0] if plataforma == 'TikTok' else url}


def limpiar_titulo(titulo, canal):
    """«The Weeknd - Save Your Tears (Official Music Video)» del canal «The Weeknd» → ('Save Your Tears', 'The Weeknd')."""
    artista = re.sub(r'\s*-\s*Topic$', '', canal or '').strip()
    artista = re.sub(r'\s*(\b(oficial|official|music|tv)\b|vevo)\s*$', '', artista, flags=re.I).strip() or artista
    if artista.isupper():
        artista = artista.title()
    t = re.sub(r'\s*[\(\[][^)\]]*(official|oficial|video|v[ií]deo|audio|lyric|letra|4k|hd|visualizer|remaster)[^)\]]*[\)\]]',
               '', titulo or '', flags=re.I).strip()
    if ' - ' in t:
        antes, despues = (x.strip() for x in t.split(' - ', 1))
        if artista and (normalizar(antes) in normalizar(artista) or normalizar(artista) in normalizar(antes)):
            t = despues
    elif artista and normalizar(t).startswith(normalizar(artista) + ' '):  # «Chichi Peralta   Procura» → «Procura»
        t = t[len(artista):].strip(' -–|')
    return re.sub(r'\s{2,}', ' ', t or titulo).strip(), artista


async def radio_youtube_music(yt, cuantos=25):
    """La radio que arma YouTube Music para una canción (lo que suena después en la app): [{"yt", "titulo", "artista"}]."""
    url = f'https://music.youtube.com/watch?v={yt}&list=RDAMVM{yt}'
    p = await asyncio.create_subprocess_exec(
        *YTDLP, '--no-warnings', '--flat-playlist', '--playlist-items', f'1-{cuantos}', '-J', url,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        salida, _ = await asyncio.wait_for(p.communicate(), 25)
        datos = json.loads(salida or b'{}')
    except (asyncio.TimeoutError, json.JSONDecodeError):
        p.kill() if p.returncode is None else None
        return []
    canciones = []
    for e in datos.get('entries') or []:
        if not e.get('id') or len(e['id']) != 11 or not (60 <= (e.get('duration') or 0) <= 600):
            continue  # fuera mezclas de una hora y cortos
        titulo, artista = limpiar_titulo(e.get('title'), e.get('channel') or e.get('uploader'))
        canciones.append({'yt': e['id'], 'titulo': titulo, 'artista': artista})
    return canciones


def palabras_artista(artista):
    """«Carlos Vives y Shakira» → {'carlos', 'vives', 'shakira'} (sin «y», «feat»…), para comparar artistas."""
    return set(re.findall(r'\w+', normalizar(artista or ''))) - {'y', 'ft', 'feat', 'featuring', 'and', 'x', 'con', 'with'}


def elegir_original(canciones, videos, cancion, artista=''):
    """La versión original de `cancion` y sus respaldos por si YouTube no la deja reproducir: (primera, [yt…]).
    Con artista pedido gana la de ese artista; sin artista, la versión más escuchada del título (la original casi siempre
    tiene millones de reproducciones y los covers unos cientos). Los respaldos son del mismo artista, nunca covers."""
    # sin paréntesis ni puntuación: «Hips Don't Lie (feat. Wyclef Jean)» = «hips dont lie»
    limpio = lambda t: ' '.join(re.sub(r"[^\w\s]", '', normalizar(re.sub(r'\(.*?\)|\[.*?\]', '', t))).split())
    buscado = limpio(cancion)
    def parecido(r):  # 0 mismo título, 1 empieza igual, 2 lo contiene, 3 otra canción
        titulo = limpio(r['titulo'])
        if titulo == buscado:
            return 0
        if titulo.startswith(buscado) or buscado.startswith(titulo):
            return 1
        return 2 if buscado in titulo else 3
    def ordenar(lista):  # sorted es estable: entre iguales respeta el orden de YouTube Music
        return sorted((r for r in lista if parecido(r) < 3), key=lambda r: (parecido(r) > 1, -r.get('reproducciones', 0)))
    candidatas = ordenar(canciones) or ordenar(videos) or canciones or videos
    if not candidatas:
        return None, []
    de = lambda r, palabras: palabras <= palabras_artista(r.get('artista'))
    pedido = palabras_artista(artista)
    if pedido and any(de(r, pedido) for r in candidatas):
        primera = next(r for r in candidatas if de(r, pedido))
    else:  # sin artista, o el artista escrito no aparece (mal escrito): la más escuchada
        primera = candidatas[0]
    # el artista principal: el video oficial de «Carlos Vives y Shakira» puede estar solo a nombre de Carlos Vives
    principal = re.split(r'\s+(?:y|&|feat\.?|ft\.?|x|con)\s+|,\s*', primera.get('artista') or '', flags=re.I)[0]
    suyo = palabras_artista(principal)
    respaldos = []
    for r in candidatas + ordenar(videos):
        if r['yt'] != primera['yt'] and r['yt'] not in respaldos and de(r, suyo):
            respaldos.append(r['yt'])
    return primera, respaldos[:4]


def cifra(texto):
    """«1081 M reproducciones» → 1081000000; «11 mil M» → 11000000000; «2,6 K» → 2600; «213 reproducciones» → 213."""
    m = re.match(r'\s*(\d[\d.,]*)\s*(mil\s+M|K|M|B|mil)?\b', texto or '', re.I)
    if not m:
        return 0
    numero = float(m[1].replace('.', '').replace(',', '.'))
    unidad = re.sub(r'\s+', ' ', (m[2] or '').lower())
    return int(numero * {'k': 1e3, 'mil': 1e3, 'm': 1e6, 'mil m': 1e9, 'b': 1e9}.get(unidad, 1))


FILTRO_CANCIONES = 'EgWKAQIIAWoKEAkQBRAKEAMQBA%3D%3D'  # pestaña «Canciones» de la búsqueda de YouTube Music
FILTRO_VIDEOS = 'EgWKAQIQAWoKEAkQChAFEAMQBA%3D%3D'     # pestaña «Videos»


async def buscar_youtube_music(consulta, cuantos=5, videos=False):
    """Las canciones (o los videos) que da YouTube Music para `consulta`: [{"yt", "titulo", "artista", "reproducciones"}].
    Usa la búsqueda de music.youtube.com, que dice de quién es cada resultado; si falla, la de yt-dlp, que no lo dice."""
    cuerpo = {'context': {'client': {'clientName': 'WEB_REMIX', 'clientVersion': '1.20241127.01.00', 'hl': 'es', 'gl': 'CO'}},
              'query': consulta, 'params': FILTRO_VIDEOS if videos else FILTRO_CANCIONES}
    try:
        async with ClientSession(timeout=ClientTimeout(total=15)) as s:
            async with s.post('https://music.youtube.com/youtubei/v1/search?prettyPrint=false', json=cuerpo,
                              headers={'Origin': 'https://music.youtube.com', 'Referer': 'https://music.youtube.com/'}) as r:
                datos = await r.json(content_type=None)
    except (ClientError, asyncio.TimeoutError, ValueError):
        datos = {}
    def filas(o):
        if isinstance(o, dict):
            if 'musicResponsiveListItemRenderer' in o:
                yield o['musicResponsiveListItemRenderer']
            for v in o.values():
                yield from filas(v)
        elif isinstance(o, list):
            for v in o:
                yield from filas(v)
    resultados = []
    for f in filas(datos):
        yt = (f.get('playlistItemData') or {}).get('videoId')
        columnas = [''.join(run.get('text', '') for run in
                            ((c.get('musicResponsiveListItemFlexColumnRenderer') or {}).get('text') or {}).get('runs', []))
                    for c in f.get('flexColumns', [])]
        if not yt or len(yt) != 11 or len(columnas) < 2:
            continue
        partes = columnas[1].split(' • ')  # canciones: artista • álbum • 3:46 | videos: artista • 881 M de visualizaciones • 3:51
        vistas = columnas[2] if len(columnas) > 2 else (partes[1] if len(partes) > 2 else '')
        resultados.append({'yt': yt, 'titulo': columnas[0], 'artista': partes[0], 'reproducciones': cifra(vistas)})
    return resultados[:cuantos] if resultados else await buscar_con_ytdlp(consulta, cuantos)


async def buscar_con_ytdlp(consulta, cuantos=5):
    """Respaldo de la búsqueda: las primeras canciones de YouTube Music según yt-dlp: [{"yt", "titulo"}]."""
    url = 'https://music.youtube.com/search?q=' + quote_plus(consulta) + '#songs'
    p = await asyncio.create_subprocess_exec(
        *YTDLP, '--no-warnings', '--flat-playlist', '--playlist-items', f'1-{cuantos}', '-J', url,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        salida, _ = await asyncio.wait_for(p.communicate(), 25)
    except asyncio.TimeoutError:
        p.kill()
        return []
    try:
        datos = json.loads(salida or b'{}')
    except json.JSONDecodeError:
        return []
    return [{'yt': e['id'], 'titulo': e.get('title') or consulta}
            for e in datos.get('entries') or [] if e.get('id') and len(e['id']) == 11]


def parsear_lrc(lrc):
    """'[01:02.50] texto' → [[62.5, 'texto'], ...] ordenado (una línea puede traer varias marcas de tiempo)."""
    lineas = []
    for fila in lrc.splitlines():
        marcas = re.findall(r'\[(\d+):(\d+(?:\.\d+)?)\]', fila)
        texto = re.sub(r'\[[^\]]*\]', '', fila).strip()
        lineas += [[round(int(m) * 60 + float(sg), 2), texto] for m, sg in marcas]
    return sorted(lineas)


async def buscar_letras(consulta, titulo):
    """Letras sincronizadas de LRCLIB (lrclib.net, gratis y abierto). Devuelve varias versiones con su duración;
    el overlay elige la que coincide con la duración del video que suena."""
    cancion, artista = (x.strip() for x in consulta.split(' - ', 1)) if ' - ' in consulta else (consulta or titulo, '')
    intentos = []
    if artista:
        intentos.append(({'track_name': cancion, 'artist_name': artista}, False))
    # sin artista, o con el artista mal escrito («caller 13»): por nombre de canción, filtrando por título
    intentos.append(({'track_name': cancion} if artista else {'q': cancion}, True))
    for params, filtrar in intentos:
        candidatos = await consultar_lrclib(params, titulo if filtrar else '')
        if candidatos:
            return candidatos
    return []


async def consultar_lrclib(params, titulo):
    try:
        async with ClientSession(headers={'User-Agent': 'RadioAlmanach/1.0 (bot local de un live)'}) as sesion:
            async with sesion.get('https://lrclib.net/api/search', params=params, timeout=ClientTimeout(total=12)) as r:
                datos = await r.json() if r.status == 200 else []
    except Exception:
        return []
    base = normalizar(re.sub(r'\(.*?\)|\[.*?\]|·.*$', '', titulo)) if titulo else ''
    candidatos = []
    for x in datos:
        if x.get('instrumental') or not x.get('syncedLyrics'):
            continue
        pista = normalizar(re.sub(r'\(.*?\)|\[.*?\]', '', x.get('trackName', '')))
        if base and base not in pista and pista not in base:
            continue
        lineas = parsear_lrc(x['syncedLyrics'])
        if lineas:
            candidatos.append({'duracion': x.get('duration') or 0, 'lineas': lineas})
        if len(candidatos) >= 8:
            break
    return candidatos




def umbrales_regalos():
    """Para regalos sin regla propia: desde cuántas monedas (en total) sube un puesto, pasa primera o suena ya."""
    return {'subir': 5, 'primera': 10, 'ya': 30, **CFG.get('regalo_umbrales', {})}


def cargar_catalogo_regalos():
    try:
        return {r['id']: r for r in json.load(open(REGALOS, encoding='utf-8'))}
    except (OSError, json.JSONDecodeError):
        return {}


class Radio:
    def __init__(self):
        self.catalogo = cargar_catalogo()
        self.cola = []
        self.sonando = None
        self.siguiente_id = 1
        self.votos_saltar = set()
        self.likes = 0
        self.top = {}
        self.ultima_lista = 0
        self.clientes = set()
        self.reproductores = set()
        self.pausado = False
        self.cine_manual = False
        self.actividad = deque(maxlen=60)
        self.fondos = cargar_fondos()
        self.descargando = []
        self.ultimo_fondo = 0
        self.fondo_desde = time.time()  # cuándo se puso el fondo actual (para el cambio automático)
        self.buscando = set()
        self.letras = {}  # id del pedido → versiones de la letra (las últimas 30)
        # radio automática: con la cola vacía sigue lo que recomienda YouTube Music para la última pedida
        self.semilla = CFG.get('radio_semilla')  # {'yt', 'titulo'} de la canción que marca la línea (se recuerda al reiniciar)
        self.recomendadas = []       # radio pendiente de esa semilla
        self.semilla_cargada = None
        self.historial = deque(maxlen=50)  # videos que ya sonaron: no se repiten
        self.radio_lock = asyncio.Lock()
        self.siguiente_lock = asyncio.Lock()
        self.cat_regalos = cargar_catalogo_regalos()
        self.conexion = 'simulador' if '--simular' in sys.argv else 'conectando…'

    # ---- envío al overlay ----
    async def enviar(self, mensaje):
        datos = json.dumps(mensaje, ensure_ascii=False)
        for ws in list(self.clientes):
            try:
                await ws.send_str(datos)
            except ConnectionError:
                self.clientes.discard(ws)

    def estado(self):
        top = sorted(self.top.items(), key=lambda t: -t[1])[:3]
        return {'tipo': 'estado', 'sonando': self.sonando, 'cola': self.cola[:6], 'en_cola': len(self.cola),
                'likes': self.likes, 'meta_likes': CFG['meta_likes'], 'catalogo': self.catalogo,
                'top': [{'nombre': n, 'diamantes': d} for n, d in top], 'conexion': self.conexion,
                'diamantes_ya': CFG['diamantes_ya'], 'votos': len(self.votos_saltar),
                'regalos_reglas': self.reglas_regalos(), 'regalo_umbrales': umbrales_regalos(),
                'votos_saltar': CFG['votos_saltar'], 'fondo': CFG['fondo'],
                'cine_cada': CFG.get('cine_cada', 0), 'cine_dura': CFG.get('cine_dura', 0),
                'mostrar_catalogo': CFG.get('mostrar_catalogo', True), 'volumen': CFG.get('volumen', 100),
                # para el panel de administración
                'cola_completa': self.cola, 'pausado': self.pausado, 'actividad': list(self.actividad),
                'cine_manual': self.cine_manual,
                'fuente': CFG.get('fuente', 'archivos'), 'max_por_persona': CFG['max_por_persona'],
                'fondos': self.fondos_estado(), 'descargando': self.descargando,
                'fondos_guardados': fondos_guardados(self.fondos),
                'fondo_comando': CFG.get('fondo_comando', True), 'fondo_espera': CFG.get('fondo_espera', 60),
                'fondo_auto_cada': CFG.get('fondo_auto_cada', 180), 'fondo_desde': self.fondo_desde,
                'cookies_navegador': CFG.get('cookies_navegador', 'brave'),
                'play_comando': CFG.get('play_comando', True),
                'mostrar_letra': CFG.get('mostrar_letra', True), 'letra_desfase': CFG.get('letra_desfase', 0),
                'letra': self.estado_letra(), 'version': version_paginas(),
                'radio_auto': CFG.get('radio_auto', True), 'semilla': self.semilla['titulo'] if self.semilla else ''}

    def estado_letra(self):
        if not self.sonando or self.sonando.get('consulta') is None:
            return ''
        if self.sonando['id'] not in self.letras:
            return 'buscando'
        return 'encontrada' if self.letras[self.sonando['id']] else 'sin letra'

    def fondos_estado(self):
        """n: posición en la lista completa (la usa el panel); publico: número para !fondo (solo visibles)."""
        visibles = [f['archivo'] for f in self.visibles()]
        return [{'n': i + 1, **f, 'oculto': bool(f.get('oculto')),
                 'publico': visibles.index(f['archivo']) + 1 if f['archivo'] in visibles else None}
                for i, f in enumerate(self.fondos)]

    def registrar(self, texto):
        self.actividad.appendleft({'hora': time.strftime('%H:%M:%S'), 'texto': texto})

    async def alerta(self, clase, texto, sub=''):
        await self.enviar({'tipo': 'alerta', 'clase': clase, 'texto': texto, 'sub': sub})

    # ---- cola ----
    def nuevo_pedido(self, cancion, pidio):
        pedido = {'id': self.siguiente_id, 'n': cancion['n'], 'titulo': cancion['titulo'],
                  'url': cancion.get('url'), 'yt': cancion.get('yt'), 'pidio': pidio, 'prioridad': False}
        self.siguiente_id += 1
        return pedido

    async def reproducir(self, pedido):
        self.sonando = pedido
        self.votos_saltar = set()
        self.pausado = False
        print(f'▶ {pedido["titulo"]} ({pedido["pidio"] or ("radio" if pedido.get("recomendada_de") else "relleno")})', flush=True)
        await self.enviar({'tipo': 'reproducir', **pedido})
        await self.enviar(self.estado())
        if pedido.get('consulta') is not None:
            asyncio.create_task(self.cargar_letra(pedido))
        if pedido.get('yt'):
            self.historial.append(pedido['yt'])
            if pedido['pidio']:  # una canción pedida marca la nueva línea de la radio
                self.semilla = {'yt': pedido['yt'], 'titulo': pedido['titulo']}
                CFG['radio_semilla'] = self.semilla
                guardar_config()
                if CFG.get('radio_auto', True):
                    asyncio.create_task(self.preparar_radio())  # se deja lista antes de que se vacíe la cola

    async def cargar_letra(self, pedido):
        if pedido['id'] not in self.letras:
            self.letras[pedido['id']] = await buscar_letras(pedido['consulta'], pedido['titulo'])
            while len(self.letras) > 30:
                self.letras.pop(next(iter(self.letras)))
            print(f'  ♫ letra de {pedido["titulo"]}: {len(self.letras[pedido["id"]])} versiones', flush=True)
        if self.sonando and self.sonando['id'] == pedido['id']:
            await self.enviar({'tipo': 'letra', 'id': pedido['id'], 'candidatos': self.letras[pedido['id']]})
            await self.enviar(self.estado())

    async def preparar_radio(self):
        async with self.radio_lock:
            if not self.semilla or self.semilla_cargada == self.semilla['yt']:
                return
            yt = self.semilla['yt']
            lista = await radio_youtube_music(yt)
            self.recomendadas = [c for c in lista if c['yt'] != yt]
            self.semilla_cargada = yt
            print(f'  📻 radio de {self.semilla["titulo"]}: {len(self.recomendadas)} recomendaciones', flush=True)

    async def recomendada(self):
        """La siguiente de la radio que no haya sonado ni esté en la cola. Si se acaba, sigue la línea desde la última."""
        for intento in range(2):
            await self.preparar_radio()
            en_cola = {p.get('yt') for p in self.cola}
            while self.recomendadas:
                c = self.recomendadas.pop(0)
                if c['yt'] not in self.historial and c['yt'] not in en_cola:
                    return c
            if intento == 0 and self.sonando and self.sonando.get('yt') and self.sonando['yt'] != self.semilla['yt']:
                self.semilla = {'yt': self.sonando['yt'], 'titulo': self.semilla['titulo']}  # misma línea, otra semilla
        return None

    def id_sonando(self):
        return self.sonando['id'] if self.sonando else None

    async def siguiente(self, desde):
        """Pasa a la siguiente canción, de a un cambio por vez y solo si sigue sonando `desde` (el id que se quería
        dejar atrás; None = no sonaba nada). Así varios avisos a la vez (pestañas que se reconectan, dos overlays
        que avisan el mismo final) no saltan varias canciones mientras la radio consulta a YouTube."""
        async with self.siguiente_lock:
            if self.id_sonando() != desde:
                return
            await self._siguiente()

    async def _siguiente(self):
        if self.cola:
            await self.reproducir(self.cola.pop(0))
            return
        c = await self.recomendada() if CFG.get('radio_auto', True) and self.semilla else None
        if c:
            pedido = {'id': self.siguiente_id, 'n': '📻', 'titulo': f'{c["titulo"]} · {c["artista"]}'[:80] if c['artista'] else c['titulo'],
                      'url': None, 'yt': c['yt'], 'pidio': None, 'prioridad': False, 'alternativas': [],
                      'consulta': f'{c["titulo"]} - {c["artista"]}' if c['artista'] else c['titulo'],
                      'recomendada_de': self.semilla['titulo']}
            self.siguiente_id += 1
            self.registrar(f'📻 Radio: «{pedido["titulo"]}» (al estilo de «{self.semilla["titulo"]}»)')
            await self.reproducir(pedido)
        elif self.catalogo:
            opciones = [c for c in self.catalogo if not self.sonando or c['n'] != self.sonando['n']] or self.catalogo
            await self.reproducir(self.nuevo_pedido(random.choice(opciones), None))

    def buscar(self, consulta):
        if consulta.isdigit():
            return next((c for c in self.catalogo if c['n'] == int(consulta)), None)
        consulta = normalizar(consulta)
        return next((c for c in self.catalogo if consulta and consulta in normalizar(c['titulo'])), None)

    # ---- eventos del live ----
    async def comentario(self, nombre, texto):
        m = re.match(r'^\s*!?\s*(play|pedir|lista|saltar|fondo)\b\s*(.*)$', texto, re.I)
        if not m:
            return
        comando, resto = m.group(1).lower(), m.group(2).strip()
        if comando == 'play' and CFG.get('play_comando', True):
            await self.play(nombre, resto)
        elif comando == 'pedir':
            await self.pedir(nombre, resto)
        elif comando == 'lista' and time.time() - self.ultima_lista > 15:
            self.ultima_lista = time.time()
            await self.enviar({'tipo': 'mostrar_lista'})
        elif comando == 'saltar':
            regalo = next((r for r in self.reglas_regalos() if r['accion'] == 'saltar'), None)
            if regalo:
                await self.alerta('aviso', f'{nombre}: para saltar la canción envía {regalo["nombre"]} 🎁',
                                  f'{regalo["monedas"]} monedas')
        elif comando == 'fondo' and CFG.get('fondo_comando', True):
            await self.fondo_del_publico(nombre, resto)

    def visibles(self):
        """Los fondos que el público puede poner con !fondo (los ocultos solo se ponen desde el panel)."""
        return [f for f in self.fondos if not f.get('oculto')]

    def buscar_fondo(self, consulta, lista=None):
        lista = self.fondos if lista is None else lista
        if consulta.isdigit():
            n = int(consulta)
            return lista[n - 1] if 1 <= n <= len(lista) else None
        consulta = normalizar(consulta)
        return next((f for f in lista if consulta and consulta in normalizar(f['nombre'])), None)

    def siguiente_fondo(self):
        i = next((i for i, f in enumerate(self.fondos) if f['archivo'] == CFG['fondo']), -1)
        return next((f for f in self.fondos[i + 1:] + self.fondos[:i + 1] if not f.get('oculto')), None)

    async def fondo_automatico(self):
        """Si nadie cambia el fondo en `fondo_auto_cada` segundos, pasa solo al siguiente visible (0 lo apaga)."""
        while True:
            await asyncio.sleep(5)
            cada = CFG.get('fondo_auto_cada', 180)
            if cada <= 0 or len(self.visibles()) < 2 or time.time() - self.fondo_desde < cada:
                continue
            fondo = self.siguiente_fondo()
            if fondo and fondo['archivo'] != CFG['fondo']:
                print(f'  🖼 fondo automático: {fondo["nombre"]}', flush=True)
                await self.poner_fondo(fondo)

    async def poner_fondo(self, fondo):
        self.fondo_desde = time.time()
        CFG['fondo'] = fondo['archivo']
        guardar_config()
        await self.enviar(self.estado())

    async def fondo_del_publico(self, nombre, consulta):
        espera = CFG.get('fondo_espera', 60) - (time.time() - self.ultimo_fondo)
        if espera > 0:
            await self.alerta('aviso', f'{nombre}: el fondo se puede cambiar en {int(espera) + 1} s')
            return
        visibles = self.visibles()
        if not visibles:
            return
        if consulta:  # el número es el de la lista de visibles, el que se ve en el panel
            fondo = self.buscar_fondo(consulta, visibles)
        else:  # !fondo solo: el siguiente visible (después del último vuelve al primero)
            fondo = self.siguiente_fondo()
        if not fondo:
            await self.alerta('aviso', f'{nombre}: no hay fondo «{consulta}»', f'Elige del 1 al {len(visibles)}')
            return
        self.ultimo_fondo = time.time()
        self.registrar(f'🎬 {nombre} cambió el fondo a «{fondo["nombre"]}»')
        await self.alerta('aviso', f'🎬 {nombre} cambió el video de fondo')
        await self.poner_fondo(fondo)

    async def pedir(self, nombre, consulta):
        cancion = self.buscar(consulta)
        if not cancion:
            await self.alerta('aviso', f'{nombre}: no encontré «{consulta}»', 'Escribe !lista para ver el catálogo')
            return
        if any(p['n'] == cancion['n'] for p in self.cola) or (self.sonando and self.sonando['n'] == cancion['n']):
            await self.alerta('aviso', f'«{cancion["titulo"]}» ya está en la cola', 'Pide otra con !pedir')
            return
        if sum(p['pidio'] == nombre for p in self.cola) >= CFG['max_por_persona']:
            await self.alerta('aviso', f'{nombre}: ya tienes {CFG["max_por_persona"]} en la cola',
                              'Un regalo adelanta tu canción')
            return
        self.cola.append(self.nuevo_pedido(cancion, nombre))
        self.registrar(f'🎵 {nombre} pidió «{cancion["titulo"]}»')
        await self.alerta('pedido', f'{nombre} pidió', f'{cancion["n"]}. {cancion["titulo"]}')
        if not self.sonando or self.sonando['pidio'] is None:
            await self.siguiente(self.id_sonando())  # un pedido reemplaza de una a la canción de relleno
        else:
            await self.enviar(self.estado())

    async def play(self, nombre, consulta):
        """!play canción - artista: busca en YouTube Music y encola la versión original (otras del mismo artista quedan de respaldo)."""
        if not consulta:
            await self.alerta('aviso', f'{nombre}: escribe !play y el nombre de la canción')
            return
        if sum(p['pidio'] == nombre for p in self.cola) >= CFG['max_por_persona']:
            await self.alerta('aviso', f'{nombre}: ya tienes {CFG["max_por_persona"]} en la cola',
                              'Un regalo adelanta tu canción')
            return
        if nombre in self.buscando:
            return  # una búsqueda a la vez por persona
        self.buscando.add(nombre)
        try:
            canciones, videos = await asyncio.gather(buscar_youtube_music(consulta, 20),
                                                     buscar_youtube_music(consulta, 20, videos=True))
        finally:
            self.buscando.discard(nombre)
        cancion, _, artista = consulta.partition(' - ')
        primero, respaldos = elegir_original(canciones, videos, cancion, artista)
        if not primero:
            await self.alerta('aviso', f'{nombre}: no encontré «{consulta[:40]}»', 'Prueba agregando el artista: !play canción - artista')
            return
        if any(p.get('yt') == primero['yt'] for p in self.cola) or (self.sonando and self.sonando.get('yt') == primero['yt']):
            await self.alerta('aviso', f'«{primero["titulo"]}» ya está en la cola', 'Pide otra con !play')
            return
        await self.encolar_youtube(primero, nombre, consulta, respaldos)

    async def encolar_youtube(self, resultado, nombre, consulta='', alternativas=()):
        # el artista real de YouTube Music, si lo hay; si no, el que escribió el público
        artista = resultado.get('artista') or (consulta.split(' - ', 1)[1].strip() if ' - ' in consulta else '')
        titulo = resultado['titulo']
        if resultado.get('artista'):
            consulta = f'{titulo} - {artista}'  # la letra se busca mejor con el nombre real
        if artista and normalizar(artista) not in normalizar(titulo):
            titulo += f' · {artista}'
        pedido = {'id': self.siguiente_id, 'n': '♪', 'titulo': titulo[:80], 'url': None, 'yt': resultado['yt'],
                  'pidio': nombre, 'prioridad': False, 'alternativas': list(alternativas),
                  'consulta': consulta or resultado['titulo']}  # consulta: con qué se busca la letra
        self.siguiente_id += 1
        self.cola.append(pedido)
        self.registrar(f'🎵 {nombre} pidió «{pedido["titulo"]}» (YouTube Music)')
        await self.alerta('pedido', f'{nombre} pidió', pedido['titulo'])
        if not self.sonando or self.sonando['pidio'] is None:
            await self.siguiente(self.id_sonando())
        else:
            await self.enviar(self.estado())

    async def fallo_video(self, codigo):
        """El overlay no pudo reproducir lo que sonaba: se prueba otra versión o se pasa a la siguiente."""
        if self.sonando.get('alternativas'):
            self.sonando['yt'] = self.sonando['alternativas'].pop(0)
            print(f'  ↻ error {codigo}, pruebo otra versión de {self.sonando["titulo"]}', flush=True)
            await self.reproducir(self.sonando)
            return
        if self.sonando.get('recomendada_de'):  # de la radio: se pasa a la siguiente sin avisar en pantalla
            print(f'  ↷ error {codigo} en la radio, salto {self.sonando["titulo"]}', flush=True)
            await self.siguiente(self.id_sonando())
            return
        self.registrar(f'⚠️ No se pudo reproducir «{self.sonando["titulo"]}» (error {codigo})')
        await self.alerta('aviso', f'No se pudo reproducir «{self.sonando["titulo"]}»', 'YouTube no lo deja fuera de su sitio')
        await self.siguiente(self.id_sonando())

    def reglas_regalos(self):
        """Las reglas de config.json (`regalos`: {id: {accion, animacion}}) con nombre, monedas e imagen del catálogo."""
        reglas = []
        for id_, regla in (CFG.get('regalos') or {}).items():
            info = self.cat_regalos.get(int(id_), {})
            reglas.append({'id': int(id_), 'nombre': info.get('nombre', f'Regalo {id_}'), 'monedas': info.get('monedas', 0),
                           'imagen': info.get('imagen', ''), 'accion': regla.get('accion', 'nada'),
                           'animacion': regla.get('animacion', '')})
        return sorted(reglas, key=lambda r: (r['monedas'], r['nombre']))

    def buscar_regalo(self, gift_id, nombre_regalo):
        if gift_id and int(gift_id) in self.cat_regalos:
            return self.cat_regalos[int(gift_id)]
        buscado = normalizar(nombre_regalo or '')
        return next((r for r in self.cat_regalos.values() if normalizar(r['nombre']) == buscado), None)

    def accion_de(self, gift_id, total):
        regla = (CFG.get('regalos') or {}).get(str(gift_id))
        if regla:
            return regla.get('accion', 'nada'), regla.get('animacion', '')
        u = umbrales_regalos()  # sin regla propia: según lo que valga en total
        accion = 'ya' if total >= u['ya'] else 'primera' if total >= u['primera'] else 'subir' if total >= u['subir'] else 'nada'
        return accion, ''

    async def aplicar_accion(self, pedido, accion, cantidad):
        """Mueve la canción según el regalo y devuelve el texto para la pantalla."""
        if accion == 'ya':
            self.cola.remove(pedido)
            await self.reproducir(pedido)
            return f'¡«{pedido["titulo"]}» suena YA!'
        i = self.cola.index(pedido)
        if accion == 'primera':
            self.cola.insert(0, self.cola.pop(i))
            pedido['prioridad'] = True
            return f'«{pedido["titulo"]}» pasa a ser la primera de la cola'
        if accion == 'subir':
            if i == 0:
                return f'«{pedido["titulo"]}» ya es la primera de la cola'
            nuevo = max(0, i - cantidad)
            self.cola.insert(nuevo, self.cola.pop(i))
            puestos = i - nuevo
            return f'«{pedido["titulo"]}» sube {puestos} puesto{"s" if puestos > 1 else ""}'
        return ''

    async def regalo(self, nombre, regalo, diamantes, cantidad, gift_id=None, imagen=''):
        info = self.buscar_regalo(gift_id, regalo) or {}
        gift_id = info.get('id', gift_id)
        regalo = info.get('nombre', regalo)
        diamantes = info.get('monedas', diamantes) if not diamantes else diamantes
        imagen = info.get('imagen') or imagen
        total = diamantes * cantidad
        self.top[nombre] = self.top.get(nombre, 0) + total
        self.registrar(f'🎁 {nombre} envió {cantidad}× {regalo} ({total} 💎)')
        accion, animacion = self.accion_de(gift_id, total)
        texto = f'{nombre} envió {cantidad}× {regalo}' if cantidad > 1 else f'{nombre} envió {regalo}'
        suya = next((p for p in self.cola if p['pidio'] == nombre), None)
        saltar = None
        if accion == 'nada':
            sub = '¡Gracias por el regalo!'
        elif accion == 'saltar':
            saltar = self.id_sonando()
            sub = f'⏭ Salta «{self.sonando["titulo"]}»' if self.sonando else '¡Gracias por el regalo!'
            if self.sonando:
                self.registrar(f'⏭ {nombre} saltó «{self.sonando["titulo"]}» con {regalo}')
        elif suya:
            sub = await self.aplicar_accion(suya, accion, cantidad)
        else:  # el regalo solo mueve una canción que ya está pedida: primero !play, después el regalo
            sub = '¡Gracias! Para que tu regalo mueva tu canción, primero pídela con !play y luego envíalo'
        await self.enviar({'tipo': 'alerta', 'clase': 'regalo', 'texto': texto, 'sub': sub, 'imagen': imagen,
                           'animacion': animacion, 'nombre': nombre, 'regalo': regalo, 'cantidad': cantidad})
        if saltar is not None:
            await self.siguiente(saltar)
        else:
            await self.enviar(self.estado())

    async def like(self, nombre, cantidad):
        self.likes += cantidad
        if self.likes >= CFG['meta_likes']:
            self.likes = 0
            self.registrar('❤️ Meta de likes cumplida')
            await self.alerta('fiesta', '¡META DE LIKES!', f'Gracias, {nombre} dio el último empujón')
        await self.enviar(self.estado())

    async def seguir(self, nombre):
        self.registrar(f'💖 {nombre} empezó a seguir')
        await self.alerta('seguir', f'¡{nombre} ahora sigue a Almanach!')

    async def entrar(self, nombre):
        await self.enviar({'tipo': 'entro', 'nombre': nombre})

    async def agregar_fondo(self, enlace):
        self.descargando.append(enlace)
        await self.enviar(self.estado())
        try:
            fondo = await descargar_fondo(enlace)
            guardar_fondos(sumar_fondo(self.fondos, fondo))
            self.registrar(f'🛠 Agregaste el fondo «{fondo["nombre"]}»')
        except Exception as error:
            self.registrar(f'⚠️ No se pudo agregar el fondo {enlace[:60]}')
            await self.enviar({'tipo': 'admin_error', 'texto': str(error)})
        finally:
            self.descargando.remove(enlace)
        await self.enviar(self.estado())

    # ---- panel de administración ----
    async def admin(self, d, ws=None):
        accion = d.get('accion')
        if accion == 'buscar':
            resultados = await buscar_youtube_music(d.get('consulta', '').strip(), 8) if d.get('consulta', '').strip() else []
            if ws is not None:
                await ws.send_str(json.dumps({'tipo': 'resultados', 'lista': resultados}, ensure_ascii=False))
            return
        if accion == 'poner_yt' and d.get('yt'):
            await self.encolar_youtube({'yt': d['yt'], 'titulo': d.get('titulo') or d['yt']}, 'Anfitrión')
            return
        if accion == 'saltar':
            self.registrar('🛠 Saltaste la canción')
            await self.siguiente(self.id_sonando())
        elif accion == 'pausa':
            self.pausado = bool(d.get('valor'))
            self.registrar('🛠 Pausaste la música' if self.pausado else '🛠 Reanudaste la música')
            await self.enviar({'tipo': 'pausa', 'valor': self.pausado})
        elif accion == 'quitar':
            self.cola = [p for p in self.cola if p['id'] != d.get('id')]
        elif accion == 'subir':
            pedido = next((p for p in self.cola if p['id'] == d.get('id')), None)
            if pedido:
                self.cola.remove(pedido)
                pedido['prioridad'] = True
                self.cola.insert(0, pedido)
        elif accion == 'poner':
            cancion = self.buscar(str(d.get('n', '')))
            if cancion:
                self.cola.append(self.nuevo_pedido(cancion, 'Anfitrión'))
                self.registrar(f'🛠 Pusiste «{cancion["titulo"]}» en la cola')
                if not self.sonando or self.sonando['pidio'] is None:
                    await self.siguiente(self.id_sonando())
                    return
        elif accion == 'vaciar':
            self.cola = []
            self.registrar('🛠 Vaciaste la cola')
        elif accion == 'anuncio' and d.get('texto', '').strip():
            self.registrar(f'📣 Anuncio: {d["texto"].strip()}')
            await self.alerta('aviso', d['texto'].strip()[:120], d.get('sub', '').strip()[:120])
        elif accion == 'cine':
            segundos = max(0, int(d.get('segundos') or 0))  # 0: ocultos hasta que se pida mostrar
            self.cine_manual = segundos == 0
            self.registrar(f'🎬 Ocultaste los paneles {f"{segundos} s" if segundos else "hasta nuevo aviso"}')
            await self.enviar({'tipo': 'cine', 'segundos': segundos})
        elif accion == 'cine_fin':
            self.cine_manual = False
            await self.enviar({'tipo': 'cine_fin'})
        elif accion == 'reiniciar_likes':
            self.likes = 0
        elif accion == 'reiniciar_top':
            self.top = {}
        elif accion == 'ajustes':
            for clave, valor in (d.get('valores') or {}).items():
                if clave in AJUSTES:
                    CFG[clave] = AJUSTES[clave](valor)
            guardar_config()
            self.registrar('🛠 Guardaste los ajustes')
        elif accion == 'usar_fondo':
            fondo = self.buscar_fondo(str(d.get('n', '')))
            if fondo:
                self.registrar(f'🛠 Pusiste el fondo «{fondo["nombre"]}»')
                await self.poner_fondo(fondo)
                return
        elif accion == 'ver_fondo':
            fondo = self.buscar_fondo(str(d.get('n', '')))
            if fondo:
                fondo['oculto'] = not d.get('visible', True)
                if not fondo['oculto']:
                    fondo.pop('oculto')
                guardar_fondos(self.fondos)
                self.registrar(f'🛠 {"Ocultaste" if fondo.get("oculto") else "Mostraste"} el fondo «{fondo["nombre"]}»')
        elif accion == 'regla_regalo' and d.get('id'):
            reglas = CFG.setdefault('regalos', {})
            if d.get('quitar'):
                reglas.pop(str(d['id']), None)
            else:
                reglas[str(d['id'])] = {'accion': d.get('efecto', 'nada'),  # «efecto»: «accion» ya es el nombre de la orden
                                          **({'animacion': d['animacion']} if d.get('animacion') else {})}
            guardar_config()
        elif accion == 'umbrales':
            CFG['regalo_umbrales'] = {k: max(1, int(d.get(k) or 1)) for k in ('subir', 'primera', 'ya')}
            guardar_config()
        elif accion == 'quitar_fondo':
            fondo = self.buscar_fondo(str(d.get('n', '')))
            if fondo and fondo['archivo'] != CFG['fondo']:
                self.fondos.remove(fondo)
                guardar_fondos(self.fondos)
                try:
                    quitados = json.load(open(FONDOS_QUITADOS, encoding='utf-8'))
                except (OSError, json.JSONDecodeError):
                    quitados = {}
                quitados[fondo['archivo']] = {'nombre': fondo['nombre'], 'origen': fondo.get('origen', '')}
                with open(FONDOS_QUITADOS, 'w', encoding='utf-8') as f:
                    json.dump(quitados, f, ensure_ascii=False, indent=2)
                self.registrar(f'🛠 Quitaste de la lista el fondo «{fondo["nombre"]}» (queda en Guardados)')
            elif fondo:
                await self.enviar({'tipo': 'admin_error', 'texto': 'Ese fondo está en uso; pon otro antes de quitarlo'})
        elif accion == 'restaurar_fondo':
            guardado = next((g for g in fondos_guardados(self.fondos) if g['archivo'] == d.get('archivo')), None)
            if guardado:
                nombre = guardado['nombre'] or (await titulo_youtube(guardado['origen']) if guardado['origen'] else '')
                guardado['nombre'] = (nombre or os.path.basename(guardado['archivo']))[:70]
                self.fondos.append(guardado)
                guardar_fondos(self.fondos)
                self.registrar(f'🛠 Volviste a la lista el fondo «{guardado["nombre"]}»')
        elif accion == 'agregar_fondo':
            enlace = d.get('enlace', '').strip()
            if not enlace_de_video(enlace):
                await self.enviar({'tipo': 'admin_error', 'texto': 'Pega un enlace de YouTube o de TikTok'})
                return
            asyncio.create_task(self.agregar_fondo(enlace))
        elif accion in ('agregar_cancion', 'quitar_cancion') and CFG.get('fuente') == 'youtube':
            lista = json.load(open(CATALOGO_YT, encoding='utf-8'))
            if accion == 'agregar_cancion':
                if not id_youtube(d.get('enlace', '')) or not d.get('titulo', '').strip():
                    await self.enviar({'tipo': 'admin_error', 'texto': 'Falta el título o el enlace no es de YouTube'})
                    return
                lista.append({'titulo': d['titulo'].strip(), 'enlace': d['enlace'].strip()})
                self.registrar(f'🛠 Agregaste «{d["titulo"].strip()}» al catálogo')
            else:
                lista = [i for i in lista if id_youtube(i['enlace']) != d.get('yt')]
            with open(CATALOGO_YT, 'w', encoding='utf-8') as f:
                json.dump(lista, f, ensure_ascii=False, indent=2)
            self.catalogo = cargar_catalogo()
        await self.enviar(self.estado())


radio = Radio()


# ---- servidor del overlay ----
async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    radio.clientes.add(ws)
    await ws.send_str(json.dumps(radio.estado(), ensure_ascii=False))
    if radio.sonando:
        await ws.send_str(json.dumps({'tipo': 'reproducir', **radio.sonando}, ensure_ascii=False))
        if radio.pausado:
            await ws.send_str(json.dumps({'tipo': 'pausa', 'valor': True}))
        if radio.letras.get(radio.sonando['id']):
            await ws.send_str(json.dumps({'tipo': 'letra', 'id': radio.sonando['id'],
                                          'candidatos': radio.letras[radio.sonando['id']]}, ensure_ascii=False))
    else:
        await radio.siguiente(None)
    async for msg in ws:
        if msg.type != WSMsgType.TEXT:
            continue
        datos = json.loads(msg.data)
        if datos.get('tipo') == 'hola' and datos.get('version') == VERSION_OVERLAY:
            radio.reproductores.add(ws)
        elif (datos.get('tipo') == 'termino' and ws in radio.reproductores
              and radio.sonando and datos.get('id') == radio.sonando['id']):
            if datos.get('error'):
                if datos.get('yt') == radio.sonando.get('yt'):  # con varios overlays, el mismo fallo se cuenta una vez
                    await radio.fallo_video(datos['error'])
                continue
            print(f'■ terminó {radio.sonando["titulo"]}', flush=True)
            await radio.siguiente(datos['id'])
        elif not es_local(request):  # con --red, desde el Wi-Fi solo se reproduce: nada de panel ni simulador
            continue
        elif datos.get('tipo') == 'simular':
            await simular(datos)
        elif datos.get('tipo') == 'admin':
            await radio.admin(datos, ws)
    radio.clientes.discard(ws)
    radio.reproductores.discard(ws)
    return ws


async def simular(d):
    nombre = d.get('nombre') or 'invitado'
    evento = d.get('evento')
    if evento == 'comentario':
        await radio.comentario(nombre, d.get('texto', ''))
    elif evento == 'regalo':
        await radio.regalo(nombre, d.get('regalo', ''), int(d.get('diamantes') or 0), int(d.get('cantidad', 1)), d.get('id'))
    elif evento == 'like':
        await radio.like(nombre, int(d.get('cantidad', 1)))
    elif evento == 'seguir':
        await radio.seguir(nombre)
    elif evento == 'entrar':
        await radio.entrar(nombre)


def version_paginas():
    """Cambia cuando se edita algún archivo de overlay/: las páginas abiertas la comparan y se recargan solas."""
    carpeta = os.path.join(AQUI, 'overlay')
    return int(max(os.stat(os.path.join(carpeta, f)).st_mtime for f in os.listdir(carpeta) if f.endswith('.html')))


def pagina(nombre, solo_local=False):
    def responder(request):
        if solo_local and not es_local(request):
            return web.Response(status=403, text='Esta página solo se abre en el PC donde corre el bot.')
        return web.FileResponse(os.path.join(AQUI, 'overlay', nombre), headers={'Cache-Control': 'no-cache'})
    return responder


def es_local(request):
    return request.remote in ('127.0.0.1', '::1')


def ip_wifi():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('10.255.255.255', 1))  # UDP no manda nada: solo elige la interfaz de salida
            return s.getsockname()[0]
        except OSError:
            return None


# ---- conexión a TikTok LIVE ----
async def conectar_tiktok(usuario):
    from TikTokLive import TikTokLiveClient
    from TikTokLive.client.errors import UserOfflineError
    from TikTokLive.client.web.web_settings import WebDefaults
    from TikTokLive.events import (CommentEvent, ConnectEvent, DisconnectEvent, FollowEvent, GiftEvent,
                                   JoinEvent, LikeEvent)

    if CFG.get('clave_firma'):
        WebDefaults.tiktok_sign_api_key = CFG['clave_firma']  # clave gratis de eulerstream.com si te limitan

    def nombre(evento):
        return evento.user.nickname or evento.user.unique_id or 'alguien' if evento.user else 'alguien'

    while True:
        cliente = TikTokLiveClient(unique_id=usuario)

        @cliente.on(ConnectEvent)
        async def _(e):
            radio.conexion = f'conectado a @{e.unique_id}'
            print(radio.conexion)
            await radio.enviar(radio.estado())

        @cliente.on(CommentEvent)
        async def _(e):
            await radio.comentario(nombre(e), e.content)

        @cliente.on(GiftEvent)
        async def _(e):
            if e.streaking or not e.gift:
                return  # las rachas se cuentan una sola vez, cuando terminan
            imagen = (e.gift.image.url_list or [''])[0] if e.gift.image else ''
            await radio.regalo(nombre(e), e.gift.name, e.gift.diamond_count, e.repeat_count or 1, e.gift.id, imagen)

        @cliente.on(LikeEvent)
        async def _(e):
            await radio.like(nombre(e), e.count)

        @cliente.on(FollowEvent)
        async def _(e):
            await radio.seguir(nombre(e))

        @cliente.on(JoinEvent)
        async def _(e):
            await radio.entrar(nombre(e))

        @cliente.on(DisconnectEvent)
        async def _(e):
            radio.conexion = 'desconectado, reintentando…'
            await radio.enviar(radio.estado())

        try:
            await cliente.connect()
        except UserOfflineError:
            radio.conexion = f'@{usuario} no está en vivo, reintento en 30 s'
        except Exception as error:
            radio.conexion = f'error: {type(error).__name__}, reintento en 30 s'
        print(radio.conexion)
        await radio.enviar(radio.estado())
        await asyncio.sleep(30)


async def main():
    app = web.Application()
    app.router.add_get('/', pagina('index.html'))
    app.router.add_get('/simulador', pagina('simulador.html', solo_local=True))
    app.router.add_get('/admin', pagina('admin.html', solo_local=True))
    app.router.add_get('/regalos.json', lambda request: web.FileResponse(REGALOS))
    # app instalable en el celular: el service worker tiene que servirse desde la raíz para cubrir todo el sitio
    app.router.add_get('/manifest.webmanifest', lambda request: web.FileResponse(
        os.path.join(AQUI, 'overlay', 'manifest.webmanifest'), headers={'Content-Type': 'application/manifest+json'}))
    app.router.add_get('/sw.js', lambda request: web.FileResponse(
        os.path.join(AQUI, 'overlay', 'sw.js'), headers={'Content-Type': 'text/javascript', 'Cache-Control': 'no-cache'}))
    app.router.add_get('/ws', ws_handler)
    os.makedirs(os.path.join(AQUI, 'regalos'), exist_ok=True)
    for carpeta in ('overlay', 'canciones', 'fondo', 'regalos'):
        app.router.add_static(f'/{carpeta}/', os.path.join(AQUI, carpeta))
    runner = web.AppRunner(app)
    await runner.setup()
    red = '--red' in sys.argv
    await web.TCPSite(runner, '0.0.0.0' if red else '127.0.0.1', CFG['puerto']).start()
    print(f'Overlay:    http://localhost:{CFG["puerto"]}/')
    if red:
        print(f'Celular:    http://{ip_wifi() or "<IP de este PC>"}:{CFG["puerto"]}/   (mismo Wi-Fi)')
    print(f'Simulador:  http://localhost:{CFG["puerto"]}/simulador')
    print(f'Admin:      http://localhost:{CFG["puerto"]}/admin')
    print(f'Catálogo:   {len(radio.catalogo)} canciones')

    asyncio.create_task(radio.fondo_automatico())
    usuario = next((a.lstrip('@') for a in sys.argv[1:] if not a.startswith('--')), CFG['usuario'].lstrip('@'))
    if '--simular' in sys.argv or not usuario:
        await asyncio.Event().wait()
    else:
        await conectar_tiktok(usuario)


async def actualizar_regalos():
    """Pide a TikTok su lista de regalos en español y guarda cada imagen en regalos/<id>.webp."""
    from TikTokLive.client.web.web_client import TikTokWebClient
    from TikTokLive.client.web.web_settings import WebDefaults
    web = TikTokWebClient()
    try:
        r = await web.get(url=WebDefaults.tiktok_webcast_url + '/gift/list/',
                          extra_params={'app_language': 'es', 'browser_language': 'es-ES', 'webcast_language': 'es'},
                          extra_headers={'Accept-Language': 'es-ES,es;q=0.9'})
        crudos = r.json()['data']['gifts']
    finally:
        await web.close()
    carpeta = os.path.join(AQUI, 'regalos')
    os.makedirs(carpeta, exist_ok=True)
    catalogo, vistos = [], set()
    for g in sorted(crudos, key=lambda g: (g.get('diamond_count') or 0, g['name'])):
        urls = (g.get('image') or {}).get('url_list') or (g.get('icon') or {}).get('url_list') or []
        if g['id'] in vistos or not urls:
            continue
        vistos.add(g['id'])
        catalogo.append({'id': g['id'], 'nombre': g['name'].strip(), 'monedas': g.get('diamond_count') or 0,
                         'imagen': f'/regalos/{g["id"]}.webp', 'remota': urls[0]})
    sem = asyncio.Semaphore(16)
    async def bajar(sesion, r):
        destino = os.path.join(carpeta, f'{r["id"]}.webp')
        if os.path.exists(destino):
            return True
        async with sem:
            try:
                async with sesion.get(r['remota'], timeout=ClientTimeout(total=20)) as resp:
                    if resp.status != 200:
                        return False
                    with open(destino, 'wb') as f:
                        f.write(await resp.read())
                    return True
            except Exception:
                return False
    async with ClientSession() as sesion:
        bien = sum(await asyncio.gather(*(bajar(sesion, r) for r in catalogo)))
    with open(REGALOS, 'w', encoding='utf-8') as f:
        json.dump(catalogo, f, ensure_ascii=False, indent=1)
    print(f'{len(catalogo)} regalos en regalos.json; {bien} imágenes en regalos/')


async def fondo_desde_consola(enlace):
    fondo = await descargar_fondo(enlace)
    fondos = sumar_fondo(cargar_fondos(), fondo)
    guardar_fondos(fondos)
    n = next(i for i, f in enumerate(fondos, 1) if f['archivo'] == fondo['archivo'])
    print(f'Fondo {n}: {fondos[n - 1]["nombre"]} → {fondo["archivo"]}')


if __name__ == '__main__':
    if '--regalos' in sys.argv:
        asyncio.run(actualizar_regalos())
    elif '--fondo' in sys.argv:
        asyncio.run(fondo_desde_consola(sys.argv[sys.argv.index('--fondo') + 1]))
    else:
        asyncio.run(main())
