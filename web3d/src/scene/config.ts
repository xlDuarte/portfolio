// The scene's numbers. Distances are in metres (the designer is 3.96 m tall), angles in radians.
export const CFG = {
  rings: 3, perRing: 8,                 // 3 × 8 = 24 canvases per world, stacked around the designer
  R: 12, arcGap: 0.07, ringGap: 0.9, baseY: 0.25, aspect: 1.6,
  speeds: [0.030, -0.026, 0.034],      // rad/s, alternating directions
  camEnd: { y: 1.7, z: 10.4, lookY: 3.1 },
  // Gabriel as a MetaPerson avatar, one outfit per world (blue: automotive, red: industrial); both share the rig and
  // the idle (Mixamo "Breathing Idle", retargeted: curves only, 30 fps, loops)
  models: ['assets/gabriel-auto.glb', 'assets/gabriel-ind.glb'],
  idle: 'assets/idle.json',
  modelHeight: 3.96,                    // 220% of the first pass
  faceCamera: true,                     // he faces the viewer; false turns him to the works
};

export const ARC = 2 * Math.PI / CFG.perRing - CFG.arcGap;          // the angle one canvas covers
export const PANEL_H = ARC * CFG.R / CFG.aspect;
export const STACK_TOP = CFG.baseY + CFG.rings * PANEL_H + (CFG.rings - 1) * CFG.ringGap;
export const TAN = 0.4663;                                  // tan(fov/2) at 50°
export const CAM_TOP = STACK_TOP + CFG.R / (0.92 * TAN);    // top ring fills 92% of the frame height

// Two worlds on one scroll: p 0 → BLUE_END is the automotive world (hero, reveal, descent), BLUE_END → FLIP_END turns
// the world over (the horizon rolls 180°, the screens sink and come back with the industrial projects, blue turns red),
// and FLIP_END → 1 replays the hero and the descent in red.
export const PHASE = { blueEnd: 0.40, flipEnd: 0.58 };

// The four effects. Scroll windows are fractions of the turn f (0 → 1); times are seconds.
export const FX = {
  // clicking a screen: the camera swings round inside the rings and flies at it; the case opens on the way in
  fly: { dist: 3.0, base: 0.8, perTurn: 0.5, openAt: 0.55 },
  // the turn: the field of view widens while the camera closes in on its target (a dolly zoom), then the reverse
  dolly: { max: 1.45, in: [0.10, 0.46], out: [0.54, 0.90] },
  // the horizon tears along its own line, red light behind it; the tear covers the screen at the cut, then lets go
  rift: { open: [0.30, 0.49], fade: [0.49, 0.60] },
  // the end of the blue world: one pulse runs out over the ground from under the designer and lifts the rings as it passes
  shock: { at: 0.985, rearm: 0.9, speed: 13, life: 3.4, bump: 0.35 },
};

// Each world's palette, in display space. Index 0 is the automotive world (blue), 1 the industrial one (red).
export const PALETTE = {
  glow: [[0.18, 0.30, 0.91], [0.91, 0.25, 0.18]],     // #2e4de8 / #e8402e: ripples, rim, glow in every shader
  fog: [0x05080f, 0x0f0706],                           // the night the world fades into
  core: [[0.74, 0.84, 1.0], [1.0, 0.84, 0.74]],        // the light source's core in the sky
  amb: [[0.14, 0.18, 0.32], [0.30, 0.17, 0.14]],       // the stone's ambient term
  tint: [[0.25, 0.30, 0.35], [0.35, 0.28, 0.24]],      // dust
  css: [['#2e4de8', '#5069f2'], ['#e8402e', '#f2624f']],   // the accent pill and its hover
};
