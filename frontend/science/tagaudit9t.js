// Phase 9t — #003 audit of the HAI tag dictionary against the recorded telemetry (root "tg").
import { $, table, fmt, pct, getJSON } from './ui.js';

const URL = '/data/tagaudit-9t.json';
const set = (k, v) => { const e = document.querySelector(`#tg [data-k="${k}"]`); if (e) e.innerHTML = v; };
const RULES = { case: 'maiúsculas diferentes', legacy: 'nome antigo dado no dicionário', instance: 'sem o número de instância', proposed: 'abreviação proposta' };
const code = s => `<code>${s}</code>`;
const num = v => Math.abs(v) >= 1000 ? fmt(v, 0) : fmt(v, Math.abs(v) < 1 ? 3 : 2);

export async function initTagaudit() {
  const d = (await getJSON(URL)).p003, R = d.rows, I = d.inventory;
  const wide = d.ranges.filter(r => (r.out_normal || 0) > 0.10 || (r.non_boolean || 0) > 0);
  const sp = d.attack_kinds.find(k => k.kind === 'sp'), co = d.attack_kinds.find(k => k.kind === 'co'), pv = d.attack_kinds.find(k => k.kind === 'pv');

  set('cols', R.columns_21_03);
  set('exact', `${I.rules.exact} de ${R.by_version['21.03']}`);
  set('range', wide.length);
  set('sp', `${sp.n - sp.moved} de ${sp.n}`);
  $('tg-kpi-note').textContent = `O dicionário tem ${R.dictionary_tags} tags: ${R.by_version['20.07']} na versão 20.07, ${R.by_version['21.03']} na 21.03 e ${R.by_version['22.04+']} nas 22.04 e 23.05. As contagens lidas do PDF batem com a linha de total do relatório. O relatório e o README dizem que a 21.03 tem 78 pontos de dados; os arquivos têm ${R.columns_21_03}.`;

  // ---- inventory
  table('tg-ren', ['No dicionário', 'Nos dados', 'Regra', 'Descrição'],
    I.renamed.map(r => [code(r.doc), code(r.column), RULES[r.rule] + (r.rule === 'proposed' ? (r.doc === 'P2_SCO' ? ' — confirmada pelos ataques' : ' — não confirmável') : ''), r.description]));
  table('tg-orph', ['Tag', 'Onde está', 'O que se sabe'], [
    ...I.doc_only.map(r => [code(r.doc), 'Só no dicionário', r.description]),
    ...I.data_only.map(r => [code(r.column), 'Só nos dados', `Valores de ${num(r.normal[0])} a ${num(r.normal[1])} na operação normal` + (r.column === 'P2_SIT02' ? `; correlação ${fmt(I.sit_corr, 3)} com <code>P2_SIT01</code>, provavelmente uma segunda sonda de rotação` : '')]),
  ]);
  const desc = d.descriptions;
  $('tg-inv-note').textContent = `Das ${R.by_version['21.03']} tags que o dicionário atribui à versão 21.03, ${I.rules.exact} aparecem com o mesmo nome. As outras ${R.by_version['21.03'] - I.rules.exact} estão nos dados com outro nome: o dicionário usa os nomes mais recentes, e a 21.03 ainda grava os antigos. A correspondência de P2_SCO com P2_CO_rpm se confirma pelos dados: nos ${d.attack_points.find(p => p.point === 'P2_SCO').attacks} ataques que o relatório diz atingir P2_SCO, P2_CO_rpm é a coluna que mais se afasta do normal (posição mediana ${fmt(d.attack_points.find(p => p.point === 'P2_SCO').median_rank, 0)}). As de P2_AutoSD e P2_ManualSD ficam sem prova, porque as colunas nunca mudam. Sobram uma tag só no dicionário e duas só nos dados. Nas descrições, ${desc.filter(x => x.kind === 'duplicate').length} pares de tags diferentes têm texto idêntico: ${desc.filter(x => x.kind === 'duplicate').map(x => x.tags.join(' e ')).join('; ')}. P2_VTR04 diz ser o limite "do sensor P2_VIBTR03", um provável erro de copiar e colar.`;

  // ---- ranges
  table('tg-rng', ['Tag', 'Unidade documentada', 'Faixa documentada', 'Faixa gravada', 'Fora da faixa', 'Descrição'],
    wide.map(r => [code(r.tag) + (r.column !== r.tag ? ` <small>(${r.column})</small>` : ''), r.unit, `${num(r.doc[0])} a ${num(r.doc[1])}`, `${num(r.normal[0])} a ${num(r.normal[1])}`,
      r.non_boolean ? `${pct(r.non_boolean, 0)} não são 0 nem 1` : pct(r.out_normal, 0), r.description]));
  const cst = d.ranges.filter(r => r.constant_normal);
  const lit = d.ranges.find(r => r.tag === 'P3_LIT01'), pp = d.ranges.find(r => r.tag === 'P1_PP01AD'), vib = d.ranges.find(r => r.tag === 'P2_VIBTR01');
  $('tg-rng-note').textContent = `As divergências caem em três tipos. Unidade errada: P3_LIT01 é documentado como nível em % de 0 a 90, mas grava ${num(lit.normal[0])} a ${num(lit.normal[1])}, contagens brutas do conversor; as tags do circuito de água declaradas como contagem (0 a 27.648) chegam a valores negativos. Tipo errado: as bombas P1_PP01AD e P1_PP01AR, declaradas booleanas, valem ${num(pp.normal[0])} o tempo todo. Faixa estreita demais: a vazão de saída P1_B400B passa do máximo documentado de 2.500 l/h na metade do tempo, e a posição da válvula FCV02 fica levemente negativa. Nos ataques, as quatro vibrações do eixo caem a cerca de ${num(vib.attack[0])} µm por poucos segundos, um valor de falha de sensor, não de vibração. Na operação normal, ${cst.length} das ${R.columns_21_03} colunas nunca mudam. São botões, limites de alarme e set points fixos, que qualquer modelo precisa tirar antes de padronizar.`;

  // ---- relations
  table('tg-valve', ['Válvula', 'Comando varia?', 'Atraso que melhor alinha', 'Diferença média', 'Diferença no percentil 95', 'Correlação'],
    d.valves.map(v => [code(v.command.replace('P1_', '').replace(/D$/, '')), v.command_moves ? 'sim' : 'não', `${v.best_lag_s} s`, fmt(v.gap, 2), fmt(v.p95_gap, 1), v.corr == null ? '—' : fmt(v.corr, 3)]));
  table('tg-flow', ['Par', 'k ajustado', 'k implícito no dicionário (3.190/√2.500)', 'R² raiz quadrada', 'R² linear'],
    d.flows.map(f => [`${code(f.dp)} → ${code(f.flow)}`, fmt(f.k, 2), fmt(f.doc_k, 2), fmt(f.r2_sqrt, 4), fmt(f.r2_linear, 4)]));
  const f2 = d.flows.find(f => f.dp === 'P1_FT02'), v2 = d.valves.find(v => v.command === 'P1_FCV02D');
  $('tg-rel-note').textContent = `O comando da PCV02 nunca muda. Das cinco válvulas restantes, quatro seguem o comando com 3 a 10 segundos de atraso e diferença média de 0,3 a 1 ponto percentual. A FCV02 não: a posição informada difere do comando em ${fmt(v2.gap, 1)} pontos em média e em ${fmt(v2.p95_gap, 0)} pontos no percentil 95, com correlação de ${fmt(v2.corr, 2)}. É um sinal de válvula com problema, comando em manual ou documentação trocada, a investigar antes de usar o par. As vazões "convertidas" seguem a lei da raiz quadrada, como se espera de um medidor por pressão diferencial. Onde a faixa de operação é larga (FT02), a raiz explica ${pct(f2.r2_sqrt, 1)} da variação contra ${pct(f2.r2_linear, 1)} de uma reta. O fator ajustado, 63,2 a 63,6, fica a 1 % do implícito nas faixas do dicionário (63,8).`;

  // ---- attacks
  table('tg-kind', ['Tipo de ponto-alvo', 'Casos', 'Valor gravado mudou', 'Entre as 5 colunas que mais mudaram', 'Posição mediana'],
    d.attack_kinds.map(k => [k.label, k.n, `${k.moved} (${pct(k.moved / k.n, 0)})`, k.top5, fmt(k.median_rank, 0)]));
  table('tg-pts', ['Ponto no relatório', 'Coluna', 'Ataques', 'Mudou em', 'Posição mediana', 'Melhor posição'],
    d.attack_points.map(p => [code(p.point), code(p.column) + (p.point === 'P2_LCV01D' ? ' <small>(corrigido)</small>' : ''), p.attacks, p.moved, fmt(p.median_rank, 0), p.best_rank]));
  const em = Object.values(d.emergency), emS = em.reduce((s, x) => s + x.seconds, 0), emA = em.reduce((s, x) => s + x.in_attack, 0);
  $('tg-att-note').textContent = `Quando o ataque mexe na saída de um controlador, o ponto-alvo muda em ${co.moved} de ${co.n} casos e costuma estar entre as primeiras colunas. Quando o ataque altera um set point, o valor gravado mudou em só ${sp.moved} dos ${sp.n} casos, todos em P1_B2016. Nos demais (P1_B3004, P1_B3005, P2_AutoSD, P2_RTR e os limites de vibração), a coluna registrada fica igual: o set point alterado não aparece na telemetria, só o efeito dele no processo. Para quem monta um detector, a coluna com o nome do alvo não basta. Para quem documenta, falta dizer de onde vem cada valor gravado. O relatório também nomeia P2_LCV01D como alvo de sete ataques ao circuito de água. Esse ponto não existe; a coluna que reage é P3_LCV01D. Por fim, o botão de emergência P2_Emerg, constante na operação normal, vai a 1 em ${emS} segundos dos testes, ${emA} deles durante ataques. É um efeito colateral dos ataques à turbina que o catálogo não menciona.`;

  $('tg-status').textContent = '';
  document.getElementById('tg').dataset.state = 'ready';
}
