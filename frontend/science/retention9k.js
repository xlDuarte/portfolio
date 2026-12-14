// Phase 9k — #095 B2B account retention (root "rn"). Real wholesale accounts from Online Retail II (UCI, CC BY 4.0).
import { $, table, chart, forest, fmt, pct, sgn, getJSON, BLUE, RED, GREEN, AMBER, GREY } from './ui.js';

const URL = '/data/retention-9k.json';
const set = (k, v) => { const e = document.querySelector(`#rn [data-k="${k}"]`); if (e) e.innerHTML = v; };
const pci = (c, d = 0) => `<small>[${pct(c[0], d)}; ${pct(c[1], d)}]</small>`;
const money = v => '£ ' + fmt(v, 0);
const FEAT = {
  log_recency: 'dias desde a última compra', log_invoices: 'número de faturas', log_revenue: 'receita na janela',
  trend: 'tendência da receita', lines_per_invoice: 'linhas por fatura', uk: 'cliente do Reino Unido',
};

export async function initRetention() {
  const d = (await getJSON(URL)).p095, B = d.bridge, A = B.all, S = d.returns, L = d.lapse;
  const M = Object.fromEntries(L.models.map(m => [m.model, m]));
  const full = M['logística: completo'], refit = M['MBG/NBD reajustado em jun/2011, sem rótulos'];
  const old = M['MBG/NBD, parâmetros de jun/2010'], win = M['MBG/NBD reajustado, só com a janela de 6 meses'];
  const r90 = S.rules.find(r => r.days === 90), r180 = S.rules.find(r => r.days === 180);

  set('nrr', `${pct(A.nrr, 0)} / ${pct(A.grr, 0)}`);
  set('loss', `${pct(A.churn, 0)} / ${pct(A.contraction, 0)}`);
  set('false', pct(r90.false_churn, 0));
  set('auc', `${fmt(full.auc, 2)} / ${fmt(refit.auc, 2)}`);
  $('rn-kpi-note').textContent = `${fmt(A.accounts, 0)} contas compraram entre dez/2009 e nov/2010, somando ${money(A.base)}. NRR é a receita delas no ano seguinte dividida pela do primeiro ano; GRR é o mesmo sem contar o que cresceu. Perdas em % da receita do primeiro ano.`;

  // ---- bridge
  const comp = [['Perdida com contas que pararam (churn)', A.churn, A.ci.churn], ['Perdida com contas que compraram menos (contração)', A.contraction, A.ci.contraction],
    ['Mantida (GRR = 100 % − churn − contração)', A.grr, A.ci.grr], ['Ganha com contas que compraram mais (expansão)', A.expansion, A.ci.expansion],
    ['Receita do segundo ano (NRR = GRR + expansão)', A.nrr, A.ci.nrr], ['Contas que pararam, por número de contas', A.logo_churn, A.ci.logo_churn]];
  table('rn-bridge', ['Componente', '% da receita do primeiro ano', 'IC 95 %'],
    comp.map(([n, v, c]) => [n, pct(v, 1), `[${pct(c[0], 1)}; ${pct(c[1], 1)}]`]));
  const T = B.tiers;
  table('rn-tiers', ['Quartil de receita no 1º ano', 'Faixa', 'Parte da receita', 'Contas que pararam', 'GRR', 'NRR'],
    T.map((t, i) => [`${i + 1}º (${['menores', 'pequenas', 'médias', 'maiores'][i]})`, `${money(t.range[0])} a ${money(t.range[1])}`, pct(t.share_base, 0),
      `${pct(t.logo_churn, 0)} ${pci(t.ci.logo_churn)}`, `${pct(t.grr, 0)} ${pci(t.ci.grr)}`, `${pct(t.nrr, 0)} ${pci(t.ci.nrr)}`]));
  table('rn-half', ['Base (6 meses)', 'Seguinte (6 meses)', 'NRR', 'GRR', 'Contas que pararam'],
    B.half_year.map(h => [h.base_months.replace('…', ' a '), h.next_months.replace('…', ' a '), pct(h.nrr, 0), pct(h.grr, 0), pct(h.logo_churn, 0)]));
  const big = T[3], small = T[0], H = B.half_year;
  $('rn-bridge-note').textContent = `Um ano depois, ${pct(A.logo_churn, 0)} das contas não compraram nada, mas levaram só ${pct(A.churn, 0)} da receita: quem para costuma ser pequeno. A perda maior, ${pct(A.contraction, 0)}, veio de contas que continuaram comprando, só que menos. A expansão de quem cresceu devolveu ${pct(A.expansion, 0)}, e o NRR ficou em ${pct(A.nrr, 0)}. O porte separa dois mundos. O quartil de contas maiores tem ${pct(big.share_base, 0)} da receita, e só ${pct(big.logo_churn, 0)} dessas contas pararam. No quartil das menores, ${pct(small.logo_churn, 0)} pararam, e mesmo assim o NRR delas passa de 100 % porque as que ficaram cresceram. Comparar semestres seguidos engana: o NRR salta de ${pct(H[0].nrr, 0)} para ${pct(H[1].nrr, 0)} e volta a ${pct(H[2].nrr, 0)} só porque o segundo semestre tem o Natal. Retenção de um negócio sazonal se mede contra a mesma estação.`;

  // ---- silence
  const C = g => S.curve.filter(r => r.group === g);
  const ser = (g, color, label, dash) => { const r = C(g); return { x: r.map(v => v.mid), y: r.map(v => v.rate), band: { lo: r.map(v => v.lo), hi: r.map(v => v.hi) }, color, label, dash }; };
  chart($('rn-curve'), [ser('frequent', BLUE, 'frequentes (6+ dias de compra no ano)'), ser('occasional', AMBER, 'ocasionais'), ser('all', GREY, 'todas', '5 3')],
    { height: 320, xLabel: 'dias sem comprar na data de corte', yLabel: 'voltou em 6 meses', yDomain: [0, 1], xDomain: [0, 460],
      yFmt: v => pct(v, 0), xFmt: v => fmt(v, 0), vlines: [{ x: 90, label: '90 dias' }, { x: 180, label: '180 dias' }] });
  table('rn-rules', ['Dar como perdida após', 'Contas marcadas por corte', 'Marcadas que voltaram em 6 meses', 'Idem, só frequentes', 'Das que não voltaram, quantas a regra marcou'],
    S.rules.map(r => [`${r.days} dias`, pct(r.flagged, 0), pct(r.false_churn, 0), pct(r.false_churn_frequent, 0), pct(r.caught, 0)]));
  const bin = (g, b) => C(g).find(r => r.bin === b);
  $('rn-silence-note').textContent = `São ${fmt(S.rows, 0)} pares de conta e corte, de ${fmt(S.accounts, 0)} contas. A regra comum de 90 dias marca ${pct(r90.flagged, 0)} das contas a cada corte, e ${pct(r90.false_churn, 0)} das marcadas voltam a comprar em até 6 meses. Mesmo com 180 dias, ${pct(r180.false_churn, 0)} voltam. O silêncio pesa diferente conforme o ritmo da conta: uma conta frequente parada há 60 a 90 dias ainda volta em ${pct(bin('frequent', '60–90').rate, 0)} dos casos, e com 180 a 270 dias cai para ${pct(bin('frequent', '180–270').rate, 0)}. Uma ocasional começa mais baixa, ${pct(bin('occasional', '0–30').rate, 0)} logo após comprar, e cai devagar: com 180 a 270 dias ainda volta em ${pct(bin('occasional', '180–270').rate, 0)}. Em atacado sem contrato, "perdida" é uma probabilidade, não um estado. Um limite fixo de dias erra muito nas duas direções, e o limite útil depende do ritmo de cada conta.`;

  // ---- risk
  const dl = m => m.diff_vs_full ? `${sgn(m.diff_vs_full[0], 3)} <small>[${sgn(m.diff_vs_full[1], 3)}; ${sgn(m.diff_vs_full[2], 3)}]</small>` : 'referência';
  table('rn-models', ['Modelo', 'AUC [IC 95 %]', 'Diferença para a logística completa', 'Brier', 'Previsto / observado', 'Calibração: intercepto / inclinação', 'Paradas nos 20 % de maior risco'],
    L.models.map(m => [m.model, `${fmt(m.auc, 3)} <small>[${fmt(m.auc_ci[0], 3)}; ${fmt(m.auc_ci[1], 3)}]</small>`, dl(m), fmt(m.brier, 3),
      `${pct(m.mean_pred, 1)} / ${pct(L.test.lapse, 1)}`, `${sgn(m.intercept, 2)} / ${fmt(m.slope, 2)}`, pct(m.capture20, 0)]));
  forest($('rn-forest'), L.coefficients.map(c => ({ label: FEAT[c.feature], mean: c.or, lo: c.lo, hi: c.hi, color: c.lo > 1 ? RED : c.hi < 1 ? GREEN : GREY, note: `p = ${fmt(c.p, 3)}` })),
    { xLabel: 'razão de chances por desvio-padrão', zero: false, d: 2, left: 190 });
  const RL = L.reliability['logística: completo'], RM = L.reliability['MBG/NBD reajustado em jun/2011, sem rótulos'];
  const relSeries = (b, color, label) => [{ x: b.map(v => v.forecast), y: b.map(v => v.observed), color, dots: true, r: 4, opacity: 0.9, label },
    ...b.map(v => ({ x: [v.forecast, v.forecast], y: [v.lo, v.hi], color, width: 1.2 }))];
  chart($('rn-rel'), [...relSeries(RL, BLUE, 'regressão logística completa'), ...relSeries(RM, RED, 'MBG/NBD reajustado'),
    { x: [0, 0.6], y: [0, 0.6], color: GREY, dash: '4 3', label: 'calibração perfeita' }],
  { height: 320, xLabel: 'probabilidade prevista de parar (decil)', yLabel: 'parada observada', xDomain: [0, 0.6], yDomain: [0, 0.7], xFmt: v => pct(v, 0), yFmt: v => pct(v, 0) });
  const RK = Object.fromEntries(L.ranking.map(r => [r.rank, r.lift.find(x => x.share === 0.2)]));
  table('rn-rank', ['Ordenar as contas por', 'Paradas cobertas', 'Receita das que pararam coberta', 'Taxa de parada no grupo'],
    L.ranking.map(r => { const x = RK[r.rank]; return [r.rank, pct(x.lapses, 0), pct(x.revenue, 0), pct(x.rate, 0)]; }));
  const risk = RK['risco de parada (logística completa)'], ev = RK['receita em risco = risco × receita'];
  const P = L.mbg_params;
  $('rn-risk-note').textContent = `Treino com ${fmt(L.train.accounts, 0)} contas em 2010 e teste com ${fmt(L.test.accounts, 0)} em 2011. As taxas de parada são quase iguais nos dois anos, ${pct(L.train.lapse, 1)} e ${pct(L.test.lapse, 1)}, porque os cortes caem na mesma estação. A logística completa chega a AUC ${fmt(full.auc, 2)} e fica calibrada na média, mas a inclinação de ${fmt(full.slope, 2)} mostra que ela é cautelosa demais nos extremos. Mais faturas e mais receita protegem; a recência, a variável mais usada em regras de churn, perde força quando a frequência entra (p = ${fmt(L.coefficients[0].p, 2)}). As árvores com gradiente não superam a logística e saem com inclinação ${fmt(M['árvores com gradiente'].slope, 2)}, sinal de sobreajuste. O melhor escore é o MBG/NBD reajustado em junho de 2011 com todo o histórico de cada conta: AUC ${fmt(refit.auc, 2)}, ${sgn(refit.diff_vs_full[0], 3)} sobre a logística com IC que exclui o zero, e média prevista de ${pct(refit.mean_pred, 1)} contra ${pct(L.test.lapse, 1)} observados. O ganho vem do histórico, não da forma do modelo. Com só os 6 meses que a logística vê, o mesmo MBG/NBD fica em ${fmt(win.auc, 2)}. Com os parâmetros de 2010, quando havia só 6 meses de dados, a saída de clientes não é identificável: o ajuste leva o parâmetro b a ${fmt(P.train[3] / 1e12, 1)} trilhões, ou seja, saída quase nula, e ele prevê ${pct(old.mean_pred, 1)} de paradas. O modelo de parada põe ${pct(risk.lapses, 0)} das paradas nos 20 % do topo, mas só ${pct(risk.revenue, 0)} da receita delas, porque quem para é pequeno. Ordenar por receita em risco cobre ${pct(ev.revenue, 0)} da receita perdida. E lembre da ponte: a contração custou ${fmt(A.contraction / A.churn, 1)} vezes o churn, e nenhum modelo de parada a enxerga.`;

  $('rn-status').textContent = '';
  document.getElementById('rn').dataset.state = 'ready';
}
