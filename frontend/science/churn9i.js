// Phase 9i — #031 seller churn on the Olist marketplace (root "sv"). Real seller activity (CC BY-NC-SA 4.0,
// fetch-only; only aggregates and coefficients are published).
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREEN, GREY } from './ui.js';

const URL = '/data/churn-9i.json';
const set = (k, v) => { const e = document.querySelector(`#sv [data-k="${k}"]`); if (e) e.innerHTML = v; };
const ci = (a, b, d = 2) => `[${fmt(a, d)}; ${fmt(b, d)}]`;

export async function initChurn() {
  const d = (await getJSON(URL)).p031, D = Object.fromEntries(d.discrimination.map(r => [r.model, r]));
  const split = D['Cox com efeito da recência dividido no tempo'], ph = D['Cox de riscos proporcionais'];
  const act = D['só dias com venda (menos = mais risco)'], rec = D['só dias desde a última venda'];
  const C = d.calibration, base = C['base do treino'], recal = C['base recalibrada nas coortes mais recentes do treino'], nul = C['só a taxa do treino, sem modelo'];
  set('life', `${fmt(d.median_life, 0)} <small>dias</small>`);
  set('c', `${fmt(split.c, 2)} / ${fmt(act.c, 2)}`);
  set('cact', `${fmt(split.c_active, 2)} / ${fmt(act.c_active, 2)}`);
  set('cal', `${pct(base.mean_pred, 0)} / ${pct(d.obs_tau_test, 0)}`);
  $('sv-kpi-note').textContent = `${fmt(d.data.sellers, 0)} vendedores, ${fmt(d.data.churn_observed, 0)} abandonos observados até ${d.end.split('-').reverse().join('/')}. No marco de 90 dias: ${fmt(d.n_train, 0)} vendedores no treino (${fmt(d.events_train, 0)} abandonos) e ${fmt(d.n_test, 0)} no teste (${fmt(d.events_test, 0)}).`;

  const L = d.life;
  chart($('sv-life'), [
    { x: L.t, y: L.s, color: BLUE, width: 2, label: 'ainda vendendo' },
    { x: L.t, y: L.s.map((s, i) => Math.min(1, s + 1.96 * L.se[i])), color: BLUE, width: 1, dash: '4 3', label: 'IC 95 %' },
    { x: L.t, y: L.s.map((s, i) => Math.max(0, s - 1.96 * L.se[i])), color: BLUE, width: 1, dash: '4 3' },
  ], { height: 280, xLabel: 'dias desde a primeira venda', yLabel: 'fração ainda ativa', xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 1.02] });
  const at = x => L.s[L.t.indexOf(x)];
  $('sv-life-note').textContent = `${pct(d.one_day_sellers, 0)} dos vendedores venderam num único dia. A curva começa em 90 dias porque o abandono só é declarado após 90 dias sem venda; nesse ponto, ${pct(1 - at(90), 0)} já tinham saído. Com um ano, ${pct(at(360), 0)} ainda vendiam, e a vida mediana é de ${fmt(d.median_life, 0)} dias. Contar como "retido" quem ainda estava ativo no fim da base, em vez de censurá-lo, superestimaria a retenção, porque quem entrou em 2018 teve pouco tempo para sair.`;

  const R = d.by_risk, cols = { 'risco baixo': GREEN, 'risco médio': AMBER, 'risco alto': RED };
  chart($('sv-risk'), Object.entries(R).map(([k, c]) => ({ x: c.t, y: c.s, color: cols[k], width: 2, label: k })),
    { height: 280, xLabel: 'dias desde o marco de 90 dias', yLabel: 'fração ainda ativa', xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 1.02], xDomain: [0, 240] });
  table('sv-disc', ['Ordenação', 'Concordância (todos)', 'AUC em 90 dias', 'AUC em 180 dias', 'Concordância (ativos nos últimos 30 dias)', 'AUC em 180 dias (ativos)'],
    d.discrimination.map(r => [r.model, fmt(r.c, 3), fmt(r.auc90, 3), fmt(r.auc180, 3), fmt(r.c_active, 3), fmt(r.auc180_active, 3)]));
  const X = d.disc_extra, cs = d.coefs, re = cs.find(c => c.var === 'recency_early'), rl = cs.find(c => c.var === 'recency_late');
  $('sv-disc-note').textContent = `O modelo de Cox comum supõe que cada variável pesa igual o tempo todo, e a recência viola isso com força. Por causa da própria regra de 90 dias, um vendedor parado há 80 dias no marco será declarado perdido em 10 dias se não vender. A recência funciona como uma contagem regressiva: nos primeiros ${d.cut} dias, cada desvio-padrão a mais multiplica o risco por ${fmt(re.hr, 1)}; depois, ${fmt(rl.hr, 2)}. Liberando esse efeito no tempo, a concordância no teste vai de ${fmt(ph.c, 2)} para ${fmt(split.c, 2)} (IC ${ci(X.c_ci[0], X.c_ci[1])}), quase igual a ordenar só pela recência (${fmt(rec.c, 2)}). Para retenção interessa quem ainda está vendendo: entre os ${fmt(X.n_active, 0)} vendedores do teste com venda nos 30 dias anteriores ao marco, o modelo atinge ${fmt(split.c_active, 2)}, e ordenar só pelo número de dias com venda dá ${fmt(act.c_active, 2)}. Com estas variáveis, o modelo multivariado não supera uma regra de uma variável. A concordância no treino é menor (${fmt(X.c_train, 2)}), provavelmente porque o acompanhamento mais longo inclui mais abandonos tardios, que a contagem regressiva não antecipa.`;

  const coefRows = cs.slice().sort((a, b) => Math.abs(Math.log(b.hr)) - Math.abs(Math.log(a.hr)));
  table('sv-coef', ['Variável', 'Razão de risco', 'IC 95 %', 'p'], coefRows.map(c => [c.name, fmt(c.hr, 2), ci(c.lo, c.hi), c.p < 0.001 ? '< 0,001' : fmt(c.p, 3)]));
  const dias = cs.find(c => c.var === 'active_days'), cat = cs.find(c => c.var === 'categories'), low = cs.find(c => c.var === 'low');
  $('sv-coef-note').textContent = `Fora a contagem regressiva, o sinal está na atividade: cada desvio-padrão a mais de dias com venda nos primeiros 90 dias (${fmt(dias.sd, 0)} dias) reduz o risco a ${fmt(dias.hr, 2)} vez. Vender em mais categorias também protege (${fmt(cat.hr, 2)}). A experiência do cliente nos primeiros 90 dias, medida por atraso, nota média e fração de notas baixas, não tem efeito distinguível de zero quando a atividade está no modelo (notas 1 ou 2: ${fmt(low.hr, 2)}, IC ${ci(low.lo, low.hi)}). São associações, não efeitos causais: vendedores mais ativos podem ser simplesmente empresas maiores.`;

  const full = d.cohorts.filter(c => c.n >= 50 && c.max_follow >= 180);
  const coh = tr => { const v = full.filter(c => c.train === tr).map(c => c.churn180); const a = pct(Math.min(...v), 0), b = pct(Math.max(...v), 0); return a === b ? a : `${a} a ${b}`; };
  const series = [{ x: [0, 0.8], y: [0, 0.8], color: GREY, width: 1, dash: '4 3' }];
  [['base do treino', base, AMBER], ['base recalibrada', recal, BLUE]].forEach(([lab, c, col]) => {
    series.push({ x: c.deciles.map(b => b.pred), y: c.deciles.map(b => b.obs), color: col, width: 1.8, label: lab });
    series.push({ x: c.deciles.map(b => b.pred), y: c.deciles.map(b => b.obs), color: col, dots: true, r: 3 });
  });
  chart($('sv-cal'), series, { height: 300, xLabel: 'risco previsto em 180 dias', yLabel: 'observado (Kaplan–Meier)', xDomain: [0, 0.8], yDomain: [0, 0.8], xFmt: v => pct(v, 0), yFmt: v => pct(v, 0) });
  table('sv-caltab', ['Previsão', 'Risco médio previsto', 'Brier (180 dias)'],
    Object.entries(C).map(([k, c]) => [k, pct(c.mean_pred, 1), fmt(c.brier, 4)]).concat([['observado no teste (Kaplan–Meier)', pct(d.obs_tau_test, 1), '—']]));
  $('sv-cal-note').textContent = `Com a taxa de base estimada em todo o treino, o modelo prevê em média ${pct(base.mean_pred, 0)} de abandono em 180 dias, e no teste saíram ${pct(d.obs_tau_test, 0)}. Os vendedores que entraram a partir do fim de 2017 abandonaram mais cedo que os das coortes de treino (Kaplan–Meier em 180 dias: ${coh(false)} contra ${coh(true)}), e um modelo treinado no passado herda a taxa antiga. Ajustar só a taxa de base às coortes mais recentes do treino (risco observado de ${pct(d.obs_tau_recent, 0)}, multiplicador ${fmt(d.scale, 2)}), sem tocar nos coeficientes, sobe a previsão para ${pct(recal.mean_pred, 0)} e reduz o Brier de ${fmt(base.brier, 4)} para ${fmt(recal.brier, 4)}. Prever a mesma taxa para todos dá ${fmt(nul.brier, 4)}. Ainda sobra viés: a deriva continuou depois do fim do treino.`;
  $('sv-status').textContent = '';
  document.getElementById('sv').dataset.state = 'ready';
}
