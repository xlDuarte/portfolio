// Phase 7a — inventory and queues, shared by five pages:
// #002 intermittent demand (root "ip"), #094 (s, S) policy (root "sq"), #019 lead times (root "lt"),
// #013 staffing by hour (root "dk"), #067 occupancy forecast and G/G/c (root "oc").
import { $, table, chart, el, text, clear, fmt, pct, getJSON, INK, SLATE, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/operations.json';
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.textContent = v; };
let cache;
const data = () => (cache ||= getJSON(URL));
const int = v => fmt(v, 0);
const ci = (a, d = 1) => `<small>[${fmt(a[1], d)}; ${fmt(a[2], d)}]</small>`;
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const MCOL = { normal: RED, nbinom: AMBER, empirical: BLUE };
const MNAME = { normal: 'Normal (fórmula de livro)', nbinom: 'Binomial negativa', empirical: 'Empírica (somas do treino)' };

// ---------------------------------------------------------------- #002
export async function initIntermittent() {
  const d = (await data()).p002, cl = d.classes;
  const slow = (cl.intermittent + cl.lumpy) / d.n;
  const i90 = d.targets.indexOf(0.9);
  set('ip', 'n', int(d.n));
  set('ip', 'slow', pct(slow, 0));
  set('ip', 'zero', pct(d.share_zero_test, 0));
  set('ip', 'csl', `${pct(d.levels.normal.csl[d.targets.indexOf(0.8)], 0)} com alvo de 80 %`);
  $('ip-kpi-note').textContent = `Peças com histórico completo e ao menos duas demandas nos ${d.months[0]} meses de treino (jan/1998 a mar/2001); teste nos ${d.months[1]} meses seguintes, nunca usados no ajuste. Mediana da demanda: ${fmt(d.mean_demand_median, 2)} unidade por mês. Classes SBC: ${cl.intermittent} intermitentes, ${cl.lumpy} irregulares (lumpy), ${cl.smooth} suaves, ${cl.erratic} erráticas.`;

  chart($('ip-scatter'), [{ x: d.scatter.adi, y: d.scatter.cv2, color: BLUE, dots: true, r: 2, opacity: 0.35, label: 'peça (amostra de 700)' }],
    { height: 300, xLabel: 'ADI: intervalo médio entre demandas (meses)', yLabel: 'CV² do tamanho da demanda', xDomain: [1, 20], yDomain: [0, 3],
      xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 1), vlines: [{ x: d.cut.adi, color: RED, label: 'ADI = 1,32' }], hlines: [{ y: d.cut.cv2, color: RED }] });

  const e = d.example, n = e.y.length, xs = [...Array(n).keys()];
  chart($('ip-example'), [
    { x: xs, y: e.y, color: INK, dots: true, r: 3, opacity: 0.9, label: 'vendas reais' },
    { x: xs, y: e.fit.SES, color: GREY, width: 1.4, dash: '4 3', label: 'SES' },
    { x: xs, y: e.fit.SBA, color: BLUE, width: 1.8, label: 'SBA' },
    { x: xs, y: e.fit.TSB, color: GREEN, width: 1.8, label: 'TSB' },
  ], { height: 280, xLabel: 'mês (0 = jan/1998)', yLabel: 'unidades', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: e.train - 0.5, color: SLATE, label: 'início do teste' }] });

  const A = d.accuracy, order = ['SES', 'Croston', 'SBA', 'TSB', 'Zero'];
  table('ip-acc', ['Método', 'sMAE', 'sME (viés)', 'sMSE'], order.map(k => [k === 'Zero' ? 'Previsão zero' : k, fmt(A[k].sMAE, 3), fmt(Math.abs(A[k].sME) < 5e-4 ? 0 : A[k].sME, 3), fmt(A[k].sMSE, 2)]));

  chart($('ip-frontier'), Object.keys(MCOL).map(k => ({ x: d.levels[k].on_hand, y: d.levels[k].fill, color: MCOL[k], width: 2, label: MNAME[k] })),
    { height: 300, xLabel: 'estoque médio em mão por peça (unidades)', yLabel: 'fill rate realizado no teste', xFmt: v => fmt(v, 1), yFmt: v => pct(v, 0) });

  const pick = [0.8, 0.9, 0.95, 0.99].map(p => d.targets.indexOf(p));
  table('ip-levels', ['Alvo de serviço por ciclo', ...Object.keys(MCOL).map(k => `${MNAME[k]}: serviço / fill / estoque`)],
    pick.map(i => [pct(d.targets[i], 0), ...Object.keys(MCOL).map(k => `${pct(d.levels[k].csl[i], 1)} / ${pct(d.levels[k].fill[i], 1)} / ${fmt(d.levels[k].on_hand[i], 2)}`)]));
  const N = d.levels.normal, E = d.levels.empirical;
  $('ip-levels-note').textContent = `Com alvo de 90 %, a fórmula normal entrega ${pct(N.csl[i90], 1)} de serviço por ciclo com ${fmt(N.on_hand[i90], 2)} unidades em mão por peça; a regra empírica entrega ${pct(E.csl[i90], 1)} com ${fmt(E.on_hand[i90], 2)}. A fórmula normal sobe o nível de reposição com o desvio dos erros e arredonda para cima: com médias abaixo de uma unidade por mês, isso compra serviço acima do pedido.`;
  done('ip');
}

// ---------------------------------------------------------------- #094
function heat(svg, s, S, cost, best) {
  clear(svg);
  const W = 760, l = 70, t = 34, cw = (W - l - 20) / S.length, rh = 20, H = t + s.length * rh + 44;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const vals = cost.flat().filter(v => v !== null), lo = Math.min(...vals), hi = Math.min(Math.max(...vals), lo * 2.2);
  text(svg, l, 18, 'Custo médio por período de cada (s, S); mais claro = mais barato, quadro = ótimo', { 'font-size': 11, fill: INK });
  s.forEach((si, i) => {
    text(svg, l - 8, t + i * rh + 14, `s = ${si}`, { 'text-anchor': 'end', 'font-size': 10.5, fill: SLATE });
    S.forEach((Sj, j) => {
      const v = cost[i][j];
      if (v === null) return;
      const k = Math.min(1, (v - lo) / (hi - lo));
      el('rect', { x: l + j * cw, y: t + i * rh, width: cw - 1, height: rh - 1, fill: BLUE, opacity: (0.08 + 0.85 * k).toFixed(3) }, svg);
      if (si === best.s && Sj === best.S) el('rect', { x: l + j * cw, y: t + i * rh, width: cw - 1, height: rh - 1, fill: 'none', stroke: RED, 'stroke-width': 2.2 }, svg);
    });
  });
  S.forEach((Sj, j) => text(svg, l + j * cw + cw / 2, t + s.length * rh + 16, String(Sj), { 'text-anchor': 'middle', 'font-size': 10.5, fill: SLATE }));
  text(svg, l + (W - l - 20) / 2, t + s.length * rh + 34, 'S (nível até onde se pede)', { 'text-anchor': 'middle', 'font-size': 11, fill: SLATE });
}

export async function initSS() {
  const d = (await data()).p094, v = d.verify, R = d.by_K['10'];
  set('sq', 'book', pct(R.textbook.saving_vs_nb[1], 0));
  set('sq', 'base', pct(R.base.saving_vs_nb[1], 0));
  set('sq', 'gap', `${pct(R.sS_nb.real / R.sS_nb.pred - 1, 0)}`);
  set('sq', 'check', `${fmt(v.renewal.cost, 4)} = ${fmt(v.value_iteration.gain, 4)}`);
  $('sq-kpi-note').textContent = `Custos hipotéticos por unidade e mês: manter h = ${fmt(d.h, 0)}, falta (pedido em atraso) b = ${fmt(d.b, 0)}, pedido K = 10; prazo de entrega ${d.L} mês. Economia da política ótima sobre a regra de livro: ${pct(R.textbook.saving_vs_nb[1], 1)}, intervalo de 95 % de ${pct(R.textbook.saving_vs_nb[0], 1)} a ${pct(R.textbook.saving_vs_nb[2], 1)} (bootstrap pareado sobre as peças).`;
  table('sq-verify', ['Método', 'Política', 'Custo médio por período'], [
    ['Fórmula de renovação, busca exaustiva', `(${v.renewal.s}, ${v.renewal.S})`, fmt(v.renewal.cost, 4)],
    ['Iteração de valor relativa (MDP)', `(${v.value_iteration.s}, ${v.value_iteration.S.join(', ')})`, fmt(v.value_iteration.gain, 4)],
    [`Simulação, ${int(v.simulation.periods)} períodos`, `(${v.renewal.s}, ${v.renewal.S})`, `${fmt(v.simulation.mean, 3)} ± ${fmt(v.simulation.ci95, 3)}`],
  ]);
  heat($('sq-heat'), v.surface.s, v.surface.S, v.surface.cost, v.renewal);
  const order = ['sS_nb', 'sS_emp', 'base', 'textbook'];
  table('sq-policies', ['Política', 'Custo previsto pelo modelo', 'Custo realizado na demanda real', 'Fill rate', 'Pedidos por peça em 12 meses', 'Economia da ótima sobre ela'],
    order.map(k => [R[k].name, fmt(R[k].pred, 2), fmt(R[k].real, 2), pct(R[k].fill, 1), fmt(R[k].orders, 2),
      R[k].saving_vs_nb ? `${pct(R[k].saving_vs_nb[1], 1)} <small>[${pct(R[k].saving_vs_nb[0], 1)}; ${pct(R[k].saving_vs_nb[2], 1)}]</small>` : '—']));
  table('sq-k', ['Custo do pedido K', ...order.map(k => R[k].name)],
    Object.entries(d.by_K).map(([K, rows]) => [K, ...order.map(k => fmt(rows[k].real, 2))]));
  done('sq');
}

// ---------------------------------------------------------------- #019
export async function initLeadTime() {
  const d = (await data()).p019, S = d.segments, A = S['Peças automotivas'], T = S['Todos os pedidos'], c = d.censoring;
  set('lt', 'q95', `${fmt(A.empirical['0.95'][0], 1)} dias`);
  set('lt', 'ontime', pct(A.on_time, 1));
  set('lt', 'oot', pct(T.oot.coverage_2018['empírico'], 1));
  set('lt', 'cens', `+${fmt(c.q95_km - c.q95_delivered, 1)} dias`);
  $('lt-kpi-note').textContent = `${int(d.auto_orders)} pedidos entregues com ao menos um item da categoria automotivo, entre ${int(T.n)} pedidos entregues de jan/2017 a ago/2018. Lead time = da compra à entrega ao cliente. Quantil de 95 % das peças com intervalo de 95 % de ${fmt(A.empirical['0.95'][1], 1)} a ${fmt(A.empirical['0.95'][2], 1)} dias (estatísticas de ordem).`;
  const g = d.curves.grid;
  chart($('lt-cdf'), [
    { x: g, y: d.curves.ecdf_all, color: GREY, width: 1.4, dash: '4 3', label: 'todos os pedidos' },
    { x: g, y: d.curves.ecdf_auto, color: INK, width: 2.2, label: 'peças automotivas (real)' },
    { x: g, y: d.curves.cdf_lognormal, color: BLUE, width: 1.6, label: 'lognormal' },
    { x: g, y: d.curves.cdf_gamma, color: AMBER, width: 1.6, label: 'gama' },
  ], { height: 300, xLabel: 'dias da compra à entrega', yLabel: 'fração entregue', xDomain: [0, 60], yDomain: [0, 1], xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0),
    hlines: [{ y: 0.95, color: RED, label: '95 %' }] });
  table('lt-seg', ['Segmento', 'Pedidos', 'Menor AIC', 'ΔAIC gama', 'ΔAIC Weibull', 'Quantil 95 % real', 'Lognormal', 'Gama', 'Entregue até a data prometida'],
    Object.entries(S).map(([k, v]) => [k, int(v.n), v.best, fmt(v.models.gamma.d_aic, 0), fmt(v.models.Weibull.d_aic, 0),
      `${fmt(v.empirical['0.95'][0], 1)} ${ci(v.empirical['0.95'])}`, fmt(v.models.lognormal.q95, 1), fmt(v.models.gamma.q95, 1), pct(v.on_time, 1)]));
  table('lt-oot', ['Segmento', 'SLA de 95 % fixado em 2017 (dias): empírico / lognormal / gama', 'Cobertura em 2018: empírico / lognormal / gama'],
    Object.entries(S).map(([k, v]) => [k, `${fmt(v.oot.sla['empírico'], 1)} / ${fmt(v.oot.sla.lognormal, 1)} / ${fmt(v.oot.sla.gamma, 1)}`,
      `${pct(v.oot.coverage_2018['empírico'], 1)} / ${pct(v.oot.coverage_2018.lognormal, 1)} / ${pct(v.oot.coverage_2018.gamma, 1)}`]));
  const st = d.stages;
  table('lt-stages', ['Etapa', 'Todos: mediana / média / p90', 'Peças: mediana / média / p90'],
    [['approval', 'Aprovação do pagamento'], ['handling', 'Separação até a transportadora'], ['transit', 'Transporte até o cliente']].map(([k, name]) =>
      [name, ...['Todos os pedidos', 'Peças automotivas'].map(s => `${fmt(st[s][k].median, 1)} / ${fmt(st[s][k].mean, 1)} / ${fmt(st[s][k].p90, 1)}`)]));
  $('lt-stages-note').textContent = `O transporte responde pela maior parte do prazo. A correlação de postos entre separação e transporte é ${fmt(st['Peças automotivas'].corr_handling_transit, 2)} nas peças: separar mais rápido não encurta a viagem, e as duas etapas podem ser tratadas como independentes ao somar quantis por simulação.`;
  const q = d.quality;
  $('lt-quality').textContent = `${int(q.orders_in_window)} pedidos na janela; ${int(q.negative_marked_missing.handling)} com a data de entrega à transportadora anterior à aprovação e ${int(q.negative_marked_missing.transit)} com a entrega ao cliente anterior à transportadora foram marcados como faltantes nessas etapas; ${int(q.delivered_without_date)} pedidos "entregues" sem data de entrega ficaram de fora.`;
  $('lt-cens').textContent = `${int(c.censored)} pedidos despachados nunca aparecem como entregues até ${c.snapshot.split('-').reverse().join('/')}. Tratados como censurados (ainda a caminho), o estimador de Kaplan–Meier leva o quantil de 95 % de ${fmt(c.q95_delivered, 1)} para ${fmt(c.q95_km, 1)} dias, e o de 99 % deixa de ser identificável. Parte desses pedidos provavelmente se perdeu ou não teve a entrega registrada; os dois números são os limites da incerteza que a censura cria.`;
  done('lt');
}

// ---------------------------------------------------------------- #013
export async function initDocks() {
  const d = (await data()).p013, St = d.staffing, C = St['Constante no pico'], H = St['Hora a hora (SIPP)'];
  set('dk', 'disp', fmt(d.dispersion_after_level, 2));
  set('dk', 'hours', pct(1 - H.staff_hours_per_week / C.staff_hours_per_week, 0));
  set('dk', 'within', pct(H.within15, 1));
  set('dk', 'below', `${H.hours_below_target} de 168`);
  $('dk-kpi-note').textContent = `Chegadas reais: horários de compra de ${int(d.replay.orders)} pedidos da Olist (${d.replay.weeks}), tratados como a entrada de um único centro de distribuição. Tempo de manuseio por pedido hipotético: lognormal com média de ${fmt(60 / d.mu_per_hour, 0)} min e CV² = ${fmt(d.service_scv, 1)}. Meta: ${pct(1 - d.target.alpha, 0)} dos pedidos começam a ser atendidos em até ${d.target.minutes} min, em cada hora.`;
  const hrs = [...Array(168).keys()];
  chart($('dk-profile'), [
    { x: hrs, y: d.plan.lam, color: INK, width: 1.4, label: 'pedidos por hora (média das 8 semanas de planejamento)' },
    { x: hrs, y: d.plan.sipp.map(c => c * d.mu_per_hour), color: BLUE, width: 1.8, label: 'capacidade escalada (servidores × 5/h)' },
  ], { height: 300, xLabel: 'hora da semana (0 = segunda 0 h)', yLabel: 'pedidos por hora', xDomain: [0, 167], xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [1, 2, 3, 4, 5, 6].map(k => ({ x: 24 * k, color: GREY, dash: '2 4' })) });
  table('dk-verify', ['Servidores', 'λ (por hora)', 'ρ', 'Espera média simulada (min)', 'Erlang C (min)', 'P(esperar) simulada / teórica', 'L medido / λW'],
    d.verify.map(v => [String(v.c), fmt(v.lam, 0), fmt(v.rho, 2), `${fmt(v.wq_sim, 1)} ± ${fmt(v.wq_ci, 1)}`, fmt(v.wq_th, 1), `${fmt(v.pw_sim, 3)} / ${fmt(v.pw_th, 3)}`, `${fmt(v.L, 3)} / ${fmt(v.lamW, 3)}`]));
  table('dk-staff', ['Escala', 'Servidor-horas por semana', 'Atendidos em até 15 min', 'Espera média (min)', 'Espera p95 (min)', 'Pior hora da semana', 'Horas abaixo da meta'],
    Object.entries(St).map(([k, v]) => [k, int(v.staff_hours_per_week), pct(v.within15, 1), fmt(v.mean_wait, 1), fmt(v.p95_wait, 1), pct(v.worst_hour_within15, 0), String(v.hours_below_target)]));
  $('dk-disp').textContent = `Num processo de Poisson a variância da contagem horária é igual à média. Nos dados, a mediana da razão variância/média por hora da semana é ${fmt(d.dispersion_raw_median, 2)}; descontando o nível de cada uma das ${d.weeks} semanas, ainda sobra ${fmt(d.dispersion_after_level, 2)}. As chegadas vêm em rajadas, e o Erlang C, que supõe Poisson, promete menos espera do que a fila real tem: é uma das razões de a escala hora a hora falhar em algumas horas.`;
  done('dk');
}

// ---------------------------------------------------------------- #067
export async function initOccupancy() {
  const d = (await data()).p067, F = d.forecast, M = F.model, N = F.naive, C = d.capacity;
  set('oc', 'mape', pct(M.mape, 1));
  set('oc', 'naive', pct(N.mape, 1));
  set('oc', 'cov', pct(M.cov80, 0));
  set('oc', 'cap', pct(C.q90.share_ok, 0));
  $('oc-kpi-note').textContent = `Pedidos diários reais da Olist. Previsões de 1 a 14 dias a partir de ${M.origins} origens semanais entre ${d.test[0].split('-').reverse().join('/')} e ${d.test[1].split('-').reverse().join('/')}; as faixas usam os erros por horizonte de ${d.train_origins} origens anteriores. Erro percentual da mediana: modelo contra repetir a semana anterior.`;
  const P = M.paths, act = [], med = [], lo = [], hi = [], xs = [];
  P.forEach(p => p.days.slice(0, 7).forEach((_, j) => { xs.push(xs.length); act.push(p.act[j]); med.push(p.med[j]); lo.push(p.lo80[j]); hi.push(p.hi80[j]); }));
  chart($('oc-fc'), [
    { x: xs, y: med, color: BLUE, width: 1.8, label: 'mediana prevista (1 a 7 dias à frente)', band: { lo, hi } },
    { x: xs, y: act, color: INK, width: 1.2, label: 'pedidos reais' },
  ], { height: 300, xLabel: `dias desde ${P[0].days[0].split('-').reverse().join('/')}`, yLabel: 'pedidos por dia', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0) });
  table('oc-metrics', ['Previsão', 'Erro percentual médio', 'Cobertura da faixa de 80 %', 'Cobertura da faixa de 95 %', 'CRPS (pedidos)'],
    [['Nível móvel + dia da semana', M], ['Mesma semana anterior', N]].map(([k, v]) => [k, pct(v.mape, 1), pct(v.cov80, 1), pct(v.cov95, 1), fmt(v.crps, 1)]));
  table('oc-ac', ['c', 'ρ', 'cₐ²', 'cₛ²', 'Espera simulada (min)', 'Allen–Cunneen (min)', 'Erro da aproximação'],
    d.ac_grid.map(g => [String(g.c), fmt(g.rho, 1), fmt(g.ca2, 1), fmt(g.cs2, 1), `${fmt(g.sim, 2)} ± ${fmt(g.ci, 2)}`, fmt(g.ac, 2), Math.abs(g.err) < 0.005 ? '0 %' : `${g.err > 0 ? '+' : '−'}${pct(Math.abs(g.err), 0)}`]));
  table('oc-cap', ['Planejar pela', 'Dias com ocupação ≤ 85 %', 'Servidor-dias', 'Ocupação no p95 dos dias'],
    [['mediana da previsão', C.median], ['quantil de 90 % da previsão', C.q90]].map(([k, v]) => [k, pct(v.share_ok, 1), int(v.server_days), pct(v.rho_p95, 0)]));
  $('oc-cap-note').textContent = `Hub hipotético de ${fmt(C.hours, 0)} h por dia e 12 min por pedido. Planejar pela mediana economiza ${pct(1 - C.median.server_days / C.q90.server_days, 0)} dos servidor-dias, mas deixa ${pct(1 - C.median.share_ok, 0)} dos dias acima de 85 % de ocupação, faixa em que a espera de uma fila cresce rápido. O quantil de 90 % cumpre a meta de 90 % dos dias mesmo com faixas de previsão mais estreitas que o nominal.`;
  done('oc');
}
