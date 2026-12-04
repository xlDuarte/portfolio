import * as THREE from 'three';
import { CASES, PER_WORLD } from '../content/works';
import { CAM_TOP, CFG, FX, PALETTE, PANEL_H, PHASE, TAN } from './config';
import { buildDesigner, updateIdle } from './designer';
import { buildFx } from './fx';
import { buildOverlays } from './overlays';
import { buildWorld, panelUniforms, type Panel, type Shared } from './world';

// The whole scene: renderer, world, designer, overlays, scroll / pointer / drag input and the frame loop.
// Scroll drives one value p (0 → 1 over the 1400vh track) through two worlds. In each, the hero fades, the world is
// revealed and the camera descends from straight above the designer's head to his side, inside the rings. Between
// them the horizon rolls 180°: the automotive screens sink, the world goes dark at the half turn, blue turns red, and
// the camera rises over the industrial world, whose screens surface the way the first ones did.
// On top of that: a shockwave closes the blue world, the turn is a dolly zoom with the horizon tearing open, and a
// click flies the camera into a screen before its case opens.
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
const sstep = (a: number, b: number, v: number) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));
const easeIO = (t: number) => t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;

export function startScene() {
  /* ───────────── renderer ───────────── */
  const canvas = $<HTMLCanvasElement>('gl');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 800);

  const BG0 = new THREE.Color(0x191919), bg = new THREE.Color(), bgOut = new THREE.Color();
  const FOGS = PALETTE.fog.map(c => new THREE.Color(c)), FOG = FOGS[0].clone();
  const v3 = (a: number[]) => new THREE.Vector3(a[0], a[1], a[2]);
  const U: Shared = {   // custom shaders work in display space
    uTime: { value: 0 }, uReveal: { value: 0 },
    uGlow: { value: v3(PALETTE.glow[0]) },   // #2e4de8, the brand blue; red in the industrial world
    uFog: { value: new THREE.Vector3(...FOG.clone().convertLinearToSRGB().toArray()) },
    uBg: { value: new THREE.Vector3() },
    uLightDir: { value: new THREE.Vector3(0, 0.10, -1).normalize() },
    uCore: { value: v3(PALETTE.core[0]) }, uAmb: { value: v3(PALETTE.amb[0]) }, uTint: { value: v3(PALETTE.tint[0]) },
    uShock: { value: -1 }, uShockSpeed: { value: FX.shock.speed },
  };
  // blend one palette entry between the worlds into a uniform
  const blend = (u: THREE.Vector3, k: keyof typeof PALETTE, mix: number) => {
    const [a, b] = PALETTE[k] as number[][]; u.set(lerp(a[0], b[0], mix), lerp(a[1], b[1], mix), lerp(a[2], b[2], mix));
  };
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;   // no roll: the flip becomes a crossfade
  const fog = new THREE.FogExp2(0x000000, 0.011);
  scene.fog = fog;

  const texLoader = new THREE.TextureLoader();
  const { rings, panels, dome, ripple, dust, maxAniso, grey, loadWorld } = buildWorld(scene, renderer, U, texLoader);
  const designer = buildDesigner(scene, maxAniso);
  const fx = buildFx(scene, U);

  /* ───────────── walkthrough: fly into a screen, open its case, fly back out on close ───────────── */
  // k runs 0 → 1 on the way in and back to 0 on the way out; dir is +1, −1 or 0 (resting)
  const fly = { k: 0, dir: 0, dur: 1, panel: null as Panel | null, index: -1, opened: false };
  const P = new THREE.Vector3(), T = new THREE.Vector3();
  const panelCentre = (m: Panel, out: THREE.Vector3) => m.localToWorld(out.set(0, PANEL_H / 2, -CFG.R));
  const { anyOpen, openCase, setWorld } = buildOverlays(() => { if (fly.panel) fly.dir = -1; });
  function flyTo(m: Panel, index: number) {
    if (still) { openCase(index); return; }
    panelCentre(m, P);
    const turn = Math.abs(wrap(Math.atan2(P.x, P.z) - Math.atan2(camera.position.x, camera.position.z)));
    Object.assign(fly, { panel: m, index, dir: 1, opened: false, dur: FX.fly.base + FX.fly.perTurn * turn / Math.PI });
    document.body.classList.add('locked');
  }

  /* ───────────── scroll + pointer + hover ───────────── */
  const hero = $('hero'), hero2 = $('hero2'), hint = $('hint'), hint2 = $('hint2'), hintFlip = $('hintFlip'), tip = $('tip');
  const worldTags = [$('w0'), $('w1')];
  let wTex = 0;   // whose screens the rings show: 0 automotive, 1 industrial
  const tipImg = tip.querySelector('img')!, tipN = tip.querySelector<HTMLElement>('.n')!, tipB = tip.querySelector('b')!, tipT = tip.querySelector<HTMLElement>('.t')!;
  let target = 0, p = 0, mx = 0, my = 0, tmx = 0, tmy = 0;
  const ptr = new THREE.Vector2(9, 9); let ptrOn = false, px = 0, py = 0, hovered = -1, slow = 1;
  const ray = new THREE.Raycaster();
  const readScroll = () => { const max = document.documentElement.scrollHeight - innerHeight; target = max > 0 ? clamp(scrollY / max, 0, 1) : 0; };
  addEventListener('scroll', readScroll, { passive: true });
  addEventListener('pointermove', e => {
    tmx = e.clientX / innerWidth * 2 - 1; tmy = -(e.clientY / innerHeight * 2 - 1);
    px = e.clientX; py = e.clientY; ptr.set(tmx, tmy);
    ptrOn = e.target === canvas && e.pointerType !== 'touch';
  });
  document.addEventListener('pointerleave', () => { ptrOn = false; });
  function pickMesh(): Panel | null {
    ray.setFromCamera(ptr, camera);
    const hit = ray.intersectObjects<Panel>(panels, false).find(h => panelUniforms(h.object).uOpacity.value > 0.6);
    return hit ? hit.object : null;
  }
  const pick = () => { const m = pickMesh(); return m ? wTex * PER_WORLD + m.userData.index : -1; };   // index into CASES

  // Each ring can be grabbed and spun on its own. The pointer is projected onto the rings' cylinder,
  // so the same drag works from above (circular) and from inside (sideways).
  type Drag = { i: number; a: number; moved: number; x: number; y: number; v: number; time: number; id: number };
  let drag: Drag | null = null, skipClick = false;
  const extra = rings.map(() => 0);
  function angleAt() {
    ray.setFromCamera(ptr, camera);
    const o = ray.ray.origin, d = ray.ray.direction;
    const a = d.x * d.x + d.z * d.z; if (a < 1e-8) return null;
    const b = 2 * (o.x * d.x + o.z * d.z), c = o.x * o.x + o.z * o.z - CFG.R * CFG.R;
    const disc = b * b - 4 * a * c; if (disc < 0) return null;
    const t = (-b + Math.sqrt(disc)) / (2 * a); if (t <= 0) return null;
    return Math.atan2(o.x + d.x * t, -(o.z + d.z * t));
  }
  const setPtr = (e: PointerEvent | MouseEvent) => ptr.set(e.clientX / innerWidth * 2 - 1, -(e.clientY / innerHeight * 2 - 1));
  canvas.addEventListener('pointerdown', e => {
    if (e.button > 0 || anyOpen()) return;
    setPtr(e); const m = pickMesh(), a = angleAt();
    if (!m || a === null) return;
    drag = { i: rings.indexOf(m.parent as THREE.Group), a, moved: 0, x: e.clientX, y: e.clientY, v: 0, time: performance.now(), id: e.pointerId };
    extra[drag.i] = 0;
    try { canvas.setPointerCapture(e.pointerId); } catch { /* the pointer is already gone */ }
  });
  canvas.addEventListener('pointermove', e => {
    if (!drag || e.pointerId !== drag.id) return;
    setPtr(e);
    drag.moved += Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y); drag.x = e.clientX; drag.y = e.clientY;
    if (drag.moved > 6 && !canvas.classList.contains('drag')) { canvas.classList.add('drag'); document.body.classList.add('dragging'); }
    const a = angleAt(); if (a === null) return;
    let d = a - drag.a; d = Math.atan2(Math.sin(d), Math.cos(d));
    const now = performance.now(), ms = Math.max(now - drag.time, 1);
    rings[drag.i].rotation.y -= d;
    drag.v = lerp(drag.v, -d / ms * 1000, 0.5); drag.a = a; drag.time = now;
  });
  const endDrag = (e: PointerEvent) => {
    if (!drag || e.pointerId !== drag.id) return;
    if (performance.now() - drag.time < 120) extra[drag.i] = clamp(drag.v, -4, 4);   // let go while moving: it keeps spinning and eases out
    skipClick = drag.moved > 6; drag = null;
    canvas.classList.remove('drag'); document.body.classList.remove('dragging');
  };
  canvas.addEventListener('pointerup', endDrag); canvas.addEventListener('pointercancel', endDrag);
  canvas.addEventListener('click', e => {
    if (skipClick) { skipClick = false; return; }
    if (fly.panel) return;
    setPtr(e); const m = pickMesh(); if (m) flyTo(m, wTex * PER_WORLD + m.userData.index);
  });

  let baseTan = TAN;   // tan(fov/2) before the dolly zoom widens it
  function resize() {
    const w = innerWidth, h = innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    baseTan = TAN * Math.max(1, 1.02 / camera.aspect);   // keep the whole ring in frame on narrow screens
    camera.fov = 2 * Math.atan(baseTan) * 180 / Math.PI;
    fx.resize(w, h, renderer.getPixelRatio());
    camera.updateProjectionMatrix();
    dust.material.uniforms.uPx.value = h / 900 * renderer.getPixelRatio();
    readScroll();
  }
  addEventListener('resize', resize); resize();

  /* ───────────── loop ───────────── */
  const clock = new THREE.Clock();
  const look = new THREE.Vector3(), UP0 = new THREE.Vector3(0, 0, -1), UP1 = new THREE.Vector3(0, 1, 0);
  let spin = 2.2, lastP = 0;
  let shockAt = -1, shockArmed = true;   // clock time the pulse started
  let covered = 0;                       // seconds a case or the grid has fully covered the scene
  requestAnimationFrame(() => document.body.classList.add('ready'));
  const rippleU = ripple.material.uniforms;

  let accent = -1;
  const hexMix = (a: string, b: string, t: number) => '#' + [1, 3, 5].map(k => Math.round(lerp(parseInt(a.substr(k, 2), 16), parseInt(b.substr(k, 2), 16), t)).toString(16).padStart(2, '0')).join('');

  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 0.05), t = clock.elapsedTime;
    p = lerp(p, target, 1 - Math.exp(-dt * 4.5));
    mx = lerp(mx, tmx, 1 - Math.exp(-dt * 3)); my = lerp(my, tmy, 1 - Math.exp(-dt * 3));
    const vel = Math.abs(p - lastP) / Math.max(dt, 1e-4); lastP = p;

    // the three stretches of the scroll
    const q = clamp(p / PHASE.blueEnd, 0, 1);                                    // automotive world
    const f = clamp((p - PHASE.blueEnd) / (PHASE.flipEnd - PHASE.blueEnd), 0, 1);  // the turn
    const r = clamp((p - PHASE.flipEnd) / (1 - PHASE.flipEnd), 0, 1);           // industrial world
    if (p > PHASE.blueEnd * 0.6) { loadWorld(1); designer.load(1); }   // the red screens and the industrial outfit
    const w = f >= 0.5 ? 1 : 0;
    if (w !== wTex) { wTex = w; spin = 2.2; setWorld(w); worldTags.forEach((el, k) => el.classList.toggle('on', k === w)); }
    const mix = sstep(0.42, 0.58, f);

    // the walkthrough's progress; the case opens on the way in, so its fade lands as the camera arrives
    if (fly.dir) {
      fly.k = clamp(fly.k + fly.dir * dt / fly.dur, 0, 1);
      if (fly.dir > 0 && !fly.opened && fly.k >= FX.fly.openAt) { fly.opened = true; openCase(fly.index, true); }
      if (fly.dir > 0 && fly.k >= 1) fly.dir = 0;
      if (fly.dir < 0 && fly.k <= 0) { fly.dir = 0; fly.panel = null; if (!anyOpen()) document.body.classList.remove('locked'); }
    }
    const fk = easeIO(fly.k), par = 1 - fk;
    // the shockwave fires once as the blue world ends, and re-arms when you scroll back up
    if (shockArmed && q >= FX.shock.at && f <= 0) { shockArmed = false; shockAt = t; }
    if (q < FX.shock.rearm) shockArmed = true;
    const ts = shockAt >= 0 ? t - shockAt : -1;
    fx.setShock(ts);

    const heroA = 1 - sstep(0.012, 0.11, q);
    const hero2A = sstep(0.78, 1, f) * (1 - sstep(0.012, 0.11, r));
    let reveal: number, e: number;
    if (f <= 0) { reveal = sstep(0.04, 0.36, q); e = sstep(0.16, 1.0, q); }        // descend into the blue world
    else if (f < 0.5) { reveal = 1 - sstep(0.25, 0.5, f); e = 1; }               // the horizon tilts, the world goes dark
    else if (r <= 0) { reveal = 0; e = 1 - sstep(0.5, 1, f); }                    // rise above the red world
    else { reveal = sstep(0.04, 0.36, r); e = sstep(0.16, 1.0, r); }             // descend into it

    hero.style.opacity = String(heroA); hero.style.visibility = heroA < 0.01 ? 'hidden' : 'visible';
    hero.style.transform = `scale(${1 + (1 - heroA) * 0.06})`;
    hero2.style.opacity = String(hero2A); hero2.style.visibility = hero2A < 0.01 ? 'hidden' : 'visible';
    hero2.style.transform = `scale(${1 + (1 - hero2A) * 0.06 * (r > 0 ? 1 : 0)})`;
    hint.style.opacity = String(heroA);
    hintFlip.style.opacity = String(sstep(0.9, 0.99, q) * (1 - sstep(0, 0.08, f)));
    hint2.style.opacity = String(sstep(0.9, 0.99, r));
    document.documentElement.style.setProperty('--vig', reveal.toFixed(3));
    if (Math.abs(mix - accent) > 0.01) {
      accent = mix;
      document.documentElement.style.setProperty('--blue', hexMix(PALETTE.css[0][0], PALETTE.css[1][0], mix));
      document.documentElement.style.setProperty('--blue-hover', hexMix(PALETTE.css[0][1], PALETTE.css[1][1], mix));
    }

    // camera: straight above the crown of his head, then down inside the rings
    const down = 1 - Math.pow(1 - e, 2), out = e * e;
    const lift = f > 0 ? Math.sin(Math.PI * Math.min(f, 1)) : 0;    // rises during the turn (staying inside the rings) to show the horizon
    const pmx = mx * par, pmy = my * par;
    camera.position.set(
      pmx * lerp(0.9, 0.4, e),
      lerp(CAM_TOP, CFG.camEnd.y, down) + pmy * 0.22 * e + lift * 4.5,
      CFG.camEnd.z * out - pmy * 0.6 * (1 - e));
    look.set(pmx * 0.05, lerp(2.0, CFG.camEnd.lookY, out) + lift * 3.5, 0);
    camera.up.copy(UP0).lerp(UP1, sstep(0.0, 0.6, e)).normalize();

    // dolly zoom through the turn: the view widens while the camera closes in, so what it looks at keeps its size
    // and the world around it stretches away
    const dz = still || f <= 0 || f >= 1 ? 0 : f < 0.5 ? sstep(FX.dolly.in[0], FX.dolly.in[1], f) : 1 - sstep(FX.dolly.out[0], FX.dolly.out[1], f);
    const zoom = 1 + (FX.dolly.max - 1) * dz;
    camera.position.sub(look).divideScalar(zoom).add(look);
    const fov = 2 * Math.atan(baseTan * zoom) * 180 / Math.PI;
    if (Math.abs(fov - camera.fov) > 1e-3) { camera.fov = fov; camera.updateProjectionMatrix(); }

    // walkthrough: swing round the inside of the rings (never through the designer) to face the screen, then close in
    if (fk > 0 && fly.panel) {
      panelCentre(fly.panel, P);
      T.set(-P.x, 0, -P.z).normalize().multiplyScalar(FX.fly.dist).add(P);   // in front of the screen, on its axis
      const r0 = Math.hypot(camera.position.x, camera.position.z), r1 = Math.hypot(T.x, T.z);
      const a1 = Math.atan2(T.x, T.z);
      const da = wrap(a1 - Math.atan2(camera.position.x, camera.position.z)) * sstep(0.3, 2.0, r0);   // from straight above there is no angle to swing
      const a = a1 - da * (1 - fk), r = lerp(r0, r1, fk);
      camera.position.set(Math.sin(a) * r, lerp(camera.position.y, T.y, fk), Math.cos(a) * r);
      look.lerp(P, fk);
      camera.up.lerp(UP1, fk).normalize();
    }
    camera.lookAt(look);
    // the roll: +90° into the dark, then −90° → 0 in the other world, with the same speed on both sides of the cut
    const roll = still || f <= 0 || f >= 1 ? 0 : f < 0.5 ? Math.PI / 2 * (f / 0.5) ** 2 : -Math.PI / 2 * (1 - (f - 0.5) / 0.5) ** 2;
    if (roll) camera.rotateZ(roll * par);
    // the tear runs along the horizon as you see it, so it turns against the roll
    fx.setRift(f > 0 && f < 1 ? sstep(FX.rift.open[0], FX.rift.open[1], f) : 0, 1 - sstep(FX.rift.fade[0], FX.rift.fade[1], f), -roll);
    // the pulse's kick: a short tremor while it leaves the stand
    if (!still && ts >= 0 && ts < 0.6) {
      const amp = 0.07 * Math.exp(-ts * 6);
      camera.position.x += Math.sin(t * 71) * amp; camera.position.y += Math.sin(t * 53 + 1.3) * amp;
    }
    camera.updateMatrixWorld();
    dome.position.copy(camera.position);

    // hover: find the canvas under the cursor
    const now = (ptrOn && !anyOpen() && !fly.panel && !(drag && drag.moved > 6)) ? pick() : -1;
    if (now !== hovered) {
      hovered = now;
      canvas.classList.toggle('hot', hovered >= 0); tip.classList.toggle('on', hovered >= 0);
      if (hovered >= 0) { const c = CASES[hovered]; tipImg.src = c.src; tipN.textContent = `${c.n} / ${PER_WORLD}`; tipB.textContent = c.title; tipT.textContent = c.tag; }
    }
    if (hovered >= 0) {
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      const x = px + 18 + tw > innerWidth - 12 ? px - 18 - tw : px + 18;
      tip.style.transform = `translate(${x}px, ${clamp(py + 18, 12, innerHeight - th - 12)}px)`;
    }
    slow = lerp(slow, hovered >= 0 ? 0.08 : 1, 1 - Math.exp(-dt * 5));

    // canvases surface from the dark, then turn slowly; neighbouring rings turn opposite ways
    spin = lerp(spin, 0, 1 - Math.exp(-dt * 1.3));
    rings.forEach((ring, i) => {
      if (fly.panel && fly.panel.parent === ring) { extra[i] = 0; return; }   // hold still the ring the camera is flying at
      if (!(drag && drag.i === i)) ring.rotation.y += (CFG.speeds[i] * (1 + spin * 9 + vel * 65) * slow + extra[i]) * dt;
      extra[i] *= Math.exp(-dt * 1.6);
    });
    const hk = 1 - Math.exp(-dt * 9);
    for (const m of panels) {
      const u = panelUniforms(m), d = m.userData;
      const k = clamp((t - d.delay) / 1.5, 0, 1);
      // through the turn: the blue screens sink before the cut, the red ones surface after it, ring by ring
      const ring = Math.floor(d.index / CFG.perRing), a0 = 0.5 + ring * 0.05 + d.jitter * 0.1;
      const turn = f < 0.5 ? 1 - sstep(0.2 + d.jitter * 0.08, 0.45, f) : sstep(a0, a0 + 0.18, f);
      const ez = (1 - Math.pow(1 - k, 3)) * turn;
      // the shockwave reaches the rings, bottom ring first, and lifts each one as it passes
      const sx = ts >= 0 ? (ts - CFG.R / FX.shock.speed - (CFG.rings - 1 - ring) * 0.07) / 0.16 : 9;
      const bump = Math.exp(-sx * sx);
      u.uOpacity.value = ez; m.position.y = -(1 - ez) * 3.2 + (still ? 0 : bump * FX.shock.bump);
      u.uFlash.value = bump;
      u.map.value = d.tex[wTex] ?? grey;
      const id = wTex * PER_WORLD + d.index;
      u.uHover.value = lerp(u.uHover.value, id === hovered ? 1 : 0, hk);
      u.uDim.value = lerp(u.uDim.value, hovered >= 0 && id !== hovered ? 1 : 0, hk);
    }

    // world
    U.uTime.value = t; U.uReveal.value = reveal;
    blend(U.uGlow.value, 'glow', mix); blend(U.uCore.value, 'core', mix); blend(U.uAmb.value, 'amb', mix); blend(U.uTint.value, 'tint', mix);
    FOG.copy(FOGS[0]).lerp(FOGS[1], mix);
    const fogOut = FOG.clone().convertLinearToSRGB(); U.uFog.value.set(fogOut.r, fogOut.g, fogOut.b);
    const rip = Math.max((1 - sstep(0.03, 0.3, q)) * sstep(1.2, 3.6, t), sstep(0.52, 0.8, f) * (1 - sstep(0.03, 0.3, r)));
    rippleU.uAmt.value = rip; ripple.visible = rip > 0.002;
    bg.copy(BG0).lerp(FOG, reveal);
    bgOut.copy(bg).convertLinearToSRGB(); U.uBg.value.set(bgOut.r, bgOut.g, bgOut.b);
    renderer.setClearColor(bg, 1);
    fog.color.copy(FOG).multiplyScalar(reveal);
    designer.update(reveal, mix);
    updateIdle(t, dt);

    // behind an open case or the grid the scene is blurred out: stop drawing it once the overlay has faded in
    covered = anyOpen() && !fly.dir ? covered + dt : 0;
    if (covered < 0.6) renderer.render(scene, camera);
  });
}
