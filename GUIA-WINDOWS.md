# Radio Almanach en vivo desde Windows

Guía para hacer el directo de **@projectalmanach** desde Windows con **TikTok LIVE Studio**.
TikTok no le da a esta cuenta la clave para transmitir con OBS: solo deja usar LIVE Studio, y LIVE Studio no existe para Linux. Por eso el directo se hace desde Windows.

El bot (los comandos del chat, los regalos, la música y el overlay) corre en el mismo Windows. Todo el proyecto está en GitHub, porque Windows no puede leer los archivos del Linux de este mismo computador.

---

## 1. Instalar lo necesario (una sola vez)

Abre **PowerShell** (clic derecho en Inicio → «Terminal» o «Windows PowerShell») y ejecuta, uno por uno:

```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.13 -e
winget install --id Gyan.FFmpeg -e
winget install --id OBSProject.OBSStudio -e
```

- **Git** baja el proyecto de GitHub.
- **Python** corre el bot.
- **FFmpeg** convierte los videos de fondo que agregues desde el panel.
- **OBS** solo hace falta si LIVE Studio no tiene la fuente «Enlace» (opción B del paso 5).

**Cierra y vuelve a abrir PowerShell** después de instalar, para que reconozca los comandos nuevos.

Instala también **TikTok LIVE Studio** desde https://www.tiktok.com/studio/download y entra con la cuenta **@projectalmanach**.

---

## 2. Bajar el proyecto

```powershell
cd $HOME
git clone https://github.com/HamiltonP2018/radio-live-almanach.git
cd radio-live-almanach
```

La primera vez, Git abre una ventana para iniciar sesión en GitHub con la cuenta **HamiltonP2018**.

---

## 3. Preparar el bot (una sola vez)

Dentro de la carpeta `radio-live-almanach`:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pip install -U --pre yt-dlp
```

El último comando instala la versión más nueva de `yt-dlp`, que hace falta para TikTok y YouTube.

---

## 4. Probar sin estar en vivo

```powershell
.venv\Scripts\python bot.py --simular
```

Deja esa ventana abierta y en el navegador abre:

- **Simulador:** http://localhost:8765/simulador. Escribe `!play La Bachata`, manda regalos, etc. Haz clic en la página si pide «Toca para activar el sonido».
- **Panel de administración:** http://localhost:8765/admin
- **Overlay solo** (lo que va al directo): http://localhost:8765/

Si suena la música, sale la letra y cambian los fondos, todo está bien. Detén el bot con **Ctrl + C**.

---

## 5. Conectar el overlay a LIVE Studio

1. Abre **LIVE Studio** y pon la transmisión en **vertical** (modo retrato, 9:16).
2. Elige **una** de estas opciones:

### Opción A: fuente «Enlace» (la más simple)

1. En **Fuentes**, pulsa **+ → Enlace / Link**.
2. Pega `http://localhost:8765/`.
3. Ajusta el tamaño para que ocupe toda la pantalla vertical.
4. Comprueba que se oye la música en el medidor de audio de LIVE Studio.

Si no aparece «Enlace», o se ve pero no se oye, usa la opción B.

### Opción B: OBS + cámara virtual

1. Abre **OBS**.
   - **Ajustes → Video:** resolución base y de salida **1080x1920**, 30 FPS.
   - **Fuentes → + → Navegador:** URL `http://localhost:8765/`, ancho **1080**, alto **1920**. Marca «Controlar audio a través de OBS».
   - Pulsa **Iniciar cámara virtual**.
2. En **LIVE Studio → Fuentes → + → Cámara**, elige **OBS Virtual Camera** y ajústala a toda la pantalla.
3. **El audio:** la cámara virtual no lleva sonido. Hay dos formas de pasarlo:
   - **Lo fácil:** en OBS, clic derecho en la fuente de navegador → **Propiedades de audio avanzadas → Monitorización: «Monitorizar y emitir»**. Así la música suena por tus parlantes, y en LIVE Studio activas el **audio del sistema** (el «audio de escritorio»).
   - **Lo limpio:** instala **VB-Cable** (https://vb-audio.com/Cable/). En OBS ve a Ajustes → Audio → «Dispositivo de monitorización» y elige *CABLE Input*. En LIVE Studio agrega como micrófono *CABLE Output*.

---

## 6. Salir en vivo

1. En PowerShell, dentro de `radio-live-almanach`:
   ```powershell
   .venv\Scripts\python bot.py @projectalmanach
   ```
   Mientras no estés en vivo dice «usuario no encontrado» o «no está en vivo» y reintenta cada 30 s. Es normal.
2. En LIVE Studio ponle título (por ejemplo «Radio Almanach 🦉 pide tu canción con !play») y pulsa **Go LIVE**.
3. Unos segundos después, el bot dice **«conectado a @projectalmanach»**. Lo ves también en el panel, arriba.
4. Abre el **panel** en el navegador: http://localhost:8765/admin. Su vista previa va en silencio, así que no suena doble.
5. Pruébalo desde otro celular: comenta `!play Blinding Lights`, envía un **Corazón coreano** después de pedir y un **Quiéreme** para ver la animación.

> Abre el overlay en **un solo lugar** (LIVE Studio u OBS). Si también tienes abierto el simulador con sonido, la música se oye doble.

---

## 7. Qué hace cada cosa en el directo

| En el chat | Qué pasa |
|---|---|
| `!play canción` o `!play canción - artista` | Busca en YouTube Music y la pone en la cola |
| `!fondo` / `!fondo 3` | Siguiente video de fondo / el número 3 (con espera de 60 s) |
| `!saltar` | No salta: dice que hay que enviar un **Vinilo de DJ** |

| Regalo | Monedas | Qué hace (solo si quien lo envía ya pidió su canción) |
|---|---|---|
| 🫰 Corazón coreano | 5 | Su canción sube un puesto |
| 🌹 Rosa | 10 | Su canción pasa a ser la primera |
| 🍩 Rosquilla | 30 | Su canción suena de inmediato |
| 💿 Vinilo de DJ | 10 | Salta la canción que suena (de quien sea) |
| 💖 Quiéreme | 1 | Animación especial de corazones con su nombre |

Las reglas, los fondos, el modo cine, el volumen y el resto se cambian en el **panel**. Más detalle en el `README.md`.

---

## 8. Cosas a saber en Windows

- **Fondos de TikTok que piden iniciar sesión:** en el panel, «🔑 Si TikTok pide iniciar sesión, usar la de…», elige **Firefox** y ten la sesión de TikTok abierta ahí. En Windows, Chrome y Brave cifran sus cookies de una forma que `yt-dlp` muchas veces no puede leer.
- **Si una canción o un fondo deja de descargarse:** actualiza `yt-dlp`:
  ```powershell
  .venv\Scripts\python -m pip install -U --pre yt-dlp
  ```
- **Si TikTok cambia los regalos:** `.venv\Scripts\python bot.py --regalos` baja el catálogo y las imágenes nuevas.
- **Con el bot encendido, cambia la configuración desde el panel.** Si editas `config.json` a mano mientras corre, el bot lo sobrescribe.
- **Derechos:** las canciones comerciales pueden hacer que TikTok silencie o corte el directo. Lo mismo pasa con los videos de fondo de otros creadores si no tienes su permiso.

---

## 9. Llevar los cambios entre Windows y Linux

Cada sistema tiene su propia copia. Lo que cambies en el panel (reglas, fondos nuevos, ajustes) queda en `config.json`, `fondos.json` y `fondo/`. Para pasarlo al otro sistema:

**Al terminar en uno**, con el bot detenido:

```powershell
git add -A
git commit -m "Cambios del directo"
git push
```

**Al empezar en el otro:**

```powershell
git pull
```

(En Linux, los mismos comandos dentro de `Project-Almanach/live`.)

---

## 10. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| `py` no se reconoce | Cierra y abre PowerShell; si sigue, reinstala Python marcando «Add to PATH» |
| El bot dice «error: SignAPIError» o que te limitaron | Crea una clave gratis en eulerstream.com y ponla en `config.json` como `"clave_firma"` (con el bot detenido) |
| No suena nada en el directo | Revisa el audio en el paso 5 (opción A o B) y que el overlay no esté en `?silencio` |
| El overlay se ve en blanco | ¿Está corriendo el bot? Abre http://localhost:8765/ en el navegador para comprobarlo |
| Música doble | Cierra el simulador o el overlay que tengas abiertos aparte; deja solo el de LIVE Studio u OBS |
