// Phase 9a — #039 repeat purchases with BG/NBD (root "bg"), #081 lifetime value with gamma-gamma (root "lv"),
// #084 RFM segmentation with validation (root "rm"). Real wholesale transactions (Online Retail II).
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY, SLATE, GREEN } from './ui.js';

const URL = '/data/customers-9a.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const sgnPct = (x, d = 0) => `${x >= 0 ? '+' : '−'}${fmt(Math.abs(100 * x), d)} %`;
const ci = (c, d = 2) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const big = v => (v > 999 ? fmt(v, 0) : fmt(v, 3));

// ---------------------------------------------------------------- #039
export async function initBGNBD() {
  const d = (await data()).p039, H = d.holdout, mbg = H['MBG/NBD'], A = d.alive, S = d.seasonal;
  set('bg', 'total', `${fmt(mbg.total, 0)} / ${fmt(H.actual, 0)}`);
  set('bg', 'season', `${sgnPct(S[1].bias)} / ${sgnPct(S[2].bias)}`);
  set('bg', 'auc', `${fmt(A.auc_mbg, 2)} / ${fmt(A.auc_recency, 2)}`);
  set('bg', 'drop', pct(d.params['MBG/NBD'].dropout_mean, 1));
  $('bg-kpi-note').textContent = `${fmt(d.customers, 0)} clientes com primeira compra até ${d.cohort_end.split('-').reverse().join('/')}; ${fmt(d.transactions_cal, 0)} dias de compra na calibração, ${pct(d.zero_repeat, 0)} dos clientes sem nenhuma recompra. Teste de ${fmt(d.hold_weeks, 1)} semanas.`;
  const T = d.tracking, xs = T.t.map((_, i) => i), ic = T.t.findIndex(t => t >= T.cal_end);
  chart($('bg-track'), [{ x: xs, y: T.actual, color: '#1f2933', width: 2, label: 'reais' },
    { x: xs, y: T.bg, color: BLUE, width: 1.6, dash: '5 4', label: 'BG/NBD' },
    { x: xs, y: T.mbg, color: AMBER, width: 1.4, dash: '2 3', label: 'MBG/NBD' }],
  { height: 300, xLabel: '', yLabel: 'recompras acumuladas', xFmt: i => (T.t[Math.round(i)] ?? '').slice(0, 7), yFmt: v => fmt(v, 0),
    vlines: [{ x: ic, color: RED, dash: '4 3', label: 'fim da calibração' }] });
  const n = T.actual.length - 1;
  $('bg-track-note').textContent = `Na calibração, o modelo acompanha a curva real, mas não as ondas: a atacadista vende muito mais no último trimestre, e o BG/NBD supõe ritmo constante. No fim de 2010 havia ${fmt(T.actual[ic], 0)} recompras reais contra ${fmt(T.bg[ic], 0)} previstas. No fim do teste, ${fmt(T.actual[n], 0)} contra ${fmt(T.bg[n], 0)}.`;
  const B = d.by_frequency, keys = Object.keys(B);
  table('bg-cond', ['Recompras na calibração', 'Clientes', 'Real', 'BG/NBD', 'MBG/NBD', 'Taxa histórica'],
    keys.map(k => [k, fmt(B[k].n, 0), fmt(B[k].actual, 2), fmt(B[k].bg, 2), fmt(B[k].mbg, 2), fmt(B[k].naive, 2)]));
  const P = d.params, row = m => [m, `${sgnPct(H[m].bias)}`, fmt(H[m].mae, 2), fmt(H[m].rmse, 2), fmt(H[m].spearman, 2)];
  table('bg-table', ['Modelo', 'Viés do total', 'Erro absoluto médio', 'RMSE', 'Spearman', 'r', 'α', 'a', 'b'],
    ['BG/NBD', 'MBG/NBD'].map(m => [...row(m), ...['r', 'alpha', 'a', 'b'].map(k => `${big(P[m][k].est)} <small>${k === 'a' || k === 'b' ? `[${big(P[m][k].ci[0])}; ${big(P[m][k].ci[1])}]` : ci(P[m][k].ci)}</small>`)])
      .concat([[...row('taxa histórica'), '—', '—', '—', '—']]));
  const F = d.freq_fit;
  $('bg-note').textContent = `Os dois modelos superestimam o ano seguinte em cerca de um terço, em todas as faixas de frequência. O erro relativo é maior para quem não recomprou na calibração: ${fmt(B['0'].mbg, 2)} recompras previstas contra ${fmt(B['0'].actual, 2)} reais. O abandono não é identificável nestes dados: a probabilidade média de abandono a cada compra sai em ${pct(P['BG/NBD'].dropout_mean, 1)}, e o intervalo de a e b vai de valores pequenos a milhões. Com o abandono perto de zero, o BG/NBD dá probabilidade de estar ativo ${fmt(A.alive_x0_bg, 2)} a quem nunca recomprou, mas só ${pct(A.active_x0, 0)} desses clientes compraram em 2011. Por isso a AUC da P(ativo) fica abaixo do acaso (${fmt(A.auc_bg, 2)}). O MBG/NBD corrige esse artefato (AUC ${fmt(A.auc_mbg, 2)}), mas perde para a simples recência (${fmt(A.auc_recency, 2)}). Ordenar pelo número esperado de compras chega a ${fmt(A.auc_expected, 2)}. O ajuste da distribuição de recompras na calibração também é rejeitado (χ² = ${fmt(F.chi2, 1)}, ${F.df} graus de liberdade, p < 0,001). Só com clientes vistos pela primeira vez a partir de março de 2010, o viés sobe para ${sgnPct(d.new_cohort['MBG/NBD'].bias)}.`;
  table('bg-season', ['Calibração até', 'Teste até', 'Clientes', 'Recompras reais', 'Previstas', 'Viés'],
    S.map(r => [r.cal_end.split('-').reverse().join('/'), r.hold_end.split('-').reverse().join('/'), fmt(r.customers, 0), fmt(r.actual, 0), fmt(r.pred, 0), sgnPct(r.bias)]));
  $('bg-season-note').textContent = `O sinal do viés acompanha a estação. Quando o teste cai no primeiro semestre, depois de uma calibração com o pico de fim de ano, o modelo erra para cima (${sgnPct(S[1].bias)}). Quando cai no segundo semestre, erra para baixo (${sgnPct(S[0].bias)} e ${sgnPct(S[2].bias)}). Para planejar estoque ou equipe comercial, o BG/NBD precisa de um fator sazonal por fora; sozinho, ele serve para ordenar clientes, não para prever o volume do próximo trimestre.`;
  done('bg');
}

// ---------------------------------------------------------------- #081
export async function initCLV() {
  const d = (await data()).p081, R = d.ranking, mdl = 'BG/NBD × gama-gama', past = 'receita na calibração';
  set('lv', 'rev', `£ ${fmt(R[mdl].total / 1e6, 2)} mi / £ ${fmt(d.revenue_actual / 1e6, 2)} mi`);
  set('lv', 'top', `${pct(R[mdl].top20, 1)} / ${pct(R[past].top20, 1)}`);
  set('lv', 'oracle', pct(d.oracle_top20, 1));
  set('lv', 'rho', `${fmt(d.spearman_x_m, 2)} <small>${ci(d.spearman_ci)}</small>`);
  $('lv-kpi-note').textContent = `${fmt(d.repeat_customers, 0)} clientes com recompra na calibração. Gasto médio por compra: £ ${fmt(d.obs_mean_spend, 0)} observado e £ ${fmt(d.pop_mean_spend, 0)} pelo modelo (p = ${fmt(d.params.p, 2)}, q = ${fmt(d.params.q, 2)}, γ = ${fmt(d.params.gamma, 0)}).`;
  const D = d.deciles, xs = D.pred.map((_, i) => i + 1);
  chart($('lv-dec'), [{ x: xs, y: D.actual.map(v => Math.log10(Math.max(v, 1))), color: '#1f2933', width: 2, label: 'real em 2011' },
    { x: xs, y: D.pred.map(v => Math.log10(v)), color: BLUE, width: 1.6, dash: '5 4', label: 'previsto' }],
  { height: 280, xLabel: 'decil do valor previsto', yLabel: 'libras por cliente', xFmt: i => fmt(i, 0), yFmt: v => fmt(10 ** v, 0) });
  table('lv-table', ['Critério de ordenação', 'Receita total prevista', 'Receita capturada pelos 20 % do topo', 'Gini normalizado'],
    Object.keys(R).map(k => [k === mdl ? `<strong>${k}</strong>` : k, `£ ${fmt(R[k].total / 1e6, 2)} mi`, pct(R[k].top20, 1), fmt(R[k].gini_norm, 3)])
      .concat([['Ordenação perfeita (receita real)', '—', pct(d.oracle_top20, 1), '1,000']]));
  $('lv-note').textContent = `A receita total sai ${sgnPct(R[mdl].total / d.revenue_actual - 1)} acima da real, pelo mesmo viés de sazonalidade do #039. Na ordenação, que é o uso prático, o modelo coloca no topo os clientes certos: os 20 % de maior valor previsto fizeram ${pct(R[mdl].top20, 1)} da receita de 2011, contra ${pct(d.oracle_top20, 1)} do máximo possível. Mas ordenar pela receita passada dá quase o mesmo (${pct(R[past].top20, 1)}). A diferença, ${fmt(100 * (R[mdl].top20 - R[past].top20), 1)} ponto percentual, tem IC de ${fmt(100 * d.top20_diff_ci[0], 1)} a ${fmt(100 * d.top20_diff_ci[1], 1)} pontos e inclui o zero. Os decis seguem a ordem prevista, com um tropeço no 4º. O decil do topo concentra a receita: £ ${fmt(D.actual[9], 0)} por cliente, contra £ ${fmt(D.actual[0], 0)} no de baixo.`;
  const P = d.spend;
  table('lv-spend', ['Previsão do gasto por compra', 'Erro absoluto médio (£)'],
    [['Gama-gama (média do cliente encolhida para a da população)', fmt(P.mae_gg, 0)], ['Média observada do cliente', fmt(P.mae_observed, 0)], ['Média da população', fmt(P.mae_population, 0)]]);
  $('lv-spend-note').textContent = `Em ${fmt(P.customers, 0)} clientes que recompraram nos dois períodos, o gasto por compra é bem previsto pela média do próprio cliente; o encolhimento do gama-gama ganha pouco (£ ${fmt(P.mae_gg, 0)} contra £ ${fmt(P.mae_observed, 0)}). Usar a média geral erra 45 % mais. A correlação positiva entre frequência e gasto (Spearman ${fmt(d.spearman_x_m, 2)}) viola de leve a hipótese do modelo: quem compra mais vezes também gasta um pouco mais por compra.`;
  done('lv');
}

// ---------------------------------------------------------------- #084
export async function initRFM() {
  const d = (await data()).p084, Sil = d.silhouette, ks = Object.keys(Sil), k = String(d.k_best), E = d.eta2;
  const eKeys = Object.keys(E), rfm = eKeys.find(x => x.startsWith('pontuação')), kmb = eKeys.find(x => x.startsWith(`k-means (${k}`));
  set('rm', 'k', `${k} <small>(silhueta ${fmt(Sil[k], 2)})</small>`);
  set('rm', 'ari', fmt(d.stability[k].mean, 2));
  set('rm', 'eta', `${pct(E[rfm], 0)} / ${pct(E[kmb], 0)}`);
  const pr = d.profiles;
  set('rm', 'act', `${pct(pr[0].active, 0)} / ${pct(pr[pr.length - 1].active, 0)}`);
  $('rm-kpi-note').textContent = `Silhueta máxima de ${fmt(Sil[k], 2)} com ${k} grupos; nenhum número de grupos passa de 0,5.`;
  chart($('rm-sil'), [{ x: ks.map(Number), y: ks.map(x => Sil[x]), color: BLUE, width: 2, label: 'silhueta média' }],
    { height: 260, xLabel: 'número de grupos', yLabel: 'silhueta', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 2), yDomain: [0, 0.6],
      hbands: [{ lo: 0.25, hi: 0.5, color: '#e9eef5', label: 'estrutura fraca' }] });
  table('rm-prof', ['Grupo', 'Clientes', 'Recência (semanas)', 'Dias de compra', 'Gasto por compra (£)', 'Ativos em 2011', 'Receita média em 2011 (£)'],
    pr.map((p, i) => [i + 1, fmt(p.n, 0), fmt(p.recency, 1), fmt(p.frequency, 0), fmt(p.monetary, 0), pct(p.active, 0), fmt(p.revenue, 0)]));
  table('rm-eta', ['Segmentação', 'η² da receita de 2011 (log)', 'Estabilidade (ARI médio; 5º percentil)'],
    eKeys.map(x => { const m = x.match(/k-means \((\d+)/), st = m && d.stability[m[1]]; return [x, pct(E[x], 1), st ? `${fmt(st.mean, 2)}; ${fmt(st.p05, 2)}` : '—']; }));
  const k4 = d.stability['4'];
  $('rm-note').textContent = `A silhueta escolhe ${k} grupos, estáveis (ARI ${fmt(d.stability[k].mean, 2)}), mas eles só separam quem comprou recentemente e várias vezes de quem comprou uma vez e sumiu. A estrutura é fraca em qualquer número de grupos: os clientes formam um contínuo, não ilhas. Com 4 grupos, a estabilidade cai (ARI médio ${fmt(k4.mean, 2)}, 5º percentil ${fmt(k4.p05, 2)}): a fronteira entre segmentos muda com a amostra. Para prever a receita de 2011, a pontuação RFM simples explica ${pct(E[rfm], 0)} da variância, mais que qualquer k-means e tanto quanto os decis do modelo de valor. A recomendação é usar a pontuação RFM, ou o valor previsto, como escala contínua para priorizar contas, e tratar os grupos do k-means como faixas de conveniência, não como tipos de cliente.`;
  done('rm');
}
