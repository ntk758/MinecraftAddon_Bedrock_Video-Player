# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- Seletor de idioma (o mesmo em todas as páginas README; tests/test_readme_languages.py) -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <b>Português</b> ·
  <a href="README.ru.md">Русский</a>
</p>

**Vídeos no Minecraft Bedrock, com blocos de verdade ou como texturas suaves a 30 fps, com som sincronizado.** Uma única ferramenta cria os dois tipos de add-on: o *modo blocos* desenha o vídeo com blocos reais (telas planas, hologramas 3D que você pode rodear e uma dançarina em trompe-l'oeil), e o *modo imagem* reproduz o vídeo como texturas em uma tela. Ela também transforma um modelo MMD e sua dança em uma figura que dança.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="Esquerda: vídeo original; direita: o mesmo vídeo em 128×72 blocos do Minecraft" width="800">
  <br>
  <sub>Esquerda: o vídeo original. Direita: o mesmo vídeo convertido em 128×72 blocos e reconstruído com as regras do jogo</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="Gravação no jogo: o cinema por fora e depois a tela vista das poltronas" width="420">
  <img src="docs/images/v6.48/live.gif" alt="Gravação no jogo: o palco ao vivo ao ar livre, com arcos iluminados, reproduz um vídeo MMD" width="420">
  <br>
  <sub><b>Um cinema ou um palco ao vivo ao ar livre com um só comando</b> (gravações no jogo, Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> e <code>/badapple_img:stage live</code> constroem o espaço em volta da tela, reproduzem o seu vídeo e levam você até um assento</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="Gravação no jogo: um bloco Projetor mostra na parede um vídeo feito de blocos" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="O bloco Monitor em uma mesa reproduz imagens reais" width="420">
  <br>
  <sub><b>Blocos Projetor e Monitor</b> (gravados no jogo): o Projetor coloca um vídeo feito de blocos na parede para a qual aponta, e o Monitor reproduz vídeos em uma mesa (modo imagem). A parede, a mesa e o cenário foram construídos para as imagens</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="Gravação no jogo: uma dança MMD como figura de blocos reais" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="Gravação no jogo: uma figura MMD em uma vitrine com a câmera orbital" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="Gravação no jogo: um vídeo MMD renderizado com sombreamento e contornos" height="200">
  <br>
  <sub><b>Uma dança MMD, três formas</b> (gravações no jogo, Windows 11, Minecraft 1.26.65): uma figura de blocos reais, uma figura na vitrine com câmera orbital e um vídeo renderizado. As três estão no download showcase</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="Gravação no jogo: uma dançarina pintada no chão e nas paredes para o olho do jogador" width="640">
  <br>
  <sub><b>Trompe-l'oeil que depende do ponto de vista</b> (gravação no jogo): a dançarina não é construída com blocos. Ela é pintada no chão e nas paredes exatamente como o seu olho a vê, e é repintada enquanto você anda</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="Imagens de montanha: original, modo blocos e modo imagem" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="Imagens de fogo: original, modo blocos e modo imagem" width="420">
  <br>
  <sub>Original, modo blocos (128×72, 20 fps) e modo imagem (256×144, 30 fps), gravados no jogo. Imagens do Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">créditos e licenças</a>)</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="Holograma 3D: uma silhueta arredondada e inflada" height="200">
  <img src="docs/images/hologram_relief.gif" alt="Holograma 3D: o brilho transformado em profundidade" height="200">
  <br>
  <sub>Hologramas 3D que você pode rodear a pé: uma silhueta inflada e um relevo</sub>
</p>

> Todo este projeto (conversor, scripts do add-on, interface gráfica e estas páginas README) foi projetado e escrito por IA. As traduções desta página também foram feitas por IA e não foram revisadas por falantes nativos.

## 🚀 Início rápido

**A. Experimente o showcase (sem conversão, cerca de 3 minutos)**
1. Baixe `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon` da [versão mais recente](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) e abra o arquivo para importá-lo no Minecraft. Ele adiciona dois pacotes de comportamento e dois pacotes de recursos.
2. Crie um mundo de teste (superplano funciona melhor) e ative **os dois pacotes de comportamento**: *Block Video Player* e *Block Video Player (Image)*. Os pacotes de recursos vêm junto com eles. As trapaças podem ficar desativadas.
3. Fique em um terreno plano e aberto (as telas de blocos **substituem os blocos onde são colocadas**). Execute `/badapple:setup wall` e depois `/badapple:play screen`. Use uma bússola para abrir o controle.
4. A dança MMD e as outras demonstrações estão na seção [Dança MMD](#-dança-mmd) abaixo e em [docs/curseforge/showcase.md](docs/curseforge/showcase.md).

A versão também traz amostras menores: `BlockVideoPlayer-sample-vX.Y.Z.mcaddon` (plana) e `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon` (hologramas 3D). Elas têm um pacote de comportamento e um pacote de recursos; ative os dois. Desde a v6.48.1, os comandos delas começam com `/bvpsample:` e `/bvpsample3d:` (por exemplo, `/bvpsample:setup`, `/bvpsample3d:setup`), para que as duas funcionem no mesmo mundo.

Você também pode colocar um bloco **Tela de vídeo** pelo inventário do modo criativo (*Itens*) e usá-lo para escolher e reproduzir um vídeo sem comandos. Até 16 telas podem reproduzir cada uma o seu próprio vídeo ([Screen System](docs/SCREEN_SYSTEM.md), em japonês).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="Da esquerda para a direita: os blocos Projetor, Tela de vídeo e Monitor" width="560">
  <br>
  <sub>Da esquerda para a direita: os blocos Projetor, Tela de vídeo e Monitor</sub>
</p>

**B. Converta o seu próprio vídeo no navegador (sem instalar nada, beta)**
- Abra o [conversor web](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/), escolha os vídeos e clique em *Criar .mcaddon*. Funciona no Windows, Mac, Linux, Chromebook e celulares, e os seus vídeos nunca saem do navegador.
- Imagens (arte de blocos estática), clipes de câmera, animações do MagicaVoxel (`.vox`) e modelos MMD com uma dança (`.pmx` + `.vmd`) também funcionam. Depois de criar o add-on, você pode ver uma prévia de como ele vai ficar no Minecraft ao lado do original.
- Em *Editar* você pode, antes de criar o add-on, cortar um vídeo em uma linha do tempo, escolher o formato da tela e escrever legendas.
- A conversão usa só a CPU, então o app para Windows é mais rápido para vídeos longos. A página está em 10 idiomas e conta apenas as aberturas da página e os add-ons concluídos (GoatCounter, sem cookies, sem nomes de arquivos nem vídeos; dá para desativar na própria página).

**C. Converta no Windows (mais rápido, mais opções)**
1. Descompacte `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` da [versão mais recente](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest) e execute `BlockVideoPlayer.exe` (não precisa de Python). Se o Windows mostrar "O Windows protegeu o computador", é porque o EXE não tem assinatura de código: confira primeiro o SHA-256 (abaixo). Se for igual, escolha *Mais informações* (More info) → *Executar assim mesmo* (Run anyway). Se for diferente, não execute.
2. O FFmpeg vem no zip (`ffmpeg.exe` ao lado do EXE), então não há mais nada para instalar. Versões até a v6.44.0 precisam dele à parte: execute `winget install Gyan.FFmpeg`.
3. O guia da primeira execução verifica o seu PC (FFmpeg, GPU, memória, espaço livre, Minecraft), sugere configurações para o seu vídeo e mostra os comandos para reproduzi-lo. Sem o guia: *Adicionar vídeos* → *Ajustar à proporção do vídeo* → *Criar .mcaddon*. Se a **carga estimada** indicar *pesada*, reduza o tamanho ou o fps.
4. Se algo der errado, veja os [problemas conhecidos](docs/KNOWN_ISSUES.md) (em japonês).

### Verifique o seu download (SHA-256)

Cada arquivo na página da versão mostra o seu SHA-256, e o valor precisa ser igual ao que você calcular:
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 Dança MMD

Um modelo MMD (`.pmx`) e uma dança (`.vmd`, ou uma captura de movimento `.bvh`) podem ser mostrados de três formas. O download showcase traz as três, e cada uma foi reproduzida e gravada no jogo em um PC com Windows 11.

| Forma | O que você vê | Experimente no showcase |
|---|---|---|
| Figura de blocos (modo blocos) | Uma figura de 56 blocos de altura feita de blocos reais dança ao som da música. Você pode andar ou voar em volta dela. | `/badapple:setup` → `/badapple:play mmd` |
| Figura na vitrine (modo imagem) | Uma figura suave com texturas, movida por ossos, leve o bastante para uma música inteira. `mmdcamera` gira a câmera em volta dela; execute de novo para voltar à sua visão. | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| Vídeo renderizado (modo imagem) | A dança desenhada no PC com sombreamento e contornos, reproduzida em uma tela (854×480, 15 fps no showcase). | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

O showcase precisa dos **dois pacotes de comportamento** ativados (modo blocos e modo imagem).

**Crie o seu**
- **App para Windows**: *Adicionar uma dança MMD* permite escolher o modelo, a dança, o rosto e os lábios, uma câmera e uma música, e depois qualquer uma das três formas.
- **Conversor web**: cria a figura de blocos a partir de um modelo (`.pmx` com a pasta de texturas) e de uma dança (`.vmd`).
- **Linha de comando**: `convert_image_mode.py` (figura na vitrine), `scripts/render_mmd.py` (vídeo renderizado), `scripts/mmd_to_vox.py` (figura de blocos). Detalhes em [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md) (em japonês).
- Use um modelo, uma dança e uma música somente como os termos dos seus autores permitirem. O showcase usa Alicia Solid (ニコニ立体ちゃん, [termos](https://3d.nicovideo.jp/alicia/rule.html)), uma dança do CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu) e uma música feita para este add-on.

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="Gravação no jogo: uma figura MMD com malha suave dança em um tapete vermelho" width="480">
  <br>
  <sub>O aplicativo do Windows também pode criar uma figura com malha suave (modo imagem, gravação no jogo). Ela não vem no showcase</sub>
</p>

## 🖼 Modo imagem

O modo imagem coloca os quadros do vídeo no pacote de recursos como folhas de textura e os mostra em uma entidade de tela plana. Quem troca os quadros é o cliente, então ele roda a até 30 fps e não coloca blocos. Crie com *Também cria o add-on de imagens* no app para Windows ou no conversor web, ou com `convert_image_mode.py` ([docs/IMAGE_MODE.md](docs/IMAGE_MODE.md), em japonês). Foi verificado no jogo em um PC com Windows 11.

| | Modo blocos | Modo imagem |
|---|---|---|
| Aparência | Blocos reais: plano, 3D, trompe-l'oeil | Um vídeo em uma tela plana |
| fps | Até 20 | Até 30 |
| Custo | Colocar blocos pesa no servidor | Usa memória de textura |
| Duração | Vídeos longos continuam pequenos | Vídeos mais longos precisam de mais memória |
| Melhor para | Vídeos longos, 3D, visual de blocos | Vídeos curtos que devem ficar suaves |

Memória de textura a 30 fps (largura × altura × 4 bytes × quadros) comparada ao orçamento dos add-ons (Tier 1 150 MB, Tier 2 225 MB, Tier 5 800 MB):

| Tamanho | 10 s | 30 s | 60 s |
|---|---|---|---|
| 64×36 | 2,6 MiB | 7,9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB (dentro do Tier 1) | 253 MiB (acima do Tier 2) |
| 512×288 | 169 MiB (acima do Tier 1) | 506 MiB | 1.013 MiB (acima do Tier 5) |

O som toca em trechos de 4 segundos, então, ao reabrir um mundo, pode ficar em silêncio até o próximo trecho começar. O controle do modo imagem abre com um **relógio** (o modo blocos usa uma bússola). Para vídeos longos, o conversor deixa você escolher se prefere manter o tamanho da imagem, a suavidade ou a duração.

## ✨ Recursos

- 🧱 **Blocos reais**: 221 cores de blocos reais (concreto, terracota, lã, madeira, troncos, pedra, minérios e mais), medidas a partir das texturas do jogo. Cada cena escolhe as cores automaticamente.
- 🔊 **Som que continua sincronizado**, também depois de pausar e pular.
- 🧊 **Hologramas 3D** que você pode rodear: relevo, figuras extrudadas ou arredondadas e animações do MagicaVoxel (`.vox`).
- 🪄 **Trompe-l'oeil**: uma figura pintada para o seu olho que parece sólida de onde quer que você esteja (correta para um espectador).
- 🕺 **Danças MMD** como figura de blocos, figura na vitrine ou vídeo renderizado.
- 🖼 **Modo imagem**: vídeo suave como texturas a até 30 fps.
- 📺 **Bloco Tela de vídeo**: coloque até 16 telas, cada uma com o seu vídeo, controladas pela própria tela ou por comandos. O modo imagem também tem um bloco **Monitor**, um monitor gamer de mesa que reproduz os vídeos dentro da moldura.
- 🎚 **Redstone e efeitos**: uma Tela de vídeo pode reproduzir enquanto recebe um sinal de redstone, iluminar a sala com as cores da imagem, soltar partículas e executar comandos em momentos marcados do vídeo.
- 🎬 **Cinema e palco ao vivo**: construa um espaço em volta de uma tela com um só comando, ou crie um arquivo de mundo (`.mcworld`) que já vem com ele.
- 🧭 **Controle**: reproduzir, pausar, parar, pular, volume, vídeo seguinte e anterior, lista de vídeos.
- 🔓 **Sem trapaças e sem opções experimentais**: só a Script API estável é usada.
- 🌐 **10 idiomas** no add-on, no app para Windows e no conversor web.
- ⚡ **Conversão por GPU** em NVIDIA (CUDA), AMD (ROCm / DirectML) e Intel (DirectML); a CPU também funciona.

## ⌨ Comandos

Os operadores podem usar estes comandos (em um mundo de um jogador, é você). `badapple` e `badapple_img` são os prefixos do showcase; as amostras usam `bvpsample` e `bvpsample3d`; os seus próprios add-ons usam o prefixo que você definir no conversor.

**Modo blocos** (`/badapple:`)

| Comando | O que faz |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | Coloca a tela. `wall` a deixa em pé como uma TV 3 blocos à sua frente, `face` a deita no chão na direção para onde você olha, `ceiling` a coloca no teto acima de você. Primeiro você vê a moldura e confirma; `now` pula essa etapa. |
| `/badapple:start` | Reproduz o vídeo selecionado desde o início |
| `/badapple:play <ID do vídeo>` | Reproduz um vídeo |
| `/badapple:stop` | Para e limpa a tela |
| `/badapple:list` | Lista os vídeos |
| `/badapple:remote` | Abre o controle (ou use uma bússola) |
| `/badapple:guide` | Dá o livro de instruções (e uma bússola, se você não tiver) |
| `/badapple:render auto\|rect\|list\|block` | Escolhe como os blocos são colocados (padrão `auto`) |
| `/badapple:bench` | Mede a velocidade de colocação no seu dispositivo para `auto` |
| `/badapple:stats` | Mostra o fps efetivo, o TPS do servidor e o atraso da última reprodução |
| `/badapple:film [speed] [seconds]` | Filma a tela com movimentos de câmera predefinidos; execute de novo para parar |
| `/badapple:subtitles [on\|off]` | Mostra ou oculta as legendas para você (qualquer um pode usar este) |
| `/badapple:myvolume [0-100]` | Ajusta o volume do vídeo só para você, de 0 a 100; sem valor mostra o atual (qualquer um pode usar este) |
| `/badapple:quality auto\|low\|medium\|high\|off` | Adapta a reprodução aos aparelhos por perto: `auto` (padrão) redesenha a imagem com menos frequência se houver por perto um celular ou console com pouca memória, `off` nunca |
| `/badapple:stage cinema\|live [ID do vídeo]` | Constrói à sua frente um cinema ou um palco ao vivo, com uma tela que reproduz o vídeo. Precisa de um terreno plano e livre |
| `/badapple:sync` | Realinha o som e a imagem para todos, e mostra o TPS do servidor e o quanto a imagem estava atrasada |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | Controla blocos Tela de vídeo pelo número, o mais próximo ou todos, também a partir de blocos de comando ([comandos de tela](docs/SCREEN_COMMANDS.md), em japonês) |

**Modo imagem** (`/badapple_img:`)

| Comando | O que faz |
|---|---|
| `/badapple_img:setup [ID do vídeo] [face\|wall] [align]` | Coloca a tela |
| `/badapple_img:start` | Reproduz desde o início |
| `/badapple_img:play <ID do vídeo>` | Reproduz um vídeo |
| `/badapple_img:pause` / `/badapple_img:resume` | Pausa e retoma |
| `/badapple_img:stop` | Para e esconde a tela |
| `/badapple_img:seek <seconds>` | Pula para um momento |
| `/badapple_img:volume <0-100>` | Ajusta o volume |
| `/badapple_img:list` | Lista os vídeos |
| `/badapple_img:remote` | Abre o controle (ou use um relógio) |
| `/badapple_img:stats` | Mostra o estado da reprodução |
| `/badapple_img:method a\|c` | Troca o método de quadros (`a` é o padrão) |
| `/badapple_img:mmdcamera` | Assiste pela câmera do MMD; execute de novo para parar |
| `/badapple_img:film [speed] [seconds]` | Filma a tela com movimentos de câmera predefinidos; execute de novo para parar |
| `/badapple_img:stage cinema\|live [ID do vídeo]` | Constrói à sua frente um cinema ou um palco ao vivo e reproduz o vídeo na tela dele, ampliado até 64 blocos de largura. Precisa de um terreno plano e livre |

A forma antiga `/scriptevent badapple:setup` ainda funciona, com as trapaças ativadas.

## 💻 Requisitos

- **Minecraft Bedrock 1.26.10 ou mais recente** (Windows, celulares, consoles). Só a Script API estável é usada (`@minecraft/server` 2.6.0, `@minecraft/server-ui` 2.0.0), então não é preciso ativar nenhuma opção experimental. Para 1.21.80 a 1.26.0, crie o add-on com a *Versão do Minecraft* do conversor web em 1.21.80–1.26.0 (precisa de trapaças e de `/scriptevent`).
- **Testado** em um PC com Windows 11. Celulares, consoles, Realms e multijogador ainda não foram testados ([compatibilidade](docs/COMPATIBILITY.md), em japonês).
- **App para Windows**: Windows 10 ou 11. O FFmpeg vem incluído.
- **Conversor web**: um navegador atual; nada para instalar.
- **A partir do código-fonte**: Python 3.12 e FFmpeg (no PATH ou ao lado de `video_player_gui.py`); a linha de comando também roda no Linux.

## ❓ Perguntas frequentes

- **Java Edition?** Não, só Bedrock.
- **Dá para reproduzir no jogo um arquivo de vídeo do meu dispositivo?** Não. Converta o vídeo primeiro e depois importe o add-on.
- **Lag, ou o vídeo fica atrás do som?** Reduza o tamanho ou o fps e confira `/badapple:stats`. Mais nos [problemas conhecidos](docs/KNOWN_ISSUES.md) (em japonês).
- **A tela não apareceu?** Ative o pacote de comportamento e o pacote de recursos (no showcase, os dois pacotes de comportamento) e execute `setup` em um terreno plano e aberto.
- **A GPU não é usada?** Confira a linha `Dispositivo de conversão:` no log (`Conversion device:` com a interface em inglês). O DirectML precisa do Python 3.12.

## 🧪 Para desenvolvedores

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- Como o conversor e o add-on se encaixam: [ARCHITECTURE.md](ARCHITECTURE.md). Decisões de projeto: [DECISIONS.md](DECISIONS.md).
- O que é testado automaticamente e o que foi verificado no jogo: [docs/TESTING.md](docs/TESTING.md). Lançamento de versões: [docs/RELEASING.md](docs/RELEASING.md).
- O roteiro, os benchmarks, todas as opções da linha de comando e o histórico de versões estão no [README em japonês](README.ja.md). Mudanças por versão: [CHANGELOG.md](CHANGELOG.md).

## 📜 Créditos e licença

- Licença MIT ([LICENSE](LICENSE)).
- Você pode compartilhar os add-ons que criar, desde que tenha o direito de usar o vídeo. Mantenha os arquivos `LICENSE.txt` dentro deles.
- Se você publicar uma versão modificada do player ou do conversor, dê a ela um nome próprio em vez de "Block & Image Video Player", para que as pessoas possam diferenciá-los.
- O app para Windows inclui o FFmpeg (GPLv3, a compilação do gyan.dev). A licença e onde obter o código-fonte estão em `ffmpeg-license/` ao lado do EXE; o código-fonte do FFmpeg vai anexado à versão publicada.
- Imagens das prévias: [docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md), [docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md) e [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md).
- MMD do showcase: Alicia Solid (ニコニ立体ちゃん, [termos](https://3d.nicovideo.jp/alicia/rule.html)); o add-on contém só o que foi feito a partir do modelo, não o arquivo do modelo. Dança: o CMU Graphics Lab Motion Capture Database (mocap.cs.cmu.edu).
