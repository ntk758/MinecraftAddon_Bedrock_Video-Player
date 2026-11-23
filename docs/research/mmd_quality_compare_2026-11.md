# MMD の見た目を比べるしくみ (Block と Rendered、2026-11-23)

`scripts/compare_mmd_quality.py` で、同じモデル・踊り・時刻・カメラで Block Mode の段 (64〜512 ボクセル) と Rendered Mode の大きさ
(720p〜2160p) を描き、並べた絵・差の絵・数値・自動の確かめを出す。**ここの絵と数値は PC の上で描いたもの。Minecraft の中の見え方ではない。**

## 動かし方

```powershell
python scripts/compare_mmd_quality.py --pmx D:/bvp_work/assets/alicia/MMD/Alicia_solid.pmx --motion "D:/bvp_work/assets/alicia/MMD Motion/2分ループステップ1.vmd" -o docs/research/mmd_quality_compare_2026-11 --images-dir docs/images --prefix compare --times 1.5,4.0,6.5 --jobs 4 --body-px 400 --crop-px 160
```

- `--baseline <前の report.json>` を付けると、前の結果からの差 (delta) も入る。直したあとの比べは、同じコマンドに `--baseline` を足す。
- `--block` (ボクセル)・`--render` (大きさ) で描くものを選べる。`--canvas` は数値を測る共通の大きさ (既定 1080p)。
- 結果: `report.json` (環境・入力・設定・時間・ピーク RAM・数値の全部)、`summary.md` (表)、`docs/images/compare_t<n>_body.png`
  (全身を並べた絵。リポジトリには半分の大きさで入れた)、`compare_t<n>_crops.png` (顔・目・髪・手を、それぞれの元の画素で切り出して並べた絵)。

## 何を測るか

- 基準 (reference): Rendered を 2160p・縦横 2 倍で描いた絵。Block の基準も同じ絵 (Block が真似るもの)。
- PSNR・SSIM: 基準との色の近さ (numpy で計算。`mvcodec/image_metrics.py`)。輪郭 F: 輪郭の画素がどれだけ重なるか。シルエット IoU: 人の形の重なり。
- 欠け: 基準のシルエット (縁を 1 画素削った芯) のうち、覆っていない割合。
- にじみ: 髪・顔・肌・服・目の場所ごとに、その場所の基準の色 (k-means のパレット) から遠い色の画素の割合。
- ちらつき: 連番のコマの間の差の最大 ÷ 中央値を、基準の動きの同じ値で割ったもの (1 に近いほど基準と同じ動き方)。
- 空・壊れた絵: NaN・全部透明・一色だけの絵を見つける。

## 1 回目の結果 (main の dc5abcc、髪の直しの前)

`docs/research/mmd_quality_compare_2026-11/summary.md` に表がある (Alicia、時刻 1.5・4.0・6.5 秒、物理 standard、無表情、
`--jobs 4`。Intel 24 コア 32 スレッド・RAM 31.7 GB・RX 9070 XT・Python 3.13.14・numpy 2.4.6・FFmpeg 9.0.1、全体 227 秒)。

- Block は段を上げるほど全部の数値が良くなる (SSIM 0.749 → 0.876、輪郭 F 0.266 → 0.904)。髪のにじみは 64 で 9.0 %、384・512 で 0.8 %。
- **Rendered の数値は 1080p より上の違いを表さない。** 数値は全部 1920×1080 にそろえて測る。1080p は縦横 2 倍で描く (実質 3840×2160 を縮める)
  ので、2160p (縦横 1 倍) を縮めた絵と同じになり、PSNR・SSIM が一致する。1440p は 2 回縮めるぶん低く出る。大きさの違いを見るのは、
  元の画素で切り出した `compare_t<n>_crops.png` か、`--canvas 2160p` で測り直したもの。
- 1 回目は数値の目安を決めるためのもの。「良くなった」と言うには、同じコマンドに `--baseline` を付けた結果と、絵を並べて見ることの両方が要る。

## 限界

- 数値は絵を見る代わりにならない。にじみの割合は、髪の模様のような「場所の中の別の色」も数える。
- Block の絵は PC の上でボクセルを描いたもの (Minecraft の板の描き方・光・テクスチャの拡大とは違う)。Minecraft の中の見え方・fps は未確認。
- 基準は自分の描き手 (numpy) の絵。MMD 本体や Blender の絵とは比べていない (docs/research/mmd_renderer_options_2026-11.md)。
