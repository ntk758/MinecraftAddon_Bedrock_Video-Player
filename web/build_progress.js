// Block & Image Video Player Web Converter: 作っている間の％と残り時間の計算
// Windows 版の build_progress.py と同じ手順で、同じテストデータ (tests/data/build_progress_cases.json) で同じ結果になる。
// どちらかを変えたら、もう片方も変える。画面・時計には触らない (時刻 (秒) は app.js が渡し、ui.js が描く)。
// 設計: docs/superpowers/specs/2026-12-23-build-progress-eta-design.md
"use strict";

(() => {
  // 今の段階の速さは、直近のこの秒数か、その段階で測った時間の RECENT_SHARE の長いほうで測る
  const RECENT_SECONDS = 10;
  const RECENT_SHARE = 0.5;
  // 速さとして使うのに要る、測った時間 (秒)
  const MIN_MEASURED = 1;
  // 表示する残り時間を、計算した値へ近づける時定数 (秒)
  const SMOOTHING_SECONDS = 4;
  // 進捗が届く間隔の何倍まで、届かなくても減らし続けるか (少なくとも MIN_GRACE 秒)
  const GRACE_GAPS = 2;
  const MIN_GRACE = 2;
  // 今回の速さによる初期値の補正の範囲
  const CORRECTION_RANGE = [0.05, 50];
  // 同じ種類の処理をまだ測れていないとき、別の種類の処理が速く終わったことでは、これより小さく補正しない。
  // 自動パレットの解析は、同じ PC でも場面の数で 10 倍近く変わり、速く終わっても次の変換が速いとは限らない
  const OTHER_GROUPS_FASTEST = 0.8;
  // 履歴: 条件ごとに直近の数・覚えておく条件の数
  const HISTORY_LENGTH = 5;
  const HISTORY_KEYS = 200;
  // 分の表示を変える、ずれの大きさ (分)
  const MINUTE_MARGIN = 0.6;
  const LESS_THAN_A_MINUTE_MARGIN = 0.2;

  function median(values) {
    const ordered = [...values].sort((a, b) => a - b);
    const middle = Math.floor(ordered.length / 2);
    return ordered.length % 2 ? ordered[middle] : (ordered[middle - 1] + ordered[middle]) / 2;
  }

  const isRate = (value) => typeof value === "number" && Number.isFinite(value) && value > 0;

  /** 保存してあった履歴のうち、読める分だけ ({条件: [1 単位あたりの秒 (新しい順)]})。壊れていれば空。 */
  function cleanHistory(data) {
    if (!data || typeof data !== "object" || Array.isArray(data)) return {};
    const cleaned = {};
    for (const [key, values] of Object.entries(data)) {
      const rates = Array.isArray(values) ? values.filter(isRate).slice(0, HISTORY_LENGTH) : [];
      if (rates.length) cleaned[key] = rates;
    }
    return cleaned;
  }

  /** 履歴に [条件, 1 単位あたりの秒] を足したもの。使った条件は最後に置き、古い条件から忘れる。 */
  function addRecords(history, records) {
    const result = new Map(Object.entries(cleanHistory(history)));
    for (const [key, rate] of records) {
      if (!isRate(rate)) continue;
      const past = result.get(key) ?? [];
      result.delete(key);
      result.set(key, [rate, ...past].slice(0, HISTORY_LENGTH));
    }
    return Object.fromEntries([...result].slice(-HISTORY_KEYS));
  }

  /** 画面に出す分。0 は「1 分未満」。前に出した分から少しずれただけでは変えない。 */
  function shownMinutes(seconds, previous = null) {
    const minutes = seconds / 60;
    if (minutes < 1) return 0;
    if (previous === 0 && minutes < 1 + LESS_THAN_A_MINUTE_MARGIN) return 0;
    if (previous && Math.abs(minutes - previous) <= MINUTE_MARGIN) return previous;
    return Math.max(1, Math.floor(minutes + 0.5));
  }

  /** 1 回の作成の進み具合。出来事 (begin・report・end など) を受け取り、tick で画面に出す値を返す。段階の形は build_progress.py と同じ。 */
  class Tracker {
    constructor(stages, history = null, now = 0, videos = 1) {
      this.stages = stages.map((stage) => ({ ...stage }));
      this.history = cleanHistory(history);
      this.start = now;
      this.videos = videos;
      this.current = null;
      this.leftOut = new Map(); // 始まらなかったので外した段階 (名前 → 段階)
      this.used = {}; // 使った CPU/GPU (知らせた処理 → 名前)
      this.state = "calculating";
      this.percent = null;
      this.shown = null;
      this.minutes = null;
      this.lastTick = now;
      this.endedAt = null;
    }

    // ---- 出来事
    find(id) { return this.stages.find((s) => s.id === id) ?? null; }

    /** もう来ないと見て外した段階が、思っていた順番より後に始まった: 今の段階の次に戻す (時間を、ほかの段階の分にしない)。 */
    bringBack(id) {
      const stage = this.leftOut.get(id) ?? null;
      if (stage) {
        this.leftOut.delete(id);
        const after = this.stages.findLastIndex((s) => s === this.current || s.ended !== undefined);
        this.stages.splice(after + 1, 0, stage);
      }
      return stage;
    }

    begin(id, now) {
      const stage = this.find(id) ?? this.bringBack(id);
      if (!stage || stage.ended !== undefined) return;
      if (this.current && this.current !== stage) this.end(this.current.id, now);
      // 前に並べた段階のうち、始まらなかったもの (音声の無い動画の音声など) は、もう来ないので外す。別の動画の分は残す
      const place = this.stages.indexOf(stage);
      const kept = this.stages.filter((s, i) => i >= place || s.began !== undefined || s.since !== undefined
        || (stage.video !== null && s.video !== stage.video));
      for (const s of this.stages) if (!kept.includes(s)) this.leftOut.set(s.id, s);
      this.stages = kept;
      // 裏で先に始まっていた仕事 (background) は、その時から数える
      stage.began = stage.since ?? now;
      stage.samples = [[stage.began, 0]];
      this.current = stage;
    }

    /** ほかの段階と同時に進む仕事 (Python の読み込み) が since から始まっている。 */
    background(id, since) {
      const stage = this.find(id);
      if (stage) stage.since = since;
    }

    report(id, done, total, now) {
      const stage = this.find(id) ?? this.leftOut.get(id);
      if (!stage || stage.ended !== undefined) return;
      if (stage !== this.current) this.begin(id, now);
      if (total) {
        stage.units = total;
        // 本当のコマ数が分かった: 同じ動画の、まだ始まっていない段階も直す (途中で切れた動画など)
        if (stage.frames) {
          for (const other of this.stages) {
            if (other.frames && other.video === stage.video && other.began === undefined) other.units = total;
          }
        }
      } else if (stage.units !== null && done > stage.units) stage.units = done;
      if (done > stage.samples[stage.samples.length - 1][1]) stage.samples.push([now, done]);
    }

    end(id, now) {
      const stage = this.find(id);
      if (!stage || stage.ended !== undefined) return;
      stage.ended = now;
      if (stage.since !== undefined) stage.began ??= stage.since;
      if (stage === this.current) this.current = null;
    }

    /** 作り始めた後に分かったこと (量・条件) を入れる。数えた量があれば、そちらを使う。 */
    update(id, changes) {
      const stage = this.find(id) ?? this.leftOut.get(id);
      if (stage && stage.ended === undefined && (stage.samples?.length ?? 0) < 2) {
        Object.assign(stage, changes);
        this.nameDevice(stage);
      }
    }

    /** 処理 source が実際に使った CPU/GPU。その処理の、まだ終わっていない段階の条件に入れる。 */
    device(name, source = "convert") {
      this.used[source] = name;
      for (const stage of this.stages) this.nameDevice(stage);
    }

    /** 条件の最後が "-" (関係ない) でなければ、使った CPU/GPU にする。 */
    nameDevice(stage) {
      const name = this.used[stage.device_from ?? "convert"];
      const cut = stage.key.lastIndexOf("|");
      if (name && stage.ended === undefined && cut > 0 && stage.key.slice(cut + 1) !== "-") stage.key = `${stage.key.slice(0, cut)}|${name}`;
    }

    /** 作れなかった動画の残りの段階を外す。 */
    dropVideo(video) {
      if (this.current && this.current.video === video) this.current = null;
      this.stages = this.stages.filter((s) => s.video !== video || s.ended !== undefined);
      for (const [id, s] of this.leftOut) if (s.video === video) this.leftOut.delete(id);
    }

    finish(now) { this.close("done", now); }

    stop(now) { this.close("stopped", now); }

    close(state, now) {
      if (state === "done" && this.current) this.end(this.current.id, now);
      this.state = state;
      this.endedAt = now;
      this.shown = null;
      this.minutes = null;
    }

    // ---- 見込み
    defaultRate(stage) {
      const value = stage.default;
      return value && typeof value === "object" ? value[stage.key.endsWith("|gpu") ? "gpu" : "cpu"] : value;
    }

    /** 同じ条件の直近の速さ (この作成で終わった段階も入れる)。まだどちらを使うか分からない「自動」は、後に使ったほうの条件で探す。 */
    past(key) {
      let wanted = key;
      if (key.endsWith("|auto")) {
        const names = ["cpu", "gpu"].map((name) => key.slice(0, -"auto".length) + name);
        const used = Object.keys(this.history).filter((k) => names.includes(k));
        if (used.length) wanted = used[used.length - 1];
      }
      const ended = this.records().filter(([used]) => used === wanted).map(([, rate]) => rate).reverse();
      return [...ended, ...(this.history[wanted] ?? [])].slice(0, HISTORY_LENGTH);
    }

    /** 今回測った [秒, 量]。終わった段階は全部、今の段階は最初の知らせから後 (準備の時間で、後の段階を見込みすぎない)。 */
    measured(stage) {
      if (stage.began === undefined) return [0, 0];
      if (stage.ended !== undefined) return [stage.ended - stage.began, stage.units || 0];
      if (stage.samples.length < 2) return [0, 0];
      const first = stage.samples[1];
      const last = stage.samples[stage.samples.length - 1];
      return [last[0] - first[0], last[1] - first[1]];
    }

    /** 初期値に掛ける、今回の速さ。同じ種類の処理で測れていればそれだけで、無ければ全体で。測れていなければ null。 */
    correction(group) {
      for (const [only, fastest] of [[group, CORRECTION_RANGE[0]], [null, OTHER_GROUPS_FASTEST]]) {
        let actual = 0;
        let expected = 0;
        for (const stage of this.stages) {
          const rate = this.defaultRate(stage);
          const [seconds, units] = this.measured(stage);
          if (rate && units && stage.group !== null && (only === null || stage.group === only)) {
            actual += seconds;
            expected += rate * units;
          }
        }
        if (actual >= MIN_MEASURED && expected > 0) {
          return Math.min(Math.max(actual / expected, fastest), CORRECTION_RANGE[1]);
        }
      }
      return null;
    }

    /** 段階の全体の見込み (秒)。材料が無ければ null。 */
    estimate(stage) {
      if (stage.units === null) return null;
      const past = this.past(stage.key);
      if (past.length) return median(past) * stage.units;
      const rate = this.defaultRate(stage);
      const correction = this.correction(stage.group);
      return rate === null || rate === undefined || correction === null ? null : rate * stage.units * correction;
    }

    /** samples ([[時刻, 済んだ数]]) の、直近の 1 単位あたりの秒。測った時間が足りなければ null。 */
    static recentRate(samples) {
      if (samples.length < 2) return null;
      const [when, done] = samples[samples.length - 1];
      const measured = when - samples[0][0];
      if (measured < MIN_MEASURED) return null;
      const since = when - Math.max(RECENT_SECONDS, measured * RECENT_SHARE);
      let base = samples[0];
      for (let i = samples.length - 2; i >= 0; i--) {
        if (samples[i][0] <= since) { base = samples[i]; break; }
      }
      return (when - base[0]) / (done - base[1]);
    }

    /** [今の段階の残り秒か null, 進捗が止まっているか]。 */
    currentRemaining(now) {
      const stage = this.current;
      if (stage.units === null) return [null, false];
      // 速さは、最初の知らせから後で測る (始まってから最初の知らせまでには、モデルの読み込みなどの準備が入っている)
      let samples = stage.samples.slice(1);
      let rate = Tracker.recentRate(samples);
      if (rate === null) {
        const estimate = this.estimate(stage);
        const spent = now - stage.began;
        // 知らせが 1 つしか無い間は見込みを使い、見込みが無いか、もう過ぎていれば、始まりからの速さで測る
        if (estimate === null || (spent > estimate && samples.length)) {
          samples = stage.samples;
          rate = Tracker.recentRate(samples);
          if (rate !== null && estimate !== null) {
            // 長い準備の後の最初の 1 コマで、残りを何十倍にも見込まない: 済んだ割合だけ、今回の速さを信じる
            const share = Math.min(1, samples[samples.length - 1][1] / stage.units);
            rate = share * rate + ((1 - share) * estimate) / stage.units;
          }
        }
        if (rate === null) return estimate === null ? [null, false] : [Math.max(0, estimate - spent), spent > estimate];
      }
      const [when, done] = samples[samples.length - 1];
      const grace = Math.max(MIN_GRACE, (GRACE_GAPS * (when - samples[0][0])) / (samples.length - 1));
      const silent = now - when;
      return [Math.max(0, (stage.units - done) * rate - Math.min(silent, grace)), silent > grace];
    }

    /** [残り秒か null, 進捗が止まっているか]。 */
    remaining(now) {
      let total = 0;
      let stalled = false;
      if (this.current) {
        [total, stalled] = this.currentRemaining(now);
        if (total === null) return [null, false];
      }
      for (const stage of this.stages) {
        if (stage.ended !== undefined || stage === this.current) continue;
        let estimate = this.estimate(stage);
        if (estimate === null) return [null, false];
        // 裏で進んでいる: 前の段階の間に終わる分は待たない
        if (stage.since !== undefined) estimate = Math.max(0, estimate - (now - stage.since) - total);
        total += estimate;
      }
      return [total, stalled];
    }

    // ---- 画面に出す値

    /** 名前を出す段階: 今の段階。段階の間なら次の段階、もう無ければ最後の段階。 */
    shownStage() {
      return this.current ?? this.stages.find((s) => s.ended === undefined && s.since === undefined)
        ?? this.stages[this.stages.length - 1] ?? null;
    }

    tick(now) {
      const elapsed = (this.endedAt ?? now) - this.start;
      if (this.state === "calculating" || this.state === "running") {
        const [raw, stalled] = this.remaining(now);
        const step = Math.max(0, now - this.lastTick);
        this.lastTick = now;
        if (raw !== null) {
          if (this.shown === null) {
            this.shown = raw;
          } else {
            this.shown = Math.max(0, this.shown - (stalled ? 0 : step));
            this.shown += (raw - this.shown) * (1 - Math.exp(-step / SMOOTHING_SECONDS));
          }
          this.state = "running";
          const whole = elapsed + this.shown;
          const percent = whole > 0 ? Math.floor((100 * elapsed) / whole) : 0;
          this.percent = Math.max(this.percent ?? 0, Math.min(99, percent));
          this.minutes = shownMinutes(this.shown, this.minutes);
        }
      } else if (this.state === "done") {
        this.percent = 100;
      }
      const stage = this.endedAt === null ? this.shownStage() : null;
      return { state: this.state, percent: this.percent, seconds: this.shown, minutes: this.minutes, elapsed,
               label: stage ? stage.label : null, video: stage ? stage.video : null, videos: this.videos };
    }

    /** 履歴に書く [条件, 1 単位あたりの秒]。終わった段階だけ。 */
    records() {
      const result = [];
      for (const stage of this.stages) {
        if (stage.ended === undefined || stage.began === undefined || !stage.units) continue;
        const seconds = stage.ended - stage.began;
        if (seconds > 0 && !stage.key.endsWith("|auto")) result.push([stage.key, seconds / stage.units]);
      }
      return result;
    }
  }

  // ---- ブラウザ版の段階

  // 履歴が無いときの初期値: 1 単位 (コマ・秒・1 回) あたりの秒 [決まった分, 1000 マス (画像モードは画素) あたり]。
  // Ryzen 9・Chromium で測った値で、使うときは今回の速さで補正する (docs/research/progress_eta.md)
  const RATES = {
    seek: [0.022, 0.000038], // 動画のコマを 1 枚出す (元の映像の 1000 画素あたり)
    image_png: [0, 0.00006], audio: [0.018, 0], python: [4, 0],
    analyze_auto: [0.0075, 0.0001], analyze: [0.0004, 0.00007], convert: [0.007, 0.0024], convert_vox: [0.005, 0.0005],
    mmd: [0.07, 0], mmd_voxels: [0.08, 0], check: [0.003, 0.0006], check_volume: [0.003, 0.0005], check_vox: [0.002, 0.00015],
    assemble: [0.0003, 0],
    image: [0.0008, 0.00002], image_sheets: [0.0002, 0.00016], image_sheets_best: [0.0002, 0.0007],
  };
  // だまし絵の人物の長い辺の上限 (worker.js の STAGE_MAX_SIDE)・後ろの壁のおおよその広さ (人物の何倍か。mvcodec/stage.py)
  const STAGE_MAX_SIDE = 80;
  const STAGE_WALL = 3;

  const AT_LEAST_ONE = (count) => Math.max(1, Math.floor(count));

  /** 音声だけの項目のコマ数 (web/audio_only.js の stillFrameCount と同じ)。 */
  const stillFrames = (seconds) => Math.max(0, Math.ceil(seconds - 1e-9)) + 1;

  /**
   * 作る順に並べた段階の一覧。無い段階は入れない。items の 1 つは {id, kind: "video"|"audio"|"image"|"vox"|"mmd",
   * video (何本目か), seconds (分からなければ null), frames (数えた後のコマ数), source (元の映像の大きさ), size・cells (.vox と MMD)}。s は app.js の settings()。
   * extra は {python: Python をまだ読み込んでいる, background: 背景の映像 ({seconds, frames}), imagePlan: 画像モードの予算}。
   */
  function webStages(items, s, extra = {}) {
    const stages = [];
    const marks = (s.flatAreas ? ":flat" : "") + (s.perceptual ? "" : ":raw");
    const key = (kind, method = "-", size = "-", dither = "-", device = "-") => [kind, method, size, dither, device].join("|");
    const rate = (kind, cells = 0) => RATES[kind][0] + (RATES[kind][1] * cells) / 1000;
    const add = (id, kind, units, seconds, condition, { label = kind, video = null, group = "python", frames = false } = {}) =>
      stages.push({ id, kind, label, video, units, key: condition, default: seconds, group, frames });
    /** 動画のコマを 1 枚出す秒 (source は元の映像の大きさ "横x縦")。 */
    const seekRate = (source) => {
      const [width, height] = String(source ?? "1280x720").split("x").map(Number);
      return rate("seek", width * height || 0);
    };
    const screenSize = `${s.width}x${s.height}`;
    const cells = s.width * s.height;

    const convert = (item, video, prefix, label, units, { mode, size, area, dither }) => {
      const method = `${mode}:${s.palette}${marks}`;
      if (mode !== "vox") {
        // 自動パレットは場面ごとに作るので、時間はコマの数より動画の長さで決まる (1 コマあたりは fps に反比例)
        const auto = s.palette === "auto";
        add(`${item.id}:${prefix}analyze`, "analyze", units, auto ? (rate("analyze_auto", area) * 10) / s.fps : rate("analyze", area),
            key("analyze", auto ? `${method}@${s.fps}` : method, size, dither, "cpu"),
            { label: label ?? "analyze", video, group: auto ? "palette" : "python", frames: prefix !== "bg." });
      }
      add(`${item.id}:${prefix}convert`, "convert", units, rate(mode === "vox" ? "convert_vox" : "convert", area),
          key("convert", method, size, dither, "cpu"), { label: label ?? "convert", video, frames: prefix !== "bg." });
    };

    if (extra.python) add("python", "python", 1, rate("python"), key("python"), { label: "start", group: null });
    const background = extra.background ?? null;
    const backgroundFrames = !background ? 0 : background.frames
      ?? (background.seconds == null ? null : AT_LEAST_ONE(background.seconds * s.fps));
    if (background) {
      add("bg:frames", "frames", backgroundFrames, seekRate(), key("frames", "background"), { group: "page" });
      add("bg:audio", "audio", background.seconds ?? null, rate("audio"), key("audio"), { group: "page" });
    }
    // 何本目かは、作れなかった項目を外した後も変えない (item.video)
    const numbers = items.map((item, n) => item.video ?? n + 1);
    const counts = items.map((item) => {
      if (item.frames != null) return item.frames;
      if (item.kind === "image") return 1;
      if (item.seconds == null) return null;
      if (item.kind === "audio") return stillFrames(item.seconds);
      return item.kind === "mmd" ? AT_LEAST_ONE(item.seconds * s.fps + 1e-6) + 1 : AT_LEAST_ONE(item.seconds * s.fps);
    });
    for (const [n, item] of items.entries()) {
      const video = numbers[n];
      if (item.kind === "video") {
        add(`${item.id}:frames`, "frames", counts[n], seekRate(item.source), key("frames", item.source ?? "-", screenSize),
            { video, group: "page", frames: true });
      }
      if (item.kind === "video" || item.kind === "audio") {
        add(`${item.id}:audio`, "audio", item.seconds, rate("audio"), key("audio"), { video, group: "page" });
      }
    }
    // 画像モード: 元の映像のコマがある項目だけ (worker.js の buildImageAddon)。高画質なら、予算の大きさでコマを取り直す
    const pictures = s.imageMode && s.target !== "legacy" ? items.filter((item) => item.kind !== "vox" && item.kind !== "mmd") : [];
    const full = s.imageFullSize ? pictures.filter((item) => item.kind === "video") : [];
    const plan = extra.imagePlan ?? null;
    const imageCounts = pictures.map((item) => {
      const index = full.indexOf(item);
      if (index < 0) return counts[items.indexOf(item)];
      // 予算 (Python が計算する) が分かるまでは、頼む fps (30) のままと見込む
      const seconds = plan?.seconds?.[index] ?? item.seconds;
      return seconds == null ? null : AT_LEAST_ONE(seconds * (plan?.fps ?? 30) + 1e-6);
    });
    const [imageWidth, imageHeight] = full.length ? [plan?.width ?? 512, plan?.height ?? Math.round((512 * s.height) / s.width)]
      : [s.width, s.height];
    // 小さい端末用の絵も入れるときは、同じコマから小さい順に 2 回作る。大きさは予算 (plan.sizes) が決まるまで、小さいほうを半分と見込む
    const imageSizes = !full.length ? [[imageWidth, imageHeight]] : plan?.sizes?.map(([, width, height]) => [width, height])
      ?? (s.imageBothTiers ? [[Math.round(imageWidth / 2), Math.round(imageHeight / 2)]] : []).concat([[imageWidth, imageHeight]]);
    for (const item of full) {
      add(`${item.id}:image_frames`, "image_frames", imageCounts[pictures.indexOf(item)],
          seekRate(item.source) + rate("image_png", imageWidth * imageHeight),
          key("image_frames", item.source ?? "-", `${imageWidth}x${imageHeight}`), { video: numbers[items.indexOf(item)], group: "page" });
    }
    // 仕上がりの確認: 確かめるコマの数と、その見込みの秒の合計
    let checked = 0;
    let checking = 0;
    for (const [n, item] of items.entries()) {
      const video = numbers[n];
      const solid = item.kind === "vox" || item.kind === "mmd";
      const volume = solid || (s.mode !== "screen" && item.kind !== "audio");
      const units = counts[n];
      if (item.kind === "mmd") {
        add(`${item.id}:mmd`, "mmd", units, rate("mmd"), key("mmd", "-", item.size ?? "-"), { video, frames: true });
        add(`${item.id}:mmd_voxels`, "mmd_voxels", units, rate("mmd_voxels"), key("mmd_voxels", "-", item.size ?? "-"), { video, frames: true });
      }
      const scale = s.anamorphic && volume && !solid ? Math.min(1, STAGE_MAX_SIDE / Math.max(s.width, s.height, 1)) : 1;
      const area = solid ? item.cells ?? 40000 : cells * scale * scale;
      const stage = s.anamorphic && volume ? ":stage" : "";
      convert(item, video, "", null, units, solid
        ? { mode: "vox", size: item.size ?? "-", area, dither: "-" }
        : { mode: volume ? `${s.mode}${stage}` : "screen", size: volume ? `${screenSize}x${s.depth}` : screenSize, area, dither: s.dither });
      let shown = 1;
      let each = solid ? rate("check_vox", area) : rate(volume ? "check_volume" : "check", cells);
      if (s.pairFlat && volume && !solid) {
        shown += 1;
        each += rate("check", cells);
        convert(item, video, "flat.", "flat", units,
                { mode: "screen", size: screenSize, area: cells, dither: s.dither === "none" ? "blue_noise" : s.dither });
      }
      if (background && stage) {
        convert(item, video, "bg.", "background", backgroundFrames,
                { mode: "screen:wall", size: solid ? item.size ?? "-" : screenSize, area: area * STAGE_WALL, dither: s.dither });
      }
      checked = checked === null || units === null ? null : checked + units * shown;
      checking += (units ?? 0) * each;
    }
    const kind = items.some((item) => item.kind === "vox" || item.kind === "mmd") ? "vox"
      : s.mode !== "screen" && items.some((item) => item.kind !== "audio") ? "volume" : "screen";
    add("check", "check", checked, checked ? checking / checked : rate("check", cells), key("check", kind, screenSize));
    add("assemble", "assemble", checked, rate("assemble"), key("assemble", kind, screenSize));
    if (pictures.length) {
      const total = imageCounts.some((count) => count === null) ? null : imageCounts.reduce((sum, count) => sum + count, 0);
      for (let round = 0; round < (s.imageBothTiers ? 2 : 1); round++) {
        // 1 つの大きさで足りると分かった後も 2 回目の段階は残っているので、量を 0 にする
        const [width, height] = imageSizes[round] ?? imageSizes[0];
        const units = round < imageSizes.length ? total : 0;
        const size = `${width}x${height}`;
        const name = round ? `image:${round + 1}` : "image";
        add(`${name}:frames`, "image", units, rate("image", width * height), key("image", full.length ? "full" : "-", size));
        add(`${name}:sheets`, "image_sheets", units, rate(s.imagePngOptimize ? "image_sheets_best" : "image_sheets", width * height),
            key("image_sheets", s.imagePngOptimize ? "best" : "-", size));
      }
    }
    return stages;
  }

  /** 踊り (.vmd の Uint8Array) の最後のキーの秒。フレーム番号だけを見る。読めなければ null。 */
  function vmdSeconds(bytes) {
    const text = (from, to) => String.fromCharCode(...bytes.subarray(from, to));
    if (!text(0, 30).startsWith("Vocaloid Motion Data")) return null;
    const start = 30 + (text(0, 30).includes("0002") ? 20 : 10);
    if (bytes.length < start + 4) return null;
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const count = view.getUint32(start, true);
    if (bytes.length < start + 4 + count * 111) return null;
    let last = 0;
    for (let i = 0; i < count; i++) last = Math.max(last, view.getUint32(start + 4 + i * 111 + 15, true));
    return last / 30;
  }

  /** .vox (Uint8Array) のコマ数・最初のモデルの大きさ・マスの数。読めなければ null。 */
  function voxInfo(bytes) {
    const mark = [83, 73, 90, 69, 12, 0, 0, 0, 0, 0, 0, 0]; // "SIZE" と、中身の長さ 12・子の長さ 0
    let frames = 0;
    let first = -1;
    for (let at = bytes.indexOf(mark[0]); at >= 0; at = bytes.indexOf(mark[0], at + 1)) {
      if (at + 24 > bytes.length || !mark.every((value, i) => bytes[at + i] === value)) continue;
      if (first < 0) first = at + 12;
      frames += 1;
    }
    if (!frames) return null;
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const size = [0, 4, 8].map((offset) => view.getUint32(first + offset, true));
    return { frames, size: size.join("x"), cells: size[0] * size[1] * size[2] };
  }

  // ---- 画面に出す文 (gui_progress.py の texts と同じ。t は I18n.t)

  function remainingText(t, minutes) {
    if (minutes < 1) return t("progress.less");
    if (minutes < 60) return t("progress.minutes", { minutes });
    const hours = Math.floor(minutes / 60);
    return minutes % 60 ? t("progress.hours", { hours, minutes: minutes % 60 }) : t("progress.hours_even", { hours });
  }

  function elapsedText(t, elapsed) {
    const total = Math.max(1, Math.floor(elapsed + 0.5));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor(total / 60) % 60;
    const seconds = total % 60;
    if (hours) return t("progress.time_hours", { hours, minutes, seconds });
    return minutes ? t("progress.time_minutes", { minutes, seconds }) : t("progress.time_seconds", { seconds });
  }

  /** [段階の文, ％と残りの文]。 */
  function texts(t, snapshot) {
    let stage = snapshot.label ? t(`progress.stage.${snapshot.label}`) : "";
    if (stage && snapshot.video && snapshot.videos > 1) {
      stage = t("progress.of_videos", { stage, index: snapshot.video, total: snapshot.videos });
    }
    if (snapshot.state === "running") {
      return [stage, t("progress.status", { percent: snapshot.percent, remaining: remainingText(t, snapshot.minutes) })];
    }
    if (snapshot.state === "calculating") return [stage, t("progress.calculating")];
    return [stage, snapshot.state === "done" ? t("progress.done", { time: elapsedText(t, snapshot.elapsed) }) : ""];
  }

  const constants = { RECENT_SECONDS, MIN_MEASURED, SMOOTHING_SECONDS, HISTORY_LENGTH, HISTORY_KEYS };
  globalThis.BuildProgress = { constants, Tracker, cleanHistory, addRecords, shownMinutes, webStages, vmdSeconds, voxInfo, texts };
})();
