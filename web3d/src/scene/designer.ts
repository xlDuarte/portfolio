import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { CFG } from './config';

// The designer: a rigged character (Sketchfab, "Rp_nathan_animated_003_walking" by raguilerar8980, CC BY 4.0,
// texture recoloured) standing on the summit, with the Mixamo "Breathing Idle" baked for this rig into the same file
// (assets/designer.json → idle: curves only, 30 fps, loops). Glances to the side are layered on top in code.

type IdleData = { fps: number; frames: number; tracks: Record<string, { q?: string; p?: string }> };
type ModelPack = { gltf: object; bin: string; idle?: IdleData };
type Arm = { up: string; fore: string; side: number; s: number; a: number; f: number; tS: number; tA: number; tF: number; next: number };

const P = 'rp_nathan_animated_003_walking_';
const idle = {
  ready: false, mixer: null as THREE.AnimationMixer | null,
  b: {} as Record<string, THREE.Object3D>, q: {} as Record<string, THREE.Quaternion>,
  yaw: 0, pitch: 0, tYaw: 0, tPitch: 0.08, next: 2.5, lean: 0.7, tLean: 0.7, nextLean: 8, body: 0, tBody: 0,
  arms: [{ up: 'armL', fore: 'foreL', side: 1, s: 0, a: 0, f: 0.1, tS: 0.05, tA: 0, tF: 0.15, next: 1.5 },
         { up: 'armR', fore: 'foreR', side: -1, s: 0, a: 0, f: 0.1, tS: -0.04, tA: 0, tF: 0.3, next: 4 }] as Arm[],
};
const _e = new THREE.Euler(), _q = new THREE.Quaternion();
function pose(k: string, x: number, y: number, z: number) { const b = idle.b[k]; if (b) b.quaternion.copy(idle.q[k]).multiply(_q.setFromEuler(_e.set(x, y, z))); }

// Bone frames in this rig: local X runs up the spine (turn), local Z is the nod axis, local Y is side tilt.
export function updateIdle(t: number, dt: number) {
  if (!idle.ready) return;
  if (t > idle.next) {              // every few seconds: glance somewhere else, or back to centre
    idle.next = t + 2.8 + Math.random() * 5;
    idle.tYaw = Math.random() < 0.22 ? 0 : (Math.random() * 2 - 1) * 1.0;
    idle.tPitch = -0.03 + Math.random() * 0.32;
  }
  if (t > idle.nextLean) {          // now and then: lean the upper body the other way (feet stay planted)
    idle.nextLean = t + 8 + Math.random() * 9;
    idle.tLean = -Math.sign(idle.tLean) * (0.6 + Math.random() * 0.4);
  }
  const k = 1 - Math.exp(-dt * 1.5), k2 = 1 - Math.exp(-dt * 0.75);
  idle.yaw += (idle.tYaw - idle.yaw) * k; idle.pitch += (idle.tPitch - idle.pitch) * k;
  idle.lean += (idle.tLean - idle.lean) * k2; idle.body += (idle.tBody - idle.body) * k2;
  const br = Math.sin(t * 1.45), sw = Math.sin(t * 0.37) * 0.5 + Math.sin(t * 0.23 + 1.3) * 0.5;
  const { yaw, pitch, lean } = idle;
  if (idle.mixer) {                 // authored idle, plus the occasional glance to the side layered on top
    idle.mixer.update(dt);
    const add = (k3: string, x: number, y: number, z: number) => { const b = idle.b[k3]; if (b) b.quaternion.multiply(_q.setFromEuler(_e.set(x, y, z))); };
    add('s3', yaw * 0.10, 0, pitch * 0.05); add('neck', yaw * 0.16, 0, pitch * 0.2); add('head', yaw * 0.34, 0, pitch * 0.35);
    return;
  }
  // fallback without the baked idle: the whole idle in code
  pose('s1', yaw * 0.06, lean * 0.03 + sw * 0.01, br * 0.006);
  pose('s2', yaw * 0.10, lean * 0.02, br * 0.012);
  pose('s3', yaw * 0.16, 0, br * 0.012 + pitch * 0.10);
  pose('neck', yaw * 0.22, 0, pitch * 0.35);
  pose('head', yaw * 0.46, sw * 0.03, pitch * 0.55);
  // arms: each side drifts between relaxed positions on its own clock (shoulder swing, a little lift, elbow bend)
  for (const a of idle.arms) {
    if (t > a.next) {
      a.next = t + 3.5 + Math.random() * 6;
      a.tS = (Math.random() * 2 - 1) * 0.16; a.tA = -0.03 + Math.random() * 0.09; a.tF = 0.04 + Math.pow(Math.random(), 1.6) * 0.6;
    }
    const ka = 1 - Math.exp(-dt * 0.9);
    a.s += (a.tS - a.s) * ka; a.a += (a.tA - a.a) * ka; a.f += (a.tF - a.f) * ka;
    pose(a.up, 0, -a.a - br * 0.008, a.s + sw * 0.035 * a.side + yaw * 0.05 * a.side);
    pose(a.fore, 0, 0, -(a.f + br * 0.012 + Math.abs(yaw) * 0.08));
  }
}

// The model ships as glTF JSON plus its buffer in base64; it's packed into a GLB in memory and parsed.
async function loadModel(url: string) {
  const pack = await (await fetch(url)).json() as ModelPack;
  const json = new TextEncoder().encode(JSON.stringify(pack.gltf));
  const jl = Math.ceil(json.length / 4) * 4;
  const raw = atob(pack.bin), bl = Math.ceil(raw.length / 4) * 4;
  const glb = new Uint8Array(12 + 8 + jl + 8 + bl).fill(0x20, 20, 20 + jl), dv = new DataView(glb.buffer);
  dv.setUint32(0, 0x46546C67, true); dv.setUint32(4, 2, true); dv.setUint32(8, glb.length, true);
  dv.setUint32(12, jl, true); dv.setUint32(16, 0x4E4F534A, true); glb.set(json, 20);
  const o = 20 + jl;
  dv.setUint32(o, bl, true); dv.setUint32(o + 4, 0x004E4942, true);
  for (let i = 0; i < raw.length; i++) glb[o + 8 + i] = raw.charCodeAt(i);
  return { gltf: await new GLTFLoader().parseAsync(glb.buffer, ''), idle: pack.idle };
}

export function buildDesigner(scene: THREE.Scene, texLoader: THREE.TextureLoader, maxAniso: number) {
  const figure = new THREE.Group();
  const FIG_YAW = CFG.faceCamera ? 0 : Math.PI;
  figure.rotation.y = FIG_YAW; figure.visible = false; scene.add(figure);
  const figureMats: THREE.MeshStandardMaterial[] = [], figureMeshes: THREE.Mesh[] = [];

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

  loadModel(CFG.model).then(({ gltf, idle: clip }) => {
    const model = gltf.scene;
    const mat = new THREE.MeshStandardMaterial({ color: 0x34363c, roughness: 0.85, metalness: 0, transparent: true, opacity: 0 });
    texLoader.load(CFG.texture, t => {
      t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = maxAniso;
      mat.map = t; mat.color.set(0xffffff); mat.needsUpdate = true;
    });
    model.traverse(o => { if ((o as THREE.Mesh).isMesh) { const m = o as THREE.Mesh; m.frustumCulled = false; m.material = mat; figureMeshes.push(m); } });
    mat.onBeforeCompile = sh => {       // blue contre-jour: a fresnel edge in the colour of the light behind him
      sh.uniforms.uRim = rimU;
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform vec3 uRim;')
        .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n{ float fr = pow(1.0 - clamp(dot(normalize(normal), normalize(vViewPosition)), 0.0, 1.0), 2.0); totalEmissiveRadiance += uRim * fr; }');
    };
    figureMats.push(mat);

    // size from the bind-pose geometry (a skinned mesh has no reliable world box before its first render)
    let h = 2.94, minY = -0.02;
    const sk = figureMeshes[0] as THREE.SkinnedMesh | undefined;
    if (sk && sk.skeleton) {
      model.updateMatrixWorld(true);
      sk.geometry.computeBoundingBox();
      const ws = sk.skeleton.bones[0].getWorldScale(new THREE.Vector3()).y, bb = sk.geometry.boundingBox!;
      if (ws > 0 && bb.max.y > bb.min.y) { h = (bb.max.y - bb.min.y) * ws; minY = bb.min.y * ws; }
    }
    const s = CFG.modelHeight / h;
    model.scale.setScalar(s); model.position.y = -minY * s;
    figure.add(model);

    const B = (n: string) => model.getObjectByName(P + n);
    const map: Record<string, string> = { s1: 'spine_01_03', s2: 'spine_02_04', s3: 'spine_03_05', neck: 'neck_06', head: 'head_07', armL: 'upperarm_l_024', armR: 'upperarm_r_049', foreL: 'lowerarm_l_025', foreR: 'lowerarm_r_050' };
    const bind = () => { for (const [k2, n] of Object.entries(map)) { const bone = B(n); if (bone) { idle.b[k2] = bone; idle.q[k2] = bone.quaternion.clone(); } } idle.ready = true; };

    // Idle: the Mixamo "Breathing Idle" baked for this same rig (curves only, 30 fps, loops).
    return Promise.resolve(clip).then(a => {
      if (!a) throw new Error('the model has no baked idle');
      const dec = (str: string) => { const r = atob(str), u = new Uint8Array(r.length); for (let i = 0; i < r.length; i++) u[i] = r.charCodeAt(i); return new Float32Array(u.buffer); };
      const times = Float32Array.from({ length: a.frames }, (_, i) => i / a.fps), tracks: THREE.KeyframeTrack[] = [];
      for (const [name, tr] of Object.entries(a.tracks)) {
        if (!model.getObjectByName(name)) continue;
        if (tr.q) tracks.push(new THREE.QuaternionKeyframeTrack(name + '.quaternion', times, dec(tr.q)));
        if (tr.p) tracks.push(new THREE.VectorKeyframeTrack(name + '.position', times, dec(tr.p)));
      }
      if (!tracks.length) throw new Error('no tracks matched the rig');
      idle.mixer = new THREE.AnimationMixer(model);
      idle.mixer.clipAction(new THREE.AnimationClip('idle', -1, tracks)).play();
      bind();
    }).catch(err => {
      // Fallback: rest pose with the arms brought down, moved procedurally.
      console.warn('idle clip unavailable, using the procedural idle', err);
      const bend = (n: string, x: number, y: number, z: number) => { const bone = B(n); if (bone) bone.quaternion.multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(x, y, z))); };
      bend('upperarm_l_024', 0, 1.32, 0); bend('upperarm_r_049', 0, 1.32, 0);
      bend('lowerarm_l_025', 0.65, 0, -0.22); bend('lowerarm_r_050', 0.65, 0, -0.22);
      const curl = [0.24, 0.36, 0.26];
      model.traverse(o => { const m = /_(index|middle|ring|pinky)_0([123])_[lr]_/.exec(o.name); if (m) o.quaternion.multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(0, 0, curl[+m[2] - 1]))); });
      bind();
    });
  }).catch(err => console.warn('designer model failed to load', err));

  // per frame: fade him in with the reveal and light him; `mix` runs 0 (blue world) → 1 (red world)
  function update(reveal: number, mix = 0) {
    for (const [c, a, b] of tones) c.copy(a).lerp(b, mix);
    amb.color.copy(sky[0]).lerp(sky[1], mix); amb.groundColor.copy(ground[0]).lerp(ground[1], mix);
    figure.visible = reveal > 0.01;
    const fa = sstep(0.05, 0.6, reveal);
    for (const m of figureMats) { m.opacity = fa; m.transparent = fa < 0.999; }
    rim.intensity = 2.6 * reveal; key.intensity = 1.5 * reveal; top.intensity = 0.8 * reveal; amb.intensity = 1.25 * reveal;
    kickL.intensity = 2.0 * reveal; kickR.intensity = 1.6 * reveal; rimU.value.copy(RIM[0]).lerp(RIM[1], mix).multiplyScalar(0.42 * reveal);
  }
  return { update };
}

const sstep = (a: number, b: number, v: number) => { const t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); };
