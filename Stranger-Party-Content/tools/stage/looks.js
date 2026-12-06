// Treatment registry. A look is: { bg(ctx,B), motifStyle, text{}, cam{}, fx{}, fxAt?(B,fx), step? }.
import { C, FONT } from "./style.js";
import { vgrad, radial, aurora, dust } from "./blocks.js";
import * as A from "./looks-a.js";
import * as Bm from "./looks-b.js";
import * as Cm from "./looks-c.js";

export const FALLBACK = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: {},
  fx: {},
  bg(ctx, B) {
    vgrad(ctx, [[0, "#0B0B14"], [1, "#150a24"]]);
    aurora(ctx, B, ["rgba(108,43,255,.35)", "rgba(255,46,147,.2)"], { seed: 2 });
    dust(ctx, B, { n: 40, seed: 3 });
  },
};

export const LOOKS = { ...A, ...Bm, ...Cm };
