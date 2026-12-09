// Phase 8a — #068 USD/BRL risk (root "fx"), #018 steel and auto stocks (root "vr"), #061 metals price forecasts (root "mt").
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY, SLATE, GREEN } from './ui.js';

const URL = '/data/markets-8a.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const M = ['constante', 'simulação histórica', 'EWMA', 'GARCH normal', 'GARCH t'];
const ML = { constante: 'Volatilidade constante', 'simulação histórica': 'Simulação histórica (500 dias)', EWMA: 'EWMA normal (λ = 0,94)', 'GARCH normal': 'GARCH(1,1) normal', 'GARCH t': 'GARCH(1,1) t de Student' };
const pv = p => (p < 0.001 ? '< 0,001' : fmt(p, 3));
const passes = x => x.kupiec_p >= 0.05 && x.christoffersen_p >= 0.05;

// ---------------------------------------------------------------- #068
export async function initFx() {
  const d = (await data()).p068, up = d.tails['dólar sobe'], dn = d.tails['dólar cai'];
  set('fx', 'garch', pct(up['GARCH t']['0.01'].rate, 2));
  set('fx', 'ewma', pct(up.EWMA['0.01'].rate, 2));
  const c8 = up._stress['crise de 2008'];
  set('fx', 'crisis', `${c8.constante} dias`);
  set('fx', 'point', `${fmt(d.point['passeio aleatório']['21'].rmse_pct, 2)} % / ${fmt(d.point['Holt-Winters']['21'].rmse_pct, 2)} %`);
  $('fx-kpi-note').textContent = `${fmt(d.days, 0)} cotações de ${d.first} a ${d.last} (último valor: R$ ${fmt(d.level_last, 4)}); ${fmt(up._n, 0)} dias de teste a partir de ${up._from}. Desvio padrão diário de ${fmt(d.sd_daily, 2)} %.`;
  const V = d.vol_path;
  chart($('fx-vol'), [{ x: V.t.map((_, i) => i), y: V.realised, color: GREY, width: 1.2, label: 'realizada no mês' },
    { x: V.t.map((_, i) => i), y: V.garch, color: BLUE, width: 2, label: 'GARCH-t (previsão da véspera)' }],
  { height: 280, xLabel: '', yLabel: 'desvio diário (%)', xFmt: i => (V.t[Math.round(i)] ?? '').slice(0, 4), yFmt: v => fmt(v, 1) });
  const row = (tail, m) => { const x = tail[m]['0.01'], y = tail[m]['0.05']; return [pct(x.rate, 2), pv(x.kupiec_p), pv(x.christoffersen_p), fmt(x.z2, 2), pct(y.rate, 2), fmt(tail[m].log_score, 3)]; };
  table('fx-table', ['Modelo', 'Alta do dólar: violações a 1 %', 'Kupiec', 'Christoffersen', 'Z2 (ES)', 'Violações a 5 %', 'Log score', 'Queda do dólar: violações a 1 %'],
    M.map(m => { const r = row(up, m), x = dn[m]['0.01']; return [passes(up[m]['0.01']) ? `<strong>${ML[m]}</strong>` : ML[m], ...r, `${pct(x.rate, 2)} (p ${pv(x.kupiec_p)})`]; }));
  const g = up['GARCH t']['0.01'];
  $('fx-bt-note').textContent = `Do lado do importador (alta do dólar), só o GARCH-t passa nos dois testes a 1 %: ${pct(g.rate, 2)} de violações, Kupiec p = ${pv(g.kupiec_p)}, Christoffersen p = ${pv(g.christoffersen_p)}. O EWMA normal, padrão do RiskMetrics, viola em ${pct(up.EWMA['0.01'].rate, 2)} dos dias, o dobro do previsto: com cauda normal, a alta brusca do dólar é mais frequente do que o modelo admite. A volatilidade constante e a simulação histórica erram a cobertura e concentram as violações em sequência, nas crises. Mesmo o GARCH-t subestima a perda média além do VaR (Z2 = ${fmt(g.z2, 2)}, p = ${pv(g.z2_p)}). No outro lado, quando o dólar cai, o mesmo GARCH-t é conservador demais (${pct(dn['GARCH t']['0.01'].rate, 2)} de violações). Isso é a assimetria: um modelo simétrico não acerta as duas caudas. O log score, que avalia a distribuição inteira, também prefere o GARCH-t. Último ajuste: α = ${fmt(d.garch_last.alpha, 3)}, β = ${fmt(d.garch_last.beta, 3)}, ν = ${fmt(d.garch_last.nu, 1)}.`;
  const S = up._stress;
  table('fx-stress', ['Período', 'Dias', ...M.map(m => ML[m])], Object.keys(S).map(k => [k, S[k].days, ...M.map(m => S[k][m])]));
  const P = d.point, pm = ['passeio aleatório', 'deriva', 'AR(1) nos retornos', 'Holt-Winters'];
  table('fx-point', ['Modelo', '1 dia', '5 dias', '21 dias', 'DM a 21 dias (p)'],
    pm.map(m => [m, `${fmt(P[m]['1'].rmse_pct, 2)} %`, `${fmt(P[m]['5'].rmse_pct, 2)} %`, `${fmt(P[m]['21'].rmse_pct, 2)} %`, m === 'passeio aleatório' ? '—' : `${fmt(P[m]['21'].dm_vs_rw, 2)} (${pv(P[m]['21'].p)})`]));
  $('fx-pt-note').textContent = `Em ${d.point_origins} origens mensais, nenhum modelo erra menos que o passeio aleatório, a previsão de que o câmbio de amanhã é o de hoje. O Holt-Winters do projeto original erra mais nos três horizontes, sem diferença significativa. É o resultado clássico de Meese e Rogoff (1983) para câmbio. O valor de um modelo cambial está no risco, não na direção.`;
  done('fx');
}

// ---------------------------------------------------------------- #018
export async function initStocks() {
  const d = (await data()).p018, S = d.stocks, syms = Object.keys(S);
  const nue = S.NUE._stress['crise de 2008'];
  set('vr', 'crisis', `${nue.constante} / ${nue['GARCH t']}`);
  set('vr', 'pass', `${syms.filter(s => passes(S[s]['GARCH t']['0.01'])).length} de ${syms.length}`);
  set('vr', 'passc', `${syms.filter(s => passes(S[s].constante['0.01'])).length} de ${syms.length}`);
  const pers = syms.map(s => S[s]._garch.persistence_median);
  set('vr', 'pers', `${fmt(Math.min(...pers), 3)} – ${fmt(Math.max(...pers), 3)}`);
  $('vr-kpi-note').textContent = syms.map(s => `${d.names[s]}: ${fmt(S[s]._n, 0)} dias de teste a partir de ${S[s]._from}`).join('; ') + '.';
  const cell = x => `${pct(x.rate, 2)} <small>(${pv(x.kupiec_p)}; ${pv(x.christoffersen_p)})</small>`;
  table('vr-table', ['Modelo', ...syms.map(s => d.names[s])],
    M.map(m => [ML[m], ...syms.map(s => { const x = S[s][m]['0.01']; return passes(x) ? `<strong>${cell(x)}</strong>` : cell(x); })]));
  const z = syms.map(s => S[s]['GARCH t']['0.01'].z2);
  $('vr-note').textContent = `A volatilidade constante passa nos dois testes em ${syms.filter(s => passes(S[s].constante['0.01'])).length} de ${syms.length} ações; o GARCH-t, em ${syms.filter(s => passes(S[s]['GARCH t']['0.01'])).length}. As ações têm caudas mais pesadas que o câmbio (curtose de ${syms.map(s => fmt(S[s]._garch.kurtosis, 0)).join(', ')}) e ν típico do GARCH-t entre ${fmt(Math.min(...syms.map(s => S[s]._garch.nu_median)), 1)} e ${fmt(Math.max(...syms.map(s => S[s]._garch.nu_median)), 1)}. O Z2 do Expected Shortfall do GARCH-t fica entre ${fmt(Math.min(...z), 2)} e ${fmt(Math.max(...z), 2)} (0 = perda média além do VaR acertada).`;
  const per = Object.keys(S.NUE._stress);
  const rows = [];
  per.forEach(p => syms.forEach(s => { const x = S[s]._stress[p]; if (x) rows.push([`${p}: ${d.names[s]}`, x.days, ...M.map(m => x[m])]); }));
  table('vr-stress', ['Período e ação', 'Dias', ...M.map(m => ML[m])], rows);
  $('vr-crisis-note').textContent = `Na crise de 2008, com ${fmt(nue.days * 0.01, 1)} violação esperada em ${nue.days} pregões, a volatilidade constante da Nucor viola o VaR ${nue.constante} vezes e o GARCH-t, ${nue['GARCH t']}. É a diferença entre um limite de risco que se adapta em dias e outro que precisa de anos de janela para perceber a crise.`;
  done('vr');
}

// ---------------------------------------------------------------- #061
const MC = { 'passeio aleatório': GREY, 'passeio com deriva': SLATE, 'Holt-Winters': RED, 'ETS amortecido': AMBER, 'ARIMA(1,1,0)': BLUE };

export async function initMetals() {
  const d = (await data()).p061, S = d.scores, H = d.horizons.map(String);
  set('mt', 'hw', `${fmt(S['Holt-Winters']['12'].crps, 3)} / ${fmt(S['passeio aleatório']['12'].crps, 3)}`);
  const best = d.models.reduce((a, m) => (S[m]['12'].crps < S[a]['12'].crps ? m : a), d.models[0]);
  set('mt', 'best', best);
  set('mt', 'cov', pct(S['passeio aleatório']['12'].cov80, 0));
  set('mt', 'acf', fmt(d.acf1, 2));
  $('mt-kpi-note').textContent = `${fmt(d.months, 0)} meses de ${d.first} a ${d.last}; último valor ${fmt(d.level_last, 1)}. ${S['passeio aleatório']['1'].n} origens de previsão a 1 mês e ${S['passeio aleatório']['12'].n} a 12 meses.`;
  const F = d.fan, n = F.t.length, xs = F.t.map((_, i) => i), fx = F.f_t.map(t => F.t.indexOf(t)).map((i, k) => (i >= 0 ? i : n + k));
  chart($('mt-fan'), [
    { x: fx, y: F.f_hi95, color: '#c8d7ea', width: 1, label: '95 %' }, { x: fx, y: F.f_lo95, color: '#c8d7ea', width: 1 },
    { x: fx, y: F.f_hi80, color: '#7ea6d6', width: 1.4, label: '80 %' }, { x: fx, y: F.f_lo80, color: '#7ea6d6', width: 1.4 },
    { x: fx, y: F.f_mid, color: BLUE, width: 2, dash: '5 4', label: `previsão feita em ${F.origin}` },
    { x: xs, y: F.y, color: '#1f2933', width: 2, label: 'PPI de metais' }],
  { height: 300, xLabel: '', yLabel: 'índice (1982 = 100)', xFmt: i => (F.t[Math.round(i)] ?? F.f_t[Math.round(i) - n] ?? '').slice(0, 7), yFmt: v => fmt(v, 0) });
  table('mt-table', ['Modelo', ...H.map(h => `CRPS a ${h} ${h === '1' ? 'mês' : 'meses'}`), 'Cobertura 80 % a 1 mês', 'Cobertura 80 % a 12 meses'],
    d.models.map(m => [m === best ? `<strong>${m}</strong>` : m, ...H.map(h => fmt(S[m][h].crps, 4)), pct(S[m]['1'].cov80, 0), pct(S[m]['12'].cov80, 0)]));
  const dh = d.crps_diff_vs_rw['Holt-Winters']['12'], da = d.crps_diff_vs_rw['ARIMA(1,1,0)']['12'];
  $('mt-note').textContent = `A 12 meses, o Holt-Winters do projeto original tem CRPS ${fmt(S['Holt-Winters']['12'].crps / S['passeio aleatório']['12'].crps, 1)} vezes o do passeio aleatório (diferença com IC 95 % de ${fmt(dh.ci[0], 3)} a ${fmt(dh.ci[1], 3)}): ele projeta a tendência recente e a sazonalidade que o índice não tem. O ARIMA(1,1,0) é o melhor em todos os horizontes, mas a vantagem a 12 meses é pequena (IC de ${fmt(da.ci[0], 3)} a ${fmt(da.ci[1], 3)}). As variações mensais têm autocorrelação ${fmt(d.acf1, 2)}: preços de metais têm momento de curto prazo, e o passeio aleatório, que o ignora, dá faixas estreitas demais (${pct(S['passeio aleatório']['12'].cov80, 0)} de cobertura no intervalo de 80 %).`;
  done('mt');
}
