// Phase 9h — #088 reconciliation of credit notes and refund provision (root "nc"). Real Online Retail II invoice
// lines (UCI, CC BY 4.0); only aggregates are published.
import { $, table, chart, bars, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREEN, GREY } from './ui.js';

const URL = '/data/refunds-9h.json';
const set = (k, v) => { const e = document.querySelector(`#nc [data-k="${k}"]`); if (e) e.innerHTML = v; };
const gbp = (v, d = 0) => `£ ${fmt(v, d)}`;
const k = v => `£ ${fmt(v / 1000, 1)} mil`;
const MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const mlab = s => { const [y, m] = s.split('-'); return `${MES[+m - 1]}/${y.slice(2)}`; };

export async function initRefunds() {
  const d = (await getJSON(URL)).p088, L = d.lines, Sm = d.summary, P = d.provision_last, H = d.lag_hist;
  const within30 = (H.value[0] + H.value[1] + H.value[2]) / H.value.reduce((a, b) => a + b, 0);
  set('match', pct(d.matched_value / d.credit_value, 1));
  set('lag', pct(within30, 0));
  set('mae', `${fmt(Sm.rate.mae / 1000, 1)} / ${fmt(Sm.chain.mae / 1000, 1)} / ${fmt(Sm.zero.mae / 1000, 1)} <small>mil £</small>`);
  set('prov', `${fmt(P.estimate / 1000, 1)} <small>mil £ [${fmt(P.lo / 1000, 0)}; ${fmt(P.hi / 1000, 0)}]</small>`);
  $('nc-kpi-note').textContent = `${fmt(L.sale_lines, 0)} linhas de venda (${k(L.sales_value)}) e ${fmt(L.cancel_lines, 0)} linhas de nota de crédito. Os estornos de produto, sem as correções de lançamento, somam ${pct(d.refund_rate, 1)} do faturado.`;

  const U = d.unmatched;
  table('nc-rec', ['Categoria', 'Linhas', 'Valor', 'Parte'], [
    ['Notas de crédito de produto', fmt(L.cancel_lines - L.cancel_nonproduct_lines, 0), gbp(d.credit_value), '100 %'],
    ['Conciliadas com uma venda anterior', '—', gbp(d.matched_value), pct(d.matched_value / d.credit_value, 1)],
    ['Sem venda anterior do item ao cliente', fmt(U['sem venda anterior'].lines, 0), gbp(U['sem venda anterior'].value), pct(U['sem venda anterior'].value / d.credit_value, 1)],
    ['Quantidade maior que o que restava', fmt(U['excede o que resta'].lines, 0), gbp(U['excede o que resta'].value), pct(U['excede o que resta'].value / d.credit_value, 1)],
    ['Correções de lançamento (mesmo dia, acima de £ 10 mil)', fmt(d.corrections.length, 0), gbp(d.corrections_value), pct(d.corrections_value / d.matched_value, 1) + ' do conciliado'],
    ['Ajustes, descontos, frete e taxas (fora da conciliação)', fmt(L.cancel_nonproduct_lines, 0), gbp(L.cancel_nonproduct_value), '—'],
  ]);
  const um = Object.entries(d.unmatched_by_month);
  chart($('nc-unm'), [{ x: um.map((_, i) => i), y: um.map(([, v]) => v), color: AMBER, width: 2, label: 'sem venda anterior' }],
    { height: 260, xLabel: 'mês da nota de crédito', yLabel: 'parte do valor', xFmt: v => (um[Math.round(v)] ? mlab(um[Math.round(v)][0]) : ''), yFmt: v => pct(v, 0) });
  const first = um[0][1], steady = um.slice(8).map(([, v]) => v).sort((a, b) => a - b)[Math.floor((um.length - 8) / 2)];
  $('nc-rec-note').textContent = `${pct(d.matched_value / d.credit_value, 1)} do valor das notas de crédito de produto encontra a venda que estorna. Em ${pct(d.price_equal_share, 0)} desse valor, o preço da nota é igual ao da venda. O que sobra se concentra no começo: em dezembro de 2009, ${pct(first, 0)} do valor estornado não tem venda anterior na base. São devoluções de compras feitas antes de a base começar, e a fração cai com o tempo. A partir de agosto de 2010 fica em torno de ${pct(steady, 0)}, com picos em abril e julho de 2011 causados por poucas notas grandes. Esse resíduo estável é o que uma conciliação de verdade mandaria investigar.`;

  const tot = H.value.reduce((a, b) => a + b, 0);
  bars($('nc-lag'), [{ label: 'Parte do valor estornado', bars: H.labels.map((l, i) => ({ name: l, v: H.value[i] / tot, color: i < 3 ? BLUE : GREY })) }]);
  const Q = d.lag_quantiles_lifo, F = d.lag_quantiles_fifo;
  $('nc-lag-note').textContent = `Metade das linhas de estorno chega em até ${fmt(Q['0.5'], 0)} dias e 90 % em até ${fmt(Q['0.9'], 0)} dias; ${pct(within30, 0)} do valor volta em até 30 dias. Por mês de venda, ${pct(d.lag_share_months[0], 0)} do valor estornado sai no próprio mês e ${pct(d.lag_share_months[1], 0)} no mês seguinte. Alocando as notas às vendas mais antigas, a mediana iria a ${fmt(F['0.5'], 0)} dias e o percentil 90 a ${fmt(F['0.9'], 0)}: quem compra o mesmo item muitas vezes torna a defasagem ambígua, e a regra de conciliação muda a curva que alimenta a provisão.`;

  const bt = d.backtest, xs = bt.map((_, i) => i);
  const iv = bt.filter(r => r.lo !== null);
  chart($('nc-bt'), [
    { x: xs, y: bt.map(r => r.actual), color: GREY, width: 2.2, label: 'estornado de fato' },
    { x: xs, y: bt.map(r => r.rate), color: BLUE, width: 2, label: 'taxa por defasagem' },
    { x: xs, y: bt.map(r => r.chain), color: AMBER, width: 1.6, label: 'chain-ladder' },
    { x: iv.map(r => bt.indexOf(r)), y: iv.map(r => r.lo), color: BLUE, width: 1, dash: '4 3', label: 'intervalo de 90 %' },
    { x: iv.map(r => bt.indexOf(r)), y: iv.map(r => r.hi), color: BLUE, width: 1, dash: '4 3' },
  ], { height: 300, xLabel: 'fechamento', yLabel: 'estornos dos 5 meses seguintes', xFmt: v => (bt[Math.round(v)] ? mlab(bt[Math.round(v)].cutoff) : ''), yFmt: v => k(v), yDomain: [0, 45000] });
  table('nc-err', ['Método', 'Erro absoluto médio', 'Viés médio', 'Erro relativo médio'],
    [['Taxa por defasagem', k(Sm.rate.mae), sgn(Sm.rate.bias / 1000, 1) + ' mil', pct(Sm.rate.mape, 0)],
      ['Chain-ladder', k(Sm.chain.mae), sgn(Sm.chain.bias / 1000, 1) + ' mil', pct(Sm.chain.mape, 0)],
      ['Sem provisão', k(Sm.zero.mae), sgn(Sm.zero.bias / 1000, 1) + ' mil', '100 %']]);
  const nIv = d.interval_cutoffs, cov = Math.round(d.coverage90 * nIv);
  $('nc-bt-note').textContent = `Sem provisão, o resultado de cada mês carrega em média ${k(Sm.zero.mae)} de estornos que pertencem a vendas já reconhecidas. A taxa por defasagem reduz esse erro para ${k(Sm.rate.mae)}, quase sem viés (${sgn(Sm.rate.bias / 1000, 1)} mil). O chain-ladder erra mais (${k(Sm.chain.mae)}) e perde para a taxa por defasagem em ${d.rate_better_months} dos 13 fechamentos. Uma explicação provável: o chain-ladder multiplica o acaso dos primeiros dias de cada mês, enquanto a taxa se apoia no volume faturado, mais estável. Os erros continuam grandes, cerca de ${pct(Sm.rate.mape, 0)} do valor real, porque poucas notas grandes dominam alguns meses: no início de 2011 os estornos dobraram. O intervalo de 90 % cobriu o valor real em ${cov} dos ${nIv} fechamentos em que pôde ser calculado. Em 30/11/2011, a provisão estimada é de ${k(P.estimate)}, com intervalo de ${k(P.lo)} a ${k(P.hi)} para vendas de ${k(P.sales_last3)} nos três meses anteriores.`;
  $('nc-status').textContent = '';
  document.getElementById('nc').dataset.state = 'ready';
}
