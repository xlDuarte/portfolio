// Phase 9p — #033 supplier default risk at award (root "rx"). USAspending, five US civilian agencies.
import { $, table, forest, fmt, pct, sgn, getJSON, RED, GREEN, GREY } from './ui.js';

const URL = '/data/counterparty-9p.json';
const set = (k, v) => { const e = document.querySelector(`#rx [data-k="${k}"]`); if (e) e.innerHTML = v; };
const per10k = v => fmt(v * 1e4, 1);   // events per 10,000 contracts

export async function initCounterparty() {
  const d = (await getJSON(URL)).p033, R = d.rows, M = Object.fromEntries(d.models.map(m => [m.model, m]));
  const L = M['regressão logística'], H = M['árvores com gradiente'], C = d.calibration;

  set('rate', `${per10k(R.rate)} <small>por 10 mil</small>`);
  set('auc', `${fmt(L.auc, 2)} <small>[${fmt(L.auc_ci[0], 2)}; ${fmt(L.auc_ci[1], 2)}]</small>`);
  set('cap', pct(L.capture['0.05'].share, 0));
  set('prec', pct(L.capture['0.01'].precision, 1));
  $('rx-kpi-note').textContent = `${fmt(R.awards, 0)} contratos novos de US$ 25 mil ou mais assinados em 2018–2022, com ${fmt(R.events, 0)} rescisões por inadimplência ou justa causa em três anos: ${fmt(R.events_train, 0)} no treino e ${fmt(R.events_test, 0)} no teste. Contratos por órgão: ${Object.entries(R.agencies).map(([k, v]) => `${k} ${fmt(v, 0)}`).join(', ')}.`;

  // ---- profile
  table('rx-prof', ['Grupo', 'Contratos', 'Rescisões', 'Por 10 mil contratos', 'IC 95 %'],
    d.profile.map(r => [r.group, fmt(r.n, 0), fmt(r.events, 0), per10k(r.rate), `[${per10k(r.ci[0])}; ${per10k(r.ci[1])}]`]));
  forest($('rx-forest'), d.coefficients.map(c => ({ label: c.label, mean: Math.log10(c.or), lo: Math.log10(c.lo), hi: Math.log10(c.hi),
    color: c.lo > 1 ? RED : c.hi < 1 ? GREEN : GREY, note: `${fmt(c.or, 2)} [${fmt(c.lo, 2)}; ${fmt(c.hi, 2)}]` })),
    { xLabel: 'log₁₀ da razão de chances (0 = sem efeito; 0,3 ≈ 2 vezes)', zero: true, d: 1, left: 330 });
  const P = Object.fromEntries(d.profile.map(r => [r.group, r])), co = Object.fromEntries(d.coefficients.map(c => [c.feature, c]));
  $('rx-prof-note').textContent = `A rescisão por inadimplência é rara: ${per10k(R.rate)} a cada 10 mil contratos. Mas ela se concentra. Fornecedores sem contrato nesses órgãos nos dois anos anteriores rescindem ${fmt(P['Fornecedor sem contrato nos 2 anos anteriores'].rate / P['Fornecedor com contratos nos 2 anos anteriores'].rate, 1)} vezes mais que os conhecidos. Pequenas empresas, ${fmt(P['Pequena empresa'].rate / P['Outras empresas'].rate, 1)} vezes mais que as demais. Limpeza, zeladoria e utilidades é a categoria mais arriscada. No modelo, que ajusta cada fator pelos outros, quem já teve rescisão nos dois anos anteriores tem ${fmt(co.prior_termination.or, 1)} vezes a chance [${fmt(co.prior_termination.lo, 1)}; ${fmt(co.prior_termination.hi, 1)}]. O achado menos óbvio é a concorrência. Contratos disputados com seis ou mais propostas rescindem ${fmt(co.offers_6plus.or, 1)} vezes mais que os disputados com uma só, e os sem disputa rescindem menos. Isso combina com a ideia de que vencer uma disputa cheia exige um preço baixo demais para entregar, mas aqui é só associação. O risco também cresce com o valor: ${fmt(co.log_value.or, 2)} vezes a chance a cada valor dez vezes maior.`;

  // ---- out of time
  table('rx-models', ['Escore', 'AUC [IC 95 %]', 'Diferença para a logística', 'Precisão média', 'Captura nos 1 % / 5 % / 10 % de maior risco', 'Chance de rescisão no 1 % de maior risco'],
    d.models.map(m => [m.model, `${fmt(m.auc, 3)} <small>[${fmt(m.auc_ci[0], 3)}; ${fmt(m.auc_ci[1], 3)}]</small>`,
      m.diff_vs_logit ? `${sgn(m.diff_vs_logit[0], 3)} <small>[${sgn(m.diff_vs_logit[1], 3)}; ${sgn(m.diff_vs_logit[2], 3)}]</small>` : 'referência',
      fmt(m.ap, 3), `${pct(m.capture['0.01'].share, 0)} / ${pct(m.capture['0.05'].share, 0)} / ${pct(m.capture['0.1'].share, 0)}`, pct(m.capture['0.01'].precision, 2)]));
  table('rx-dec', ['Decil (1 = maior risco)', 'Previsto, por 10 mil', 'Observado, por 10 mil', 'Rescisões', 'IC 95 %'],
    d.deciles.map(x => [x.decile, per10k(x.pred), per10k(x.obs), fmt(x.events, 0), `[${per10k(x.ci[0])}; ${per10k(x.ci[1])}]`]));
  const top = d.deciles[0], top3 = d.deciles.slice(0, 3).reduce((s, x) => s + x.events, 0);
  $('rx-test-note').textContent = `Treinado com 2018–2020, o modelo separou bem os contratos de 2021–2022: AUC ${fmt(L.auc, 2)}. Os 5 % de maior risco concentram ${pct(L.capture['0.05'].share, 0)} das rescisões, ${fmt(L.capture['0.05'].lift, 1)} vezes o acaso, e os três decis de cima, ${fmt(top3, 0)} das ${fmt(R.events_test, 0)}. A calibração se manteve: inclinação ${fmt(C.slope, 2)} [${fmt(C.slope_ci[0], 2)}; ${fmt(C.slope_ci[1], 2)}], e média prevista de ${per10k(C.mean_pred)} por 10 mil contra ${per10k(C.observed)} observados. As árvores com gradiente não ganham em AUC (${sgn(H.diff_vs_logit[0], 3)}). A precisão média delas é maior porque acertam alguns casos no topo, mas o ganho depende de poucos eventos. A leitura prática pesa mais que o AUC. Mesmo no 1 % de maior risco, a chance de rescisão é de ${pct(L.capture['0.01'].precision, 1)}, e no decil de cima fica perto de ${pct(top.obs, 1)}. O escore serve para decidir onde acompanhar de perto: garantia, fiscalização, marcos de entrega. Não serve para recusar fornecedores, porque quase todos os sinalizados entregam.`;

  $('rx-status').textContent = '';
  document.getElementById('rx').dataset.state = 'ready';
}
