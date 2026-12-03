// Every GLSL program in the scene. They work in display (sRGB) space; NOISE and SKY are shared snippets.
const NOISE = /* glsl */`
float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vnoise(vec2 p){
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p){
  float a = 0.5, s = 0.0;
  for (int i = 0; i < 5; i++) { s += a * vnoise(p); p = p * 2.03 + vec2(17.1, 9.2); a *= 0.5; }
  return s;
}`;
// One sky for everything: the dome draws it, and the ground fades into the very same function,
// so the horizon has no edge of its own.
const SKY = /* glsl */`
vec3 sky(vec3 dir){
  float c = max(dot(dir, uLightDir), 0.0);
  float n = fbm(dir.xy * 3.0 + dir.z * 1.3 + vec2(uTime * 0.012, -uTime * 0.006));
  float n2 = fbm(dir.xy * 7.0 - dir.z * 2.1 - vec2(uTime * 0.02, 0.0));
  float halo = pow(c, 5.0);
  float core = pow(c, 70.0);
  float band = exp(-abs(dir.y - 0.03) * 6.0) * (0.35 + 0.65 * c);
  vec3 col = uFog * (1.0 + 2.2 * band * n);
  col += uGlow * (halo * (0.45 + 0.9 * n) + band * 0.14 * n2);
  col += uCore * core * (0.45 + 0.8 * n2);
  return col;
}`;

export const PANEL_VS = /*glsl:panel_vs*/`
varying vec2 vUv; varying vec3 vW;
void main(){
  vUv = uv;
  vec4 w = modelMatrix * vec4(position, 1.0);
  vW = w.xyz;
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
export const PANEL_FS = /*glsl:panel_fs*/`
uniform sampler2D map; uniform float uOpacity; uniform float uAspect; uniform float uReveal; uniform float uHover; uniform float uDim; uniform float uFlash;
uniform vec3 uGlow; uniform vec3 uFog;
varying vec2 vUv; varying vec3 vW;
void main(){
  vec2 half_ = vec2(uAspect, 1.0) * 0.5;
  vec2 q = abs((vUv - 0.5) * vec2(uAspect, 1.0)) - (half_ - 0.03);
  float d = length(max(q, 0.0)) - 0.03;
  float fw = fwidth(d) + 0.0005;
  float a = 1.0 - smoothstep(-fw, fw, d);
  vec3 col = texture2D(map, vUv).rgb;
  float dist = length(cameraPosition - vW);
  col *= mix(1.0, 0.86, uReveal) * mix(1.0, 0.42, uDim) * (1.0 + 0.16 * uHover);
  col = col * (1.0 + 0.25 * uFlash) + uGlow * 0.30 * uFlash;    // the shockwave passing under the ring
  float f = (1.0 - exp(-dist * 0.011)) * uReveal * 0.75;
  col = mix(col, uFog + uGlow * 0.10, f);
  a *= smoothstep(0.25, 1.6, dist);
  gl_FragColor = vec4(col, a * uOpacity);
}`;

export const GROUND_VS = /*glsl:ground_vs*/`
uniform float uEps;
varying vec3 vW; varying vec3 vN;
${NOISE}
float height(vec2 p){
  // level with the foot of the mountain, rising into dunes only far outside the rings
  float far = smoothstep(15.5, 46.0, length(p));
  return -4.402 + far * fbm(p * 0.028 + 9.0) * 5.0;
}
void main(){
  vec2 p = position.xz;
  float e = uEps;
  float h = height(p);
  float hx = height(p + vec2(e, 0.0)) - height(p - vec2(e, 0.0));
  float hz = height(p + vec2(0.0, e)) - height(p - vec2(0.0, e));
  vN = normalize(vec3(-hx, 2.0 * e, -hz));
  vW = vec3(p.x, h, p.y);
  gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0);
}`;

export const MOUNT_VS = /*glsl:mount_vs*/`
varying vec3 vW; varying vec3 vN;
void main(){ vW = position; vN = normal; gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }`;
export const MOUNT_FS = /*glsl:mount_fs*/`
uniform sampler2D uRock; uniform vec4 uHole;
uniform vec3 uLightDir; uniform vec3 uGlow; uniform vec3 uFog; uniform vec3 uBg; uniform float uReveal; uniform float uTime;
uniform vec3 uCore; uniform vec3 uAmb; uniform float uShock; uniform float uShockSpeed;
varying vec3 vW; varying vec3 vN;
${NOISE}
${SKY}
float rh(vec2 uv){ return texture2D(uRock, uv).r; }
// height-map gradient sampled in texture space: filtered by the mip chain, so it stays smooth at any distance
vec3 rockG(vec2 uv, float e){
  float h = rh(uv);
  return vec3(h, (rh(uv + vec2(e, 0.0)) - h) / e, (rh(uv + vec2(0.0, e)) - h) / e);
}
// triplanar bump: height and its world-space gradient for one scale
vec4 rockLayer(vec3 p, vec3 w, float s){
  float e = 1.0 / 512.0;
  vec3 gx = rockG(p.zy * s, e), gy = rockG(p.xz * s, e), gz = rockG(p.xy * s, e);
  vec3 grad = w.x * vec3(0.0, gx.z, gx.y) + w.y * vec3(gy.y, 0.0, gy.z) + w.z * vec3(gz.y, gz.z, 0.0);
  return vec4(dot(w, vec3(gx.x, gy.x, gz.x)), grad * s);
}
void main(){
  if (vW.x > uHole.x && vW.x < uHole.z && vW.z > uHole.y && vW.z < uHole.w) discard;   // the ground leaves room for the mountain
  vec3 gN = normalize(vN);
  vec3 n0 = gN;

  // stone: one tiling height map, projected along the three axes at two scales
  vec3 w = pow(abs(n0), vec3(4.0)); w /= (w.x + w.y + w.z);
  vec4 l1 = rockLayer(vW, w, 0.16), l2 = rockLayer(vW + 3.7, w, 0.55);
  float h = 0.7 * l1.x + 0.3 * l2.x;
  float camD = length(cameraPosition - vW);
  vec3 bg = 0.10 * l1.yzw + 0.025 * l2.yzw;
  bg *= mix(1.0, 0.4, smoothstep(12.0, 45.0, camD));          // calmer in the distance: no shimmer
  bg -= dot(bg, n0) * n0;
  vec3 n = normalize(n0 - bg);

  float d = length(vW.xz);
  vec3 L = uLightDir;
  vec3 V = normalize(cameraPosition - vW);
  vec3 H = normalize(L + V);
  float diff = max(dot(n, L), 0.0);
  float spec = pow(max(dot(n, H), 0.0), 28.0);
  float sheen = pow(1.0 - max(dot(n, V), 0.0), 4.0) * max(dot(-V, L), 0.0);
  vec3 albedo = mix(vec3(0.045, 0.05, 0.07), vec3(0.20, 0.205, 0.23), smoothstep(0.12, 0.85, h));
  vec3 col = albedo * (uAmb + diff * uGlow * 7.5) + uGlow * (spec * 0.3 + sheen * 0.4);
  col += albedo * (uGlow * 3.6 + 0.4) * exp(-d * 0.10);            // light spilling from the screens
  col += albedo * 0.5 * max(n.y, 0.0);                             // soft top light so the stone reads
  col *= mix(0.55, 1.0, smoothstep(-4.4, -1.5, vW.y));             // lower ground sits deeper in shadow

  // the designer's shadow, thrown toward the viewer by the light behind him
  vec2 g = vW.xz;
  float sw = 0.34 + 0.10 * max(g.y, 0.0);
  float sh = (1.0 - smoothstep(sw * 0.45, sw, abs(g.x))) * smoothstep(-0.05, 0.3, g.y) * exp(-max(g.y, 0.0) * 0.3);
  col *= 1.0 - 0.6 * sh;

  // the end of the blue world: one pulse runs out over the stone from under his feet, following the relief.
  // A bright front with a short trail, and a flash at the stand as it leaves. uShock < 0 means no pulse.
  if (uShock >= 0.0) {
    float x = (d - uShock * uShockSpeed) / (0.7 + uShock * 0.9);
    float ring = exp(-x * x * 3.0) + (x < 0.0 ? exp(x * 0.8) * 0.35 : 0.0);
    float s = ring * exp(-uShock * 0.9) * smoothstep(0.0, 0.06, uShock) * 2.2 + exp(-d * 0.3) * exp(-uShock * 4.0) * 1.1;
    col += mix(uGlow, vec3(1.0), 0.3) * s;
  }

  float dist = length(cameraPosition - vW);
  col = mix(col, sky(-V), 1.0 - exp(-dist * 0.013));
  gl_FragColor = vec4(mix(uBg, col, uReveal), 1.0);
}`;

export const RIPPLE_VS = /*glsl:ripple_vs*/`
varying vec2 vP;
void main(){ vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
export const RIPPLE_FS = /*glsl:ripple_fs*/`
uniform float uTime; uniform float uAmt; uniform float uR; uniform vec3 uGlow;
varying vec2 vP;
void main(){
  float r = length(vP);
  float a = 0.0;
  for (int i = 0; i < 4; i++) {
    float ph = fract(uTime * 0.075 + float(i) * 0.25);
    float rad = uR + ph * 62.0;
    float w = 2.2 + ph * 6.5;
    float x = (r - rad) / w;
    a += exp(-x * x) * pow(1.0 - ph, 1.4) * smoothstep(0.0, 0.22, ph);
  }
  float h = (r - 17.0) / 15.0;
  a = a * 0.42 + 0.20 * exp(-h * h);          // plus a wide, soft glow behind the rings
  gl_FragColor = vec4(uGlow * a * uAmt, 1.0);
}`;

export const DOME_VS = /*glsl:dome_vs*/`
varying vec3 vDir;
void main(){
  vDir = position;
  vec4 w = modelMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
export const DOME_FS = /*glsl:dome_fs*/`
uniform vec3 uLightDir; uniform vec3 uGlow; uniform vec3 uFog; uniform vec3 uBg; uniform float uReveal; uniform float uTime;
uniform vec3 uCore;
varying vec3 vDir;
${NOISE}
${SKY}
void main(){ gl_FragColor = vec4(mix(uBg, sky(normalize(vDir)), uReveal), 1.0); }`;

export const DUST_VS = /*glsl:dust_vs*/`
attribute float aSeed;
uniform float uTime; uniform float uPx;
varying float vA;
void main(){
  vec3 p = position;
  p.x += sin(uTime * 0.11 + aSeed * 40.0) * 0.9;
  p.y += sin(uTime * 0.17 + aSeed * 71.0) * 0.5;
  p.z += cos(uTime * 0.09 + aSeed * 23.0) * 0.9;
  vec4 mv = viewMatrix * vec4(p, 1.0);
  float d = -mv.z;
  gl_PointSize = uPx * (0.5 + aSeed) * 24.0 / max(d, 0.5);
  vA = smoothstep(0.6, 3.0, d) * (1.0 - smoothstep(26.0, 50.0, d)) * (0.35 + 0.65 * fract(aSeed * 7.3));
  gl_Position = projectionMatrix * mv;
}`;
export const DUST_FS = /*glsl:dust_fs*/`
uniform vec3 uGlow; uniform vec3 uTint; uniform float uReveal;
varying float vA;
void main(){
  float r = length(gl_PointCoord - 0.5);
  float a = 1.0 - smoothstep(0.0, 0.5, r);
  gl_FragColor = vec4((uGlow + uTint) * a * a * vA * uReveal * 0.5, 1.0);
}`;

// The turn: the horizon tears along its own line. Drawn straight in clip space over everything. Behind the tear lies the
// dark of the world to come, lit red near the lips; the lips burn white-hot; red light leaks out around them. It is
// premultiplied: inside the tear it covers, outside it only adds light.
export const RIFT_VS = /*glsl:rift_vs*/`
void main(){ gl_Position = vec4(position.xy, 0.0, 1.0); }`;
export const RIFT_FS = /*glsl:rift_fs*/`
uniform vec2 uRes; uniform float uOpen; uniform float uFade; uniform float uAngle; uniform float uTime;
uniform vec3 uA; uniform vec3 uB; uniform vec3 uBg;
${NOISE}
void main(){
  vec2 p = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
  float c = cos(uAngle), s = sin(uAngle);
  vec2 q = vec2(c * p.x + s * p.y, -s * p.x + c * p.y);     // q.x runs along the tear, q.y across it
  float jag = (fbm(vec2(q.x * 2.2 + 4.0, uTime * 0.25)) - 0.5) * 0.28 + (fbm(vec2(q.x * 14.0, 7.0)) - 0.5) * 0.03;
  float d = abs(q.y - jag * (1.0 - 0.7 * uOpen));
  float w = uOpen * uOpen * 1.15;                            // half-width: past every corner of the screen at 1
  float lip = 0.004 + 0.018 * uOpen;
  float inside = 1.0 - smoothstep(w - 0.003, w + 0.003, d);
  float edge = exp(-pow((d - w) / lip, 2.0)) * smoothstep(0.0, 0.03, uOpen);
  float leak = exp(-max(d - w, 0.0) * 7.0) * smoothstep(0.0, 0.15, uOpen);
  // the other world's glow, strongest at the lips and breathing slowly in the middle, so the cut is red, not black
  float deep = exp(-max(w - d, 0.0) * 4.0);
  vec3 beyond = uBg + uB * (0.10 + 0.06 * fbm(p * 3.0 + uTime * 0.1) + 0.32 * deep);
  vec3 rim = mix(uB, vec3(1.0, 0.93, 0.86), 0.6);
  vec3 col = beyond * inside + rim * edge * 1.3 + (uB * 0.30 + uA * 0.06) * leak * (1.0 - inside);
  gl_FragColor = vec4(col, inside) * uFade;
}`;
