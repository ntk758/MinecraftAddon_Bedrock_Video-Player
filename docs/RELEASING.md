# リリースの手順 / Release checklist

## 自動のリリース (v6.31.0 から)

版を上げる変更 (下の 1) を main に入れて CI が成功したら、版のタグを push するだけで
[.github/workflows/release.yml](../.github/workflows/release.yml) が次を行い、GitHub のリリースを作る。

- **EXE**: GitHub Actions の Windows (Python 3.12) で `build_standalone.py` (DirectML 版の PyTorch と onnxruntime、FFmpeg を同梱)。
  EXE の変換モード (`--run-converter`) で画像 1 枚を変換できることと、PATH に別の FFmpeg が無い状態で、同梱の FFmpeg だけで
  動画 1 本を変換できること (EXE の隣に `ffmpeg.exe`・`ffmpeg-license/` があること) を確かめてから zip にする。
- **FFmpeg のソース**: 同梱の FFmpeg の本体のソース (`ffmpeg-<版>.tar.xz`) を `python ffmpeg_bundle.py source` で取ってきて
  SHA-256 を確かめ、リリースに添付する (GPL。外部ライブラリのソースは添付せず、`ffmpeg-license/NOTICE.txt` で案内する)。
- **サンプル**: 前のリリースの `sample`・`sample-3d`・`showcase` を、データ (変換した映像・音声・サムネイル) はそのままで、
  アドオンの部分 (main.js・codec.js・manifest・翻訳・版) だけを今の版にして作り直す (`scripts/repack_addon.py`)。
  パック名と接頭辞が同じなので UUID も同じで、上書きで更新できる。`sample` の接頭辞は `bvpsample`、`sample-3d` は `bvpsample3d` (v6.48.1 から。
  同じワールドに入れても両方動くように分けた)、`showcase` は `badapple`。**データの形式を変えた版では使えない** (そのときは手で作る)。
  - **showcase** はオールインワン (ブロックのパック + 画像モードのパック `BP_image/`・`RP_image/`。MMD の 3 つの見せ方入り)。
    MMD の素材 (モデル・ダンス) は CI に無いので、元は手元で作る:
    `python scripts/make_mmd_showcase.py --base <前の showcase> --pmx <Alicia_solid.pmx> --bvh <CMU の .bvh> -o BlockVideoPlayer-showcase-source.mcaddon`。
    これを pre-release `showcase-source` に添付すると、ワークフローはそこから作り直す (無ければ前のリリースの showcase から)。
    pre-release は「最新のリリース」にならないので、前のリリースの読み取りは変わらない。作り直しは両方のパックを今の版にする。
  - **作者とライセンス**: `--credit` を付けると、どのパックの説明・`metadata` の `authors`・ワールドに入ったときの案内にも作者 (`by ntk758`) を書く。
    配布するサンプルだけに使い、前の版に書いてあれば、付け忘れても残る。`LICENSE.txt` と `metadata` は、どの作り方でも入る (元は `pack_metadata.py`)。
  - **画像モードの部分の確かめ**: `python -m image_mode.pack_check out/*.mcaddon` (テクスチャ・geometry・音・サブパックがそろっているか)。
- **CI の確認**: リリースするコミットの CI (`ci.yml`) が成功していなければ止まる (main の CI が終わってからタグを付ける)。
- **モックで再生**: サンプルの全部の動画を最後まで再生し、置いたブロックの数を参照デコーダと比べる (`scripts/play_addon_mock.py`)。
- **SHA256SUMS.txt** と、CHANGELOG のその版の部分から作った説明文 (`scripts/release_notes.py`)。説明文の「実機」は「未確認」と書く。

```bash
git tag v6.31.0 && git push origin v6.31.0
```

タグを push できない環境では、GitHub の Actions → Release → Run workflow で `tag` に版 (例: `v6.31.0`) を入れて起動する
(API なら `workflow_dispatch`)。起動したコミットにそのタグを付けてリリースを作る。`pack_metadata.py` の版と違えば止まる。

実機での確認 (下の 6) と CurseForge の更新 (下の 9) は手で行う。実機の結果は起動するときの `device_check` に入れると
説明文の「確認したこと」に書かれる。

公開した後に説明文を直すときは、CHANGELOG のその版の部分を直して `main` に入れ、`tag` に版を入れ、`notes_only` に
チェックを入れて起動する。EXE とサンプルは作り直さず、説明文だけを作り直す (「確認したこと」は今のものをそのまま使い、
`device_check` を入れたときだけ実機の行を差し替える)。

## プレリリース (main に入れずに出す)

正式版の前に、監査や実機の確認に使う版を出すとき。GitHub の「最新のリリース」・README の案内・ブラウザ版のサイトは変わらない。

1. 枝 `release/vX.Y.Z-beta.N` を作り、入れたい変更をまとめる。
2. 下の 1 のとおり版を上げ、`pack_metadata.py` の `PRERELEASE` を `"beta.N"` にする。変換ツールの表示と動作の報告に `vX.Y.Z-beta.N` と出る
   (パックの名前とマニフェストの版は `X.Y.Z` のまま)。
3. 枝を push する。`release/**` の push でも CI が動く。
4. CI が成功したら `git tag vX.Y.Z-beta.N && git push origin vX.Y.Z-beta.N`。ワークフローは上と同じで、`-` の付いたタグだけプレリリースにする。
5. 正式版にするときは `PRERELEASE` を `""` に戻し、変更を main に入れてから `vX.Y.Z` のタグを付ける。

## 手で行う場合 / Manual steps

1. **版を上げる**: `pack_metadata.py` の `PACK_VERSION`、`manifest.json` の `version` (2 か所)、`README.ja.md` の版のバッジ・「すぐ試す」のファイル名・SHA-256 の例と、
   英語の `README.md` の SHA-256 の例 (ほかの言語の README は版の番号を書かないので直さない)、`PROJECT_STATUS.md` の最新バージョン、[CHANGELOG.md](../CHANGELOG.md) の「未リリース」を版の見出しに。
2. **自動テスト**: `pytest -q` がすべて成功し、`main` の CI が成功していること。
3. **サンプルを作る**: GUI (またはビルド用のスクリプト) でサンプル (平面) と 3D サンプルの `.mcaddon` を作る。
4. **モックで再生**: `tests/js/drive_main.mjs` でサンプルを最後まで再生し、最終画面が参照デコーダと一致すること。
5. **EXE を作る**: Python 3.12 + DirectML の環境で `python build_standalone.py` (FFmpeg を取ってきて EXE の隣に置く)、
   `dist/BlockVideoPlayer` を `BlockVideoPlayer-vX.Y.Z-windows-x64.zip` に圧縮。EXE を起動して 1 本変換できること。
   FFmpeg のソースは `python ffmpeg_bundle.py source .` で取ってくる。
6. **実機で確かめる**: `python scripts/release_check_kit.py --version vX.Y.Z --out out/check` で、ブロックモードと画像モードの
   `.mcaddon` と記録の下書きを作る。[TESTING.md](TESTING.md) の 2 章の 10 分のチェックを少なくとも 1 端末で行い、下書きの表を 2.0 に、
   気づいたことを「リリースごとの記録」に書く。
   確かめられなかったときは「未確認」と書く (確かめたことにしない)。
7. **チェックサム**: 成果物の SHA-256 を `SHA256SUMS.txt` に書き、リリースに一緒に添付する。
   ```bash
   sha256sum BlockVideoPlayer-*.zip BlockVideoPlayer-*.mcaddon ffmpeg-*.tar.xz > SHA256SUMS.txt
   ```
   (PowerShell: `Get-FileHash BlockVideoPlayer-*, ffmpeg-*.tar.xz -Algorithm SHA256 | ForEach-Object { "$($_.Hash.ToLower())  $(Split-Path $_.Path -Leaf)" } | Set-Content SHA256SUMS.txt`)
8. **タグとリリース**: `git tag vX.Y.Z` → `git push origin vX.Y.Z` →
   `gh release create vX.Y.Z <zip> <sample> <sample-3d> ffmpeg-<版>.tar.xz SHA256SUMS.txt --title ... --notes-file ...`。
   リリースノートは CHANGELOG の該当部分 + ダウンロードの案内 + 確認の結果 (TESTING.md の記録) にする。
9. **配布サイト**: CurseForge にショーケース版の `.mcaddon` を更新 (MCPEDL は CurseForge から同期)。
   説明文は [docs/store/curseforge.md](store/curseforge.md) (英語) と [docs/store/crafterscolony_ja.md](store/crafterscolony_ja.md)
   (クラコロ、日本語) を直してから貼り付ける。ファイルの Changelog 欄は
   [docs/store/curseforge_file_changelog.md](store/curseforge_file_changelog.md) を、前に上げた版からの変更に書き換えて貼る。コマンド・必要な Minecraft の版・ショーケースの動画が、上げるファイルと合っていること。

GitHub はリリースの各ファイルの SHA-256 を自動で表示する (`gh release view vX.Y.Z --json assets` の `digest`) ので、
`SHA256SUMS.txt` が無い古い版でも、利用者はそれと比べて確かめられます。

## FFmpeg の版を上げるとき

Windows 版に同梱する FFmpeg は `ffmpeg_bundle.py` で固定している (gyan.dev の release essentials。GPL 版。人物の切り抜きが
libx264 を使うので LGPL 版は使えない)。版を上げるときは:

1. `ffmpeg_bundle.py` の `VERSION`・`BUILD_SHA256`・`BUILD_SIZE`・`SOURCE_SHA256`・`FFMPEG_COMMIT` を新しい版のものにする。
   - `BUILD_SHA256`: gyan.dev の `https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-<版>-essentials_build.zip.sha256` と、
     `gh api repos/GyanD/codexffmpeg/releases/tags/<版> --jq '.assets[] | "\(.name) \(.digest)"'` の digest が一致すること。
   - `SOURCE_SHA256`: `https://ffmpeg.org/releases/ffmpeg-<版>.tar.xz` と `.asc` を落とし、FFmpeg の鍵
     (`https://ffmpeg.org/ffmpeg-devel.asc`、指紋 `FCF9 86EA 15E6 E293 A564 4F10 B432 2F04 D676 58D8`) で
     `gpg --verify` が "Good signature" になったファイルの SHA-256。
   - `FFMPEG_COMMIT`: gyan.dev のページの、その版のビルドの元のコミット。
2. 手元で `python build_standalone.py` を動かし、PATH に別の FFmpeg が無い状態で EXE で動画を 1 本変換する
   (release.yml の「Convert one video with the bundled FFmpeg」と同じ手順)。
3. CHANGELOG に FFmpeg の版を上げたことを書く。
