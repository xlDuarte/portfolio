// Phase 9v — #006 purchase-to-pay process of a real manufacturer (root "po"). BPI Challenge 2019 event log.
import { $, table, chart, forest, fmt, pct, getJSON, BLUE, RED, GREEN, GREY } from './ui.js';

const URL = '/data/p2p-9v.json';
const set = (k, v) => { const e = document.querySelector(`#po [data-k="${k}"]`); if (e) e.innerHTML = v; };
const days = v => v === null ? 'menos da metade' : v < 1 ? 'no mesmo dia' : `${fmt(v, 0)} dias`;
const PT = { Packaging: 'Embalagens', Sales: 'Vendas', 'Trading & End Products': 'Revenda e produto acabado', Additives: 'Aditivos',
  'CAPEX & SOCS': 'Investimentos (CAPEX)', Logistics: 'Logística', 'Latex & Monomers': 'Látex e monômeros', 'Pigments & Colorants': 'Pigmentos e corantes',
  Others: 'Outros', Solvents: 'Solventes', 'Specialty Resins': 'Resinas especiais', Marketing: 'Marketing', 'Titanium Dioxides': 'Dióxido de titânio',
  'Enterprise Services': 'Serviços corporativos' };

export async function initP2P() {
  const d = (await getJSON(URL)).p006, R = d.rows, T = d.times, B = d.breaches, W = d.rework, H = d.holds, M = d.late;
  const area = Object.fromEntries(d.areas.map(a => [a.area, a]));

  set('rec', days(T.received.median));
  set('paid', days(T.paid.median));
  set('clean', pct(W.none, 0));
  set('top', pct(M.models.logit.top10_share, 0));
  $('po-kpi-note').textContent = `${fmt(R.items, 0)} itens de ${fmt(R.documents, 0)} pedidos a ${fmt(R.vendors, 0)} fornecedores, tirados de um log com ${fmt(R.log_events, 0)} eventos. Os 10 maiores fornecedores somam ${pct(R.top10_vendor_value, 0)} do valor. No papel existe um processo; no log completo aparecem ${fmt(R.variants, 0)} sequências diferentes de atividades, e ${fmt(R.variants_once, 0)} delas aconteceram uma única vez. As 5 mais comuns cobrem ${pct(R.top5_share, 0)} dos itens.`;

  // ---- times
  const C = d.curves;
  chart($('po-curve'), [['received', 'Recebido', BLUE], ['invoiced', 'Faturado', GREY], ['paid', 'Pago', RED]]
    .map(([k, label, color]) => ({ x: C.days, y: C[k], label, color, width: 2.2 })),
  { xLabel: 'dias desde o pedido', yLabel: 'fração dos itens', yDomain: [0, 1], yFmt: v => pct(v, 0), xFmt: v => fmt(v, 0),
    vlines: [{ x: 30, label: '30 dias' }] });
  table('po-areas', ['Área de gasto', 'Itens', 'Fornecedores', 'Recebimento (mediana)', '9 em cada 10 recebidos em', 'Pagamento (mediana)', 'Sem retrabalho', 'Fatura antes do pedido', 'Mesma pessoa pediu e recebeu'],
    d.areas.map(a => [PT[a.area] || a.area, fmt(a.items, 0), fmt(a.vendors, 0), days(a.received), days(a.received_q90), days(a.paid), pct(a.no_rework, 0), pct(a.invoice_before_order, 1), pct(a.same_person, 1)]));
  $('po-time-note').textContent = `Metade dos itens chega em ${days(T.received.median)}, mas a cauda é longa: 1 em cada 10 leva mais de ${days(T.received.q90)}. O pagamento sai em ${days(T.paid.median)} na mediana, e a maior parte dessa espera vem depois da entrega. O número geral esconde processos muito diferentes: a área de vendas recebe em ${days(area.Sales.received)}, e dióxido de titânio, matéria-prima com poucos fornecedores (${area['Titanium Dioxides'].vendors}), em ${days(area['Titanium Dioxides'].received)}. Em logística o recebimento é lançado no mesmo dia do pedido, sinal de que o pedido registra um serviço que já estava em andamento, e menos da metade dos itens tinha pagamento no log.`;

  // ---- breaches
  const eur = v => `${fmt(v / 1e6, 1)} mi`;
  table('po-breach', ['Exceção', 'Itens', 'Parte dos itens', 'Valor dos itens (unidades anonimizadas)'], [
    ['Fatura do fornecedor com data anterior ao pedido', B.invoice_before_order],
    ['Mesma pessoa criou o pedido e lançou o recebimento', B.same_person],
    ['Pago sem nenhum recebimento lançado', B.paid_without_receipt],
    ['Pago antes do primeiro recebimento', B.paid_before_receipt],
  ].map(([k, b]) => [k, fmt(b.items, 0), pct(b.share, 2), eur(b.value)]));
  $('po-rule-note').textContent = `A trava principal funciona: só ${fmt(B.paid_without_receipt.items + B.paid_before_receipt.items, 0)} itens (${pct(B.paid_without_receipt.share + B.paid_before_receipt.share, 2)}) foram pagos sem recebimento ou antes dele. As exceções que merecem auditoria são outras. Em ${fmt(B.invoice_before_order.items, 0)} itens a fatura do fornecedor é anterior ao pedido, sinal de compra feita por fora e regularizada depois. E em ${fmt(B.same_person.items, 0)} a mesma pessoa pediu e confirmou o recebimento, o que quebra a separação de funções. Isso se concentra em serviços corporativos (${pct(area['Enterprise Services'].same_person, 0)} dos itens), investimentos (${pct(area['CAPEX & SOCS'].same_person, 0)}) e logística (${pct(area.Logistics.same_person, 0)}), onde muitas vezes não há almoxarifado para conferir. São sinais para verificar, não prova de irregularidade. Fora isso, ${pct(1 - W.none, 0)} dos itens tiveram algum retrabalho: quantidade alterada (${pct(W.qty_change, 1)}), preço alterado (${pct(W.price_change, 1)}), fatura cancelada (${pct(W.invoice_cancel, 1)}) ou recebimento cancelado (${pct(W.receipt_cancel, 1)}).`;

  // ---- holds
  forest($('po-hold'), H.effects.map(e => ({ label: e.label, mean: e.days, lo: e.lo, hi: e.hi, color: e.lo > 0 || e.hi < 0 ? RED : GREY,
    note: `${fmt(Math.abs(e.days) < 0.05 ? 0 : e.days, 1)} [${fmt(e.lo, 1)}; ${fmt(e.hi, 1)}]` })), { left: 250, rowH: 24, d: 0, xLabel: 'dias a mais até o pagamento' });
  const I = Object.fromEntries(d.components.map(c => [c.level, c]));
  table('po-icc', ['Agrupamento', 'Grupos', 'Parte da variância'], d.components.map(c => [c.level, fmt(c.groups, 0), pct(c.icc, 0)]));
  const early = H.effects[2];
  $('po-hold-note').textContent = `Entre a fatura e o pagamento passam ${fmt(H.median_days, 0)} dias na mediana. Quando a fatura chega antes do material, o pagamento demora mais. Na comparação simples a diferença é de ${fmt(early.raw, 0)} dias, mas entre itens do mesmo fornecedor e do mesmo mês ela cai para ${fmt(early.days, 1)} dias [${fmt(early.lo, 1)}; ${fmt(early.hi, 1)}]: boa parte vinha de fornecedores com prazos maiores. Mudanças de preço ou de quantidade feitas antes da fatura não mostram efeito distinguível de zero. No prazo de entrega, saber o fornecedor explica ${pct(I.Fornecedor.icc, 0)} da variância, e saber a área de gasto, ${pct(I['Área de gasto'].icc, 0)}. Itens do mesmo pedido chegam quase juntos (${pct(I.Pedido.icc, 0)}). As partes se sobrepõem e não devem ser somadas.`;

  // ---- late model
  const m = M.models, ci = v => `<small>[${fmt(v[0], 3)}; ${fmt(v[1], 3)}]</small>`;
  table('po-late', ['Modelo', 'AUC [IC 95 %]', 'Atrasos nos 10 % de maior risco', 'Taxa de atraso nesse grupo', 'Brier', 'Inclinação da calibração'],
    [['Só o histórico do fornecedor', m.history], ['Regressão logística', m.logit], ['Árvores com gradiente', m.trees]]
      .map(([k, x]) => [k, `${fmt(x.auc, 3)} ${ci(x.auc_ci)}`, pct(x.top10_share, 0), pct(x.top10_rate, 0), fmt(x.brier, 3), fmt(x.slope, 2)]));
  const g = M.logit_minus_history, t = M.trees_minus_logit;
  $('po-late-note').textContent = `Dá, e quase tudo vem de uma informação só: a taxa de atraso anterior do fornecedor. Sozinha, ela chega a AUC de ${fmt(m.history.auc, 2)}. Somar valor, área, tamanho do pedido e dia da semana muda a AUC em ${fmt(g.diff, 3)} [${fmt(g.ci[0], 3)}; ${fmt(g.ci[1], 3)}], e trocar a regressão por árvores, em ${fmt(t.diff, 3)} [${fmt(t.ci[0], 3)}; ${fmt(t.ci[1], 3)}]: nenhum dos dois ganhos se distingue de zero. No teste, ${pct(M.test.rate, 0)} dos ${fmt(M.test.n, 0)} itens passaram de 30 dias; entre os 10 % de maior risco, ${pct(m.logit.top10_rate, 0)}. O ponto cego são os fornecedores novos: nos ${fmt(M.test.new_vendor_items, 0)} itens sem histórico, a AUC da regressão é ${fmt(M.auc_new_vendors, 2)}, igual a sortear. Para uma área de compras, a lição é simples: antes de um modelo sofisticado, mantenha uma tabela de atraso por fornecedor em dia e acompanhe os novos à mão.`;

  $('po-status').textContent = '';
  document.getElementById('po').dataset.state = 'ready';
}
