// Phase 9n — #086 risk matrix against expected losses (root "mz"). OSHA severe injury reports, US manufacturing.
import { $, table, chart, fmt, pct, getJSON, RED, AMBER, GREEN, BLUE, GREY } from './ui.js';

const URL = '/data/riskmatrix-9n.json';
const set = (k, v) => { const e = document.querySelector(`#mz [data-k="${k}"]`); if (e) e.innerHTML = v; };
const COLOR = { 'baixo': GREEN, 'médio': BLUE, 'alto': AMBER, 'crítico': RED };
const r1 = v => fmt(v, v < 10 ? 1 : 0);
const lg = v => Math.log10(v);

export async function initRiskMatrix() {
  const d = (await getJSON(URL)).p086, R = d.rows, B = Object.fromEntries(d.bands.map(b => [b.band, b])), A = d.agreement;
  const crit = B['crítico'], designs = d.designs.slice(1), O = d.out_of_time;

  set('crit', `${fmt(crit.hazards, 0)} <small>de ${fmt(R.hazards, 0)}</small> · ${pct(crit.risk_share, 0)}`);
  set('range', `${fmt(crit.ratio, 0)} vezes`);
  set('design', `${pct(Math.min(...designs.map(x => x.changed)), 0)} a ${pct(Math.max(...designs.map(x => x.changed)), 0)}`);
  set('oot', `${pct(O.changed, 0)} <small>(${fmt(O.n_changed, 0)} perigos)</small>`);
  $('mz-kpi-note').textContent = `${fmt(R.manufacturing_reports, 0)} relatos de lesão grave da indústria em ${R.years[0]}–${R.years[1]}, ${pct(R.severe_share, 0)} deles com amputação ou perda de olho, agrupados em ${fmt(R.hazards, 0)} tipos de evento. Somados, são ${fmt(R.expected_severe, 0)} amputações ou perdas de olho por ano.`;

  // ---- matrix
  const P = d.points.filter(p => p.freq > 0);
  const series = Object.keys(COLOR).map(b => {
    const pts = P.filter(p => p.band === b);
    return { x: pts.map(p => lg(p.freq)), y: pts.map(p => p.p), color: COLOR[b], dots: true, r: 4.5, opacity: 0.85, label: b };
  });
  const xs = [lg(2), lg(600)];
  const iso = [1, 10, 100].map(r => {
    const x = [], y = [];
    for (let v = xs[0]; v <= xs[1]; v += 0.02) { const pr = r / 10 ** v; if (pr <= 0.9) { x.push(v); y.push(pr); } }
    return { x, y, color: GREY, dash: '6 4', width: 1 };
  });
  chart($('mz-scatter'), [...iso, ...series],
    { height: 360, xLabel: 'relatos por ano (escala log)', yLabel: 'parcela com amputação ou perda de olho', xDomain: xs, yDomain: [0, 0.9],
      xFmt: v => fmt(10 ** v, 0), yFmt: v => pct(v, 0),
      vlines: d.edges.freq.map(f => ({ x: lg(f) })), hlines: d.edges.impact.map(i => ({ y: i })) });
  table('mz-bands', ['Cor', 'Perigos', 'Parte dos relatos', 'Parte das amputações esperadas', 'Amputações esperadas por ano, do menor ao maior'],
    d.bands.slice().reverse().map(b => [b.band, fmt(b.hazards, 0), pct(b.reports_share, 0), pct(b.risk_share, 1), `${r1(b.risk_min)} a ${r1(b.risk_max)}`]));
  table('mz-top', ['#', 'Perigo', 'Relatos por ano', 'Com amputação ou perda de olho', 'Esperadas por ano', 'Célula (P × I)', 'Cor'],
    d.top.map(h => [h.rank, h.title, r1(h.freq), pct(h.p, 0), `${r1(h.risk)} <small>[${r1(h.risk_lo)}; ${r1(h.risk_hi)}]</small>`, `${h.L} × ${h.I} = ${h.score}`, h.band]));
  const t0 = d.top[0], tC = d.top.filter(h => h.band === 'crítico').slice(-1)[0];
  $('mz-map-note').textContent = `A matriz acerta o essencial. Os ${fmt(crit.hazards, 0)} perigos críticos juntam ${pct(crit.risk_share, 0)} das amputações esperadas, e a cor sobe junto com o risco na maior parte do tempo (τ de Kendall ${fmt(A.tau, 2)}). O problema é o que fica dentro de cada cor. No crítico estão "${t0.title.toLowerCase()}", com ${r1(t0.risk)} amputações esperadas por ano, e perigos com ${r1(crit.risk_min)}, uma diferença de ${fmt(crit.ratio, 0)} vezes sob a mesma cor. No outro extremo, ${fmt(B['baixo'].hazards, 0)} dos ${fmt(R.hazards, 0)} perigos são baixos, cobrem ${pct(B['baixo'].reports_share, 0)} dos relatos e só ${pct(B['baixo'].risk_share, 1)} das amputações. Eles podem ter outro dano grave, como as quedas, mas a régua escolhida não o mede.`;

  // ---- what it loses
  table('mz-rev', ['Perigo com mais risco', 'Esperadas por ano', 'Cor', 'Perigo com menos risco', 'Esperadas por ano', 'Cor', 'Razão'],
    d.reversals.map(x => [x.higher.title, r1(x.higher.risk), `${x.higher.band} (${x.higher.score})`, x.lower.title, r1(x.lower.risk), `${x.lower.band} (${x.lower.score})`, fmt(x.ratio, 1) + '×']));
  const g = d.gaps[0], rv = d.reversals[0];
  $('mz-lose-note').textContent = `Dos ${fmt(A.pairs, 0)} pares de perigos comparáveis, ${fmt(A.reversals, 0)} saem invertidos: a pontuação mais alta fica com o risco mais de duas vezes menor. Outros ${fmt(A.gaps, 0)} pares têm a mesma pontuação com risco mais de 10 vezes diferente. Um exemplo de inversão: "${rv.higher.title.toLowerCase()}" tem ${r1(rv.higher.risk)} amputações esperadas por ano e fica ${rv.higher.band}, enquanto "${rv.lower.title.toLowerCase()}" tem ${r1(rv.lower.risk)} e fica ${rv.lower.band}, porque cai numa linha de impacto acima. Um exemplo de lacuna: "${g.higher.title.toLowerCase()}" e "${g.lower.title.toLowerCase()}" têm a mesma pontuação, com ${fmt(g.ratio, 0)} vezes de diferença no risco. É o efeito descrito por Cox em 2008: ao discretizar os dois eixos, a matriz junta riscos muito diferentes e às vezes troca a ordem de riscos próximos de um corte. Quando os números existem, como aqui, ordenar pelo produto não custa nada a mais.`;

  // ---- dependence on choices and noise
  table('mz-designs', ['Cortes', 'Perigos que mudam de cor', 'τ de Kendall', 'Inversões', 'Lacunas', 'Críticos', 'Amputações nos críticos'],
    d.designs.map(x => [x.design, pct(x.changed, 0), fmt(x.tau, 2), fmt(x.reversals, 0), fmt(x.gaps, 0), fmt(x.critical, 0), pct(x.critical_risk, 0)]));
  const S = d.stability;
  table('mz-unstable', ['Perigo', 'Esperadas por ano', 'Cor', 'Mantém a cor'], S.list.map(h => [h.title, `${r1(h.risk)} <small>[${r1(h.risk_lo)}; ${r1(h.risk_hi)}]</small>`, h.band, pct(h.stability, 0)]));
  table('mz-oot', ['Perigo', O.periods[0], O.periods[1]], O.moves.map(x => [x.title, `${x.from} (${r1(x.risk_from)})`, `${x.to} (${r1(x.risk_to)})`]));
  const lin = d.designs.find(x => x.design.startsWith('Frequência em faixas iguais')), qq = d.designs.find(x => x.design.startsWith('Quintis'));
  $('mz-move-note').textContent = `As cores dependem de quem desenha a matriz. Com cortes que uma equipe poderia defender igualmente, de ${pct(Math.min(...designs.map(x => x.changed)), 0)} a ${pct(Math.max(...designs.map(x => x.changed)), 0)} dos perigos mudam de cor. Em escala linear, só ${fmt(lin.critical, 0)} perigos ficam críticos e eles juntam ${pct(lin.critical_risk, 0)} das amputações; em quintis, são ${fmt(qq.critical, 0)}. Os dados também tremem. Com o ruído de amostragem de nove anos de relatos, ${fmt(S.below80, 0)} perigos mantêm a cor em menos de 80 % das simulações, quase todos perto de um corte. De um período para o outro, ${pct(O.changed, 0)} dos perigos mudam de cor. A ordem pelo risco quase não muda: correlação de Spearman de ${fmt(O.spearman, 2)} e ${fmt(O.top10_overlap, 0)} dos 10 primeiros em comum. Os perigos que importam continuam críticos nos dois períodos (${fmt(O.critical_overlap, 0)} em comum). O que oscila é a faixa do meio, e é nela que a cor decide o que vai para a pauta.`;

  $('mz-status').textContent = '';
  document.getElementById('mz').dataset.state = 'ready';
}
