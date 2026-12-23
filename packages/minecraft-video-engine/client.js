import { MAX_CUE_COMMAND, REDSTONE_MODES } from "./lib/screen_events.js";
import { PARTICLE_KINDS } from "./lib/screen_effects.js";

/** Events the add-on announces. "*" receives all of them. */
export const EVENT_TYPES = Object.freeze(["play", "pause", "stop", "ended", "item", "cue", "subtitle", "removed"]);

function inRange(value, low, high, name) {
  if (typeof value !== "number" || !(value >= low && value <= high)) throw new RangeError(`${name} must be a number from ${low} to ${high}`);
  return value;
}

/** Video IDs are one word: the add-on splits its messages at spaces. */
function videoId(value) {
  if (typeof value !== "string" || !/^\S+$/.test(value)) throw new TypeError("a video ID must be a non-empty string without spaces");
  return value;
}

function oneOf(value, allowed, name) {
  if (!allowed.includes(value)) throw new RangeError(`${name} must be one of: ${allowed.join(", ")}`);
  return value;
}

const onOff = (value) => (value ? "on" : "off");
const DAY = 24 * 3600;

/** One screen block (or all of them). Made by VideoClient.screen() and VideoClient.allScreens(). */
class ScreenRemote {
  constructor(client, target) {
    this.client = client;
    this.target = target;
  }

  send(action, value = "") {
    this.client.send("screen", `${this.target} ${action} ${value}`.trim());
  }

  play() { this.send("play"); }
  pause() { this.send("pause"); }
  stop() { this.send("stop"); }
  next() { this.send("next"); }
  previous() { this.send("prev"); }
  seek(seconds) { this.send("seek", inRange(seconds, 0, DAY, "seconds")); }
  volume(level) { this.send("volume", Math.round(inRange(level, 0, 1, "volume") * 100)); }
  select(id) { this.send("select", videoId(id)); }
  loop(on) { this.send("loop", onOff(on)); }

  setPlaylist(ids) {
    const checked = ids.map(videoId);
    this.send("list", "clear");
    for (const id of checked) this.send("list", `add ${id}`);
  }

  addCue(seconds, command) {
    inRange(seconds, 0, DAY, "seconds");
    if (typeof command !== "string" || command.trim() === "" || command.length > MAX_CUE_COMMAND) {
      throw new TypeError(`a cue command must be 1 to ${MAX_CUE_COMMAND} characters`);
    }
    this.send("cue", `${seconds} ${command.trim()}`);
  }

  clearCues() { this.send("cueclear"); }
  redstone(mode) { this.send("redstone", oneOf(mode, REDSTONE_MODES, "redstone")); }
  ambientLight(on) { this.send("ambient", onOff(on)); }
  particles(kind) { this.send("particles", oneOf(kind, PARTICLE_KINDS, "particles")); }
  spatialAudio(on) { this.send("spatial", onOff(on)); }
}

/** The picture placed with the setup command, which is also how rendered MMD figures are played. */
class MainRemote {
  constructor(client) {
    this.client = client;
  }

  play(id) { this.client.send("play", videoId(id)); }
  start() { this.client.send("start"); }
  pause() { this.client.send("pause"); }
  resume() { this.client.send("resume"); }
  stop() { this.client.send("stop"); }
  seek(seconds) { this.client.send("seek", String(inRange(seconds, 0, DAY, "seconds"))); }
  volume(level) { this.client.send("volume", String(Math.round(inRange(level, 0, 1, "volume") * 100))); }
}

/**
 * Controls an installed Block & Image Video Player add-on from another behavior pack, through script events.
 * Pass the `system` object of @minecraft/server.
 */
export class VideoClient {
  constructor(system, { namespace = "badapple", onError = null } = {}) {
    if (typeof namespace !== "string" || !/^[a-z0-9_]+$/.test(namespace) || namespace === "minecraft") {
      throw new TypeError("namespace must be the add-on's command prefix (a-z, 0-9, _)");
    }
    this.system = system;
    this.namespace = namespace;
    this.onError = onError;
    this.main = new MainRemote(this);
    this.listeners = new Map();
    this.subscription = null;
    this.closed = false;
  }

  /** The number is shown in the title of the screen's menu, and as `screen` in events. */
  screen(number) {
    if (!Number.isInteger(number) || number < 1) throw new RangeError("a screen number is an integer from 1");
    return new ScreenRemote(this, String(number));
  }

  allScreens() {
    return new ScreenRemote(this, "all");
  }

  /** Sends any action the add-on accepts as `/scriptevent <namespace>:<action> <message>`. */
  send(action, message = "") {
    if (this.closed) throw new Error("this VideoClient is closed");
    this.system.sendScriptEvent(`${this.namespace}:${action}`, String(message));
  }

  /** Calls back on an event. Returns a function that stops it. */
  on(type, callback) {
    if (type !== "*") oneOf(type, EVENT_TYPES, "event type");
    if (this.closed) throw new Error("this VideoClient is closed");
    const callbacks = this.listeners.get(type) ?? new Set();
    this.listeners.set(type, callbacks);
    callbacks.add(callback);
    this.subscription ??= this.system.afterEvents.scriptEventReceive.subscribe(
      (event) => this.receive(event), { namespaces: [this.namespace] },
    );
    return () => { callbacks.delete(callback); };
  }

  receive({ id, message }) {
    if (id !== `${this.namespace}:event`) return;
    let event;
    try {
      event = JSON.parse(message);
    } catch (e) {
      return; // someone typed /scriptevent by hand
    }
    if (event?.v !== 1 || !EVENT_TYPES.includes(event.type)) return;
    for (const type of [event.type, "*"]) {
      for (const callback of [...(this.listeners.get(type) ?? [])]) {
        try {
          callback(event);
        } catch (e) {
          if (this.onError) this.onError(e);
          else console.warn(`[minecraft-video-engine] ${type} listener failed: ${e}`);
        }
      }
    }
  }

  /** Stops listening. The client cannot be used afterwards. */
  close() {
    if (this.subscription !== null) this.system.afterEvents.scriptEventReceive.unsubscribe(this.subscription);
    this.subscription = null;
    this.listeners.clear();
    this.closed = true;
  }
}
