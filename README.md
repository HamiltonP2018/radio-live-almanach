# Radio Almanach en vivo

> **¿Vas a transmitir desde Windows?** Sigue la [guía para Windows](GUIA-WINDOWS.md): TikTok LIVE Studio solo existe para Windows y Mac.

En este live el público pide canciones por el chat de TikTok. Lo que pasa en pantalla:
- El video de fondo corre en bucle.
- Suena la canción que pidieron y se ve la cola de las que siguen.
- Los regalos adelantan canciones y lanzan confeti.
- Los likes llenan una barra y, al llegar a la meta, hay fiesta en pantalla.

## Archivos

| Ruta | Qué es |
|---|---|
| `bot.py` | El bot. Lee el chat con TikTokLive, maneja la cola y le habla al overlay |
| `config.json` | Ajustes (abajo) |
| `canciones-youtube.json` | El catálogo cuando `fuente` es `youtube`: lista de `{"titulo", "enlace"}`; el orden da el número |
| `canciones/` | El catálogo cuando `fuente` es `archivos`. El orden de los nombres da el número: `01 - Nombre.mp3` → `!pedir 1` |
| `fondos.json` | La lista de fondos que se pueden poner. El orden da el número de `!fondo` |
| `fondo/mia-skate.mp4` | El fondo actual: «MIA - on loop - Skate» del canal The Bucle (youtube.com/watch?v=e4Hf-XtVCq0), sin audio, 1080×1920 a 30 fps. YouTube no deja incrustarlo, por eso se descargó. **Antes de usarlo en un live hace falta el permiso del autor** |
| `fondo/fondo.mp4` | Fondo de respaldo: 20 s de espacio genérico. Se usa si un fondo de YouTube no se deja reproducir |
| `fondo/fondo-espacio.html` | La animación de ese fondo. Se regenera con `node ../../herramientas/render.js fondo-espacio.html fondo.mp4 30` desde `fondo/` |
| `overlay/index.html` | Lo que se ve en el live (1080×1920) |
| `overlay/simulador.html` | Panel de prueba que manda eventos falsos |
| `overlay/admin.html` | Panel de administración (http://localhost:8765/admin) |
| `.venv/` | Python con `TikTokLive` y `aiohttp` instalados |

Las tres canciones de `canciones/` son **tonos de prueba**. El catálogo de YouTube trae 7 pistas de StreamBeats, una música hecha para streamers.

## Música desde YouTube / YouTube Music

Con `"fuente": "youtube"` en `config.json`, el overlay reproduce cada canción con el reproductor oficial de YouTube. Va visible, de 300×300, en el lugar del disco.

- Para agregar canciones, copia el enlace con «Compartir» en YouTube o en YouTube Music y ponlo en `canciones-youtube.json`. Sirven `music.youtube.com/watch?v=…`, `youtube.com/watch?v=…` y `youtu.be/…`.
- El público no puede pegar enlaces, porque TikTok bloquea los links en el chat. Elige por número o por nombre.
- Algunos videos, sobre todo de disqueras (VEVO y similares), no dejan reproducirse fuera de YouTube. El overlay lo avisa y salta a la siguiente.
- El ecualizador no puede leer el audio de YouTube, así que en ese modo las barras se mueven solas.
- Se necesita internet. Con `"fuente": "archivos"` el live funciona sin internet, con los mp3 de `canciones/`.
- La prueba es en tu computador. Antes de transmitirlo, lee «Música» abajo: si pones canciones comerciales, TikTok las silencia o corta el live.

## Probar sin estar en vivo

```bash
.venv/bin/python bot.py --simular
```

Abre http://localhost:8765/simulador. A la izquierda ves el overlay y a la derecha tienes botones para pedir, regalar, dar likes, seguir y entrar.

Para probar sin sonido, abre http://localhost:8765/simulador?silencio. Todo funciona igual pero la música va silenciada. `?silencio` también sirve en el overlay solo (`http://localhost:8765/?silencio`); en OBS no lo uses, porque el live quedaría sin música.

## Regalos

El bot conoce los **806 regalos oficiales de TikTok**, con su nombre en español, su valor en monedas y su imagen real. Los guarda en `regalos.json` y en `regalos/<id>.webp`. Para actualizar el catálogo cuando TikTok agregue regalos: `.venv/bin/python bot.py --regalos`.

Reglas actuales (se cambian en el panel, sección **Regalos**):

| Regalo | ID | Monedas | Qué hace |
|---|---|---|---|
| 💖 Quiéreme | 7934 | 1 | Animación especial: corazón gigante que late, el nombre de quien lo envía, «¡Quiéreme!», «×N» si es una racha y lluvia de corazones (5 s). Sale cada vez que alguien lo envía |
| 🫰 Corazón coreano | 5487 | 5 | Su canción **sube un puesto**; una racha de ×3 la sube 3 |
| 🌹 Rosa | 8913 | 10 | Su canción **pasa a ser la primera** de la cola |
| 🍩 Rosquilla | 5879 | 30 | Su canción **suena de inmediato** |
| 💿 Vinilo de DJ | 51281 | 10 | **Salta la canción que suena**, sea de quien sea. Es la única forma de saltar: `!saltar` ya no salta, solo avisa qué regalo hay que enviar |

- **Regalos sin regla:** actúan según cuánto valen en total. Desde 5 monedas la canción sube un puesto, desde 10 pasa primera y desde 30 suena ya. Los límites se ajustan en el panel; por ejemplo, la Rosa clásica de 1 moneda (ID 5655) solo agradece.
- **Primero la canción, después el regalo:** los regalos que mueven canciones (subir, primera, suena ya) solo valen si quien regala ya tiene su canción en la cola. Si regala antes de pedir, solo se le agradece y se le explica que primero use `!play`; no queda guardado.
- **Alertas:** muestran la imagen real del regalo. Si llegan varios seguidos, salen en fila, uno tras otro. El recuadro y el fondo de Quiéreme son translúcidos y desenfocan lo de atrás: se sigue viendo el video, pero los textos de los paneles no compiten con el del regalo.
- **Barra de comandos:** rota los regalos con regla, con su imagen («🍩 Rosquilla: tu canción suena YA»), y los demás avisos.
- **Barra de `!play`:** es una franja aparte que siempre se ve: «🎵 Escribe !play y el nombre de la canción». En modo normal va entre la cabecera y «Sonando ahora»; en modo cine sube un poco, encima de la barra de comandos.
- **Panel → Regalos:**
  - cada regla tiene su imagen y sus monedas, un menú «Qué hace» (solo agradecer, sube un puesto, primera, suena ya) y otro de animación (normal o 💖 corazones);
  - el buscador agrega cualquiera de los 806 regalos por nombre;
  - abajo se ajustan los límites para los regalos sin regla.
- **Simulador:** tiene botones con los regalos reales y un campo de «Cantidad» para simular rachas.

> Con el bot encendido, cambia la configuración **desde el panel**. Si editas `config.json` a mano, el bot puede sobrescribirlo la próxima vez que guarde algo (fondo automático, radio…). Para editarlo a mano, detén el bot primero.

## Radio automática (cola vacía)

Cuando nadie ha pedido nada, el live no se queda en silencio: sigue con **la radio que arma YouTube Music para la última canción pedida**, lo mismo que suena después en la app. Por ejemplo, tras `!play Blinding Lights` siguen Save Your Tears, I Feel It Coming, Starboy…

- La radio se prepara mientras suena la canción pedida, así que la siguiente entra sin pausa.
- No repite nada de lo que sonó en las últimas 50 canciones. Si se acaban las recomendaciones, encadena la radio desde la última que sonó, para seguir en la misma línea.
- Un pedido nuevo (`!play`) entra de inmediato y su canción pasa a marcar la línea de la radio.
- En pantalla sale «📻 Al estilo de «canción»», y las recomendadas también muestran su letra.
- Si YouTube no deja reproducir una recomendada fuera de su sitio, se salta sola sin avisar en pantalla.
- El bot recuerda la última canción pedida (`radio_semilla` en `config.json`), así que tras un reinicio la radio sigue en la misma línea.
- Si todavía no hay ninguna canción pedida, suena el catálogo. Si el catálogo también está vacío, hay silencio hasta el primer `!play`.
- Se apaga en el panel (Ajustes) o con `radio_auto: false`; entonces la cola vacía vuelve a usar el catálogo.

## Letra sincronizada

Cuando suena una canción pedida con `!play` (o puesta desde el buscador del panel), el bot busca su letra en **LRCLIB** (lrclib.net). Es una base de letras gratis y abierta, no pide clave y trae cada línea con su segundo exacto.

- El overlay muestra 3 líneas: la anterior y la siguiente atenuadas, y la actual en amarillo y más grande.
- La letra va centrada entre «Próximas» y la barra de pistas. Si no cabe, la barra, los likes y el top bajan lo justo para dejarle espacio, y vuelven a su lugar cuando no hay letra. «Próximas» muestra hasta 4 canciones y crece según cuántas haya. En modo cine la letra crece sobre el video completo.
- Si con «canción - artista» no aparece (por ejemplo, porque el artista está mal escrito), se busca otra vez solo por el nombre de la canción.
- LRCLIB trae varias versiones de cada canción (radio edit, versión de álbum…). El overlay usa la que dura lo mismo que el video que suena. Si ninguna coincide con un margen de 6 s, no muestra letra, para que no salga desfasada.
- Las canciones del catálogo (StreamBeats) son instrumentales y no muestran letra.
- **Panel → Sonando ahora → 🎤 Letra:** muestra si se encontró. Los botones −0,5 s y +0,5 s corrigen el desfase si va adelantada o atrasada; se guarda en `letra_desfase`.
- **Panel → Ajustes:** «Mostrar la letra…» la apaga o la enciende (`mostrar_letra`).

## Fondos

| # | Fondo | Archivo | Origen |
|---|---|---|---|
| 1 | MIA · on loop · Skate | `fondo/mia-skate.mp4` | youtube.com/watch?v=e4Hf-XtVCq0 (The Bucle) |
| 2 | Espacio Almanach | `fondo/fondo.mp4` | hecho para el proyecto |
| 3 | Dados · Perfect Loop | `fondo/SbI5EWTE4Uk.mp4` | youtube.com/watch?v=SbI5EWTE4Uk (Neilster) |
| 4 | Major Tom · AI Video | `fondo/EuOUpbE7-sU.mp4` | youtube.com/watch?v=EuOUpbE7-sU (The Bucle) |

Los videos de YouTube se guardan **sin audio**, recortados a vertical 1080×1920 y a 30 fps. **Antes de usarlos en un live público hace falta el permiso de cada autor.**

Hay tres formas de cambiar el fondo:
- **Panel de administración**, sección «Fondos»: «Usar» lo pone, ✕ lo quita de la lista (el archivo queda en `fondo/`) y «Agregar fondo» descarga un enlace nuevo de **YouTube o TikTok**, incluidos los cortos `vm.tiktok.com`. Tarda alrededor de un minuto.
- **Chat:** `!fondo` solo pasa al siguiente (después del último vuelve al primero); `!fondo 3` o `!fondo major` eligen uno por número o por parte del nombre. Se puede apagar, y entre un cambio y otro hay una espera (60 s por defecto, `fondo_espera`) para que no lo cambien a cada rato.
- **Consola:** `.venv/bin/python bot.py --fondo <enlace de YouTube o TikTok>` lo descarga y lo agrega a la lista sin abrir el panel.

Los de TikTok se guardan como `fondo/tt-<id>.mp4` y toman como nombre la descripción del video, sin hashtags.

**Videos de TikTok que piden iniciar sesión** (restricción de edad, cuentas privadas o límites de TikTok): el bot intenta primero sin sesión. Solo si TikTok lo exige, reintenta con la sesión del navegador elegido en el panel, en «🔑 Si TikTok pide iniciar sesión, usar la de…». Por defecto es Brave; también puede ser Firefox, Chrome, Chromium o Ninguno. Para que funcione, ten la sesión de TikTok iniciada en ese navegador. Se guarda en `cookies_navegador`.

Si agregas un video que ya está en la lista, se actualiza en su mismo lugar y no cambia la numeración.

**Cambio automático:** si nadie cambia el fondo durante `fondo_auto_cada` segundos (180 por defecto), pasa solo al siguiente fondo visible. Cualquier cambio, sea con `!fondo` o desde el panel, reinicia la cuenta. En el panel, debajo de la lista de fondos, se ajusta el tiempo y se ve cuánto falta («pasa solo al siguiente en 2:13»). Con `0` se apaga, y necesita al menos 2 fondos visibles.

**Guardados fuera de la lista:** debajo de la lista, el panel muestra los videos que están en `fondo/` pero no en la lista, por ejemplo los que quitaste con ✕. Salen con su miniatura, y «↩ Volver a la lista» los devuelve. Si no tienen nombre guardado, se busca su título en YouTube. Los nombres de los quitados se guardan en `fondos-quitados.json`.

**Ocultar sin borrar:** el botón 👁 de cada fondo lo oculta (🙈). Un fondo oculto:
- no sale con `!fondo` y no tiene número en el chat, porque los visibles se renumeran (el número que ves en el panel es el de `!fondo`);
- se puede seguir poniendo desde el panel con «Usar» o con el selector;
- vuelve a la lista pulsando 🙈 otra vez. Se guarda en `fondos.json` como `"oculto": true`.

### Dónde conseguir más videos así

Busca videos **verticales (9:16) que hagan bucle sin cortes** y que no tengan texto encima:

- **Con licencia libre** (no hace falta pedir permiso; revisa igual las condiciones de cada sitio):
  - **Pexels Videos** y **Pixabay Videos**: busca «vertical loop», «neon city», «abstract loop», «aesthetic», «lofi», «space» y filtra por orientación vertical.
  - **Mixkit** y **Coverr** también tienen clips gratis.
  - Para usarlos, descarga el mp4 y pásame la ruta, o ponlo en `fondo/` y agrégalo a `fondos.json`.
- **En YouTube** (los que vienen de ahí necesitan el permiso del autor):
  - Busca, por ejemplo, «vertical loop video», «aesthetic loop 9:16», «anime city loop vertical», «lofi loop vertical», «AI video loop» o «perfect loop». Filtra por **Shorts** o por **duración < 4 min**.
  - Los canales que publican loops suelen tener más del mismo estilo; por ejemplo, **The Bucle** (MIA y Major Tom).
  - Para agregarlos, pega el enlace en «Agregar fondo».
- **Generarlos tú:** herramientas de video con IA (el conector de ElevenLabs tiene generación de video, gasta créditos) o animaciones propias como `fondo/fondo-espacio.html`.

## Panel de administración

Ábrelo en http://localhost:8765/admin mientras el bot corre, en simulador o en vivo. Desde ahí controlas el live sin tocar OBS:

- **Música:** pausar y reanudar, saltar la canción y ajustar el volumen.
- **Modo cine manual:** eliges cuántos segundos se ocultan los paneles y pulsas «Ocultar paneles». Con `0` quedan ocultos hasta que pulses «Mostrar paneles», y mientras tanto ni el ciclo automático ni una canción nueva los traen de vuelta.
- **Cola:** ver toda la cola, pasar una canción al frente (⬆), quitarla (✕), vaciarla y poner canciones como «Anfitrión», ya sea del catálogo o con el buscador de YouTube Music («🔎 Buscar» y luego «＋ Poner»).
- **Anuncio en pantalla:** un mensaje de una o dos líneas que sale en el live.
- **Top del live y barra de likes:** reiniciarlos.
- **Ajustes:** modo cine automático, meta de likes, canciones por persona, radio automática, letra, `!play` y mostrar u ocultar el catálogo. Se aplican al instante y se guardan en `config.json`.
- **Catálogo** (cuando `fuente` es `youtube`): agregar canciones con título y enlace, o quitarlas. Se guarda en `canciones-youtube.json`.
- **Actividad:** pedidos, regalos, seguidores y lo que hagas desde el panel.
- **Vista previa:** muestra el overlay sin sonido; se puede ocultar.

El panel solo se abre desde este computador, porque el bot escucha en `127.0.0.1`.

## Transmitir de verdad

1. Abre tu live en TikTok (LIVE Studio o RTMP, ver abajo).
2. Arranca el bot con tu usuario:
   ```bash
   .venv/bin/python bot.py @tu_usuario
   ```
   Si todavía no estás en vivo, reintenta cada 30 s.
3. En OBS agrega una **Fuente de navegador**:
   - URL `http://localhost:8765/`, ancho **1080**, alto **1920**.
   - Marca **«Controlar audio a través de OBS»** para que la música salga en la transmisión.
4. Lienzo de OBS en vertical: Ajustes → Video → 1080×1920.
5. Para salir a TikTok:
   - **RTMP:** Ajustes → Emisión → Servicio «Personalizado», y pegas el servidor y la clave que te da TikTok.
   - **LIVE Studio:** usa la cámara virtual de OBS como fuente.

### Desde el celular (sin LIVE Studio ni clave RTMP)

El bot corre en este PC y el celular solo muestra el overlay. La app de TikTok transmite la pantalla del celular.

1. Arranca el bot con `--red`:
   ```bash
   .venv/bin/python bot.py @tu_usuario --red
   ```
   En la consola sale la línea `Celular: http://192.168.x.x:8765/`.
2. En el celular, conectado **al mismo Wi-Fi**, abre esa dirección en Chrome. Sale «Toca para empezar»: ese toque pone el overlay a **pantalla completa** (sin barras de Chrome ni del sistema), lo bloquea en vertical y desbloquea la música. Si sales de la pantalla completa, vuelve con otro toque.
3. Prepara el celular: «No molestar» activado, la pantalla sin apagarse sola, el cargador conectado y la rotación bloqueada en vertical.
4. En TikTok: LIVE → **«Juegos móviles»** (compartir pantalla) → empezar. Vuelve al navegador con el overlay.
5. Maneja el live desde el PC en http://localhost:8765/admin.

Con `--red`, cualquiera en el Wi-Fi puede abrir el overlay, pero **el panel y el simulador solo funcionan en este PC**. Desde otros equipos dan error 403 y el bot ignora sus órdenes.
Haz primero una prueba corta: revisa que el sonido de YouTube llegue al live (en Android hace falta la versión 10 o más nueva) y que no salgan notificaciones.
Si el Linux tiene firewall (`ufw`), abre el puerto: `sudo ufw allow 8765/tcp`.

#### Instalarlo como app

El overlay se puede instalar como app con el ícono del búho. Así abre siempre a pantalla completa, sin barra de direcciones, y mantiene la pantalla encendida. Si el bot no está corriendo, la app muestra «No encuentro el bot en el PC» y se reintenta sola.

Chrome solo instala apps de sitios seguros (https o localhost), y `http://192.168.x.x` no cuenta como seguro. Por eso hay que avisarle **una sola vez** que este es de confianza:

1. En el Chrome del celular abre `chrome://flags/#unsafely-treat-insecure-origin-as-secure`.
2. En el cuadro escribe la dirección exacta del bot, por ejemplo `http://192.168.1.7:8765`, ponlo en **Enabled** y toca **Relaunch**.
3. Abre esa dirección, menú ⋮ → **«Instalar app»** (o «Agregar a pantalla principal» → «Instalar»).

Si el router le cambia la IP al PC, hay que volver a escribirla en ese cuadro y reinstalar. Para que no cambie, en el router se le puede reservar la IP al PC.
Sin instalarla también funciona: el toque de inicio ya pone la pantalla completa.

### Ajustes (`config.json`)

| Clave | Qué hace |
|---|---|
| `fuente` | `youtube` (catálogo de enlaces) o `archivos` (mp3 de `canciones/`) |
| `usuario` | Tu @, si no lo pasas al arrancar |
| `max_por_persona` | Cuántas canciones puede tener cada persona en la cola (2) |
| `meta_likes` | Likes que llenan la barra (300) |
| `diamantes_ya` | Un regalo de este valor o más pone a sonar YA la canción de quien lo envía (99) |
| `radio_auto` | `true`: con la cola vacía sigue la radio de YouTube Music de la última canción pedida; `false`: suena el catálogo |
| `mostrar_letra` | `true` muestra la letra sincronizada (LRCLIB) de las canciones pedidas con `!play` |
| `letra_desfase` | Segundos para corregir la letra: positivo = sale después, negativo = sale antes (0) |
| `play_comando` | `true` deja que el público pida cualquier canción con `!play canción - artista` (búsqueda en YouTube Music) |
| `fondo_comando` | `true` deja que el público cambie el fondo con `!fondo` |
| `fondo_auto_cada` | Segundos sin cambios tras los que el fondo pasa solo al siguiente visible (180). `0` lo apaga |
| `fondo_espera` | Segundos mínimos entre dos cambios de fondo desde el chat (60) |
| `fondo` | El fondo en uso; lo cambian el panel y `!fondo`. Va en silencio y en bucle. Puede ser un mp4 de `fondo/` (`/fondo/mia-skate.mp4`) o un enlace de YouTube. El enlace solo funciona si el video deja reproducirse fuera de YouTube; si no (error 150), el overlay pone `fondo.mp4` |
| `cine_cada` | Modo cine: cada cuántos segundos se apartan los paneles para que el video de fondo se vea completo (40). `0` lo apaga |
| `cine_dura` | Cuántos segundos dura el modo cine (8). Los avisos de regalos y pedidos siguen apareciendo, y una canción nueva trae los paneles de vuelta. En modo cine, la barra de comandos sube arriba (compacta y difuminada) y la letra queda en el centro |
| `mostrar_catalogo` | `false` oculta el panel del catálogo: no sale cada minuto ni con `!lista`, y el mensaje de `!lista` desaparece de las pistas. `!pedir` sigue funcionando igual |
| `clave_firma` | Opcional. Si TikTokLive dice que te limitaron, crea una clave gratis en eulerstream.com y ponla aquí |

### Comandos del chat

- `!play canción` o `!play canción - artista`: busca en YouTube Music y pone la canción en la cola. El artista es opcional: sin él, se elige el resultado cuyo título coincide con el nombre pedido (`!play La Bachata` pone «La Bachata»), y con él se afina la búsqueda y la letra. Tarda unos 3 s. Se guardan otras 4 versiones de respaldo: si YouTube no deja reproducir la primera fuera de su sitio, el bot prueba la siguiente sin que se note. Se apaga con `play_comando`.
- `!pedir 3` o `!pedir marte`: pone una canción del catálogo en la cola (busca por número o por parte del nombre).
- `!lista`: muestra el catálogo en pantalla.
- `!saltar`: ya no salta; responde qué regalo hay que enviar para saltar (el Vinilo de DJ).
- `!fondo`: pasa al siguiente video de fondo. `!fondo 3` o `!fondo major` eligen uno (con espera entre cambios).
- Regalos:
  - Cualquier regalo pone tu canción al frente (⚡).
  - Uno de `diamantes_ya` o más la pone a sonar de inmediato.
  - Todos suman al «Top del live».

## Música: lo más importante

**TikTok silencia o corta los lives que ponen música con derechos de autor.** Usa solo música con licencia para transmitir en vivo, y revisa la licencia de cada pista.

**YouTube Music Premium no sirve:** la suscripción es para escuchar tú, no da permiso para pasar las canciones en una transmisión pública, y las descargas están protegidas dentro de la app. Algunas opciones que sí sirven:
- Música para streamers: StreamBeats, que es la que trae el catálogo de prueba.
- Bibliotecas libres de derechos: Pixabay Music, YouTube Audio Library.
- Música generada por ti.
- Una suscripción que cubra streaming.

## Reglas de TikTok para lives automáticos

Según las pautas de monetización de LIVE, el contenido en bucle, retransmitido o manejado sobre todo por herramientas sin un creador presente puede perder la monetización y la recomendación. Este formato lo mitiga porque la pantalla cambia según lo que hace el público, pero:
- Conviene que estés presente, aunque sea con voz o una cámara pequeña, sobre todo en los primeros lives.
- No uses un video en bucle como contenido principal. El fondo es decoración, y lo que vale es la interacción.
- La interfaz de TikTok tapa la parte de abajo (comentarios) y el borde derecho (botones). Por eso lo importante del overlay está arriba y en el centro, y abajo solo está el ecualizador.
- TikTokLive no es oficial y puede dejar de funcionar cuando TikTok cambia algo. Actualízalo con `.venv/bin/pip install -U TikTokLive`.
- Abre el overlay en un solo lugar (OBS). Si dejas otra pestaña abierta, sonará dos veces.
