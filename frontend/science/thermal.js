// Phase 5b — furnace heat balance and machining energy (#029, root "fu"), bath kinetics and
// concentrate replenishment (#070, root "bh").
import { $, table, chart, bars, el, text, clear, fmt, pct, getJSON, INK, SLATE, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/thermal.json';
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.textContent = v; };
let cache;
const data = () => (cache ||= getJSON(URL));

// Diverging horizontal bars for coefficients in [-1, 1].
function diverging(svg, rows) {
  clear(svg);
  const W = 760, rh = 24, H = 30 + rows.length * rh + 30;
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const l = 270, r = W - 40, mid = (l + r) / 2, x = v => mid + v * (r - l) / 2;
  [-1, -0.5, 0, 0.5, 1].forEach(v => {
    el('line', { x1: x(v), x2: x(v), y1: 20, y2: H - 30, stroke: v === 0 ? SLATE : '#e3e6ea' }, svg);
    text(svg, x(v), H - 12, fmt(v, 1), { 'text-anchor': 'middle', 'font-size': 10.5, fill: SLATE });
  });
  rows.forEach((row, i) => {
    const y = 24 + i * rh;
    el('rect', { x: Math.min(x(0), x(row.v)), y, width: Math.max(Math.abs(x(row.v) - x(0)), 1), height: rh - 8, fill: row.v >= 0 ? RED : BLUE, opacity: 0.85 }, svg);
    text(svg, l - 10, y + 12, row.name, { 'text-anchor': 'end', 'font-size': 11, fill: INK });
    text(svg, row.v >= 0 ? x(row.v) + 6 : x(row.v) - 6, y + 12, fmt(row.v, 2), { 'text-anchor': row.v >= 0 ? 'start' : 'end', 'font-size': 10.5, fill: SLATE });
  });
}

function histogram(svg, counts, edges, { xLabel, color = BLUE, marks = [] }) {
  clear(svg);
  const W = 760, H = 240, box = { l: 52, r: W - 14, t: 20, b: H - 40 };
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const x = v => box.l + (v - edges[0]) / (edges[edges.length - 1] - edges[0]) * (box.r - box.l);
  const max = Math.max(...counts), y = v => box.b - v / max * (box.b - box.t);
  counts.forEach((c, i) => el('rect', { x: x(edges[i]) + 0.5, y: y(c), width: Math.max(x(edges[i + 1]) - x(edges[i]) - 1, 1), height: box.b - y(c), fill: color, opacity: 0.75 }, svg));
  el('line', { x1: box.l, x2: box.r, y1: box.b, y2: box.b, stroke: SLATE }, svg);
  const n = 6, step = (edges[edges.length - 1] - edges[0]) / n;
  for (let i = 0; i <= n; i++) { const v = edges[0] + i * step; text(svg, x(v), box.b + 16, fmt(v, 0), { 'text-anchor': 'middle', 'font-size': 10.5, fill: SLATE }); }
  text(svg, (box.l + box.r) / 2, H - 6, xLabel, { 'text-anchor': 'middle', 'font-size': 11, fill: SLATE });
  marks.forEach(m => {
    el('line', { x1: x(m.v), x2: x(m.v), y1: box.t, y2: box.b, stroke: m.color || INK, 'stroke-dasharray': '3 3' }, svg);
    text(svg, x(m.v) + 4, box.t + 10, m.label, { 'font-size': 10.5, fill: m.color || INK });
  });
}

// ---------------------------------------------------------------- #029
export async function initFurnace() {
  const d = await data(), f = d.furnace, m = d.machining, E = f.energy_kwh;
  set('fu', 'kwht', `${fmt(f.kwh_per_t, 0)} kWh/t`);
  set('fu', 'eff', pct(f.efficiency, 0));
  set('fu', 'cycle', `${fmt(f.t_cycle_h, 2)} h`);
  set('fu', 'ratio', `${fmt(m.per_m_bar.furnace_kwh / m.per_m_bar.turning_kwh, 1)} ×`);
  $('fu-kpi-note').textContent = `Forno elétrico hipotético de ${f.furnace.inner_m.join(' × ')} m, a ${fmt(f.furnace.T_set, 0)} °C, com ${fmt(f.furnace.P_max_kw, 0)} kW instalados; carga de ${fmt(f.charge.mass, 0)} kg de barras de aço Ø${fmt(f.charge.diameter_mm, 0)} mm, aquecidas até o núcleo chegar a ${fmt(f.charge.T_core_target, 0)} °C e mais ${fmt(f.charge.soak_min, 0)} min de encharque. A última razão compara a energia do tratamento térmico com a de um passe de desbaste no torno, por metro de barra. Faixa de 90 % da energia por tonelada pelas incertezas dos parâmetros: ${fmt(f.mc.p5, 0)} a ${fmt(f.mc.p95, 0)} kWh/t.`;
  const c = f.cycle;
  chart($('fu-cycle'), [
    { x: c.t_min, y: c.T_chamber, color: RED, width: 1.6, label: 'câmara' },
    { x: c.t_min, y: c.T_surf, color: AMBER, width: 1.6, label: 'superfície da barra' },
    { x: c.t_min, y: c.T_core, color: BLUE, width: 1.8, label: 'núcleo da barra' },
  ], { height: 300, xLabel: 'minutos desde a carga', yLabel: 'temperatura (°C)', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: f.t_core_h * 60, color: SLATE, label: 'núcleo no alvo' }], hlines: [{ y: 735, color: GREY, label: '' }] });
  chart($('fu-power'), [{ x: c.t_min, y: c.P_kw, color: INK, width: 1.6, label: 'potência elétrica' }],
    { height: 220, xLabel: 'minutos desde a carga', yLabel: 'kW', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0), yDomain: [0, f.furnace.P_max_kw * 1.1],
      hlines: [{ y: f.furnace.P_max_kw, color: RED, label: '' }] });
  $('fu-power-note').textContent = `Nos primeiros ${fmt(f.power_limited_min, 0)} min a carga fria pede mais do que os ${fmt(f.furnace.P_max_kw, 0)} kW instalados e a câmara cai abaixo do ponto de ajuste; a linha cinza do gráfico de temperatura marca 735 °C, onde o calor específico do aço tem o pico da transformação (EN 1993-1-2) e o núcleo desacelera.`;
  const parts = [['Carga (útil)', E.charge, BLUE], ['Paredes', E.wall, AMBER], ['Porta: radiação', E.door_rad, RED], ['Porta: troca de ar', E.door_conv, GREY]];
  bars($('fu-sankey'), [{ label: `Energia de um ciclo: ${fmt(E.total, 1)} kWh`, bars: parts.map(([n, v, col]) => ({ name: `${n} (${fmt(v, 1)} kWh)`, v: v / E.total, color: col })) }]);
  $('fu-closure').textContent = `Fechamento do balanço: a energia elétrica integrada difere da soma das parcelas em ${fmt(f.closure_pct, 2)} %. A entalpia da carga pelo calor específico da norma, de 25 °C até a temperatura média final de ${fmt(f.T_mean_final, 0)} °C, dá ${fmt(f.enthalpy_check_kwh, 1)} kWh; a simulação acumulou ${fmt(E.charge, 1)} kWh.`;
  table('fu-walls', ['Face', 'Área média (m²)', 'Fluxo (W/m²)', 'Carcaça (°C)', 'Interfaces (°C)', 'Perda (kW)'],
    f.walls.map(w => [w.name, fmt(w.area, 2), fmt(w.q, 0), fmt(w.Ts, 1), w.interfaces.map(t => fmt(t, 0)).join(' → '), fmt(w.Q_kw, 2)]));
  table('fu-layers', ['Camada', 'Espessura (mm)', 'k na face quente', 'k na face fria', 'Face quente (°C)', 'Limite de serviço (°C)'],
    f.layers.map(l => [l.name, fmt(l.L_mm, 0), fmt(l.k_hot, 3), fmt(l.k_cold, 3), fmt(l.T_hot, 0), fmt(l.T_limit, 0)]));
  const dr = f.door;
  $('fu-door').textContent = `Porta aberta (${f.furnace.door_m.join(' × ')} m numa parede de ${fmt(f.furnace.wall_mm, 0)} mm): fator de forma entre as faces da abertura F₁₂ = ${fmt(dr.F12, 3)}, fator de troca com batentes rerradiantes (1 + F₁₂)/2 = ${fmt(dr.Fbar, 3)}, radiação de ${fmt(dr.rad_kw, 1)} kW. A troca de ar pela porta (${fmt(dr.V_m3s, 2)} m³/s) leva ${fmt(dr.conv_kw, 1)} kW com o gás da câmara a ${fmt(dr.T_gas, 0)} °C, limitado pelo calor que o revestimento consegue passar ao ar que entra. Se o ar saísse à temperatura do forno seriam ${fmt(dr.conv_unlimited_kw, 0)} kW, mais que a potência instalada: o limite é o que torna a estimativa física.`;
  histogram($('fu-mc'), f.mc.hist, f.mc.edges, { xLabel: `energia por tonelada (kWh/t), ${f.mc.n} sorteios`, marks: [{ v: f.kwh_per_t, label: 'caso base', color: RED }] });
  diverging($('fu-srrc'), Object.entries(f.mc.srrc).map(([name, v]) => ({ name, v })).sort((a, b) => Math.abs(b.v) - Math.abs(a.v)));
  $('fu-srrc-note').textContent = `Coeficientes de regressão padronizados nos postos (R² = ${fmt(f.mc.r2, 2)}): quanto a energia por tonelada sobe (vermelho) ou desce (azul), em desvios-padrão, para um desvio-padrão do parâmetro. Faixas sorteadas uniformes, descritas no método.`;
  table('fu-weekend', ['Parada (h)', 'Desligado por (h)', 'Reaquecimento (h)', 'Face quente mínima (°C)', 'Manter quente (kWh)', 'Desligar e reaquecer (kWh)', 'Economia (kWh)'],
    f.weekend.map(w => [fmt(w.stop_h, 0), fmt(w.off_h, 1), fmt(w.reheat_h, 1), fmt(w.T_face_min, 0), fmt(w.hold_kwh, 0), fmt(w.off_kwh, 0), `<strong>${fmt(w.saving_kwh, 0)}</strong>`]));
  // machining
  const u = m.u_curve;
  chart($('fu-kienzle'), [
    { x: u.h, y: u.eth_med, color: RED, width: 1.8, label: 'Ck45 medido (ETH), mediana e extremos', band: { lo: u.eth_min, hi: u.eth_max } },
    { x: u.h, y: u.catalog, color: BLUE, width: 1.8, dash: '5 3', label: 'catálogo VDI 3323, aço ≥ 0,25 % C recozido' },
  ], { height: 280, xLabel: 'espessura do cavaco h (mm)', yLabel: 'energia específica de corte (J/mm³)', xFmt: v => fmt(v, 2), yFmt: v => fmt(v, 1) });
  const sc = m.sweep.catalog, se = m.sweep.eth_median;
  chart($('fu-gutowski'), [
    { x: se.mrr.map(v => v / 1000), y: se.e, color: RED, width: 1.8, label: 'eletricidade por volume, k_c medido' },
    { x: sc.mrr.map(v => v / 1000), y: sc.e, color: BLUE, width: 1.8, dash: '5 3', label: 'eletricidade por volume, k_c de catálogo' },
  ], { height: 280, xLabel: 'taxa de remoção (cm³/s), a_p = 5 mm, v_c = 200 m/min, avanço de 0,05 a 0,5 mm', yLabel: 'J/mm³', xFmt: v => fmt(v, 1), yFmt: v => fmt(v, 1) });
  const p = m.pass;
  $('fu-machining-note').textContent = `Passe de desbaste de Ø80 para Ø70 mm em 1 m de barra (v_c = 200 m/min, f = 0,25 mm, a_p = ${fmt(p.ap, 1)} mm): força de corte ${fmt(p.Fc, 0)} N, potência de corte ${fmt(p.Pc / 1000, 1)} kW, ${fmt(p.t / 60, 1)} min, ${fmt(p.E_J / 3.6e6, 2)} kWh no quadro elétrico (${fmt(p.e_J_mm3, 2)} J/mm³, dos quais ${fmt(p.u_J_mm3, 2)} J/mm³ no cavaco). O tratamento térmico do mesmo metro de barra consome ${fmt(m.per_m_bar.furnace_kwh, 1)} kWh. Com avanço baixo o torno gasta ${pct(sc.idle[0], 0)} da eletricidade só para ficar pronto (P₀ = ${fmt(m.lathe.P0_kw, 0)} kW); no avanço máximo, ${pct(sc.idle[sc.idle.length - 1], 0)}.`;
  table('fu-vdi', ['Material (VDI 3323)', 'Resistência (MPa)', 'k_c1.1 (N/mm²)', 'm_c'], m.vdi3323.map(r => [r.name, fmt(r.Rm, 0), fmt(r.kc1, 0), fmt(r.mc, 2)]));
  const kcs = [...m.eth.kc].sort((a, b) => a - b);
  $('fu-eth').textContent = `Medição de Klippel et al. (ETH Zürich) em Ck45 com ${m.eth.Rm} MPa: k_c1.1 de ${fmt(kcs[0], 0)} a ${fmt(kcs[kcs.length - 1], 0)} N/mm² e m_c de ${fmt(Math.min(...m.eth.mc), 2)} a ${fmt(Math.max(...m.eth.mc), 2)} entre as velocidades de corte ensaiadas. O valor de catálogo para esse aço (1.500 N/mm²) fica abaixo de ${m.eth.kc.filter(v => v > 1500).length} das ${m.eth.kc.length} medições: a força real tende a ser maior, e o catálogo serve como ordem de grandeza.`;
  $('fu-status').textContent = '';
}

// ---------------------------------------------------------------- #070
export async function initBath() {
  const d = await data(), b = d.bath, F = b.fits, P = b.policies, sh = b.show;
  set('bh', 'demand', `${fmt(F.single.demand_ci[0], 2)}–${fmt(F.single.demand_ci[1], 2)} kg`);
  set('bh', 'corr', `${fmt(F.single.corr_qr, 3)} → ${fmt(F.two_bands.corr_qr, 2)}`);
  set('bh', 'svc', `${pct(P.fixed_lead.cycle_service, 0)} → ${pct(P.random_lead.cycle_service, 0)}`);
  set('bh', 'cost', `${fmt(P.simulated_optimum.cost / 1000, 1)} mil`);
  $('bh-kpi-note').textContent = `Banho hipotético de ${fmt(b.bath.V, 0)} L mantido entre ${fmt(b.bath.C_min, 0)} e ${fmt(b.bath.C_set, 0)} g/L, titulado a cada 4 h durante quatro semanas (titulações sintéticas, desvio de 0,25 g/L). Consumo de concentrado por dia útil com intervalo de 95 % por bootstrap paramétrico; valor verdadeiro da simulação: ${fmt(F.single.demand_true, 2)} kg. A segunda métrica é a correlação entre as estimativas de arraste e de reação: com uma faixa de concentração, e com duas. A terceira é o nível de serviço por ciclo da regra clássica, ignorando e considerando a variação do prazo do fornecedor. Custo anual em R$ da política ótima simulada.`;
  const days = sh.h.map(h => h / 24);
  chart($('bh-series'), [
    { x: days, y: sh.C, color: BLUE, width: 1.3, label: 'concentração simulada' },
    { x: sh.t_obs.map(h => h / 24), y: sh.y_obs, color: INK, dots: true, r: 1.8, opacity: 0.7, label: 'titulações' },
  ], { height: 280, xLabel: 'dias (segunda a domingo, quatro semanas)', yLabel: 'g/L', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    hlines: [{ y: b.bath.C_min, color: RED, label: '' }, { y: b.bath.C_set, color: GREEN, label: '' }] });
  $('bh-series-note').textContent = `${sh.adds} adições de concentrado em quatro semanas, ${fmt(sh.g_per_add / 1000, 1)} kg de ativo em média por adição. Nos fins de semana não há produção e a queda é só a decomposição: é esse trecho que separa k_d do arraste.`;
  const names = ['k_d (1/h)', 'arraste q (L/h)', 'reação r (g/m²)'];
  const row = (lab, f) => [lab, String(f.n), ...f.theta.map((v, i) => `${fmt(v, i === 0 ? 4 : 2)} <small>± ${fmt(f.se[i], i === 0 ? 5 : 2)}</small>`), fmt(f.corr_qr, 3)];
  table('bh-fits', ['Desenho das titulações', 'n', ...names, 'Correlação q × r'], [
    ['Valor usado na simulação', '—', ...b.truth.map((v, i) => fmt(v, i === 0 ? 4 : 2)), '—'],
    row('Uma faixa (26–30 g/L), com fins de semana', F.single),
    row('Uma faixa, só em dias de produção', F.single_noweekend),
    row('Duas faixas alternadas (26–30 e 18–22 g/L)', F.two_bands),
  ]);
  $('bh-fit-note').textContent = `Com uma faixa estreita de concentração, arraste (proporcional a C) e reação (independente de C) produzem quedas quase iguais e a correlação entre as estimativas chega a ${fmt(F.single.corr_qr, 3)}: o bootstrap dá r entre ${fmt(F.single.boot_r_ci[0], 2)} e ${fmt(F.single.boot_r_ci[1], 2)} g/m². O consumo total, que é o que importa para comprar concentrado, continua preciso. Alternar a faixa de trabalho numa semana separa os dois mecanismos.`;
  const pol = [['Regra clássica, prazo fixo de ' + fmt(b.demand.EL, 1) + ' dias', P.fixed_lead], ['Regra clássica com a variância do prazo', P.random_lead], ['Ótimo da simulação (grade de s e S)', P.simulated_optimum]];
  table('bh-policies', ['Política', 's (kg)', 'S (kg)', 'Pedidos/ano', 'Estoque médio (kg)', 'Dias sem concentrado/ano', 'Serviço por ciclo', 'Custo anual (R$)'],
    pol.map(([n, p]) => [n, fmt(p.s, 0), fmt(p.S, 0), fmt(p.orders_per_year, 1), fmt(p.mean_inventory, 0), fmt(p.stockout_days_per_year, 2), pct(p.cycle_service, 1), fmt(p.cost, 0)]));
  $('bh-policy-note').textContent = `Demanda diária média de ${fmt(b.demand.mean, 1)} kg (desvio ${fmt(b.demand.sd, 1)} kg, zero nos fins de semana). O prazo do fornecedor varia de 4 a 10 dias (média ${fmt(b.demand.EL, 1)}, variância ${fmt(b.demand.VL, 2)} dias²). Ignorar essa variância encolhe o desvio da demanda no prazo de ${fmt(P.random_lead.sdL, 1)} para ${fmt(P.fixed_lead.sdL, 1)} kg e o ponto de pedido cai para ${fmt(P.fixed_lead.s, 0)} kg: o serviço fica em ${pct(P.fixed_lead.cycle_service, 0)} contra a meta de 99 %. Custos: R$ ${fmt(b.costs.K, 0)} por pedido, R$ ${fmt(b.costs.h, 2)} por kg·dia em estoque e R$ ${fmt(b.costs.p_stop / 1000, 0)} mil por dia de linha parada.`;
  $('bh-status').textContent = '';
}

// ---------------------------------------------------------------- #090 and #069
const URL2 = '/data/tariff_plume.json';
let cache2;
const data2 = () => (cache2 ||= getJSON(URL2));
const R$ = v => `R$ ${fmt(v / 1000, 0)} mil`;

export async function initTariff() {
  const d = (await data2()).tariff, B = d.base, tf = d.tariffs;
  const sv = d.sweep.Verde, s3 = sv.find(s => s.alpha === 0.3);
  set('tf', 'verde', R$(B.Verde.annual));
  set('tf', 'azul', R$(B.Azul.annual));
  set('tf', 'shift', R$(B.Verde.annual - s3.annual));
  set('tf', 'mwh', `R$ ${fmt((tf.Verde.E_p - tf.Verde.E_fp) / 1000, 2)}/kWh`);
  $('tf-kpi-note').textContent = `Curva real de 15 minutos de uma siderúrgica (${fmt(d.load.energy_mwh, 0)} MWh em 2018, pico de ${fmt(d.load.max_kw, 0)} kW, fator de carga ${pct(d.load.load_factor, 0)}) faturada nas tarifas de aplicação da EDP São Paulo para o subgrupo A4 (REH 3.541/2025, sem tributos nem bandeira), com a demanda contratada otimizada em cada modalidade. Economia anual na Verde se 30 % da carga de cada intervalo de ponta for deslocada para fora da ponta no mesmo dia (${fmt(s3.moved_mwh, 1)} MWh); a última métrica é quanto vale cada kWh tirado da ponta na Verde.`;
  const p = d.load, x = p.profile_min.map(v => v / 60);
  chart($('tf-profile'), [
    { x, y: p.profile, color: INK, width: 1.6, label: 'dia útil médio, real' },
    { x, y: p.profile_shifted, color: GREEN, width: 1.6, dash: '5 3', label: 'com 30 % da ponta deslocada (PL)' },
  ], { height: 280, xLabel: 'hora do dia', yLabel: 'kW (média de 15 min)', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: 17.5, color: RED, label: 'ponta' }, { x: 20.5, color: RED }] });
  table('tf-tariffs', ['Modalidade', 'Demanda na ponta (R$/kW)', 'Demanda fora da ponta (R$/kW)', 'Energia na ponta (R$/MWh)', 'Energia fora da ponta (R$/MWh)', 'Demanda contratada ótima (kW)', 'Custo anual'],
    ['Verde', 'Azul'].map(n => [n, fmt(tf[n].D_p, 2) + (n === 'Verde' ? ' <small>(única)</small>' : ''), n === 'Verde' ? '—' : fmt(tf[n].D_fp, 2), fmt(tf[n].E_p, 2), fmt(tf[n].E_fp, 2),
      n === 'Verde' ? fmt(B[n].Dc_p, 0) : `${fmt(B[n].Dc_p, 0)} / ${fmt(B[n].Dc_fp, 0)}`, `<strong>${R$(B[n].annual)}</strong>`]));
  $('tf-breakeven').textContent = `A Azul cobra a demanda da ponta (R$ ${fmt(tf.Azul.D_p, 2)}/kW) e barateia a energia da ponta; a Verde faz o contrário. As duas empatam quando cada kW de pico na ponta é usado ${fmt(d.breakeven.hours, 0)} h por mês, de ${fmt(d.breakeven.peak_hours_month, 0)} h de ponta. Esta planta usa sua demanda de ponta entre ${fmt(Math.min(...d.breakeven.plant_hours), 0)} e ${fmt(Math.max(...d.breakeven.plant_hours), 0)} h por mês, abaixo do empate: a Verde é mais barata em todos os meses. Com a ponta das 18 h às 21 h, a Verde custaria ${R$(d.alt_peak_18_21.Verde)} e a Azul ${R$(d.alt_peak_18_21.Azul)}.`;
  const cc = B.Verde.contract_curve;
  chart($('tf-contract'), [{ x: cc.Dc, y: cc.annual.map(v => v / 1000), color: BLUE, width: 1.6, label: 'Verde: custo anual × demanda contratada' }],
    { height: 240, xLabel: 'demanda contratada (kW)', yLabel: 'R$ mil por ano', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
      vlines: [{ x: B.Verde.Dc_p, color: RED, label: `ótimo: ${fmt(B.Verde.Dc_p, 0)} kW` }], yDomain: [Math.min(...cc.annual) / 1000 * 0.98, Math.min(...cc.annual) / 1000 * 1.12] });
  const va = d.sweep.Verde, az = d.sweep.Azul;
  chart($('tf-sweep'), [
    { x: va.map(s => s.alpha * 100), y: va.map(s => s.annual / 1000), color: GREEN, width: 1.8, label: 'Verde' },
    { x: az.map(s => s.alpha * 100), y: az.map(s => s.annual / 1000), color: BLUE, width: 1.8, label: 'Azul' },
  ], { height: 260, xLabel: 'parcela da carga de ponta que pode ser deslocada (%)', yLabel: 'R$ mil por ano', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0) });
  $('tf-sweep-note').textContent = `Na Verde, cada MWh tirado da ponta economiza a diferença de tarifa de energia, R$ ${fmt(tf.Verde.E_p - tf.Verde.E_fp, 0)}, e a economia cresce em linha reta: o programa linear não precisa subir a demanda fora da ponta para acomodar a carga. Na Azul, deslocar também derruba a demanda de ponta cobrada, mas não o bastante para a Azul passar a Verde nem com metade da ponta deslocada (${R$(az[az.length - 1].annual)} contra ${R$(va[va.length - 1].annual)}).`;
  table('tf-scale', ['Componente (A4)', 'TUSD do espelho ÷ 100 (R$/kW)', 'Fio B, segundo espelho (R$/kW)'],
    [['Verde, demanda', fmt(tf.Verde.parts.D, 2), fmt(d.fiob['Verde Não se aplica'], 2)], ['Azul, demanda na ponta', fmt(tf.Azul.parts.D_p, 2), fmt(d.fiob['Azul Ponta'], 2)], ['Azul, demanda fora da ponta', fmt(tf.Azul.parts.D_fp, 2), fmt(d.fiob['Azul Fora ponta'], 2)]]);
  $('tf-status').textContent = '';
}

function polarField(svg, field, dirs, xs, { max, min = 0, color = RED, rings = [500, 1000, 2000, 5000, 10000], mark }) {
  clear(svg);
  const W = 520, c = W / 2, R = W / 2 - 40;
  svg.setAttribute('viewBox', `0 0 ${W} ${W}`);
  const lr = v => Math.log10(v / xs[0]) / Math.log10(xs[xs.length - 1] / xs[0]) * R;
  const edges = xs.map((v, i) => i === 0 ? v : Math.sqrt(v * xs[i - 1]));
  edges.push(xs[xs.length - 1]);
  const step = (dirs[1] - dirs[0]) * Math.PI / 180;
  dirs.forEach((dg, i) => {
    const a0 = dg * Math.PI / 180 - step / 2, a1 = a0 + step;
    field[i].forEach((v, j) => {
      const r0 = lr(edges[j]), r1 = lr(edges[j + 1]);
      const p = (r, a) => `${c + r * Math.sin(a)},${c - r * Math.cos(a)}`;
      const t = Math.max(0, Math.min((v - min) / (max - min), 1));
      el('path', { d: `M${p(r0, a0)} L${p(r1, a0)} A${r1},${r1} 0 0 1 ${p(r1, a1)} L${p(r0, a1)} A${r0},${r0} 0 0 0 ${p(r0, a0)} Z`, fill: color, opacity: (0.04 + 0.9 * Math.sqrt(t)).toFixed(3), stroke: 'none' }, svg);
    });
  });
  rings.forEach(v => {
    el('circle', { cx: c, cy: c, r: lr(v), fill: 'none', stroke: '#9aa3ad', 'stroke-dasharray': '2 3' }, svg);
    text(svg, c + 3, c - lr(v) - 3, v >= 1000 ? `${v / 1000} km` : `${v} m`, { 'font-size': 10, fill: SLATE });
  });
  [['N', 0], ['L', 90], ['S', 180], ['O', 270]].forEach(([n, a]) => text(svg, c + (R + 16) * Math.sin(a * Math.PI / 180), c - (R + 16) * Math.cos(a * Math.PI / 180) + 4, n, { 'text-anchor': 'middle', 'font-size': 12, fill: INK }));
  el('circle', { cx: c, cy: c, r: 3, fill: INK }, svg);
  if (mark) {
    const a = mark.dir * Math.PI / 180, r = lr(Math.max(mark.r, xs[0]));
    el('circle', { cx: c + r * Math.sin(a), cy: c - r * Math.cos(a), r: 6, fill: 'none', stroke: INK, 'stroke-width': 1.6 }, svg);
  }
}

function windRose(svg, rose, bins) {
  clear(svg);
  const W = 420, c = W / 2, R = W / 2 - 40;
  svg.setAttribute('viewBox', `0 0 ${W} ${W}`);
  const tot = rose.map(r => r.reduce((a, b) => a + b, 0)), mx = Math.max(...tot);
  const cols = ['#c6dbef', '#9ecae1', '#6baed6', '#3182bd', '#08519c'];
  const step = 22.5 * Math.PI / 180;
  rose.forEach((row, i) => {
    let acc = 0;
    const a0 = i * step - step * 0.42, a1 = i * step + step * 0.42;
    row.forEach((v, k) => {
      const r0 = Math.sqrt(acc / mx) * R, r1 = Math.sqrt((acc + v) / mx) * R;
      acc += v;
      if (v <= 0) return;
      const p = (r, a) => `${c + r * Math.sin(a)},${c - r * Math.cos(a)}`;
      el('path', { d: `M${p(r0, a0)} L${p(r1, a0)} A${r1},${r1} 0 0 1 ${p(r1, a1)} L${p(r0, a1)} A${r0},${r0} 0 0 0 ${p(r0, a0)} Z`, fill: cols[k], stroke: '#fff', 'stroke-width': 0.5 }, svg);
    });
  });
  [['N', 0], ['L', 90], ['S', 180], ['O', 270]].forEach(([n, a]) => text(svg, c + (R + 16) * Math.sin(a * Math.PI / 180), c - (R + 16) * Math.cos(a * Math.PI / 180) + 4, n, { 'text-anchor': 'middle', 'font-size': 12, fill: INK }));
  const labs = bins.map((b, k) => k < bins.length - 1 ? `${b}–${bins[k + 1]}` : `≥ ${b}`);
  labs.forEach((l, k) => { el('rect', { x: 8, y: 8 + k * 16, width: 12, height: 10, fill: cols[k] }, svg); text(svg, 24, 17 + k * 16, `${l} m/s`, { 'font-size': 10.5, fill: SLATE }); });
}

export async function initPlume() {
  const d = (await data2()).plume, R = d.results, o = R.overcast;
  set('pl', 'q', `${fmt(d.q_allow.governing, 0)} g/s`);
  set('pl', 'max24', `${fmt(o.max24, 2)} µg/m³`);
  set('pl', 'calm', pct(d.calm_share, 0));
  set('pl', 'stable', pct((o.classes['4.0'] || 0) + (o.classes['5.0'] || 0), 0));
  $('pl-kpi-note').textContent = `Chaminé hipotética de ${fmt(d.stack.h, 0)} m, Ø${fmt(d.stack.d, 1)} m, gases a ${fmt(d.stack.v, 0)} m/s e ${fmt(d.stack.Ts - 273.15, 0)} °C, emitindo 1 g/s de MP10; tempo real de Taubaté (INMET A728), ${fmt(d.valid, 0)} horas válidas de ${d.years[0]} a ${d.years[d.years.length - 1]}. A primeira métrica é a maior emissão que mantém a máxima média de 24 h e a média anual em qualquer receptor abaixo dos valores-guia da OMS de 2021 (${d.who['24h']} e ${d.who.annual} µg/m³), sem contar a concentração de fundo. Depois, a pior média de 24 h por g/s, a fração de horas de calmaria (< 1 m/s) e a fração de horas estáveis (classes E e F).`;
  windRose($('pl-rose'), d.rose, d.rose_bins);
  polarField($('pl-field'), o.annual, d.dirs, d.xs, { max: o.annual_max });
  $('pl-field-note').textContent = `Média anual ao nível do solo por g/s emitido, receptores a cada 10° entre 100 m e 10 km. Máximo de ${fmt(o.annual_max, 2)} µg/m³ a ${fmt(o.annual_at[1], 0)} m na direção ${fmt(o.annual_at[0], 0)}° a partir da chaminé; a pior média de 24 h (${fmt(o.max24, 2)} µg/m³, ${o.days} dias com pelo menos 18 h válidas) cai a ${fmt(o.max24_at[1], 0)} m na direção ${fmt(o.max24_at[0], 0)}°. Altura efetiva mediana da pluma: ${fmt(o.H_median, 0)} m.`;
  const C = d.centerline, cols = { A: RED, B: AMBER, C: GREEN, D: BLUE, E: INK, F: GREY };
  chart($('pl-center'), Object.entries(C).map(([k, v]) => ({ x: d.xs.map(x => x / 1000), y: v.c, color: cols[k], width: 1.6, label: `${k} (H = ${fmt(v.H, 0)} m)` })),
    { height: 280, xLabel: 'distância a favor do vento (km), vento de 2 m/s a 10 m', yLabel: 'µg/m³ por g/s no eixo', xFmt: v => fmt(v, 1), yFmt: v => fmt(v, 1) });
  table('pl-night', ['Hipótese para a noite', 'Classes E + F', 'Máxima média anual', 'Máxima média de 24 h', 'Percentil 98 das médias de 24 h'],
    [['Nublado (≥ 4/8): classes D e E', R.overcast, 'overcast'], ['Céu limpo (≤ 3/8): classes E e F', R.clear, 'clear']].map(([n, r]) =>
      [n, pct((r.classes['4.0'] || 0) + (r.classes['5.0'] || 0), 0), fmt(r.annual_max, 3), fmt(r.max24, 2), fmt(r.p98_24_max, 2)]));
  $('pl-night-note').textContent = `A estação não registra nebulosidade, então a classe noturna é incerta. As duas hipóteses extremas mudam pouco as máximas, porque elas acontecem perto da fonte com o ar instável do dia, quando a pluma desce rápido; a noite estável leva a pluma longe e diluída. Emissão compatível com a média de 24 h: ${fmt(d.q_allow.by_24h, 1)} g/s; com a média anual: ${fmt(d.q_allow.by_annual, 1)} g/s.`;
  $('pl-status').textContent = '';
  try { await initAermod(); } catch (e) { $('am-kpi-note').textContent = `Não foi possível carregar o AERMOD (${e.message}).`; }
}

// AERMOD (EPA) for the same stack: terrain from SRTM, boundary layer from AERMET. Root "pl", ids "am-*".
const URL3 = '/data/aermod.json';
const RINGS = [500, 1000, 2000, 5000, 10000, 20000];
const km = (a, b) => { const r = Math.PI / 180, h = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2; return 2 * 6371 * Math.asin(Math.sqrt(h)); };
async function initAermod() {
  const d = await getJSON(URL3), Y = d.site.years.map(String), R = d.results, S = d.site;
  const worst = (sc, k) => Y.filter(y => R[sc] && R[sc][y]).map(y => ({ y, ...R[sc][y][k] })).reduce((a, b) => (b.value > a.value ? b : a));
  const wb = worst('base', 'h4_24'), wf = worst('flat', 'h4_24'), p99 = wb, ab = worst('base', 'annual'), af = worst('flat', 'annual');
  const bl = Y.map(y => R.bl[y]), mean = f => bl.reduce((a, b) => a + f(b), 0) / bl.length;
  set('pl', 'am-q', `${fmt(d.q_allow.governing, 1)} g/s`);
  set('pl', 'am-p99', `${fmt(p99.value, 2)} µg/m³`);
  set('pl', 'am-terr', `${fmt(wb.value / wf.value, 1)}×`);
  set('pl', 'am-stable', pct(mean(b => b.stable_share), 0));
  const sq = d.screening.q_allow.governing;
  $('am-kpi-note').textContent = `Mesma chaminé (${fmt(S.stack.h, 0)} m, 1 g/s) no mesmo lugar, com o tempo de ${Y.join(' e ')} (horas válidas por trimestre: ${Y.map(y => `${y} ${d.inputs.qa[y].quarters.map(q => pct(q, 0)).join(' / ')}`).join('; ')}). Emissão compatível com a OMS: ${fmt(d.q_allow.governing, 1)} g/s, contra ${fmt(sq, 1)} g/s na triagem gaussiana — ${d.q_allow.governing < sq ? 'mais restritiva' : 'mais permissiva'} por um fator ${fmt(Math.max(sq / d.q_allow.governing, d.q_allow.governing / sq), 1)}. Aqui o limite de 24 h usa o 4.º maior valor do ano em cada receptor, a leitura de percentil 99 da OMS; pela máxima absoluta, como na triagem, seriam ${fmt(d.q_allow.by_24h_max, 1)} g/s. O relevo multiplica o percentil 99 de 24 h por ${fmt(wb.value / wf.value, 1)} e o afasta da chaminé: de ${fmt(wf.r, 0)} m no plano para ${fmt(wb.r / 1000, 1)} km com o terreno. A média anual quase não muda (${fmt(ab.value, 3)} contra ${fmt(af.value, 3)} µg/m³), porque o máximo anual fica a poucas centenas de metros, ainda no fundo plano do vale.`;

  const T = d.terrain, zs = T.zelev.flat(), zmin = Math.min(...zs), zmax = Math.max(...zs);
  polarField($('am-terrain'), T.zelev, S.dirs, S.dists, { min: zmin, max: zmax, color: '#6b4f2a', rings: RINGS });
  const fb = d.fields.base[wb.y].h4_24, ff = d.fields.flat[wb.y].h4_24;
  const mx = Math.max(...fb.flat(), ...ff.flat());
  polarField($('am-field'), fb, S.dirs, S.dists, { max: mx, rings: RINGS, mark: wb });
  polarField($('am-flat'), ff, S.dirs, S.dists, { max: mx, rings: RINGS, mark: wf });
  const zAt = (m) => T.zelev[S.dirs.indexOf(m.dir)][S.dists.indexOf(m.r)];
  $('am-map-note').textContent = `Cotas de ${fmt(zmin, 0)} a ${fmt(zmax, 0)} m nos receptores; a base da chaminé está a ${fmt(T.src_z, 0)} m. O AERMAP calculou, para cada receptor, a escala de altura do morro que o domina num quadrado de ${fmt(T.domain_km, 0)} km (até ${fmt(Math.max(...T.zhill.flat()), 0)} m): é com ela que o AERMOD acha a altura de corrente divisória, abaixo da qual a pluma estável contorna o morro em vez de subir. Percentil 99 de 24 h com relevo (${wb.y}): ${fmt(wb.value, 2)} µg/m³ a ${fmt(wb.r / 1000, 1)} km na direção ${fmt(wb.dir, 0)}°, num receptor a ${fmt(zAt(wb), 0)} m, ${fmt(zAt(wb) - T.src_z, 0)} m acima da base e acima da boca da chaminé (${fmt(T.src_z + S.stack.h, 0)} m): é a pluma estável da noite que, presa sob a inversão, encosta na elevação em vez de passar por cima. No plano, ${fmt(wf.value, 2)} µg/m³ a ${fmt(wf.r, 0)} m.${(() => { const w = R.bl[wb.y].worst_day; return w && w.date ? ` O pior dia do ano (${w.date.split('-').reverse().join('/')}, ${fmt(w.value, 2)} µg/m³) teve ${w.stable_hours} horas estáveis com vento mediano de ${fmt(w.night_ws_median, 1)} m/s vindo de ${fmt(w.night_wd_median, 0)}°, comprimento de Obukhov de ${fmt(w.night_L_median, 1)} m e camada mecânica de ${fmt(w.night_zim_median, 0)} m.` : ''; })()} Elevações conferidas contra uma leitura bilinear independente do mesmo SRTM: diferença máxima de ${fmt(T.check_max_abs_m, 2)} m.`;

  const hours = Array.from({ length: 24 }, (_, i) => i + 1), D = R.bl[Y[0]].diurnal;
  const med = (season, k) => hours.map((h, i) => { const v = Y.map(y => R.bl[y].diurnal[season][k][i]).filter(x => x !== null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; });
  chart($('am-zi'), [
    { x: hours, y: med('seca', 'zic'), color: RED, width: 1.8, label: 'convectiva, seca (abr–set)' },
    { x: hours, y: med('chuvosa', 'zic'), color: AMBER, width: 1.8, label: 'convectiva, chuvosa (out–mar)' },
    { x: hours, y: med('seca', 'zim'), color: BLUE, width: 1.8, label: 'mecânica, seca' },
    { x: hours, y: med('chuvosa', 'zim'), color: GREEN, width: 1.8, label: 'mecânica, chuvosa' }],
    { height: 300, xLabel: 'hora local (fim da hora)', yLabel: 'altura da camada de mistura (m)', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0), hlines: [{ y: S.stack.h, color: INK, dash: '5 3' }] });
  $('am-zi-note').textContent = `A linha tracejada é o topo da chaminé (${fmt(S.stack.h, 0)} m). À noite a camada estável tem poucas dezenas de metros: em ${pct(mean(b => b.night_zim_below_stack), 0)} das horas estáveis a altura mecânica fica abaixo da boca da chaminé, e a pluma é emitida já acima da inversão de superfície, que a isola do chão até o sol voltar. De manhã a camada convectiva cresce e alcança a fumaça que passou a noite acima dela: é a fumigação. O AERMOD, de regime estacionário, não carrega essa fumaça de uma hora para a outra (a fumigação fica para o AERSCREEN); o que ele resolve de dia é a parte da pluma que atravessa o topo da camada convectiva (fonte penetrada) e a que sobe nas térmicas antes de descer (fonte indireta). Horas estáveis: ${pct(mean(b => b.stable_share), 0)}; muito estáveis (0 < L < 50 m): ${pct(mean(b => b.very_stable_share), 0)}; calmaria ou falta de vento: ${pct(mean(b => b.calm_or_missing_share), 0)}.`;
  const I = d.inversions, mon = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  table('am-inv', ['Mês', 'Sondagens válidas', 'Inversão de superfície', 'ΔT mediano (°C)', 'Base mediana da inversão elevada (m acima do solo)'],
    mon.map((m, i) => [m, fmt(I.n[i], 0), I.surface_freq[i] === null ? '—' : pct(I.surface_freq[i], 0), I.surface_dT[i] === null ? '—' : fmt(I.surface_dT[i], 1), I.elevated_base[i] === null ? '—' : fmt(I.elevated_base[i], 0)]));
  $('am-inv-note').textContent = `Das ${fmt(I.all.n, 0)} sondagens que passaram no controle hipsométrico, ${pct(I.all.surface_freq, 0)} ainda mostram inversão colada ao solo às 9 h e ${pct(I.all.elevated_freq, 0)} têm uma inversão elevada nos primeiros 3 km, com base entre ${fmt(I.all.elevated_base_p25_p50_p75[0], 0)} e ${fmt(I.all.elevated_base_p25_p50_p75[2], 0)} m (quartis). É essa camada estável de cima que o AERMET usa para limitar o crescimento da camada convectiva. A sonda sobe de São Paulo, a ${fmt(km(S.ua, S.src), 0)} km e ${fmt(S.ua.elev - T.src_z, 0)} m acima da chaminé: o perfil de cima representa a região; o de superfície vem da estação do INMET.`;

  const names = { base: 'Regulatório (relevo, z₀ = 0,10 m)', flat: 'Terreno plano', z0_lo: 'z₀ = 0,03 m (campo aberto)', z0_hi: 'z₀ = 0,30 m (subúrbio)', bo_dry: 'Bowen 1,5 o ano todo (seca)' };
  if (R.ua00) names.ua00 = 'Sondagem das 00 UTC (escolha padrão do AERMET para UTC−3)';
  const rows = Object.keys(names).map(k => { const a = worst(k, 'annual'), h1 = worst(k, 'h1_24'), h4 = worst(k, 'h4_24'), o = worst(k, 'h1_1');
    return [names[k], fmt(a.value, 3), fmt(h1.value, 2), fmt(h4.value, 2), fmt(o.value, 1), `${fmt(a.r, 0)} m, ${fmt(a.dir, 0)}°`]; });
  rows.push(['Triagem gaussiana (2022–2025)', fmt(d.screening.annual_max, 3), fmt(d.screening.max24, 2), `${fmt(d.screening.p98_24_max, 2)} (p98)`, '—', '—']);
  table('am-sens', ['Cenário', 'Máx. anual', 'Máx. 24 h', '4.ª maior de 24 h', 'Máx. 1 h', 'Local da máx. anual'], rows);
  const z = k => worst(k, 'h4_24').value;
  $('am-sens-note').textContent = `A rugosidade é a hipótese que mais pesa: z₀ maior aumenta u* e a camada mecânica noturna, e o percentil 99 de 24 h varia de ${fmt(z('z0_hi'), 2)} a ${fmt(z('z0_lo'), 2)} µg/m³ entre 0,30 e 0,03 m. O Bowen mexe só no calor sensível de dia: não muda o percentil 99 de 24 h, que vem das noites estáveis, e sobe a média anual de ${fmt(worst('base', 'annual').value, 3)} para ${fmt(worst('bo_dry', 'annual').value, 3)} µg/m³. A nebulosidade noturna, que a triagem precisou supor nos dois extremos, aqui vem da ERA5 hora a hora; conferida contra a radiação medida, céus mais nublados na ERA5 correspondem a horas mais escuras na estação (r = ${fmt(d.inputs.cloud_check.pearson_r, 2)}, ${fmt(d.inputs.cloud_check.hours, 0)} horas de dia; índice de claridade mediano de ${fmt(d.inputs.cloud_check.kt_by_cloud.median[0], 2)} com menos de 20 % de nuvens a ${fmt(d.inputs.cloud_check.kt_by_cloud.median[4], 2)} com mais de 80 %).`;

  const qa = Y.map(y => `${y}: ${fmt(d.inputs.qa[y].soundings, 0)} sondagens usadas, ${fmt(d.inputs.qa[y].soundings_rejected, 0)} rejeitadas, ${fmt(d.inputs.qa[y].hours_valid, 0)} de ${fmt(d.inputs.qa[y].hours, 0)} horas com vento e temperatura`).join('; ');
  const items = [
    `Binários: AERMOD ${d.versions.aermod}, AERMET ${d.versions.aermet} e AERMAP ${d.versions.aermap} compilados com gfortran a partir de espelhos do código da EPA fixados por commit, com o blob git de cada arquivo-fonte conferido contra espelhos independentes. Validação com o caso-exemplo da própria EPA: ${d.validation.aermet}; ${d.validation.aermap}; ${d.validation.aermod} (${d.validation.script}).`,
    `Superfície: INMET A728 como dado local (temperatura a 2 m, vento a 10 m, umidade, pressão, radiação global → insolação), hora local = UTC − 3. Nebulosidade total da ERA5 (Open-Meteo, modelo fixado em era5), em décimos. Limiar de calmaria de 0,5 m/s. ${qa}.`,
    `Altitude: sondagem das 12 UTC de Campo de Marte (83779, Universidade de Wyoming), escolhida pelo nascer do sol (UASELECT SUNRISE). Antes de entrar no AERMET cada perfil passa por um teste hipsométrico: alturas crescentes e espessura de cada camada dentro de 50 m + 2 % da equação hipsométrica com temperatura virtual; perfis reprovados viram dias sem sondagem, que o AERMET trata como camada convectiva ausente.`,
    `Superfície do terreno: albedo ${fmt(d.inputs.site_char.albedo, 2)}, Bowen ${fmt(d.inputs.site_char.bowen_wet, 1)} na estação chuvosa e ${fmt(d.inputs.site_char.bowen_dry, 1)} na seca, z₀ = ${fmt(d.inputs.site_char.z0, 2)} m — hipóteses, não saída do AERSURFACE (que exige o NLCD dos EUA); daí a tabela de sensibilidade.`,
    `Relevo: SRTM 3″ void-filled do USGS (espelho do Hugging Face fixado por commit, SHA-256 por arquivo), WGS84, UTM 23S; ${fmt(S.dists.length * S.dirs.length, 0)} receptores polares a cada 10°, de 100 m a 25 km. Opção rural; a área urbana de Taubaté (URBANOPT) e edificações (PRIME) não entram.`,
    `Limites: chaminé hipotética, 1 g/s, sem concentração de fundo, sem deposição e sem química (MP10 tratado como inerte). Um ano de tempo local, o mínimo que a EPA aceita para dado de estação própria (contra cinco anos de estação oficial), com pelo menos 90 % das horas válidas em cada trimestre; o ano foi escolhido pela completude das duas fontes: 2023 tem 100 % das horas da A728 e 356 sondagens válidas; 2022 tem só 69 % das horas no 1.º trimestre, 2024 perde metade do 2.º semestre na A728 e 2025 não tem sondagens de 83779 até março na Universidade de Wyoming. O AERMOD é um modelo de regime estacionário: não guarda a pluma de uma hora para a outra, de modo que o acúmulo noturno no vale e a recirculação por brisa de vale e montanha ficam para modelos lagrangianos como o CALPUFF.`];
  const ul = $('am-method'); clear(ul); items.forEach(t => { const li = document.createElement('li'); li.textContent = t; ul.appendChild(li); });
}
