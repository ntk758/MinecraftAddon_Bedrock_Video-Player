// Types of @ntk758/minecraft-video-engine. The parts of @minecraft/server that are used are described here,
// so the package has no dependencies.

export interface Vector3 {
  x: number;
  y: number;
  z: number;
}

/** A box of blocks. Both corners are included. */
export interface BlockBox {
  x0: number;
  y0: number;
  z0: number;
  x1: number;
  y1: number;
  z1: number;
}

/** 0 north, 1 east, 2 south, 3 west: where the player looked when placing the screen. The picture faces the other way. */
export type Facing = 0 | 1 | 2 | 3;

// ---- Controlling the add-on ----

/** The part of `system` (@minecraft/server) that VideoClient uses. */
export interface ScriptEventSystem {
  sendScriptEvent(id: string, message: string): void;
  readonly afterEvents: {
    readonly scriptEventReceive: {
      // Methods, so that the real signal with its wider event type is accepted
      subscribe(callback: (event: any) => void, options?: { namespaces: string[] }): any;
      unsubscribe(callback: any): void;
    };
  };
}

export type VideoEventType = "play" | "pause" | "stop" | "ended" | "item" | "cue" | "subtitle" | "removed";
export const EVENT_TYPES: readonly VideoEventType[];

export interface VideoEvent {
  /** Version of this format. */
  v: 1;
  type: VideoEventType;
  /** Number of the screen block. */
  screen: number;
  /** ID of the video, or null when none is selected. */
  video: string | null;
  /** Position in the video, in seconds. */
  at: number;
  /** "item": place in the playlist, from 1. */
  index?: number;
  /** "subtitle": the line now shown ("" when it goes away). */
  text?: string;
  /** Values of later versions, and of the "cue" event. */
  [name: string]: unknown;
}

export interface VideoClientOptions {
  /** The add-on's command prefix, chosen in the converter. "badapple" if left out. */
  namespace?: string;
  /** Called with errors thrown by listeners. If left out they go to console.warn. */
  onError?: ((error: unknown) => void) | null;
}

/** One screen block, or all of them. Failures are reported in the Content Log of the add-on, not to the caller. */
export interface ScreenRemote {
  /** Plays from where it stopped. */
  play(): void;
  pause(): void;
  /** Stops and empties the screen. */
  stop(): void;
  next(): void;
  previous(): void;
  seek(seconds: number): void;
  /** 0 to 1. */
  volume(level: number): void;
  /** Switches to a video of the add-on. */
  select(videoId: string): void;
  loop(on: boolean): void;
  /** Replaces the playlist. */
  setPlaylist(videoIds: readonly string[]): void;
  /** Runs a command from the screen's position when the video reaches the time. Up to 32 per screen. */
  addCue(seconds: number, command: string): void;
  clearCues(): void;
  redstone(mode: RedstoneMode): void;
  ambientLight(on: boolean): void;
  particles(kind: ParticleKind): void;
  spatialAudio(on: boolean): void;
  /** Any other operation of `/scriptevent <namespace>:screen <number> <action> <value>`. */
  send(action: string, value?: string | number): void;
}

/** The picture placed with the setup command. Rendered MMD figures of image-mode add-ons are played here too. */
export interface MainRemote {
  /** Switches to a video and plays it. */
  play(videoId: string): void;
  start(): void;
  /** Image-mode add-ons only. */
  pause(): void;
  /** Image-mode add-ons only. */
  resume(): void;
  stop(): void;
  /** Image-mode add-ons only. */
  seek(seconds: number): void;
  /** 0 to 1. Image-mode add-ons only. */
  volume(level: number): void;
}

/** Controls an installed Block & Image Video Player add-on from another behavior pack. */
export class VideoClient {
  constructor(system: ScriptEventSystem, options?: VideoClientOptions);
  readonly namespace: string;
  readonly main: MainRemote;
  /** Block-mode add-ons only: an image-mode add-on ignores these calls, although it sends the events of its screens. */
  screen(number: number): ScreenRemote;
  allScreens(): ScreenRemote;
  /** Sends any action as `/scriptevent <namespace>:<action> <message>`. */
  send(action: string, message?: string): void;
  /** Calls back on an event of any screen. Returns a function that stops it. */
  on(type: VideoEventType | "*", callback: (event: VideoEvent) => void): () => void;
  /** Stops listening. The client cannot be used afterwards. */
  close(): void;
}

// ---- Reading video data ----

export interface BlockSpec {
  /** For example "minecraft:white_wool". */
  block: string;
  states?: Record<string, string | number | boolean>;
}

/** What the converter writes to scripts/frames_<id>.js. */
export interface FrameData {
  width: number;
  height: number;
  depth?: number;
  fps: number;
  frame_count: number;
  format: string;
  [name: string]: unknown;
}

/** Reads FRAME_DATA back into boards of palette numbers, one frame at a time. */
export class VideoDecoder {
  constructor(data: FrameData);
  readonly width: number;
  readonly height: number;
  /** 1 for flat videos. */
  readonly depth: number;
  readonly fps: number;
  readonly frameCount: number;
  /** In seconds. */
  readonly duration: number;
  /** The number of an empty cell in 3D videos, null in flat ones. */
  readonly airLevel: number | null;
  /** The last decoded frame. Reused by the next decode: copy it to keep it. -1 is a cell not drawn yet. */
  readonly board: Int16Array;
  /** The blocks that the numbers of the last decoded frame mean. */
  readonly palette: BlockSpec[];
  frameAt(seconds: number): number;
  /** x: from the left, y: from the top, z: layers of a 3D video, the last one at the front. */
  index(x: number, y: number, z?: number): number;
  /** The block of a cell of the last decoded frame, or null for an empty one. */
  blockAt(x: number, y: number, z?: number): BlockSpec | null;
  decode(frame: number): Int16Array;
  /** decode() in small steps for system.runJob. Run one job per decoder at a time. */
  decodeJob(frame: number): Generator<void, Int16Array, void>;
}

/** Colours (0xRRGGBB) of the blocks the converter uses, by block ID. */
export const BLOCK_COLORS: Readonly<Record<string, number>>;

// ---- Screens ----

export type PlaybackState = "idle" | "playing" | "paused" | "stopped";
export const PLAYBACK_STATES: Readonly<{ IDLE: "idle"; PLAYING: "playing"; PAUSED: "paused"; STOPPED: "stopped" }>;
export const MOUNT_TYPES: Readonly<{ BLOCK: "block"; PROJECTOR: "projector" }>;
export const RENDERER_TYPES: Readonly<{ BLOCK: "block"; IMAGE: "image" }>;

export interface ScreenLimits {
  maxScreens: number;
  maxPlaying: number;
  maxScale: number;
}
export const DEFAULT_LIMITS: Readonly<ScreenLimits>;

export interface ScreenSession {
  readonly screenId: string;
  readonly mediaId: string | null;
  readonly rendererType: "block" | "image";
  readonly mountType: "block" | "projector";
  readonly dimensionId: string;
  readonly position: Vector3;
  readonly facing: Facing;
  readonly playbackState: PlaybackState;
  readonly playbackPosition: number;
  readonly volume: number;
  readonly loop: boolean;
  readonly scale: number;
  readonly screenWidth: number;
  readonly screenHeight: number;
  readonly box: BlockBox | null;
  readonly playlist: readonly string[];
  readonly playlistIndex: number;
  readonly redstone: RedstoneMode;
  readonly ambient: boolean;
  readonly particles: ParticleKind;
  readonly spatial: boolean;
  readonly cues: readonly Cue[];
}

export interface TickBudget {
  timeMs: number;
  maxYields: number;
}

/** What draws the picture. ScreenManager calls only these functions. */
export interface ScreenRenderer {
  /** Set by ScreenManager. Call it when the video has played to its end. */
  onFinished?: (() => void) | null;
  /** Checks that the video fits and makes an empty picture. On failure the world must be left as it was. */
  prepare(mediaId: string, options: { scale: number }): Promise<
    { ok: true; width: number; height: number; box?: BlockBox | null; cleared?: BlockBox[] }
    | { ok: false; reason: string; detail?: unknown[] }>;
  play(options: { fromStart: boolean; position: number }): void;
  pause(): void;
  stop(): void;
  seek(seconds: number, options: { resume: boolean }): void;
  setVolume(volume: number): void;
  position(): number;
  duration(): number;
  isRunning(): boolean;
  wantsTick(): boolean;
  tick(budget: TickBudget): void;
  /** Stops, and removes everything the renderer made. */
  release(options: { clearBlocks?: boolean }): Promise<{ ok: boolean; pending?: BlockBox[] }>;
}
export const RENDERER_CONTRACT: readonly string[];

export interface PlaybackSchedulerOptions {
  /** system.runInterval */
  runInterval(callback: () => void, ticks: number): number;
  /** system.clearRun */
  clearRun(id: number): void;
  /** What to draw, for example ScreenManager.renderers.values(). */
  sources(): Iterable<{ key?: unknown; wantsTick(): boolean; tick(budget: TickBudget): void }>;
  now?(): number;
  budgetMs?: number;
  maxYields?: number;
  minSliceMs?: number;
  /** Stops its timer after this many ticks with nothing to draw. */
  idleStopTicks?: number;
  onError?: ((source: any, error: unknown) => void) | null;
  everyTick?: (() => void) | null;
}

/** Shares one timer and one time budget per tick between the pictures that are playing. */
export class PlaybackScheduler {
  constructor(options: PlaybackSchedulerOptions);
  readonly running: boolean;
  budgetMs: number;
  ensureRunning(): void;
  stop(): void;
}

export type ScreenResult = { ok: true; session: ScreenSession } | { ok: false; reason: string; detail?: unknown[] };

export type ScreenChange =
  | { type: "state" | "ended" | "skipped"; session: ScreenSession; [name: string]: unknown }
  | { type: "jump"; session: ScreenSession; at: number }
  | { type: "removed"; screenId: string; removed: ScreenSession };

export interface ScreenManagerOptions {
  /** Where screens are kept, for example the world's dynamic properties. */
  storage: { read(key: string): string | undefined; write(key: string, value: string | undefined): void };
  createRenderer(session: ScreenSession): ScreenRenderer;
  scheduler?: PlaybackScheduler | null;
  now?(): number;
  limits?: ScreenLimits;
  keyPrefix?: string;
  log?(message: string): void;
}

/** Keeps the screens of a world: places, videos, states, playlists, saving and restoring. Draws nothing itself. */
export class ScreenManager {
  constructor(options: ScreenManagerOptions);
  onChange: ((event: ScreenChange) => void) | null;
  readonly renderers: Map<string, ScreenRenderer>;
  /** Reads the saved screens. Playing ones come back paused. */
  restore(): { restored: number; dropped: number };
  create(options: {
    dimensionId: string; position: Vector3; facing?: Facing;
    mountType?: "block" | "projector"; rendererType?: "block" | "image";
  }): ScreenResult;
  remove(screenId: string, options?: { clearBlocks?: boolean }): Promise<{ ok: boolean; reason?: string }>;
  get(screenId: string): ScreenSession | null;
  at(dimensionId: string, position: Vector3): ScreenSession | null;
  list(): ScreenSession[];
  setMedia(screenId: string, mediaId: string, options?: { scale?: number | null; keepPlaylist?: boolean }): Promise<ScreenResult>;
  play(screenId: string, options?: { fromStart?: boolean }): ScreenResult;
  pause(screenId: string): ScreenResult;
  stop(screenId: string): ScreenResult;
  seek(screenId: string, seconds: number): ScreenResult;
  /** 0 to 1. */
  setVolume(screenId: string, volume: number): ScreenResult;
  setLoop(screenId: string, loop: boolean): ScreenResult;
}

// ---- Events, redstone, effects ----

export type RedstoneMode = "off" | "follow" | "toggle";
export const REDSTONE_MODES: readonly RedstoneMode[];
/** What a change of the signal (0 to 15) does. `previous` is null before the first signal, which never does anything. */
export function redstoneAction(mode: RedstoneMode, previous: number | null, level: number, state: PlaybackState): "play" | "pause" | null;

/** [seconds, command] */
export type Cue = [number, string];
/** Reads "12.5 say hi". null if it is not a cue. */
export function parseCue(text: string): { at: number; command: string } | null;
/** Sorted copies of saved cues, or null if any of them is broken. */
export function validCues(value: unknown): Cue[] | null;

/** Finds the cues that are due, once per round, even when frames are skipped. */
export class CueRunner {
  /** At the start, on a new round of a loop, and after seeking. */
  reset(at: number): void;
  advance(cues: readonly Cue[], at: number): Cue[];
}

/** The JSON text of an event, short enough for a script event. */
export function eventMessage(fields: { type: string; screen: number; video: string | null; at: number; [name: string]: unknown }): string;

export type ParticleKind = "none" | "sparkle" | "smoke" | "bubble";
export const PARTICLE_KINDS: readonly ParticleKind[];

/** light: level of a light block, 0 to 15. */
export interface ScreenColor {
  r: number;
  g: number;
  b: number;
  light: number;
}
/** The colour of a whole board. colorOf returns 0xRRGGBB, or null for cells that are not part of the picture. */
export function averageColor(board: ArrayLike<number>, colorOf: (level: number) => number | null | undefined): ScreenColor | null;
/** Cells in front of the screen where light blocks work well (16 at most). */
export function lightPositions(box: BlockBox, facing: Facing): Vector3[];
export function glowPositions(box: BlockBox, facing: Facing): Vector3[];
export function particlePositions(box: BlockBox, facing: Facing, scale?: number, random?: () => number): Vector3[];
/** Where to play a sound so that it comes from the screen and the listener can still hear it. */
export function soundPoint(box: BlockBox, listener: Vector3): Vector3;

// ---- Keeping time ----

export type QualityMode = "auto" | "low" | "medium" | "high" | "off";
export const QUALITY_MODES: readonly QualityMode[];

/** The lowest of the known memory tiers (Player.clientSystemInfo.memoryTier), or null. */
export function lowestTier(tiers: readonly (number | undefined)[]): number | null;

export interface PlaybackProfile {
  /** Redraws per second at most, or null for no limit. */
  maxFps: number | null;
  particleScale: number;
  governor: boolean;
  resync: boolean;
}
export function profileFor(mode: QualityMode, tier: number | null | undefined): PlaybackProfile;
/** Ticks to leave between two redraws. 0: no limit. */
export function minFrameTicks(maxFps: number | null): number;

/** A clock counted in ticks that catches up with real time when the server is slow, so that picture and sound stay together. */
export class PlaybackClock {
  /** How many times it had to catch up. */
  readonly resyncs: number;
  /** How far the ticks are behind real time, in milliseconds. */
  readonly driftMs: number;
  /** At the start, on resuming, and after seeking. */
  reset(nowMs: number, ticks: number): void;
  /** Call once per tick with the clock plus one. The result is the new clock. */
  advance(nowMs: number, ticks: number): number;
}

/** Watches the server's speed and lowers the time to spend per tick while it is slow. */
export class TickGovernor {
  readonly tps: number;
  /** 1 when the server keeps up, going down to 0 while it is slow. */
  readonly scale: number;
  /** Call once per tick. */
  sample(nowMs: number): void;
  /** Milliseconds to spend in this tick, from the normal amount down to 8. */
  budgetMs(baseMs: number): number;
}
