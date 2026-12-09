# MMD の GPU の描き手と姿勢のまとめ計算 (2026-12、案 C の 1 段目)

計画: `docs/superpowers/plans/2026-12-06-gpu-pack-build-stage1.md`。測った値は `docs/PERFORMANCE.md` の 7 章。

## 何を作ったか

- `mvcodec/mmd_render_gpu.py`: wgpu (WGSL) の描き手。CPU の描き手 (`mmd_render.render`) と同じ式 (トゥーン・スフィア・鏡面・材質モーフの色・輪郭線の殻・深さの剥がしで最大 8 層の半透明・PCF のセルフシャドウ・地面の影) を GPU で描きます。どの三角形を描くか (`_build_mesh`)・影の地図の向きと格子 (`shadow_frame`)・最後の重ね合わせと縮小は CPU (numpy) のままです。
- `Poser.pose_many` / `pose_many_before_physics` / `finish_pose`: 物理の前のボーンを 256 コマずつまとめて numpy で計算します。物理と「物理後」のボーンは 1 コマずつ。
- `mmd_video.render_video` の `renderer` (`cpu` / `gpu`) と `pose` (`sequential` / `batched`)。GPU が使えない・大きさが GPU の上限を超える・準備に失敗したときは、理由をログと report (`renderer_fallback`) に出して CPU で描きます。
- カメラの VMD があるときは、姿勢ができたコマから描き始めます (`render_overlapped`)。重ねない版と PNG のバイト列が同じことをテストで確かめています。

## 測った結果のまとめ

5 秒の 720p では、合計が 99.8 秒 (CPU) から 78.7 秒 (GPU) でした。設計書の見込み (約 35 秒) には届いていません。GPU の 1 コマ 0.42 秒の大半は、読み戻した後の numpy の重ね合わせと縮小です (7.1 節)。

## 次にすること (推測を含む)

1. 最後の重ね合わせ (背景・地面の影・半透明の層・縮小・アルファを戻す) を GPU のシェーダーに移し、読み戻しを 1 回・最終の大きさにする。1 コマ 0.1 秒前後になる見込み (推測)。
2. 物理ありの姿勢は物理そのものが大半なので、まとめ計算では 2 割ほどしか縮まない。物理の速さは別の計画。
3. EXE に wgpu を入れるか (大きさとドライバーの差の確認が要る)。今の EXE では「GPU で速く作る」を選んでも CPU で描く。
