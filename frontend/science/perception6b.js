// Phase 6b — perception with real data, shared by four pages:
// #079 KITTI tracking (root "tk"), #077 monocular distance (root "md"), #103 calibration (root "cb"), #073 counting (root "ct").
import { $, table, chart, forest, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREY } from './ui.js';

const URL = '/data/perception-6b.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.textContent = v; };
const int = v => fmt(v, 0);
const ci = (a, d = 1, f = v => pct(v, d)) => `<small>[${f(a[0])}; ${f(a[1])}]</small>`;
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };

// ---------------------------------------------------------------- #079
const TR = { centroide: 'Centroide mais próximo (original)', iou: 'Sobreposição (IoU)', sort: 'SORT (Kalman + húngaro)' };
const TC = { centroide: RED, iou: AMBER, sort: BLUE };

export async function initTrack() {
  const d = (await data()).p079, V = d.val, S = V.sort, C = V.centroide;
  set('tk', 'mota', `${pct(S.mota, 1)}`);
  document.querySelector('#tk [data-k="mota"]').insertAdjacentHTML('beforeend', ` ${ci(S.mota_ci)}`);
  set('tk', 'idsw', `${int(C.idsw)} → ${int(S.idsw)}`);
  const g = d.diffs['sort-centroide'];
  set('tk', 'gain', `${sgn(100 * (S.mota - C.mota), 1)} p.p.`);
  document.querySelector('#tk [data-k="gain"]').insertAdjacentHTML('beforeend', ` <small>[${sgn(100 * g[0], 1)}; ${sgn(100 * g[1], 1)}]</small>`);
  set('tk', 'nis', fmt(S.nis.mean, 2));
  $('tk-kpi-note').textContent = `${int(d.frames_val)} quadros de validação (${d.val_seqs.length} sequências) com ${int(S.n_gt)} carros anotados; ${int(d.frames_train)} quadros de treino (${d.train_seqs.length} sequências) para escolher os parâmetros e estimar os ruídos do filtro.`;
  table('tk-table', ['Rastreador', 'MOTA [IC 95 %]', 'Trocas de identidade', 'Falsos positivos', 'Falsos negativos', 'Trilhas quase completas', 'Trilhas quase perdidas'],
    ['centroide', 'iou', 'sort'].map(k => [TR[k], `${pct(V[k].mota, 1)} ${ci(V[k].mota_ci)}`, int(V[k].idsw), int(V[k].fp), int(V[k].fn), pct(V[k].mt, 0), pct(V[k].ml, 0)]));
  const gi = d.diffs['sort-iou'];
  $('tk-note').textContent = `Escolhidos no treino: centroide com raio de ${int(C.params.max_dist)} px; IoU mínima de ${fmt(V.iou.params.min_iou, 1)}; SORT com IoU mínima de ${fmt(S.params.min_iou, 1)}, trilha mantida por até ${S.params.max_age} quadro(s) sem detecção e ruído ${S.params.noise}. O SORT troca identidades ${fmt(C.idsw / Math.max(S.idsw, 1), 1)} vezes menos que o centroide. O ganho de MOTA sobre o centroide tem intervalo [${sgn(100 * g[0], 1)}; ${sgn(100 * g[1], 1)}] p.p. e, sobre o IoU, [${sgn(100 * gi[0], 1)}; ${sgn(100 * gi[1], 1)}] p.p. Trilhas quase completas: carros seguidos em pelo menos 80 % dos quadros; quase perdidas: em no máximo 20 %.`;
  const keys = Object.keys(d.drops), ps = keys.map(Number);
  chart($('tk-drop'), ['centroide', 'iou', 'sort'].map(k => ({ x: ps, y: keys.map(q => d.drops[q][k].idsw), color: TC[k], width: 2, label: TR[k] })),
    { height: 280, xLabel: 'probabilidade de perder cada detecção', yLabel: 'trocas de identidade', xFmt: v => pct(v, 0), yFmt: v => int(v) });
  const last = d.drops[keys.at(-1)];
  $('tk-drop-note').textContent = `Com ${pct(ps.at(-1), 0)} das detecções perdidas, a MOTA fica em ${pct(last.centroide.mota, 1)} (centroide), ${pct(last.iou.mota, 1)} (IoU) e ${pct(last.sort.mota, 1)} (SORT). A previsão do filtro mantém a trilha durante a falha, e o carro volta com o mesmo número.`;
  const N = S.nis, lg = v => Math.log10(Math.max(v, 1e-3));
  chart($('tk-nis'), [{ x: N.q_chi2.map(lg), y: N.q_obs.map(lg), color: BLUE, dots: true, r: 3.5, opacity: 0.85, label: 'NIS observado' },
    { x: [lg(N.q_chi2[0]), lg(N.q_chi2.at(-1))], y: [lg(N.q_chi2[0]), lg(N.q_chi2.at(-1))], color: GREY, dash: '5 4', width: 1.2, label: 'filtro consistente' }],
  { height: 280, xLabel: 'quantil da qui-quadrado com 4 graus de liberdade', yLabel: 'quantil do NIS observado', xFmt: v => fmt(10 ** v, 10 ** v < 1 ? 1 : 0), yFmt: v => fmt(10 ** v, 10 ** v < 1 ? 1 : 0) });
  $('tk-nis-note').textContent = `${int(N.n)} atualizações: NIS médio ${fmt(N.mean, 2)} e mediano ${fmt(N.median, 2)}, contra 4 e 3,36 da qui-quadrado; ${pct(N.above95, 1)} acima do quantil de 95 %, contra 5 %. A maioria das atualizações tem inovação menor que a prevista e algumas têm inovação muito maior: os erros de caixa têm cauda pesada (caixas cortadas na borda da imagem, oclusões), e uma gaussiana não descreve os dois regimes. O filtro funciona para associar, mas a incerteza que ele declara não deve ser lida como intervalo de confiança da posição.`;
  done('tk');
}

// ---------------------------------------------------------------- #077
export async function initDistance() {
  const d = (await data()).p077, M = d.methods;
  set('md', 'size10', pct(M.tamanho.within10, 0));
  set('md', 'ground10', pct(M.solo.within10, 0));
  set('md', 'sizesd', `${pct(M.tamanho.sd_all, 1)} / ${pct(d.sd_H_rel, 1)}`);
  const i35 = d.bins.indexOf(35);
  set('md', 'groundfar', pct(M.solo.sd[i35], 0));
  $('md-kpi-note').textContent = `${int(d.n_val)} carros nas sequências de validação, a até 50 m; ${int(d.n_train)} nas de treino. Altura típica dos carros: ${fmt(d.H, 2)} m, com desvio robusto de ${pct(d.sd_H_rel, 1)}; altura da câmera sobre a base dos carros: ${fmt(d.hc, 2)} m, com desvio de ${fmt(d.camera_height_sd, 2)} m entre carros, que mede a inclinação da pista.`;
  const x = d.bins;
  chart($('md-sd'), [
    { x, y: M.tamanho.sd, color: BLUE, width: 2.2, label: 'tamanho aparente' },
    { x, y: d.size_model.curve, color: BLUE, dash: '5 4', width: 1.2, label: 'previsto: variação da altura' },
    { x, y: M.solo.sd, color: RED, width: 2.2, label: 'plano do chão' },
    { x, y: d.ground_model.curve, color: RED, dash: '5 4', width: 1.2, label: 'previsto: inclinação (treino)' },
  ], { height: 300, xLabel: 'distância medida pelo LiDAR (m)', yLabel: 'erro relativo típico', xFmt: v => int(v), yFmt: v => pct(v, 0), yDomain: [0, Math.max(...M.solo.sd.filter(v => v !== null)) * 1.1] });
  const lbl = ['0–10 m', '10–20 m', '20–30 m', '30–40 m', '40–50 m'];
  table('md-table', ['Distância', 'Carros', 'Tamanho: viés / erro típico', 'Tamanho com ruído de detector', 'Chão: viés / erro típico', 'Chão com ruído de detector'],
    lbl.map((l, i) => [l, int(M.tamanho.n[i]), `${sgn(100 * M.tamanho.median[i], 1)} % / ${pct(M.tamanho.sd[i], 1)}`, `${sgn(100 * M.tamanho_ruido.median[i], 1)} % / ${pct(M.tamanho_ruido.sd[i], 1)}`,
      `${sgn(100 * M.solo.median[i], 1)} % / ${pct(M.solo.sd[i], 1)}`, `${sgn(100 * M.solo_ruido.median[i], 1)} % / ${pct(M.solo_ruido.sd[i], 1)}`]));
  $('md-note').textContent = `O erro pelo tamanho fica perto de ${pct(d.sd_H_rel, 0)} em todas as faixas, o que a variação da altura dos carros prevê. Pelo chão, o erro cresce com a distância. O ajuste no treino atribui o crescimento a uma inclinação efetiva de ${fmt(d.ground_model.sigma_theta_deg, 2)}°, mas a validação cresce mais rápido que essa curva: as sequências de validação têm mais rampas, e a inclinação muda de rua para rua. Com o ruído real de caixa do detector (${pct(d.box_noise_sd[0], 1)} e ${pct(d.box_noise_sd[1], 1)} da altura nas bordas de cima e de baixo), o erro pelo tamanho sobe para ${pct(M.tamanho_ruido.sd_all, 1)}; pelo chão, que só usa a borda de baixo, quase não muda. Para um AGV em piso plano e câmera fixa no veículo, o método do chão melhora muito; em pátio com rampas, o tamanho aparente de um objeto padronizado é mais seguro.`;
  done('md');
}

// ---------------------------------------------------------------- #103
const PN = { fx: 'f_x = f_y (px)', fy: 'f_y (px)', cx: 'c_x (px)', cy: 'c_y (px)', k1: 'k_1', k2: 'k_2', p1: 'p_1', p2: 'p_2', k3: 'k_3' };

export async function initCalib() {
  const d = (await data()).p103, Lf = d.left, W = d.left_without_worst, M = d.motion_summary, St = d.stereo;
  set('cb', 'fx', `${fmt(Lf.value[0], 1)} ± ${fmt(Lf.sd_boot[0], 1)} px`);
  set('cb', 'rms', `${fmt(Lf.rms, 2)} px`);
  set('cb', 'base', `${fmt(St.baseline, 1)} mm`);
  set('cb', 'ratio', `${fmt(M.sd_obs, 2)} / ${fmt(M.sd_pred, 2)} mm`);
  $('cb-kpi-note').textContent = `${d.views} vistas por câmera, ${d.pairs} pares estéreo, 54 cantos por vista. A calibração de referência que acompanha as imagens dá f = ${fmt(d.reference.value[0], 1)} px e centro (${fmt(d.reference.value[2], 1)}; ${fmt(d.reference.value[3], 1)}) px, com erro de reprojeção de ${fmt(d.reference.rms, 2)} px.`;
  const keep = [0, 2, 3, 4, 5, 8];
  const f = (v, i) => fmt(v, i < 4 ? 2 : 4);
  table('cb-table', ['Parâmetro', 'Valor', 'Referência', 'Desvio do OpenCV (Jacobiana)', 'Bootstrap das vistas', 'Jackknife das vistas'],
    keep.map(i => [PN[d.params[i]], f(Lf.value[i], i), f(d.reference.value[i], i), f(Lf.sd_jac[i], i), f(Lf.sd_boot[i], i), f(Lf.sd_jack[i], i)]));
  const wv = d.worst_view, wi = Lf.per_view.indexOf(Math.max(...Lf.per_view));
  $('cb-int-note').textContent = `O bootstrap dá um desvio ${fmt(Lf.sd_boot[0] / Lf.sd_jac[0], 1)} vezes o do OpenCV para a distância focal, e o jackknife, ${fmt(Lf.sd_jack[0] / Lf.sd_jac[0], 1)} vezes. Uma vista pesa: a ${String(wv).padStart(2, '0')} tem erro de reprojeção de ${fmt(Lf.per_view[wi], 2)} px, contra ${fmt(Math.min(...Lf.per_view), 2)} a ${fmt([...Lf.per_view].sort((a, b) => b - a)[1], 2)} px nas outras. Sem ela, o erro cai para ${fmt(W.rms, 2)} px e a distância focal muda ${sgn(W.value[0] - Lf.value[0], 1)} px, mais que dois desvios do OpenCV. Mesmo sem ela, o bootstrap continua ${fmt(W.sd_boot[0] / W.sd_jac[0], 1)} vezes mais largo: o desvio analítico subestima a incerteza.`;
  const rows = d.motion.map(m => ({ label: `par ${String(m.view).padStart(2, '0')}`, mean: m.baseline - St.baseline, lo: m.baseline - St.baseline - 2 * m.sd_mc, hi: m.baseline - St.baseline + 2 * m.sd_mc, color: Math.abs(m.baseline - St.baseline) > 2 * m.sd_mc ? RED : BLUE, note: `${fmt(m.distance_mm / 10, 0)} cm do tabuleiro` }));
  forest($('cb-forest'), rows, { xLabel: 'base do par − base conjunta (mm)', d: 1, left: 90 });
  $('cb-motion-note').textContent = `Base conjunta: ${fmt(St.baseline, 2)} mm, com rotação de ${fmt(St.rot_deg, 2)}° entre as câmeras. Entre os ${M.n} pares, a base estimada vista a vista tem desvio de ${fmt(M.sd_obs, 2)} mm; a propagação do ruído dos cantos prevê ${fmt(M.sd_pred, 2)} mm. A soma dos desvios normalizados ao quadrado dividida pelo número de pares dá ${fmt(M.chi2_n, 2)} (1 é o esperado; p = ${fmt(M.p_chi2, 2)}), e a rotação se comporta igual (${fmt(M.rot_obs, 2)}° observados, ${fmt(M.rot_pred, 2)}° previstos). Aqui o modelo de erro explica a dispersão do movimento, ao contrário do que acontece com os intrínsecos.`;
  const D = d.depth;
  table('cb-depth', ['Distância ao objeto', 'Incerteza da profundidade', 'Relativa'],
    D.Z_m.map((z, i) => [`${fmt(z, z < 1 ? 1 : 0)} m`, D.sigma_Z_mm[i] >= 1000 ? `${fmt(D.sigma_Z_mm[i] / 1000, 2)} m` : `${fmt(D.sigma_Z_mm[i], 0)} mm`, pct(D.sigma_Z_mm[i] / (1000 * z), 1)]));
  $('cb-depth-note').textContent = `Com f = ${fmt(D.f_px, 0)} px, base de ${fmt(D.B_mm, 1)} mm e erro de disparidade de ${fmt(D.sigma_d_px, 2)} px (os erros de reprojeção das duas câmeras somados em quadratura), a incerteza cresce com o quadrado da distância. Este par mede bem a um metro e mal a dez. Uma câmera estéreo de pista precisa de base maior, e uma câmera única depende das geometrias da página #077.`;
  done('cb');
}

// ---------------------------------------------------------------- #073
const CM = { components: 'Componentes conectados (uma mancha, uma peça)', area: 'Área da mancha ÷ área típica', watershed: 'Transformada de distância + watershed' };

export async function initCount() {
  const d = (await data()).p073, R = d.results;
  set('ct', 'mae', `${fmt(R.components.all.mae, 2)} → ${fmt(R.watershed.all.mae, 2)}`);
  set('ct', 'contact', `${fmt(R.components.contact.mae, 2)} → ${fmt(R.watershed.contact.mae, 2)}`);
  set('ct', 'exact', pct(R.watershed.all.exact, 0));
  const g = d.diff_contact;
  set('ct', 'gain', `${fmt(R.components.contact.mae - R.watershed.contact.mae, 2)}`);
  document.querySelector('#ct [data-k="gain"]').insertAdjacentHTML('beforeend', ` ${ci(g, 2, v => fmt(v, 2))}`);
  $('ct-kpi-note').textContent = `${int(d.images)} fotos com 3 a 9 moedas (${int(d.coins)} moedas anotadas): ${int(d.tune)} para escolher os parâmetros, ${int(d.test)} para medir, das quais ${int(d.contact_test)} têm moedas encostadas. Erro em moedas por foto.`;
  const figs = $('ct-figs');
  d.figures.forEach(f => {
    const fig = document.createElement('figure');
    const img = Object.assign(document.createElement('img'), { src: f.file, width: 320, height: 320, loading: 'lazy',
      alt: `Foto de ${f.true} moedas, algumas encostadas, com as regiões segmentadas em vermelho e as sementes do watershed em branco` });
    const cap = document.createElement('figcaption');
    cap.textContent = `${f.true} moedas: ${f.components} manchas, ${f.watershed} sementes`;
    fig.append(img, cap);
    figs.append(fig);
  });
  table('ct-table', ['Método', 'Todas as fotos', 'Moedas encostadas', 'Moedas separadas', 'Viés', 'Exatas'],
    ['components', 'area', 'watershed'].map(k => [CM[k], `${fmt(R[k].all.mae, 2)} ${ci(R[k].all.mae_ci, 2, v => fmt(v, 2))}`, `${fmt(R[k].contact.mae, 2)} ${ci(R[k].contact.mae_ci, 2, v => fmt(v, 2))}`,
      `${fmt(R[k].separate.mae, 2)}`, sgn(R[k].all.bias, 2), pct(R[k].all.exact, 0)]));
  const ga = d.diff_all;
  $('ct-note').textContent = `Nas ${int(R.watershed.contact.n)} fotos com moedas encostadas, o watershed erra ${fmt(R.components.contact.mae - R.watershed.contact.mae, 2)} moeda a menos por foto que os componentes conectados (IC 95 % de ${fmt(g[0], 2)} a ${fmt(g[1], 2)}). Nas separadas, os dois empatam, como deveriam: sem contato, cada mancha já é uma moeda. No total, a diferença tem intervalo de ${fmt(ga[0], 2)} a ${fmt(ga[1], 2)}, porque só ${pct(R.watershed.contact.n / R.watershed.all.n, 0)} das fotos têm contato. A divisão por área erra mais que os dois e conta a mais em ${pct(R.area.over, 0)} das fotos: com moedas de tamanhos diferentes, a área mediana não é a área de uma moeda.`;
  done('ct');
}
