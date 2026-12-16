// Phase 9g — #030 delivery promise and conformal bounds (root "et"). Real Olist orders (CC BY-NC-SA 4.0, fetch-only;
// only aggregates are published).
import { $, table, chart, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREEN, GREY } from './ui.js';

const URL = '/data/eta-9g.json';
const set = (k, v) => { const e = document.querySelector(`#et [data-k="${k}"]`); if (e) e.innerHTML = v; };
const ci = (c, d = 1) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const MONTHS = { '03': 'março', '04': 'abril', '05': 'maio', '06': 'junho', '07': 'julho', '08': 'agosto' };
const mname = m => MONTHS[m.slice(5)] || m;

export async function initETA() {
  const d = (await getJSON(URL)).p030, Ol = d.olist, M = Object.fromEntries(d.methods.map(m => [m.key, m]));
  const g93 = d.gaps['0.929'];
  set('olist', `${pct(Ol.on_time, 1)} / ${fmt(Ol.mean_promise, 1)} <small>dias</small>`);
  set('gap', `${fmt(-g93.gap, 1)} <small>dias</small>`);
  set('cov', `${pct(M.split.coverage, 1)} / ${pct(M.rolling.coverage, 1)}`);
  set('worst', `${pct(M.split.worst_month[1], 1)} <small>(${mname(M.split.worst_month[0])})</small>`);
  $('et-kpi-note').textContent = `${fmt(d.n.train, 0)} pedidos de treino, ${fmt(d.n.calib, 0)} de calibração e ${fmt(d.n.test, 0)} de teste. No teste, o pedido típico chegou em ${fmt(Ol.median_lead, 1)} dias e a Olist prometeu ${fmt(Ol.median_promise, 1)}: a folga mediana é de ${fmt(Ol.slack_median, 1)} dias. O modelo de mediana erra em média ${fmt(d.model.mae_median, 1)} dias.`;

  const F = d.frontier;
  chart($('et-front'), [
    { x: F.olist.map(p => p.rate), y: F.olist.map(p => p.mean), color: GREY, width: 2, label: 'data da Olist + k dias' },
    { x: F.model.map(p => p.rate), y: F.model.map(p => p.mean), color: BLUE, width: 2, label: 'quantil de 90 % do modelo + k dias' },
  ], { height: 300, xLabel: 'entregas no prazo', yLabel: 'prazo médio prometido (dias)', xFmt: v => pct(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: Ol.on_time, color: AMBER, label: `Olist hoje: ${pct(Ol.on_time, 1)}` }] });
  table('et-gaps', ['Entregas no prazo', 'Diferença no prazo médio (dias)', 'IC 95 %'],
    Object.entries(d.gaps).map(([r, g]) => [pct(+r, 1) + (+r === 0.929 ? ' (taxa atual da Olist)' : ''), sgn(g.gap, 1), ci(g.ci)]));
  const all = Object.values(d.gaps).map(g => -g.gap);
  $('et-front-note').textContent = `Em qualquer nível de pontualidade, o modelo precisa de um prazo médio ${fmt(Math.min(...all), 1)} a ${fmt(Math.max(...all), 1)} dias menor que o da Olist. Os intervalos vêm de um bootstrap das ${g93.blocks} semanas de compra e excluem o zero. Na taxa atual da Olist, ${pct(Ol.on_time, 1)}, o ganho é de ${fmt(-g93.gap, 1)} dia (IC ${ci([-g93.ci[1], -g93.ci[0]])}). O modelo ordena melhor quem vai demorar: usa a rota, o peso e o histórico do vendedor, além do próprio prazo da Olist. Esse ganho supõe que o deslocamento certo é conhecido. Na prática ele precisa ser estimado com dados passados, e a próxima seção mostra quanto se perde nisso.`;

  const W = d.weekly, wx = W.weeks.map((_, i) => i);
  const wl = W.weeks.map(w => { const [a] = w.split('/'); const [, mm, dd] = a.split('-'); return `${dd}/${mm}`; });
  const strike = W.weeks.findIndex(w => w.startsWith('2018-05-21'));
  chart($('et-week'), [
    { x: wx, y: W.olist, color: GREY, width: 1.5, label: 'data da Olist' },
    { x: wx, y: W.split, color: AMBER, width: 1.8, label: 'limite fixo' },
    { x: wx, y: W.rolling, color: BLUE, width: 2, label: 'janela móvel' },
    { x: wx, y: W.aci, color: RED, width: 1.4, label: 'adaptativo' },
  ], { height: 300, xLabel: 'semana de compra (início)', yLabel: 'entregues no limite', yDomain: [0.5, 1.01],
    xFmt: v => wl[Math.round(v)] || '', yFmt: v => pct(v, 0), hlines: [{ y: 0.95, color: GREEN }],
    vlines: strike >= 0 ? [{ x: strike, color: GREY, label: 'greve dos caminhoneiros', dy: 200 }] : [] });
  table('et-methods', ['Limite', 'Cobertura', 'Prazo médio (dias)', 'Prazo mediano (dias)', 'Pior mês', 'Pior região'],
    d.methods.map(m => [m.name, pct(m.coverage, 1), fmt(m.mean_bound, 1), fmt(m.median_bound, 1), `${mname(m.worst_month[0])}: ${pct(m.worst_month[1], 1)}`, `${m.worst_region[0]}: ${pct(m.worst_region[1], 1)}`]));
  const R = d.rolling_match, wk = s => W.rolling[W.weeks.findIndex(w => w.startsWith(s))];
  $('et-methods-note').textContent = `O limite fixo foi calibrado em janeiro e fevereiro, meses de entregas lentas; com a melhora a partir de abril, cobre ${pct(M.split.coverage, 1)} e promete ${fmt(M.split.mean_bound, 1)} dias em média, mais que o necessário. Em março, quando os atrasos pioraram, cai para ${pct(M.split.worst_month[1], 1)}. A janela móvel acompanha o ritmo e acerta o alvo no total (${pct(M.rolling.coverage, 1)}) com ${fmt(M.rolling.mean_bound, 1)} dias, mas cai para ${pct(wk('2018-05-14'), 0)} e ${pct(wk('2018-05-21'), 0)} nas compras da semana anterior à greve dos caminhoneiros e da semana em que ela começou. A queda coincide com a greve; a página não testa a causa. Mirando a pontualidade atual da Olist (${pct(R.target, 1)}), a mesma regra entrega ${pct(R.coverage, 1)} com prazo médio de ${fmt(R.mean_bound, 1)} dias, contra ${fmt(Ol.mean_promise, 1)} da Olist. O ganho visto na curva se perde porque os rótulos chegam com atraso: o limite só aprende com um pedido quando ele é entregue. O método adaptativo, com o passo fixado antes do teste, cobre ${pct(M.aci.coverage, 1)} no total, mas oscila: depois das semanas ruins de março, o nível despenca e o prazo médio vai a ${fmt(M.aci.mean_bound, 0)} dias, uma garantia inútil para o cliente.`;
  table('et-sens', ['Passo', 'Resíduos', 'Cobertura', 'Prazo médio (dias)', 'Nível mínimo e máximo'],
    d.aci_sensitivity.map(s => [String(s.gamma).replace('.', ','), s.scores, pct(s.coverage, 1), fmt(s.mean_bound, 1), `${fmt(s.alpha_min, 2)} a ${fmt(s.alpha_max, 2)}`]));
  const best = d.aci_sensitivity.reduce((a, b) => (Math.abs(b.coverage - 0.95) < 0.01 && b.mean_bound < a.mean_bound ? b : a), { mean_bound: Infinity });
  $('et-sens-note').textContent = `Com passo menor e resíduos fixos, o método adaptativo acerta o alvo (${pct(best.coverage, 1)}) com ${fmt(best.mean_bound, 1)} dias, melhor que a janela móvel. Mas esse passo foi escolhido olhando o teste. Em produção, ele precisaria ser escolhido num período de validação separado. A cerca de 200 entregas por dia e com o rótulo chegando de 1 a 3 semanas depois, cada semana ruim derruba o nível centenas de vezes antes que a primeira correção faça efeito.`;

  const reg = d.regions.map(r => [r.r, fmt(r.n, 0), pct(r.olist, 1), pct(M.split.by_region[r.r], 1), pct(M.mondrian.by_region[r.r], 1), pct(M.rolling.by_region[r.r], 1)]);
  table('et-reg', ['Região', 'Pedidos', 'Data da Olist', 'Limite fixo', 'Fixo por região', 'Janela móvel'], reg);
  const ne = d.regions.find(r => r.r === 'Nordeste'), no = d.regions.find(r => r.r === 'Norte');
  $('et-reg-note').textContent = `A data da Olist falha mais no Nordeste (${pct(ne.olist, 1)} no prazo) e no Norte (${pct(no.olist, 1)}) que no Sudeste. O limite fixo cobre todas as regiões acima de ${pct(Math.min(...Object.values(M.split.by_region)), 0)}, mas porque é largo demais em geral. A garantia de 95 % vale na média, não em cada região: na janela móvel, o Norte fica em ${pct(M.rolling.by_region.Norte, 1)}. Calibrar por região sobe o Norte de ${pct(M.split.by_region.Norte, 1)} para ${pct(M.mondrian.by_region.Norte, 1)} no limite fixo, mas a região tem só ${fmt(no.n, 0)} pedidos no teste.`;
  $('et-status').textContent = '';
  document.getElementById('et').dataset.state = 'ready';
}
