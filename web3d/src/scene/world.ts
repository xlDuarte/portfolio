import * as THREE from 'three';
import { CASES, PER_WORLD } from '../content/works';
import { ARC, CFG, PANEL_H } from './config';
import {
  DOME_FS, DOME_VS, DUST_FS, DUST_VS, GROUND_VS, MOUNT_FS, MOUNT_VS, PANEL_FS, PANEL_VS, RIPPLE_FS, RIPPLE_VS,
} from './shaders';

// The uniforms every custom shader shares. They work in display space.
export type Shared = {
  uTime: THREE.IUniform<number>; uReveal: THREE.IUniform<number>;
  uGlow: THREE.IUniform<THREE.Vector3>; uFog: THREE.IUniform<THREE.Vector3>; uBg: THREE.IUniform<THREE.Vector3>;
  uLightDir: THREE.IUniform<THREE.Vector3>;
  uCore: THREE.IUniform<THREE.Vector3>; uAmb: THREE.IUniform<THREE.Vector3>; uTint: THREE.IUniform<THREE.Vector3>;
  uShock: THREE.IUniform<number>; uShockSpeed: THREE.IUniform<number>;   // seconds since the shockwave left (−1: none), m/s
};
export type PanelUniforms = {
  map: THREE.IUniform<THREE.Texture>; uOpacity: THREE.IUniform<number>; uAspect: THREE.IUniform<number>;
  uHover: THREE.IUniform<number>; uDim: THREE.IUniform<number>; uFlash: THREE.IUniform<number>;
};
// `index` is the panel's slot (0 … 23) in either world; `tex` holds its screen in each world, loaded on demand.
export type Panel = THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial> & {
  userData: { index: number; delay: number; tex: (THREE.Texture | null)[]; jitter: number };
};

export const panelUniforms = (m: Panel) => m.material.uniforms as unknown as PanelUniforms;

/* ───────────── rings of curved canvases ───────────── */
function arcGeometry() {
  const seg = 32, pos: number[] = [], uv: number[] = [], idx: number[] = [];
  for (let i = 0; i <= seg; i++) {
    const t = i / seg, a = -ARC / 2 + t * ARC;
    const x = Math.sin(a) * CFG.R, z = -Math.cos(a) * CFG.R;
    pos.push(x, 0, z, x, PANEL_H, z);
    uv.push(t, 0, t, 1);                       // upright and unmirrored when seen from inside the ring
    if (i < seg) { const k = i * 2; idx.push(k, k + 2, k + 1, k + 1, k + 2, k + 3); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  return g;
}
function blank() {
  const c = document.createElement('canvas'); c.width = 16; c.height = 10;
  const x = c.getContext('2d')!; x.fillStyle = '#8a8a8a'; x.fillRect(0, 0, 16, 10);
  return new THREE.CanvasTexture(c);
}

const b64 = <T>(str: string, T: new (b: ArrayBuffer) => T) => {
  const r = atob(str), u = new Uint8Array(r.length);
  for (let i = 0; i < r.length; i++) u[i] = r.charCodeAt(i);
  return new T(u.buffer);
};

export function buildWorld(scene: THREE.Scene, renderer: THREE.WebGLRenderer, U: Shared, texLoader: THREE.TextureLoader) {
  const grey = blank();
  const maxAniso = renderer.capabilities.getMaxAnisotropy();

  const panelGeo = arcGeometry();
  const rings: THREE.Group[] = [], panels: Panel[] = [];
  for (let r = 0; r < CFG.rings; r++) {
    const ring = new THREE.Group();
    // ring 0 is the top one: works 01–09 sit on the outer band of the hero view
    ring.position.y = CFG.baseY + (CFG.rings - 1 - r) * (PANEL_H + CFG.ringGap);
    ring.rotation.y = r * 0.41;
    for (let i = 0; i < CFG.perRing; i++) {
      const n = r * CFG.perRing + i;
      const mat = new THREE.ShaderMaterial({
        vertexShader: PANEL_VS, fragmentShader: PANEL_FS, transparent: true, side: THREE.DoubleSide,
        uniforms: { map: { value: grey }, uOpacity: { value: 0 }, uAspect: { value: CFG.aspect }, uHover: { value: 0 }, uDim: { value: 0 }, uFlash: { value: 0 },
          uReveal: U.uReveal, uGlow: U.uGlow, uFog: U.uFog },
      });
      const m = new THREE.Mesh(panelGeo, mat) as Panel;
      m.rotation.y = -i / CFG.perRing * Math.PI * 2;
      m.userData = { index: n, delay: 0.35 + r * 0.28 + Math.random() * 1.1, tex: [null, null], jitter: Math.random() };   // when it surfaces, in seconds
      ring.add(m); panels.push(m);
    }
    scene.add(ring); rings.push(ring);
  }

  /* ───────────── the place: rock, sand, sky ───────────── */
  // the mountain he stands on: the Cinema 4D asset, summit flattened into a stand and moved to the origin
  const rockTex: THREE.IUniform<THREE.Texture> = { value: grey };
  texLoader.load('assets/rock.jpg', t => { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = maxAniso; rockTex.value = t; });
  const stone = (vs: string, hole: THREE.Vector4, extra: Record<string, THREE.IUniform> = {}) => new THREE.ShaderMaterial({
    vertexShader: vs, fragmentShader: MOUNT_FS,
    uniforms: { uRock: rockTex, uHole: { value: hole }, uLightDir: U.uLightDir, uGlow: U.uGlow, uFog: U.uFog, uBg: U.uBg, uReveal: U.uReveal, uTime: U.uTime, uCore: U.uCore, uAmb: U.uAmb, uShock: U.uShock, uShockSpeed: U.uShockSpeed, ...extra },
  });
  { // the plain around it: same stone, same light, a hole where the mountain's footprint sits
    const g = new THREE.PlaneGeometry(460, 460, 340, 340); g.rotateX(-Math.PI / 2);
    const m = new THREE.Mesh(g, stone(GROUND_VS, new THREE.Vector4(-10.0, -11.0, 11.6, 10.6), { uEps: { value: 0.6 } }));
    m.frustumCulled = false; scene.add(m);
  }
  fetch('assets/mountain.json').then(r => r.json() as Promise<{ pos: string; idx: string }>).then(m => {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(b64(m.pos, Float32Array), 3));
    g.setIndex(new THREE.BufferAttribute(b64(m.idx, Uint16Array), 1));
    g.computeVertexNormals();
    const mesh = new THREE.Mesh(g, stone(MOUNT_VS, new THREE.Vector4(1, 1, -1, -1)));
    mesh.frustumCulled = false; scene.add(mesh);
  }).catch(err => console.warn('mountain failed to load', err));

  const dome = new THREE.Mesh(new THREE.SphereGeometry(500, 32, 20), new THREE.ShaderMaterial({
    vertexShader: DOME_VS, fragmentShader: DOME_FS, side: THREE.BackSide, depthWrite: false,
    uniforms: { uLightDir: U.uLightDir, uGlow: U.uGlow, uFog: U.uFog, uBg: U.uBg, uReveal: U.uReveal, uTime: U.uTime, uCore: U.uCore },
  }));
  dome.renderOrder = -10; dome.frustumCulled = false; scene.add(dome);

  // hero: soft blue rings travelling outward from under the gallery
  const rippleGeo = new THREE.PlaneGeometry(400, 400); rippleGeo.rotateX(-Math.PI / 2);
  const ripple = new THREE.Mesh(rippleGeo, new THREE.ShaderMaterial({
    vertexShader: RIPPLE_VS, fragmentShader: RIPPLE_FS, transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending,
    uniforms: { uTime: U.uTime, uGlow: U.uGlow, uAmt: { value: 0 }, uR: { value: 9.0 } },
  }));
  ripple.position.y = 0; ripple.renderOrder = -1; scene.add(ripple);   // under the gallery: drawn before the canvases, so they simply sit on top

  const DUST = 800, dPos = new Float32Array(DUST * 3), dSeed = new Float32Array(DUST);
  for (let i = 0; i < DUST; i++) {
    const a = Math.random() * Math.PI * 2, r = Math.sqrt(Math.random()) * 15;
    dPos[i * 3] = Math.cos(a) * r; dPos[i * 3 + 1] = -2 + Math.random() * 14; dPos[i * 3 + 2] = Math.sin(a) * r;
    dSeed[i] = Math.random();
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute('position', new THREE.BufferAttribute(dPos, 3));
  dustGeo.setAttribute('aSeed', new THREE.BufferAttribute(dSeed, 1));
  const dust = new THREE.Points(dustGeo, new THREE.ShaderMaterial({
    vertexShader: DUST_VS, fragmentShader: DUST_FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uTime: U.uTime, uGlow: U.uGlow, uTint: U.uTint, uReveal: U.uReveal, uPx: { value: 1 } },
  }));
  dust.frustumCulled = false; dust.renderOrder = 20; scene.add(dust);

  // each world's screens load on demand: the automotive set at once, the industrial set when the flip comes near
  const loaded = [false, false];
  function loadWorld(w: number) {
    if (loaded[w]) return; loaded[w] = true;
    for (const m of panels) {
      const c = CASES[w * PER_WORLD + m.userData.index];
      texLoader.load(c.src, t => { t.anisotropy = maxAniso; m.userData.tex[w] = t; });
    }
  }
  loadWorld(0);

  return { rings, panels, dome, ripple, dust, grey, maxAniso, loadWorld };
}
