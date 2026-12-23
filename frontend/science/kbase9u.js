// Phase 9u — #005 an engineering knowledge base as a support desk (root "kb"). Engineering Stack Exchange, June 2021.
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, GREY, AMBER } from './ui.js';

const URL = '/data/kbase-9u.json';
const set = (k, v) => { const e = document.querySelector(`#kb [data-k="${k}"]`); if (e) e.innerHTML = v; };
const hours = h => h < 1 ? `${fmt(h * 60, 0)} min` : h < 48 ? `${fmt(h, 1)} h` : `${fmt(h / 24, 0)} dias`;

export async function initKbase() {
  const d = (await getJSON(URL)).p005, R = d.rows, V = d.views, M = d.model, F = d.funnel;
  const crew = Object.fromEntries(d.answerers.map(r => [r.year, r]));

  set('d7', pct(d.answered_by['7 dias'], 0));
  set('med', hours(d.median_hours_answered));
  set('top10', pct(V.total.top10, 0));
  set('crew', pct(crew[2020].top10_share, 0));
  $('kb-kpi-note').textContent = `${fmt(R.questions, 0)} perguntas e ${fmt(R.answers, 0)} respostas de ${R.first.slice(0, 4)} a maio de 2021, em ${R.tags} tags, lidas ${fmt(R.views, 0)} vezes. ${fmt(R.never_answered, 0)} perguntas (${pct(R.never_answered / R.questions, 0)}) nunca tiveram resposta.`;

  // ---- funnel
  const C = d.curves, keys = ['2015–2016', '2017–2018', '2019–2020'], cols = [GREY, BLUE, RED];
  chart($('kb-curve'), keys.map((k, i) => ({ x: C.hours.map(h => Math.log10(h)), y: C[k], color: cols[i], label: k, width: 2 })),
    { xLabel: 'tempo desde a publicação', yLabel: 'com resposta', yDomain: [0, 1], yFmt: v => pct(v, 0),
      xFmt: v => hours(10 ** v), vlines: [{ x: Math.log10(24), label: '1 dia' }, { x: Math.log10(24 * 7), label: '7 dias' }] });
  table('kb-fun', ['Ano', 'Perguntas', 'Respondidas em 7 dias', 'Em 30 dias', 'Resposta aceita', 'Fechadas', 'Respostas no ano por pergunta do ano', 'Quem respondeu', 'Respostas dos 10 mais ativos'],
    F.map(r => [r.year + (r.year === 2021 ? ' *' : ''), fmt(r.questions, 0), pct(r.answered_7d, 0), pct(r.answered_30d, 0), pct(r.accepted, 0), pct(r.closed, 0),
      fmt(crew[r.year].answers / r.questions, 2), fmt(crew[r.year].answerers, 0), pct(crew[r.year].top10_share, 0)]));
  const a = F.find(r => r.year === 2015), b = F.find(r => r.year === 2020);
  $('kb-fun-note').textContent = `Quando há resposta, ela vem rápido: metade chega em ${hours(d.median_hours_answered)}, e ${pct(d.answered_by['24 h'], 0)} das perguntas são respondidas no primeiro dia. Quem não recebe resposta na primeira semana raramente recebe depois: de 7 dias a 1 ano, a fração respondida sobe só de ${pct(d.answered_by['7 dias'], 0)} para ${pct(d.answered_by['1 ano'], 0)}. Só ${pct((d.answered_by['1 ano'] - d.answered_by['7 dias']) / (1 - d.answered_by['7 dias']), 0)} das perguntas ainda abertas depois de uma semana são respondidas no ano. Para uma central de chamados interna, isso significa escalar no terceiro dia, não esperar. O funil piorou ano a ano. A resposta em 7 dias caiu de ${pct(a.answered_7d, 0)} em 2015 para ${pct(b.answered_7d, 0)} em 2020, e a resposta aceita, de ${pct(a.accepted, 0)} para ${pct(b.accepted, 0)}. O número de pessoas respondendo ficou praticamente estável (${crew[2015].answerers} em 2015, ${crew[2020].answerers} em 2020), mas a dependência dos 10 mais ativos subiu de ${pct(crew[2015].top10_share, 0)} para ${pct(crew[2020].top10_share, 0)} das respostas. A base passou a depender de poucos especialistas, o risco clássico de uma base interna. (*) 2021 tem só semanas de acompanhamento.`;

  // ---- demand
  const L = V.lorenz, xs = L.map((_, i) => i / (L.length - 1));
  chart($('kb-lorenz'), [{ x: xs, y: L, color: BLUE, label: 'Leituras acumuladas', width: 2.4 }, { x: [0, 1], y: [0, 1], color: GREY, label: 'Demanda igual', dash: '4 3' }],
    { xLabel: 'fração das perguntas (mais lidas primeiro)', yLabel: 'fração das leituras', xFmt: v => pct(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 1] });
  const T = d.tags;
  table('kb-tags', ['Tag', 'Perguntas', 'Respondidas em 7 dias', 'Resposta aceita', 'Leituras por ano (mediana)', 'Parte de todas as leituras'],
    T.map(r => [`<code>${r.tag}</code>`, fmt(r.questions, 0), pct(r.answered_7d, 0), pct(r.accepted, 0), fmt(r.views_per_year_median, 0), pct(r.views_share, 1)]));
  const worst = [...T].sort((x, y) => x.answered_7d - y.answered_7d).slice(0, 3);
  $('kb-dem-note').textContent = `A demanda por autoatendimento é muito concentrada. As 10 % de perguntas mais lidas recebem ${pct(V.total.top10, 0)} das leituras, e o 1 % mais lido, ${pct(V.total.top1, 0)} (Gini de ${fmt(V.total.gini, 2)}). Mesmo descontando o tempo de vida de cada pergunta, as 10 % do topo ficam com ${pct(V.per_year.top10, 0)}. Na prática, cuidar das poucas centenas de páginas mais lidas é cuidar da maior parte do autoatendimento. Das leituras, ${pct(V.share_on_answered, 0)} caem em perguntas com resposta, mas só ${pct(V.share_on_accepted, 0)} em perguntas com resposta aceita: quase metade da demanda lê conteúdo que ninguém validou. As maiores lacunas estão em ${worst.map(r => `${r.tag} (${pct(r.answered_7d, 0)} em 7 dias)`).join(', ')}. Uma hipótese é que nesses temas há menos especialistas ativos na comunidade; os dados mostram a lacuna, não a causa.`;

  // ---- model
  const ors = M.odds_ratios.filter(o => !o.feature.startsWith('tag_') || o.lo > 1 || o.hi < 1);
  table('kb-or', ['Fator', 'Razão de chances [IC 95 %]'],
    ors.map(o => [o.label.startsWith('Tag ') ? `Tag <code>${o.label.slice(4)}</code>` : o.label, `${fmt(o.or, 2)} <small>[${fmt(o.lo, 2)}; ${fmt(o.hi, 2)}]</small>`]));
  table('kb-test', ['Medida', 'Valor'], [
    ['AUC da regressão logística', `${fmt(M.auc_logit, 3)} <small>[${fmt(M.auc_logit_ci[0], 3)}; ${fmt(M.auc_logit_ci[1], 3)}]</small>`],
    ['Árvores com gradiente − logística (AUC)', `${fmt(M.hgb_minus_logit, 3)} <small>[${fmt(M.hgb_minus_logit_ci[0], 3)}; ${fmt(M.hgb_minus_logit_ci[1], 3)}]</small>`],
    ['Brier: modelo / só a taxa de 2015–2018', `${fmt(M.brier_logit, 3)} / ${fmt(M.brier_base, 3)}`],
    ['Calibração: intercepto / inclinação', `${fmt(M.calibration.intercept, 2)} / ${fmt(M.calibration.slope, 2)}`],
    ['Sem resposta em 7 dias: todas / 10 % de maior risco', `${pct(M.unanswered_rate, 0)} / ${pct(M.top10_unanswered_rate, 0)}`],
  ]);
  const O = Object.fromEntries(M.odds_ratios.map(o => [o.feature, o]));
  $('kb-mod-note').textContent = `Algumas características pesam. Um texto dez vezes mais longo reduz as chances de resposta em 7 dias para ${fmt(O.log_body.or, 2)} vez, e um título em forma de pergunta as multiplica por ${fmt(O.title_question.or, 2)}. A primeira pergunta de um autor tem ${fmt(O.first_question.or, 2)} vez as chances. Ainda assim, o modelo quase não separa as perguntas. Treinado em 2015–2018, ele tem AUC de ${fmt(M.auc_logit, 2)} em 2019–2020, as árvores são piores, e o Brier mal melhora em relação a usar só a taxa média. Os 10 % de maior risco ficam sem resposta em ${pct(M.top10_unanswered_rate, 0)} dos casos, contra ${pct(M.unanswered_rate, 0)} no geral. A calibração também desliza (intercepto ${fmt(M.calibration.intercept, 2)}), porque a taxa de resposta caiu entre os períodos. A forma da pergunta explica pouco. Sobra a hipótese, que os dados não testam diretamente, de que pesa mais haver um especialista disponível naquela semana. Se for isso, a alavanca está na capacidade de quem responde e numa regra de escalar no terceiro dia, não num classificador de triagem.`;

  $('kb-status').textContent = '';
  document.getElementById('kb').dataset.state = 'ready';
}
