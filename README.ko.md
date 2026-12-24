# Block & Image Video Player + MMD Dance (Minecraft Bedrock)

<!-- 언어 전환 (모든 README 페이지에서 같음; tests/test_readme_languages.py) -->
<p align="center">
  <a href="README.md">English</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.zh-TW.md">繁體中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <b>한국어</b> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt-BR.md">Português</a> ·
  <a href="README.ru.md">Русский</a>
</p>

**Minecraft 베드락에서 동영상을 진짜 블록으로, 또는 부드러운 30 fps 텍스처로, 소리까지 맞춰 재생합니다.** 하나의 도구로 두 종류의 애드온을 만듭니다. *블록 모드*는 진짜 블록으로 영상을 그리고(평면 화면, 주위를 걸어 다닐 수 있는 3D 홀로그램, 트릭아트 댄서), *이미지 모드*는 화면 위에 텍스처로 재생합니다. MMD 모델과 댄스를 춤추는 인물로 바꿀 수도 있습니다.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Minecraft Bedrock](https://img.shields.io/badge/Minecraft-Bedrock-brightgreen.svg)](https://www.minecraft.net/)
[![Release](https://img.shields.io/github/v/release/ntk758/MinecraftAddon_Bedrock_Video-Player)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)
[![CI](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml/badge.svg)](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/images/demo.gif" alt="왼쪽: 원본 영상, 오른쪽: 같은 영상을 128×72개의 Minecraft 블록으로 표현" width="800">
  <br>
  <sub>왼쪽: 원본 영상. 오른쪽: 같은 영상을 128×72 블록으로 변환하고, 게임 안과 같은 규칙으로 다시 그린 것</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/cinema.gif" alt="게임 내 녹화: 영화관의 겉모습과, 객석에서 본 상영 중인 화면" width="420">
  <img src="docs/images/v6.48/live.gif" alt="게임 내 녹화: 빛나는 아치가 있는 야외 라이브 무대에서 MMD 동영상을 재생하는 모습" width="420">
  <br>
  <sub><b>명령어 하나로 짓는 영화관과 야외 라이브 무대</b>(게임 내 녹화, Windows 11, Minecraft 1.26.71): <code>/badapple_img:stage cinema</code> 또는 <code>/badapple_img:stage live</code>를 입력하면 화면 주위에 공연장을 짓고, 동영상을 재생하고, 객석으로 옮겨 줍니다</sub>
</p>

<p align="center">
  <img src="docs/images/v6.48/projector.gif" alt="게임 내 녹화: 프로젝터 블록이 블록으로 된 동영상을 벽에 비추는 모습" width="420">
  <img src="docs/images/v6.48/monitor.png" alt="책상 위의 모니터 블록에서 실사 영상을 재생하는 모습" width="420">
  <br>
  <sub><b>프로젝터와 모니터 블록</b>(게임 내에서 녹화): 프로젝터는 향한 벽에 블록으로 된 동영상을 비추고, 모니터는 책상 위에서 동영상을 재생합니다(이미지 모드). 벽과 책상, 주변 배경은 촬영을 위해 지은 것입니다</sub>
</p>

<p align="center">
  <img src="docs/images/showcase/mmd_block_figure.gif" alt="게임 내 녹화: 진짜 블록으로 만든 인물이 MMD 댄스를 춤추는 모습" height="200">
  <img src="docs/images/showcase/mmd_glass_case.gif" alt="게임 내 녹화: 궤도 카메라로 본 유리 케이스 안의 MMD 인물" height="200">
  <img src="docs/images/showcase/mmd_rendered_video.gif" alt="게임 내 녹화: 음영과 윤곽선이 들어간 렌더링 MMD 동영상" height="200">
  <br>
  <sub><b>MMD 댄스 하나, 세 가지 방식</b> (게임 내 녹화, Windows 11, Minecraft 1.26.65): 진짜 블록으로 만든 인물, 궤도 카메라가 있는 유리 케이스 인물, 렌더링한 동영상. 세 가지 모두 쇼케이스 다운로드에 들어 있습니다</sub>
</p>

<p align="center">
  <img src="docs/images/ingame_trompe.gif" alt="게임 내 녹화: 플레이어의 눈에 맞춰 바닥과 벽에 그려진 댄서" width="640">
  <br>
  <sub><b>시점에 따라 바뀌는 트릭아트</b> (게임 내 녹화): 댄서는 블록으로 쌓은 것이 아닙니다. 당신의 눈에 보이는 그대로 바닥과 벽에 그려지고, 걸어 다니면 다시 그려집니다</sub>
</p>

<p align="center">
  <img src="docs/images/genres/genre_mountain.gif" alt="산 영상: 원본, 블록 모드, 이미지 모드" width="420">
  <img src="docs/images/genres/genre_fire.gif" alt="불 영상: 원본, 블록 모드, 이미지 모드" width="420">
  <br>
  <sub>원본, 블록 모드(128×72, 20 fps), 이미지 모드(256×144, 30 fps). 게임 안에서 녹화했습니다. 영상 출처: Wikimedia Commons (<a href="docs/images/genres/CREDITS.md">출처와 라이선스</a>)</sub>
</p>

<p align="center">
  <img src="docs/images/hologram_inflate.gif" alt="3D 홀로그램: 둥글게 부풀린 실루엣" height="200">
  <img src="docs/images/hologram_relief.gif" alt="3D 홀로그램: 밝기를 깊이로 바꾼 부조" height="200">
  <br>
  <sub>주위를 걸어 다닐 수 있는 3D 홀로그램: 부풀린 실루엣과 부조</sub>
</p>

> 이 프로젝트 전체(변환기, 애드온 스크립트, GUI, 이 README 페이지)는 AI가 설계하고 작성했습니다. 이 페이지의 번역도 AI가 만들었으며, 원어민의 검토를 거치지 않았습니다.

## 🚀 빠른 시작

**A. 쇼케이스 체험하기 (변환 없이, 약 3분)**
1. [최신 릴리스](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)에서 `BlockVideoPlayer-vX.Y.Z-showcase.mcaddon`을 내려받아 열면 Minecraft로 가져와집니다. 행동 팩 2개와 리소스 팩 2개가 추가됩니다.
2. 테스트용 월드를 만들고(완전한 평지가 가장 좋습니다) **행동 팩 두 개를 모두** 켭니다: *Block Video Player*와 *Block Video Player (Image)*. 리소스 팩은 함께 따라옵니다. 치트는 꺼 둔 채로 괜찮습니다.
3. 평평하고 트인 곳에 섭니다(블록 화면은 **설치되는 자리의 블록을 바꿔 버립니다**). `/badapple:setup wall`을 실행한 다음 `/badapple:play screen`을 실행합니다. 나침반을 사용하면 리모컨이 열립니다.
4. MMD 댄스와 다른 데모는 아래 [MMD 댄스](#-mmd-댄스) 절과 [docs/curseforge/showcase.md](docs/curseforge/showcase.md)에 있습니다.

릴리스에는 더 작은 샘플도 있습니다: `BlockVideoPlayer-sample-vX.Y.Z.mcaddon`(평면)과 `BlockVideoPlayer-sample-3d-vX.Y.Z.mcaddon`(3D 홀로그램). 행동 팩 1개와 리소스 팩 1개로 되어 있으니 둘 다 켜세요. v6.48.1부터 샘플의 명령어는 `/bvpsample:`과 `/bvpsample3d:`로 시작하므로(예: `/bvpsample:setup`, `/bvpsample3d:setup`) 한 월드에 둘 다 넣을 수 있습니다.

크리에이티브 인벤토리(*아이템*)에서 **비디오 스크린** 블록을 놓으면 명령어 없이 동영상을 골라 재생할 수도 있습니다. 최대 16개의 화면이 각각 다른 동영상을 재생할 수 있습니다([스크린 시스템](docs/SCREEN_SYSTEM.md), 일본어).

<p align="center">
  <img src="docs/images/v6.48/new_blocks.png" alt="왼쪽부터 프로젝터, 비디오 스크린, 모니터 블록" width="560">
  <br>
  <sub>왼쪽부터 프로젝터, 비디오 스크린, 모니터 블록</sub>
</p>

**B. 브라우저에서 내 동영상 변환하기 (설치 없음, 베타)**
- [웹 변환기](https://ntk758.github.io/MinecraftAddon_Bedrock_Video-Player/)를 열고 동영상을 고른 뒤 *.mcaddon 만들기*를 누릅니다. Windows, Mac, Linux, Chromebook, 스마트폰에서 동작하며, 동영상은 브라우저 밖으로 나가지 않습니다.
- 사진(정지된 블록 아트), 카메라로 찍은 영상, MagicaVoxel 애니메이션(`.vox`), 댄스가 딸린 MMD 모델(`.pmx` + `.vmd`)도 쓸 수 있습니다. 만든 뒤에는 Minecraft에서 어떻게 보일지 원본과 나란히 미리 볼 수 있습니다.
- 동영상의 *편집*을 누르면 만들기 전에 타임라인에서 자르고, 화면 모양을 고르고, 자막을 쓸 수 있습니다.
- CPU로만 변환하므로 긴 동영상은 Windows 앱이 더 빠릅니다. 페이지는 10개 언어를 지원하며, 페이지를 연 횟수와 완성된 애드온 수만 집계합니다(GoatCounter, 쿠키 없음, 파일 이름이나 동영상은 보내지 않음. 페이지에서 끌 수 있습니다).

**C. Windows에서 변환하기 (더 빠르고 옵션이 많음)**
1. [최신 릴리스](https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/releases/latest)에서 받은 `BlockVideoPlayer-vX.Y.Z-windows-x64.zip`의 압축을 풀고 `BlockVideoPlayer.exe`를 실행합니다(Python 불필요). Windows에 "Windows의 PC 보호" 화면이 나오면 EXE에 코드 서명이 없기 때문입니다. 먼저 아래 방법으로 SHA-256을 확인하고, 값이 같으면 *추가 정보*(More info) → *실행*(Run anyway)을 선택하세요. 값이 다르면 실행하지 마세요.
2. FFmpeg는 zip에 들어 있으므로(EXE 옆의 `ffmpeg.exe`) 따로 설치할 필요가 없습니다. v6.44.0 이하 버전은 따로 필요합니다: `winget install Gyan.FFmpeg`를 실행하세요.
3. 처음 실행할 때 나오는 안내가 PC(FFmpeg, GPU, 메모리, 남은 공간, Minecraft)를 점검하고, 동영상에 맞는 설정을 추천하고, 재생하는 명령어를 알려 줍니다. 안내 없이 하려면: *동영상 추가* → *영상 비율에 맞추기* → *.mcaddon 만들기*. **재생 부하 예상**이 *무거움*이면 크기나 fps를 낮추세요.
4. 문제가 생기면 [알려진 문제](docs/KNOWN_ISSUES.md)(일본어)를 보세요.

### 다운로드 확인하기 (SHA-256)

릴리스 페이지의 각 파일에는 SHA-256이 표시되어 있으며, 직접 계산한 값과 같아야 합니다:
```powershell
Get-FileHash .\BlockVideoPlayer-vX.Y.Z-windows-x64.zip -Algorithm SHA256
```
```bash
sha256sum BlockVideoPlayer-vX.Y.Z-windows-x64.zip
```

## 🕺 MMD 댄스

MMD 모델(`.pmx`)과 댄스(`.vmd`, 또는 모션 캡처 `.bvh`)는 세 가지 방식으로 보여 줄 수 있습니다. 쇼케이스 다운로드에 세 가지가 모두 들어 있으며, 각각 Windows 11 PC의 게임 안에서 재생하고 녹화했습니다.

| 방식 | 보이는 것 | 쇼케이스에서 해 보기 |
|---|---|---|
| 블록 입체 (블록 모드) | 진짜 블록으로 만든 높이 56블록의 인물이 노래에 맞춰 춤춥니다. 주위를 걷거나 날아다닐 수 있습니다. | `/badapple:setup` → `/badapple:play mmd` |
| 유리 케이스 인물 (이미지 모드) | 뼈대(본)로 움직이는 매끄러운 텍스처 인물로, 한 곡 전체를 재생해도 가볍습니다. `mmdcamera`는 카메라를 인물 주위로 돌립니다. 한 번 더 실행하면 원래 시점으로 돌아옵니다. | `/badapple_img:setup mmd` → `/badapple_img:play mmd` → `/badapple_img:mmdcamera` |
| 동영상으로 렌더링 (이미지 모드) | PC에서 음영과 윤곽선을 넣어 그린 댄스를 화면에서 재생합니다(쇼케이스는 854×480, 15 fps). | `/badapple_img:setup mmd_video` → `/badapple_img:play mmd_video` |

쇼케이스는 **행동 팩 두 개를 모두**(블록 모드와 이미지 모드) 켜야 합니다.

**직접 만들기**
- **Windows 앱**: *MMD 댄스 추가*에서 모델, 댄스, 표정과 입 모양, 카메라, 노래를 고르고, 세 가지 방식 중 원하는 것을 만들 수 있습니다.
- **웹 변환기**: 모델(텍스처 폴더가 딸린 `.pmx`)과 댄스(`.vmd`)로 블록 입체를 만듭니다.
- **명령줄**: `convert_image_mode.py`(유리 케이스 인물), `scripts/render_mmd.py`(렌더링 동영상), `scripts/mmd_to_vox.py`(블록 입체). 자세한 내용은 [docs/IMAGE_MODE.md](docs/IMAGE_MODE.md)(일본어)를 보세요.
- 모델, 댄스, 노래는 각 제작자의 이용 약관이 허용하는 범위에서만 사용하세요. 쇼케이스는 Alicia Solid(ニコニ立体ちゃん, [이용 약관](https://3d.nicovideo.jp/alicia/rule.html)), CMU Graphics Lab Motion Capture Database(mocap.cs.cmu.edu)의 댄스, 이 애드온을 위해 만든 음악을 사용합니다.

<p align="center">
  <img src="docs/images/v6.48/mmd.gif" alt="게임 내 녹화: 매끄러운 메시로 된 MMD 인물이 레드 카펫 위에서 춤추는 모습" width="480">
  <br>
  <sub>Windows 앱으로는 매끄러운 메시로 된 인물도 만들 수 있습니다(이미지 모드, 게임 내 녹화). 쇼케이스에는 들어 있지 않습니다</sub>
</p>

## 🖼 이미지 모드

이미지 모드는 동영상의 프레임을 텍스처 시트로 만들어 리소스 팩에 넣고, 평평한 화면 엔티티에 표시합니다. 프레임 전환은 클라이언트가 하므로 최대 30 fps로 재생되며, 블록을 놓지 않습니다. Windows 앱이나 웹 변환기에서 *텍스처 이미지 방식 애드온도 만들기*를 켜거나, `convert_image_mode.py`로 만듭니다([docs/IMAGE_MODE.md](docs/IMAGE_MODE.md), 일본어). Windows 11 PC의 게임 안에서 확인했습니다.

| | 블록 모드 | 이미지 모드 |
|---|---|---|
| 보이는 모습 | 진짜 블록: 평면, 3D, 트릭아트 | 평평한 화면 위의 동영상 |
| fps | 최대 20 | 최대 30 |
| 부담 | 블록 배치가 서버에 부하를 줌 | 텍스처 메모리를 사용 |
| 길이 | 긴 동영상도 용량이 작음 | 길수록 메모리가 더 필요 |
| 알맞은 용도 | 긴 동영상, 3D, 블록다운 느낌 | 부드럽게 보여야 하는 짧은 동영상 |

30 fps일 때의 텍스처 메모리(너비 × 높이 × 4바이트 × 프레임 수)와 애드온 예산(Tier 1 150 MB, Tier 2 225 MB, Tier 5 800 MB) 비교:

| 크기 | 10초 | 30초 | 60초 |
|---|---|---|---|
| 64×36 | 2.6 MiB | 7.9 MiB | 16 MiB |
| 128×72 | 11 MiB | 32 MiB | 63 MiB |
| 256×144 | 42 MiB | 127 MiB (Tier 1 이내) | 253 MiB (Tier 2 초과) |
| 512×288 | 169 MiB (Tier 1 초과) | 506 MiB | 1,013 MiB (Tier 5 초과) |

소리는 4초 단위로 나뉘어 재생되므로, 월드를 다시 열면 다음 조각이 시작될 때까지 소리가 나지 않을 수 있습니다. 이미지 모드의 리모컨은 **시계**로 엽니다(블록 모드는 나침반). 긴 동영상은 변환기에서 화면 크기, 부드러움, 길이 중 무엇을 우선할지 고를 수 있습니다.

## ✨ 기능

- 🧱 **진짜 블록**: 게임 텍스처에서 측정한 실제 블록 221가지 색(콘크리트, 테라코타, 양털, 목재, 원목, 돌, 광석 등). 장면마다 색을 자동으로 고릅니다.
- 🔊 **어긋나지 않는 소리**: 일시 정지나 탐색 뒤에도 맞습니다.
- 🧊 주위를 걸어 다닐 수 있는 **3D 홀로그램**: 부조, 돌출, 둥근 입체, MagicaVoxel(`.vox`) 애니메이션.
- 🪄 **트릭아트**: 당신의 눈에 맞춰 그려서 어디에 서 있든 입체로 보이는 인물(한 명의 관람자 기준으로 정확).
- 🕺 **MMD 댄스**: 블록 입체, 유리 케이스 인물, 렌더링 동영상으로.
- 🖼 **이미지 모드**: 최대 30 fps의 텍스처로 보는 부드러운 동영상.
- 📺 **비디오 스크린 블록**: 화면을 최대 16개 놓고 각각 다른 동영상을 재생하며, 화면에서 직접 또는 명령어로 조작합니다. 이미지 모드에는 책상에 놓는 크기의 게이밍 모니터 모양 **모니터** 블록도 있으며, 화면 틀 안에서 동영상이 재생됩니다.
- 🎚 **레드스톤과 효과**: 비디오 스크린은 레드스톤 신호가 있는 동안 재생하고, 화면 색에 맞춰 방을 밝히고, 입자를 내보내고, 동영상의 정해진 시각에 명령어를 실행할 수 있습니다.
- 🎬 **영화관과 라이브 무대**: 명령어 하나로 화면 주위에 공연장을 짓거나, 공연장이 들어 있는 월드 파일(`.mcworld`)을 만들 수 있습니다.
- 🧭 **리모컨**: 재생, 일시 정지, 정지, 탐색, 음량, 다음·이전 동영상, 동영상 목록.
- 🔓 **치트도 실험적 기능 토글도 필요 없음**: 안정판 Script API만 사용합니다.
- 🌐 애드온, Windows 앱, 웹 변환기 모두 **10개 언어** 지원.
- ⚡ NVIDIA(CUDA), AMD(ROCm / DirectML), Intel(DirectML)에서 **GPU 변환**. CPU로도 됩니다.

## ⌨ 명령어

오퍼레이터는 다음 명령어를 쓸 수 있습니다(싱글 플레이 월드라면 당신입니다). `badapple`과 `badapple_img`는 쇼케이스의 접두사이고 샘플은 `bvpsample`과 `bvpsample3d`를 쓰며, 직접 만든 애드온은 변환기에서 정한 접두사를 씁니다.

**블록 모드** (`/badapple:`)

| 명령어 | 하는 일 |
|---|---|
| `/badapple:setup [face\|wall\|ceiling] [align] [now]` | 화면을 설치합니다. `wall`은 TV처럼 3블록 앞에 세우고, `face`는 바라보는 쪽 바닥에 눕히고, `ceiling`은 머리 위 천장에 붙입니다. 먼저 테두리를 보고 확인하며, `now`를 붙이면 확인을 건너뜁니다. |
| `/badapple:start` | 선택한 동영상을 처음부터 재생 |
| `/badapple:play <video ID>` | 동영상 재생 |
| `/badapple:stop` | 정지하고 화면 지우기 |
| `/badapple:list` | 동영상 목록 보기 |
| `/badapple:remote` | 리모컨 열기(나침반으로도 가능) |
| `/badapple:guide` | 설명서 받기(나침반이 없으면 나침반도) |
| `/badapple:render auto\|rect\|list\|block` | 블록 배치 방식 선택(기본값 `auto`) |
| `/badapple:bench` | `auto`를 위해 기기의 블록 배치 속도 측정 |
| `/badapple:stats` | 마지막 재생의 실제 fps, 서버 TPS, 지연 표시 |
| `/badapple:film [speed] [seconds]` | 미리 정한 카메라 움직임으로 화면 촬영. 다시 실행하면 정지 |
| `/badapple:subtitles [on\|off]` | 자신에게 보이는 자막 켜기/끄기(이 명령어는 누구나 사용 가능) |
| `/badapple:myvolume [0-100]` | 자신에게 들리는 동영상 음량을 0~100으로 설정(값이 없으면 현재 값 표시, 이 명령어는 누구나 사용 가능) |
| `/badapple:quality auto\|low\|medium\|high\|off` | 가까이 있는 기기에 맞춰 재생을 조절합니다. `auto`(기본값)는 메모리가 적은 휴대폰이나 게임기가 가까이 있으면 화면을 덜 자주 다시 그리고, `off`는 조절하지 않습니다 |
| `/badapple:stage cinema\|live [video ID]` | 앞쪽에 영화관이나 라이브 무대를 짓고 그 화면에서 동영상을 재생합니다. 평평하고 빈 땅이 필요합니다 |
| `/badapple:sync` | 모두의 소리와 화면을 다시 맞추고, 서버 TPS와 화면이 늦었던 시간을 표시합니다 |
| `/badapple:screen`, `/badapple:screennear`, `/badapple:screenall`, `/badapple:screenset` | 비디오 스크린 블록을 번호로, 가장 가까운 것, 또는 전체를 조작. 명령 블록에서도 사용 가능([스크린 명령어](docs/SCREEN_COMMANDS.md), 일본어) |

**이미지 모드** (`/badapple_img:`)

| 명령어 | 하는 일 |
|---|---|
| `/badapple_img:setup [video ID] [face\|wall] [align]` | 화면 설치 |
| `/badapple_img:start` | 처음부터 재생 |
| `/badapple_img:play <video ID>` | 동영상 재생 |
| `/badapple_img:pause` / `/badapple_img:resume` | 일시 정지와 다시 시작 |
| `/badapple_img:stop` | 정지하고 화면 숨기기 |
| `/badapple_img:seek <seconds>` | 지정한 시간으로 이동 |
| `/badapple_img:volume <0-100>` | 음량 설정 |
| `/badapple_img:list` | 동영상 목록 보기 |
| `/badapple_img:remote` | 리모컨 열기(시계로도 가능) |
| `/badapple_img:stats` | 재생 상태 표시 |
| `/badapple_img:method a\|c` | 프레임 방식 전환(`a`가 기본값) |
| `/badapple_img:mmdcamera` | MMD 카메라 시점으로 보기. 다시 실행하면 정지 |
| `/badapple_img:film [speed] [seconds]` | 미리 정한 카메라 움직임으로 화면 촬영. 다시 실행하면 정지 |
| `/badapple_img:stage cinema\|live [video ID]` | 앞쪽에 영화관이나 라이브 무대를 짓고 그 화면에서 동영상을 재생합니다. 화면은 너비 64블록까지 자동으로 커집니다. 평평하고 빈 땅이 필요합니다 |

예전 형식인 `/scriptevent badapple:setup`도 치트를 켜면 그대로 쓸 수 있습니다.

## 💻 요구 사항

- **Minecraft 베드락 1.26.10 이상**(Windows, 스마트폰, 콘솔). 안정판 Script API(`@minecraft/server` 2.6.0, `@minecraft/server-ui` 2.0.0)만 사용하므로 실험적 기능 토글은 필요 없습니다. 1.21.80~1.26.0에서는 웹 변환기의 *Minecraft 버전*을 1.21.80~1.26.0으로 설정해서 만드세요(치트와 `/scriptevent` 필요).
- **테스트 환경**: Windows 11 PC 한 대. 스마트폰, 콘솔, Realms, 멀티플레이는 아직 테스트하지 않았습니다([호환성](docs/COMPATIBILITY.md), 일본어).
- **Windows 앱**: Windows 10 또는 11. FFmpeg가 포함되어 있습니다.
- **웹 변환기**: 최신 브라우저. 설치할 것이 없습니다.
- **소스에서 실행**: Python 3.12와 FFmpeg(PATH에 있거나 `video_player_gui.py` 옆). 명령줄은 Linux에서도 동작합니다.

## ❓ 자주 묻는 질문

- **Java 에디션은?** 지원하지 않습니다. 베드락 전용입니다.
- **기기에 있는 동영상 파일을 게임 안에서 바로 재생할 수 있나요?** 아니요. 먼저 동영상을 변환한 다음 애드온을 가져오세요.
- **렉이 걸리거나 영상이 소리보다 늦나요?** 크기나 fps를 낮추고 `/badapple:stats`를 확인하세요. 자세한 내용은 [알려진 문제](docs/KNOWN_ISSUES.md)(일본어)에 있습니다.
- **화면이 나타나지 않나요?** 행동 팩과 리소스 팩을 모두 켜고(쇼케이스는 행동 팩 두 개 모두), 평평하고 트인 곳에서 `setup`을 실행하세요.
- **GPU가 쓰이지 않나요?** 로그의 `변환 장치:` 줄(영어 화면에서는 `Conversion device:`)을 확인하세요. DirectML에는 Python 3.12가 필요합니다.

## 🧪 개발자용

```bash
pip install -r requirements-dev.txt
python -m pytest -q
python video_player_gui.py      # the converter GUI
python build_standalone.py      # the Windows EXE
```

- 변환기와 애드온이 어떻게 맞물리는지: [ARCHITECTURE.md](ARCHITECTURE.md). 설계 결정: [DECISIONS.md](DECISIONS.md).
- 자동으로 테스트하는 것과 게임 안에서 확인한 것: [docs/TESTING.md](docs/TESTING.md). 릴리스 절차: [docs/RELEASING.md](docs/RELEASING.md).
- 로드맵, 벤치마크, 모든 명령줄 옵션, 버전 기록은 [일본어 README](README.ja.md)에 있습니다. 버전별 변경 사항: [CHANGELOG.md](CHANGELOG.md).

## 📜 크레딧과 라이선스

- MIT 라이선스([LICENSE](LICENSE)).
- 사용할 권리가 있는 동영상이라면, 만든 애드온을 배포해도 됩니다. 안에 있는 `LICENSE.txt`는 그대로 두세요.
- 플레이어나 변환기의 수정판을 공개할 때는 구별할 수 있도록 "Block & Image Video Player"가 아닌 다른 이름을 붙여 주세요.
- Windows 앱에는 FFmpeg(GPLv3, gyan.dev 빌드)가 들어 있습니다. 라이선스와 소스를 받는 곳은 EXE 옆의 `ffmpeg-license/`에 있고, FFmpeg 소스는 릴리스에 첨부되어 있습니다.
- 미리보기 영상: [docs/images/v6.48/CREDITS.md](docs/images/v6.48/CREDITS.md), [docs/images/genres/CREDITS.md](docs/images/genres/CREDITS.md), [docs/images/curseforge/CREDITS.md](docs/images/curseforge/CREDITS.md).
- 쇼케이스의 MMD: Alicia Solid(ニコニ立体ちゃん, [이용 약관](https://3d.nicovideo.jp/alicia/rule.html)). 애드온에는 모델 파일이 아니라 모델로 만든 결과물만 들어 있습니다. 댄스: CMU Graphics Lab Motion Capture Database(mocap.cs.cmu.edu).
