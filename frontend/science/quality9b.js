// Phase 9b — #015 attribute control charts (root "qc"), #092 Bernoulli CUSUM with measured run lengths (root "ar").
// Real pass/fail sequence of a semiconductor line (SECOM, UCI, CC BY 4.0).
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY } from './ui.js';

const URL = '/data/quality-9b.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const br = s => s.slice(0, 10).split('-').reverse().join('/');
const pv = p => (p < 0.001 ? '< 0,001' : fmt(p, 3));

// ---------------------------------------------------------------- #015
export async function initPChart() {
  const d = (await data()).p015, B = d.betabinom, A = d.after_change, C = d.chart;
  set('qc', 'pbar', pct(d.pbar, 1));
  set('qc', 'rho', `${fmt(B.rho, 3)} <small>(p ${pv(B.p_value)})</small>`);
  set('qc', 'tail', `${pct(d.tail3.binomial, 1)} / ${pct(d.tail3.betabinomial, 1)}`);
  set('qc', 'sig', `${d.signals_p} / ${d.signals_laney}`);
  $('qc-kpi-note').textContent = `${fmt(d.entities, 0)} entidades em ${d.days} dias de produção, de ${br(d.first)} a ${br(d.last)}; ${d.fails} reprovadas. Dia típico com ${d.day_size.median} entidades (de ${d.day_size.min} a ${d.day_size.max}).`;
  const xs = C.t.map((_, i) => i);
  chart($('qc-chart'), [{ x: xs, y: C.p, color: '#1f2933', width: 0, dots: true, label: 'fração diária reprovada' },
    { x: xs, y: C.ucl, color: AMBER, width: 1.2, dash: '4 3', label: 'limite da carta p' },
    { x: xs, y: C.ucl_laney, color: BLUE, width: 1.4, label: 'limite da carta p′ de Laney' }],
  { height: 300, xLabel: '', yLabel: 'fração reprovada', yDomain: [0, 1], xFmt: i => br(C.t[Math.round(i)] ?? '').slice(0, 5), yFmt: v => pct(v, 0),
    hlines: [{ y: d.pbar, color: GREY, dash: '2 3' }] });
  table('qc-table', ['Teste', 'Período inteiro', `A partir de ${br(A.from)}`],
    [['Taxa média de falha', pct(d.pbar, 1), pct(A.pbar, 1)],
      ['Correlação diária ρ (beta-binomial) e p contra a binomial', `${fmt(B.rho, 3)}; p ${pv(B.p_value)}`, `${fmt(A.rho, 3)}; p ${pv(A.p_value)}`],
      ['σ dos escores z (Laney; 1 = binomial)', fmt(d.sigma_z, 2), fmt(A.sigma_z, 2)],
      ['Dias acima do limite: carta p / p′', `${d.signals_p} / ${d.signals_laney}`, `${A.signals_p} / ${A.signals_laney}`],
      ['Sequências de aprovação e reprovação: observadas / esperadas (Wald–Wolfowitz)', `${fmt(d.runs.runs, 0)} / ${fmt(d.runs.expected, 0)}; p ${pv(d.runs.p_value)}`, '—']]);
  $('qc-note').textContent = `As falhas não são independentes. Elas vêm agrupadas (${fmt(d.runs.runs, 0)} sequências contra ${fmt(d.runs.expected, 0)} esperadas), e entidades do mesmo dia têm correlação de ${fmt(B.rho, 3)}. Isso parece pouco, mas dobra a chance de um dia típico ter 3 ou mais reprovações: ${pct(d.tail3.betabinomial, 1)} contra ${pct(d.tail3.binomial, 1)} pela binomial. Boa parte da dispersão vem de uma mudança de patamar: até agosto, a taxa estava perto de 14 %, e depois de 21/08 caiu para ${pct(A.pbar, 1)}. Com a taxa recalculada a partir dessa data, a correlação cai para ${fmt(A.rho, 3)}, mas continua significativa (p ${pv(A.p_value)}). Para esta linha, a carta p′ de Laney, com limites ${fmt(100 * (d.sigma_z - 1), 0)} % mais largos, é a escolha certa, e a média de referência precisa ser refeita depois de cada mudança de processo confirmada.`;
  table('qc-month', ['Mês', 'Entidades', 'Taxa de falha'],
    Object.entries(d.monthly).map(([m, r]) => [{ 7: 'Julho', 8: 'Agosto', 9: 'Setembro', 10: 'Outubro' }[+m] ?? m, fmt(r.n, 0), pct(r.rate, 1)]));
  done('qc');
}

// ---------------------------------------------------------------- #092
export async function initCUSUM() {
  const d = (await data()).p092, T = d.arl, M = d.monitoring, O = d.arl0_overdispersed;
  const cu = 'CUSUM de Bernoulli', sh = 'Carta p diária (calibrada)', sh3 = 'Carta p diária (3σ)', ew = 'EWMA de Bernoulli (λ = 0,05)';
  set('ar', 'arl2', `${fmt(T['2.0'][cu].arl, 0)} / ${fmt(T['2.0'][sh].arl, 0)}`);
  set('ar', 'cp', `${br(M.change_point)} <small>(${pct(d.segments[0].rate, 1)} → ${pct(d.segments[1].rate, 1)})</small>`);
  set('ar', 'delay', `${M.delay_entities} entidades <small>(alarme em ${br(M.first_low_signal)})</small>`);
  set('ar', 'arl0', `${fmt(O[cu].arl, 0)} <small>(CUSUM)</small>`);
  $('ar-kpi-note').textContent = `Taxa de referência do estudo: ${pct(d.p0, 2)} (média da sequência inteira). Limiares para ARL₀ = ${d.target_arl0}: h = ${fmt(d.h_cusum, 2)} no CUSUM e ${fmt(d.k_shewhart, 2)}σ na carta p diária. Correlação diária usada na simulação: ρ = ${fmt(d.rho, 3)}.`;
  const C = d.chart, cut = C.i_low.findIndex(i => i > C.i_II[0] - 300);
  chart($('ar-chart'), [
    { x: C.i_low.slice(0, cut), y: C.s_low.slice(0, cut).map(v => v / M.h_low), color: BLUE, width: 1.3, label: 'CUSUM para queda (referência: 300 primeiras)' },
    { x: C.i_II, y: C.s_II.map(v => v / M.h_rebaseline), color: AMBER, width: 1.3, label: 'CUSUM para alta (nova referência)' }],
  { height: 300, xLabel: '', yLabel: 'estatística / limiar', yDomain: [0, 1.3], xFmt: i => br(C.dates[Math.round(i)] ?? '').slice(0, 5), yFmt: v => fmt(v, 1),
    hlines: [{ y: 1, color: RED, dash: '4 3', label: 'alarme' }], vlines: [{ x: M.change_index, color: GREY, dash: '3 3', label: 'mudança estimada' }] });
  $('ar-chart-note').textContent = `A referência das 300 primeiras entidades (até ${br(M.phase1_end)}) é ${pct(M.p_phase1, 1)}. A segmentação da sequência inteira acha uma única mudança, em ${br(M.change_point)}. O CUSUM para queda alarma ${M.delay_entities} entidades depois, em ${br(M.first_low_signal)}; daí em diante, alarmaria sem parar, porque o processo ficou melhor que a referência antiga. Com a nova referência (${pct(M.p_rebaseline, 1)}, das 300 entidades seguintes), o CUSUM para alta alarma em ${M.rebaseline_signals.map(br).join(', ')}: a taxa de outubro voltou a subir.`;
  const ms = Object.keys(T), dets = [cu, ew, sh3, sh];
  table('ar-table', ['Detector', ...ms.map(m => (m === '1.0' ? 'Taxa de referência (falso alarme)' : `${fmt(+m, 1)} × a taxa`)), 'Falso alarme com a dispersão real'],
    dets.map(k => [k === cu ? `<strong>${k}</strong>` : k, ...ms.map(m => `${fmt(T[m][k].arl, 0)} <small>± ${fmt(1.96 * T[m][k].se, 0)}</small>`), fmt(O[k].arl, 0)]));
  $('ar-note').textContent = `Com o mesmo alarme falso (cerca de 1 a cada 500 entidades), o CUSUM detecta a duplicação da taxa em ${fmt(T['2.0'][cu].arl, 0)} entidades, cerca de 3,5 dias de produção. A carta p diária leva ${fmt(T['2.0'][sh].arl, 0)}. O EWMA com λ pequeno empata com o CUSUM. A carta p com 3σ fixo dispara pouco (${fmt(T['1.0'][sh3].arl, 0)} entidades até o alarme falso), mas demora ${fmt(T['2.0'][sh3].arl, 0)} para ver a duplicação. Os números de projeto supõem peças independentes. Com a correlação diária medida na linha, o alarme falso chega em ${fmt(O[cu].arl, 0)} entidades no CUSUM, menos da metade da meta. O limiar precisa ser calibrado com o modelo de dispersão, não com a binomial.`;
  done('ar');
}
