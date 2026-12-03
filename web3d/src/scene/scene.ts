import * as THREE from 'three';
import { CASES } from '../content/works';
import { CAM_TOP, CFG, TAN } from './config';
import { buildDesigner, updateIdle } from './designer';
import { buildOverlays } from './overlays';
import { buildWorld, panelUniforms, type Panel, type Shared } from './world';

// The whole scene: renderer, world, designer, overlays, scroll / pointer / drag input and the frame loop.
// Scroll drives one value p (0 → 1 over the 560vh track): the hero fades, the world is revealed, and the camera
// descends from straight above the designer's head to his side, inside the rings.
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
const sstep = (a: number, b: number, v: number) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

export function startScene() {
  /* ───────────── renderer ───────────── */
  const canvas = $<HTMLCanvasElement>('gl');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 800);

  const BG0 = new THREE.Color(0x191919), FOG = new THREE.Color(0x05080f), bg = new THREE.Color(), bgOut = new THREE.Color();
  const U: Shared = {   // custom shaders work in display space
    uTime: { value: 0 }, uReveal: { value: 0 },
    uGlow: { value: new THREE.Vector3(0.18, 0.30, 0.91) },   // #2e4de8, the brand blue
    uFog: { value: new THREE.Vector3(...FOG.clone().convertLinearToSRGB().toArray()) },
    uBg: { value: new THREE.Vector3() },
    uLightDir: { value: new THREE.Vector3(0, 0.10, -1).normalize() },
  };
  const fog = new THREE.FogExp2(0x000000, 0.011);
  scene.fog = fog;

  const texLoader = new THREE.TextureLoader();
  const { rings, panels, dome, ripple, dust, maxAniso } = buildWorld(scene, renderer, U, texLoader);
  const designer = buildDesigner(scene, texLoader, maxAniso);
  const { anyOpen, openCase } = buildOverlays();

  /* ───────────── scroll + pointer + hover ───────────── */
  const hero = $('hero'), hint = $('hint'), hint2 = $('hint2'), tip = $('tip');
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
  const pick = () => { const m = pickMesh(); return m ? m.userData.index : -1; };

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
    setPtr(e); const hit = pick(); if (hit >= 0) openCase(hit);
  });

  function resize() {
    const w = innerWidth, h = innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = 2 * Math.atan(TAN * Math.max(1, 1.02 / camera.aspect)) * 180 / Math.PI;   // keep the whole ring in frame on narrow screens
    camera.updateProjectionMatrix();
    dust.material.uniforms.uPx.value = h / 900 * renderer.getPixelRatio();
    readScroll();
  }
  addEventListener('resize', resize); resize();

  /* ───────────── loop ───────────── */
  const clock = new THREE.Clock();
  const look = new THREE.Vector3(), UP0 = new THREE.Vector3(0, 0, -1), UP1 = new THREE.Vector3(0, 1, 0);
  let spin = 2.2, lastP = 0;
  requestAnimationFrame(() => document.body.classList.add('ready'));
  const rippleU = ripple.material.uniforms;

  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 0.05), t = clock.elapsedTime;
    p = lerp(p, target, 1 - Math.exp(-dt * 4.5));
    mx = lerp(mx, tmx, 1 - Math.exp(-dt * 3)); my = lerp(my, tmy, 1 - Math.exp(-dt * 3));
    const vel = Math.abs(p - lastP) / Math.max(dt, 1e-4); lastP = p;

    const heroA = 1 - sstep(0.012, 0.11, p);
    const reveal = sstep(0.04, 0.36, p);
    const e = sstep(0.16, 1.0, p);                 // the descent from above his head to his side

    hero.style.opacity = String(heroA); hero.style.visibility = heroA < 0.01 ? 'hidden' : 'visible';
    hero.style.transform = `scale(${1 + (1 - heroA) * 0.06})`;
    hint.style.opacity = String(heroA); hint2.style.opacity = String(sstep(0.9, 0.99, p));
    document.documentElement.style.setProperty('--vig', reveal.toFixed(3));

    // camera: straight above the crown of his head, then down inside the rings
    const down = 1 - Math.pow(1 - e, 2), out = e * e;
    camera.position.set(
      mx * lerp(0.9, 0.4, e),
      lerp(CAM_TOP, CFG.camEnd.y, down) + my * 0.22 * e,
      CFG.camEnd.z * out - my * 0.6 * (1 - e));
    look.set(mx * 0.05, lerp(2.0, CFG.camEnd.lookY, out), 0);
    camera.up.copy(UP0).lerp(UP1, sstep(0.0, 0.6, e)).normalize();
    camera.lookAt(look);
    camera.updateMatrixWorld();
    dome.position.copy(camera.position);

    // hover: find the canvas under the cursor
    const now = (ptrOn && !anyOpen() && !(drag && drag.moved > 6)) ? pick() : -1;
    if (now !== hovered) {
      hovered = now;
      canvas.classList.toggle('hot', hovered >= 0); tip.classList.toggle('on', hovered >= 0);
      if (hovered >= 0) { const c = CASES[hovered]; tipImg.src = c.src; tipN.textContent = `${c.n} / ${CASES.length}`; tipB.textContent = c.title; tipT.textContent = c.tag; }
    }
    if (hovered >= 0) {
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      const x = px + 18 + tw > innerWidth - 12 ? px - 18 - tw : px + 18;
      tip.style.transform = `translate(${x}px, ${clamp(py + 18, 12, innerHeight - th - 12)}px)`;
    }
    slow = lerp(slow, hovered >= 0 ? 0.08 : 1, 1 - Math.exp(-dt * 5));

    // canvases surface from the dark, then turn slowly; two rings each way
    spin = lerp(spin, 0, 1 - Math.exp(-dt * 1.3));
    rings.forEach((ring, i) => {
      if (!(drag && drag.i === i)) ring.rotation.y += (CFG.speeds[i] * (1 + spin * 9 + vel * 26) * slow + extra[i]) * dt;
      extra[i] *= Math.exp(-dt * 1.6);
    });
    const hk = 1 - Math.exp(-dt * 9);
    for (const m of panels) {
      const u = panelUniforms(m);
      const k = clamp((t - m.userData.delay) / 1.5, 0, 1), ez = 1 - Math.pow(1 - k, 3);
      u.uOpacity.value = ez; m.position.y = -(1 - ez) * 3.2;
      u.uHover.value = lerp(u.uHover.value, m.userData.index === hovered ? 1 : 0, hk);
      u.uDim.value = lerp(u.uDim.value, hovered >= 0 && m.userData.index !== hovered ? 1 : 0, hk);
    }

    // world
    U.uTime.value = t; U.uReveal.value = reveal;
    const rip = (1 - sstep(0.03, 0.3, p)) * sstep(1.2, 3.6, t);
    rippleU.uAmt.value = rip; ripple.visible = rip > 0.002;
    bg.copy(BG0).lerp(FOG, reveal);
    bgOut.copy(bg).convertLinearToSRGB(); U.uBg.value.set(bgOut.r, bgOut.g, bgOut.b);
    renderer.setClearColor(bg, 1);
    fog.color.copy(FOG).multiplyScalar(reveal);
    designer.update(reveal);
    updateIdle(t, dt);

    renderer.render(scene, camera);
  });
}
