// Phase 6d — #072 Hu moments on real hands (root "hu"), #075 photometric stereo simulation (root "rf").
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY } from './ui.js';

const URL = '/data/vision-6d.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const small = s => `<small>${s}</small>`;
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };

// ---------------------------------------------------------------- #072
const DN = { Hu: 'Momentos de Hu (7)', 'momentos normalizados': 'Momentos normalizados η (7)', pixels: 'Pixels 16 × 16 (256)' };
const PN = { like: 'polegar cima × baixo', peace: 'paz × paz invertida', stop: 'pare × pare invertido', two_up: 'dois dedos × invertido' };

export async function initHu() {
  const d = (await data()).p072, R = d.results, I = d.invariance;
  set('hu', 'hu', `${pct(R.Hu.acc, 0)} ${small(`[${pct(R.Hu.acc_ci[0], 0)}; ${pct(R.Hu.acc_ci[1], 0)}]`)}`);
  set('hu', 'px', pct(R.pixels.acc, 0));
  set('hu', 'like', `${pct(R.Hu.pairs.like.swap, 0)} / ${pct(R.pixels.pairs.like.swap, 0)}`);
  set('hu', 'rot', `${fmt(I.Hu['rotação 30°'], 3)} / ${fmt(I.pixels['rotação 30°'], 2)}`);
  $('hu-kpi-note').textContent = `${fmt(d.kept, 0)} silhuetas de ${fmt(d.users, 0)} usuários; ${fmt(d.photos - d.kept, 0)} das ${fmt(d.photos, 0)} fotos ficaram de fora porque o GrabCut não separou a mão (sobraram menos de 200 px). Área mediana de ${fmt(d.mask_area_median, 0)} px. O acaso daria 10 % em 10 gestos.`;
  const cases = d.invariance_cases;
  table('hu-inv', ['Transformação', ...Object.keys(DN).map(k => DN[k])], cases.map(c => [c, ...Object.keys(DN).map(k => fmt(I[k][c], 3))]));
  $('hu-inv-note').textContent = `Girada, a mesma silhueta muda o Hu em no máximo ${fmt(Math.max(I.Hu['rotação 30°'], I.Hu['rotação 90°'], I.Hu['rotação 180°']), 3)} da distância entre mãos diferentes (zero em múltiplos de 90°, que o grid de pixels reproduz exatamente; o resto é discretização da borda). Os momentos normalizados mudam ${fmt(I['momentos normalizados']['rotação 90°'], 2)} e os pixels ${fmt(I.pixels['rotação 90°'], 2)} a 90°: girar a mão a faz parecer outra mão. A 180°, os momentos normalizados mudam menos (${fmt(I['momentos normalizados']['rotação 180°'], 2)}), porque os de segunda ordem não mudam com meia volta; os de terceira trocam de sinal. A invariância à escala tem limite: reduzida a um quarto, a silhueta perde a forma dos dedos e o Hu muda ${fmt(I.Hu['rotação 45° + escala 0,25×'], 2)}.`;
  table('hu-table', ['Descritor', 'Acerto [IC 95 %]', ...Object.keys(PN).map(k => `Troca: ${PN[k]}`)],
    Object.keys(DN).map(k => [DN[k], `${pct(R[k].acc, 1)} <small>[${pct(R[k].acc_ci[0], 1)}; ${pct(R[k].acc_ci[1], 1)}]</small>`, ...Object.keys(PN).map(p => pct(R[k].pairs[p].swap, 0))]));
  const E = R['momentos normalizados'];
  $('hu-note').textContent = `Os três descritores ficam longe de uma interface utilizável (${pct(R.Hu.acc, 0)}, ${pct(E.acc, 0)} e ${pct(R.pixels.acc, 0)}), e o limite é a silhueta automática, não o classificador. A invariância cobra no par polegar para cima × para baixo: o Hu erra a orientação em ${pct(R.Hu.pairs.like.swap, 0)} das vezes, quase cara ou coroa, porque a mão de cabeça para baixo tem os mesmos sete números. Os momentos normalizados erram em ${pct(E.pairs.like.swap, 0)} e os pixels em ${pct(R.pixels.pairs.like.swap, 0)}: os momentos de terceira ordem trocam de sinal quando a forma gira 180°, e é essa informação que o Hu descarta. Nos outros pares, a diferença está na posição dos dedos, que a segmentação recorta mal, e todos os descritores sofrem (Hu de ${pct(Math.min(R.Hu.pairs.peace.swap, R.Hu.pairs.stop.swap, R.Hu.pairs.two_up.swap), 0)} a ${pct(Math.max(R.Hu.pairs.peace.swap, R.Hu.pairs.stop.swap, R.Hu.pairs.two_up.swap), 0)} de troca, pixels de ${pct(Math.min(R.pixels.pairs.peace.swap, R.pixels.pairs.stop.swap, R.pixels.pairs.two_up.swap), 0)} a ${pct(Math.max(R.pixels.pairs.peace.swap, R.pixels.pairs.stop.swap, R.pixels.pairs.two_up.swap), 0)}). Para um comando "subir/descer" numa HMI, um descritor invariante à rotação é a escolha errada; para reconhecer a mão em qualquer pose, é a certa.`;
  done('hu');
}

// ---------------------------------------------------------------- #075
const MODES = { 'uma luz': RED, 'luz difusa': GREY, 'estéreo fotométrico': BLUE };

export async function initRelief() {
  const d = (await data()).p075, A = d.accuracy['0.01'], B = d.accuracy['0.03'], i8 = d.contrasts.indexOf(0.8);
  set('rf', 'single', pct(A['uma luz'][i8], 0));
  set('rf', 'diffuse', pct(A['luz difusa'][i8], 0));
  set('rf', 'ps', pct(A['estéreo fotométrico'][i8], 0));
  set('rf', 'shallow', `${pct(d.depth['1.0']['uma luz'], 0)} / ${pct(d.depth['1.0']['estéreo fotométrico'], 0)}`);
  $('rf-kpi-note').textContent = `Simulação: ${d.chars} caracteres de ${d.size_px} px, manchas de contraste 0,8 e ruído de 1 % do brilho; quatro luzes a ${d.lights.elevation_deg}° de elevação. Verificação sem ruído: erro máximo do albedo ${d.check.albedo_max_err.toExponential(0)}, correlação da altura recuperada ${fmt(d.check.depth_corr, 4)}.`;
  chart($('rf-chart'), Object.keys(MODES).flatMap(m => [
    { x: d.contrasts, y: A[m], color: MODES[m], width: 2.2, label: m },
    { x: d.contrasts, y: B[m], color: MODES[m], width: 1.4, dash: '5 4' }]),
  { height: 300, xLabel: 'contraste das manchas de albedo (sujeira)', yLabel: 'caracteres lidos', xFmt: v => fmt(v, 1), yFmt: v => pct(v, 0), yDomain: [0, 1.02], hlines: [{ y: 1 / 36, color: AMBER }] });
  $('rf-note').textContent = `Com luz difusa, a leitura cai para ${pct(A['luz difusa'][1], 0)} com manchas leves (contraste 0,2): o relevo não faz sombra e sobra a cor. Com uma luz oblíqua, o relevo aparece, mas a sujeira forte o encobre (${pct(A['uma luz'][i8], 0)} com contraste 0,8). Com ruído de 1 %, o estéreo fotométrico lê todos os caracteres em todo contraste, porque o albedo sai da conta. Com ruído de 3 % ele cai para ${pct(B['estéreo fotométrico'][i8], 0)} na sujeira forte: nas manchas escuras, o sinal é pequeno e o ruído das normais cresce como σ/ρ. A linha laranja é o acaso (1 em 36).`;
  table('rf-table', ['Profundidade da gravação', 'Uma luz', 'Luz difusa', 'Estéreo fotométrico'],
    Object.keys(d.depth).map(k => [`${fmt(+k, 1)} px`, pct(d.depth[k]['uma luz'], 0), pct(d.depth[k]['luz difusa'], 0), pct(d.depth[k]['estéreo fotométrico'], 0)]));
  done('rf');
}
