# MMD の GPU の描き手と姿勢のまとめ計算 (2026-12、案 C の 1 段目)

計画: `docs/superpowers/plans/2026-12-06-gpu-pack-build-stage1.md`。測った値は `docs/PERFORMANCE.md` の 7 章。

## 何を作ったか

- `mvcodec/mmd_render_gpu.py`: wgpu (WGSL) の描き手。CPU の描き手 (`mmd_render.render`) と同じ式 (トゥーン・スフィア・鏡面・材質モーフの色・輪郭線の殻・深さの剥がしで最大 8 層の半透明・PCF のセルフシャドウ・地面の影) を GPU で描きます。どの三角形を描くか (`_build_mesh`)・影の地図の向きと格子 (`shadow_frame`) は CPU (numpy) のままです。最後の重ね合わせと縮小は、2 段目で計算シェーダーに移しました。
- `Poser.pose_many` / `pose_many_before_physics` / `finish_pose`: 物理の前のボーンを 256 コマずつまとめて numpy で計算します。物理と「物理後」のボーンは 1 コマずつ。
- `mmd_video.render_video` の `renderer` (`cpu` / `gpu`) と `pose` (`sequential` / `batched`)。GPU が使えない・大きさが GPU の上限を超える・準備に失敗したときは、理由をログと report (`renderer_fallback`) に出して CPU で描きます。
- カメラの VMD があるときは、姿勢ができたコマから描き始めます (`render_overlapped`)。重ねない版と PNG のバイト列が同じことをテストで確かめています。

## 測った結果のまとめ

5 秒の 720p では、合計が 99.8 秒 (CPU) から 78.7 秒 (GPU) でした。設計書の見込み (約 35 秒) には届いていません。GPU の 1 コマ 0.42 秒の大半は、読み戻した後の numpy の重ね合わせと縮小です (7.1 節)。

## 次にすること (推測を含む)

1. (2 段目で済み、2026-12-09) 最後の重ね合わせを WGSL の計算シェーダー `cs_mix` に移し、読み戻しを最終の大きさの 1 回にした。中間テクスチャもコマの間で使い回す。描く 1 コマは 0.490 秒から 0.064〜0.070 秒、5 秒 720p の描く時間は 63.0 秒から 12.4〜13.0 秒 (`docs/PERFORMANCE.md` 7 章)。1 段目の numpy の合成との差は各チャンネル 1 以内 (テスト `test_gpu_mix_matches_the_numpy_mix`)。残りは CPU での三角形の組み立て (1 コマ約 0.05 秒) で、次に速くするならここ (GPU に移すか、次のコマの組み立てと GPU の描画を重ねる)。
2. 物理ありの姿勢は物理そのものが大半なので、まとめ計算では 2 割ほどしか縮まない。物理の速さは別の計画。
3. EXE に wgpu を入れるか (大きさとドライバーの差の確認が要る)。今の EXE では「GPU で速く作る」を選んでも CPU で描く。
