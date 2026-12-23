// Block & Image Video Player Web Converter: 人物の切り抜き (表示モード「人物を切り抜いて立体に (AI)」)。
// 動画のコマから、人物のいる範囲 (白 = 人物) を AI のモデルで求める。worker はそれを convert.py の --mask-dir に渡し、Windows 版と
// 同じように、その形をふくらませた立体 (inflate) にする。計算は全部この端末の中で行い、映像は外に送らない。
//
// モデルと実行部品 (onnxruntime-web の Wasm 版) は、このモードで作るときだけ、同じサイトの cutout/ から読む。置くのは
// scripts/fetch_cutout.py と build_web.py --cutout。置いていないサイト (BVP_CONFIG.cutout が無い) では、モードを出さない。
"use strict";

(() => {
  // モデルに渡す正方形の辺。コマ全体を縦横それぞれ縮めて渡す (モデルの説明のとおり。縦横比は保たない)
  const SIZE = 256;
  // Windows 版 (mvcodec/person.py) と同じ決まり: MASK_SMOOTHING・MASK_FOLLOW・SCENE_CUT_DIFF・ANIME_MIN_AREA
  const CONSTANTS = { smoothing: 0.4, follow: 0.3, cut: 40, minArea: 0.005 };
  const RUNTIME = "ort.wasm.min.js";
  const MODEL = "person.onnx";

  /** このサイトに、モデルと実行部品が置いてあるか。 */
  function available() {
    return Boolean(globalThis.BVP_CONFIG?.cutout);
  }

  function addScript(url) {
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = url;
      script.onload = () => resolve();
      script.onerror = () => { script.remove(); reject(new Error(url)); };
      document.head.append(script);
    });
  }

  /** モデルを読む関数を返す。2 回目からは同じものを返す。読めなかったときは覚えず、次に作るときに読み直す。 */
  function loader({ base = new URL("cutout/", document.baseURI).href, loadScript = addScript } = {}) {
    let model = null;
    let script = null;
    const load = async () => {
      await (script ??= loadScript(base + RUNTIME));
      const ort = globalThis.ort;
      ort.env.wasm.wasmPaths = base;
      ort.env.wasm.numThreads = 1; // GitHub Pages はスレッドを使える設定 (cross-origin isolation) にできない
      return { ort, session: await ort.InferenceSession.create(base + MODEL, { executionProviders: ["wasm"] }) };
    };
    return () => {
      model ??= load().catch((error) => {
        model = null;
        if (!globalThis.ort) script = null;
        throw error;
      });
      return model;
    };
  }

  /** モデルに渡す絵を描く canvas。width × height のコマに描くのと同じ座標で描けば、正方形に縮む (コマより細かい絵になる)。 */
  function picture(width, height) {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = SIZE;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.imageSmoothingQuality = "high";
    ctx.setTransform(SIZE / width, 0, 0, SIZE / height, 0, 0);
    return ctx;
  }

  /** RGBA の画素を、モデルに渡す並び (赤の面・緑の面・青の面、0〜1) にする。 */
  function planes(rgba) {
    const count = SIZE * SIZE;
    const out = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      out[i] = rgba[i * 4] / 255;
      out[i + count] = rgba[i * 4 + 1] / 255;
      out[i + 2 * count] = rgba[i * 4 + 2] / 255;
    }
    return out;
  }

  /** 場面が切り替わったか (前のコマとの平均の色の差。値は 0〜1 の画素)。 */
  function isCut(previous, current) {
    let sum = 0;
    for (let i = 0; i < current.length; i++) sum += Math.abs(current[i] - previous[i]);
    return (sum / current.length) * 255 > CONSTANTS.cut;
  }

  /** 前のコマの範囲とならして、ちらつきを減らす。大きく変わった所は、ならさずに今のコマに従う (残像を出さない)。 */
  function smooth(previous, current) {
    return current.map((value, i) => {
      const keep = CONSTANTS.smoothing * Math.max(0, 1 - Math.abs(value - previous[i]) / CONSTANTS.follow);
      return keep * previous[i] + (1 - keep) * value;
    });
  }

  /** 縮めた先のマス n 個それぞれに、元の画素 SIZE 個がどれだけかかるか: [[元の番号, 割合], …] の並び。 */
  function overlaps(n) {
    const scale = SIZE / n;
    return Array.from({ length: n }, (_, k) => {
      const from = k * scale;
      const to = from + scale;
      const cells = [];
      for (let i = Math.floor(from); i < Math.min(SIZE, Math.ceil(to - 1e-9)); i++) {
        cells.push([i, (Math.min(to, i + 1) - Math.max(from, i)) / scale]);
      }
      return cells;
    });
  }

  /** 確からしさ (SIZE × SIZE、0〜1) を面積の平均で width × height に縮め、0〜255 にする。 */
  function shrink(map, columns, rows) {
    const width = columns.length;
    const lines = new Float64Array(SIZE * width);
    for (let y = 0; y < SIZE; y++) {
      columns.forEach((cells, x) => {
        for (const [i, share] of cells) lines[y * width + x] += map[y * SIZE + i] * share;
      });
    }
    const out = new Uint8Array(width * rows.length);
    rows.forEach((cells, y) => {
      for (let x = 0; x < width; x++) {
        let value = 0;
        for (const [i, share] of cells) value += lines[i * width + x] * share;
        out[y * width + x] = Math.round(255 * Math.min(1, Math.max(0, value)));
      }
    });
    return out;
  }

  /** 1 本の動画の切り抜き。コマの順に add(SIZE × SIZE の RGBA) を呼ぶと、width × height の範囲 (0〜255) を返す。 */
  function track({ ort, session }, width, height) {
    const columns = overlaps(width);
    const rows = overlaps(height);
    let picture = null;
    let mask = null;
    let frames = 0;
    let empty = 0;
    return {
      async add(rgba) {
        const data = planes(rgba);
        const tensor = new ort.Tensor("float32", data, [1, 3, SIZE, SIZE]);
        const answer = (await session.run({ [session.inputNames[0]]: tensor }))[session.outputNames[0]];
        const found = Float32Array.from(answer.data);
        tensor.dispose();
        answer.dispose();
        mask = mask && !isCut(picture, data) ? smooth(mask, found) : found;
        picture = data;
        const out = shrink(mask, columns, rows);
        frames++;
        if (out.reduce((n, value) => n + (value >= 128), 0) < CONSTANTS.minArea * out.length) empty++;
        return out;
      },
      /** 切り抜いたコマの数と、人物が見つからなかったコマの数。 */
      summary: () => ({ frames, empty }),
    };
  }

  globalThis.Cutout = { SIZE, CONSTANTS, available, loader, picture, track };
})();
