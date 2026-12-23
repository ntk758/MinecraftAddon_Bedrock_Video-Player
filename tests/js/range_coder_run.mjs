// tests/test_web_speed.py から使う: JSON の GOP を web/range_coder.js で入れ物にして、16 進で返す
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync(new URL("../../web/range_coder.js", import.meta.url), "utf8");
const RangeCoder = vm.runInThisContext(`${source}\nRangeCoder;`);
const rows = JSON.parse(readFileSync(process.argv[2], "utf8")).map(({ gop, spans }) => {
  const packed = RangeCoder.pack(Uint8Array.from(Buffer.from(gop, "hex")), Int32Array.from(spans));
  return packed === null ? null : Buffer.from(packed).toString("hex");
});
process.stdout.write(JSON.stringify(rows));
