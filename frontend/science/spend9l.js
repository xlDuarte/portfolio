// Phase 9l — #089 spend analytics (root "gs"). Real contract actions of the US Department of the Interior, USAspending.
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/spend-9l.json';
const set = (k, v) => { const e = document.querySelector(`#gs [data-k="${k}"]`); if (e) e.innerHTML = v; };
const bn = v => 'US$ ' + fmt(v / 1e9, 1) + ' bi';
const mi = v => 'US$ ' + fmt(v / 1e6, 0) + ' mi';
const k$ = v => fmt(v / 1000, 0) + ' mil';
const ci = (c, d = 0) => `<small>[${pct(c[0], d)}; ${pct(c[1], d)}]</small>`;
const sci = (s, d = 0) => `${pct(s.p, d)} ${ci(s.ci, d)}`;
const num = (v, d = 0) => fmt(v, d);
const nci = (c, d = 0) => `<small>[${num(c[0], d)}; ${num(c[1], d)}]</small>`;

function bunchChart(svg, e, t, color) {
  const x = e.edges.map(v => (v - 1250) / 1000);
  chart(svg, [
    { x, y: e.counts, color, dots: true, r: 3, opacity: 0.85, label: 'contratos por faixa' },
    { x, y: e.fit, color: GREY, dash: '5 3', label: 'esperado sem o limite' }],
  { height: 280, xLabel: 'valor do contrato na assinatura (US$ mil)', yLabel: 'contratos', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: t / 1000, label: `limite de US$ ${t / 1000} mil`, color: RED }] });
}

export async function initSpend() {
  const d = (await getJSON(URL)).p089, R = d.rows, Mp = d.map, C = d.competition, T = d.threshold, Y = d.year_end;
  const yrs = Mp.years, last = yrs[yrs.length - 1], E = T.estimates;
  const a250 = E.after_250000, b150 = E.before_150000, a150 = E.after_150000, b250 = E.before_250000, own = E.after_250000_own_funds;
  const meanPeak = Y.years.reduce((s, y) => s + y.peak_share, 0) / Y.years.length;

  set('total', bn(R.obligated));
  set('for80', `${pct(last.for80_share, 1)} <small>(${fmt(last.for80, 0)} de ${fmt(last.suppliers, 0)})</small>`);
  set('bunch', `+${pct(a250.excess_share, 0)} ${ci(a250.ci.excess_share)}`);
  set('peak', `${pct(meanPeak, 0)} <small>(semana média: 1,9 %)</small>`);
  $('gs-kpi-note').textContent = `${fmt(R.award_transactions, 0)} ações de contrato de out/2015 a set/2025, das quais ${fmt(R.new_awards, 0)} são contratos novos. ${pct(R.other_funds, 0)} do valor foi contratado pelo Interior com dinheiro de outros órgãos. Valores em dólares correntes, empenho líquido de cancelamentos.`;

  // ---- map
  table('gs-years', ['Ano fiscal', 'Empenhado', 'Ações', 'Fornecedores', '10 maiores', 'Fornecedores para 80 % do gasto', 'Gini'],
    yrs.map(y => [y.fy, bn(y.obligated), fmt(y.actions, 0), fmt(y.suppliers, 0), pct(y.top10, 0), `${fmt(y.for80, 0)} (${pct(y.for80_share, 1)})`, fmt(y.gini, 2)]));
  chart($('gs-lorenz'), [
    { x: Mp.lorenz.x, y: Mp.lorenz.y, color: BLUE, width: 2.2, label: `fornecedores em ${Mp.lorenz_fy}` },
    { x: [0, 1], y: [0, 1], color: GREY, dash: '4 3', label: 'todos iguais' }],
  { height: 300, xLabel: 'parcela dos fornecedores, do menor para o maior', yLabel: 'parcela do gasto', xDomain: [0, 1], yDomain: [0, 1], xFmt: v => pct(v, 0), yFmt: v => pct(v, 0) });
  table('gs-cats', ['Categoria', 'Parte do gasto', 'Fornecedores', 'Maior fornecedor', '5 maiores', 'HHI'],
    [...Mp.categories.map(c => [c.category, pct(c.share, 1), fmt(c.suppliers, 0), pct(c.top1, 0), pct(c.top5, 0), fmt(c.hhi, 0)]),
      ['Demais categorias', pct(Mp.categories_rest, 1), '', '', '', '']]);
  table('gs-top', ['Fornecedor (matriz)', 'Parte do gasto do ano', 'Categoria principal'], Mp.top_suppliers.map(s => [s.name, pct(s.share, 1), s.category]));
  const soc = Mp.categories.find(c => c.category === 'Serviços sociais');
  $('gs-map-note').textContent = `O gasto tem uma cauda enorme: no último ano, ${fmt(last.suppliers, 0)} fornecedores receberam empenho, e ${fmt(last.for80, 0)} deles, ${pct(last.for80_share, 1)}, levaram 80 % do valor. O Gini fica perto de 0,9 em todos os anos. Mesmo assim, nenhum fornecedor domina: os dez maiores somam de ${pct(Math.min(...yrs.map(y => y.top10)), 0)} a ${pct(Math.max(...yrs.map(y => y.top10)), 0)} do ano, e o HHI do órgão inteiro fica abaixo de 100. A concentração aparece dentro das categorias, que é onde se negocia. Serviços sociais tem ${fmt(soc.suppliers, 0)} fornecedores e o maior fica com ${pct(soc.top1, 0)}. Educação e treinamento passa de 900 no HHI. Construção, TI e serviços profissionais ficam abaixo de 250. A cauda longa é o argumento clássico para consolidar compras pequenas. O HHI baixo por categoria mostra que o risco de depender de um só fornecedor é localizado.`;

  // ---- competition
  table('gs-comp', ['Ano fiscal', 'Contratos novos', 'Sem concorrência (nº)', 'Sem concorrência (US$)', 'Uma só proposta, entre os disputados', 'Idem, em US$'],
    C.years.map(y => [y.fy, fmt(y.awards, 0), sci(y.not_competed), pct(y.not_competed_usd, 0), sci(y.one_offer), pct(y.one_offer_usd, 0)]));
  table('gs-comp-cat', ['Categoria', 'Contratos disputados', 'Uma só proposta', 'Mediana de propostas'],
    C.categories.map(c => [c.category, fmt(c.awards, 0), sci(c.one_offer), fmt(c.median_offers, 0)]));
  const c0 = C.years[0], cL = C.years[C.years.length - 1], ae = C.categories[0];
  $('gs-comp-note').textContent = `Cerca de um terço dos contratos disputados recebe uma só proposta, de ${pct(Math.min(...C.years.map(y => y.one_offer.p)), 0)} a ${pct(Math.max(...C.years.map(y => y.one_offer.p)), 0)} conforme o ano. Em valor, essa parcela caiu de ${pct(c0.one_offer_usd, 0)} em ${c0.fy} para ${pct(cL.one_offer_usd, 0)} em ${cL.fy}. A categoria muda o quadro. Em ${ae.category.toLowerCase()}, ${pct(ae.one_offer.p, 0)} têm uma só proposta, mas isso é o esperado: a lei americana manda escolher esses serviços por qualificação e negociar o preço com a empresa mais bem classificada (Lei Brooks, FAR 36.6). Comparar a taxa de proposta única entre categorias sem saber a regra de cada uma dá ranking errado. A parcela de contratos sem concorrência ficou entre 17 % e 21 % de 2016 a 2024 e subiu para ${pct(cL.not_competed.p, 0)} em ${cL.fy}. A base não traz o motivo.`;

  // ---- threshold
  const S = T.series, sx = S.map(s => s.fy);
  const sser = (t, color, label) => ({ x: sx, y: S.map(s => s[t].p), band: { lo: S.map(s => s[t].ci[0]), hi: S.map(s => s[t].ci[1]) }, color, label });
  chart($('gs-share'), [sser('150000', AMBER, 'em torno de US$ 150 mil'), sser('250000', BLUE, 'em torno de US$ 250 mil')],
    { height: 300, xLabel: 'ano fiscal', yLabel: 'parcela logo abaixo', yDomain: [0.35, 0.8], xFmt: v => String(Math.round(v)), yFmt: v => pct(v, 0),
      hlines: [{ y: 0.5 }], vlines: [{ x: 2018.67, label: 'novo limite (jun/2018)' }] });
  bunchChart($('gs-before'), b150, 150000, AMBER);
  bunchChart($('gs-after'), a250, 250000, BLUE);
  const row = (lab, e) => [lab, fmt(e.n, 0), `${fmt(e.B, 0)} ${nci(e.ci.B)}`, `${pct(e.excess_share, 0)} ${ci(e.ci.excess_share)}`, `${fmt(e.b, 2)} ${nci(e.ci.b, 2)}`];
  const PA = T.placebo.after.map(p => p.b);
  table('gs-bunch', ['Período e valor', 'Contratos a até US$ 100 mil do valor', 'Contratos em excesso (B)', 'Excesso sobre o esperado', 'b (excesso em faixas de US$ 2.500)'], [
    row('Antes, US$ 150 mil (limite em vigor)', b150), row('Antes, US$ 250 mil', b250),
    row('Depois, US$ 150 mil', a150), row('Depois, US$ 250 mil (limite em vigor)', a250),
    row('Depois, US$ 250 mil, só dinheiro do Interior', own),
    [`Placebo: 10 valores sem limite, depois`, '', '', '', `${fmt(Math.min(...PA), 2)} a ${fmt(Math.max(...PA), 2)}`]]);
  const SB = T.sides.below, SA = T.sides.above;
  table('gs-sides', ['', 'Contratos', 'Procedimento simplificado', 'Uma só proposta, entre os disputados', 'Cresceram mais de 10 % depois'], [
    ['US$ 240–250 mil', fmt(SB.awards, 0), sci(SB.simplified), sci(SB.one_offer), sci(SB.grew10)],
    ['US$ 250–260 mil', fmt(SA.awards, 0), sci(SA.simplified), sci(SA.one_offer), sci(SA.grew10)]]);
  $('gs-sat-note').textContent = `Acima do limite de compra simplificada, o contrato exige um processo mais longo e mais exigências. Os dados mostram que os valores reagem a isso. Até maio de 2018, havia ${fmt(b150.B, 0)} contratos a mais que o esperado nos US$ 15 mil abaixo de US$ 150 mil, ${pct(b150.excess_share, 0)} acima da densidade sem limite. Quando o limite subiu, o amontoamento mudou de lugar. Em 250 mil, o excesso passou a ${fmt(a250.B, 0)} contratos, +${pct(a250.excess_share, 0)} (IC ${pct(a250.ci.excess_share[0], 0)} a ${pct(a250.ci.excess_share[1], 0)}). Em 150 mil, o b caiu de ${fmt(b150.b, 2)} para ${fmt(a150.b, 2)}, com intervalo que encosta no zero. Os valores redondos sem limite nenhum, como placebo, dão b entre ${fmt(Math.min(...PA), 2)} e ${fmt(Math.max(...PA), 2)}. O ${fmt(a250.b, 2)} em 250 mil fica fora dessa faixa, e o resultado se mantém só com dinheiro do Interior. Antes da mudança já havia um pouco de excesso em 250 mil (b = ${fmt(b250.b, 2)}), compatível com órgãos que adotaram o novo valor por desvio antes de junho de 2018. Logo abaixo do limite, o procedimento simplificado é mais comum, ${pct(SB.simplified.p, 0)} contra ${pct(SA.simplified.p, 0)}. Proposta única e crescimento posterior não diferem com segurança. Os dados não sustentam a ideia de que os contratos logo abaixo sejam inflados depois por aditivos.`;

  // ---- year end
  const W = [...Y.weeks].sort((a, b) => b.week - a.week);
  chart($('gs-weeks'), [{ x: W.map(w => -w.week), y: W.map(w => w.mean), band: { lo: W.map(w => w.min), hi: W.map(w => w.max) }, color: BLUE, width: 2, label: 'média 2016–2025' }],
    { height: 300, xLabel: 'semanas até 30 de setembro (0 = últimos 7 dias)', yLabel: 'parcela do ano', xDomain: [-51, 0], yFmt: v => pct(v, 0), xFmt: v => fmt(v, 0),
      hlines: [{ y: 1 / 52 }] });
  table('gs-ye', ['Ano fiscal', 'Últimos 7 dias / resto (por dia)', 'Idem, só dinheiro do Interior', 'Idem, contratos novos', 'Penúltima semana', 'Setembro'],
    Y.years.map(y => [y.fy, fmt(y.ratio, 2), fmt(y.ratio_own_funds, 2), fmt(y.ratio_new, 2), pct(y.peak_share, 1), pct(y.september, 0)]));
  const L3 = Y.sides.last30, RS = Y.sides.rest;
  table('gs-ye-sides', ['Assinados', 'Contratos novos', 'Sem concorrência (nº)', 'Sem concorrência (US$)', 'Uma só proposta', 'Valor mediano'], [
    ['Nos 30 últimos dias', fmt(L3.awards, 0), sci(L3.not_competed, 1), pct(L3.not_competed_usd, 1), sci(L3.one_offer, 1), 'US$ ' + k$(L3.median_award)],
    ['No resto do ano', fmt(RS.awards, 0), sci(RS.not_competed, 1), pct(RS.not_competed_usd, 1), sci(RS.one_offer, 1), 'US$ ' + k$(RS.median_award)]]);
  const y0 = Y.years[0], yL = Y.years[Y.years.length - 1], BM = Y.benchmark;
  $('gs-ye-note').textContent = `O pico do ano não é a última semana. Em todos os dez anos, a semana de maior empenho é a penúltima, de 17 a 23 de setembro, com ${pct(Math.min(...Y.years.map(y => y.peak_share)), 0)} a ${pct(Math.max(...Y.years.map(y => y.peak_share)), 0)} do ano, contra 1,9 % numa semana média. Setembro sozinho leva de ${pct(Math.min(...Y.years.map(y => y.september)), 0)} a ${pct(Math.max(...Y.years.map(y => y.september)), 0)} do ano. A medida de Liebman e Mahoney, que olha os últimos 7 dias, deu ${fmt(BM.ratio, 1)} vezes para o governo inteiro em 2004–2009. No Interior ela sobe de ${fmt(y0.ratio, 2)} em ${y0.fy} para ${fmt(yL.ratio, 2)} em ${yL.fy}. A corrida existe, mas termina uma semana antes, o que é compatível com prazos internos de encerramento de compras. O gasto de fim de ano não parece mais frágil pelos sinais disponíveis aqui. Os contratos de setembro têm menos dispensa de concorrência em número (${pct(L3.not_competed.p, 1)} contra ${pct(RS.not_competed.p, 1)}) e a mesma taxa de proposta única (${pct(L3.one_offer.p, 1)} contra ${pct(RS.one_offer.p, 1)}). São maiores, com mediana de US$ ${k$(L3.median_award)} contra US$ ${k$(RS.median_award)}. Liebman e Mahoney acharam a perda de qualidade em notas de projetos de TI, um dado que esta base não tem.`;

  $('gs-status').textContent = '';
  document.getElementById('gs').dataset.state = 'ready';
}
