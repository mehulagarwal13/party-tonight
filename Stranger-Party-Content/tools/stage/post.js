// WebGL2 finishing pass. Pass 1 mixes scene A and scene B with a transition; pass 2 adds
// chromatic aberration, bloom (from the mip chain), grade, light leak, VHS/comic looks, vignette and film grain.
const VS = `#version 300 es
out vec2 uv; void main(){ vec2 p = vec2((gl_VertexID<<1)&2, gl_VertexID&2); uv = p; gl_Position = vec4(p*2.-1., 0., 1.); }`;

const HEAD = `#version 300 es
precision highp float;
in vec2 uv; out vec4 o;
float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
float fb(vec2 p){ float s = 0., a = .5; for(int i=0;i<4;i++){ s += a*vn(p); p *= 2.03; a *= .5; } return s; }
`;

const FS_MIX = HEAD + `
uniform sampler2D A, B; uniform int uType; uniform float uP, uTime;
vec3 sa(vec2 p){ return texture(A, p).rgb; }
vec3 sb(vec2 p){ return texture(B, p).rgb; }
void main(){
  float p = uP; vec3 c;
  if (uType == 0) c = sa(uv);
  else if (uType == 1) { // flash: hard cut hidden inside a warm white burst
    c = (p < .5 ? sa(uv) : sb(uv)); float f = 1. - abs(p*2.-1.); c += vec3(1., .92, .8) * f*f*f * 1.4;
  } else if (uType == 2) { // whip: both scenes slide sideways under a horizontal motion blur
    float e = p < .5 ? 4.*p*p*p : 1. - pow(-2.*p+2., 3.)/2.; float bl = sin(3.14159*p) * .1; c = vec3(0.);
    for (int i = 0; i < 16; i++) { float x = uv.x + e + (float(i)/15. - .5) * bl; vec2 q = vec2(x, uv.y + sin(p*6.28)*.004);
      c += x < 1. ? sa(vec2(x, q.y)) : sb(vec2(x - 1., q.y)); }
    c /= 16.;
  } else if (uType == 3) { // glitch: sliced rows and split channels, scene swaps at the peak
    float s = sin(3.14159*p), r = floor(uv.y*48.), t = floor(uTime*24.);
    float d = (h(vec2(r, t)) - .5) * s * .4 * step(.5, h(vec2(r*1.7, t)));
    vec2 q = vec2(uv.x + d, uv.y); float sp = s * .025;
    if (p < .5) c = vec3(sa(q + vec2(sp, 0)).r, sa(q).g, sa(q - vec2(sp, 0)).b); else c = vec3(sb(q + vec2(sp, 0)).r, sb(q).g, sb(q - vec2(sp, 0)).b);
    c += step(.93, h(vec2(r*.3, t + 3.))) * s * vec3(.5, .1, .6);
  } else if (uType == 4) { // ink: a dark bloom of liquid spreads from below centre and uncovers B
    float m = fb(uv*vec2(2.2, 3.6) + 3.) * .55 + length((uv - vec2(.5, .3)) * vec2(1., 1.25)) * .72;
    float th = p * 1.5 - .1; float inB = smoothstep(th + .02, th - .02, m); float band = exp(-pow((m - th) * 13., 2.));
    c = mix(sa(uv), sb(uv), inB); c = mix(c, vec3(.03, 0., .09), band * .92) + vec3(.42, .17, 1.) * band * .22;
  } else if (uType == 5) { // zoom: punch through A into B with radial blur
    float s = smoothstep(.3, .7, p); c = vec3(0.);
    for (int i = 0; i < 10; i++) { float k = float(i)/9.; vec2 d = uv - .5;
      vec3 a = sa(.5 + d / (1. + (p*1.5) * (1. - k*.4))), b = sb(.5 + d / (1. + (1. - p) * .35 * (1. - k*.4)));
      c += mix(a, b, s); }
    c /= 10.;
  } else if (uType == 6) c = mix(sa(uv), sb(uv), smoothstep(0., 1., p));
  else { // wipe: diagonal edge with a hot line
    float d = uv.x*.55 + uv.y*.45, e = p*1.3 - .15, band = exp(-pow((d - e) * 38., 2.));
    c = d < e ? sb(uv) : sa(uv + vec2(-.02*p, 0)); c += vec3(1., .5, .12) * band * .9;
  }
  o = vec4(c, 1.);
}`;

const FS_FINAL = HEAD + `
uniform sampler2D C; uniform vec2 uRes;
uniform float uTime, uAb, uBloom, uThr, uGrain, uVig, uSat, uCon, uVhs, uScan, uComic, uLeak, uBars, uMotion, uFade, uGlitch, uSoft;
uniform vec3 uGain, uLift, uLeakCol;
vec3 fetch(vec2 p){ vec2 d = (p - .5) * uAb; return vec3(texture(C, p + d).r, texture(C, p).g, texture(C, p - d).b); }
void main(){
  vec2 q = uv; float line = floor(q.y * 480.), tk = floor(uTime * 30.);
  if (uGlitch > 0.) { float r = floor(q.y*60.), t = floor(uTime*20.); q.x += step(1. - uGlitch*.55, h(vec2(r, t))) * (h(vec2(r, t + 9.)) - .5) * .3 * uGlitch; }
  if (uVhs > 0.) { q.x += (h(vec2(line, tk)) - .5) * .003 * uVhs; float tr = smoothstep(.0, .03, fract(q.y*.7 - uTime*.09)) * (1. - smoothstep(.03, .06, fract(q.y*.7 - uTime*.09))); q.x += tr * .02 * uVhs * sin(q.y*90.); }
  vec3 c = vec3(0.);
  if (uMotion > 0.) { for (int i = 0; i < 12; i++) c += fetch(q + vec2((float(i)/11. - .5) * uMotion, 0.)); c /= 12.; }
  else c = fetch(q);
  if (uSoft > 0.) { vec3 s = vec3(0.); for (int i = 0; i < 8; i++) { float a = float(i) * .785; s += textureLod(C, q + vec2(cos(a)/1080., sin(a)/1920.) * 4., 1.).rgb; } c = mix(c, s/8., uSoft); }
  if (uVhs > 0.) { c.r = mix(c.r, texture(C, q + vec2(.004, 0)).r, .7 * uVhs); c.b = mix(c.b, texture(C, q - vec2(.005, 0)).b, .7 * uVhs); }
  // bloom: three rings sampled from the mip chain, only the part above the threshold
  vec3 bl = vec3(0.); vec2 px = vec2(1./1080., 1./1920.);
  for (int i = 0; i < 8; i++) { float a = float(i) * .785 + .3; vec2 d = vec2(cos(a), sin(a)) * px;
    bl += max(textureLod(C, q + d*26., 2.).rgb - uThr, 0.) * 1.0 + max(textureLod(C, q + d*95., 4.).rgb - uThr, 0.) * 1.4 + max(textureLod(C, q + d*260., 5.).rgb - uThr, 0.) * 1.6; }
  c += bl / 8. * uBloom;
  float l = dot(c, vec3(.299, .587, .114));
  if (uLeak > 0.) { vec2 a = vec2(.5 + .55*sin(uTime*.31), .5 + .5*cos(uTime*.23)), b = vec2(.5 + .5*cos(uTime*.19 + 2.), .5 + .55*sin(uTime*.27 + 1.));
    c += uLeakCol * uLeak * (exp(-dot((uv-a)*vec2(1.,1.5), (uv-a)*vec2(1.,1.5)) * 5.) + .6*exp(-dot((uv-b)*vec2(1.,1.5), (uv-b)*vec2(1.,1.5)) * 7.)); }
  c = mix(vec3(l), c, uSat); c = (c - .5) * uCon + .5; c = c * uGain + uLift * (1. - c);
  vec3 hi = max(c - .82, 0.); c = c - hi + hi / (1. + hi * 5.);
  if (uComic > 0.) { vec2 p = (uv * vec2(1080., 1920.)) / 13.; p = mat2(.707, -.707, .707, .707) * p; float d = length(fract(p) - .5), lm = dot(c, vec3(.299, .587, .114));
    float dots = smoothstep((1. - lm) * .75, (1. - lm) * .75 - .12, d); c *= 1. - uComic * .42 * dots * (1. - lm*.4); c = mix(c, floor(c*5. + .5)/5., uComic * .5); }
  if (uScan > 0.) c *= 1. - uScan * .35 * (.5 + .5 * sin(uv.y * 1920. * 2.094));
  c *= mix(1., smoothstep(1.02, .22, length((uv - .5) * vec2(1., 1.38))), uVig);
  l = dot(c, vec3(.299, .587, .114));
  c += (h(floor(gl_FragCoord.xy / 1.4) + tk * 17.) - .5) * uGrain * (1.15 - l * .7);
  if (uv.y < uBars || uv.y > 1. - uBars) c = vec3(0.);
  o = vec4(max(c * (1. - uFade), 0.), 1.);
}`;

export const TRANS = { cut: 0, flash: 1, whip: 2, glitch: 3, ink: 4, zoom: 5, dissolve: 6, wipe: 7 };

export const DEFAULT_FX = { ab: 0.0015, bloom: 0.5, thr: 0.62, grain: 0.05, vig: 0.55, sat: 1, con: 1.04, gain: [1, 1, 1], lift: [0, 0, 0], vhs: 0, scan: 0, comic: 0, leak: 0, leakCol: [1, 0.45, 0.15], bars: 0, motion: 0, fade: 0, glitch: 0, soft: 0 };

export function createPost(canvas) {
  const gl = canvas.getContext("webgl2", { alpha: false, antialias: false, preserveDrawingBuffer: true });
  if (!gl) throw new Error("WebGL2 unavailable in this Chrome");
  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
  const prog = (fs) => { const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p); return { p, u: (n) => gl.getUniformLocation(p, n) }; };
  const mix = prog(FS_MIX), fin = prog(FS_FINAL);
  gl.bindVertexArray(gl.createVertexArray());
  const tex = (mip) => {
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, mip ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return t;
  };
  const texA = tex(false), texB = tex(false), texC = tex(true);
  const { width: w, height: h } = canvas;
  gl.bindTexture(gl.TEXTURE_2D, texC);
  gl.texStorage2D(gl.TEXTURE_2D, Math.floor(Math.log2(Math.max(w, h))) + 1, gl.RGBA8, w, h);
  const fbo = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texC, 0);
  gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);

  const upload = (unit, t, src) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src); };

  /** srcA/srcB are canvases; trans = {type, p} or null; fx = merged look parameters. */
  return function draw(srcA, srcB, trans, fx, time) {
    gl.viewport(0, 0, w, h);
    upload(0, texA, srcA);
    if (trans) upload(1, texB, srcB);
    else { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, texB); } // never leave texC bound while it is the render target
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.useProgram(mix.p);
    gl.uniform1i(mix.u("A"), 0); gl.uniform1i(mix.u("B"), 1);
    gl.uniform1i(mix.u("uType"), trans ? trans.type : 0); gl.uniform1f(mix.u("uP"), trans ? trans.p : 0); gl.uniform1f(mix.u("uTime"), time);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, texC); gl.generateMipmap(gl.TEXTURE_2D);

    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.useProgram(fin.p);
    gl.uniform1i(fin.u("C"), 2); gl.uniform1f(fin.u("uTime"), time);
    const f = (k, v) => gl.uniform1f(fin.u(k), v);
    f("uAb", fx.ab); f("uBloom", fx.bloom); f("uThr", fx.thr); f("uGrain", fx.grain); f("uVig", fx.vig); f("uSat", fx.sat); f("uCon", fx.con);
    f("uVhs", fx.vhs); f("uScan", fx.scan); f("uComic", fx.comic); f("uLeak", fx.leak); f("uBars", fx.bars); f("uMotion", fx.motion);
    f("uFade", fx.fade); f("uGlitch", fx.glitch); f("uSoft", fx.soft);
    gl.uniform3fv(fin.u("uGain"), fx.gain); gl.uniform3fv(fin.u("uLift"), fx.lift); gl.uniform3fv(fin.u("uLeakCol"), fx.leakCol);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
}
