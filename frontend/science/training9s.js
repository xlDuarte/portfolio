// Phase 9s — #001 does training work? NSW experiment against non-experimental estimators (root "nw").
import { $, table, chart, forest, fmt, getJSON, BLUE, RED, GREEN, GREY } from './ui.js';

const URL = '/data/training-9s.json';
const set = (k, v) => { const e = document.querySelector(`#nw [data-k="${k}"]`); if (e) e.innerHTML = v; };
const usd = v => (v < 0 ? '−' : '') + 'US$ ' + fmt(Math.abs(v), 0);
const ci = c => c ? `<small>[${usd(c[0])}; ${usd(c[1])}]</small>` : '<small>sem IC</small>';
const K = ['diff', 'ols', 'strata', 'ipw', 'match', 'aipw'];
const f2 = v => fmt(Math.abs(v) < 0.005 ? 0 : v, 2);

export async function initTraining() {
  const d = (await getJSON(URL)).p001, R = d.rows, B = d.benchmark, M = d.main, P = d.placebo, L = d.lalonde;
  const est = (row, k) => M[row].estimates[k];

  set('bench', `${usd(B.att)} <small>[${usd(B.ci[0])}; ${usd(B.ci[1])}]</small>`);
  set('naive', usd(est('cps', 'diff').att));
  set('aipw', usd(est('cps_trim', 'aipw').att));
  set('placebo', usd(P.cps.estimates.aipw.att));
  $('nw-kpi-note').textContent = `No sorteio, os ${R.nsw_dw_treated} treinados ganharam em média ${usd(R.means_treated.re78)} em 1978, contra ${usd(R.means_exp_controls.re78)} dos ${R.nsw_dw_controls} sorteados para fora: um efeito de ${usd(B.att)}, com erro-padrão de ${usd(B.neyman_se)}. Comparar os mesmos treinados com a população da CPS dá ${usd(est('cps', 'diff').att)}, o sinal errado.`;

  // ---- balance and overlap
  const covs = Object.keys(d.cov_labels);
  const Bc = d.balance.cps, Bp = d.balance.psid;
  table('nw-bal', ['Variável', 'Experimento (sorteio)', 'CPS, bruto', 'CPS, ponderado', 'PSID, bruto', 'PSID, ponderado'],
    covs.map(c => [d.cov_labels[c], f2(d.balance.exp.raw[c]), f2(Bc.raw[c]), f2(Bc.ipw[c]), f2(Bp.raw[c]), f2(Bp.ipw[c])]));
  const e = d.overlap.edges, mids = e.slice(0, -1).map((v, i) => (v + e[i + 1]) / 2);
  chart($('nw-overlap'), [
    { x: mids, y: d.overlap.cps.treated, color: RED, label: 'Treinados (NSW)', width: 2.4 },
    { x: mids, y: d.overlap.cps.controls, color: GREY, label: 'Entrevistados da CPS', width: 2 },
  ], { xLabel: 'logit do escore de propensão (0 = 50 %)', yLabel: 'fração do grupo', xFmt: v => fmt(v, 0), yFmt: v => fmt(100 * v, 0) + ' %' });
  $('nw-groups-note').textContent = `No sorteio, as diferenças entre treinados e controles são pequenas e do tamanho que o acaso produz com 445 pessoas: a maior é ${f2(Math.max(...covs.map(c => Math.abs(d.balance.exp.raw[c]))))}, em diploma. Na CPS a diferença de renda em 1975 é de ${fmt(Bc.raw.re75, 1)} desvio-padrão: os treinados eram muito mais pobres, mais jovens e menos casados. Isso explica o sinal errado da comparação ingênua. A ponderação pelo escore equilibra as médias, mas a um custo: ${fmt(100 * Bc.share_controls_below_min_treated, 0)} % dos entrevistados da CPS têm escore abaixo do menor escore dos treinados. A comparação se apoia, na prática, em cerca de ${fmt(Bc.ess_controls, 0)} pessoas equivalentes na CPS e só ${fmt(Bp.ess_controls, 0)} na PSID. Na PSID, mesmo ponderada, sobram desequilíbrios acima de 0,2.`;

  // ---- estimates
  const rows = [];
  for (const g of ['cps_trim', 'psid_trim']) for (const k of K.slice(1)) {
    const x = est(g, k), lo = x.ci ? x.ci[0] : x.att, hi = x.ci ? x.ci[1] : x.att;
    const bad = x.ci ? (x.ci[0] > B.att || x.ci[1] < B.att) : false;
    rows.push({ label: `${g.startsWith('cps') ? 'CPS' : 'PSID'} · ${d.labels[k]}`, mean: x.att - B.att, lo: lo - B.att, hi: hi - B.att,
      color: bad ? RED : g.startsWith('cps') ? BLUE : GREEN, note: usd(x.att) });
  }
  forest($('nw-forest'), rows, { xLabel: 'estimativa − efeito do sorteio (US$)', zero: true, d: 0, left: 330 });
  table('nw-est', ['Estimador', 'Experimento', 'CPS', 'CPS recortada', 'PSID', 'PSID recortada'],
    K.map(k => [d.labels[k], ...['exp', 'cps', 'cps_trim', 'psid', 'psid_trim'].map(g => `${usd(est(g, k).att)} ${ci(est(g, k).ci)}`)]));
  $('nw-est-note').textContent = `Com o escore de propensão e a renda de dois anos anteriores, os grupos de comparação chegam perto do sorteio. Na CPS recortada (${fmt(M.cps_trim.n_controls, 0)} dos ${fmt(M.cps.n_controls_all, 0)} controles), a ponderação dá ${usd(est('cps_trim', 'ipw').att)} e o duplamente robusto ${usd(est('cps_trim', 'aipw').att)}, contra ${usd(B.att)} do sorteio. Esse é o resultado famoso de Dehejia e Wahba. Mas os intervalos vão de quase zero a mais de US$ 3 mil, os estimadores discordam entre si em até ${usd(Math.max(...K.slice(1).map(k => est('psid_trim', k).att)) - Math.min(...K.slice(1).map(k => est('psid_trim', k).att)))} na PSID, e a regressão linear sem escore fica em ${usd(est('psid', 'ols').att)} na PSID inteira. A escolha do método muda a conclusão.`;

  // ---- checks
  table('nw-plac', ['Estimador', 'Experimento', 'CPS recortada', 'PSID recortada'],
    K.map(k => [d.labels[k], ...['exp', 'cps', 'psid'].map(g => `${usd(P[g].estimates[k].att)} ${ci(P[g].estimates[k].ci)}`)]));
  table('nw-lal', ['Estimador', 'Experimento', 'CPS recortada', 'PSID recortada'],
    K.map(k => [d.labels[k], ...['exp', 'cps_trim', 'psid_trim'].map(g => `${usd(L[g].estimates[k].att)} ${ci(L[g].estimates[k].ci)}`)]));
  $('nw-check-note').textContent = `O placebo mede um "efeito" que não pode existir. No experimento ele fica perto de zero (${usd(P.exp.estimates.aipw.att)}, intervalo cobrindo zero). Com a CPS, todos os estimadores com escore dão cerca de ${usd(P.cps.estimates.ipw.att)}, com intervalos longe de zero: o desenho que acertou a renda de 1978 erra a de 1975. Isso indica que os treinados diferem dos controles em algo que a renda passada não captura, e sugere que o acerto anterior teve parte de sorte (Imbens, 2015). A amostra original de LaLonde, sem a renda de 1974, confirma: o sorteio dá ${usd(L.exp.estimates.diff.att)}, e os mesmos estimadores com a CPS dão de ${usd(Math.min(...K.slice(1).map(k => L.cps_trim.estimates[k].att)))} a ${usd(Math.max(...K.slice(1).map(k => L.cps_trim.estimates[k].att)))}: o sinal errado, com intervalos que não alcançam o efeito do sorteio. É a crítica de Smith e Todd (2005): o sucesso de Dehejia e Wahba depende da subamostra e de ter dois anos de renda anterior. Para um programa de treinamento numa fábrica, a recomendação que sai daqui é sortear quem treina primeiro, quando a capacidade é limitada, e, sem sorteio, sempre rodar um placebo com o desempenho anterior ao treinamento.`;

  $('nw-status').textContent = '';
  document.getElementById('nw').dataset.state = 'ready';
}
