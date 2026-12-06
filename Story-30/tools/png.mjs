// Tiny PNG writer plus the three images the builder needs: backdrop glow, rounded-corner mask, amber "?" disc.
import fs from "node:fs";
import zlib from "node:zlib";

const crcTable = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
const crc = (buf) => { let c = 0xffffffff; for (const b of buf) c = crcTable[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
const chunk = (type, data) => { const t = Buffer.from(type), len = Buffer.alloc(4), sum = Buffer.alloc(4); len.writeUInt32BE(data.length); sum.writeUInt32BE(crc(Buffer.concat([t, data]))); return Buffer.concat([len, t, data, sum]); };

/** channels: 1 gray, 3 rgb, 4 rgba. */
function writePng(file, w, h, channels, px) {
  const ihdr = Buffer.alloc(13); ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = { 1: 0, 3: 2, 4: 6 }[channels];
  const stride = w * channels, raw = Buffer.alloc((stride + 1) * h);
  for (let y = 0; y < h; y++) { raw[y * (stride + 1)] = 0; px.copy(raw, y * (stride + 1) + 1, y * stride, (y + 1) * stride); }
  fs.writeFileSync(file, Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk("IHDR", ihdr), chunk("IDAT", zlib.deflateSync(raw, { level: 6 })), chunk("IEND", Buffer.alloc(0))]));
}

/** Anti-aliased rounded rectangle, white inside, as a gray mask for alphamerge. */
export function roundedMask(file, w, h, r) {
  const px = Buffer.alloc(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const dx = Math.max(r - x - 0.5, x + 0.5 - (w - r), 0), dy = Math.max(r - y - 0.5, y + 0.5 - (h - r), 0);
    px[y * w + x] = Math.round(255 * Math.min(1, Math.max(0, r - Math.hypot(dx, dy) + 0.5)));
  }
  writePng(file, w, h, 1, px);
}

/** Midnight base with soft ultraviolet and amber light pools; `variant` moves them so days don't look identical. */
export function backdrop(file, variant = 0, w = 1080, h = 1920) {
  const px = Buffer.alloc(w * h * 3);
  const pools = [[[0.15, 0.1], [108, 43, 255], 0.2], [[0.9, 0.95], [255, 176, 32], 0.13], [[0.85, 0.35], [255, 46, 147], 0.05]];
  const shift = [[0, 0], [0.55, 0.1], [0.2, 0.55]][variant % 3];
  pools.forEach((p, i) => { p[0] = [Math.abs(((p[0][0] + shift[0] * (i + 1)) % 2) - 1), Math.abs(((p[0][1] + shift[1] * (i + 1)) % 2) - 1)]; });
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let r = 11, g = 11, b = 20;
    for (const [[cx, cy], [pr, pg, pb], k] of pools) {
      const d = Math.hypot((x / w - cx) * 1.0, (y / h - cy) * 0.56), a = k * Math.exp(-(d * d) / 0.13);
      r += (pr - r) * a; g += (pg - g) * a; b += (pb - b) * a;
    }
    const i = (y * w + x) * 3; px[i] = r; px[i + 1] = g; px[i + 2] = b;
  }
  writePng(file, w, h, 3, px);
}

/** Solid amber disc with soft edge (the "?" is drawn on top by the builder). */
export function disc(file, d, color = [255, 176, 32]) {
  const px = Buffer.alloc(d * d * 4), c = d / 2;
  for (let y = 0; y < d; y++) for (let x = 0; x < d; x++) {
    const i = (y * d + x) * 4; px[i] = color[0]; px[i + 1] = color[1]; px[i + 2] = color[2];
    px[i + 3] = Math.round(255 * Math.min(1, Math.max(0, c - Math.hypot(x + 0.5 - c, y + 0.5 - c) + 0.5)));
  }
  writePng(file, d, d, 4, px);
}

/** Soft horizontal light streak (anamorphic-flare look) as RGBA, swept across the frame by the builder. */
export function streak(file, w = 1500, h = 320) {
  const px = Buffer.alloc(w * h * 4);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const dy = (y - h / 2) / (h * 0.05), dx = (x - w / 2) / (w * 0.38), core = Math.exp(-dy * dy) , halo = 0.25 * Math.exp(-(((y - h / 2) / (h * 0.22)) ** 2)), a = Math.min(1, (core + halo) * Math.exp(-dx * dx * 2));
    const i = (y * w + x) * 4; px[i] = 255; px[i + 1] = 200 + 40 * core; px[i + 2] = 130 + 100 * core; px[i + 3] = Math.round(255 * a);
  }
  writePng(file, w, h, 4, px);
}
