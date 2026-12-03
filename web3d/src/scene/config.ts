// The scene's numbers. Distances are in metres (the designer is 3.96 m tall), angles in radians.
export const CFG = {
  rings: 4, perRing: 9,                 // 4 × 9 = 36 canvases, stacked around the designer
  R: 12, arcGap: 0.07, ringGap: 0.9, baseY: 0.25, aspect: 1.6,
  speeds: [0.030, -0.024, 0.034, -0.027],   // rad/s, two rings each way
  camEnd: { y: 1.7, z: 10.4, lookY: 3.1 },
  model: 'assets/designer.json',        // glTF json + base64 buffer (packed to GLB in memory) + the baked idle
  texture: 'assets/designer.jpg',
  modelHeight: 3.96,                    // 220% of the first pass
  faceCamera: true,                     // he faces the viewer; false turns him to the works
};

export const ARC = 2 * Math.PI / CFG.perRing - CFG.arcGap;          // the angle one canvas covers
export const PANEL_H = ARC * CFG.R / CFG.aspect;
export const STACK_TOP = CFG.baseY + CFG.rings * PANEL_H + (CFG.rings - 1) * CFG.ringGap;
export const TAN = 0.4663;                                  // tan(fov/2) at 50°
export const CAM_TOP = STACK_TOP + CFG.R / (0.92 * TAN);    // top ring fills 92% of the frame height
