// Phase 9q — #034 voluntary quits of US federal shop-floor and technical workers (root "qt"). OPM EHRI, FY2017–2026.
import { $, table, chart, forest, fmt, pct, sgn, getJSON, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/attrition-9q.json';
const set = (k, v) => { const e = document.querySelector(`#qt [data-k="${k}"]`); if (e) e.innerHTML = v; };
const COLORS = { shop_floor: RED, blue_service: AMBER, it: BLUE, eng_tech: GREEN, other: GREY };
const SHORT = { shop_floor: 'Ofícios industriais', blue_service: 'Operação e serviço', it: 'TI', eng_tech: 'Técnicos', other: 'Demais' };
const LOS = ['<1', '1-2', '2-3', '3-5', '5-10', '10-20', '20+'];
const LOS_TXT = ['<1', '1–2', '2–3', '3–5', '5–10', '10–20', '20+'];
const ORDER = ['shop_floor', 'blue_service', 'it', 'eng_tech', 'other'];

const pooled = (rows, g, lo, hi) => {
  const r = rows.filter(x => x.group === g && x.fy >= lo && x.fy <= hi);
  return r.reduce((s, x) => s + x.quits, 0) / r.reduce((s, x) => s + x.n, 0);
};

export async function initAttrition() {
  const d = (await getJSON(URL)).p034, R = d.rows, S = d.oot_summary, T = d.top_2024;
  const curve = (g, l) => d.los_curve.find(x => x.group === g && x.los === l);

  set('shop', pct(pooled(d.by_year, 'shop_floor', 2017, 2024), 1));
  set('first', pct(curve('shop_floor', '<1').rate, 1));
  set('it', pct(pooled(d.by_year, 'it', 2017, 2024), 1));
  set('dev', `${pct(S.glm, 0)} <small>regressão de Poisson</small>`);
  $('qt-kpi-note').textContent = `${fmt(R.person_years, 0)} pessoas-ano de servidores efetivos em tempo integral, de 2017 a 2026, e ${fmt(R.quits, 0)} pedidos de demissão. Desses, ${fmt(R.drp_quits, 0)} vieram do programa de demissão voluntária diferida de 2025. Os dados estão agregados em ${fmt(R.cells, 0)} células.`;

  // ---- tenure curve
  const groups = ORDER;
  chart($('qt-los'), groups.map(g => ({
    x: LOS.map((_, i) => i), y: LOS.map(l => curve(g, l).rate), color: COLORS[g], label: SHORT[g], width: g === 'shop_floor' ? 2.6 : 1.6,
    dash: g === 'other' ? '4 3' : undefined,
  })), { xLabel: 'anos de casa no início do ano', yLabel: 'pedidos de demissão em 12 meses', xFmt: i => LOS_TXT[i] ?? '', yFmt: v => pct(v, 0), yDomain: [0, 0.12] });
  forest($('qt-rr'), d.rate_ratios.map(r => ({ label: r.label, mean: Math.log10(r.rr), lo: Math.log10(r.lo), hi: Math.log10(r.hi),
    color: r.lo > 1 ? RED : r.hi < 1 ? GREEN : GREY, note: `${fmt(r.rr, 2)} [${fmt(r.lo, 2)}; ${fmt(r.hi, 2)}]` })),
    { xLabel: 'log₁₀ da razão de taxa (0 = sem efeito; 0,3 ≈ 2 vezes)', zero: true, d: 1, left: 330 });
  const RR = Object.fromEntries(d.rate_ratios.map(r => [r.feature, r]));
  const sf = curve('shop_floor', '<1'), sf20 = curve('shop_floor', '20+');
  $('qt-who-note').textContent = `O tempo de casa domina tudo. Nos ofícios industriais, ${pct(sf.rate, 1)} de quem tem menos de um ano pede demissão nos doze meses seguintes; com 20 anos ou mais, só ${pct(sf20.rate, 1)}. Com todos os fatores juntos, menos de um ano de casa multiplica a taxa por ${fmt(RR['los_<1'].rr, 1)} em relação a 10–20 anos, e ter menos de 25 anos de idade acrescenta só ${fmt(RR['age_<25'].rr, 2)} vez. O achado que muda a leitura é outro. Na taxa bruta, os ofícios industriais perdem mais gente que as demais ocupações: ${pct(pooled(d.by_year, 'shop_floor', 2017, 2024), 1)} contra ${pct(pooled(d.by_year, 'other', 2017, 2024), 1)} ao ano. Mas, olhando cada faixa de tempo de casa no gráfico, a linha vermelha fica abaixo da tracejada nos primeiros anos. No modelo, que compara pessoas de mesmo tempo de casa, idade e órgão, a razão é de ${fmt(RR.group_shop_floor.rr, 2)}. O chão de fábrica federal perde mais porque tem mais gente nova e está concentrado na Defesa (${fmt(RR.agency_dod.rr, 2)} vez), não porque o ofício em si espante. TI e técnicos de engenharia ficam abaixo da média (${fmt(RR.group_it.rr, 2)} e ${fmt(RR.group_eng_tech.rr, 2)}). Os ofícios de operação e serviço são os únicos acima (${fmt(RR.group_blue_service.rr, 2)}).`;

  // ---- years
  const years = [...new Set(d.by_year.map(r => r.fy))].sort((a, b) => a - b);
  chart($('qt-years'), groups.map(g => ({
    x: years, y: years.map(y => d.by_year.find(r => r.group === g && r.fy === y).rate), color: COLORS[g], label: SHORT[g],
    width: g === 'shop_floor' ? 2.6 : 1.6, dash: g === 'other' ? '4 3' : undefined,
  })), { xLabel: 'ano fiscal (outubro a setembro)', yLabel: 'pedidos de demissão no ano', xFmt: v => String(v), yFmt: v => pct(v, 0), yDomain: [0, 0.07],
    vlines: [{ x: 2022, label: 'pico de 2022' }, { x: 2025, label: 'programa de 2025' }] });
  table('qt-drp', ['Grupo', 'Taxa em 2024', 'Taxa em 2025', 'Pelo programa', 'Pedidos comuns', 'Parte do programa'],
    d.drp_2025.map(r => [d.groups[r.group], pct(r.rate_2024, 1), pct(r.rate_2025, 1), pct(r.drp_rate, 1), pct(r.other_rate, 1), pct(r.drp_share, 0)]));
  const D = Object.fromEntries(d.drp_2025.map(r => [r.group, r]));
  $('qt-year-note').textContent = `A taxa geral oscila com o mercado de trabalho. Em 2022, ano de alta demanda por mão de obra nos EUA, os ofícios industriais foram de ${pct(pooled(d.by_year, 'shop_floor', 2019, 2019), 1)} (2019) a ${pct(pooled(d.by_year, 'shop_floor', 2022, 2022), 1)}. Em 2025 o governo ofereceu um programa de demissão voluntária diferida, e o OPM marca essas saídas num campo próprio. O programa quase não alcançou o chão de fábrica. Em TI, a taxa saltou de ${pct(D.it.rate_2024, 1)} para ${pct(D.it.rate_2025, 1)}, e ${pct(D.it.drp_share, 0)} das saídas vieram do programa. Nos ofícios industriais foi de ${pct(D.shop_floor.rate_2024, 1)} para ${pct(D.shop_floor.rate_2025, 1)}, com ${pct(D.shop_floor.drp_share, 0)} pelo programa. A diferença combina com exceções por função essencial em estaleiros e depósitos, mas os dados não mostram o motivo.`;

  // ---- out of time
  const M = ['base', 'group', 'glm', 'hgb'];
  table('qt-oot', ['Ano previsto', 'Pedidos', ...M.map(k => d.methods[k]), 'Observado ÷ previsto (Poisson)', 'Pedidos nos 10 % de maior risco (Poisson)'],
    d.out_of_time.map(r => [r.fy + (r.fy >= 2025 ? ' *' : ''), fmt(r.quits, 0), ...M.map(k => k === 'base' ? 'referência' : pct(r.methods[k].deviance_explained, k === 'group' ? 1 : 0)),
      fmt(r.methods.glm.obs_over_pred, 2), pct(r.methods.glm.capture10, 0)]));
  const t25 = d.out_of_time.find(r => r.fy === 2025);
  const gr = d.out_of_time.filter(r => r.fy <= 2024).map(r => r.methods.group.deviance_explained);
  $('qt-test-note').textContent = `Cada ano de 2020 a 2024 foi previsto só com os três anteriores. A regressão de Poisson eliminou em média ${pct(S.glm, 0)} do desvio de quem usa a taxa geral do ano anterior. As árvores, ${pct(S.hgb, 0)}, uma vantagem de ${sgn(100 * S.hgb_minus_glm, 1)} pontos [${fmt(100 * S.hgb_minus_glm_ci[0], 1)}; ${fmt(100 * S.hgb_minus_glm_ci[1], 1)}], pequena e consistente. Separar só por grupo, sem tempo de casa e idade, quase não ajuda (${pct(Math.min(...gr), 0)} a ${pct(Math.max(...gr), 0)}). Os 10 % do quadro com maior risco previsto concentraram ${pct(S.capture10_glm, 0)} dos pedidos de demissão, ${fmt(S.capture10_glm / 0.1, 1)} vezes o acaso. Em 2024, ${pct(T.los_under3, 0)} dessas pessoas tinham menos de três anos de casa. O ponto fraco é o nível: a razão entre observado e previsto variou de ${fmt(S.obs_over_pred_range[0], 2)} a ${fmt(S.obs_over_pred_range[1], 2)}, porque o modelo não vê o mercado de trabalho do ano seguinte. Em 2025 e 2026 (*) a estrutura também quebrou: a variação explicada caiu para ${pct(t25.methods.glm.deviance_explained, 0)}. O programa seguiu o padrão de tempo de casa, com mais adesão entre os novos, mas atingiu escritórios e TI muito mais que os ofícios, invertendo a ordem habitual entre os grupos. (As adesões por aposentadoria não entram aqui, só os pedidos de demissão.) Para um gestor de manutenção, o uso que se sustenta é saber onde concentrar retenção (integração, mentoria, plano de carreira nos três primeiros anos), não prever quantos vão sair.`;

  $('qt-status').textContent = '';
  document.getElementById('qt').dataset.state = 'ready';
}
