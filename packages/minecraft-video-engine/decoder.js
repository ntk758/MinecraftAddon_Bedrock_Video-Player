import {
  FORMAT_V6, createTileDictionary, decodeFrameInto, decodeUTF16BinaryToBytes, expandPlanes, findKeyframeAtOrBefore,
  isHeightfield, isV5Family, isVolume, parseFrameIndexV4, streamSizeOf, unpackGopJob,
} from "./lib/codec.js";

const CACHED_GOPS = 3;

/**
 * Reads the FRAME_DATA the converter writes (scripts/frames_<id>.js in an add-on) back into boards of blocks.
 *
 * A board is an Int16Array of palette numbers, ordered left to right, then top to bottom, then front layer by layer
 * (see index()). -1 is a cell that has not been drawn; in 3D videos, airLevel is an empty cell.
 */
export class VideoDecoder {
  constructor(data) {
    if (!data || !isV5Family(data)) throw new TypeError("not a FRAME_DATA of this converter (varint_rle_v5 or v6)");
    this.data = data;
    this.width = data.width;
    this.height = data.height;
    this.depth = isVolume(data) ? data.depth : 1;
    this.fps = data.fps;
    this.airLevel = isVolume(data) ? data.air_level : null;
    this.entries = parseFrameIndexV4(decodeUTF16BinaryToBytes(data.index));
    this.frameCount = this.entries.length;
    this.duration = this.frameCount / this.fps;
    this.heightfield = isHeightfield(data);
    const size = streamSizeOf(data);
    this.stream = new Int16Array(size);
    this.scratch = new Int16Array(size);
    this.expanded = this.heightfield ? new Int16Array(size) : null;
    this.volume = this.heightfield ? new Int16Array(this.width * this.height * this.depth) : null;
    this.gops = new Map();
    this.reset();
  }

  reset() {
    this.stream.fill(-1);
    this.expanded?.fill(-32768); // a value no plane holds, so that the first frame builds every column
    this.tiles = createTileDictionary(this.data);
    this.current = -1;
    this.gopId = 0;
  }

  /** The board of the last decoded frame. It is reused: copy it to keep it. */
  get board() {
    return this.heightfield ? this.volume : this.stream;
  }

  /** The blocks of the last decoded frame's palette numbers: [{ block, states? }, ...]. */
  get palette() {
    return this.data.adaptive_palette ? this.data.level_blocks[this.gopId] : this.data.level_blocks;
  }

  frameAt(seconds) {
    return Math.max(0, Math.min(this.frameCount - 1, Math.floor(seconds * this.fps)));
  }

  /** Where the cell is in a board. x: from the left, y: from the top, z: layers of a 3D video, the last one at the front. */
  index(x, y, z = 0) {
    return (z * this.height + y) * this.width + x;
  }

  /** The block of a cell of the last decoded frame, or null for an empty one. */
  blockAt(x, y, z = 0) {
    return this.palette[this.board[this.index(x, y, z)]] ?? null;
  }

  /** Decodes a frame and returns its board. Frames in order are fast; any other frame starts from its keyframe. */
  decode(frame) {
    const job = this.decodeJob(frame);
    let step = job.next();
    while (!step.done) step = job.next();
    return step.value;
  }

  /** The same work in small steps, for system.runJob. Do not run two jobs of one decoder at the same time. */
  *decodeJob(frame) {
    if (!Number.isInteger(frame) || frame < 0 || frame >= this.frameCount) {
      throw new RangeError(`frame must be an integer from 0 to ${this.frameCount - 1}`);
    }
    const keyframe = findKeyframeAtOrBefore(this.entries, frame);
    if (!(this.current >= keyframe && this.current <= frame)) this.reset();
    for (let next = this.current < 0 ? keyframe : this.current + 1; next <= frame; next++) {
      const entry = this.entries[next];
      // An empty entry repeats the previous picture
      if (entry.length > 0) this.apply(entry, yield* this.gopJob(entry.gopId));
      this.current = next;
      yield;
    }
    return this.board;
  }

  apply(entry, bytes) {
    decodeFrameInto(bytes, entry.offset, entry.offset + entry.length, this.stream, this.scratch, this.data, this.tiles);
    this.stream.set(this.scratch);
    this.gopId = entry.gopId;
    if (this.heightfield) expandPlanes(this.stream, this.expanded, this.volume, this.data);
  }

  *gopJob(gopId) {
    let bytes = this.gops.get(gopId);
    if (bytes) return bytes;
    bytes = decodeUTF16BinaryToBytes(this.data.chunks[gopId]);
    if (this.data.format === FORMAT_V6) bytes = yield* unpackGopJob(bytes);
    if (this.gops.size >= CACHED_GOPS) this.gops.delete(this.gops.keys().next().value);
    this.gops.set(gopId, bytes);
    return bytes;
  }
}
