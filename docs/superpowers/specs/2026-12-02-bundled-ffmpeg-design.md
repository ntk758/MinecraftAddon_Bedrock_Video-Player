# Windows 版に FFmpeg を同梱する — 設計

日付: 2026-12-02 / ブランチ: `feat/bundled-ffmpeg` (ワークツリー `D:\bvp_work\wt_ffmpeg`、v6.44.0 をマージした main 83158e8 から) /
対象の版: v6.44.0 の次 (CHANGELOG は「未リリース」に書き、文書は v6.44.0 の文の上で直す)

## 目的

Windows 版 (`build_standalone.py` で作る EXE を入れた `BlockVideoPlayer-vX.Y.Z-windows-x64.zip`) を解凍するだけで、
動画の変換まで使えるようにする。今は FFmpeg を別に入れる必要があり (`winget install Gyan.FFmpeg` か、EXE の隣に
`ffmpeg.exe` を置く)、はじめての人がつまずく所になっている (README・KNOWN_ISSUES の「ffmpeg が見つかりません」)。

## ゴール / ゴールでないもの / 失敗とみなすもの

- ゴール
  - リリースの zip の `BlockVideoPlayer/` に `ffmpeg.exe` が入り、FFmpeg を入れていない PC でも GUI・変換モードが動く。
  - FFmpeg の GPL にできるだけ沿う: zip にライセンスの全文と案内 (版・ビルドの設定・ソースの場所) を入れ、GitHub の
    リリースに FFmpeg 本体のソース (`ffmpeg-<版>.tar.xz`) を添付する (ユーザーが選んだ「A」)。
    静的に組み込まれた外部ライブラリ (x264・x265・libvorbis など) のソースは添付せず、版の一覧 (gyan の `README.txt`)
    とリンクで案内する。これは GPLv3 の「対応するソース」を厳密には満たさないことを承知で選んだ (2026-12-02、
    ユーザーが「A のまま」と確認)。そのため NOTICE には「完全に満たしている」とは書かず、必要な人は GitHub の Issue で
    連絡すれば提供すると書く。
  - 手元のビルドと CI のビルドが同じ中身になる (取得の処理は `build_standalone.py` 側にあり、テストできる)。
- ゴールでないもの
  - `ffprobe.exe`・`ffplay.exe` の同梱 (コードは ffprobe が無いときの代わりの処理をすでに持っている。サイズを抑える)。
  - Python で動かす版 (`video_player_gui.py` を直接起動) の FFmpeg の入れ方を変えること。今まで通り PATH か隣に置く。
  - 外部ライブラリ (x264 など) のソースの添付 (「C」は選ばなかった。案内ファイルからリンクする)。
  - FFmpeg の自動更新。版は手で上げる (下の「版を上げるとき」)。
  - GUI の文言 (10 言語の `build.ffmpeg_missing`・`wizard.fix.ffmpeg`・`hint.ffmpeg` など) の変更。同梱の ffmpeg.exe を
    消した・ウイルス対策ソフトに隔離されたときの直し方としても、Python 版の案内としても今の文言で正しい。(作り手の判断)
- 失敗とみなすもの (動いても駄目)
  - 中身を確かめずに取ってきた ffmpeg.exe を同梱する (sha256 を必ず確かめる)。
  - 取得に失敗したのに、FFmpeg 無しの zip が黙ってリリースされる。
  - LGPL 版を使って人物の切り抜き・プレビュー・MMD の書き出しが AMD 以外の PC で動かなくなる。

## 前提 (調べたこと)

- **探す処理はもうある**: `video_player_gui.py:317` の `get_ffmpeg_path()` は `sys._MEIPASS` (= `_internal`) →
  EXE の隣 → 今いるフォルダ → PATH の順。変換モードの `ffmpeg_found()` (`mvcodec/resources.py:29`) も、Windows では
  `sys.executable` と同じフォルダを見る (Windows の CreateProcess はそのフォルダを PATH より先に探す)。
  → EXE の隣に置けば、GUI も `--run-converter` も同梱の ffmpeg を先に使う。探す順番は変えない。
- **GPL 版が要る**: 人物の切り抜きは常に libx264 で書く (`mvcodec/person.py:1171`)。プレビュー動画 (`mvcodec/preview_video.py`)
  と MMD の書き出し (`mvcodec/mmd_video.py`) は h264_amf を先に試し、使えなければ libx264。音声は libvorbis
  (`video_player_gui.py:1659`、`image_mode/atlas.py:390`) と aac (内蔵)。LGPL のビルドには libx264 が無い。
  FFmpeg は別のプログラムとしてサブプロセスで呼ぶだけなので、本体の MIT ライセンスはそのまま。
- **配布元**: gyan.dev の release essentials (GPLv3、静的リンク、libx264・libx265・libvorbis・libopus・AMF 入り)。
  GitHub のミラー `GyanD/codexffmpeg` のリリース `9.1` の
  `https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip` (119,467,219 バイト、
  sha256 `b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd`。gyan.dev の `.sha256` と GitHub の digest が一致)。
- **ソース**: `https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz` (約 12 MB、`.asc` の署名あり)。gyan の 9.1 は FFmpeg の
  コミット `74e4393595` (9.1 のリリース) から作られている。
- **サイズ**: v6.43.1 の zip は 186,694,544 バイト (DirectML 版 PyTorch・onnxruntime 入り)。ffmpeg.exe 1 つで
  圧縮後おそらく +40 MB 前後 (実測して CHANGELOG・README に書く)。GitHub のリリースの添付は 1 ファイル 2 GB まで。

## 選んだ方法 (Approaches)

| 案 | 内容 | 良い点 | 欠点 |
|---|---|---|---|
| **1. `build_standalone.py` が取ってくる (採用)** | 版・URL・sha256 をリポジトリに書き、ビルドで取得→検証→EXE の隣に置く | 手元と CI で同じ zip。取得・検証を pytest で確かめられる | ビルドにネットが要る (手元の zip を渡すオプション・FFmpeg 無しのオプションで逃がす) |
| 2. `release.yml` の中だけで取ってくる | ワークフローの段で取得してコピー | いちばん簡単 | 手元のビルドに入らない。YAML の処理はテストできない |

配布元は gyan.dev (sha256 の公開・過去の版の保存・必要なエンコーダがそろう) を選んだ。BtbN は sha256 が無く、
自動ビルドの保存が「月の最後を 2 年」なので次点。どちらでもファイルが差し替えられれば sha256 で止まる。

ソースの扱い (ユーザーの選択): **A — FFmpeg 本体のソースをリリースに添付**。B (リンクだけ) は FFmpeg 自身の勧めより弱く、
C (外部ライブラリまで全部) はリリースが数百 MB 増えワークフローが複雑になるので選ばなかった。

## 設計

### 1. 固定する値と処理: 新しいモジュール `ffmpeg_bundle.py` (リポジトリの直下、`pack_metadata.py` と同じ並び)

- 定数: `VERSION = "9.1"`、`BUILD_URL`・`BUILD_SHA256`・`BUILD_SIZE` (essentials の zip)、`SOURCE_URL`・`SOURCE_SHA256`
  (`ffmpeg-9.1.tar.xz`。sha256 は実装のときに落として計算し、`.asc` の署名で確かめてから書く)、`SOURCE_NAME`。
- `download(url, dest, sha256)`: 一時ファイルに落とし、sha256 が合えば `dest` に移す。合わなければ一時ファイルを消して
  例外 (期待した値と実際の値をメッセージに入れる)。`dest` がすでにあって sha256 が合えば落とさない (キャッシュ)。
- `extract(zip_path, out_dir)`: essentials の zip から `bin/ffmpeg.exe` を `out_dir/ffmpeg.exe` に、ライセンスの
  全文 (zip の `LICENSE`) と gyan の `README.txt` (ビルドの全設定が書いてある) を `out_dir/ffmpeg-license/` に出す。
  zip の中の 1 段目のフォルダ名には頼らず、末尾が `bin/ffmpeg.exe` などのものを探す。見つからなければ例外。
  zip の中の名前に `..` や絶対パスがあっても `out_dir` の外には書かない (書き出すのは決めた 3 つだけ)。
- `write_notice(out_dir)`: `ffmpeg-license/NOTICE.txt` (英語と日本語) を書く: FFmpeg の版、GPLv3 であること、
  配布元の URL と sha256、ソースの場所 (この版の GitHub のリリースに添付した `ffmpeg-9.1.tar.xz`、上流の URL、
  gyan のビルドの元のコミット)、外部ライブラリの一覧とソースは `README.txt` と gyan.dev を見ること、
  外部ライブラリのソースが必要なら GitHub の Issue (`https://github.com/ntk758/MinecraftAddon_Bedrock_Video-Player/issues`)
  で連絡すれば提供すること、本体 (Block & Image Video Player) は MIT で FFmpeg は別のプログラムとして呼ぶだけであること。
  「GPL を完全に満たしている」とは書かない。
- 簡単なコマンド: `python ffmpeg_bundle.py source <dir>` で、ソースの tar.xz を取得・検証して `<dir>` に置く
  (リリースのワークフローが使う)。

### 2. `build_standalone.py`

- PyInstaller の後 (`--noconfirm` で `dist/BlockVideoPlayer` が作り直された後) に、`ffmpeg.exe` と
  `ffmpeg-license/` を `dist/BlockVideoPlayer/` (EXE の隣) に置く。`_internal` には入れない (ユーザーが見つけて
  差し替えられるように。探す順番では EXE の隣が 2 番目で、`_internal` には何も無いので同梱のものが使われる)。
- 取得した zip は `build/ffmpeg-cache/` に置き、次のビルドでは sha256 が合えば使い回す。
- オプション:
  - `--ffmpeg-zip PATH`: 手元にある essentials の zip を使う (sha256 は同じく確かめる)。
  - `--no-ffmpeg`: FFmpeg を入れずに作る (今までと同じ)。最後の表示で「FFmpeg は入っていない」と言う。
- 取得・検証に失敗したら、ビルドは失敗で終わる (黙って FFmpeg 無しにしない)。メッセージで `--ffmpeg-zip`・
  `--no-ffmpeg` を案内する。
- 最後の「※ ポータブル用 ffmpeg.exe を…」の表示は、同梱したかどうかで書き分ける。

### 3. `release.yml`

- `exe` ジョブ:
  - EXE を作った後、**同梱の FFmpeg で動画を 1 本変換**する段を足す (今の「画像 1 枚」の段はそのまま)。
    同梱の `ffmpeg.exe` で `testsrc` から数秒の mp4 を作り、PATH をシステムのフォルダだけにして (ランナーに
    入っているかもしれない別の ffmpeg を使わないように) `BlockVideoPlayer.exe --run-converter --input-video smoke.mp4 …`
    を `--ffmpeg` なしで動かし、出力ができたことを確かめる。
  - zip に `ffmpeg.exe`・`ffmpeg-license/NOTICE.txt`・`ffmpeg-license/LICENSE` が入っていることを確かめる。
- `release` ジョブ (ubuntu): `python ffmpeg_bundle.py source artifacts/` でソースを取得・検証し、
  `SHA256SUMS.txt` に含め、リリースに添付する。
- 説明文の「確認したこと」に「同梱の FFmpeg (9.1) で動画 1 本を変換できた」を足す。
- `notes_only` の流れは変えない。

### 4. 文書

(場所は v6.44.0 の文で `FFmpeg` を探して見つける。行番号は版で変わるので書かない)

- `README.md`: Windows 版の手順の 1 (「**FFmpeg は別に必要**」「FFmpeg is required separately」) を「FFmpeg 同梱
  (別に入れなくてよい)」に。必要なものの表と「FFmpeg のインストール」の節は Python 版向けと分かるように一言。
  EXE を作る節はビルドが FFmpeg を取ってくること・`--ffmpeg-zip`・`--no-ffmpeg`。FAQ の「ffmpeg が見つかりません」は、
  EXE なら ffmpeg.exe が消えていないか (ウイルス対策ソフトの隔離も) を見て zip を解凍し直す。クレジットに、同梱の
  FFmpeg は GPLv3 で `ffmpeg-license/` に案内があること。
- `PROJECT_STATUS.md`: 「FFmpeg は別に必要」→「FFmpeg 同梱」。
- `docs/COMPATIBILITY.md` の EXE の行、`docs/KNOWN_ISSUES.md` の「ffmpeg が見つかりません」の行。
- ストアの文: `docs/store/curseforge.md`、`docs/store/crafterscolony_ja.md`、`promo/curseforge/description.md`、
  `promo/crafterscolony/article_ja.md` の FFmpeg を別に入れる案内。
  文の磨きは `humanizer` を使う (言っている内容は変えない)。
- `docs/RELEASING.md`: リリースに FFmpeg のソースが添付されること、EXE の確認に動画 1 本が増えたこと、
  「FFmpeg の版を上げるとき」の手順 (下)。
- `CHANGELOG.md` の「未リリース」に追加 (zip が何 MB 増えたかの実測値も)。

### 5. 版を上げるとき (`docs/RELEASING.md` に書く)

`ffmpeg_bundle.py` の `VERSION`・URL・sha256・サイズを新しい版のものにする (gyan の `.sha256` と GitHub の digest が
一致することを確かめる。ソースは `.asc` を確かめる)。手元で `build_standalone.py` を動かし、動画を 1 本変換して確かめる。

## テスト (TDD、`tests/`)

ネットには出ない。テストの中で小さな偽の zip・tar を作り、URL の取得は差し替える。

- `download`: sha256 が合うと置く / 合わないと例外で、一時ファイルも `dest` も残らない / キャッシュが合えば取りに行かない /
  キャッシュが壊れていれば取り直す。
- `extract`: 1 段目のフォルダ名が違っても `bin/ffmpeg.exe` を見つける / `ffmpeg.exe` か `LICENSE` が無ければ例外 /
  `..` を含む名前があっても外に書かない。
- `write_notice`: 版・ソースの名前・GPLv3・URL が入る。
- `build_standalone`: PyInstaller を差し替えて、EXE の隣に `ffmpeg.exe`・`ffmpeg-license/` ができる /
  `--no-ffmpeg` では作らない / 取得に失敗するとビルドが失敗する / `--ffmpeg-zip` が使われる。
- 定数: `BUILD_URL`・`SOURCE_URL` が https で、版の文字が URL に入っている (版を上げるときの書き忘れを防ぐ)。
- `release.yml`: ソースの添付と動画の変換の段があること (既存のワークフローのテストのやり方に合わせる)。
- 全体: `python -m pytest -q -p no:cacheprovider` がすべて通る。

## 作り手に任せること

- `ffmpeg_bundle.py` の関数の細かい形 (引数名・例外の型)。既存の `pack_metadata.py`・`scripts/` の書き方に合わせる。
- 取得に使う方法 (`urllib.request` など。追加のライブラリは入れない)。
- `release.yml` の動画の変換の段の細かい引数 (幅・高さ・秒数)。今の画像 1 枚の段に合わせる。
- 偽の zip の作り方などテストの組み立て。
