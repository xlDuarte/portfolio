import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { CFG } from './config';

// The designer: Gabriel as a MetaPerson avatar (Avatar SDK), standing on the summit. One outfit per world: the blue
// (automotive) one from the start, the red (industrial) one loaded as the turn approaches and swapped in at the cut,
// while he is out of sight. Both share the rig (Mixamo bone names) and the idle: the Mixamo "Breathing Idle",
// retargeted to this rig (assets/idle.json: curves only, 30 fps, loops). Glances to the side are layered on top in code.

type IdleData = { fps: number; frames: number; tracks: Record<string, { q?: string; dp?: string }> };
type Avatar = { model: THREE.Group; mixer: THREE.AnimationMixer | null; bones: Record<string, THREE.Object3D>; mats: Fade[] };
type Fade = { m: THREE.MeshStandardMaterial; opacity: number; transparent: boolean };

const GLANCE = { s3: 'Spine2', neck: 'Neck', head: 'Head' } as const;
const look = { yaw: 0, pitch: 0, tYaw: 0, tPitch: 0.08, next: 2.5 };
const avatars: (Avatar | undefined)[] = [];
let active = 0;
const _e = new THREE.Euler(), _q = new THREE.Quaternion();

// In this rig every spine bone has local Y running up the spine (turn) and local X across the body (nod).
export function updateIdle(t: number, dt: number) {
  const av = avatars[active];
  if (!av) return;
  if (t > look.next) {              // every few seconds: glance somewhere else, or back to centre
    look.next = t + 2.8 + Math.random() * 5;
    look.tYaw = Math.random() < 0.22 ? 0 : (Math.random() * 2 - 1) * 1.0;
    look.tPitch = -0.03 + Math.random() * 0.32;
  }
  const k = 1 - Math.exp(-dt * 1.5);
  look.yaw += (look.tYaw - look.yaw) * k; look.pitch += (look.tPitch - look.pitch) * k;
  if (!av.mixer) return;
  av.mixer.update(dt);
  const add = (b: keyof typeof GLANCE, pitch: number, yaw: number) => av.bones[b]?.quaternion.multiply(_q.setFromEuler(_e.set(pitch, yaw, 0)));
  add('s3', look.pitch * 0.05, look.yaw * 0.10); add('neck', look.pitch * 0.2, look.yaw * 0.16); add('head', look.pitch * 0.35, look.yaw * 0.34);
}

function idleClip(model: THREE.Object3D, a: IdleData) {
  const dec = (str: string) => { const r = atob(str), u = new Uint8Array(r.length); for (let i = 0; i < r.length; i++) u[i] = r.charCodeAt(i); return new Float32Array(u.buffer); };
  const times = Float32Array.from({ length: a.frames }, (_, i) => i / a.fps), tracks: THREE.KeyframeTrack[] = [];
  for (const [name, tr] of Object.entries(a.tracks)) {
    const bone = model.getObjectByName(name);
    if (!bone) continue;
    if (tr.q) tracks.push(new THREE.QuaternionKeyframeTrack(name + '.quaternion', times, dec(tr.q)));
    if (tr.dp) {                    // the hips' motion is stored as an offset from rest, so it fits either outfit
      const d = dec(tr.dp), p = bone.position;
      for (let i = 0; i < d.length; i += 3) { d[i] += p.x; d[i + 1] += p.y; d[i + 2] += p.z; }
      tracks.push(new THREE.VectorKeyframeTrack(name + '.position', times, d));
    }
  }
  if (!tracks.length) throw new Error('no idle tracks matched the rig');
  return new THREE.AnimationClip('idle', -1, tracks);
}

export function buildDesigner(scene: THREE.Scene, maxAniso: number) {
  const figure = new THREE.Group();
  figure.rotation.y = CFG.faceCamera ? 0 : Math.PI; figure.visible = false; scene.add(figure);

  const rim = new THREE.DirectionalLight(0x6f8dff, 0);  rim.position.set(1.5, 4, -26); rim.target = figure; scene.add(rim);
  const key = new THREE.DirectionalLight(0xdfe6ff, 0);  key.position.set(4, 7, 9);     key.target = figure; scene.add(key);
  const top = new THREE.DirectionalLight(0xc9d4ff, 0);  top.position.set(-2, 12, 1);   top.target = figure; scene.add(top);
  const amb = new THREE.HemisphereLight(0x8fa3ff, 0x10131c, 0); scene.add(amb);
  const kickL = new THREE.DirectionalLight(0x2e4de8, 0); kickL.position.set(-7, 2.5, -6); kickL.target = figure; scene.add(kickL);
  const kickR = new THREE.DirectionalLight(0x3b5cff, 0); kickR.position.set(7, 3.5, -5);  kickR.target = figure; scene.add(kickR);
  const rimU = { value: new THREE.Vector3() };
  // each light's colour in the automotive (blue) and industrial (red) world; update() blends them
  const tones: [THREE.Color, THREE.Color, THREE.Color][] = ([
    [rim, 0x6f8dff, 0xff7a6a], [key, 0xdfe6ff, 0xffe6df], [top, 0xc9d4ff, 0xffd6c9], [kickL, 0x2e4de8, 0xe8402e], [kickR, 0x3b5cff, 0xff5a3b],
  ] as [THREE.DirectionalLight, number, number][]).map(([l, a, b]) => [l.color, new THREE.Color(a), new THREE.Color(b)]);
  const sky = [new THREE.Color(0x8fa3ff), new THREE.Color(0xffa08f)], ground = [new THREE.Color(0x10131c), new THREE.Color(0x1c1110)];
  const RIM = [new THREE.Vector3(0.05, 0.13, 1.0), new THREE.Vector3(1.0, 0.18, 0.08)];

  // contre-jour: a fresnel edge in the colour of the light behind him, added to every material of the avatar
  const rimPatch = (sh: THREE.WebGLProgramParametersWithUniforms) => {
    sh.uniforms.uRim = rimU;
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform vec3 uRim;')
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n{ float fr = pow(1.0 - clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0), 2.0); totalEmissiveRadiance += uRim * fr; }');
  };

  const idleData = fetch(CFG.idle).then(r => { if (!r.ok) throw new Error(`idle ${r.status}`); return r.json() as Promise<IdleData>; });
  let scale = 0;                    // set by the first avatar, kept for the second: same person, same size
  const loading: (Promise<void> | undefined)[] = [];

  function load(w: number) {
    if (loading[w]) return;
    // The textures are embedded; by default the loader decodes them with fetch(blob:), which the site's CSP refuses
    // (connect-src has no blob:). An <img> on the blob URL is allowed (img-src blob:), so hand it a TextureLoader.
    const loader = new GLTFLoader().register(parser => {
      (parser as unknown as { textureLoader: THREE.Loader }).textureLoader = new THREE.TextureLoader(parser.options.manager);
      return { name: 'csp_safe_images' };
    });
    loading[w] = loader.loadAsync(CFG.models[w]).then(async gltf => {
      const model = gltf.scene;
      const seen = new Set<THREE.Material>(), mats: Fade[] = [];
      model.traverse(o => {
        const mesh = o as THREE.Mesh;
        if (!mesh.isMesh) return;
        mesh.frustumCulled = false;
        const m = mesh.material as THREE.MeshStandardMaterial;
        if (seen.has(m)) return;
        seen.add(m);
        if (m.map) m.map.anisotropy = maxAniso;
        m.onBeforeCompile = rimPatch;
        mats.push({ m, opacity: m.opacity, transparent: m.transparent });
      });
      // height from the skeleton at rest: the top-of-head joint, feet at the avatar's origin
      model.updateMatrixWorld(true);
      const head = model.getObjectByName('HeadTop_End');
      if (!scale) scale = CFG.modelHeight / (head ? head.getWorldPosition(new THREE.Vector3()).y : 1.8);
      model.scale.setScalar(scale);
      model.visible = false;
      figure.add(model);

      const bones: Avatar['bones'] = {};
      for (const [k, n] of Object.entries(GLANCE)) { const b = model.getObjectByName(n); if (b) bones[k] = b; }
      let mixer: THREE.AnimationMixer | null = null;
      try {
        mixer = new THREE.AnimationMixer(model);
        mixer.clipAction(idleClip(model, await idleData)).play();
      } catch (err) {
        mixer = null;
        console.warn('idle clip unavailable, the avatar stands in its rest pose', err);
      }
      avatars[w] = { model, mixer, bones, mats };
    }).catch(err => console.warn('avatar failed to load', CFG.models[w], err));
  }
  load(0);

  // per frame: fade him in with the reveal and light him; `mix` runs 0 (blue world) → 1 (red world). The outfit
  // follows the world, switching at the cut, when he is hidden (keeps the blue one if the red is not in yet).
  function update(reveal: number, mix = 0) {
    for (const [c, a, b] of tones) c.copy(a).lerp(b, mix);
    amb.color.copy(sky[0]).lerp(sky[1], mix); amb.groundColor.copy(ground[0]).lerp(ground[1], mix);
    const want = mix >= 0.5 && avatars[1] ? 1 : 0;
    if (want !== active || !avatars[active]?.model.visible) {
      avatars.forEach((av, i) => { if (av) av.model.visible = i === want; });
      active = want;
    }
    figure.visible = reveal > 0.01 && !!avatars[active];
    const fa = sstep(0.05, 0.6, reveal);
    for (const { m, opacity, transparent } of avatars[active]?.mats ?? []) { m.opacity = opacity * fa; m.transparent = transparent || fa < 0.999; }
    rim.intensity = 2.6 * reveal; key.intensity = 1.5 * reveal; top.intensity = 0.8 * reveal; amb.intensity = 1.25 * reveal;
    kickL.intensity = 2.0 * reveal; kickR.intensity = 1.6 * reveal; rimU.value.copy(RIM[0]).lerp(RIM[1], mix).multiplyScalar(0.42 * reveal);
  }
  return { update, load };
}

const sstep = (a: number, b: number, v: number) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
