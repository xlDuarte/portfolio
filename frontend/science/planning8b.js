// Phase 8b — #027 durable-materials volume with state space (root "fg"), #062 hierarchical S&OP (root "hs"),
// #065 bursty API traffic with MMPP (root "tr").
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY, SLATE, GREEN } from './ui.js';

const URL = '/data/planning-8b.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const ci = (c, d = 4) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const sgnPct = (x, d = 1) => `${x >= 0 ? '+' : '−'}${fmt(Math.abs(100 * x), d)} %`;

// ---------------------------------------------------------------- #027
export async function initForgings() {
  const d = (await data()).p027, S = d.scores, H = ['1', '3', '6', '12'], rw = 'passeio aleatório';
  const models = Object.keys(S);
  const best = models.reduce((a, m) => (S[m]['12'].crps < S[a]['12'].crps ? m : a), models[0]);
  set('fg', 'best', `${fmt(S[best]['12'].crps, 4)} / ${fmt(S[rw]['12'].crps, 4)}`);
  const va = d.var_vs_ar['12'];
  set('fg', 'orders', `${fmt(Math.abs(100 * va.diff / S['AR(2) nas variações']['12'].crps), 1)} % ${va.diff < 0 ? 'menos' : 'mais'} erro`);
  set('fg', 'xcorr', `${fmt(d.xcorr['0'], 2)} / ${fmt(d.xcorr['1'], 2)}`);
  set('fg', 'crisis', pct(d.crisis_cov80_h6[rw], 0));
  $('fg-kpi-note').textContent = `${fmt(d.months, 0)} meses de ${d.first} a ${d.last}; ${d.n_origins} origens de previsão de ${d.origins[0]} a ${d.origins[1]}. Melhor modelo a 12 meses: ${best}.`;
  const C = d.chart, n = C.t.length, xs = C.t.map((_, i) => i), fx = C.f_t.map((t, k) => { const i = C.t.indexOf(t); return i >= 0 ? i : n + k; });
  chart($('fg-chart'), [
    { x: fx, y: C.f_hi95, color: '#c8d7ea', width: 1, label: '95 %' }, { x: fx, y: C.f_lo95, color: '#c8d7ea', width: 1 },
    { x: fx, y: C.f_hi80, color: '#7ea6d6', width: 1.4, label: '80 %' }, { x: fx, y: C.f_lo80, color: '#7ea6d6', width: 1.4 },
    { x: fx, y: C.f_mid, color: BLUE, width: 2, dash: '5 4', label: `VAR feito em ${C.origin}` },
    { x: xs, y: C.y, color: '#1f2933', width: 1.8, label: 'materiais duráveis' }],
  { height: 300, xLabel: '', yLabel: 'índice (2017 = 100)', xFmt: i => (C.t[Math.round(i)] ?? C.f_t[Math.round(i) - n] ?? '').slice(0, 4), yFmt: v => fmt(v, 0) });
  chart($('fg-slope'), [{ x: xs, y: C.slope, color: BLUE, width: 1.6, label: 'inclinação (% ao ano)', band: { lo: C.slope_lo, hi: C.slope_hi } }],
    { height: 240, xLabel: '', yLabel: '% ao ano', xFmt: i => (C.t[Math.round(i)] ?? '').slice(0, 4), yFmt: v => fmt(v, 0), hlines: [{ y: 0, color: GREY, dash: '3 3' }] });
  const last = C.slope.length - 1;
  $('fg-slope-note').textContent = `Na última observação (${C.t[last]}), a inclinação estimada é de ${fmt(C.slope[last], 1)} % ao ano, com faixa de ${fmt(C.slope_lo[last], 1)} % a ${fmt(C.slope_hi[last], 1)} %. A faixa larga explica por que projetar a tendência piora a previsão de 12 meses: o ritmo do mercado é incerto mesmo olhando para trás.`;
  table('fg-table', ['Modelo', ...H.map(h => `CRPS a ${h} ${h === '1' ? 'mês' : 'meses'}`), 'Diferença a 12 meses (IC 95 %)', 'Cobertura 80 % a 1 mês', 'Cobertura 80 % a 12 meses'],
    models.map(m => [m === best ? `<strong>${m}</strong>` : m, ...H.map(h => fmt(S[m][h].crps, 4)),
      m === rw ? '—' : `${fmt(S[m]['12'].diff_vs_rw, 4)} ${ci(S[m]['12'].ci)}`, pct(S[m]['1'].cov80, 0), pct(S[m]['12'].cov80, 0)]));
  const llt = S['tendência local']['12'];
  $('fg-note').textContent = `O filtro de Kalman não supera o passeio aleatório. O nível local estima a variância do ruído de medida praticamente em zero (${fmt(100 * d.irregular_share, 6)} % da variância total), o que o torna igual ao passeio aleatório: o índice não tem ruído a filtrar, só choques permanentes. A tendência local projeta a inclinação recente e erra mais a 12 meses (diferença de CRPS ${fmt(llt.diff_vs_rw, 4)}, IC ${ci(llt.ci)}), e suas faixas ficam largas demais (${pct(llt.cov80, 0)} de cobertura no intervalo de 80 %). O passeio aleatório cobre só ${pct(S[rw]['12'].cov80, 0)}: as faixas dele são estreitas demais porque as variações mensais têm memória. O AR(2), que modela essa memória, fica em ${pct(S['AR(2) nas variações']['12'].cov80, 0)}. Na crise de 2008 (${d.crisis_n} origens, horizonte de 6 meses), todos falham: o intervalo de 80 % do passeio aleatório contém o valor real em ${pct(d.crisis_cov80_h6[rw], 0)} das vezes.`;
  $('fg-orders-note').textContent = `As encomendas acompanham a produção no mesmo mês (correlação das variações de ${fmt(d.xcorr['0'], 2)}), mas antecipam pouco: com um mês de defasagem, a correlação cai para ${fmt(d.xcorr['1'], 2)}, e com três meses, para ${fmt(d.xcorr['3'], 2)}. No teste fora da amostra, o VAR com encomendas melhora o CRPS do AR(2) sem encomendas em ${fmt(Math.abs(100 * va.diff / S['AR(2) nas variações']['12'].crps), 1)} % a 12 meses. O intervalo exclui o zero por pouco (IC ${ci(va.ci, 5)}); nos horizontes de 1 a 6 meses, a diferença não é significativa. Para o planejamento de uma forjaria, a carteira de pedidos dos próprios clientes vale mais que o agregado nacional de encomendas.`;
  done('fg');
}

// ---------------------------------------------------------------- #062
const HC = { base: GREY, 'bottom-up': AMBER, 'MinT shrink': BLUE };

export async function initHierarchy() {
  const d = (await data()).p062, M = d.mase, R = d.mint_rel;
  const methods = Object.keys(M);
  const best = methods.reduce((a, m) => (M[m].todas.h1_8 < M[a].todas.h1_8 ? m : a), methods[0]);
  set('hs', 'incoh', pct(d.incoherence, 1));
  set('hs', 'vsbase', `${sgnPct(R.base.total.rel)} <small>[${sgnPct(R.base.total.ci[0])}; ${sgnPct(R.base.total.ci[1])}]</small>`);
  set('hs', 'vsbu', `${sgnPct(R['bottom-up'].total.rel)} <small>[${sgnPct(R['bottom-up'].total.ci[0])}; ${sgnPct(R['bottom-up'].total.ci[1])}]</small>`);
  set('hs', 'best', best);
  $('hs-kpi-note').textContent = `${d.weeks} semanas de ${d.first} a ${d.last}; ${d.skus} SKUs em ${Object.keys(d.brands).length} marcas (${Object.entries(d.brands).map(([b, k]) => `${b}: ${k}`).join(', ')}), ${d.series} séries ao todo. ${pct(d.zero_share_sku, 1)} das semanas-SKU sem venda.`;
  const C = d.chart, xs = C.t.map((_, i) => i);
  chart($('hs-chart'), [{ x: xs, y: C.actual, color: '#1f2933', width: 2, label: 'vendas reais' },
    ...Object.keys(HC).map(m => ({ x: xs, y: C[m], color: HC[m], width: 1.5, dash: m === 'base' ? '4 3' : undefined, label: m === 'base' ? 'total previsto sozinho' : m === 'bottom-up' ? 'soma dos SKUs' : 'MinT' }))],
  { height: 300, xLabel: '', yLabel: 'unidades por semana', xFmt: i => (C.t[Math.round(i)] ?? '').slice(0, 7), yFmt: v => fmt(v, 0) });
  const L = ['total', 'marca', 'SKU', 'todas'];
  table('hs-table', ['Método', 'Total', 'Marcas', 'SKUs', 'Todas as séries', 'Total, 1 semana'],
    methods.map(m => [m === best ? `<strong>${m}</strong>` : m, ...L.map(l => fmt(M[m][l].h1_8, 3)), fmt(M[m].total.h1, 3)]));
  $('hs-note').textContent = `As previsões feitas em separado não somam: a soma dos SKUs difere do total previsto em ${pct(d.incoherence, 1)}, em média. Reconciliar ajuda onde a previsão separada é fraca: no total, o MinT erra ${fmt(Math.abs(100 * R.base.total.rel), 0)} % menos que a previsão do total sozinha (IC ${sgnPct(R.base.total.ci[0])} a ${sgnPct(R.base.total.ci[1])}). Nos SKUs, onde está quase todo o volume de séries, nada muda (${sgnPct(R.base.SKU.rel)}, IC ${sgnPct(R.base.SKU.ci[0])} a ${sgnPct(R.base.SKU.ci[1])}). Contra a simples soma dos SKUs, o MinT é pior no total (${sgnPct(R['bottom-up'].total.rel)}, IC ${sgnPct(R['bottom-up'].total.ci[0])} a ${sgnPct(R['bottom-up'].total.ci[1])}): com 118 séries e só cerca de 150 a 250 semanas de resíduos, a covariância é mal estimada mesmo com encolhimento (λ médio ${fmt(d.shrink_lambda, 2)}). O WLS pela variância, que usa só a diagonal, fica empatado com o bottom-up em todas as séries. Lição para o S&OP: a coerência é obrigatória, mas o método mais sofisticado não é o melhor quando a hierarquia é larga e o histórico é curto.`;
  done('hs');
}

// ---------------------------------------------------------------- #065
export async function initTraffic() {
  const d = (await data()).p065, T = d.test, names = Object.keys(T);
  const mm = names.find(n => n.startsWith('MMPP')), nh = 'Poisson com ciclo diário (NHPP)', nb = 'Binomial negativa com ciclo';
  set('tr', 'idc', fmt(d.idc_raw_1min, 0));
  set('tr', 'exceed', `${pct(T[nh].exceed99, 0)} / ${pct(T[mm].exceed99, 1)}`);
  const soj = d.states.map(s => s.sojourn_s);
  set('tr', 'sojourn', `${fmt(Math.min(...soj), 0)} – ${fmt(Math.max(...soj), 0)} s`);
  set('tr', 'ls', `${fmt(T[mm].log_score - T[nb].log_score, 2)} <small>[${fmt(d.logscore_diff_ci[0], 2)}; ${fmt(d.logscore_diff_ci[1], 2)}]</small>`);
  $('tr-kpi-note').textContent = `${fmt(d.requests, 0)} requisições em 7 dias; média de ${fmt(d.mean_per_s, 1)} por segundo e pico de ${d.peak_per_s} num segundo. O volume dos dias de teste ficou ${fmt(100 * (d.level_test_vs_profile - 1), 0)} % acima do ciclo estimado no treino.`;
  const hr = d.hourly.map(v => v / 3600), hx = hr.map((_, i) => i);
  chart($('tr-week'), [{ x: hx, y: hr, color: '#1f2933', width: 1.6, label: 'requisições por segundo' }],
    { height: 240, xLabel: '', yLabel: 'por segundo', xFmt: i => ['sex', 'sáb', 'dom', 'seg', 'ter', 'qua', 'qui'][Math.floor(i / 24)] ?? '', yFmt: v => fmt(v, 0),
      vlines: [{ x: 120, color: RED, dash: '4 3', label: 'início do teste' }] });
  const Z = d.chart, zx = Z.y.map((_, i) => i);
  chart($('tr-zoom'), [{ x: zx, y: Z.y, color: '#1f2933', width: 1, label: 'requisições em 10 s' },
    { x: zx, y: Z.r, color: GREY, width: 1.4, label: 'ciclo diário (média)' },
    { x: zx, y: Z.q_nhpp, color: AMBER, width: 1.4, dash: '4 3', label: 'P99 Poisson com ciclo' },
    { x: zx, y: Z.q_mmpp, color: BLUE, width: 1.2, label: 'P99 MMPP' }],
  { height: 300, xLabel: '', yLabel: 'requisições por 10 s', xFmt: i => `${14 + Math.floor(i / 360)}h${String(Math.floor((i % 360) / 6)).padStart(2, '0')}`, yFmt: v => fmt(v, 0) });
  table('tr-table', ['Modelo', 'Log score médio', 'Janelas acima do P99 (meta 1 %)', 'Capacidade P99 / carga média'],
    names.map(n => [n === mm ? `<strong>${n}</strong>` : n, fmt(T[n].log_score, 2), pct(T[n].exceed99, 1), fmt(T[n].provision, 2)]));
  $('tr-note').textContent = `A Poisson com taxa constante erra tudo, porque ignora o ciclo diário. Com o ciclo, a Poisson ainda deixa ${pct(T[nh].exceed99, 0)} das janelas de 10 segundos acima do percentil 99 que ela mesma prevê: a carga real oscila muito mais que a de Poisson. A binomial negativa acerta a dispersão (${pct(T[nb].exceed99, 1)} de excedências) ao custo de folga: capacidade de ${fmt(T[nb].provision, 2)} vezes a carga média. O MMPP com ${d.k_best} regimes, que lembra o regime de carga dos últimos segundos, tem o melhor log score, excede um pouco menos (${pct(T[mm].exceed99, 1)}) e pede ${fmt(100 * (1 - T[mm].provision / T[nb].provision), 0)} % menos capacidade que a binomial negativa. Nenhum chega à meta de 1 %: parte do erro vem do volume dos dias de teste, maior que o do treino.`;
  const W = ['1', '6', '30', '90', '360', '1080'], WL = ['10 s', '1 min', '5 min', '15 min', '1 h', '3 h'];
  const rows = ['real', nh, nb, mm];
  table('tr-idc', ['Série', ...WL, 'Autocorrelação a 10 s', 'a 1 min', 'a 5 min'],
    rows.map(r => [r === 'real' ? '<strong>Dados reais</strong>' : r, ...W.map(w => fmt(d.idc[r][w], 0)), ...['1', '6', '30'].map(l => fmt(d.acf[r][l], 2))]));
  $('tr-idc-note').textContent = `Nos dados reais, a dispersão cresce de ${fmt(d.idc.real['1'], 0)} em 10 segundos para ${fmt(d.idc.real['1080'], 0)} em 3 horas: as rajadas persistem e se acumulam. A binomial negativa fica parada em cerca de ${fmt(d.idc[nb]['1'], 0)} em todas as escalas, porque não tem memória. O MMPP reproduz a memória curta (autocorrelação a 10 s de ${fmt(d.acf[mm]['1'], 2)}, contra ${fmt(d.acf.real['1'], 2)} nos dados), mas os regimes duram cerca de 20 segundos e somem em poucos minutos: a correlação real a 5 minutos (${fmt(d.acf.real['30'], 2)}) e a dispersão em horas ficam de fora. O BIC continua caindo até 6 regimes, sinal de que a carga varia de forma contínua e em várias escalas, perto de um processo de memória longa.`;
  table('tr-states', ['Regime', 'Multiplicador da taxa', 'Fração do tempo', 'Duração média'],
    d.states.map((s, i) => [i + 1, fmt(s.lambda, 2), pct(s.share, 0), `${fmt(s.sojourn_s, 0)} s`]));
  done('tr');
}
