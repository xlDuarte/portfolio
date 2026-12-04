// Phase 7c — setup, delay causes and routes, shared by three pages:
// #016 pit stops as SMED (root "ps"), #020 root causes and competing risks of flight delays (root "fd"),
// #059 multicriteria route choice (root "rt").
import { $, table, chart, bars, fmt, pct, getJSON, INK, SLATE, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/operations-7c.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.textContent = v; };
const int = v => fmt(v, 0);
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const toggle = (root, attr, fn) => document.querySelectorAll(`#${root} [data-${attr}]`).forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll(`#${root} [data-${attr}]`).forEach(o => o.setAttribute('aria-pressed', String(o === b)));
  fn(b.dataset[attr]);
}));
const label = s => s.replace(/-/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

// ---------------------------------------------------------------- #016
export async function initPitstops() {
  const d = (await data()).p016, M = d.modern, P = d.pert;
  set('ps', 'era', `${fmt(d.era.refuel.median, 2)} s → ${fmt(d.era.no_refuel.median, 2)} s`);
  set('ps', 'learn', `${fmt(100 * d.learning.pct_per_year, 1)} % [${fmt(100 * d.learning.ci[0], 1)}; ${fmt(100 * d.learning.ci[1], 1)}]`);
  set('ps', 'tail', `${pct(M.share_over3, 0)} / ${pct(M.excess_time_share_over3, 0)}`);
  set('ps', 'persist', `${fmt(M.persistence.rho_median, 2)} × ${fmt(M.persistence.rho_over3, 2)}`);
  $('ps-kpi-note').textContent = `${int(d.stops)} paradas cronometradas em ${int(d.races)} corridas, de ${d.seasons[0]} a ${d.seasons[1]}. Excesso = tempo de pit lane menos o piso da corrida (10º percentil das paradas daquela corrida). ${int(d.non_routine)} paradas com mais de 30 s de excesso (bandeira vermelha, carro recolhido) ficam fora das estatísticas e contadas.`;

  const Y = d.yearly;
  chart($('ps-years'), [
    { x: Y.season, y: Y.q90, color: GREY, width: 1.4, dash: '4 3', label: '90º percentil' },
    { x: Y.season, y: Y.median, color: BLUE, width: 2.2, label: 'mediana' },
  ], { height: 280, xLabel: 'temporada', yLabel: 'excesso sobre o piso da corrida (s)', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 1),
    vlines: [{ x: 2009.5, color: RED, label: 'fim do reabastecimento' }] });

  const H = M.hist, xs = H.edges.slice(0, -1).map(v => v + 0.25);
  chart($('ps-hist'), [{ x: xs, y: H.counts, color: BLUE, width: 1.8, label: 'paradas por faixa de 0,5 s' }],
    { height: 260, xLabel: 'excesso sobre o piso da corrida (s), 2014–2025', yLabel: 'paradas', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
      vlines: [{ x: 3, color: RED, label: '3 s' }] });

  table('ps-circuits', ['Pit lane mais curto', 'Piso (s)', 'Pit lane mais longo', 'Piso (s)'],
    M.floor_by_circuit.lowest.map((l, i) => { const h = M.floor_by_circuit.highest[4 - i]; return [label(l[0]), fmt(l[1], 1), label(h[0]), fmt(h[1], 1)]; }));
  $('ps-circuits-note').textContent = `O piso muda de ${fmt(M.floor_by_circuit.lowest[0][1], 1)} s a ${fmt(M.floor_by_circuit.highest[4][1], 1)} s conforme o circuito: é o tempo de percorrer o pit lane no limite de velocidade, que nenhuma equipe controla. Entre corridas fica ${pct(M.between_race_share, 0)} da variância do tempo de pit lane; o resto é o que acontece dentro de cada corrida.`;

  table('ps-teams', ['Equipe (2025)', 'Excesso mediano (s)', 'Paradas com mais de 3 s de excesso', 'Paradas'],
    d.teams_2025.map(t => [label(t.team), fmt(t.median, 2), pct(t.over3, 0), int(t.n)]));
  $('ps-persist-note').textContent = `Entre ${M.persistence.pairs} pares equipe × temporada consecutivos (2014–2025, ao menos 20 paradas), a correlação de postos do excesso mediano de um ano para o seguinte é ${fmt(M.persistence.rho_median, 2)}; a da fração de paradas acima de 3 s é ${fmt(M.persistence.rho_over3, 2)} (p = ${fmt(M.persistence.p_over3, 2)}).`;

  table('ps-pert', ['Cenário', 'Estimativa PERT (s)', 'Média simulada (s)', 'Ganho simulado (s)'], [
    ['Rede de referência', fmt(P.pert_estimate, 2), fmt(P.sim_mean, 2), '—'],
    ['Cada tarefa dos cantos 0,05 s mais rápida', fmt(P.faster_pert, 2), fmt(P.faster_mean, 2), fmt(P.sim_mean - P.faster_mean, 2)],
    ['Metade da cauda lenta de cada tarefa dos cantos', fmt(P.steadier_pert, 2), fmt(P.steadier_mean, 2), fmt(P.sim_mean - P.steadier_mean, 2)],
  ]);
  $('ps-pert-note').textContent = `O PERT soma as médias do caminho crítico e prevê ${fmt(P.pert_estimate, 2)} s; a simulação da mesma rede dá ${fmt(P.sim_mean, 2)} s, porque a parada espera o mais lento dos quatro cantos. Pela conta do PERT, tornar cada canto mais constante vale ${fmt(P.pert_estimate - P.steadier_pert, 2)} s; na simulação vale ${fmt(P.sim_mean - P.steadier_mean, 2)} s. Na rede simulada, 90 % das paradas cabem numa faixa de ${fmt(P.excess_q95_sim, 2)} s; na pista, o 95º percentil do excesso é ${fmt(M.excess_q['0.95'], 1)} s.`;
  done('ps');
}

// ---------------------------------------------------------------- #020
const CN = ['Companhia', 'Clima', 'Sistema aéreo (NAS)', 'Segurança', 'Sem origem registrada'];
const CC = [RED, BLUE, AMBER, GREEN, GREY];

export async function initDelays() {
  const d = (await data()).p020, C = d.checks, N = d.airline_names;
  set('fd', 'late', pct(d.late_share, 0));
  set('fd', 'carrier', `${pct(d.recorded_share[0], 0)} → ${pct(d.root_share[0], 0)}`);
  set('fd', 'nas', `${pct(d.recorded_share[2], 0)} → ${pct(d.root_share[2], 0)}`);
  const i12 = d.grid_min.indexOf(720), tot12 = d.cif.point.reduce((a, s) => a + s[i12], 0);
  set('fd', 'cif', pct(tot12, 0));
  $('fd-kpi-note').textContent = `${int(d.flights)} voos domésticos de 2015; ficam fora os ${int(d.october_excluded)} voos de outubro, que o arquivo traz com aeroportos em código numérico, e os ${int(d.no_tail)} sem matrícula. Encadeamento: em ${pct(C.chain_continuity, 1)} dos pares de voos seguidos da mesma aeronave no mesmo dia, o segundo sai de onde o primeiro pousou.`;

  bars($('fd-shares'), [
    { label: 'Como a BTS registra os minutos de atraso', bars: CN.slice(0, 4).map((n, i) => ({ name: n, v: d.recorded_share[i], color: CC[i] })).concat([{ name: 'Aeronave atrasada (propagação)', v: d.recorded_share[4], color: GREY }]) },
    { label: 'Depois de seguir cada aeronave até a origem', bars: CN.map((n, i) => ({ name: n, v: d.root_share[i], color: CC[i] })) },
  ]);
  $('fd-check-note').textContent = `Dos ${int(C.late_aircraft_flights)} voos com minutos de "aeronave atrasada", ${int(C.linked)} têm o voo anterior da mesma aeronave encadeado; nesses, o voo anterior pousou atrasado em ${pct(C.prev_landed_late / C.linked, 1)} dos casos, e os minutos herdados não passam do atraso do voo anterior em ${pct(C.late_not_above_prev_delay / C.linked, 1)}.`;

  chart($('fd-hour'), [{ x: d.by_hour.map(r => r[0]), y: d.by_hour.map(r => r[1]), color: GREY, width: 2.2, label: 'fração dos minutos de atraso herdada do voo anterior' }],
    { height: 240, xLabel: 'hora local de partida programada', yLabel: 'fração', xFmt: v => `${fmt(v, 0)} h`, yFmt: v => pct(v, 0), yDomain: [0, 0.6] });

  table('fd-airlines', ['Companhia', 'Voos', 'Minutos atribuídos por voo', 'Raiz: companhia', 'Raiz: NAS', 'Raiz: clima', 'Sem origem'],
    d.by_airline.map(a => [N[a.airline] || a.airline, int(a.flights), fmt(a.delay_min_per_flight, 1), pct(a.root[0], 0), pct(a.root[2], 0), pct(a.root[1], 0), pct(a.root[4], 0)]));

  const hrs = d.grid_min.map(m => m / 60), L = d.cif.labels;
  const names = { carrier: 'Companhia', weather: 'Clima', nas: 'Sistema aéreo (NAS)', security: 'Segurança', diverted: 'Desvio' };
  const cols = { carrier: RED, weather: BLUE, nas: AMBER, security: GREEN, diverted: GREY };
  chart($('fd-cif'), L.map((k, i) => ({ x: hrs, y: d.cif.point[i], color: cols[k], width: 2, label: names[k], band: { lo: d.cif.lo[i], hi: d.cif.hi[i] } })),
    { height: 300, xLabel: 'horas desde a primeira partida programada da aeronave no dia', yLabel: 'incidência acumulada', xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 0.35] });
  const ci = (a, k) => `${pct(a.cif12[k], 1)} <small>[${pct(a.lo12[k], 1)}; ${pct(a.hi12[k], 1)}]</small>`;
  table('fd-cif-air', ['Companhia', 'Dias de aeronave', 'Companhia em 12 h [IC 95 %]', 'NAS em 12 h', 'Clima em 12 h'],
    d.cif_by_airline.map(a => [N[a.airline] || a.airline, int(a.days), ci(a, 0), ci(a, 2), ci(a, 1)]));
  const S = d.cif_by_season;
  table('fd-cif-season', ['Estação', 'Companhia em 12 h', 'NAS em 12 h', 'Clima em 12 h'],
    [['Inverno (dez–fev)', S.winter], ['Verão (jun–ago)', S.summer]].map(([n, s]) => [n, ci(s, 0), ci(s, 2), ci(s, 1)]));
  done('fd');
}

// ---------------------------------------------------------------- #059
export async function initRoutes() {
  const d = (await data()).p059, C = d.connections;
  set('rt', 'check', `${d.algorithm_check.identical} de ${d.algorithm_check.markets}`);
  set('rt', 'pred', `${pct(C.pred, 1)} × ${pct(C.obs, 1)}`);
  set('rt', 'legs', int(d.legs.year));
  const best = m => m.year.reduce((b, r) => (r.p_ok > b.p_ok ? r : b));
  set('rt', 'conn', `${d.markets.filter(m => best(m).legs === 2).length} de ${d.markets.length}`);
  $('rt-kpi-note').textContent = `${int(d.legs.year)} trechos companhia × origem × destino com ao menos 200 voos em 2015 (sem outubro), em ${d.airports} aeroportos. Conexão só na mesma companhia, com ${d.hypotheses.connect_min} min planejados e tolerância de ${d.hypotheses.connect_min - d.hypotheses.mct_min} min de atraso do primeiro trecho (hipótese). Pontual = chegar menos de 15 min depois do horário planejado do itinerário, sem cancelamento nem desvio.`;
  const btns = $('rt-markets');
  d.markets.forEach((m, i) => {
    const b = document.createElement('button');
    b.type = 'button'; b.dataset.market = String(i); b.setAttribute('aria-pressed', String(i === 0));
    b.textContent = `${m.origin} → ${m.dest}`;
    btns.append(b);
  });
  let mk = 0, season = 'year';
  const draw = () => {
    const m = d.markets[mk], R = m[season];
    chart($('rt-front'), [
      { x: R.map(r => r.minutes), y: R.map(r => r.p_ok), color: SLATE, width: 1, dash: '3 3' },
      { x: R.filter(r => r.legs === 1).map(r => r.minutes), y: R.filter(r => r.legs === 1).map(r => r.p_ok), color: RED, dots: true, r: 5, opacity: 0.9, label: 'voo direto' },
      { x: R.filter(r => r.legs === 2).map(r => r.minutes), y: R.filter(r => r.legs === 2).map(r => r.p_ok), color: BLUE, dots: true, r: 5, opacity: 0.9, label: 'uma conexão' },
    ], { height: 280, xLabel: 'tempo planejado de porta a porta do aeroporto (min)', yLabel: 'chance de chegar pontual', xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0) });
    table('rt-table', ['Rota', 'Companhia', 'Minutos planejados', 'Chance de chegar pontual'],
      R.map(r => [r.route, r.carrier, int(r.minutes), pct(r.p_ok, 1)]));
  };
  draw();
  toggle('rt', 'market', v => { mk = +v; draw(); });
  toggle('rt', 'season', v => { season = v; draw(); });

  chart($('rt-calib'), [
    { x: [0.55, 0.95], y: [0.55, 0.95], color: GREY, width: 1, dash: '4 3', label: 'previsto = observado' },
    { x: C.calibration.map(r => r[0]), y: C.calibration.map(r => r[1]), color: BLUE, dots: true, r: 4.5, opacity: 0.9, label: 'decil de conexões reais' },
  ], { height: 260, xLabel: 'chance prevista supondo trechos independentes', yLabel: 'fração observada', xDomain: [0.55, 0.95], yDomain: [0.55, 0.95], xFmt: v => pct(v, 0), yFmt: v => pct(v, 0) });
  $('rt-calib-note').textContent = `${int(C.pairs)} pares reais de voos da mesma companhia, no mesmo dia, com 45 a 180 min entre a chegada programada do primeiro e a saída do segundo, em ${C.itineraries} itinerários. Previsão com a distribuição de cada trecho no mesmo mês: ${pct(C.pred, 1)}; observado: ${pct(C.obs, 1)}. Só no inverno: ${pct(C.winter_pred, 1)} previsto e ${pct(C.winter_obs, 1)} observado.`;
  table('rt-weather', ['Aeroporto', 'Voos afetados por clima no inverno', 'No verão'],
    d.weather_by_hub.map(r => [r[0], pct(r[1], 1), pct(r[2], 1)]));
  done('rt');
}
