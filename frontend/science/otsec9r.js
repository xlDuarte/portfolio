// Phase 9r — #035 attack alarms on an industrial control system (root "ot"). HAI 21.03, 50 labelled attacks.
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER } from './ui.js';

const URL = '/data/otsec-9r.json';
const set = (k, v) => { const e = document.querySelector(`#ot [data-k="${k}"]`); if (e) e.innerHTML = v; };
const COLORS = { limits: AMBER, spe: BLUE, spe30: RED };
const SHORT = { limits: 'Limites', spe: 'Erro PCA', spe30: 'Erro PCA, 30 s' };

export async function initOtsec() {
  const d = (await getJSON(URL)).p035, R = d.rows, Q = d.results, O = d.oracle, S = d.supervised;
  const best = Q.spe30;

  set('found', `${best.found} de ${best.attacks}`);
  set('fa', fmt(best.false_per_day, 1));
  set('delay', `${fmt(best.delay_median, 0)} s`);
  set('rand', fmt(O.random.best_f1_pa, 2));
  $('ot-kpi-note').textContent = `${fmt(R.train_hours, 0)} h de operação normal para ajustar os detectores, ${fmt(R.valid_hours, 0)} h normais para fixar o limiar e ${fmt(R.test_hours, 0)} h de teste com ${R.attacks} ataques (${fmt(R.attack_seconds, 0)} segundos sob ataque, ${pct(R.attack_seconds / (R.test_hours * 3600), 1)} do tempo). O modelo PCA usa ${R.tags_used} variáveis e ${R.pca_components} componentes.`;

  // ---- detectors
  const K = ['limits', 'spe', 'spe30'];
  table('ot-res', ['Detector', 'Ataques detectados [IC 95 %]', 'Alarmes falsos por dia', 'Tempo em alarme falso', 'Mediana até o alarme', 'Precisão por segundo', 'F1 por segundo'],
    K.map(k => [d.labels[k], `${Q[k].found}/${Q[k].attacks} <small>[${pct(Q[k].found_ci[0], 0)}; ${pct(Q[k].found_ci[1], 0)}]</small>`, fmt(Q[k].false_per_day, 1),
      pct(Q[k].alarm_time_normal, 2), `${fmt(Q[k].delay_median, 0)} s`, pct(Q[k].precision, 0), fmt(Q[k].f1, 2)]));
  chart($('ot-curve'), K.map(k => ({ x: d.curves[k].map(p => p.false_per_day), y: d.curves[k].map(p => p.found), color: COLORS[k], label: SHORT[k] }))
    .concat(K.map(k => ({ x: d.curves[k].map(p => p.false_per_day), y: d.curves[k].map(p => p.found), color: COLORS[k], dots: true, r: 3, opacity: 0.9 }))),
  { xLabel: 'alarmes falsos por dia nos dias de teste', yLabel: 'ataques detectados (de 50)', xDomain: [0, 21], yDomain: [25, 50], xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: 1, label: 'orçamento de ajuste: 1/dia' }] });
  const files = best.by_file.map(f => `${f.file.replace('test', 'teste ')} ${fmt(f.false_per_day, 1)}`).join(', ');
  $('ot-det-note').textContent = `Com o mesmo orçamento, o erro PCA médio de 30 s detectou ${best.found} dos 50 ataques, contra ${Q.limits.found} dos limites alto e baixo e ${Q.spe.found} do erro PCA sem média. Os limites ficam presos: em dias de operação diferente, alguma variável fica fora da faixa do treino por horas (${pct(Q.limits.alarm_time_normal, 1)} do tempo normal em alarme), e um alarme preso não avisa do próximo ataque. O ajuste prometia 1 alarme falso por dia; nos dias de teste vieram ${fmt(best.false_per_day, 1)} (${files}). O limiar foi calibrado entre 31 de julho e 3 de agosto, e quase todos os testes são de dias anteriores. Apertar o orçamento não resolve, porque há um piso de cerca de ${fmt(d.curves.spe30[0].false_per_day, 1)} alarmes falsos por dia que vem da diferença entre os dias, não do limiar. O gráfico mostra que chegar a 42 ataques custa pouco, mas os últimos 7 ou 8 não aparecem nem com 20 alarmes falsos por dia.`;

  // ---- metric critique
  table('ot-pa', ['Escore', 'Melhor F1 por segundo', 'Melhor F1 ajustado por ponto'],
    ['limits', 'spe', 'spe30', 'random'].map(k => [d.labels[k], fmt(O[k].best_f1, 2), fmt(O[k].best_f1_pa, 2)]));
  $('ot-pa-note').textContent = `Muitos trabalhos publicam o F1 ajustado com o limiar escolhido no próprio teste. Por esse critério, um escore aleatório, sem olhar dado nenhum, chega a ${fmt(O.random.best_f1_pa, 2)}, perto dos ${fmt(O.spe30.best_f1_pa, 2)} do melhor detector, enquanto seu F1 por segundo é ${fmt(O.random.best_f1, 2)}. Isso acontece porque os ataques duram minutos e um único segundo sorteado dentro de cada um basta para "acertar" o ataque todo. Por isso esta página compara detectores por ataques detectados com um orçamento fixo de alarmes falsos, com o limiar escolhido fora do teste.`;

  // ---- families and supervised
  table('ot-fam', ['Tipo de ataque', 'Ataques', 'Detectados', 'Taxa [IC 95 %]'],
    d.families.spe30.map(r => [r.family, r.n, r.found, `${pct(r.rate, 0)} <small>[${pct(r.ci[0], 0)}; ${pct(r.ci[1], 0)}]</small>`]));
  const row = (lbl, r) => [lbl, `${r.found}/${r.attacks}`, fmt(r.false_per_day, 1), `${fmt(r.delay_median, 0)} s`, fmt(r.f1, 2)];
  table('ot-sup', ['Detector e arquivos', 'Ataques detectados', 'Alarmes falsos por dia', 'Mediana até o alarme', 'F1 por segundo'], [
    row('Supervisionado, nos ataques em que treinou', S.in_sample), row('Supervisionado, ataques combinados novos', S.held_out),
    row('Erro PCA 30 s, ataques simples', S.spe30_in_sample), row('Erro PCA 30 s, ataques combinados', S.spe30_held_out)]);
  const F = Object.fromEntries(d.families.spe30.map(r => [r.family, r]));
  const hid = F['Também falsifica a medição na IHM'], vis = F['Só altera set point ou saída (visível na IHM)'], water = F['Atinge a água (P3)'];
  const missed = d.attacks.filter(a => !a.spe30).map(a => a.id).join(', ');
  $('ot-who-note').textContent = `Os ataques que escondem a mudança da tela do operador foram detectados até um pouco mais (${hid.found} de ${hid.n}) que os visíveis (${vis.found} de ${vis.n}). A falsificação mantém o valor exibido normal, mas quebra a coerência física entre as variáveis, e é isso que o erro PCA mede. É uma leitura dos dados, coerente com o método, não uma prova. Os ataques ao circuito de água foram os mais difíceis (${water.found} de ${water.n}). Os que escaparam foram ${missed}. O classificador supervisionado acerta ${S.in_sample.found} de ${S.in_sample.attacks} nos ataques em que treinou, um número sem valor. Nos ataques combinados que nunca viu, detectou ${S.held_out.found} de ${S.held_out.attacks}, com ${fmt(S.held_out.false_per_day, 1)} alarmes falsos por dia, contra ${S.spe30_held_out.found} de ${S.spe30_held_out.attacks} e ${fmt(S.spe30_held_out.false_per_day, 1)} do detector sem rótulos. Rótulos de ataques passados não compraram vantagem contra ataques novos.`;

  $('ot-status').textContent = '';
  document.getElementById('ot').dataset.state = 'ready';
}
