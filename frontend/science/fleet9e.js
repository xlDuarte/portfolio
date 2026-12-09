// Phase 9e — #022 fleet residual value (root "rv"). Real used-car asking prices (Cars.com listings, fetch-only;
// only coefficients are published) and NASA randomized battery usage cells (CC BY 4.0).
import { $, table, chart, forest, fmt, pct, sgn, getJSON, BLUE, RED, GREY } from './ui.js';

const URL = '/data/fleet-9e.json';
const set = (k, v) => { const e = document.querySelector(`#rv [data-k="${k}"]`); if (e) e.innerHTML = v; };
const ci = (c, d = 1) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const pp = (v, d = 1) => `${fmt(v, d)} %`;

export async function initResidual() {
  const D = (await getJSON(URL)).p022, M = D.market, B = D.battery, A = M.main, S = M.sensitivity, C = A.contrast, R = B.arrhenius;
  set('gap', `${fmt(C.ev_mean, 1)} / ${fmt(C.ice_mean, 1)} <small>%</small>`);
  set('pairs', `${sgn(A.pairs_mean, 1)} <small>p.p.</small>`);
  set('fade', `${fmt(B.slope_hot, 1)} / ${fmt(B.slope_cold, 1)} <small>p.p.</small>`);
  set('arr', `${fmt(R.ratio, 2)}× / ${fmt(R.rule_ratio, 1)}×`);
  $('rv-kpi-note').textContent = `${fmt(M.n_window, 0)} anúncios de usados com até ${M.window[1]} anos (${fmt(M.filters.kept, 0)} desde 2016), de ${fmt(M.filters.listings, 0)} coletados no Cars.com em ${M.listing_dates[0].split('-').reverse().join('/')}. Uso típico: ${fmt(M.miles_per_year, 0)} milhas por ano. Bateria: ${B.checks} medidas de capacidade em 8 células.`;

  // retention profiles
  const fuel = Object.fromEntries(A.fits.map(f => [f.name, f.fuel]));
  let firstEV = true, firstICE = true;
  const series = Object.entries(M.profiles).filter(([, p]) => p.ages.length).map(([n, p]) => {
    const ev = fuel[n] === 'EV', label = ev && firstEV ? 'elétricos' : !ev && firstICE ? 'combustão' : undefined;
    if (ev) firstEV = false; else firstICE = false;
    return { x: p.ages, y: p.rel, color: ev ? BLUE : GREY, width: ev ? 2 : 1.2, label };
  });
  chart($('rv-curve'), series, { height: 300, xLabel: 'idade (anos desde o ano de modelo)', yLabel: 'valor relativo a 1 ano',
    xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0), xDomain: [1, 5], yDomain: [0.55, 1.02], hlines: [{ y: 1, color: GREY }] });
  const p5 = n => { const p = M.profiles[n]; const i = p.ages.indexOf(5); return i < 0 ? null : p.rel[i]; };
  const ev5 = A.fits.filter(f => f.fuel === 'EV').map(f => p5(f.name)).filter(v => v !== null);
  const ic5 = A.fits.filter(f => f.fuel !== 'EV').map(f => p5(f.name)).filter(v => v !== null);
  const mean = a => a.reduce((s, v) => s + v, 0) / a.length;
  $('rv-curve-note').textContent = `Com 5 anos, um elétrico vale em média ${pct(mean(ev5), 0)} do que valia com 1 ano; um carro a combustão, ${pct(mean(ic5), 0)}. A queda é razoavelmente regular de um ano para o outro, o que permite resumir cada modelo pela perda anual; os degraus podem refletir trocas de geração do modelo ou cortes de preço do carro novo, que a página não separa. O ano de modelo 2026 fica fora do gráfico: ele inclui seminovos de demonstração e o salto de sair da concessionária, e vale de 3 % (Civic) a 30 % (IONIQ 5) mais que o de 1 ano.`;

  // forest of per-model losses
  const rows = [...A.fits].sort((a, b) => a.pct - b.pct).map(f => ({ label: f.name, mean: f.pct, lo: f.ci[0], hi: f.ci[1],
    color: f.fuel === 'EV' ? BLUE : GREY, note: `${fmt(f.n, 0)} anúncios` }));
  forest($('rv-forest'), rows, { xLabel: 'perda anual de valor (%)', zero: false, d: 0, left: 150 });

  table('rv-pairs', ['Marca', 'Elétrico', 'Combustão', 'Diferença (IC 95 %)'],
    A.pairs.map(p => [p.ev.split(' ')[0], `${p.ev.split(' ').slice(1).join(' ')}: ${pp(p.ev_pct)}`,
      `${p.ice.split(' ').slice(1).join(' ')}: ${pp(p.ice_pct)}`, `${sgn(p.diff, 1)} p.p. ${ci(p.ci)}`]));
  const SU = A.contrast_suv;
  $('rv-pairs-note').textContent = `Na média por modelo, os elétricos perdem ${sgn(C.diff, 1)} p.p. a mais por ano (IC 95 % ${ci(C.ci)}; permutação, p = ${fmt(C.p_perm, 3)}, ${C.n_ev} elétricos contra ${C.n_ice} a combustão). Parte disso é a marca: o grupo a combustão tem cinco Toyota e Honda, que perdem ${pp(A.toyota_honda)} por ano, contra ${pp(A.other_ice)} nas outras marcas a combustão. Dentro da mesma marca a diferença varia de ${sgn(Math.min(...A.pairs.map(p => p.diff)), 1)} a ${sgn(Math.max(...A.pairs.map(p => p.diff)), 1)} p.p., média de ${sgn(A.pairs_mean, 1)}: o IONIQ 5 perde o mesmo que o Tucson, o ID.4 um pouco mais que o Tiguan e o Mach-E bem mais que o Escape. Só entre os SUVs compactos, a diferença é ${sgn(SU.diff, 1)} p.p. (IC ${ci(SU.ci)}, p = ${fmt(SU.p_perm, 2)}). Conclusão para orçamento: existe uma penalidade dos elétricos nos primeiros anos, de 2 a 4 p.p. ao ano, mas o modelo e a marca escolhidos pesam tanto quanto o tipo de motor.`;

  table('rv-sens', ['Faixa de idade', 'Elétricos', 'Combustão', 'Diferença (IC 95 %)', 'p (permutação)', 'Média dos 3 pares'],
    [[`0 a ${M.window[1]} anos`, pp(C.ev_mean), pp(C.ice_mean), `${sgn(C.diff, 1)} ${ci(C.ci)}`, fmt(C.p_perm, 3), sgn(A.pairs_mean, 1)],
      ['todos desde 2016', pp(S.contrast.ev_mean), pp(S.contrast.ice_mean), `${sgn(S.contrast.diff, 1)} ${ci(S.contrast.ci)}`, fmt(S.contrast.p_perm, 3), sgn(S.pairs_mean, 1)]]);
  $('rv-sens-note').textContent = `Com todos os anos de modelo, a diferença some (${sgn(S.contrast.diff, 1)} p.p., IC ${ci(S.contrast.ci)}). Os elétricos quase não mudam, porque quase não há elétricos antigos; o que muda é a combustão, cuja perda anual sobe de ${pp(C.ice_mean)} para ${pp(S.contrast.ice_mean)} quando entram os carros de 6 a 10 anos, mais rodados e muitas vezes de uma geração anterior do modelo. Para uma frota que troca os carros em 3 a 5 anos, a faixa relevante é a principal. Para horizontes longos, os dados não dizem como os elétricos vão envelhecer.`;

  // battery
  const curves = Object.entries(B.curves);
  let fh = true, fc = true;
  chart($('rv-bat'), curves.map(([c, g]) => {
    const hot = g.group === '40C', label = hot && fh ? 'estufa a 40 °C (célula a ~47 °C)' : !hot && fc ? 'ambiente (célula a ~24 °C)' : undefined;
    if (hot) fh = false; else fc = false;
    return { x: g.ah, y: g.soh, color: hot ? RED : BLUE, width: 1.6, label };
  }), { height: 300, xLabel: 'carga acumulada nas descargas aleatórias (Ah)', yLabel: 'capacidade relativa', xFmt: v => fmt(v, 0),
    yFmt: v => pct(v, 0), yDomain: [0.45, 1.02], hlines: [{ y: 0.8, color: GREY }] });
  table('rv-cells', ['Célula', 'Grupo', 'Perda por 100 Ah (0 a 400 Ah)', 'Capacidade a 300 Ah', 'Carga até 80 %', 'Ciclos equivalentes até 80 %', 'Ah por dia', 'Perda em 30 dias'],
    B.cells.map(c => [c.cell, c.group === '40C' ? '40 °C' : 'ambiente', `${fmt(c.slope, 2)} p.p.`, pct(c.soh_300, 1),
      c.ah_eol === null ? `não chegou (máx. ${fmt(c.max_ah, 0)} Ah)` : `${fmt(c.ah_eol, 0)} Ah`, c.efc_eol === null ? '—' : fmt(c.efc_eol, 0),
      fmt(c.ah_per_day, 1), pp(c.loss_per_30d)]));
  $('rv-bat-note').textContent = `A cada 100 Ah, as células na estufa perderam ${fmt(B.slope_hot, 2)} p.p. de capacidade e as de temperatura ambiente, ${fmt(B.slope_cold, 2)} p.p. A diferença não é distinguível de zero (permutação exata sobre as 70 divisões, p = ${fmt(B.perm_slope.p, 2)}). A razão entre os grupos é ${fmt(R.ratio, 2)} (IC 95 % por bootstrap de células ${ci(R.ratio_ci, 2)}), o que corresponde a uma energia de ativação aparente de ${fmt(R.ea_kj, 1)} kJ/mol ${ci(R.ea_ci, 1)}. A regra prática de que a degradação dobra a cada 10 °C preveria ${fmt(R.rule_ratio, 1)} vezes mais perda a ${fmt(R.t_hot, 0)} °C que a ${fmt(R.t_cold, 0)} °C, e fica muito fora do intervalo. Aqui o que desgasta é a carga que passa pela célula. Perto de 80 % a perda acelera, por isso a comparação usa a janela comum de 0 a 400 Ah; as células quentes não passaram de 570 Ah, e os dados não dizem se essa aceleração chega antes nelas. As de temperatura ambiente chegaram a 80 % depois de cerca de ${fmt(B.efc_eol_cold, 0)} ciclos completos equivalentes. Uma explicação compatível, não testada aqui, é que essa regra vem do envelhecimento parado, enquanto em descargas pesadas o desgaste mecânico do eletrodo domina. Há um viés possível: a capacidade das células quentes é medida a ${fmt(B.ref_temp_hot, 0)} °C e a das frias a ${fmt(B.ref_temp_cold, 0)} °C, e a medida mais fria tende a penalizar mais a célula desgastada. Isso pode esconder uma aceleração pequena, não uma de 5 vezes.`;
  $('rv-status').textContent = '';
  document.getElementById('rv').dataset.state = 'ready';
}
