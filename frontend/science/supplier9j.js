// Phase 9j — #091 supplier scorecard (root "fn"). Real Olist sellers as suppliers (CC BY-NC-SA 4.0, fetch-only;
// aggregates only, no seller identifiers).
import { $, table, chart, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREY } from './ui.js';

const URL = '/data/supplier-9j.json';
const set = (k, v) => { const e = document.querySelector(`#fn [data-k="${k}"]`); if (e) e.innerHTML = v; };
const ci = (a, b, d = 2) => `[${fmt(a, d)}; ${fmt(b, d)}]`;
const L10 = Math.log10;

export async function initSuppliers() {
  const d = (await getJSON(URL)).p091, V = d.validation, R = Object.fromEntries(V.rows.map(r => [r.pred, r]));
  const raw = R['razão bruta de 2017'], eb = R['Bayes empírico de 2017'], one = R['todos iguais à média (razão 1)'];
  const F = Object.fromEntries(V.follow.map(r => [r.rule, r])), fe = F['Bayes empírico, P(razão > 1,5) > 0,9'];
  const OD = d.overdispersion.A;
  set('late', `${pct(d.A.late, 1)} / ${pct(d.B.late, 1)}`);
  set('phi', fmt(OD.phi, 1));
  set('wmse', `${fmt(raw.wmse, 2)} / ${fmt(eb.wmse, 2)} / ${fmt(one.wmse, 2)}`);
  set('follow', `${fmt(fe.ratio_B_flagged, 1)} / ${fmt(fe.ratio_B_others, 1)}`);
  $('fn-kpi-note').textContent = `${fmt(d.A.orders, 0)} pedidos de ${fmt(d.A.sellers, 0)} vendedores em 2017 e ${fmt(d.B.orders, 0)} de ${fmt(d.B.sellers, 0)} em 2018 (até agosto). Razão O/E = 1 é o esperado para os mesmos pedidos; 2 é o dobro de atrasos.`;

  const P = d.funnel.points, G = d.funnel.grid, Lm = d.funnel.limits, gx = G.map(L10);
  chart($('fn-funnel'), [
    { x: P.E.map(L10), y: P.ratio, color: BLUE, dots: true, r: 2.2, opacity: 0.45, label: 'vendedor (O/E bruto)' },
    { x: gx, y: Lm['998'].hi, color: RED, width: 1.6, label: 'limite de 99,8 % só pelo acaso' },
    { x: gx, y: Lm['998'].lo, color: RED, width: 1.6 },
    { x: gx, y: Lm['998_phi'].hi, color: AMBER, width: 1.6, dash: '5 3', label: 'com a dispersão entre vendedores (φ)' },
    { x: gx, y: G.map(() => 1), color: GREY, width: 1 },
  ], { height: 340, xLabel: 'atrasos esperados (E, escala log)', yLabel: 'O/E', yDomain: [0, 12],
    xFmt: v => fmt(10 ** v, v < 0 ? 1 : 0), yFmt: v => fmt(v, 0) });
  const out = d.funnel.outside;
  $('fn-funnel-note').textContent = `Só pelo acaso de Poisson, ${out['998']} dos ${fmt(P.E.length, 0)} vendedores ficam acima do limite de 99,8 %, quando o esperado seria cerca de ${fmt(P.E.length * 0.001, 0)}. Os vendedores variam muito mais do que o acaso explica: φ = ${fmt(OD.phi, 1)} (seria 1) e τ = ${fmt(Math.sqrt(OD.tau2), 2)} no log da razão, ou seja, um vendedor típico está a um fator de ${fmt(Math.exp(Math.sqrt(OD.tau2)), 1)} da média. Com a dispersão no limite, sobram ${out['998_phi']} fora do funil. Com a variância entre vendedores como efeito aleatório, nenhum. A diferença entre fornecedores é estrutural. Por isso a pergunta útil é quem está no fim da fila com confiança, não quem é anômalo.`;

  const row = r => [fmt(r.n, 0), fmt(r.O, 0), fmt(r.E, 1), fmt(r.ratio, 1), `${fmt(r.eb, 1)} ${ci(r.lo, r.hi, 1)}`, pct(r.p_bad, 0)];
  const cols = ['Pedidos', 'Atrasos (O)', 'Esperado (E)', 'O/E bruto', 'Bayes empírico', 'P(razão > 1,5)'];
  table('fn-raw', cols, d.top_raw.map(row));
  table('fn-eb', cols, d.top_eb.map(row));
  const small = d.top_raw.filter(r => r.n < 20).length, smallEb = d.top_eb.filter(r => r.n < 20).length;
  $('fn-rank-note').textContent = `Na razão bruta, ${small} dos 10 piores têm menos de 20 pedidos: 6 atrasos em 7 pedidos dão razão 11 com quase nenhuma evidência. O Bayes empírico (forma a = ${fmt(d.gamma_shape, 2)}) puxa cada razão para 1 na proporção da falta de dados. Os 10 piores passam a ter ${smallEb} vendedores com menos de 20 pedidos, e os que têm volume, como 28 atrasos em 37 pedidos, sobem no ranking. O intervalo de 90 % mostra quanto cada posição ainda é incerta.`;

  table('fn-val', ['Previsão de 2018', 'Erro quadrático ponderado', 'Desvio de Poisson', 'Correlação de postos'],
    V.rows.map(r => [r.pred, fmt(r.wmse, 3), fmt(r.deviance, 0), r.spearman === null ? '—' : fmt(r.spearman, 2)]));
  table('fn-flags', ['Regra em 2017', 'Sinalizados (todos)', 'Com menos de 10 pedidos', 'Sinalizados na validação', 'O/E em 2018: sinalizados', 'O/E em 2018: demais', 'Sinalizados acima do esperado em 2018'],
    V.follow.map(r => [r.rule, fmt(d.flags[r.rule].n, 0), fmt(d.flags[r.rule].small, 0), fmt(r.flagged, 0), fmt(r.ratio_B_flagged, 2), fmt(r.ratio_B_others, 2), pct(r.share_worse, 0)]));
  const g = V.gain_wmse, Fr = F['p < 0,05 sem correção'], Fb = F['Benjamini–Hochberg, q < 0,10'];
  $('fn-val-note').textContent = `Entre os ${V.n} vendedores com volume nos dois anos, a razão bruta de 2017 prevê 2018 pior que supor todos iguais no desvio de Poisson, porque leva a zero quem não atrasou por acaso. O Bayes empírico reduz o erro quadrático ponderado de ${fmt(raw.wmse, 2)} para ${fmt(eb.wmse, 2)}; a diferença tem IC 95 % de ${ci(g.ci[0], g.ci[1], 2)} por bootstrap e exclui o zero. Também ordena melhor, com correlação de postos de ${fmt(eb.spearman, 2)} contra ${fmt(raw.spearman, 2)}. Sinalizar por p < 0,05 sem correção marca ${d.flags['p < 0,05 sem correção'].n} vendedores em 2017, ${d.flags['p < 0,05 sem correção'].small} deles com menos de 10 pedidos. Benjamini–Hochberg e o Bayes empírico marcam cerca de 90, com muito menos casos pequenos. Em 2018, ${pct(fe.share_worse, 0)} dos sinalizados pelo Bayes empírico continuaram piores que o esperado, contra ${pct(Fr.share_worse, 0)} na regra sem correção e ${pct(Fb.share_worse, 0)} em Benjamini–Hochberg. Os sinalizados continuam ruins, mas melhoram em média: os do Bayes empírico passaram de ${fmt(fe.ratio_A_flagged, 1)} vezes o esperado em 2017 para ${fmt(fe.ratio_B_flagged, 1)} em 2018. É a regressão à média que o encolhimento antecipa.`;
  $('fn-status').textContent = '';
  document.getElementById('fn').dataset.state = 'ready';
}
