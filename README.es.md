# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- Selector de idioma (el mismo en todas las páginas README; tests/test_readme_languages.py) -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <b>Español</b> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**Vídeos en Minecraft Bedrock, con bloques de verdad o como texturas fluidas a 30 fps, con sonido sincronizado.** Una sola herramienta crea los dos tipos de add-on: el *modo bloques* dibuja el vídeo con bloques reales (pantallas planas, hologramas 3D que puedes rodear y una bailarina en trampantojo), y el *modo imagen* lo reproduce como texturas en una pantalla. También puede convertir un modelo MMD y su baile en una figura que baila.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="Izquierda: vídeo original; derecha: el mismo vídeo con 128×72 bloques de Minecraft" width="800">
  <br>
  <sub>Izquierda: el vídeo original. Derecha: el mismo vídeo convertido a 128×72 bloques y reconstruido con las reglas del juego</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="Grabación en el juego: el cine por fuera y después su pantalla vista desde los asientos" width="420">
  <img src="docs/images/v6.48/live.gif" alt="Grabación en el juego: el escenario en vivo al aire libre, con arcos iluminados, reproduce un vídeo MMD" width="420">
  <br>
  <sub><b>Un cine o un escenario en vivo al aire libre con un solo comando</b> (grabaciones en el juego, Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> y <code>/badapple_img:stage live</code> construyen el recinto alrededor de la pantalla, reproducen tu vídeo y te llevan a un asiento</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="Grabación en el juego: un bloque Proyector muestra en la pared un vídeo hecho de bloques" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="El bloque Monitor sobre un escritorio reproduce imágenes reales" width="420">
  <br>
  <sub><b>Bloques Proyector y Monitor</b> (grabados en el juego): el Proyector pone un vídeo hecho de bloques en la pared a la que apunta, y el Monitor reproduce vídeos sobre un escritorio (modo imagen). La pared, el escritorio y el decorado se construyeron para las imágenes</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="Grabación en el juego: un baile MMD como figura de bloques reales" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="Grabación en el juego: una figura MMD en una vitrina con la cámara orbital" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="Grabación en el juego: un vídeo MMD renderizado con sombreado y contornos" height="200">
  <br>
  <sub><b>Un baile MMD, tres formas</b> (grabaciones en el juego, Windows 11, Minecraft 1.26.65): una figura de bloques reales, una figura en vitrina con cámara orbital y un vídeo renderizado. Las tres vienen en la descarga showcase</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="Grabación en el juego: una bailarina pintada en el suelo y las paredes para el ojo del jugador" width="640">
  <br>
  <sub><b>Trampantojo que depende del punto de vista</b> (grabación en el juego): la bailarina no está construida con bloques. Está pintada en el suelo y las paredes tal como la ve tu ojo, y se vuelve a pintar mientras caminas</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="Imágenes de montaña: original, modo bloques y modo imagen" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="Imágenes de fuego: original, modo bloques y modo imagen" width="420">
  <br>
  <sub>Original, modo bloques (128×72, 20 fps) y modo imagen (256×144, 30 fps), grabados en el juego. Imágenes de Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">créditos y licencias</a>)</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="Holograma 3D: una silueta redondeada e inflada" height="200">
  <img src="docs/images/hologram_relief.gif" alt="Holograma 3D: el brillo convertido en profundidad" height="200">
  <br>
  <sub>Hologramas 3D que puedes rodear a pie: una silueta inflada y un relieve</sub>
</p>

> Todo este proyecto (conversor, scripts del add-on, interfaz gráfica y estas páginas README) fue diseñado y escrito por IA. Las traducciones de esta página también las hizo una IA y no las han revisado hablantes nativos.

## 🚀 Inicio rápido

**A. Prueba el showcase (sin conversión, unos 3 minutos)**
1. Descarga `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` desde la [última versión](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) y ábrelo para importarlo en Minecraft. Añade dos paquetes de comportamiento y dos paquetes de recursos.
2. Crea un mundo de prueba (lo mejor es uno superplano) y activa **los dos paquetes de comportamiento**: *Block Video Player* y *Block Video Player (Image)*. Sus paquetes de recursos se activan con ellos. Los trucos pueden quedarse desactivados.
3. Colócate en un terreno plano y despejado (las pantallas de bloques **reemplazan los bloques donde se colocan**). Ejecuta `/badapple:setup wall` y luego `/badapple:play screen`. Usa una brújula para abrir el mando.
4. El baile MMD y las demás demos están en la sección [Baile MMD](#-baile-mmd) más abajo y en [docs/curseforge/showcase.md](docs/curseforge/showcase.md).

La versión también incluye muestras más pequeñas: `BlockVideoPlayer-sample-vX.Y.Z.mcaddon` (plana) y `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon` (hologramas 3D). Tienen un paquete de comportamiento y un paquete de recursos; activa los dos. Desde la v6.48.1 sus comandos empiezan por `/bvpsample:` y `/bvpsample3d:` (por ejemplo, `/bvpsample:setup`, `/bvpsample3d:setup`), para que las dos funcionen en un mismo mundo.

También puedes colocar un bloque **Pantalla de vídeo** desde el inventario creativo (*Objetos*) y usarlo para elegir y reproducir un vídeo sin comandos. Hasta 16 pantallas pueden reproducir cada una su propio vídeo ([Screen System](docs/SCREEN_SYSTEM.md), en japonés).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="De izquierda a derecha: los bloques Proyector, Pantalla de vídeo y Monitor" width="560">
  <br>
  <sub>De izquierda a derecha: los bloques Proyector, Pantalla de vídeo y Monitor</sub>
</p>

**B. Convierte tu propio vídeo en el navegador (sin instalar nada, beta)**
- Abre el [conversor web](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/), elige vídeos y pulsa *Crear .mcaddon*. Funciona en Windows, Mac, Linux, Chromebook y móviles, y tus vídeos nunca salen del navegador.
- También admite imágenes (arte de bloques fijo), clips de cámara, animaciones de MagicaVoxel (`.vox`) y modelos MMD con un baile (`.pmx` + `.vmd`). Después de crear el add-on, puedes ver una vista previa de cómo se verá en Minecraft junto al original.
- Con *Editar* puedes, antes de crear el add-on, recortar un vídeo en una línea de tiempo, elegir la forma de la pantalla y escribir subtítulos.
- Convierte solo con la CPU, así que la app de Windows es más rápida para vídeos largos. La página está en 10 idiomas y solo cuenta las aperturas de la página y los add-ons terminados (GoatCounter, sin cookies, sin nombres de archivo ni vídeos; puedes desactivarlo en la página).

**C. Convierte en Windows (más rápido, más opciones)**
1. Descomprime `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` de la [última versión](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) y ejecuta `BlockVideoPlayer.exe` (no hace falta Python). Si Windows muestra «Windows protegió su PC», es porque el EXE no tiene firma de código: comprueba primero el SHA-256 (más abajo). Si coincide, elige *Más información* (More info) → *Ejecutar de todas formas* (Run anyway). Si no coincide, no lo ejecutes.
2. FFmpeg viene en el zip (`ffmpeg.exe` junto al EXE), así que no hay que instalar nada más. Las versiones hasta v6.44.0 lo necesitan aparte: ejecuta `winget install Gyan.FFmpeg`.
3. La guía del primer inicio revisa tu PC (FFmpeg, GPU, memoria, espacio libre, Minecraft), sugiere ajustes para tu vídeo y te indica los comandos para reproducirlo. Sin la guía: *Añadir vídeos* → *Ajustar a la relación de aspecto* → *Crear .mcaddon*. Si la **carga estimada** dice *alta*, reduce el tamaño o los fps.
4. Si algo falla, consulta los [problemas conocidos](docs/KNOWN_ISSUES.md) (en japonés).

### Verifica tu descarga (SHA-256)

Cada archivo de la página de la versión muestra su SHA-256, y el valor debe coincidir con el que calcules tú:
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 Baile MMD

Un modelo MMD (`.pmx`) y un baile (`.vmd`, o una captura de movimiento `.bvh`) se pueden mostrar de tres formas. La descarga showcase incluye las tres, y cada una se reprodujo y se grabó en el juego en un PC con Windows 11.

| Forma | Qué ves | Pruébalo en el showcase |
|---|---|---|
| Figura de bloques (modo bloques) | Una figura de 56 bloques de alto hecha de bloques reales baila al ritmo de la canción. Puedes caminar o volar a su alrededor. | `/badapple:setup` → `/badapple:play mmd` |
| Figura en vitrina (modo imagen) | Una figura fluida con texturas, movida por huesos y lo bastante ligera para una canción entera. `mmdcamera` hace girar la cámara a su alrededor; ejecútalo otra vez para recuperar tu vista. | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| Vídeo renderizado (modo imagen) | El baile dibujado en el PC con sombreado y contornos, reproducido en una pantalla (854×480, 15 fps en el showcase). | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

El showcase necesita activar **los dos paquetes de comportamiento** (modo bloques y modo imagen).

**Crea el tuyo**
- **App de Windows**: *Añadir un baile MMD* te deja elegir el modelo, el baile, la cara y los labios, una cámara y una canción, y después cualquiera de las tres formas.
- **Conversor web**: crea la figura de bloques a partir de un modelo (`.pmx` con su carpeta de texturas) y un baile (`.vmd`).
- **Línea de comandos**: `convert_image_mode.py` (figura en vitrina), `scripts/render_mmd.py` (vídeo renderizado), `scripts/mmd_to_vox.py` (figura de bloques). Detalles en [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) (en japonés).
- Usa un modelo, un baile y una canción solo como lo permitan las condiciones de sus autores. El showcase usa Alicia Solid (ニコニ立体ちゃん, [condiciones](https://3d.nicovideo.jp/alicia/rule.html)), un baile de la CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu) y música hecha para este add-on.

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="Grabación en el juego: una figura MMD con malla suave baila sobre una alfombra roja" width="480">
  <br>
  <sub>La aplicación de Windows también puede crear una figura con malla suave (modo imagen, grabación en el juego). No viene en el showcase</sub>
</p>

## 🖼 Modo imagen

El modo imagen guarda los fotogramas del vídeo en el paquete de recursos como hojas de texturas y los muestra en una entidad de pantalla plana. Es el cliente el que cambia los fotogramas, así que se reproduce hasta a 30 fps y no coloca bloques. Créalo con *Crea también el add-on de imágenes* en la app de Windows o en el conversor web, o con `convert_image_mode.py` ([docs/IMAGE_MODE.md](docs/IMAGE_MODE.md), en japonés). Se comprobó en el juego en un PC con Windows 11.

| | Modo bloques | Modo imagen |
|---|---|---|
| Aspecto | Bloques reales: plano, 3D, trampantojo | Un vídeo en una pantalla plana |
| fps | Hasta 20 | Hasta 30 |
| Coste | Colocar bloques carga el servidor | Usa memoria de texturas |
| Duración | Los vídeos largos siguen siendo pequeños | Los vídeos más largos necesitan más memoria |
| Ideal para | Vídeos largos, 3D, aspecto de bloques | Vídeos cortos que deben verse fluidos |

Memoria de texturas a 30 fps (ancho × alto × 4 bytes × fotogramas) frente al presupuesto de los add-ons (Tier 1 150 MB, Tier 2 225 MB, Tier 5 800 MB):

| Tamaño | 10 s | 30 s | 60 s |
|---|---|---|---|
| 64×36 | 2,6 MiB | 7,9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB (dentro de Tier 1) | 253 MiB (supera Tier 2) |
| 512×288 | 169 MiB (supera Tier 1) | 506 MiB | 1.013 MiB (supera Tier 5) |

El sonido se reproduce en fragmentos de 4 segundos, así que al volver a abrir un mundo puede haber silencio hasta que empiece el siguiente fragmento. El mando del modo imagen se abre con un **reloj** (el modo bloques usa una brújula). Para vídeos largos, el conversor te deja elegir si priorizar el tamaño de la imagen, la fluidez o la duración.

## ✨ Características

- 🧱 **Bloques reales**: 221 colores de bloques reales (hormigón, terracota, lana, madera, troncos, piedra, minerales y más), medidos a partir de las texturas del juego. Cada escena elige sus colores automáticamente.
- 🔊 **Sonido que se mantiene sincronizado**, también después de pausar y saltar.
- 🧊 **Hologramas 3D** que puedes rodear: relieve, figuras extruidas o redondeadas, y animaciones de MagicaVoxel (`.vox`).
- 🪄 **Trampantojo**: una figura pintada para tu ojo que parece sólida desde donde estés (correcta para un solo espectador).
- 🕺 **Bailes MMD** como figura de bloques, figura en vitrina o vídeo renderizado.
- 🖼 **Modo imagen**: vídeo fluido como texturas hasta a 30 fps.
- 📺 **Bloque Pantalla de vídeo**: coloca hasta 16 pantallas, cada una con su vídeo, controladas desde la pantalla o con comandos. El modo imagen tiene además un bloque **Monitor**, un monitor gaming de sobremesa que reproduce los vídeos dentro de su marco.
- 🎚 **Redstone y efectos**: una Pantalla de vídeo puede reproducir mientras recibe una señal de redstone, iluminar la sala con los colores de la imagen, soltar partículas y ejecutar comandos en momentos concretos del vídeo.
- 🎬 **Cine y escenario en vivo**: construye un recinto alrededor de una pantalla con un solo comando, o crea un archivo de mundo (`.mcworld`) que ya lo incluye.
- 🧭 **Mando**: reproducir, pausar, detener, saltar, volumen, vídeo siguiente y anterior, lista de vídeos.
- 🔓 **Sin trucos ni opciones experimentales**: solo se usa la Script API estable.
- 🌐 **10 idiomas** en el add-on, la app de Windows y el conversor web.
- ⚡ **Conversión por GPU** en NVIDIA (CUDA), AMD (ROCm / DirectML) e Intel (DirectML); la CPU también funciona.

## ⌨ Comandos

Los operadores pueden usar estos comandos (en un mundo de un solo jugador, eres tú). `badapple` y `badapple_img` son los prefijos del showcase; las muestras usan `bvpsample` y `bvpsample3d`; tus propios add-ons usan el prefijo que definas en el conversor.

**Modo bloques** (`/badapple:`)

| Comando | Qué hace |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | Coloca la pantalla. `wall` la pone de pie como un televisor 3 bloques delante de ti, `face` la tumba en el suelo hacia donde miras, `ceiling` la pone en el techo sobre ti. Primero ves el marco y confirmas; `now` se salta ese paso. |
| `/badapple:start` | Reproduce desde el principio el vídeo seleccionado |
| `/badapple:play <ID del vídeo>` | Reproduce un vídeo |
| `/badapple:stop` | Detiene y borra la pantalla |
| `/badapple:list` | Lista los vídeos |
| `/badapple:remote` | Abre el mando (o usa una brújula) |
| `/badapple:guide` | Te da el libro de instrucciones (y una brújula si no tienes) |
| `/badapple:render auto\|rect\|list\|block` | Elige cómo se colocan los bloques (por defecto `auto`) |
| `/badapple:bench` | Mide la velocidad de colocación en tu dispositivo para `auto` |
| `/badapple:stats` | Muestra los fps efectivos, los TPS del servidor y el retraso de la última reproducción |
| `/badapple:film [speed] [seconds]` | Graba la pantalla con movimientos de cámara predefinidos; ejecútalo otra vez para parar |
| `/badapple:subtitles [on\|off]` | Muestra u oculta los subtítulos para ti (cualquiera puede usar este) |
| `/badapple:myvolume [0-100]` | Ajusta el volumen del video solo para ti, de 0 a 100; sin valor muestra el actual (cualquiera puede usar este) |
| `/badapple:quality auto\|low\|medium\|high\|off` | Adapta la reproducción a los dispositivos cercanos: `auto` (por defecto) redibuja la imagen con menos frecuencia si hay cerca un móvil o una consola con poca memoria, `off` nunca |
| `/badapple:stage cinema\|live [ID del vídeo]` | Construye delante de ti un cine o un escenario en vivo, con una pantalla que reproduce el vídeo. Necesita un terreno llano y despejado |
| `/badapple:sync` | Vuelve a ajustar el sonido y la imagen para todos, y muestra los TPS del servidor y cuánto iba retrasada la imagen |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | Controla bloques Pantalla de vídeo por número, la más cercana o todas, también desde bloques de comandos ([comandos de pantalla](docs/SCREEN_COMMANDS.md), en japonés) |

**Modo imagen** (`/badapple_img:`)

| Comando | Qué hace |
|---|---|
| `/badapple_img:setup [ID del vídeo] [face\|wall] [align]` | Coloca la pantalla |
| `/badapple_img:start` | Reproduce desde el principio |
| `/badapple_img:play <ID del vídeo>` | Reproduce un vídeo |
| `/badapple_img:pause` / `/badapple_img:resume` | Pausa y reanuda |
| `/badapple_img:stop` | Detiene y oculta la pantalla |
| `/badapple_img:seek <seconds>` | Salta a un momento |
| `/badapple_img:volume <0-100>` | Ajusta el volumen |
| `/badapple_img:list` | Lista los vídeos |
| `/badapple_img:remote` | Abre el mando (o usa un reloj) |
| `/badapple_img:stats` | Muestra el estado de la reproducción |
| `/badapple_img:method a\|c` | Cambia el método de fotogramas (`a` es el predeterminado) |
| `/badapple_img:mmdcamera` | Mira desde la cámara MMD; ejecútalo otra vez para parar |
| `/badapple_img:film [speed] [seconds]` | Graba la pantalla con movimientos de cámara predefinidos; ejecútalo otra vez para parar |
| `/badapple_img:stage cinema\|live [ID del vídeo]` | Construye delante de ti un cine o un escenario en vivo y reproduce el vídeo en su pantalla, ampliado hasta 64 bloques de ancho. Necesita un terreno llano y despejado |

La forma antigua `/scriptevent badapple:setup` sigue funcionando, con los trucos activados.

## 💻 Requisitos

- **Minecraft Bedrock 1.26.10 o posterior** (Windows, móviles, consolas). Solo se usa la Script API estable (`@minecraft/server` 2.6.0, `@minecraft/server-ui` 2.0.0), así que no hace falta activar ninguna opción experimental. Para 1.21.80 a 1.26.0, crea el add-on con la *Versión de Minecraft* del conversor web en 1.21.80–1.26.0 (requiere trucos y `/scriptevent`).
- **Probado** en un PC con Windows 11. Móviles, consolas, Realms y multijugador aún no se han probado ([compatibilidad](docs/COMPATIBILITY.md), en japonés).
- **App de Windows**: Windows 10 u 11. FFmpeg viene incluido.
- **Conversor web**: un navegador actual; no hay nada que instalar.
- **Desde el código fuente**: Python 3.12 y FFmpeg (en el PATH o junto a `video_player_gui.py`); la línea de comandos también funciona en Linux.

## ❓ Preguntas frecuentes

- **¿Java Edition?** No, solo Bedrock.
- **¿Puede reproducir dentro del juego un archivo de vídeo de mi dispositivo?** No. Primero convierte el vídeo y luego importa el add-on.
- **¿Hay lag, o el vídeo se queda atrás respecto al sonido?** Reduce el tamaño o los fps, y revisa `/badapple:stats`. Más en los [problemas conocidos](docs/KNOWN_ISSUES.md) (en japonés).
- **¿No apareció la pantalla?** Activa el paquete de comportamiento y el paquete de recursos (para el showcase, los dos paquetes de comportamiento), y ejecuta `setup` en un terreno plano y despejado.
- **¿No se usa la GPU?** Revisa la línea `Dispositivo de conversión:` en el registro (`Conversion device:` con la interfaz en inglés). DirectML necesita Python 3.12.

## 🧪 Para desarrolladores

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- Cómo encajan el conversor y el add-on: [ARCHITECTURE.md](ARCHITECTURE.md). Decisiones de diseño: [DECISIONS.md](DECISIONS.md).
- Qué se prueba automáticamente y qué se comprobó en el juego: [docs/TESTING.md](docs/TESTING.md). Publicación de versiones: [docs/RELEASING.md](docs/RELEASING.md).
- La hoja de ruta, las pruebas de rendimiento, todas las opciones de la línea de comandos y el historial de versiones están en el [README en japonés](README.ja.md). Cambios por versión: [CHANGELOG.md](CHANGELOG.md).

## 📜 Créditos y licencia

- Licencia MIT ([LICENSE](LICENSE)).
- Puedes compartir los add-ons que crees si tienes derecho a usar el vídeo. Deja dentro los archivos `LICENSE.txt`.
- Si publicas una versión modificada del reproductor o del conversor, ponle un nombre propio en lugar de "Block & Image Video Player", para que se puedan distinguir.
- La app de Windows incluye FFmpeg (GPLv3, la compilación de gyan.dev). Su licencia y dónde obtener el código fuente están en `ffmpeg-license/` junto al EXE; el código fuente de FFmpeg va adjunto a la versión publicada.
- Imágenes de las vistas previas: [docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md), [docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) y [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md).
- MMD del showcase: Alicia Solid (ニコニ立体ちゃん, [condiciones](https://3d.nicovideo.jp/alicia/rule.html)); el add-on contiene solo lo que se creó a partir del modelo, no el archivo del modelo. Baile: la CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu).
