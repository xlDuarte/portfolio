// Phase 9d — #011 EV diffusion (root "ev"), #038 digit tests and bunching (root "bf"), #085 monetary-unit sampling
// (root "mu"). Real IEA EV sales shares (CC BY 4.0) and Online Retail II invoices (UCI, CC BY 4.0).
import { $, table, chart, fmt, pct, getJSON, BLUE, RED, AMBER, GREY, GREEN } from './ui.js';

const URL = '/data/business-9d.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const ci = (c, d = 1) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const NAMES = { World: 'Mundo', China: 'China', Europe: 'Europa', USA: 'EUA', Brazil: 'Brasil' };

// ---------------------------------------------------------------- #011
export async function initDiffusion() {
  const d = (await data()).p011, M = d.mae, ref = 'logística (teto 100 %)', free = 'logística (teto livre)', drift = 'deriva no logit';
  const N = d.norway, P = d.projections;
  set('ev', 'mae3', `${fmt(M[ref]['3'], 1)} / ${fmt(M[free]['3'], 1)} <small>p.p.</small>`);
  set('ev', 'mae1', `${fmt(M[drift]['1'], 1)} / ${fmt(M[ref]['1'], 1)} <small>p.p.</small>`);
  set('ev', 'nor', `${pct(N['2016'].ceiling, 0)} / ${pct(N['2023'].ceiling, 0)}`);
  const br = P.Brazil;
  set('ev', 'br', pct(br.s[br.s.length - 1], 1));
  $('ev-kpi-note').textContent = `${d.n_regions} mercados com participação de pelo menos 10 % em algum ano; ${d.n_forecasts} previsões por modelo e horizonte (origens de ${d.origins[0]} a ${d.origins[1]}).`;
  const ys = Object.keys(N), xs = ys.map(Number);
  chart($('ev-nor'), [
    { x: xs, y: ys.map(y => N[y].ceiling), color: BLUE, width: 2, label: 'teto estimado', band: { lo: ys.map(y => N[y].lo), hi: ys.map(y => N[y].hi) } },
    { x: xs, y: ys.map(y => N[y].last), color: '#1f2933', width: 1.4, dash: '4 3', label: 'participação observada no ano' }],
  { height: 280, xLabel: 'dados até', yLabel: 'participação', xFmt: v => String(Math.round(v)), yFmt: v => pct(v, 0), yDomain: [0, 1] });
  const C = Object.values(d.ceiling), ratio = C.map(c => c.ceiling / c.last).sort((a, b) => a - b), med = ratio[Math.floor(ratio.length / 2)];
  $('ev-nor-note').textContent = `Até 2019, com dados apenas da fase de aceleração, o teto estimado é praticamente o último valor observado: o modelo não tem como saber onde a curva vai dobrar. O intervalo de 80 % só alcança o valor final (93 %) a partir de 2020, quando a Noruega já passava de 75 %. O mesmo acontece nos outros mercados: o teto livre ajustado aos dados até 2023 fica, na mediana, apenas ${fmt(med, 2)} vez a última participação observada, longe dos mais de 90 % que a Noruega mostra serem possíveis. É por isso que a logística com teto livre e o Bass erram mais a 3 anos que a logística que simplesmente supõe saturação em 100 %.`;
  const rs = Object.keys(P), cols = [BLUE, RED, AMBER, GREY, GREEN];
  const series = [];
  rs.forEach((r, i) => {
    const p = P[r];
    series.push({ x: p.t, y: p.s, color: cols[i], width: 2, label: NAMES[r] ?? r });
    series.push({ x: [p.t[p.t.length - 1], ...p.years], y: [p.s[p.s.length - 1], ...p.mid], color: cols[i], width: 1.3, dash: '5 4',
      band: r === 'Brazil' || r === 'World' ? { lo: [p.s[p.s.length - 1], ...p.lo], hi: [p.s[p.s.length - 1], ...p.hi] } : undefined });
  });
  chart($('ev-proj'), series, { height: 300, xLabel: '', yLabel: 'participação nas vendas', xFmt: v => String(Math.round(v)), yFmt: v => pct(v, 0), yDomain: [0, 1] });
  table('ev-proj-t', ['Mercado', 'Participação em 2023', 'Curva ajustada em 2023', '2030 (logística, teto 100 %)', 'Faixa de 80 %', 'Ano dos 50 %', 'Teto estimado se livre'],
    rs.map(r => { const p = P[r]; return [NAMES[r] ?? r, pct(p.s[p.s.length - 1], 1), pct(p.fitted_last, 1), pct(p.mid[p.mid.length - 1], 0), `${pct(p.lo[p.lo.length - 1], 0)} a ${pct(p.hi[p.hi.length - 1], 0)}`, fmt(p.t_half, 0), pct(p.free_ceiling, 0)]; }));
  const D = d.diff_vs_logistic_h3, ms = Object.keys(M);
  table('ev-table', ['Modelo', 'Erro a 1 ano', 'Erro a 2 anos', 'Erro a 3 anos', 'Diferença para a logística a 3 anos (IC 95 %)'],
    ms.map(m => [m === ref ? `<strong>${m}</strong>` : m, fmt(M[m]['1'], 1), fmt(M[m]['2'], 1), fmt(M[m]['3'], 1), m === ref ? '—' : `${fmt(D[m].diff, 1)} ${ci(D[m].ci)}`]));
  $('ev-note').textContent = `A 1 ano, ninguém bate a deriva no logit (${fmt(M[drift]['1'], 1)} p.p.): o melhor palpite para o ano seguinte é o ritmo dos últimos anos. A 3 anos, a logística com teto de 100 % tem o menor erro (${fmt(M[ref]['3'], 1)} p.p.). Ela é melhor que repetir o último valor (IC ${ci(D['último valor'].ci)}), mas não se separa da deriva nem dos modelos de teto livre, porque os intervalos por mercado incluem o zero. Com 24 mercados, a evidência de que a curva em S prevê melhor que a tendência recente é fraca. A curva também ignora freadas recentes: a Europa ficou em torno de 20 % de 2021 a 2023, mas a logística ajustada passa por ${pct(P.Europe.fitted_last, 0)} em 2023 e por isso salta na projeção. Para o Brasil, com ${pct(br.s[br.s.length - 1], 1)} em 2023, a logística projeta ${pct(br.mid[br.mid.length - 1], 0)} em 2030, mas a faixa de 80 % vai de ${pct(br.lo[br.lo.length - 1], 0)} a ${pct(br.hi[br.hi.length - 1], 0)}. É um número para cenário, não para orçamento.`;
  done('ev');
}

// ---------------------------------------------------------------- #038
export async function initBenford() {
  const d = (await data()).p038, F = d.first, B = d.bunching, I = d.injection;
  set('bf', 'mad', `${fmt(F.mad, 4)} <small>(${F.verdict})</small>`);
  set('bf', 'three', `${pct(d.first_obs[2], 1)} / ${pct(d.first_exp[2], 1)}`);
  set('bf', 'bunch', `${fmt(B.uk.excess, 0)} / ${fmt(B.non_uk.excess, 0)}`);
  const ks = Object.keys(I.power), k100 = ks.find(k => I.power[k].bunching >= 1);
  set('bf', 'power', `${k100} <small>(${pct(I.power[k100].share, 2)} do livro)</small>`);
  $('bf-kpi-note').textContent = `${fmt(d.invoices, 0)} faturas; ${fmt(F.n, 0)} de £ 10 ou mais entram nos testes de dígitos. ${pct(B.uk_share, 0)} das faturas são de clientes do Reino Unido.`;
  const dg = [1, 2, 3, 4, 5, 6, 7, 8, 9];
  chart($('bf-digit'), [{ x: dg, y: d.first_exp, color: GREY, width: 1.6, dash: '4 3', label: 'Benford' },
    { x: dg, y: d.first_obs, color: BLUE, width: 2, label: 'faturas' }],
  { height: 260, xLabel: 'primeiro dígito', yLabel: 'proporção', xFmt: v => fmt(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 0.35] });
  const U = B.uk, mids = U.edges.slice(0, -1).map((e, i) => (e + U.edges[i + 1]) / 2);
  chart($('bf-bunch'), [{ x: mids, y: U.counts, color: '#1f2933', width: 1.6, dots: true, label: 'faturas (Reino Unido)' },
    { x: mids, y: U.cf, color: AMBER, width: 1.6, dash: '5 4', label: 'contrafactual sem o degrau' }],
  { height: 280, xLabel: 'valor da fatura (£)', yLabel: 'faturas por faixa de £ 10', xFmt: v => fmt(v, 0), yFmt: v => fmt(v, 0),
    vlines: [{ x: 300, color: RED, dash: '3 3', label: '£ 300' }] });
  $('bf-bunch-note').textContent = `A contagem salta logo acima de £ 300: entre £ 290 e £ 340 há ${fmt(U.excess, 0)} faturas de clientes do Reino Unido a mais do que a curva suave prevê (${fmt(100 * U.ratio, 0)} % acima). Nos clientes de outros países, não há excesso nenhum (${fmt(B.non_uk.excess, 0)}). Em nenhum outro valor redondo de £ 150 a £ 1.500 o excesso passa de ${fmt(100 * B.placebo_max, 0)} %. O padrão é o de clientes completando o pedido para alcançar um benefício só para o Reino Unido, como frete grátis. Sem a janela de £ 290 a £ 340, o MAD do primeiro dígito cai de ${fmt(F.mad, 4)} para ${fmt(d.first_without_window.mad, 4)} (${d.first_without_window.verdict}).`;
  table('bf-table', ['Teste', 'Resultado', 'Leitura'],
    [['Primeiro dígito', `MAD ${fmt(F.mad, 4)}; χ² ${fmt(F.chi2, 0)} (${F.df} g.l.)`, F.verdict],
      ['Primeiros dois dígitos', `MAD ${fmt(d.two.mad, 4)}; χ² ${fmt(d.two.chi2, 0)} (89 g.l.)`, d.two.verdict],
      ['Pares com maior excesso', d.two_top.slice(0, 3).map(t => `${t.digits}: ${pct(t.obs, 1)} contra ${pct(t.exp, 1)} (z = ${fmt(t.z, 0)})`).join('; '), 'todos começam com 3'],
      ['Dois últimos dígitos', `${pct(d.last_two.share_00, 2)} terminam em 00 (esperado 1 %); χ² ${fmt(d.last_two.chi2, 0)}`, 'preços redondos'],
      ['Primeiro dígito sem £ 290–340', `MAD ${fmt(d.first_without_window.mad, 4)}`, d.first_without_window.verdict]]);
  table('bf-power', ['Faturas falsas', 'Parte do livro', 'Teste de excesso abaixo do limite', 'Benford: dígitos 95 a 99 (z > 3)'],
    ks.map(k => [k, pct(I.power[k].share, 2), pct(I.power[k].bunching, 0), pct(I.power[k].benford_95_99, 0)]));
  $('bf-note').textContent = `O livro não segue Benford, mas a causa é comercial, não fraude: um degrau de preço explica a maior parte do desvio. É a regra prática da auditoria: Benford diz onde olhar, não o que aconteceu. Para fraude, o teste de excesso de massa logo abaixo de um limite de aprovação é muito mais sensível que Benford. Ele detecta 100 faturas falsas (0,27 % do livro) em todas as repetições. O teste de Benford nos pares 95 a 99 precisa de 400 (1,1 %), porque esses pares já ficam abaixo do esperado no livro real (${pct(I.base_95_99, 2)} contra ${pct(I.exp_95_99, 2)}).`;
  done('bf');
}

// ---------------------------------------------------------------- #085
export async function initMUS() {
  const d = (await data()).p085, keys = Object.keys(d.designs), A = d.designs[keys[0]], E = d.designs[keys[1]];
  set('mu', 'n', `${A.n} faturas`);
  set('mu', 'beta', `${pct(1 - A.results.concentrado['0.03'].mus_reject, 1)} / ${pct(1 - A.results.concentrado['0.03'].srs_reject, 0)}`);
  set('mu', 'alpha', `${pct(A.results.espalhado['0.005'].mus_reject, 0)} / ${pct(E.results.espalhado['0.005'].mus_reject, 0)}`);
  set('mu', 'top', pct(d.top1pct_share, 0));
  $('mu-kpi-note').textContent = `${fmt(d.items, 0)} faturas, £ ${fmt(d.book / 1e6, 1)} mi. Intervalo de seleção de £ ${fmt(A.interval, 0)} com ${A.n} itens, ou £ ${fmt(E.interval, 0)} com ${E.n} quando o desenho prevê 0,5 % de erro.`;
  const lv = Object.keys(A.results.concentrado), x = lv.map(Number);
  chart($('mu-chart'), [
    { x, y: lv.map(l => A.results.concentrado[l].mus_reject), color: BLUE, width: 2, label: 'MUS, erro concentrado' },
    { x, y: lv.map(l => A.results.espalhado[l].mus_reject), color: BLUE, width: 1.4, dash: '5 4', label: 'MUS, erro espalhado' },
    { x, y: lv.map(l => A.results.concentrado[l].srs_reject), color: AMBER, width: 2, label: 'sorteio simples, concentrado' },
    { x, y: lv.map(l => A.results.espalhado[l].srs_reject), color: AMBER, width: 1.4, dash: '5 4', label: 'sorteio simples, espalhado' }],
  { height: 300, xLabel: 'erro real (fração do total)', yLabel: 'chance de rejeitar', xFmt: v => pct(v, 1), yFmt: v => pct(v, 0), yDomain: [0, 1],
    vlines: [{ x: 0.02, color: RED, dash: '3 3', label: 'tolerável' }] });
  const rows = [];
  for (const k of keys) {
    const D = d.designs[k], lab = `n = ${D.n}${D.expected_share ? ' (erro esperado 0,5 %)' : ''}`;
    for (const p of ['concentrado', 'espalhado']) {
      rows.push([lab, p, ...lv.map(l => `${pct(D.results[p][l].mus_reject, 0)} / ${pct(D.results[p][l].srs_reject, 0)}`)]);
    }
  }
  table('mu-table', ['Desenho', 'Erro', ...lv.map(l => `${pct(+l, 1)} do total`)].map(h => h), rows);
  const c3 = A.results.concentrado['0.03'];
  $('mu-note').textContent = `Cada célula mostra MUS / sorteio simples. Com faturas grandes fictícias somando 3 % do total, acima do tolerável, o MUS aceita o saldo em ${pct(1 - c3.mus_reject, 1)} das auditorias e o sorteio simples em ${pct(1 - c3.srs_reject, 0)}. O sorteio simples quase sempre perde as poucas faturas grandes, que concentram o valor: o 1 % maior das faturas soma ${pct(d.top1pct_share, 0)} da receita. Esse é o risco que importa para a opinião do auditor, e é por isso que se usa MUS. O preço é o outro risco: desenhado para zero erros, o MUS rejeita o saldo sempre que acha qualquer erro, mesmo com só 0,5 % de erro espalhado (${pct(A.results.espalhado['0.005'].mus_reject, 0)} das vezes), o que gera trabalho extra. Planejar com 0,5 % de erro esperado aumenta a amostra para ${E.n} e reduz essa rejeição indevida para ${pct(E.results.espalhado['0.005'].mus_reject, 0)}, mantendo a aceitação indevida em ${pct(1 - E.results.concentrado['0.03'].mus_reject, 1)} com erro concentrado de 3 %.`;
  done('mu');
}
