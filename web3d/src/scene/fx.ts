import * as THREE from 'three';
import { FX, PALETTE } from './config';
import { RIFT_FS, RIFT_VS } from './shaders';
import type { Shared } from './world';

// What the frame loop drives for two of the effects: the shockwave, drawn by the stone shader itself (so it follows the
// relief and hides behind the designer), and the tear across the screen at the turn, a mesh hidden while idle.
export function buildFx(scene: THREE.Scene, U: Shared) {
  const v3 = (a: number[]) => new THREE.Vector3(a[0], a[1], a[2]);
  const riftMat = new THREE.ShaderMaterial({
    vertexShader: RIFT_VS, fragmentShader: RIFT_FS, transparent: true, depthTest: false, depthWrite: false,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    uniforms: {
      uRes: { value: new THREE.Vector2(1, 1) }, uOpen: { value: 0 }, uFade: { value: 1 }, uAngle: { value: 0 },
      uTime: U.uTime, uA: { value: v3(PALETTE.glow[0]) }, uB: { value: v3(PALETTE.glow[1]) }, uBg: U.uBg,
    },
  });
  const rift = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), riftMat);
  rift.renderOrder = 1000; rift.frustumCulled = false; rift.visible = false;
  scene.add(rift);

  const riftU = riftMat.uniforms;
  return {
    /** seconds since the pulse started, or a negative number for none */
    setShock(ts: number) {
      U.uShock.value = ts >= 0 && ts < FX.shock.life ? ts : -1;
    },
    /** open: 0 closed → 1 covers the screen; fade: 1 → 0 lets go; angle: the horizon's angle on screen */
    setRift(open: number, fade: number, angle: number) {
      const on = open > 0.001 && fade > 0.001;
      rift.visible = on; if (!on) return;
      riftU.uOpen.value = open; riftU.uFade.value = fade; riftU.uAngle.value = angle;
    },
    resize(w: number, h: number, dpr: number) { riftU.uRes.value.set(w * dpr, h * dpr); },
  };
}
