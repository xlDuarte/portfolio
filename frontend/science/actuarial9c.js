// Phase 9c — #025 frequency × severity (root "fq"), #026 Tweedie pure premium and loadings (root "tw").
// Real motor third-party-liability policies (freMTPL2, CASdatasets, GPL-2); only statistics are published.
import { $, table, chart, fmt, pct, getJSON, BLUE, AMBER, GREY } from './ui.js';

const URL = '/data/actuarial-9c.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };
const ci = (c, d = 2) => `[${fmt(c[0], d)}; ${fmt(c[1], d)}]`;
const age = s => s.replace('(17, 20]', '18–20').replace('(70, 120]', '71+').replace(/\((\d+), (\d+)\]/, (_, a, b) => `${+a + 1}–${b}`);

// ---------------------------------------------------------------- #025
export async function initFreqSev() {
  const d = (await data()).p025, D = d.freq_deviance, Gi = d.freq_gini, BM = d.bm_elasticity, C = d.freq_calibration;
  set('fq', 'freq', fmt(d.frequency, 4));
  set('fq', 'bm', `${fmt(BM.coef, 2)} <small>${ci(BM.ci)}</small>`);
  set('fq', 'gini', `${fmt(Gi['GLM de Poisson'], 3)} / ${fmt(Gi['Gradient boosting (Poisson)'], 3)}`);
  set('fq', 'tail', pct(d.sev_top1_share, 0));
  $('fq-kpi-note').textContent = `${fmt(d.policies, 0)} apólices e ${fmt(d.exposure_years, 0)} anos de exposição; ${fmt(d.claims_file, 0)} sinistros com custo. Mediana de € ${fmt(d.sev_median, 0)} por sinistro, maior de € ${fmt(d.max_claim / 1e6, 1)} mi. Treino com ${fmt(d.train, 0)} apólices, teste com ${fmt(d.test, 0)}.`;
  const F = d.rel_drivage_freq, S = d.rel_drivage_sev, xs = F.map((_, i) => i);
  chart($('fq-rel'), [
    { x: xs, y: F.map(r => r.rel), color: BLUE, width: 2, label: 'frequência', band: { lo: F.map(r => r.lo), hi: F.map(r => r.hi) } },
    { x: xs, y: S.map(r => r.rel), color: AMBER, width: 1.6, dash: '5 4', label: 'severidade', band: { lo: S.map(r => r.lo), hi: S.map(r => r.hi) } }],
  { height: 280, xLabel: 'idade do condutor', yLabel: 'relatividade', xFmt: i => age(F[Math.round(i)]?.level ?? ''), yFmt: v => fmt(v, 1),
    hlines: [{ y: 1, color: GREY, dash: '3 3' }] });
  const f18 = F[0], s18 = S[0], s70 = S[S.length - 1], f40 = F.find(r => r.level === '(40, 50]');
  $('fq-rel-note').textContent = `Os condutores de 18 a 20 anos sinistram ${fmt(f18.rel, 2)} vezes mais que a referência e, quando sinistram, custam ${fmt(s18.rel, 2)} vezes mais. As duas partes apontam para o mesmo lado. A faixa de 41 a 50 anos sinistra mais (${fmt(f40.rel, 2)}), mas não custa mais por sinistro. Acima de 70 anos, frequência e severidade sobem juntas (severidade ${fmt(s70.rel, 2)}). Num modelo só de custo total, esses dois mecanismos ficariam misturados. O bônus-malus é o fator mais forte da frequência: cada 1 % de malus aumenta a frequência em ${fmt(BM.coef, 2)} %. Na severidade, o efeito não é significativo (IC ${ci(BM.sev_ci)}).`;
  table('fq-table', ['Modelo de frequência', 'Desvio de Poisson médio', 'Gini'],
    Object.keys(D).map(k => [k, fmt(D[k], 4), Gi[k] != null ? fmt(Gi[k], 3) : '—']));
  table('fq-cal', ['Decil', 'Exposição (anos)', 'Sinistros previstos', 'Sinistros observados'],
    C.deciles.obs.map((o, i) => [i + 1, fmt(C.deciles.exp[i], 0), fmt(C.deciles.pred[i], 0), fmt(o, 0)]));
  const sd = d.sev_deviance;
  $('fq-note').textContent = `A frequência é previsível: o GLM reduz o desvio em ${fmt(100 * (1 - D['GLM de Poisson'] / D['Taxa única']), 1)} % sobre a taxa única, e o gradient boosting reduz mais (${fmt(100 * (1 - D['Gradient boosting (Poisson)'] / D['Taxa única']), 1)} %), por captar interações. O total previsto bate com o observado (${fmt(C.pred_total, 0)} contra ${fmt(C.obs_total, 0)} sinistros). Por decil, o GLM subestima de 7 % a 12 % os decis 7 a 9, sinal das interações que o gradient boosting capta. A dispersão de Pearson é ${fmt(d.pearson_dispersion, 2)}, mas o teste de Cameron–Trivedi para binomial negativa não rejeita Poisson (t = ${fmt(d.ct_t, 2)}): a dispersão aparente vem das exposições curtas. A severidade é quase imprevisível com esses fatores: o desvio do GLM gama cai de ${fmt(sd['Média única'], 3)} para ${fmt(sd['GLM gama'], 3)}, embora o conjunto seja significativo (F = ${fmt(d.sev_F, 2)}, p ${d.sev_F_p < 0.001 ? '< 0,001' : fmt(d.sev_F_p, 3)}). O coeficiente de variação do custo é ${fmt(d.sev_shape_cv, 1)}, e os 1 % maiores sinistros concentram ${pct(d.sev_top1_share, 0)} do custo. Quase toda a diferença de risco entre apólices está na frequência.`;
  done('fq');
}

// ---------------------------------------------------------------- #026
export async function initTweedie() {
  const d = (await data()).p026, Gi = d.gini, P = d.powers, T = d.totals, tw = 'Tweedie (um modelo)', fs = 'Frequência × severidade (dois modelos)';
  set('tw', 'p', `${fmt(d.p_best, 2)} <small>(φ = ${fmt(d.phi, 0)})</small>`);
  set('tw', 'gini', `${fmt(Gi[tw], 3)} / ${fmt(Gi[fs], 3)}`);
  set('tw', 'pp', `€ ${fmt(d.mean_pure_premium, 0)} + € ${fmt(d.large_loss_load, 0)}`);
  set('tw', 'theta', `${pct(d.safety_loading['10000'], 0)} / ${pct(d.safety_loading['100000'], 0)}`);
  $('tw-kpi-note').textContent = `Teste com ${fmt(T.exposure, 0)} anos de exposição e € ${fmt(T.loss / 1e6, 2)} mi de custo, com sinistros limitados a € 200 mil.`;
  const L = d.lorenz, keys = Object.keys(L);
  chart($('tw-lorenz'), [
    { x: L[keys[0]].x, y: L[keys[0]].x, color: GREY, width: 1, dash: '3 3', label: 'sem ordenação' },
    { x: L[tw].x, y: L[tw].y, color: BLUE, width: 2, label: 'Tweedie' },
    { x: L[fs].x, y: L[fs].y, color: AMBER, width: 1.6, dash: '5 4', label: 'frequência × severidade' }],
  { height: 300, xLabel: 'fração da exposição', yLabel: 'fração do custo', xFmt: v => pct(v, 0), yFmt: v => pct(v, 0), yDomain: [0, 1] });
  const ps = Object.keys(P);
  table('tw-prof', ['Potência p', 'Log-verossimilhança', 'Dispersão φ'],
    ps.map(p => [+p === d.p_best ? `<strong>${fmt(+p, 2)}</strong>` : fmt(+p, 2), fmt(P[p].loglik, 0), fmt(P[p].phi, 0)]));
  const Dc = d.deciles;
  table('tw-dec', ['Decil', 'Exposição (anos)', 'Tweedie (€/ano)', 'Frequência × severidade (€/ano)', 'Custo real (€/ano)'],
    Dc.loss.map((l, i) => [i + 1, fmt(Dc.exp[i], 0), fmt(Dc.pred[i], 0), fmt(Dc.pred_fs[i], 0), fmt(l, 0)]));
  const th = d.safety_loading;
  $('tw-note').textContent = `A verossimilhança cresce até p = ${fmt(d.p_best, 2)} e cai depois: o custo anual se comporta quase como uma gama com massa em zero. Isso reflete a severidade muito dispersa do #025. O Tweedie e o produto frequência × severidade ordenam os riscos igualmente bem: Gini de ${fmt(Gi[tw], 3)} contra ${fmt(Gi[fs], 3)}, com diferença de IC ${ci(d.gini_diff_ci, 3)}. O modelo único é mais simples de manter; os dois modelos mostram o que move o risco. Os dois superestimam o decil de maior prêmio (Tweedie € ${fmt(Dc.pred[9], 0)} por ano contra € ${fmt(Dc.loss[9], 0)} reais), onde poucos sinistros grandes decidem a média. No total do teste, o custo real ficou abaixo do previsto: € ${fmt(T.loss / 1e6, 2)} mi contra € ${fmt(T.tweedie / 1e6, 2)} mi do Tweedie e € ${fmt(T.flat / 1e6, 2)} mi do prêmio único de treino. Com essa cauda, uma amostra de 90 mil anos de exposição varia vários por cento. Por cima do prêmio puro entram duas cargas. A de grandes sinistros, de € ${fmt(d.large_loss_load, 0)} por ano, repõe o excedente acima de € 200 mil. A de segurança cobre a variação da carteira e depende do tamanho dela: ${pct(th['1000'], 0)} para mil apólices, ${pct(th['10000'], 0)} para 10 mil e ${pct(th['100000'], 0)} para 100 mil. É por isso que carteiras pequenas precisam de resseguro.`;
  done('tw');
}
