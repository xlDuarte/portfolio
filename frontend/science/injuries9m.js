// Phase 9m — #012 severe injuries in US manufacturing (root "lg"). OSHA Severe Injury Reports, public domain.
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY } from './ui.js';

const URL = '/data/injuries-9m.json';
const set = (k, v) => { const e = document.querySelector(`#lg [data-k="${k}"]`); if (e) e.innerHTML = v; };
const ci = (c, d = 0) => `<small>[${pct(c[0], d)}; ${pct(c[1], d)}]</small>`;
const sci = (s, d = 0) => `${pct(s.p, d)} ${ci(s.ci, d)}`;
const at = (r, d = 1) => `${pct(r.p, d)} <small>[${pct(r.lo, d)}; ${pct(r.hi, d)}]</small>`;
const yr = v => String(Math.round(v));
const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const COX = { inspected: 'Inspeção após o 1º relato', amputation: 'Amputação no 1º relato', hospitalized_2plus: 'Dois ou mais internados', machine: 'Contato com máquina em movimento' };

export async function initInjuries() {
  const d = (await getJSON(URL)).p012, R = d.rows, I = d.injures, M = d.machinery, Q = d.recurrence, H = d.heat;
  const two = Q.groups['todas'].at[1];

  set('n', `${fmt(R.manufacturing, 0)} <small>de ${fmt(R.federal, 0)}</small>`);
  set('amp', `${pct(I.mfg_amputation.p, 0)} / ${pct(I.other_amputation.p, 0)}`);
  set('rep', `${pct(two.p, 1)} <small>[${pct(two.lo, 1)}; ${pct(two.hi, 1)}]</small>`);
  set('heat', `${pct(H.summer.p, 0)} <small>de ${fmt(H.n, 0)}</small>`);
  $('lg-kpi-note').textContent = `${fmt(R.reports, 0)} relatos de ${R.period[0].split('-').reverse().join('/')} a ${R.period[1].split('-').reverse().join('/')}; ${fmt(R.federal, 0)} são de estados sob a OSHA federal, e ${fmt(R.manufacturing, 0)} deles vêm da indústria de transformação. Cada relato é uma internação, amputação ou perda de olho; mortes são comunicadas por outro canal e não entram nesta base.`;

  // ---- what injures
  table('lg-div', ['Tipo de evento', 'Indústria', 'Demais setores'], I.divisions.map(x => [x.division, pct(x.mfg, 1), pct(x.other, 1)]));
  table('lg-events', ['Evento', 'Relatos', 'Parte da indústria', 'Com amputação'], I.events.map(e => [e.title, fmt(e.n, 0), pct(e.share, 1), pct(e.amputation, 0)]));
  table('lg-ind', ['Segmento (NAICS)', 'Relatos', 'Com amputação', 'Contato com máquina em movimento'],
    I.industries.map(x => [`${x.name} (${x.naics})`, fmt(x.n, 0), sci(x.amputation), pct(x.machine, 0)]));
  const BM = M.by_mode;
  table('lg-mach', ['Momento', 'Relatos', 'Com amputação', 'Dedos atingidos', 'Inspecionados'], [
    ['Operação normal', fmt(BM.operation.n, 0), sci(BM.operation.amputation), sci(BM.operation.fingers), sci(BM.operation.inspected)],
    ['Manutenção ou limpeza', fmt(BM.maintenance.n, 0), sci(BM.maintenance.amputation), sci(BM.maintenance.fingers), sci(BM.maintenance.inspected)]]);
  const Y = M.years, v2 = Y.filter(y => y.year <= d.settings.v2_last_year), v3 = Y.filter(y => y.year >= d.settings.v2_last_year);
  const ser = (rows, dash, label) => ({ x: rows.map(y => y.year), y: rows.map(y => y.maintenance.p), band: { lo: rows.map(y => y.maintenance.ci[0]), hi: rows.map(y => y.maintenance.ci[1]) }, color: AMBER, dash, label });
  chart($('lg-maint'), [ser(v2, null, 'OIICS 2.01'), ser(v3, '5 3', 'OIICS 3.0 (a partir de 2024)')],
    { height: 280, xLabel: 'ano', yLabel: 'em manutenção ou limpeza', yDomain: [0.3, 0.7], xFmt: yr, yFmt: v => pct(v, 0) });
  const ev0 = I.events[0], ev1 = I.events[1], y15 = Y[0], y23 = Y.find(y => y.year === 2023);
  const contato = I.divisions.find(x => x.division.startsWith('Contato')), quedas = I.divisions.find(x => x.division.startsWith('Quedas'));
  $('lg-what-note').textContent = `Na fábrica, a lesão grave vem da máquina. Contato com objetos e equipamentos responde por ${pct(contato.mfg, 0)} dos relatos da indústria, contra ${pct(contato.other, 0)} nos demais setores, onde as quedas lideram (${pct(quedas.other, 0)}). Por isso a amputação é tão mais comum: ${pct(I.mfg_amputation.p, 0)} dos relatos da indústria têm amputação, e ${pct(I.fingers_v2, 0)} atingem os dedos (2015–2023). Os dois eventos mais comuns são ficar preso em máquina em movimento, na operação normal (${pct(ev0.share, 0)}) e na manutenção ou limpeza (${pct(ev1.share, 0)}). Esse segundo é o trabalho que o bloqueio e etiquetagem de energia (lockout/tagout) deveria tornar seguro, e três em cada quatro desses casos terminam em amputação. A parcela de manutenção entre os acidentes com máquina subiu de ${pct(y15.maintenance.p, 0)} em 2015 para ${pct(y23.maintenance.p, 0)} em 2023, ainda na mesma codificação. Os relatos não dizem se o motivo é a manutenção ter ficado mais perigosa, a operação ter ficado mais protegida ou o preenchimento ter mudado.`;

  // ---- recurrence
  const C = Q.curves, cs = (k, color, label) => ({ x: C[k].days, y: C[k].p, band: { lo: C[k].lo, hi: C[k].hi }, color, label });
  chart($('lg-km'), [cs('inspecionadas', RED, 'inspecionadas após o 1º relato'), cs('não inspecionadas', BLUE, 'não inspecionadas')],
    { height: 300, xLabel: 'dias desde o primeiro relato', yLabel: 'já comunicou outra lesão grave', xDomain: [0, 1095], yDomain: [0, 0.2], xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0),
      vlines: [{ x: 365, label: '1 ano' }, { x: 730, label: '2 anos' }] });
  table('lg-groups', ['Estabelecimentos, pelo primeiro relato', 'Quantos', 'Em 1 ano', 'Em 2 anos', 'Em 3 anos'],
    Object.entries(Q.groups).map(([k, g]) => [k[0].toUpperCase() + k.slice(1), fmt(g.n, 0), at(g.at[0]), at(g.at[1]), at(g.at[2])]));
  table('lg-rind', ['Segmento', 'Estabelecimentos', 'Outra lesão grave em 2 anos'], Q.industries.map(x => [x.name, fmt(x.n, 0), at({ p: x.p2y, lo: x.lo, hi: x.hi })]));
  const ce = Q.cox;
  table('lg-cox', ['Variável', 'Razão de risco', 'IC 95 %', 'p'], [
    ['Inspeção após o 1º relato, sem ajuste', fmt(Q.cox_crude.hr, 2), `[${fmt(Q.cox_crude.lo, 2)}; ${fmt(Q.cox_crude.hi, 2)}]`, ''],
    ...Object.entries(COX).map(([k, lab]) => [lab + (k === 'inspected' ? ', ajustada' : ''), fmt(ce[k].hr, 2), `[${fmt(ce[k].lo, 2)}; ${fmt(ce[k].hi, 2)}]`, fmt(ce[k].p, 3)])]);
  const ri = [...Q.industries].sort((a, b) => b.p2y - a.p2y), insp = Q.groups['inspecionadas após o 1º relato'].at[1], noin = Q.groups['não inspecionadas'].at[1];
  $('lg-rep-note').textContent = `${fmt(Q.establishments, 0)} estabelecimentos industriais comunicaram pelo menos uma lesão grave. ${pct(Q.repeat_share, 0)} deles comunicaram mais de uma e respondem por ${pct(Q.repeat_reports, 0)} dos relatos; o recordista tem ${fmt(Q.max_reports, 0)}. Depois do primeiro relato, a chance de outro é de ${pct(Q.groups['todas'].at[0].p, 1)} em um ano e ${pct(two.p, 1)} em dois. O segmento muda muito esse número: em dois anos, ${ri[0].name.toLowerCase()} chega a ${pct(ri[0].p2y, 0)} e ${ri[ri.length - 1].name.toLowerCase()} fica em ${pct(ri[ri.length - 1].p2y, 0)}, uma diferença que mistura risco e tamanho da fábrica. A inspeção não aparece associada a menos repetição. Em dois anos, ${pct(insp.p, 1)} das inspecionadas e ${pct(noin.p, 1)} das não inspecionadas comunicaram outra lesão grave. Ajustando pelo que a OSHA vê ao decidir, a razão de risco é ${fmt(ce.inspected.hr, 2)} [${fmt(ce.inspected.lo, 2)}; ${fmt(ce.inspected.hi, 2)}]. Isso não prova que a inspeção não funciona. A OSHA tende a inspecionar onde vê mais risco, inclusive o que o relato não mostra. E uma empresa inspecionada pode passar a comunicar com mais rigor, o que esconde uma eventual queda nas lesões. Para separar esses efeitos seria preciso uma regra de seleção conhecida ou um sorteio de inspeções, e esta base não tem nenhum dos dois.`;

  // ---- heat
  const HM = H.months;
  chart($('lg-heatm'), [
    { x: HM.map(m => m.month), y: HM.map(m => m.all), color: RED, width: 2, label: 'todos os setores' },
    { x: HM.map(m => m.month), y: HM.map(m => m.mfg), color: BLUE, width: 2, label: 'indústria' }],
  { height: 280, xLabel: 'mês', yLabel: 'relatos', xDomain: [1, 12], xFmt: v => MONTHS[Math.round(v) - 1] || '', yFmt: v => fmt(v, 0) });
  const hy = H.years.filter(y => y.months === 12), top = [...hy].sort((a, b) => b.n - a.n)[0];
  $('lg-heat-note').textContent = `São ${fmt(H.n, 0)} relatos de lesão por calor ambiente em onze anos. Quase todos são internações sem amputação, e ${pct(H.summer.p, 0)} caem em junho, julho e agosto. A indústria responde por ${pct(H.mfg_share, 0)} deles, ${fmt(H.mfg, 0)} relatos: o calor não é só problema de quem trabalha ao ar livre. Por ano, o calor fica entre ${pct(Math.min(...hy.map(y => y.share.p)), 1)} e ${pct(Math.max(...hy.map(y => y.share.p)), 1)} de todos os relatos, com o maior número em ${top.year} (${fmt(top.n, 0)}). A série é curta e não tem temperatura para comparar, então não diz se o calor no trabalho está aumentando.`;

  $('lg-status').textContent = '';
  document.getElementById('lg').dataset.state = 'ready';
}
