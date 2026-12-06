// Single source of truth for the spec vocabulary: used by validate-spec.mjs (Node) and the stage page (browser).
export const VOCAB = {
  moods: ["mystery", "warm", "punchy", "epic", "playful", "tense"],
  sfx: ["knock", "heartbeat", "whoosh", "hit", "boom", "riser", "tick", "chime", "click", "glitch", "crowd", "laugh-bed", "static", "slide", "pop", "snap", "clap", "whisper-air"],
  textAnim: ["slam", "fade", "type", "glitch", "rise", "stagger", "wipe", "pulse"],
  textPos: ["top", "center", "bottom", "lower-third"],
  textSize: ["s", "m", "l", "xl"],
  textColor: ["bone", "amber", "magenta", "ultraviolet", "ghost"],
  motif: ["door", "invite", "mask", "chair", "nametag", "question", "pin", "clock", "card", "glass", "silhouette", "confetti", "polaroid", "tag", "wave", "ticker", "firework", "blueprint", "phone"],
  motifAnim: ["slide-in", "pop", "draw-on", "pulse", "float", "shatter", "morph", "none"],
  transition: ["cut", "flash", "whip", "glitch", "ink", "zoom", "dissolve", "wipe"],
  layerTypes: ["text", "motif", "app"],
};

// Bible: canvas 1080x1920, IG UI covers the top 220 and bottom 320.
export const SAFE = { x0: 90, x1: 990, y0: 220, y1: 1600 };
export const FLASH_CUT_TREATMENTS = ["T12", "T14"]; // may use scenes shorter than 0.6 s
