// Phase 9f — #040 probability of default and calibration (root "df"), #032 cost-sensitive approval (root "ap").
// Real Taiwan credit-card clients and Statlog German credits (both UCI, CC BY 4.0).
import { $, table, chart, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREEN, GREY } from './ui.js';

const URL = '/data/credit-9f.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const ci = (c, d = 2) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const pp = v => sgn(100 * v, 1);

// ---------------------------------------------------------------- #040
export async function initDefault() {
  const d = (await data()).p040, V = d.variants, L = V['logística'], G = V['boosting'], B = V['logística, treino balanceado'];
  const O = V['boosting sem regularização'], OI = V['boosting sem regularização + isotônica (CV)'], A = d.audit_sex;
  const bias = m => A[m].groups.homens.predicted - A[m].groups.homens.observed;
  set('df', 'auc', `${fmt(L.auc, 3)} / ${fmt(G.auc, 3)}`);
  set('df', 'bal', `${pct(B.mean_pred, 0)} / ${pct(d.base_rate, 0)}`);
  set('df', 'slope', fmt(O.slope, 2));
  set('df', 'sex', `${pp(bias('sem sexo e estado civil'))} / ${pp(bias('com sexo e estado civil'))}`);
  $('df-kpi-note').textContent = `${fmt(d.quality.rows, 0)} clientes, ${pct(d.quality.default_rate, 1)} inadimplentes; treino com ${fmt(d.n_train, 0)} e teste com ${fmt(d.n_test, 0)}. Diferença de AUC entre logística e boosting: ${sgn(d.delong.diff, 4)} (IC 95 % de DeLong ${ci(d.delong.diff_ci, 3)}).`;

  const R = d.reliability, cols = { 'logística': BLUE, 'logística, treino balanceado': AMBER, 'boosting sem regularização': RED, 'boosting sem regularização + isotônica (CV)': GREEN };
  const lab = { 'logística': 'logística', 'logística, treino balanceado': 'logística, treino balanceado', 'boosting sem regularização': 'boosting sem regularização', 'boosting sem regularização + isotônica (CV)': 'o mesmo + isotônica' };
  const series = [{ x: [0, 1], y: [0, 1], color: GREY, width: 1, dash: '4 3' }];
  Object.entries(R).forEach(([k, bins]) => {
    series.push({ x: bins.map(b => b.pred), y: bins.map(b => b.obs), color: cols[k], width: 1.8, label: lab[k] });
    series.push({ x: bins.map(b => b.pred), y: bins.map(b => b.obs), color: cols[k], dots: true, r: 3, opacity: 0.9 });
  });
  const ob = R['boosting sem regularização'], low = ob.filter(b => b.pred < 0.05), top = ob[ob.length - 1];
  const lowTxt = `em ${low.length} das 10 faixas prevê no máximo ${pct(Math.max(...low.map(b => b.pred)), 1)} de inadimplência, mas observa de ${pct(Math.min(...low.map(b => b.obs)), 0)} a ${pct(Math.max(...low.map(b => b.obs)), 0)}; na faixa mais alta prevê ${pct(top.pred, 0)} e observa ${pct(top.obs, 0)}`;
  chart($('df-rel'), series, { height: 320, xLabel: 'inadimplência prevista (média da faixa)', yLabel: 'observada', xDomain: [0, 1], yDomain: [0, 1], xFmt: v => pct(v, 0), yFmt: v => pct(v, 0) });
  $('df-rel-note').textContent = `A logística segue a diagonal: nas 10 faixas, a diferença média entre previsto e observado é de ${fmt(100 * L.ece, 1)} p.p. Treinada com amostra balanceada, a mesma logística ordena os clientes igual (AUC ${fmt(B.auc, 3)}), mas prevê em média ${pct(B.mean_pred, 0)} de inadimplência para uma carteira com ${pct(d.base_rate, 0)}: toda a curva fica abaixo da diagonal. O boosting sem regularização é confiante demais (inclinação ${fmt(O.slope, 2)}): ${lowTxt}. A recalibração isotônica traz a curva de volta, mas não recupera a ordenação perdida.`;

  const keys = Object.keys(V);
  table('df-var', ['Versão', 'AUC (IC 95 %)', 'Brier', 'Ganho sobre a taxa média', 'Erro de calibração', 'Inclinação (IC 95 %)', 'Intercepto', 'Prevista média'],
    keys.map(k => { const v = V[k]; return [k, `${fmt(v.auc, 3)} ${ci(v.auc_ci, 3)}`, fmt(v.brier, 4), pct(v.skill, 1), `${fmt(100 * v.ece, 1)} p.p.`, `${fmt(v.slope, 2)} ${ci(v.slope_ci)}`, fmt(v.intercept, 2), pct(v.mean_pred, 1)]; }));
  $('df-var-note').textContent = `A logística e o boosting regularizado empatam em tudo: AUC ${fmt(L.auc, 3)} e ${fmt(G.auc, 3)}, Brier ${fmt(L.brier, 4)} e ${fmt(G.brier, 4)}. Os dois capturam ${pct(d.capture20['logística'], 0)} dos inadimplentes nos 20 % de maior risco. Com estes atributos, o teto está nos dados, não no algoritmo. O treino balanceado tem Brier pior que prever a taxa média para todos (ganho de ${pct(B.skill, 1)}). Uma linha de código corrige: multiplicar a chance pela razão entre a prevalência real e a do treino devolve o ganho a ${pct(V['logística, treino balanceado + correção da prevalência'].skill, 1)}, sem tocar na ordenação. O boosting sem regularização perde ordenação de verdade: mesmo recalibrado, fica ${fmt(Math.abs(d.delong_over.diff), 3)} abaixo da logística em AUC (IC ${ci(d.delong_over.diff_ci, 3)}). O ganho sobre a taxa média é 1 − Brier/(p̄(1−p̄)): a fração do erro de quem prevê a mesma taxa para todos que o modelo elimina.`;

  const rows = [];
  for (const [m, a] of Object.entries(A)) for (const [g, r] of Object.entries(a.groups))
    rows.push([m, g, fmt(r.n, 0), pct(r.observed, 1), pct(r.predicted, 1), `${pp(r.predicted - r.observed)} p.p.`, ci(r.intercept_ci), fmt(r.auc, 3)]);
  table('df-sex', ['Modelo', 'Grupo', 'Clientes', 'Observada', 'Prevista', 'Previsto − observado', 'Intercepto de calibração (IC 95 %)', 'AUC no grupo'], rows);
  const S = A['sem sexo e estado civil'].groups, W = A['com sexo e estado civil'];
  $('df-sex-note').textContent = `Sem o sexo, o modelo subestima o risco dos homens (${pct(S.homens.predicted, 1)} previsto contra ${pct(S.homens.observed, 1)} observado) e superestima o das mulheres (${pct(S.mulheres.predicted, 1)} contra ${pct(S.mulheres.observed, 1)}). Nos dois grupos, o intervalo do intercepto exclui o zero. Os outros atributos não carregam toda a diferença de risco entre os grupos. Com o sexo e o estado civil, os dois intervalos passam a incluir o zero e a AUC sobe de ${fmt(A['sem sexo e estado civil'].auc, 4)} para ${fmt(W.auc, 4)}. É o conflito conhecido entre não usar o atributo e ser calibrado por grupo: as duas propriedades não costumam valer juntas. Por idade, o modelo sem sexo fica calibrado nas três faixas (todos os intervalos incluem o zero). A escolha entre as duas versões é regulatória, não estatística.`;
  done('df');
}

// ---------------------------------------------------------------- #032
export async function initApproval() {
  const d = (await data()).p032, R = Object.fromEntries(d.rules.map(r => [r.rule, r]));
  const half = R['aceitar se p < 0,5'], bay = R['Bayes: aceitar se p < 1/6'], tun = R['limiar ajustado por CV interna'];
  const all = R['aprovar todos'], none = R['recusar todos'], S5 = d.prior_shift.find(s => s.pi === 0.05);
  set('ap', 'cost', `${fmt(half.cost, 2)} / ${fmt(bay.cost, 2)}`);
  set('ap', 'none', fmt(none.cost, 2));
  set('ap', 'tuned', `${sgn(tun.vs_bayes.mean, 3)} <small>IC ${ci(tun.vs_bayes.ci, 3)}</small>`);
  set('ap', 'shift', `${pct(S5.approval_sample, 0)} / ${pct(S5.approval_corrected, 0)}`);
  $('ap-kpi-note').textContent = `${fmt(d.n, 0)} créditos, ${pct(d.bad_rate, 0)} maus; ${d.features} variáveis no modelo. Custo em unidades da matriz da UCI (recusar um bom = 1). AUC fora da amostra: ${fmt(d.auc, 3)} (desvio entre dobras ${fmt(d.auc_sd, 3)}).`;

  const C = d.curve;
  chart($('ap-curve'), [{ x: C.t, y: C.cost, color: BLUE, width: 2, label: 'custo médio' }],
    { height: 300, xLabel: 'limiar de recusa (probabilidade de mau)', yLabel: 'custo por solicitante', xFmt: v => fmt(v, 2), yFmt: v => fmt(v, 2), yDomain: [0.4, 1.65],
      hlines: [{ y: all.cost, color: RED }, { y: none.cost, color: GREY }],
      vlines: [{ x: d.bayes_threshold, color: GREEN, label: '1/6 (Bayes)' }, { x: 0.5, color: AMBER, label: '0,5', dy: 12 }] });
  table('ap-rules', ['Regra', 'Custo por solicitante', 'Aprovação', 'Diferença para Bayes (IC 95 %)', 'p'],
    d.rules.map(r => [r.rule, `${fmt(r.cost, 3)} ± ${fmt(r.cost_sd, 3)}`, pct(r.approval, 0), r.vs_bayes ? `${sgn(r.vs_bayes.mean, 3)} ${ci(r.vs_bayes.ci, 3)}` : '—', r.vs_bayes ? (r.vs_bayes.p < 0.001 ? '< 0,001' : fmt(r.vs_bayes.p, 2)) : '—']));
  $('ap-rules-note').textContent = `O limiar de 0,5, que maximiza a acurácia, aprova ${pct(half.approval, 0)} dos pedidos e custa ${fmt(half.cost, 2)} por solicitante, mais que recusar todo mundo (${fmt(none.cost, 2)}). O limiar de Bayes, 1/6, sai direto da matriz de custos. Ele aprova ${pct(bay.approval, 0)} e custa ${fmt(bay.cost, 2)}, ${fmt(none.cost - bay.cost, 2)} a menos que recusar todos (IC ${ci(R['recusar todos'].vs_bayes.ci, 2)}). Ajustar o limiar por validação cruzada não ajuda: a mediana dos limiares escolhidos é ${fmt(d.threshold_tuned.median, 2)} (10 % a 90 % entre ${fmt(d.threshold_tuned.q10, 2)} e ${fmt(d.threshold_tuned.q90, 2)}), e o custo não muda de forma detectável. O limiar teórico funciona aqui porque as probabilidades fora da amostra estão calibradas (inclinação ${fmt(d.calibration.slope, 2)}, IC ${ci(d.calibration.slope_ci)}).`;

  table('ap-shift', ['Taxa de maus na carteira', 'Limiar corrigido', 'Aprovação com 1/6', 'Custo com 1/6', 'Aprovação corrigida', 'Custo corrigido', 'Aprovar todos', 'Recusar todos'],
    d.prior_shift.map(s => [pct(s.pi, 0) + (s.pi === 0.3 ? ' (amostra)' : ''), fmt(s.threshold, 2), pct(s.approval_sample, 0), fmt(s.cost_sample, 2), pct(s.approval_corrected, 0), fmt(s.cost_corrected, 2), fmt(s.cost_accept_all, 2), fmt(s.cost_reject_all, 2)]));
  const S10 = d.prior_shift.find(s => s.pi === 0.1);
  $('ap-shift-note').textContent = `A amostra tem 30 % de maus porque eles foram sobreamostrados; numa carteira real a taxa costuma ser bem menor. Se fosse 5 %, a regra de 1/6 calibrada na amostra continuaria recusando ${pct(1 - S5.approval_sample, 0)} dos pedidos e custaria ${fmt(S5.cost_sample, 2)} por solicitante, mais que aprovar todo mundo (${fmt(S5.cost_accept_all, 2)}). Com o limiar corrigido para a prevalência (${fmt(S5.threshold, 2)}), a aprovação sobe para ${pct(S5.approval_corrected, 0)} e o custo cai para ${fmt(S5.cost_corrected, 2)}. A 10 %, o limiar corrigido é ${fmt(S10.threshold, 2)} e o custo cai de ${fmt(S10.cost_sample, 2)} para ${fmt(S10.cost_corrected, 2)}. A matriz de custos sozinha não basta: o limiar depende também da taxa de maus de quem pede crédito.`;

  const G = d.age, ks = Object.keys(G);
  table('ap-age', ['Idade', 'Créditos', 'Taxa de maus', 'Probabilidade média prevista', 'Aprovação', 'Maus entre os aprovados'],
    ks.map(k => [k, fmt(G[k].n, 0), pct(G[k].bad_rate, 0), pct(G[k].mean_p, 0), pct(G[k].approval, 0), pct(G[k].bad_among_approved, 0)]));
  const y = G['menos de 25'], o = G['25 ou mais'];
  $('ap-age-note').textContent = `Quem tem menos de 25 anos é aprovado ${fmt(o.approval / y.approval, 1)} vezes menos (${pct(y.approval, 0)} contra ${pct(o.approval, 0)}). A diferença acompanha um risco observado maior (${pct(y.bad_rate, 0)} de maus contra ${pct(o.bad_rate, 0)}), mas os jovens aprovados ainda são mais arriscados que os outros aprovados (${pct(y.bad_among_approved, 0)} contra ${pct(o.bad_among_approved, 0)}). Igualar as taxas de aprovação aumentaria o custo. Com 149 jovens, todos esses números têm margem larga. Se a idade pode entrar no modelo é uma questão legal, que a estatística só ajuda a medir.`;
  done('ap');
}
