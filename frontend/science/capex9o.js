// Phase 9o — #021 reference-class forecasting of construction cost growth (root "cx"). USAspending, US Interior.
import { $, table, chart, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREY } from './ui.js';

const URL = '/data/capex-9o.json';
const set = (k, v) => { const e = document.querySelector(`#cx [data-k="${k}"]`); if (e) e.innerHTML = v; };
const up = (g, d = 1) => '+' + pct(g - 1, d);
const ci = c => `<small>[${pct(c[0], 1)}; ${pct(c[1], 1)}]</small>`;
const upci = c => `<small>[${up(c[0])}; ${up(c[1])}]</small>`;
const usd = v => v >= 1e6 ? 'US$ ' + fmt(v / 1e6, 1) + ' mi' : 'US$ ' + fmt(v / 1e3, 0) + ' mil';

export async function initCapex() {
  const d = (await getJSON(URL)).p021, R = d.rows, G = d.growth, O = d.oot, S = d.schedule, P = O.portfolio;
  const U = Object.fromEntries(O.uplifts.map(u => [u.q, u]));

  set('p80', `${up(U[0.8].uplift)} ${upci(U[0.8].ci)}`);
  set('cov', `${pct(U[0.8].coverage, 0)} ${ci(U[0.8].coverage_ci)}`);
  set('flat', pct(G.shares.unchanged, 0));
  set('time', `${fmt(S.q['0.5'], 2)} vez`);
  $('cx-kpi-note').textContent = `${fmt(R.contracts, 0)} contratos assinados entre os anos fiscais ${R.years[0]} e ${R.years[1]}, somando ${usd(R.value)} no momento da assinatura: ${fmt(R.by_group['Construção de estruturas'], 0)} de construção e ${fmt(R.by_group['Manutenção, reforma e reparo de imóveis'], 0)} de reforma e reparo.`;

  // ---- growth
  const H = G.hist, mids = H.edges.slice(0, -1).map((e, i) => (e + H.edges[i + 1]) / 2), counts = H.counts.slice();
  counts[0] += H.below; counts[counts.length - 1] += H.above;
  chart($('cx-hist'), [{ x: mids, y: counts, color: BLUE, dots: true, r: 3.5, label: 'contratos por faixa' }],
    { height: 300, xLabel: 'valor após 4 anos ÷ valor assinado', yLabel: 'contratos', xDomain: [0.8, 1.6], xFmt: v => fmt(v, 1), yFmt: v => fmt(v, 0),
      vlines: [{ x: U[0.5].uplift, label: 'P50' }, { x: U[0.8].uplift, label: 'P80', color: AMBER }, { x: U[0.9].uplift, label: 'P90', color: RED }] });
  const qrow = (lab, g) => [lab, up(g.q['0.5']), up(g.q['0.8']), up(g.q['0.9']), up(g.q['0.95']), up(g.mean), up(g.weighted)];
  table('cx-q', ['Prazo após a assinatura', 'P50', 'P80', 'P90', 'P95', 'Média', 'Ponderada pelo valor'],
    [qrow('1 ano', G.g1), qrow('2 anos', G.g2), qrow('4 anos', G.g4)]);
  table('cx-types', ['Recorte', 'Contratos', 'P50', 'P80', 'P90'],
    [...G.groups.map(x => [x.group, fmt(x.n, 0), up(x.p50), up(x.p80), up(x.p90)]),
      ...G.types.map(x => [`${x.type} (mediana ${usd(x.median_value)})`, fmt(x.n, 0), up(x.p50), up(x.p80), up(x.p90)])]);
  $('cx-grow-note').textContent = `A distribuição é muito torta. ${pct(G.shares.unchanged, 0)} dos contratos terminam os quatro anos com o valor assinado, e a mediana cresce só ${up(G.g4.q['0.5'])}. Mas ${pct(G.shares.up10, 0)} crescem mais de 10 %, ${pct(G.shares.up25, 0)} mais de 25 %, e o 5 % de cima passa de ${up(G.g4.q['0.95'], 0)}. Ponderado pelo valor, o crescimento é ${up(G.g4.weighted)}, acima da média por contrato, porque obras maiores crescem mais (correlação de Spearman entre valor assinado e crescimento de ${fmt(O.size_spearman, 2)}). O acréscimo chega cedo: ${pct(G.timing.by_1y, 0)} do crescimento de quatro anos já está lá no primeiro ano e ${pct(G.timing.by_2y, 0)} no segundo. Construção e reforma têm quase o mesmo P80. Ordens de compra, que são menores, crescem menos.`;

  // ---- out of time
  table('cx-up', ['Orçamento', 'Acréscimo (2016–2018)', 'Contratos de 2019–2021 dentro do orçamento', 'Esperado'],
    O.uplifts.map(u => [`P${Math.round(u.q * 100)}`, `${up(u.uplift)} ${upci(u.ci)}`, `${pct(u.coverage, 1)} ${ci(u.coverage_ci)}`, pct(u.q, 0)]));
  table('cx-size', ['Quartil de valor assinado', 'Contratos (2019–2021)', 'P80 do quartil', 'Cobertura com o P80 único', 'Cobertura com o P80 do quartil'],
    O.sizes.map((s, i) => [`${i + 1}º: ${usd(s.range[0])} a ${usd(s.range[1])}`, fmt(s.n_test, 0), up(s.own_p80), `${pct(s.pooled_cov, 0)} ${ci(s.pooled_cov_ci)}`, `${pct(s.own_cov, 0)} ${ci(s.own_cov_ci)}`]));
  const big = O.sizes[3], small = O.sizes[0], pin = O.pinball['0.8'];
  $('cx-oot-note').textContent = `A classe de referência passou no teste fora do tempo. O acréscimo P80 calculado com ${fmt(O.cal.n, 0)} contratos de 2016–2018 cobriu ${pct(U[0.8].coverage, 1)} dos ${fmt(O.test.n, 0)} contratos de 2019–2021, o P90 cobriu ${pct(U[0.9].coverage, 1)} e o P50 exatamente a metade. A distribuição do crescimento ficou estável entre os dois períodos. O acréscimo único falha por porte. Nas obras do quartil de cima (acima de ${usd(big.range[0])}), o P80 único cobre só ${pct(big.pooled_cov, 0)}. Nas menores, cobre ${pct(small.pooled_cov, 0)}, o que é dinheiro parado. Com o P80 de cada quartil, todas ficam entre ${pct(Math.min(...O.sizes.map(s => s.own_cov)), 0)} e ${pct(Math.max(...O.sizes.map(s => s.own_cov)), 0)}. Na perda quantílica média o ganho é pequeno (${fmt(pin.gain, 4)}, IC ${fmt(pin.gain_ci[0], 4)} a ${fmt(pin.gain_ci[1], 4)}). O que melhora é a distribuição do erro: deixa de concentrar o estouro nas obras grandes.`;

  // ---- portfolio
  table('cx-port', ['Como a contingência é calculada', 'P50', 'P80', 'P90', 'Onde caiu o real'], [
    ['P80 de cada contrato, somado', '—', up(P.per_contract_p80), '—', '—'],
    ['Programa, sorteando da classe inteira', up(P.naive['0.5']), up(P.naive['0.8']), up(P.naive['0.9']), `percentil ${fmt(P.naive_rank * 100, 0)}`],
    ['Programa, sorteando do mesmo porte', up(P.by_size['0.5']), up(P.by_size['0.8']), up(P.by_size['0.9']), `percentil ${fmt(P.by_size_rank * 100, 0)}`],
    ['Real em 2019–2021', '', '', '', up(P.actual)]]);
  $('cx-port-note').textContent = `A intuição é que a contingência de um programa seja bem menor que a soma das contingências de cada obra, porque os estouros não acontecem todos juntos. O cálculo ingênuo confirma isso: sorteando o crescimento da classe inteira, o P80 dos ${fmt(P.contracts, 0)} contratos de 2019–2021 juntos sai ${up(P.naive['0.8'])}, contra ${up(P.per_contract_p80)} de um contrato isolado. Só que o real foi ${up(P.actual)}, no percentil ${fmt(P.naive_rank * 100, 0)} desse sorteio. O erro está em ignorar o porte. As obras grandes pesam no total e crescem mais, então a média do programa é puxada para cima. Sorteando dentro do mesmo quartil de porte, o P80 do programa sobe para ${up(P.by_size['0.8'])}, quase o P80 de um contrato, e o real cai no percentil ${fmt(P.by_size_rank * 100, 0)}, perto do meio. Para quem orça um programa de CAPEX, a diversificação economiza menos do que parece quando o risco cresce com o tamanho. E choques comuns, como a inflação de materiais, ainda ficam fora de um sorteio independente.`;

  // schedule note appended to the growth section
  $('cx-grow-note').textContent += ` O prazo cresce mais que o valor. Em ${pct(S.extended, 0)} dos contratos de 2016–2019 o prazo final passou do assinado, e a mediana é ${fmt(S.q['0.5'], 2)} vez o prazo original (P80 ${fmt(S.q['0.8'], 1)} vezes). Os contratos prorrogados cresceram ${up(S.cost_up_when_extended)} na mediana; os que terminaram no prazo não mudaram de valor na mediana.`;

  $('cx-status').textContent = '';
  document.getElementById('cx').dataset.state = 'ready';
}
