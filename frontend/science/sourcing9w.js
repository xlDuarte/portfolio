// Phase 9w — #007 how Brazilian cities buy imported auto parts (root "oe"). Comex Stat municipal base, 2015-2025.
import { $, table, chart, forest, fmt, pct, getJSON, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/sourcing-9w.json';
const set = (k, v) => { const e = document.querySelector(`#oe [data-k="${k}"]`); if (e) e.innerHTML = v; };
const usd = v => v >= 1e9 ? `US$ ${fmt(v / 1e9, 1)} bi` : `US$ ${fmt(v / 1e6, 0)} mi`;
const pp = v => `${v > 0 ? '+' : ''}${fmt(v * 100, 1)}`;
const FEAT = { months: 'Meses com compra no ano', recency: 'Meses desde a última compra', log_value: 'Valor comprado (log)', share: 'Parte da origem na linha',
  log_origins: 'Número de origens da linha (log)', log_line: 'Tamanho da linha (log)', growth: 'Peso do último semestre', older: 'Já comprava no ano anterior', china: 'Origem China' };

export async function initSourcing() {
  const d = (await getJSON(URL)).p007, R = d.rows, Y = d.years, a = Y[0], z = Y[Y.length - 1], C = d.china, S = d.survival, G = d.regularity, M = d.breaks;
  const head = Object.fromEntries(d.headings.map(h => [h.heading, h])), city = Object.fromEntries(d.cities.map(c => [c.city, c]));
  const at = (k, m) => S.curves[k][S.months.indexOf(m)];

  set('value', usd(z.value));
  set('china', `${pct(a.china, 0)} → ${pct(z.china, 0)}`);
  set('monthly', pct(z.every_month_value, 0));
  set('year1', pct(at('all', 12), 0));
  set('check', `Conferência: nos ${R.pairs_equal} de ${R.pairs_checked} pares de posição e ano, a soma das cidades é igual ao total nacional publicado.`);
  $('oe-kpi-note').textContent = `${fmt(R.records, 0)} registros mensais de ${fmt(R.cities, 0)} cidades e ${fmt(R.origins, 0)} origens, de 2015 a 2025. Dez cidades fazem ${pct(R.top10_cities, 0)} das compras de 2025. Uma "linha" é uma cidade e um tipo de peça; uma "relação" é uma linha com um país de origem.`;

  // ---- origins
  const colors = [RED, BLUE, GREEN, AMBER, GREY, '#6b4fa0'];
  chart($('oe-origins'), d.origins.map((o, i) => ({ x: Y.map(y => y.year), y: o.share, label: o.country, color: colors[i], width: i ? 1.8 : 2.8 })),
    { xLabel: 'ano', yLabel: 'parte do valor importado', yDomain: [0, 0.25], yFmt: v => pct(v, 0), xFmt: v => String(Math.round(v)) });
  table('oe-head', ['Tipo de peça', 'Valor', 'Origem principal', 'HHI do país', 'HHI médio das linhas', 'China (p.p.)', 'Troca de origem nas mesmas linhas', 'Mudança de peso entre linhas'],
    d.headings.map(h => [`${h.name} <small>${h.heading}</small>`, usd(h.value), `${h.top} (${pct(h.top_share, 0)})`, fmt(h.hhi_country, 2), fmt(h.hhi_lines, 2), pp(h.china.end - h.china.start), pp(h.china.within), pp(h.china.between)]));
  $('oe-orig-note').textContent = `A parte da China dobrou em dez anos, de ${pct(C.start, 1)} para ${pct(C.end, 1)}. A decomposição mostra como: ${fmt(C.within * 100, 1)} dos ${fmt((C.end - C.start) * 100, 1)} pontos vieram de linhas que já existiam em 2015 e trocaram de origem. O crescimento das linhas que já compravam mais da China explica ${fmt(C.between * 100, 1)} ponto, e linhas novas, ${fmt(C.entry * 100, 1)}. Ou seja, a mudança aconteceu principalmente dentro de linhas antigas, não pela chegada de linhas novas. Em pneus ela já faz ${pct(head['4011'].china.end, 0)} do valor; em motores a diesel, quase não avançou (${pp(head['8408'].china.end - head['8408'].china.start)} p.p.).`;

  // ---- frequency and concentration
  table('oe-years', ['Ano', 'Valor', 'Cidades', 'Linhas', 'Linhas com compra todo mês', 'Valor dessas linhas', 'Linhas com uma só origem', 'HHI médio (por valor)', 'Valor com mais de 80 % de uma origem'],
    Y.filter(y => [2015, 2017, 2019, 2020, 2021, 2023, 2025].includes(y.year)).map(y => [String(y.year), usd(y.value), fmt(y.cities, 0), fmt(y.lines, 0), pct(y.every_month_lines, 0), pct(y.every_month_value, 0), pct(y.single_origin_lines, 0), fmt(y.hhi_lines, 2), pct(y.dependent_value, 0)]));
  table('oe-cities', ['Cidade', 'Valor', 'Parte do total', 'Origens', 'HHI 2015', 'HHI 2025', 'Origem principal'],
    d.cities.map(c => [c.city, usd(c.value), pct(c.share, 1), fmt(c.origins, 0), c.hhi_first === null ? '—' : fmt(c.hhi_first, 2), fmt(c.hhi, 2), `${c.top} (${pct(c.top_share, 0)})`]));
  const an = city['Anápolis - GO'], pi = city['Piracicaba - SP'];
  $('oe-freq-note').textContent = `São dois mundos. Só ${pct(z.every_month_lines, 0)} das linhas compram todos os meses, mas elas respondem por ${pct(z.every_month_value, 0)} do valor: é a compra programada da indústria. Das outras, muitas são compras avulsas, e ${pct(z.single_origin_lines, 0)} de todas as linhas usam uma única origem. O país como um todo é diversificado (HHI de ${fmt(z.hhi_country, 2)}), mas cada linha não é (${fmt(z.hhi_lines, 2)} em média, o equivalente a menos de 3 origens de mesmo peso). Olhar só o total nacional esconde essa dependência. ${pct(z.dependent_value, 0)} do valor está em linhas com mais de 80 % vindos de um só país.${an && pi ? ` Os casos vão em direções opostas: Anápolis concentra ${pct(an.top_share, 0)} em ${an.top}, enquanto Piracicaba reduziu o HHI de ${fmt(pi.hhi_first, 2)} para ${fmt(pi.hhi, 2)}.` : ''} Concentração também anda junto com irregularidade: comparando a mesma linha em anos diferentes, passar de muitas origens para uma só vem com variação ${fmt(G.within[0] * 100, 0)} pontos maior [${fmt(G.within[1] * 100, 0)}; ${fmt(G.within[2] * 100, 0)}] entre os trimestres do ano seguinte (a mediana é ${fmt(G.median_cv * 100, 0)} %). É associação, não efeito provado.`;

  // ---- survival
  chart($('oe-surv'), [['large', 'US$ 50 mil ou mais', BLUE], ['medium', 'US$ 1 mil a 50 mil', AMBER], ['small', 'menos de US$ 1 mil', GREY]]
    .map(([k, label, color]) => ({ x: [0, ...S.months], y: [1, ...S.curves[k]], label, color, width: 2.2 })),
  { xLabel: 'meses desde a primeira compra', yLabel: 'relações ainda ativas', yDomain: [0, 1], yFmt: v => pct(v, 0), xFmt: v => fmt(v, 0), vlines: [{ x: 12, label: '1 ano' }] });
  $('oe-surv-note').textContent = `A maioria das relações novas é um teste ou uma compra avulsa: em ${pct(S.one_month, 0)} dos ${fmt(S.spells, 0)} períodos de compra houve um único mês com importação. Depois de um ano, ${pct(at('all', 12), 0)} seguem ativas; depois de cinco, ${pct(at('all', 60), 0)}. O tamanho da primeira compra já separa os casos: com US$ 50 mil ou mais no primeiro mês, ${pct(at('large', 12), 0)} passam de um ano, contra ${pct(at('small', 12), 0)} quando ela fica abaixo de US$ 1 mil. Quem sobrevive ao primeiro ano tende a ficar: a curva cai cada vez mais devagar.`;

  // ---- breaks
  const m = M.models, ci = v => `<small>[${fmt(v[0], 3)}; ${fmt(v[1], 3)}]</small>`;
  table('oe-model', ['Modelo', 'AUC [IC 95 %]', 'Fins nos 10 % de maior risco', 'Taxa nesse grupo', 'Brier', 'Inclinação da calibração'],
    [['Só a frequência de compra', m.frequency], ['Regressão logística', m.logit], ['Árvores com gradiente', m.trees]]
      .map(([k, x]) => [k, `${fmt(x.auc, 3)} ${ci(x.auc_ci)}`, pct(x.top10_share, 0), pct(x.top10_rate, 0), fmt(x.brier, 3), fmt(x.slope, 2)]));
  const sig = o => o.lo > 1 ? RED : o.hi < 1 ? BLUE : GREY;
  forest($('oe-or'), M.odds_ratios.map(o => ({ label: FEAT[o.feature], mean: Math.log(o.or), lo: Math.log(o.lo), hi: Math.log(o.hi), color: sig(o), note: `${fmt(o.or, 2)} [${fmt(o.lo, 2)}; ${fmt(o.hi, 2)}]` })),
    { left: 230, rowH: 24, d: 1, xLabel: 'log da razão de chances (0 = sem diferença)' });
  const g = M.logit_minus_frequency, t = M.trees_minus_logit;
  $('oe-risk-note').textContent = `Entre as relações regulares, ${pct(M.test.rate, 0)} acabam a cada ano, mas elas somam só ${pct(M.test.lost_value, 1)} do valor: as compras grandes raramente param de uma vez. O risco é previsível. Só contar em quantos meses houve compra dá AUC de ${fmt(m.frequency.auc, 2)}; somar há quanto tempo foi a última compra e as outras variáveis acrescenta ${fmt(g.diff, 3)} [${fmt(g.ci[0], 3)}; ${fmt(g.ci[1], 3)}]. As árvores não melhoram a regressão (${fmt(t.diff, 3)} [${fmt(t.ci[0], 3)}; ${fmt(t.ci[1], 3)}]). Acompanhando só os 10 % de maior risco, uma equipe encontraria ${pct(m.logit.top10_share, 0)} das relações que vão parar. O valor comprado, sozinho, não protege depois de descontada a frequência.`;

  $('oe-status').textContent = '';
  document.getElementById('oe').dataset.state = 'ready';
}
