# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- Sprachauswahl (auf jeder README-Seite gleich; tests/test_readme_languages.py) -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <b>Deutsch</b> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**Videos in Minecraft Bedrock, aus echten Blöcken oder als flüssige Texturen mit 30 fps, mit synchronem Ton.** Ein Werkzeug erstellt beide Arten von Add-ons: Der *Blockmodus* zeichnet das Video mit echten Blöcken (flache Bildschirme, begehbare 3D-Hologramme, eine Tänzerin als Trompe-l'oeil), der *Bildmodus* spielt es als Texturen auf einem Bildschirm ab. Außerdem kann es ein MMD-Modell mit Tanz in eine tanzende Figur verwandeln.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="Links: Originalvideo, rechts: dasselbe Video aus 128×72 Minecraft-Blöcken" width="800">
  <br>
  <sub>Links: das Originalvideo. Rechts: dasselbe Video, umgewandelt in 128×72 Blöcke und nach den Regeln im Spiel nachgebaut</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="Aufnahme im Spiel: das Kino von außen, dann die Leinwand von den Sitzen aus" width="420">
  <img src="docs/images/v6.48/live.gif" alt="Aufnahme im Spiel: die Live-Bühne unter freiem Himmel mit leuchtenden Bögen spielt ein MMD-Video" width="420">
  <br>
  <sub><b>Ein Kino oder eine Live-Bühne unter freiem Himmel mit einem Befehl</b> (Aufnahmen im Spiel, Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> und <code>/badapple_img:stage live</code> bauen den Saal um den Bildschirm, spielen dein Video ab und bringen dich zu einem Sitzplatz</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="Aufnahme im Spiel: ein Projektor-Block wirft ein Video aus Blöcken an die Wand" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="Der Monitor-Block auf einem Schreibtisch spielt eine Realfilm-Szene" width="420">
  <br>
  <sub><b>Projektor und Monitor</b> (im Spiel aufgenommen): Der Projektor bringt ein Video aus Blöcken an die Wand, auf die er zeigt; der Monitor spielt Videos auf dem Schreibtisch (Bildmodus). Wand, Tisch und Umgebung wurden für die Bilder gebaut</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="Aufnahme im Spiel: ein MMD-Tanz als Figur aus echten Blöcken" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="Aufnahme im Spiel: eine MMD-Figur in einer Glasvitrine mit kreisender Kamera" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="Aufnahme im Spiel: ein gerendertes MMD-Video mit Schattierung und Konturen" height="200">
  <br>
  <sub><b>Ein MMD-Tanz, drei Varianten</b> (Aufnahmen im Spiel, Windows 11, Minecraft 1.26.65): eine Figur aus echten Blöcken, eine Figur in der Glasvitrine mit kreisender Kamera und ein gerendertes Video. Alle drei sind im Showcase-Download enthalten</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="Aufnahme im Spiel: eine Tänzerin, für das Auge des Spielers auf Boden und Wände gemalt" width="640">
  <br>
  <sub><b>Blickabhängiges Trompe-l'oeil</b> (Aufnahme im Spiel): Die Tänzerin ist nicht aus Blöcken gebaut. Sie ist genau so auf Boden und Wände gemalt, wie dein Auge sie sieht, und wird neu gemalt, während du gehst</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="Bergaufnahmen: Original, Blockmodus und Bildmodus" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="Feueraufnahmen: Original, Blockmodus und Bildmodus" width="420">
  <br>
  <sub>Original, Blockmodus (128×72, 20 fps) und Bildmodus (256×144, 30 fps), im Spiel aufgenommen. Aufnahmen von Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">Quellen und Lizenzen</a>)</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="3D-Hologramm: eine abgerundete, aufgeblasene Silhouette" height="200">
  <img src="docs/images/hologram_relief.gif" alt="3D-Hologramm: Helligkeit wird zu Tiefe" height="200">
  <br>
  <sub>3D-Hologramme, um die du herumgehen kannst: eine aufgeblasene Silhouette und ein Relief</sub>
</p>

> Dieses ganze Projekt (Konverter, Add-on-Skripte, GUI und diese README-Seiten) wurde von einer KI entworfen und geschrieben. Die Übersetzungen dieser Seite wurden von einer KI erstellt und nicht von Muttersprachlern geprüft.

## 🚀 Schnellstart

**A. Showcase ausprobieren (ohne Konvertierung, etwa 3 Minuten)**
1. Lade `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` aus dem [neuesten Release](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) herunter und öffne die Datei, um sie in Minecraft zu importieren. Sie fügt zwei Verhaltenspakete und zwei Ressourcenpakete hinzu.
2. Erstelle eine Testwelt (eine flache Welt eignet sich am besten) und aktiviere **beide Verhaltenspakete**: *Block Video Player* und *Block Video Player (Image)*. Ihre Ressourcenpakete werden mit aktiviert. Cheats können aus bleiben.
3. Stell dich auf flachen, freien Boden (Block-Bildschirme **ersetzen die Blöcke an ihrem Platz**). Führe `/badapple:setup wall` und dann `/badapple:play screen` aus. Mit einem Kompass öffnest du die Fernbedienung.
4. Den MMD-Tanz und die anderen Demos findest du unten im Abschnitt [MMD-Tanz](#-mmd-tanz) und in [docs/curseforge/showcase.md](docs/curseforge/showcase.md).

Im Release gibt es auch kleinere Beispiele: `BlockVideoPlayer-sample-vX.Y.Z.mcaddon` (flach) und `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon` (3D-Hologramme). Sie haben je ein Verhaltenspaket und ein Ressourcenpaket; aktiviere beide. Ab v6.48.1 beginnen ihre Befehle mit `/bvpsample:` und `/bvpsample3d:` (zum Beispiel `/bvpsample:setup`, `/bvpsample3d:setup`), damit beide in einer Welt funktionieren.

Du kannst auch einen **Videobildschirm**-Block aus dem Kreativinventar (*Gegenstände*) platzieren und damit ohne Befehle ein Video auswählen und abspielen. Bis zu 16 Bildschirme können jeweils ein eigenes Video abspielen ([Bildschirmsystem](docs/SCREEN_SYSTEM.md), auf Japanisch).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="Von links: die Blöcke Projektor, Videobildschirm und Monitor" width="560">
  <br>
  <sub>Von links: die Blöcke Projektor, Videobildschirm und Monitor</sub>
</p>

**B. Eigenes Video im Browser konvertieren (ohne Installation, Beta)**
- Öffne den [Web-Konverter](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/), wähle Videos und klicke auf *.mcaddon erstellen*. Er läuft unter Windows, Mac, Linux, auf Chromebooks und Handys, und deine Videos verlassen nie den Browser.
- Bilder (stehende Blockkunst), Kameraaufnahmen, MagicaVoxel-Animationen (`.vox`) und MMD-Modelle mit Tanz (`.pmx` + `.vmd`) funktionieren auch. Nach dem Erstellen kannst du neben dem Original ansehen, wie es in Minecraft aussehen wird.
- Mit *Bearbeiten* kannst du ein Video vor dem Erstellen auf einer Zeitleiste kürzen, die Form des Bildschirms wählen und Untertitel schreiben.
- Er konvertiert nur auf der CPU, daher ist die Windows-App bei langen Videos schneller. Die Seite gibt es in 10 Sprachen, und sie zählt nur Seitenaufrufe und fertige Add-ons (GoatCounter, keine Cookies, keine Dateinamen oder Videos; du kannst das auf der Seite abschalten).

**C. Unter Windows konvertieren (schneller, mehr Optionen)**
1. Entpacke `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` aus dem [neuesten Release](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) und starte `BlockVideoPlayer.exe` (kein Python nötig). Zeigt Windows „Der Computer wurde durch Windows geschützt“ an, liegt das daran, dass die EXE nicht signiert ist: Prüfe zuerst den SHA-256-Wert (siehe unten). Stimmt er, wähle *Weitere Informationen* (More info) → *Trotzdem ausführen* (Run anyway). Stimmt er nicht, starte die Datei nicht.
2. FFmpeg ist im Zip enthalten (`ffmpeg.exe` neben der EXE), du musst also nichts weiter installieren. Versionen bis v6.44.0 brauchen FFmpeg separat: Führe `winget install Gyan.FFmpeg` aus.
3. Die Anleitung beim ersten Start prüft deinen PC (FFmpeg, GPU, Arbeitsspeicher, freier Speicherplatz, Minecraft), schlägt Einstellungen für dein Video vor und nennt dir die Befehle zum Abspielen. Ohne die Anleitung: *Videos hinzufügen* → *An Seitenverhältnis anpassen* → *.mcaddon erstellen*. Wenn die **geschätzte Wiedergabelast** *hoch* anzeigt, verringere die Größe oder die fps.
4. Wenn etwas schiefgeht, sieh dir die [bekannten Probleme](docs/KNOWN_ISSUES.md) an (auf Japanisch).

### Download prüfen (SHA-256)

Auf der Release-Seite steht bei jeder Datei ihr SHA-256-Wert, und er muss mit dem Wert übereinstimmen, den du berechnest:
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 MMD-Tanz

Ein MMD-Modell (`.pmx`) und ein Tanz (`.vmd` oder eine Motion-Capture-Datei `.bvh`) lassen sich auf drei Arten zeigen. Der Showcase-Download enthält alle drei, und jede wurde auf einem Windows-11-PC im Spiel abgespielt und aufgenommen.

| Darstellung | Was du siehst | Im Showcase ausprobieren |
|---|---|---|
| Blockfigur (Blockmodus) | Eine 56 Blöcke hohe Figur aus echten Blöcken tanzt zum Lied. Du kannst um sie herumgehen oder -fliegen. | `/badapple:setup` → `/badapple:play mmd` |
| Figur in der Glasvitrine (Bildmodus) | Eine glatte, texturierte Figur, die von Knochen bewegt wird, leicht genug für ein ganzes Lied. `mmdcamera` lässt die Kamera um sie kreisen; führe es erneut aus, um deine Sicht zurückzubekommen. | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| Gerendertes Video (Bildmodus) | Der Tanz, auf dem PC mit Schattierung und Konturen gezeichnet und auf einem Bildschirm abgespielt (854×480, 15 fps im Showcase). | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

Für den Showcase müssen **beide Verhaltenspakete** aktiviert sein (Blockmodus und Bildmodus).

**Selbst erstellen**
- **Windows-App**: Mit *MMD-Tanz hinzufügen* wählst du Modell, Tanz, Gesicht und Lippen, eine Kamera und ein Lied und danach eine beliebige der drei Darstellungen.
- **Web-Konverter**: erstellt die Blockfigur aus einem Modell (`.pmx` mit seinem Texturordner) und einem Tanz (`.vmd`).
- **Befehlszeile**: `convert_image_mode.py` (Figur in der Glasvitrine), `scripts/render_mmd.py` (gerendertes Video), `scripts/mmd_to_vox.py` (Blockfigur). Details in [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) (auf Japanisch).
- Verwende Modell, Tanz und Lied nur so, wie es die Bedingungen ihrer Urheber erlauben. Der Showcase verwendet Alicia Solid (ニコニ立体ちゃん, [Bedingungen](https://3d.nicovideo.jp/alicia/rule.html)), einen Tanz aus der CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu) und Musik, die für dieses Add-on gemacht wurde.

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="Aufnahme im Spiel: eine MMD-Figur mit glattem Netz tanzt auf einem roten Teppich" width="480">
  <br>
  <sub>Die Windows-App kann auch eine Figur mit glattem Netz erstellen (Bildmodus, Aufnahme im Spiel). Im Showcase ist sie nicht enthalten</sub>
</p>

## 🖼 Bildmodus

Der Bildmodus legt die Einzelbilder des Videos als Texturblätter im Ressourcenpaket ab und zeigt sie auf einer flachen Bildschirm-Entität. Der Client wechselt die Bilder, daher läuft das Video mit bis zu 30 fps und es werden keine Blöcke platziert. Erstelle es in der Windows-App oder im Web-Konverter mit *Das Bild-Add-On (Texturen) ebenfalls erstellen* oder mit `convert_image_mode.py` ([docs/IMAGE_MODE.md](docs/IMAGE_MODE.md), auf Japanisch). Es wurde auf einem Windows-11-PC im Spiel geprüft.

| | Blockmodus | Bildmodus |
|---|---|---|
| Aussehen | Echte Blöcke: flach, 3D, Trompe-l'oeil | Ein Video auf einem flachen Bildschirm |
| fps | Bis zu 20 | Bis zu 30 |
| Kosten | Das Platzieren von Blöcken belastet den Server | Braucht Texturspeicher |
| Länge | Lange Videos bleiben klein | Längere Videos brauchen mehr Speicher |
| Am besten für | Lange Videos, 3D, einen blockigen Look | Kurze Videos, die flüssig aussehen sollen |

Texturspeicher bei 30 fps (Breite × Höhe × 4 Byte × Bilder) im Vergleich zum Add-on-Budget (Tier 1 150 MB, Tier 2 225 MB, Tier 5 800 MB):

| Größe | 10 s | 30 s | 60 s |
|---|---|---|---|
| 64×36 | 2,6 MiB | 7,9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB (innerhalb von Tier 1) | 253 MiB (über Tier 2) |
| 512×288 | 169 MiB (über Tier 1) | 506 MiB | 1.013 MiB (über Tier 5) |

Der Ton wird in Stücken von 4 Sekunden abgespielt, daher kann es nach dem erneuten Öffnen einer Welt still bleiben, bis das nächste Stück beginnt. Die Fernbedienung des Bildmodus öffnest du mit einer **Uhr** (der Blockmodus nutzt einen Kompass). Bei langen Videos kannst du im Konverter wählen, ob Bildgröße, Flüssigkeit oder Länge erhalten bleiben soll.

## ✨ Funktionen

- 🧱 **Echte Blöcke**: 221 echte Blockfarben (Beton, Terrakotta, Wolle, Holz, Stämme, Stein, Erze und mehr), gemessen an den Texturen des Spiels. Jede Szene wählt ihre Farben automatisch.
- 🔊 **Ton, der synchron bleibt**, auch nach Pausieren und Springen.
- 🧊 **3D-Hologramme**, um die du herumgehen kannst: Relief, extrudierte oder abgerundete Figuren und MagicaVoxel-Animationen (`.vox`).
- 🪄 **Trompe-l'oeil**: eine für dein Auge gemalte Figur, die von jedem Standpunkt aus massiv wirkt (stimmt für einen Betrachter).
- 🕺 **MMD-Tänze** als Blockfigur, als Figur in der Glasvitrine oder als gerendertes Video.
- 🖼 **Bildmodus**: flüssiges Video als Texturen mit bis zu 30 fps.
- 📺 **Videobildschirm-Block**: Platziere bis zu 16 Bildschirme mit je eigenem Video, gesteuert am Bildschirm oder per Befehl. Der Bildmodus hat außerdem einen **Monitor**-Block, einen Gaming-Monitor in Schreibtischgröße, der Videos in seinem Rahmen abspielt.
- 🎚 **Redstone und Effekte**: Ein Videobildschirm kann abspielen, solange ein Redstone-Signal anliegt, den Raum in den Farben des Bildes beleuchten, Partikel abgeben und zu festen Zeiten im Video Befehle ausführen.
- 🎬 **Kino und Live-Bühne**: Baue mit einem Befehl einen Saal um einen Bildschirm oder erstelle eine Weltdatei (`.mcworld`), in der er schon steht.
- 🧭 **Fernbedienung**: Abspielen, Pause, Stopp, Springen, Lautstärke, nächstes und vorheriges Video, Videoliste.
- 🔓 **Keine Cheats und keine experimentellen Schalter**: Es wird nur die stabile Script API verwendet.
- 🌐 **10 Sprachen** im Add-on, in der Windows-App und im Web-Konverter.
- ⚡ **GPU-Konvertierung** auf NVIDIA (CUDA), AMD (ROCm / DirectML) und Intel (DirectML); die CPU funktioniert auch.

## ⌨ Befehle

Operatoren können diese Befehle verwenden (in einer Einzelspielerwelt bist das du). `badapple` und `badapple_img` sind die Präfixe des Showcase; die Beispiele verwenden `bvpsample` und `bvpsample3d`; deine eigenen Add-ons verwenden das Präfix, das du im Konverter festlegst.

**Blockmodus** (`/badapple:`)

| Befehl | Was er macht |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | Platziert den Bildschirm. `wall` stellt ihn wie einen Fernseher 3 Blöcke vor dir auf, `face` legt ihn in Blickrichtung auf den Boden, `ceiling` hängt ihn an die Decke über dir. Du siehst zuerst den Rahmen und bestätigst; `now` überspringt das. |
| `/badapple:start` | Spielt das ausgewählte Video von Anfang an ab |
| `/badapple:play <Video-ID>` | Spielt ein Video ab |
| `/badapple:stop` | Stoppt und leert den Bildschirm |
| `/badapple:list` | Listet die Videos auf |
| `/badapple:remote` | Öffnet die Fernbedienung (oder benutze einen Kompass) |
| `/badapple:guide` | Gibt dir das Anleitungsbuch (und einen Kompass, falls du keinen hast) |
| `/badapple:render auto\|rect\|list\|block` | Wählt, wie Blöcke platziert werden (Standard `auto`) |
| `/badapple:bench` | Misst die Platziergeschwindigkeit deines Geräts für `auto` |
| `/badapple:stats` | Zeigt die tatsächlichen fps, die Server-TPS und die Verzögerung der letzten Wiedergabe |
| `/badapple:film [speed] [seconds]` | Filmt den Bildschirm mit vorgegebenen Kamerafahrten; erneut ausführen zum Stoppen |
| `/badapple:subtitles [on\|off]` | Blendet Untertitel für dich ein oder aus (diesen Befehl kann jeder verwenden) |
| `/badapple:myvolume [0-100]` | Stellt ein, wie laut das Video für dich klingt (0 bis 100); ohne Wert zeigt er den aktuellen (diesen Befehl kann jeder verwenden) |
| `/badapple:quality auto\|low\|medium\|high\|off` | Passt die Wiedergabe an die Geräte in der Nähe an: `auto` (Standard) zeichnet das Bild seltener neu, wenn ein Handy oder eine Konsole mit wenig Speicher in der Nähe ist, `off` nie |
| `/badapple:stage cinema\|live [Video-ID]` | Baut vor dir ein Kino oder eine Live-Bühne mit einem Bildschirm, der das Video abspielt. Braucht offenen, ebenen Boden |
| `/badapple:sync` | Gleicht Ton und Bild für alle neu ab und zeigt die Server-TPS und wie weit das Bild zurücklag |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | Steuert Videobildschirm-Blöcke nach Nummer, den nächstgelegenen oder alle, auch aus Befehlsblöcken ([Bildschirmbefehle](docs/SCREEN_COMMANDS.md), auf Japanisch) |

**Bildmodus** (`/badapple_img:`)

| Befehl | Was er macht |
|---|---|
| `/badapple_img:setup [Video-ID] [face\|wall] [align]` | Platziert den Bildschirm |
| `/badapple_img:start` | Spielt von Anfang an ab |
| `/badapple_img:play <Video-ID>` | Spielt ein Video ab |
| `/badapple_img:pause` / `/badapple_img:resume` | Pausiert und setzt fort |
| `/badapple_img:stop` | Stoppt und blendet den Bildschirm aus |
| `/badapple_img:seek <Sekunden>` | Springt zu einer Zeit |
| `/badapple_img:volume <0-100>` | Stellt die Lautstärke ein |
| `/badapple_img:list` | Listet die Videos auf |
| `/badapple_img:remote` | Öffnet die Fernbedienung (oder benutze eine Uhr) |
| `/badapple_img:stats` | Zeigt den Wiedergabestatus |
| `/badapple_img:method a\|c` | Wechselt die Bildmethode (`a` ist der Standard) |
| `/badapple_img:mmdcamera` | Schaut aus der MMD-Kamera; erneut ausführen zum Stoppen |
| `/badapple_img:film [speed] [seconds]` | Filmt den Bildschirm mit vorgegebenen Kamerafahrten; erneut ausführen zum Stoppen |
| `/badapple_img:stage cinema\|live [Video-ID]` | Baut vor dir ein Kino oder eine Live-Bühne und spielt das Video auf dem Bildschirm, bis zu 64 Blöcke breit vergrößert. Braucht offenen, ebenen Boden |

Die alte Form `/scriptevent badapple:setup` funktioniert weiterhin, mit aktivierten Cheats.

## 💻 Voraussetzungen

- **Minecraft Bedrock 1.26.10 oder neuer** (Windows, Handys, Konsolen). Es wird nur die stabile Script API verwendet (`@minecraft/server` 2.6.0, `@minecraft/server-ui` 2.0.0), daher sind keine experimentellen Schalter nötig. Für 1.21.80 bis 1.26.0 erstelle das Add-on im Web-Konverter mit der *Minecraft-Version* 1.21.80–1.26.0 (Cheats und `/scriptevent` nötig).
- **Getestet** auf einem Windows-11-PC. Handys, Konsolen, Realms und Mehrspieler sind noch nicht getestet ([Kompatibilität](docs/COMPATIBILITY.md), auf Japanisch).
- **Windows-App**: Windows 10 oder 11. FFmpeg ist enthalten.
- **Web-Konverter**: ein aktueller Browser; nichts zu installieren.
- **Aus dem Quellcode**: Python 3.12 und FFmpeg (im PATH oder neben `video_player_gui.py`); die Befehlszeile läuft auch unter Linux.

## ❓ FAQ

- **Java Edition?** Nein, nur Bedrock.
- **Kann es eine Videodatei von meinem Gerät direkt im Spiel abspielen?** Nein. Konvertiere das Video zuerst und importiere dann das Add-on.
- **Ruckeln, oder das Bild hinkt dem Ton hinterher?** Verringere die Größe oder die fps und prüfe `/badapple:stats`. Mehr in den [bekannten Problemen](docs/KNOWN_ISSUES.md) (auf Japanisch).
- **Der Bildschirm ist nicht erschienen?** Aktiviere sowohl das Verhaltenspaket als auch das Ressourcenpaket (beim Showcase beide Verhaltenspakete) und führe `setup` auf flachem, freiem Boden aus.
- **Die GPU wird nicht genutzt?** Sieh dir die Zeile `Conversion device:` im Protokoll an (in der deutschen Oberfläche *Konvertierungsgerät:*). DirectML braucht Python 3.12.

## 🧪 Für Entwickler

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- Wie Konverter und Add-on zusammenspielen: [ARCHITECTURE.md](ARCHITECTURE.md). Designentscheidungen: [DECISIONS.md](DECISIONS.md).
- Was automatisch getestet und was im Spiel geprüft wurde: [docs/TESTING.md](docs/TESTING.md). Releases: [docs/RELEASING.md](docs/RELEASING.md).
- Die Roadmap, Benchmarks, alle Befehlszeilenoptionen und die Versionsgeschichte stehen in der [japanischen README](README.ja.md). Änderungen pro Version: [CHANGELOG.md](CHANGELOG.md).

## 📜 Danksagungen und Lizenz

- MIT-Lizenz ([LICENSE](LICENSE)).
- Du darfst die Add-ons, die du erstellst, weitergeben, wenn du das Video verwenden darfst. Lass die `LICENSE.txt`-Dateien darin.
- Wenn du eine geänderte Version des Players oder des Konverters veröffentlichst, gib ihr bitte einen eigenen Namen statt „Block & Image Video Player“, damit man sie unterscheiden kann.
- Die Windows-App enthält FFmpeg (GPLv3, der Build von gyan.dev). Die Lizenz und wo es den Quellcode gibt, stehen in `ffmpeg-license/` neben der EXE; der FFmpeg-Quellcode hängt am Release.
- Vorschauaufnahmen: [docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md), [docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) und [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md).
- MMD im Showcase: Alicia Solid (ニコニ立体ちゃん, [Bedingungen](https://3d.nicovideo.jp/alicia/rule.html)); das Add-on enthält nur das, was aus dem Modell erstellt wurde, nicht die Modelldatei selbst. Tanz: die CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu).
