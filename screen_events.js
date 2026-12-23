/**
 * Block & Image Video Player - スクリーンの連動 (レッドストーン・時刻の出来事・ほかのアドオンへの知らせ)
 *
 * このファイルは Minecraft の API を import しない (Node だけで単体テストできる。tests/js/screen_events_test.mjs)。
 * 信号・コマンド・スクリプトイベントのやり取りは main.js と image_mode/image_screens.js が行う。
 */

/** レッドストーンの効き方。follow = 信号オンで再生・オフで一時停止、toggle = オンになるたびに再生と一時停止を入れ替える。 */
export const REDSTONE_MODES = Object.freeze(["off", "follow", "toggle"]);

/**
 * 信号が previous から level (0〜15) に変わったときの操作 ("play"・"pause"・なければ null)。オンとオフが入れ替わったときだけ動く。
 * previous が null (まだ一度も届いていない) なら覚えるだけ。ワールドを開いた直後の信号で勝手に再生しない。
 */
export function redstoneAction(mode, previous, level, state) {
  if (mode === "off" || previous === null || state === "idle") return null;
  const wasOn = previous > 0;
  const isOn = level > 0;
  if (wasOn === isOn) return null;
  const playing = state === "playing";
  if (mode === "toggle") return isOn ? (playing ? "pause" : "play") : null;
  if (mode !== "follow" || isOn === playing) return null;
  return isOn ? "play" : "pause";
}

/** 1 つのスクリーンに登録できる出来事の数と、そのコマンドの長さ (終わったときのコマンドと同じ上限)。 */
export const MAX_CUES = 32;
export const MAX_CUE_COMMAND = 256;
const MAX_CUE_SECONDS = 24 * 3600;

const isCueTime = (at) => Number.isFinite(at) && at >= 0 && at <= MAX_CUE_SECONDS;

/** "12.5 say hi" を { at, command } に。形がおかしければ null。先頭の / は取る。 */
export function parseCue(text) {
  const match = /^\s*(\d+(?:\.\d+)?)\s+\/?(.*\S)\s*$/.exec(String(text ?? ""));
  if (!match) return null;
  const at = Number(match[1]);
  const command = match[2];
  if (!isCueTime(at) || command === "/" || command.length > MAX_CUE_COMMAND) return null;
  return { at, command };
}

/** 保存した出来事の並び [[秒, コマンド], ...] を、時刻の順にして返す。1 つでもおかしければ null。 */
export function validCues(value) {
  if (!Array.isArray(value) || value.length > MAX_CUES) return null;
  const ok = value.every((cue) => Array.isArray(cue) && cue.length === 2 && isCueTime(cue[0])
    && typeof cue[1] === "string" && cue[1].length > 0 && cue[1].length <= MAX_CUE_COMMAND);
  return ok ? value.map((cue) => [cue[0], cue[1]]).sort((a, b) => a[0] - b[0]) : null;
}

/** 再生の位置を見て、時刻の来た出来事を 1 周に 1 回ずつ返す。 */
export class CueRunner {
  constructor() {
    this.reset(0);
  }

  /** 先頭からの再生 (ループの次の周も)・シークのとき。at ちょうどの出来事は、次の advance で返す。 */
  reset(at) {
    this.last = at;
    this.inclusive = true;
  }

  /** 再生の位置が at 秒になった。前の位置から at までの出来事を返す (フレームを飛ばしても取りこぼさない)。 */
  advance(cues, at) {
    if (at < this.last) return [];
    const due = cues.filter(([time]) => time <= at && (this.inclusive ? time >= this.last : time > this.last));
    this.last = at;
    this.inclusive = false;
    return due;
  }
}

/** スクリプトイベントの本文の上限 (文字)。Minecraft の上限 2048 より少し短い。 */
export const EVENT_MESSAGE_LIMIT = 2000;

/** ほかのアドオンへ送る知らせ (JSON)。長すぎる文 (text) は切る。 */
export function eventMessage(fields) {
  const body = { v: 1, ...fields };
  if (Number.isFinite(body.at)) body.at = Math.round(body.at * 1000) / 1000;
  let message = JSON.stringify(body);
  while (message.length > EVENT_MESSAGE_LIMIT && typeof body.text === "string" && body.text.length > 0) {
    body.text = body.text.slice(0, Math.floor(body.text.length * 0.8));
    message = JSON.stringify(body);
  }
  return message;
}
