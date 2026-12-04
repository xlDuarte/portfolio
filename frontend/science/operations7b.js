// Phase 7b — network, kits and machining, shared by four pages:
// #010 disruption exposure (root "dr"), #060 spare-parts kit (root "kt"), #066 tool consumption (root "tl"),
// #096 setup parameters from a 2³ factorial (root "su").
import { $, table, chart, forest, el, text, clear, fmt, pct, getJSON, INK, SLATE, RULE, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/operations-7b.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.textContent = v; };
const int = v => fmt(v, 0);
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const toggle = (root, attr, fn) => document.querySelectorAll(`#${root} [data-${attr}]`).forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll(`#${root} [data-${attr}]`).forEach(o => o.setAttribute('aria-pressed', String(o === b)));
  fn(b.dataset[attr]);
}));

// ---------------------------------------------------------------- #010
const KIND = { Part: 'Peça', Manuf: 'Fabricação', Trans: 'Transporte', Dist: 'Distribuição', Retail: 'Demanda' };
const POLICY = { uniform: 'cobertura uniforme', demand_only: 'só nos estágios de demanda', lp: 'ótimo do LP' };

function network(svg, c, policy) {
  clear(svg);
  const W = 760, H = 420, pad = 26;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const xs = c.x, ys = c.y, mx = Math.max(...xs) || 1, my = Math.max(...ys) || 1;
  const X = v => pad + (v / mx) * (W - 2 * pad), Y = v => pad + 18 + (v / my) * (H - 2 * pad - 30);
  const loss = c.loss[policy], cov = c.cover[policy];
  const top = Math.max(...loss) || 1;
  c.edges.forEach(([a, b]) => el('line', { x1: X(xs[a]), y1: Y(ys[a]), x2: X(xs[b]), y2: Y(ys[b]), stroke: RULE, 'stroke-width': 1 }, svg));
  c.stages.forEach((s, i) => {
    const isDem = c.demand[i] > 0;
    const r = 3 + 6 * Math.sqrt(c.exposure[i]);
    const share = loss[i] / top;
    const fill = isDem ? GREY : share > 0.66 ? RED : share > 0.33 ? AMBER : share > 0.05 ? BLUE : '#c9d3e3';
    const g = el('g', {}, svg);
    if (cov[i] > 0.05) el('circle', { cx: X(xs[i]), cy: Y(ys[i]), r: r + 2.5, fill: 'none', stroke: GREEN, 'stroke-width': 1.6 }, g);
    el('circle', { cx: X(xs[i]), cy: Y(ys[i]), r, fill, stroke: '#fff', 'stroke-width': 0.6 }, g);
    el('title', {}, g).textContent = `${s} (${KIND[c.kind[i]] || c.kind[i]}): exposição ${pct(c.exposure[i], 0)}, ` +
      `perda esperada ${fmt(loss[i], 2)} dia de demanda, estoque ${fmt(cov[i], 1)} dia${isDem ? ', estágio de demanda' : ''}`;
  });
  text(svg, pad, 16, `Cadeia ${c.name}: cor = perda esperada se o estágio parar (${POLICY[policy]}); tamanho = exposição; anel verde = estágio com estoque`, { 'font-size': 11, fill: INK });
}

export async function initDisruption() {
  const d = (await data()).p010, S = d.summary;
  set('dr', 'red', pct(S.reduction_vs_uniform.median, 0));
  set('dr', 'hidden', `${int(S.top_exposure_low_spend)} de ${int(S.top_exposure)}`);
  set('dr', 'rho', fmt(S.rho_median, 2));
  set('dr', 'check', `${int(d.verify.exact)} de ${int(d.verify.pairs)} pares`);
  $('dr-kpi-note').textContent = `${d.totals.chains} cadeias reais de empresas americanas (Willems, 2008): ${int(d.totals.stages)} estágios e ${int(d.totals.arcs)} ligações, com tempos de processo, custos e demanda média. Hipóteses: o tempo de recuperação de um estágio parado é lognormal com mediana de ${fmt(d.hypotheses.R_median_days, 0)} dias, e o orçamento de estoque vale ${fmt(d.hypotheses.budget_cover_days, 0)} dias do fluxo de cada estágio. Perda em dias de demanda da cadeia inteira, em valor, por parada, na média dos estágios que podem parar.`;

  let chain = document.querySelector('#dr [data-chain][aria-pressed="true"]').dataset.chain, policy = 'uniform';
  const draw = () => {
    const c = d.showcase[chain];
    network($('dr-net'), c, policy);
    const idx = c.stages.map((_, i) => i).filter(i => c.demand[i] === 0).sort((a, b) => c.loss.uniform[b] - c.loss.uniform[a]).slice(0, 6);
    table('dr-top', ['Estágio', 'Tipo', 'Exposição', 'Fatia do gasto', 'Perda: uniforme', 'Perda: só demanda', 'Perda: ótimo'],
      idx.map(i => [c.stages[i].replace(/_/g, ' '), KIND[c.kind[i]] || c.kind[i], pct(c.exposure[i], 0), pct(c.spend_share[i], 1),
        fmt(c.loss.uniform[i], 2), fmt(c.loss.demand_only[i], 2), fmt(c.loss.lp[i], 2)]));
  };
  draw();
  toggle('dr', 'chain', v => { chain = v; draw(); });
  toggle('dr', 'policy', v => { policy = v; draw(); });

  const lp = d.chains.filter(c => c.loss);
  table('dr-alloc', ['Cadeia', 'Estágios', 'Uniforme', 'Só demanda', 'Ótimo [limite inferior]', 'Valor do ótimo na demanda'],
    lp.map(c => [c.name, int(c.n), fmt(c.loss.uniform, 2), fmt(c.loss.demand_only, 2),
      `${fmt(c.loss.lp, 2)} <small>[${fmt(c.loss.lp_lower, 2)}]</small>`, pct(c.lp_share_demand_stages, 0)]));
  const sens = lp.filter(c => c.sensitivity);
  const med = a => { const s = [...a].sort((x, y) => x - y), m = (s.length - 1) / 2; return (s[Math.floor(m)] + s[Math.ceil(m)]) / 2; };
  const row = k => {
    const get = c => (k === '14' ? c.loss : c.sensitivity[k]);
    return [`${k} dias`, pct(med(sens.map(c => 1 - get(c).lp / get(c).uniform)), 0), pct(med(sens.map(c => 1 - get(c).lp / get(c).demand_only)), 0)];
  };
  table('dr-sens', ['Mediana do tempo de recuperação', 'Redução do ótimo sobre o uniforme', 'Redução do ótimo sobre só demanda'], ['7', '14', '30'].map(row));
  const dOnly = med(lp.map(c => 1 - c.loss.demand_only / c.loss.uniform));
  $('dr-alloc-note').textContent = `Pôr todo o orçamento nos estágios de demanda já corta a perda em ${pct(dOnly, 0)} na mediana. O ótimo corta a perda esperada em ${pct(S.reduction_vs_uniform.median, 0)} na mediana sobre a cobertura uniforme (de ${pct(S.reduction_vs_uniform.min, 0)} a ${pct(S.reduction_vs_uniform.max, 0)}) e em ${pct(S.reduction_vs_demand_only.median, 0)} sobre pôr tudo nos estágios de demanda (até ${pct(S.reduction_vs_demand_only.max, 0)}). O limite inferior do LP e a perda exata da solução ficam a no máximo ${pct(S.lp_gap_max, 1)} um do outro, então o ótimo verdadeiro está entre os dois. As ${d.chains.length - S.lp_chains} cadeias com mais de ${int(S.lp_max_stages)} estágios ficam fora desta conta.`;

  const rc = d.chains.filter(c => c.rho_spend_exposure !== undefined);
  chart($('dr-rho'), [{ x: rc.map(c => Math.log10(c.n)), y: rc.map(c => c.rho_spend_exposure), color: BLUE, dots: true, r: 3.5, opacity: 0.8, label: 'cadeia' }],
    { height: 260, xLabel: 'estágios da cadeia', yLabel: 'Spearman gasto × exposição', yDomain: [-0.6, 1], xDomain: [0.8, 3.4],
      xFmt: v => fmt(10 ** v, 0), yFmt: v => fmt(v, 1), hlines: [{ y: 0, color: SLATE }], legend: false });
  $('dr-rho-note').textContent = `Gasto anual de um estágio = custo agregado × fluxo. Mediana da correlação de postos: ${fmt(S.rho_median, 2)}; em ${S.rho_negative_chains} das ${S.rho_chains} cadeias ela é negativa. Dos ${int(S.top_exposure)} estágios no decil mais exposto de sua cadeia (empates incluídos), ${int(S.top_exposure_low_spend)} estão na metade de menor gasto: quem prioriza fornecedores pela fatura não os vê.`;

  const v = d.verify;
  table('dr-verify', ['Cadeia', 'Estágios', 'Pares estágio parado × demanda', 'Iguais à fórmula', 'Dias de falta sem parada'],
    Object.entries(v.chains).map(([k, c]) => [k, int(c.stages), int(c.pairs), int(c.exact), int(c.steady_state_short_days)]));
  done('dr');
}

// ---------------------------------------------------------------- #060
export async function initKit() {
  const d = (await data()).p060, F = d.fill, i1 = d.capacities.indexOf(1000);
  set('kt', 'fill', `${pct(F.greedy_12[i1], 1)} × ${pct(F.heuristic_12[i1], 1)}`);
  set('kt', 'diff', `+${fmt(100 * d.boot_1000.diff, 1)} p.p. [${fmt(100 * d.boot_1000.lo, 1)}; ${fmt(100 * d.boot_1000.hi, 1)}]`);
  set('kt', 'drift', `${int(d.demand_per_month.train_all)} → ${int(d.demand_per_month.test)}`);
  set('kt', 'dp', `${d.dp_check.instances} de ${d.dp_check.instances}`);
  $('kt-kpi-note').textContent = `${int(d.n_parts)} peças automotivas reais; o kit é montado com os ${d.months[0]} meses de treino e julgado nos ${d.months[1]} meses seguintes, repondo o kit a cada mês. Fill rate = unidades atendidas pelo kit ÷ demanda total do mês. A demanda média do conjunto caiu de ${int(d.demand_per_month.train_all)} unidades por mês no treino inteiro para ${int(d.demand_per_month.train_last12)} nos últimos 12 meses do treino e ${int(d.demand_per_month.test)} no teste.`;
  chart($('kt-curve'), [
    { x: d.capacities, y: F.expected_12, color: GREY, width: 1.4, dash: '5 3', label: 'previsto pelo modelo (12 meses)' },
    { x: d.capacities, y: F.greedy_12, color: BLUE, width: 2.2, label: 'marginal, 12 meses' },
    { x: d.capacities, y: F.greedy_39, color: RED, width: 1.8, label: 'marginal, 39 meses' },
    { x: d.capacities, y: F.heuristic_12, color: AMBER, width: 1.8, label: 'mais vendidas na média' },
  ], { height: 300, xLabel: 'capacidade do kit (unidades)', yLabel: 'fill rate no teste', xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 0.8] });
  table('kt-table', ['Capacidade', 'Marginal, 12 meses', 'Marginal, 39 meses', 'Mais vendidas', 'Previsto', 'Peças no kit: marginal / mais vendidas'],
    d.capacities.map((c, i) => [int(c), pct(F.greedy_12[i], 1), pct(F.greedy_39[i], 1), pct(F.heuristic_12[i], 1), pct(F.expected_12[i], 1),
      `${int(d.parts_in_kit.greedy_12[i])} / ${int(d.parts_in_kit.heuristic_12[i])}`]));
  done('kt');
}

// ---------------------------------------------------------------- #066
const MAT = { 1: 'material 1 (ferro fundido)', 2: 'material 2 (aço)' };

export async function initTools() {
  const all = await data(), d = all.p066;
  const draw = crit => {
    const D = d.criteria[crit], T = D.taylor;
    set('tl', 'b', `${fmt(T.b, 2)} [${fmt(T.b_ci[0], 2)}; ${fmt(T.b_ci[1], 2)}]`);
    set('tl', 'a', `${fmt(T.a, 2)} [${fmt(T.a_ci[0], 2)}; ${fmt(T.a_ci[1], 2)}]`);
    set('tl', 'mat', `${fmt(T.material_ratio, 2)} [${fmt(T.material_ratio_ci[0], 2)}; ${fmt(T.material_ratio_ci[1], 2)}]`);
    const series = d.curves.filter(c => c.t.length).map(c => ({ x: c.t, y: c.iso, color: c.material === 1 ? BLUE : RED, width: 1.3 }));
    const dots = d.curves.filter(c => c.t.length).map(c => ({ x: c.t, y: c.vb, color: c.material === 1 ? BLUE : RED, dots: true, r: 1.8, opacity: 0.45 }));
    series[0].label = MAT[1]; series[series.findIndex((_, i) => d.curves.filter(c => c.t.length)[i].material === 2)].label = MAT[2];
    chart($('tl-wear'), [...dots, ...series], { height: 320, xLabel: 'tempo de corte acumulado (min)', yLabel: 'desgaste de flanco VB (mm)',
      xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 2), yDomain: [0, 1.0], hlines: [{ y: +crit, color: INK, dash: '4 3' }] });
    table('tl-lives', ['Caso', 'Profundidade (mm)', 'Avanço', 'Material', `Vida até VB = ${fmt(+crit, 2)} mm (min)`],
      D.lives.map(l => [int(l.case), fmt(l.DOC, 2), fmt(l.feed, 2), int(l.material), l.life === null ? 'sem leitura' : fmt(l.life, 1)]));
  };
  let crit = Object.keys(d.criteria)[0];
  draw(crit);
  toggle('tl', 'crit', v => draw(v));
  const C = d.consumption;
  set('tl', 'rop', `${int(C[0].poisson_rop95)} × ${int(C[0].layers.workload.rop95)}`);
  table('tl-cons', ['Fonte de incerteza incluída', ...C.map(c => `${c.scenario.label}: média / desvio / ponto de pedido 95 %`)], [
    ['Só a dispersão da vida (renovação)', ...C.map(c => `${fmt(c.layers.scatter.mean_lt, 1)} / ${fmt(c.layers.scatter.sd_lt, 1)} / ${int(c.layers.scatter.rop95)}`)],
    ['+ incerteza da equação de Taylor', ...C.map(c => `${fmt(c.layers.parameter.mean_lt, 1)} / ${fmt(c.layers.parameter.sd_lt, 1)} / ${int(c.layers.parameter.rop95)}`)],
    ['+ variação da carga semanal (CV 20 %)', ...C.map(c => `${fmt(c.layers.workload.mean_lt, 1)} / ${fmt(c.layers.workload.sd_lt, 1)} / ${int(c.layers.workload.rop95)}`)],
    ['Regra Poisson na mesma média', ...C.map(c => `${fmt(c.layers.scatter.mean_lt, 1)} / ${fmt(Math.sqrt(c.layers.scatter.mean_lt), 1)} / ${int(c.poisson_rop95)}`)],
  ]);
  $('tl-cons-note').textContent = C.map(c => `${c.scenario.label}: ${MAT[c.scenario.material]}, profundidade ${fmt(c.scenario.DOC, 2)} mm, avanço ${fmt(c.scenario.feed, 2)}, ${int(c.scenario.minutes_week)} min de corte por semana, prazo de ${c.scenario.lead_weeks} semanas; vida mediana prevista ${fmt(c.median_life, 1)} min`).join('. ') + '.';
  done('tl');
}

// ---------------------------------------------------------------- #096
const TERM = { I: 'Média geral', A: 'Profundidade', B: 'Avanço', C: 'Material', AB: 'Profundidade × avanço', AC: 'Profundidade × material', BC: 'Avanço × material', ABC: 'Tripla' };

export async function initSetup() {
  const d = (await data()).p066;
  const draw = crit => {
    const D = d.criteria[crit], E = D.effects;
    const rows = E.terms.map((t, i) => ({ t, i })).filter(r => r.t !== 'I').map(({ t, i }) => ({
      label: TERM[t], mean: 2 * E.beta[i], lo: 2 * E.lo[i], hi: 2 * E.hi[i], color: E.p[i] < 0.05 ? RED : SLATE }));
    forest($('su-effects'), rows, { xLabel: 'efeito no log da vida (nível alto − nível baixo)', d: 2, left: 170 });
    table('su-anova', ['Termo', 'Efeito no log da vida', 'Vida multiplicada por', 'IC 95 %', 'p'],
      E.terms.map((t, i) => [t, i]).filter(([t]) => t !== 'I').map(([t, i]) => [TERM[t], fmt(2 * E.beta[i], 3), fmt(Math.exp(2 * E.beta[i]), 2),
        `[${fmt(Math.exp(2 * E.lo[i]), 2)}; ${fmt(Math.exp(2 * E.hi[i]), 2)}]`, E.p[i] < 0.001 ? '< 0,001' : fmt(E.p[i], 3)]));
    table('su-cells', ['Material', 'Profundidade (mm)', 'Avanço', 'Vida (min) [IC 95 %]', 'Volume por aresta [IC 95 %]', 'P(melhor no material)'],
      D.cells.map(c => [String(c.material), fmt(c.DOC, 2), fmt(c.feed, 2), `${fmt(c.life, 1)} <small>[${fmt(c.life_lo, 1)}; ${fmt(c.life_hi, 1)}]</small>`,
        `${fmt(c.volume, 1)} <small>[${fmt(c.volume_lo, 1)}; ${fmt(c.volume_hi, 1)}]</small>`, c.p_best >= 0.5 ? `<strong>${pct(c.p_best, 0)}</strong>` : pct(c.p_best, 0)]));
    const best = m => D.cells.filter(c => c.material === m).sort((a, b) => b.p_best - a.p_best)[0];
    const b1 = best(1), b2 = best(2);
    set('su', 'best', `${fmt(b1.DOC, 2)} mm × ${fmt(b1.feed, 2)}`);
    set('su', 'pbest', `${pct(b1.p_best, 0)} e ${pct(b2.p_best, 0)}`);
    const iB = E.terms.indexOf('B');
    set('su', 'feed', E.p[iB] < 0.001 ? '< 0,001' : fmt(E.p[iB], 3));
    set('su', 'runs', `${int(D.runs_for_b_halfwidth['0.1'])} corridas`);
    $('su-kpi-note').textContent = `${d.n_cases} casos e ${d.n_runs} corridas reais de fresamento de face (Agogino e Goebel, 2007): profundidade 0,75 ou 1,5 mm, avanço 0,25 ou 0,5, dois materiais, cada combinação duas vezes; o caso 6 não tem leitura de desgaste, então uma célula tem uma réplica só. Vida até VB = ${fmt(+crit, 2)} mm. ${E.n} vidas, ${E.dof} graus de liberdade de erro puro, desvio residual de ${fmt(E.sigma, 3)} no log da vida.`;
  };
  let crit = Object.keys(d.criteria)[0];
  draw(crit);
  toggle('su', 'crit', v => draw(v));
  done('su');
}
