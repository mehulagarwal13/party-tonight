import QRCode from "qrcode";
import { art, RARITY_COLOR } from "./tierArt";
import type { Level } from "./types";

export type PassInput = { name: string; username: string; verified: boolean; tier: Level; streakWeeks: number; points: number; url: string };

const W = 1080;
const H = 1350;

function round(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

const loadImage = (src: string) =>
  new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });

/** Draws the Party Pass (the tier card, name, streak and a QR to the public profile) and returns it as a PNG. */
export async function renderPassImage(p: PassInput): Promise<Blob> {
  const a = art(p.tier.key);
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("no canvas");
  const bg = ctx.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, "#17151f");
  bg.addColorStop(1, "#0b0a0f");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, W, H);
  const glow = ctx.createRadialGradient(W / 2, 560, 40, W / 2, 560, 620);
  glow.addColorStop(0, `${a.to}88`);
  glow.addColorStop(1, "transparent");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, W, H);

  ctx.textAlign = "center";
  ctx.fillStyle = "#f1eadf";
  ctx.font = "italic 44px Georgia, serif";
  ctx.fillText("project party", W / 2, 96);

  // the card
  const cx = 250, cy = 150, cw = 580, ch = 700;
  const card = ctx.createLinearGradient(cx, cy, cx + cw, cy + ch);
  card.addColorStop(0, a.from);
  card.addColorStop(1, a.to);
  round(ctx, cx, cy, cw, ch, 48);
  ctx.fillStyle = card;
  ctx.fill();
  ctx.lineWidth = 6;
  ctx.strokeStyle = "rgba(255,255,255,0.55)";
  ctx.stroke();
  ctx.font = "bold 28px system-ui, sans-serif";
  const rarity = p.tier.rarity.toUpperCase();
  const pill = ctx.measureText(rarity).width + 44;
  round(ctx, cx + 28, cy + 28, pill, 52, 26);
  ctx.fillStyle = RARITY_COLOR[p.tier.rarity] ?? "#6b645a";
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.textAlign = "left";
  ctx.fillText(rarity, cx + 50, cy + 65);
  ctx.textAlign = "center";
  ctx.font = "270px system-ui, 'Apple Color Emoji', 'Noto Color Emoji', sans-serif";
  ctx.fillText(a.emoji, cx + cw / 2, cy + 400);
  ctx.fillStyle = a.ink;
  ctx.font = "bold 58px Georgia, serif";
  ctx.fillText(p.tier.name, cx + cw / 2, cy + 560, cw - 60);
  ctx.font = "32px system-ui, sans-serif";
  ctx.globalAlpha = 0.75;
  ctx.fillText(`${p.points.toLocaleString("en-IN")} points`, cx + cw / 2, cy + 620);
  ctx.globalAlpha = 1;

  // who
  ctx.fillStyle = "#f1eadf";
  ctx.font = "bold 72px Georgia, serif";
  ctx.fillText(p.name, W / 2, 960, W - 120);
  ctx.font = "36px system-ui, sans-serif";
  ctx.fillStyle = "#c9c1b3";
  ctx.fillText(`@${p.username}${p.verified ? "  ✓ verified" : ""}`, W / 2, 1015);
  if (p.streakWeeks > 0) {
    ctx.fillStyle = "#ffb066";
    ctx.font = "bold 40px system-ui, sans-serif";
    ctx.fillText(`🔥 ${p.streakWeeks} ${p.streakWeeks === 1 ? "week" : "weeks"} in a row`, W / 2, 1085);
  }

  // the QR, on white so it scans
  const qr = await loadImage(await QRCode.toDataURL(p.url, { width: 260, margin: 1, color: { dark: "#000000", light: "#ffffff" } }));
  round(ctx, 90, 1110, 220, 220, 24);
  ctx.fillStyle = "#fff";
  ctx.fill();
  ctx.drawImage(qr, 100, 1120, 200, 200);
  ctx.textAlign = "left";
  ctx.fillStyle = "#f1eadf";
  ctx.font = "bold 40px Georgia, serif";
  ctx.fillText("come to a party with me", 340, 1200);
  ctx.fillStyle = "#c9c1b3";
  ctx.font = "30px system-ui, sans-serif";
  ctx.fillText("scan to see my profile", 340, 1250);

  return new Promise((resolve, reject) => canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("no image"))), "image/png"));
}
