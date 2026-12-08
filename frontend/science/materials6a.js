// Phase 6a — materials and physical vision, shared by three pages:
// #080 UHCS micrographs (root "mc"), #076 NEU surface defects (root "sd"), #105 radiographic POD (root "xr").
import { $, table, chart, bars, fmt, pct, getJSON, INK, SLATE, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/materials-6a.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.textContent = v; };
const int = v => fmt(v, 0);
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const toggle = (root, attr, fn) => document.querySelectorAll(`#${root} [data-${attr}]`).forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll(`#${root} [data-${attr}]`).forEach(o => o.setAttribute('aria-pressed', String(o === b)));
  fn(b.dataset[attr]);
}));

// ---------------------------------------------------------------- #080
const MC = { martensite: 'Martensita', network: 'Rede de carbonetos', pearlite: 'Perlita', 'pearlite+spheroidite': 'Perlita + esferoidita',
  'pearlite+widmanstatten': 'Perlita + Widmanstätten', spheroidite: 'Esferoidita', 'spheroidite+widmanstatten': 'Esferoidita + Widmanstätten' };

export async function initMicro() {
  const d = (await data()).p080, C = d.classification, K = d.coarsening;
  set('mc', 'leak', `${pct(C.image.accuracy, 0)} → ${pct(C.sample.accuracy, 0)}`);
  set('mc', 'bal', `${pct(C.image.balanced, 0)} → ${pct(C.sample.balanced, 0)}`);
  const recallOf = (cm, i) => cm[i][i] / Math.max(1, cm[i].reduce((a, b) => a + b, 0));
  set('mc', 'net', pct(recallOf(C.sample.confusion, C.labels.indexOf('network')), 0));
  set('mc', 'mart', pct(recallOf(C.sample.confusion, C.labels.indexOf('martensite')), 0));
  $('mc-kpi-note').textContent = `${int(d.images)} micrografias de MEV de ${d.samples} amostras de aço de ultra-alto carbono (UHCSDB). A classificação usa as ${int(C.n)} com amostra identificada; as ${d.no_sample} sem identificação ficam fora, porque não dá para garantir que não repetem uma amostra do outro lado da divisão.`;

  const L = C.labels;
  const recall = cm => cm.map((row, i) => row[i] / Math.max(1, row.reduce((a, b) => a + b, 0)));
  const ri = recall(C.image.confusion), rs = recall(C.sample.confusion);
  table('mc-class', ['Microconstituinte', 'Amostras', 'Acerto, divisão por imagem', 'Acerto, divisão por amostra'],
    L.map((l, i) => [MC[l] || l, int(C.samples_per_class[l]), pct(ri[i], 0), pct(rs[i], 0)]));

  table('mc-calib', ['Limiar k (desvios acima da média)', 'Expoente a 800 °C, com preenchimento / sem', 'Expoente a 970 °C, com / sem'],
    [...new Set(K.sensitivity.map(r => r.k))].map(k => {
      const w = K.sensitivity.find(r => r.k === k && r.fill), o = K.sensitivity.find(r => r.k === k && !r.fill);
      return [fmt(k, 2) + (k === K.k ? ' (usado)' : ''), `${fmt(w.s800, 2)} / ${fmt(o.s800, 2)}`, `${fmt(w.s970, 2)} / ${fmt(o.s970, 2)}`];
    }));
  const maxS = Math.max(...K.sensitivity.flatMap(r => [r.s800, r.s970]));
  const minS = Math.min(...K.sensitivity.flatMap(r => [r.s800, r.s970]));
  $('mc-calib-note').textContent = `Nas ${K.sensitivity.length} variantes de segmentação, o expoente vai de ${fmt(minS, 2)} a ${fmt(maxS, 2)}.`;
  const byT = T => K.conditions.filter(c => c.T === T);
  const series = [[800, BLUE], [900, GREEN], [970, RED]].map(([T, col]) => ({ x: byT(T).map(c => Math.log10(c.hours)), y: byT(T).map(c => c.r_um), color: col, width: 1.6, dots: true, r: 4, label: `${T} °C` }));
  const ref = byT(970).find(c => c.hours === 1.5);
  const lsw = [-1.2, 1.8].map(lx => ref.r_um * (10 ** lx / 1.5) ** (1 / 3));
  chart($('mc-coarse'), [...series, { x: [-1.2, 1.8], y: lsw, color: GREY, dash: '5 4', width: 1.2, label: 'inclinação 1/3 (LSW)' }],
    { height: 300, xLabel: 'tempo de recozimento (h, escala log)', yLabel: 'raio ponderado por área (µm)', xFmt: v => fmt(10 ** v, v < 0 ? 1 : 0), yFmt: v => fmt(v, 2), yDomain: [0, 1.4] });
  table('mc-cond', ['Temperatura', 'Tempo (h)', 'Raio (µm)', 'Imagens', 'Amostras', 'Fração de área', 'Resfriamento'],
    K.conditions.map(c => [`${c.T} °C`, fmt(c.hours, c.hours < 1 ? 2 : 1), fmt(c.r_um, 2), int(c.images), int(c.samples), pct(c.area_fraction, 0), c.cooling.join(', ')]));
  done('mc');
}

// ---------------------------------------------------------------- #076
const SD = { Crazing: 'Craquelado', Inclusion: 'Inclusão', Patches: 'Manchas', Pitted: 'Superfície com pites', Rolled: 'Carepa laminada', Scratches: 'Riscos' };

export async function initSurface() {
  const d = (await data()).p076, R = d.results;
  set('sd', 'phys', `${pct(R.physical.random, 1)} / ${pct(R.physical.block, 1)}`);
  set('sd', 'both', `${pct(R.both.random, 1)} / ${pct(R.both.block, 1)}`);
  set('sd', 'hist', `${pct(R.histogram.random, 0)} / ${pct(R.histogram.block, 0)}`);
  set('sd', 'top', d.feature_names[d.importance.indexOf(Math.max(...d.importance))]);
  table('sd-results', ['Descritores', 'Números por imagem', 'Divisão aleatória (5 dobras)', 'Divisão por bloco (241–300 de cada classe)'],
    [['Físicos (Hessiana, Frangi, poros, direção)', 'physical'], ['Textura (LBP em três raios)', 'texture'], ['Os dois juntos', 'both'], ['Atalho: histograma de cinza bruto', 'histogram']]
      .map(([n, k]) => [n, int(R[k].features), pct(R[k].random, 1), pct(R[k].block, 1)]));
  const cm = R.physical.confusion_block;
  table('sd-confusion', ['Real \\ previsto', ...d.classes.map(c => SD[c])], cm.map((row, i) => [SD[d.classes[i]], ...row.map(int)]));
  const order = d.importance.map((v, i) => i).sort((a, b) => d.importance[b] - d.importance[a]);
  bars($('sd-imp'), [{ label: 'Queda de acerto ao embaralhar cada descritor (divisão por bloco)', bars: order.map(i => ({ name: d.feature_names[i], v: d.importance[i], color: BLUE })) }]);
  const pick = [0, 4, 7, 8];
  table('sd-profile', ['Defeito', ...pick.map(i => d.feature_names[i])],
    d.classes.map(c => [SD[c], ...pick.map(i => fmt(d.profile[c][i], 2))]));
  done('sd');
}

// ---------------------------------------------------------------- #105
const SC = { reference: 'Referência', dose_x4: 'Dose 4×', thick_40: 'Parede de 40 mm', blur_x2: 'Borrão 2×', scatter_1: 'Espalhamento = primário' };

export async function initXray() {
  const d = (await data()).p105, S = d.scenarios, P = d.physics;
  set('xr', 'a90', `${fmt(S.reference.a90, 2)} mm`);
  set('xr', 'a9095', `${fmt(S.reference.a90_95, 2)} mm`);
  set('xr', 'dose', fmt(d.dose.slope, 2));
  set('xr', 'blur', `${fmt(S.blur_x2.a90, 2)} mm`);
  $('xr-kpi-note').textContent = `Placa de alumínio de ${int(P.thickness_mm)} mm, feixe de ${P.energy_keV} keV (μ/ρ = ${fmt(P.mu_mass_cm2_g, 4)} cm²/g, NIST), pixel de ${fmt(P.px_mm, 1)} mm, ${int(P.i0)} fótons incidentes por pixel, espalhamento de ${pct(P.spr, 0)} do primário, borrão gaussiano de ${fmt(P.blur_px, 1)} pixel e uma chamada falsa a cada ${int(1 / P.false_call)} janelas sem defeito.`;
  const cols = { reference: INK, dose_x4: GREEN, thick_40: RED, blur_x2: AMBER, scatter_1: BLUE };
  chart($('xr-pod'), [
    ...Object.keys(S).map(k => ({ x: S[k].grid, y: S[k].curve, color: cols[k], width: k === 'reference' ? 2.4 : 1.4, label: SC[k] })),
    { x: S.reference.empirical.map(e => e[0]), y: S.reference.empirical.map(e => e[1]), color: INK, dots: true, r: 3.5, opacity: 0.8 },
  ], { height: 300, xLabel: 'diâmetro do poro (mm)', yLabel: 'probabilidade de detecção', xFmt: v => fmt(v, 1), yFmt: v => pct(v, 0), yDomain: [0, 1],
    hlines: [{ y: 0.9, color: SLATE, dash: '3 3' }] });
  table('xr-table', ['Cenário', 'a50 (mm)', 'a90 (mm)', 'a90/95 (mm)'],
    Object.keys(S).map(k => [SC[k], fmt(S[k].a50, 2), fmt(S[k].a90, 2), fmt(S[k].a90_95, 2)]));
  chart($('xr-dose'), [{ x: d.dose.i0.map(v => Math.log10(v)), y: d.dose.a90, color: BLUE, dots: true, r: 4, width: 1.6, label: 'a90 simulado' },
    { x: [Math.log10(d.dose.i0[0]), Math.log10(d.dose.i0.at(-1))], y: [d.dose.a90[2] * (d.dose.i0[0] / d.dose.i0[2]) ** -0.25, d.dose.a90[2] * (d.dose.i0.at(-1) / d.dose.i0[2]) ** -0.25], color: GREY, dash: '5 4', width: 1.2, label: 'dose^(−1/4), modelo de Rose' }],
    { height: 240, xLabel: 'fótons incidentes por pixel (escala log)', yLabel: 'a90 (mm)', xFmt: v => fmt(10 ** v, 0), yFmt: v => fmt(v, 2) });
  done('xr');
}
