// The case image arrives as a matrix of dots, like a telemetry display warming up: each dot takes the colour of the
// pixel under it and a size from its brightness, the dots switch on in a sweep from left to right, and then the picture
// itself fades in over them. A plain 2D canvas, drawn only for the second and a half while a case opens.
const SWEEP = 0.85, GROW = 0.3, HOLD = 0.12;   // seconds: the sweep across, one dot's growth, the pause before the photo

export function buildDotMatrix(shot: HTMLElement) {
  const cv = document.createElement('canvas');
  cv.className = 'dots'; cv.setAttribute('aria-hidden', 'true');
  shot.appendChild(cv);
  const ctx = cv.getContext('2d');
  const tiny = document.createElement('canvas');                       // the image at one pixel per dot
  const tctx = tiny.getContext('2d', { willReadFrequently: true });
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let raf = 0, run = 0;

  const sharp = () => shot.classList.add('sharp');

  async function play(url: string) {
    const id = ++run;
    cancelAnimationFrame(raf);
    shot.classList.remove('sharp');
    ctx?.clearRect(0, 0, cv.width, cv.height);
    if (still || !ctx || !tctx) { sharp(); return; }

    const im = new Image(); im.src = url;
    try { await im.decode(); } catch { sharp(); return; }
    if (id !== run) return;                                              // another case opened meanwhile
    const w = shot.clientWidth, h = shot.clientHeight;
    if (!w || !h) { sharp(); return; }

    const dpr = Math.min(devicePixelRatio, 1.5);
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cell = Math.max(8, w / 90);                                    // ≤ 90 columns: about 5 000 dots on a wide screen
    const cols = Math.ceil(w / cell), rows = Math.ceil(h / cell), n = cols * rows;
    tiny.width = cols; tiny.height = rows;
    tctx.drawImage(im, 0, 0, cols, rows);                               // the shot and the screens share the 16:10 frame
    const px = tctx.getImageData(0, 0, cols, rows).data;

    // per dot: centre, full radius (brighter → larger, like a halftone), and when it switches on
    const cx = new Float32Array(n), cy = new Float32Array(n), rad = new Float32Array(n), t0 = new Float32Array(n);
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const k = j * cols + i, o = k * 4;
      const lum = (0.2126 * px[o] + 0.7152 * px[o + 1] + 0.0722 * px[o + 2]) / 255;
      cx[k] = (i + 0.5) * cell; cy[k] = (j + 0.5) * cell;
      rad[k] = cell * 0.40 * (0.35 + 0.65 * lum);                      // a gap stays between dots, even on white
      t0[k] = (i / cols) * SWEEP * 0.75 + (j / rows) * SWEEP * 0.1 + Math.random() * SWEEP * 0.15;
    }

    const start = performance.now();
    const frame = () => {
      if (id !== run) return;
      const t = (performance.now() - start) / 1000;
      ctx.globalCompositeOperation = 'source-over';
      ctx.clearRect(0, 0, w, h);
      // every dot in one path, filled once; then the tiny image, scaled up without smoothing, colours them
      ctx.beginPath();
      for (let k = 0; k < n; k++) {
        const g = (t - t0[k]) / GROW;
        if (g <= 0) continue;
        const e = g >= 1 ? 1 : 1 - (1 - g) ** 3;
        const r = rad[k] * e;
        ctx.moveTo(cx[k] + r, cy[k]); ctx.arc(cx[k], cy[k], r, 0, Math.PI * 2);
      }
      ctx.fillStyle = '#fff'; ctx.fill();
      ctx.globalCompositeOperation = 'source-in';
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(tiny, 0, 0, cols * cell, rows * cell);
      ctx.globalCompositeOperation = 'source-over';
      if (t < SWEEP + GROW) raf = requestAnimationFrame(frame);
      else setTimeout(() => { if (id === run) sharp(); }, HOLD * 1000);   // every dot is on: hand over to the photo
    };
    raf = requestAnimationFrame(frame);
  }

  return { play };
}
