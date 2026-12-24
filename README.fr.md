# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- Sélecteur de langue (identique sur chaque page README ; tests/test_readme_languages.py) -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <b>Français</b> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**Des vidéos dans Minecraft Bedrock, en vrais blocs ou en textures fluides à 30 fps, avec le son synchronisé.** Un seul outil crée les deux sortes d'add-ons : le *mode blocs* dessine la vidéo avec de vrais blocs (écrans plats, hologrammes 3D dont on peut faire le tour, une danseuse en trompe-l'œil), et le *mode image* la lit en textures sur un écran. Il peut aussi transformer un modèle MMD et sa danse en une figurine qui danse.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="À gauche : la vidéo d'origine, à droite : la même vidéo en 128×72 blocs Minecraft" width="800">
  <br>
  <sub>À gauche : la vidéo d'origine. À droite : la même vidéo convertie en 128×72 blocs, reconstruite avec les règles du jeu</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="Enregistrement en jeu : le cinéma vu de l'extérieur, puis son écran vu depuis les sièges" width="420">
  <img src="docs/images/v6.48/live.gif" alt="Enregistrement en jeu : la scène de concert en plein air, avec ses arches lumineuses, lit une vidéo MMD" width="420">
  <br>
  <sub><b>Un cinéma ou une scène de concert en plein air avec une seule commande</b> (enregistrements en jeu, Windows 11, Minecraft 1.26.71) : <code>/badapple_img:stage cinema</code> et <code>/badapple_img:stage live</code> construisent la salle autour de l'écran, lisent votre vidéo et vous amènent à une place</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="Enregistrement en jeu : un bloc Projecteur affiche sur un mur une vidéo faite de blocs" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="Le bloc Moniteur posé sur un bureau lit des images réelles" width="420">
  <br>
  <sub><b>Blocs Projecteur et Moniteur</b> (enregistrés en jeu) : le Projecteur affiche une vidéo faite de blocs sur le mur qui lui fait face, et le Moniteur lit des vidéos sur un bureau (mode image). Le mur, le bureau et le décor ont été construits pour les images</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="Enregistrement en jeu : une danse MMD sous forme de figurine en vrais blocs" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="Enregistrement en jeu : une figurine MMD dans une vitrine, avec la caméra qui tourne autour" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="Enregistrement en jeu : une vidéo MMD rendue avec ombrage et contours" height="200">
  <br>
  <sub><b>Une danse MMD, trois façons</b> (enregistrements en jeu, Windows 11, Minecraft 1.26.65) : une figurine en vrais blocs, une figurine en vitrine avec une caméra qui tourne autour, et une vidéo rendue. Les trois sont dans le téléchargement showcase</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="Enregistrement en jeu : une danseuse peinte sur le sol et les murs pour l'œil du joueur" width="640">
  <br>
  <sub><b>Trompe-l'œil qui dépend du point de vue</b> (enregistrement en jeu) : la danseuse n'est pas construite en blocs. Elle est peinte sur le sol et les murs exactement comme votre œil la voit, et repeinte à mesure que vous marchez</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="Images de montagne : original, mode blocs et mode image" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="Images de feu : original, mode blocs et mode image" width="420">
  <br>
  <sub>Original, mode blocs (128×72, 20 fps) et mode image (256×144, 30 fps), enregistrés en jeu. Images de Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">crédits et licences</a>)</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="Hologramme 3D : une silhouette arrondie, gonflée" height="200">
  <img src="docs/images/hologram_relief.gif" alt="Hologramme 3D : la luminosité transformée en profondeur" height="200">
  <br>
  <sub>Des hologrammes 3D dont vous pouvez faire le tour : une silhouette gonflée et un relief</sub>
</p>

> Tout ce projet (convertisseur, scripts de l'add-on, interface graphique et ces pages README) a été conçu et écrit par une IA. Les traductions de cette page ont été faites par une IA et n'ont pas été relues par des locuteurs natifs.

## 🚀 Démarrage rapide

**A. Essayer le showcase (sans conversion, environ 3 minutes)**
1. Téléchargez `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` depuis la [dernière version](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) et ouvrez-le pour l'importer dans Minecraft. Il ajoute deux packs de comportement et deux packs de ressources.
2. Créez un monde de test (un monde plat est idéal) et activez **les deux packs de comportement** : *Block Video Player* et *Block Video Player (Image)*. Leurs packs de ressources sont activés avec eux. Les commandes de triche peuvent rester désactivées.
3. Placez-vous sur un terrain plat et dégagé (les écrans en blocs **remplacent les blocs là où ils se placent**). Exécutez `/badapple:setup wall`, puis `/badapple:play screen`. Utilisez une boussole pour ouvrir la télécommande.
4. La danse MMD et les autres démos se trouvent plus bas, dans la section [Danse MMD](#-danse-mmd), et dans [docs/curseforge/showcase.md](docs/curseforge/showcase.md).

La version contient aussi des exemples plus petits : `BlockVideoPlayer-sample-vX.Y.Z.mcaddon` (plat) et `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon` (hologrammes 3D). Ils ont un pack de comportement et un pack de ressources ; activez les deux. Depuis la v6.48.1, leurs commandes commencent par `/bvpsample:` et `/bvpsample3d:` (par exemple `/bvpsample:setup`, `/bvpsample3d:setup`), pour que les deux fonctionnent dans un même monde.

Vous pouvez aussi placer un bloc **Écran vidéo** depuis l'inventaire créatif (*Objets*) et vous en servir pour choisir et lire une vidéo sans commandes. Jusqu'à 16 écrans peuvent lire chacun leur propre vidéo ([système d'écrans](docs/SCREEN_SYSTEM.md), en japonais).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="De gauche à droite : les blocs Projecteur, Écran vidéo et Moniteur" width="560">
  <br>
  <sub>De gauche à droite : les blocs Projecteur, Écran vidéo et Moniteur</sub>
</p>

**B. Convertir votre propre vidéo dans le navigateur (sans installation, bêta)**
- Ouvrez le [convertisseur web](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/), choisissez des vidéos et cliquez sur *Créer le .mcaddon*. Il fonctionne sous Windows, Mac, Linux, sur Chromebook et sur téléphone, et vos vidéos ne quittent jamais le navigateur.
- Les images (pixel art en blocs fixe), les clips de la caméra, les animations MagicaVoxel (`.vox`) et les modèles MMD avec une danse (`.pmx` + `.vmd`) fonctionnent aussi. Après la création, vous pouvez prévisualiser le rendu dans Minecraft à côté de l'original.
- *Modifier* permet, avant la création, de couper une vidéo sur une frise, de choisir la forme de l'écran et d'écrire des sous-titres.
- Il convertit uniquement sur le CPU, donc l'application Windows est plus rapide pour les longues vidéos. La page existe en 10 langues et ne compte que les ouvertures de page et les add-ons terminés (GoatCounter, sans cookies, sans noms de fichiers ni vidéos ; vous pouvez le désactiver sur la page).

**C. Convertir sous Windows (plus rapide, plus d'options)**
1. Décompressez `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` depuis la [dernière version](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) et lancez `BlockVideoPlayer.exe` (pas besoin de Python). Si Windows affiche « Windows a protégé votre ordinateur », c'est parce que l'EXE n'a pas de signature de code : vérifiez d'abord son SHA-256 (voir plus bas). S'il correspond, choisissez *Informations complémentaires* (More info) → *Exécuter quand même* (Run anyway). Sinon, ne le lancez pas.
2. FFmpeg est inclus dans le zip (`ffmpeg.exe` à côté de l'EXE) : rien d'autre à installer. Les versions jusqu'à v6.44.0 demandent de l'installer à part : exécutez `winget install Gyan.FFmpeg`.
3. Le guide du premier lancement vérifie votre PC (FFmpeg, GPU, mémoire, espace libre, Minecraft), propose des réglages pour votre vidéo et vous indique les commandes pour la lire. Sans le guide : *Ajouter des vidéos* → *Adapter au format de la vidéo* → *Créer le .mcaddon*. Si la **charge de lecture estimée** indique *élevée*, réduisez la taille ou les fps.
4. En cas de problème, consultez les [problèmes connus](docs/KNOWN_ISSUES.md) (en japonais).

### Vérifier votre téléchargement (SHA-256)

Chaque fichier de la page de la version affiche son SHA-256, et cette valeur doit correspondre à celle que vous calculez :
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 Danse MMD

Un modèle MMD (`.pmx`) et une danse (`.vmd`, ou une capture de mouvement `.bvh`) peuvent être présentés de trois façons. Le téléchargement showcase contient les trois, et chacune a été lue et enregistrée en jeu sur un PC Windows 11.

| Présentation | Ce que vous voyez | À essayer dans le showcase |
|---|---|---|
| Figurine en blocs (mode blocs) | Une figurine de 56 blocs de haut, faite de vrais blocs, danse sur la chanson. Vous pouvez marcher ou voler autour. | `/badapple:setup` → `/badapple:play mmd` |
| Figurine en vitrine (mode image) | Une figurine lisse et texturée, animée par des os, assez légère pour une chanson entière. `mmdcamera` fait tourner la caméra autour d'elle ; relancez la commande pour retrouver votre vue. | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| Vidéo rendue (mode image) | La danse dessinée sur le PC avec ombrage et contours, lue sur un écran (854×480, 15 fps dans le showcase). | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

Le showcase nécessite d'activer **les deux packs de comportement** (mode blocs et mode image).

**Créer la vôtre**
- **Application Windows** : *Ajouter une danse MMD* vous laisse choisir le modèle, la danse, le visage et les lèvres, une caméra et une chanson, puis n'importe laquelle des trois présentations.
- **Convertisseur web** : crée la figurine en blocs à partir d'un modèle (`.pmx` avec son dossier de textures) et d'une danse (`.vmd`).
- **Ligne de commande** : `convert_image_mode.py` (figurine en vitrine), `scripts/render_mmd.py` (vidéo rendue), `scripts/mmd_to_vox.py` (figurine en blocs). Détails dans [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) (en japonais).
- N'utilisez un modèle, une danse et une chanson que dans la limite des conditions de leurs auteurs. Le showcase utilise Alicia Solid (ニコニ立体ちゃん, [conditions](https://3d.nicovideo.jp/alicia/rule.html)), une danse de la CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu) et une musique créée pour cet add-on.

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="Enregistrement en jeu : une figurine MMD au maillage lisse danse sur un tapis rouge" width="480">
  <br>
  <sub>L'application Windows peut aussi créer une figurine au maillage lisse (mode image, enregistrement en jeu). Elle n'est pas dans le showcase</sub>
</p>

## 🖼 Mode image

Le mode image place les images de la vidéo dans le pack de ressources sous forme de planches de textures et les affiche sur une entité écran plate. C'est le client qui change d'image, donc la vidéo est lue jusqu'à 30 fps et aucun bloc n'est placé. Créez-le avec *Crée aussi l'add-on d'images (textures)* dans l'application Windows ou le convertisseur web, ou avec `convert_image_mode.py` ([docs/IMAGE_MODE.md](docs/IMAGE_MODE.md), en japonais). Il a été vérifié en jeu sur un PC Windows 11.

| | Mode blocs | Mode image |
|---|---|---|
| Apparence | De vrais blocs : plat, 3D, trompe-l'œil | Une vidéo sur un écran plat |
| fps | Jusqu'à 20 | Jusqu'à 30 |
| Coût | Placer des blocs charge le serveur | Utilise la mémoire des textures |
| Durée | Les longues vidéos restent légères | Les vidéos plus longues demandent plus de mémoire |
| Idéal pour | Longues vidéos, 3D, un look en blocs | Vidéos courtes qui doivent paraître fluides |

Mémoire des textures à 30 fps (largeur × hauteur × 4 octets × images) comparée au budget de l'add-on (Tier 1 150 Mo, Tier 2 225 Mo, Tier 5 800 Mo) :

| Taille | 10 s | 30 s | 60 s |
|---|---|---|---|
| 64×36 | 2,6 Mio | 7,9 Mio | 16 Mio |
| 128×72 | 11 Mio | 32 Mio | 63 Mio |
| 256×144 | 42 Mio | 127 Mio (dans le Tier 1) | 253 Mio (au-delà du Tier 2) |
| 512×288 | 169 Mio (au-delà du Tier 1) | 506 Mio | 1 013 Mio (au-delà du Tier 5) |

Le son est lu par morceaux de 4 secondes, donc après la réouverture d'un monde, il peut y avoir un silence jusqu'au début du morceau suivant. La télécommande du mode image s'ouvre avec une **horloge** (le mode blocs utilise une boussole). Pour les longues vidéos, le convertisseur vous laisse choisir de privilégier la taille de l'image, la fluidité ou la durée.

## ✨ Fonctionnalités

- 🧱 **De vrais blocs** : 221 couleurs de vrais blocs (béton, terre cuite, laine, bois, bûches, pierre, minerais et plus), mesurées sur les textures du jeu. Chaque scène choisit ses couleurs automatiquement.
- 🔊 **Un son qui reste synchronisé**, même après une pause ou un saut dans la vidéo.
- 🧊 **Des hologrammes 3D** dont vous pouvez faire le tour : relief, figures extrudées ou arrondies, et animations MagicaVoxel (`.vox`).
- 🪄 **Trompe-l'œil** : une figure peinte pour votre œil, qui paraît pleine d'où que vous la regardiez (exact pour un seul spectateur).
- 🕺 **Danses MMD** en figurine en blocs, en figurine en vitrine ou en vidéo rendue.
- 🖼 **Mode image** : une vidéo fluide en textures jusqu'à 30 fps.
- 📺 **Bloc Écran vidéo** : placez jusqu'à 16 écrans, chacun avec sa propre vidéo, contrôlés depuis l'écran ou par commandes. Le mode image a aussi un bloc **Moniteur**, un écran de PC gaming qui lit les vidéos dans son cadre.
- 🎚 **Redstone et effets** : un Écran vidéo peut jouer tant qu'il reçoit un signal de redstone, éclairer la pièce aux couleurs de l'image, émettre des particules et lancer des commandes à des moments précis de la vidéo.
- 🎬 **Cinéma et scène de concert** : construisez une salle autour d'un écran avec une seule commande, ou créez un fichier de monde (`.mcworld`) qui en contient déjà une.
- 🧭 **Télécommande** : lecture, pause, arrêt, déplacement dans la vidéo, volume, vidéo suivante et précédente, liste des vidéos.
- 🔓 **Ni triche ni options expérimentales** : seule l'API Script stable est utilisée.
- 🌐 **10 langues** dans l'add-on, l'application Windows et le convertisseur web.
- ⚡ **Conversion sur GPU** avec NVIDIA (CUDA), AMD (ROCm / DirectML) et Intel (DirectML) ; le CPU fonctionne aussi.

## ⌨ Commandes

Les opérateurs peuvent utiliser ces commandes (dans un monde solo, c'est vous). `badapple` et `badapple_img` sont les préfixes du showcase ; les exemples utilisent `bvpsample` et `bvpsample3d` ; vos propres add-ons utilisent le préfixe que vous définissez dans le convertisseur.

**Mode blocs** (`/badapple:`)

| Commande | Ce qu'elle fait |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | Place l'écran. `wall` le dresse comme une télé à 3 blocs devant vous, `face` le pose au sol dans la direction où vous regardez, `ceiling` le place au plafond au-dessus de vous. Vous voyez d'abord le cadre et confirmez ; `now` saute cette étape. |
| `/badapple:start` | Lit la vidéo sélectionnée depuis le début |
| `/badapple:play <ID de vidéo>` | Lit une vidéo |
| `/badapple:stop` | Arrête et vide l'écran |
| `/badapple:list` | Liste les vidéos |
| `/badapple:remote` | Ouvre la télécommande (ou utilisez une boussole) |
| `/badapple:guide` | Donne le livre d'instructions (et une boussole si vous n'en avez pas) |
| `/badapple:render auto\|rect\|list\|block` | Choisit la façon de placer les blocs (`auto` par défaut) |
| `/badapple:bench` | Mesure la vitesse de placement de votre appareil pour `auto` |
| `/badapple:stats` | Affiche les fps réels, les TPS du serveur et le retard de la dernière lecture |
| `/badapple:film [speed] [seconds]` | Filme l'écran avec des mouvements de caméra prédéfinis ; relancez pour arrêter |
| `/badapple:subtitles [on\|off]` | Affiche ou masque les sous-titres pour vous (tout le monde peut utiliser celle-ci) |
| `/badapple:myvolume [0-100]` | Règle le volume de la vidéo pour vous seul, de 0 à 100 ; sans valeur, affiche le réglage actuel (tout le monde peut utiliser celle-ci) |
| `/badapple:quality auto\|low\|medium\|high\|off` | Adapte la lecture aux appareils proches : `auto` (par défaut) redessine l'image moins souvent si un téléphone ou une console avec peu de mémoire est à proximité, `off` jamais |
| `/badapple:stage cinema\|live [ID de vidéo]` | Construit devant vous un cinéma ou une scène de concert, avec un écran qui joue la vidéo. Il faut un terrain plat et dégagé |
| `/badapple:sync` | Recale le son et l'image pour tout le monde, et affiche les TPS du serveur et le retard qu'avait l'image |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | Contrôlent les blocs Écran vidéo par numéro, le plus proche ou tous, aussi depuis des blocs de commande ([commandes des écrans](docs/SCREEN_COMMANDS.md), en japonais) |

**Mode image** (`/badapple_img:`)

| Commande | Ce qu'elle fait |
|---|---|
| `/badapple_img:setup [ID de vidéo] [face\|wall] [align]` | Place l'écran |
| `/badapple_img:start` | Lit depuis le début |
| `/badapple_img:play <ID de vidéo>` | Lit une vidéo |
| `/badapple_img:pause` / `/badapple_img:resume` | Met en pause et reprend |
| `/badapple_img:stop` | Arrête et masque l'écran |
| `/badapple_img:seek <secondes>` | Va à un moment précis |
| `/badapple_img:volume <0-100>` | Règle le volume |
| `/badapple_img:list` | Liste les vidéos |
| `/badapple_img:remote` | Ouvre la télécommande (ou utilisez une horloge) |
| `/badapple_img:stats` | Affiche l'état de la lecture |
| `/badapple_img:method a\|c` | Change la méthode d'affichage des images (`a` par défaut) |
| `/badapple_img:mmdcamera` | Regarde depuis la caméra MMD ; relancez pour arrêter |
| `/badapple_img:film [speed] [seconds]` | Filme l'écran avec des mouvements de caméra prédéfinis ; relancez pour arrêter |
| `/badapple_img:stage cinema\|live [ID de vidéo]` | Construit devant vous un cinéma ou une scène de concert et lit la vidéo sur son écran, agrandie jusqu'à 64 blocs de large. Il faut un terrain plat et dégagé |

L'ancienne forme `/scriptevent badapple:setup` fonctionne toujours, avec les commandes de triche activées.

## 💻 Configuration requise

- **Minecraft Bedrock 1.26.10 ou plus récent** (Windows, téléphones, consoles). Seule l'API Script stable est utilisée (`@minecraft/server` 2.6.0, `@minecraft/server-ui` 2.0.0), donc aucune option expérimentale n'est nécessaire. Pour les versions 1.21.80 à 1.26.0, créez l'add-on dans le convertisseur web avec la *Version de Minecraft* réglée sur 1.21.80–1.26.0 (commandes de triche et `/scriptevent` requis).
- **Testé** sur un seul PC Windows 11. Les téléphones, les consoles, Realms et le multijoueur ne sont pas encore testés ([compatibilité](docs/COMPATIBILITY.md), en japonais).
- **Application Windows** : Windows 10 ou 11. FFmpeg est inclus.
- **Convertisseur web** : un navigateur récent ; rien à installer.
- **Depuis les sources** : Python 3.12 et FFmpeg (dans le PATH ou à côté de `video_player_gui.py`) ; la ligne de commande fonctionne aussi sous Linux.

## ❓ FAQ

- **Java Edition ?** Non, Bedrock uniquement.
- **Peut-il lire dans le jeu un fichier vidéo de mon appareil ?** Non. Convertissez d'abord la vidéo, puis importez l'add-on.
- **Ça saccade, ou l'image prend du retard sur le son ?** Réduisez la taille ou les fps, et vérifiez `/badapple:stats`. Plus d'infos dans les [problèmes connus](docs/KNOWN_ISSUES.md) (en japonais).
- **L'écran n'est pas apparu ?** Activez à la fois le pack de comportement et le pack de ressources (pour le showcase, les deux packs de comportement), et exécutez `setup` sur un terrain plat et dégagé.
- **Le GPU n'est pas utilisé ?** Regardez la ligne `Conversion device:` dans le journal (dans l'interface en français : *Périphérique de conversion :*). DirectML nécessite Python 3.12.

## 🧪 Pour les développeurs

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- Comment le convertisseur et l'add-on s'articulent : [ARCHITECTURE.md](ARCHITECTURE.md). Choix de conception : [DECISIONS.md](DECISIONS.md).
- Ce qui est testé automatiquement et ce qui a été vérifié en jeu : [docs/TESTING.md](docs/TESTING.md). Publication des versions : [docs/RELEASING.md](docs/RELEASING.md).
- La feuille de route, les mesures de performance, toutes les options de la ligne de commande et l'historique des versions se trouvent dans le [README japonais](README.ja.md). Changements par version : [CHANGELOG.md](CHANGELOG.md).

## 📜 Crédits et licence

- Licence MIT ([LICENSE](LICENSE)).
- Vous pouvez partager les add-ons que vous créez si vous avez le droit d'utiliser la vidéo. Laissez-y les fichiers `LICENSE.txt`.
- Si vous publiez une version modifiée du lecteur ou du convertisseur, merci de lui donner son propre nom au lieu de « Block & Image Video Player », pour qu'on puisse les distinguer.
- L'application Windows inclut FFmpeg (GPLv3, la version de gyan.dev). Sa licence et l'endroit où obtenir le code source sont dans `ffmpeg-license/` à côté de l'EXE ; le code source de FFmpeg est joint à la release.
- Images d'aperçu : [docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md), [docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) et [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md).
- MMD du showcase : Alicia Solid (ニコニ立体ちゃん, [conditions](https://3d.nicovideo.jp/alicia/rule.html)) ; l'add-on contient seulement ce qui a été créé à partir du modèle, pas le fichier du modèle. Danse : la CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu).
