// Phase 6c — vision with real data: #074 eye closure (root "ey"), #071 hard hats (root "pp"), #078 spectra (root "sp").
import { $, table, chart, forest, fmt, pct, sgn, getJSON, BLUE, RED, AMBER, GREEN, GREY, SLATE } from './ui.js';

const URL = '/data/vision-6c.json';
let cache;
const data = () => (cache ||= getJSON(URL));
const set = (root, k, v) => { const e = document.querySelector(`#${root} [data-k="${k}"]`); if (e) e.innerHTML = v; };
const int = v => fmt(v, 0);
const small = s => `<small>${s}</small>`;
const done = root => { $(`${root}-status`).textContent = ''; document.getElementById(root).dataset.state = 'ready'; };

// ---------------------------------------------------------------- #074
const EMO = { Angry: 'Raiva', Disgust: 'Nojo', Fear: 'Medo', Happy: 'Alegria', Neutral: 'Neutra', Sad: 'Tristeza' };

export async function initEyes() {
  const d = (await data()).p074, v = String(d.valley), B = d.blinks[v], P = d.perclos;
  set('ey', 'rate', `${fmt(B.rate_mean, 1)} ${small(`[${fmt(B.rate_ci[0], 1)}; ${fmt(B.rate_ci[1], 1)}]`)}`);
  set('ey', 'dur', `${int(B.dur_ms_median)} ms`);
  set('ey', 'blinkshare', pct(P.share_blinks, 0));
  const others = Object.keys(d.emotion).filter(e => e !== 'Disgust');
  const om = others.reduce((a, e) => a + d.emotion[e].mean, 0) / others.length;
  set('ey', 'disgust', `${pct(d.emotion.Disgust.mean, 1)} / ${pct(om, 2)}`);
  $('ey-kpi-note').textContent = `${int(d.frames)} quadros (${fmt(d.hours, 1)} h a 30 quadros/s) de ${int(d.clips)} vídeos e ${d.actors} atores. A EAR mediana de cada ator vai de ${fmt(d.actor_ear.min, 2)} a ${fmt(d.actor_ear.max, 2)}; a correlação entre os dois olhos, quadro a quadro, é ${fmt(d.lr_corr, 2)}.`;
  const lg = c => Math.log10(c + 1);
  chart($('ey-hist'), [{ x: d.hist.x, y: d.hist.y.map(lg), color: BLUE, width: 2, label: 'quadros' }],
    { height: 280, xLabel: 'r = EAR ÷ EAR mediana do ator', yLabel: 'quadros (escala log)', xFmt: x => fmt(x, 1), yFmt: y => int(10 ** y),
      vlines: [{ x: d.valley, color: RED, label: `vale: r = ${fmt(d.valley, 2)}` }, { x: 0.2, color: AMBER, label: 'PERCLOS: 80 % fechado', dy: 14 }] });
  $('ey-hist-note').textContent = `O vale entre os regimes fica em r = ${fmt(d.valley, 2)}. Abaixo dele estão as pálpebras quase se tocando. O limiar do PERCLOS, 80 % fechado, corresponde a r = 0,2, se a EAR for proporcional à abertura entre as pálpebras.`;
  const ths = Object.keys(d.blinks);
  table('ey-table', ['Limiar de r', 'Piscadas', 'Por minuto: média [IC 95 %]', 'Por minuto: mediana dos atores', '10 % – 90 % dos atores', 'Fechamentos > 0,5 s'],
    ths.map(t => { const b = d.blinks[t]; return [fmt(+t, 2), int(b.blinks), `${fmt(b.rate_mean, 1)} <small>[${fmt(b.rate_ci[0], 1)}; ${fmt(b.rate_ci[1], 1)}]</small>`, fmt(b.rate_median, 1), `${fmt(b.rate_q[0], 1)} – ${fmt(b.rate_q[3], 1)}`, int(b.long)]; }));
  const b6 = d.blinks['0.6'];
  $('ey-blink-note').textContent = `Bentivoglio et al. (1997) mediram, em 150 voluntários, 17 piscadas por minuto em repouso, 26 em conversa e 4,5 lendo. Aqui, com o limiar no vale, a média fica em ${fmt(B.rate_mean, 1)}; com o limiar mais frouxo, r < 0,6, sobe para ${fmt(b6.rate_mean, 1)}. Os atores falam frases decoradas, entre repouso e conversa, e o número fica perto do de repouso. Duas explicações cabem nos dados e não se separam aqui: a 30 quadros por segundo, piscadas de um ou dois quadros escapam; ou atores contêm a piscada diante da câmera. A taxa também varia muito entre pessoas (10 % dos atores abaixo de ${fmt(B.rate_q[0], 1)} e 10 % acima de ${fmt(B.rate_q[3], 1)} por minuto), e por isso um alarme por taxa de piscada precisa de uma referência de cada operador.`;
  const em = Object.keys(EMO).filter(e => d.emotion[e]);
  forest($('ey-emo'), em.map(e => ({ label: EMO[e], mean: 100 * d.emotion[e].mean, lo: 100 * d.emotion[e].ci[0], hi: 100 * d.emotion[e].ci[1], color: e === 'Disgust' ? RED : BLUE, note: `r mediano ${fmt(d.emotion[e].r_median, 2)}` })),
    { xLabel: '% dos quadros com fechamento sustentado', d: 2, left: 90 });
  const dc = d.disgust_diff_ci;
  $('ey-emo-note').textContent = `Ao encenar nojo, os atores franzem o rosto e apertam os olhos. O olho fica abaixo do limiar fora das piscadas em ${pct(d.emotion.Disgust.mean, 1)} dos quadros, contra ${pct(om, 2)} na média das outras emoções; a diferença tem IC 95 % de ${fmt(100 * dc[0], 1)} a ${fmt(100 * dc[1], 1)} p.p. Para um monitor de fadiga, isso é falso alarme. Somando tudo, o PERCLOS com as piscadas tem mediana de ${pct(P.with_blinks.median, 1)} por ator e máximo de ${pct(P.with_blinks.max, 1)}; ${pct(P.share_blinks, 0)} dos quadros "80 % fechados" estão dentro de piscadas. Sem as piscadas, a mediana cai a ${pct(P.without_blinks.median, 1)}, mas ${P.actors_over['0.02']} dos ${d.actors} atores ainda passam de 2 %. Em ${pct(d.eyes.share_one, 0)} dos quadros com olho abaixo do limiar, só um olho está fechado, o que separa piscada (os dois olhos) de expressão, giro de cabeça e erro de landmark.`;
  done('ey');
}

// ---------------------------------------------------------------- #071
const SET = { 'cor bruta': 'Cor bruta (RGB e brilho)', invariantes: 'Invariantes (cromaticidade + forma)', todas: 'Todos' };
const SC = { 'cor bruta': RED, invariantes: BLUE, todas: GREY };

export async function initHelmet() {
  const d = (await data()).p071, S = d.sets, I = S.invariantes;
  set('pp', 'map', pct(I.map, 1));
  set('pp', 'auc', `${fmt(I.auc, 3)} ${small(`[${fmt(I.auc_ci[0], 3)}; ${fmt(I.auc_ci[1], 3)}]`)}`);
  const g0 = d.gains.indexOf(0.3);
  set('pp', 'dark', `${pct(d.exposure['cor bruta'].false_alarm[g0], 0)} / ${pct(d.exposure.invariantes.false_alarm[g0], 0)}`);
  set('pp', 'iou', fmt(d.iou.invariantes.auc[d.ious.indexOf(0.5)], 3));
  $('pp-kpi-note').textContent = `${int(d.photos)} fotos com ${int(d.boxes)} cabeças anotadas: ${int(d.helmet)} com capacete e ${int(d.head)} descobertas. Treino em ${int(d.train_photos)} fotos; medida em ${int(d.test_boxes)} cabeças das outras.`;
  table('pp-table', ['Descritores', 'AUC [IC 95 %]', 'Precisão média: descoberta', 'Precisão média: capacete', 'mAP', 'Descobertas sinalizadas', 'Capacetes acusados'],
    Object.keys(SET).map(k => [SET[k], `${fmt(S[k].auc, 3)} <small>[${fmt(S[k].auc_ci[0], 3)}; ${fmt(S[k].auc_ci[1], 3)}]</small>`, pct(S[k].ap_head, 1), pct(S[k].ap_helmet, 1), pct(S[k].map, 1), pct(S[k].recall_head, 0), pct(S[k].false_alarm, 0)]));
  $('pp-note').textContent = `Limiar de cada modelo fixado no treino para sinalizar 90 % das cabeças descobertas; no teste, ele pega ${pct(I.recall_head, 0)} com os invariantes e acusa ${pct(I.false_alarm, 0)} dos capacetes. A precisão média da classe "descoberta" é a mais baixa porque ela é a minoria (${pct(d.head / d.boxes, 0)} das cabeças). Juntar os três conjuntos melhora pouco sobre os invariantes sozinhos.`;
  const lx = d.gains.map(g => Math.log2(g));
  chart($('pp-exp'), ['cor bruta', 'invariantes'].flatMap(k => [
    { x: lx, y: d.exposure[k].recall_head, color: SC[k], width: 2.2, label: `${k === 'cor bruta' ? 'Cor bruta' : 'Invariantes'}: sinalizadas` },
    { x: lx, y: d.exposure[k].false_alarm, color: SC[k], width: 1.6, dash: '5 4', label: `${k === 'cor bruta' ? 'Cor bruta' : 'Invariantes'}: acusados` }]),
    { height: 300, xLabel: 'fator de exposição aplicado às fotos de teste', yLabel: 'fração de cada classe', xFmt: v => `${fmt(2 ** v, 1)}×`, yFmt: v => pct(v, 0), yDomain: [0, 1], hlines: [{ y: 0.9, color: SLATE }] });
  const g2 = d.gains.indexOf(2.0), ex = d.exposure;
  const g1 = d.gains.indexOf(1), cb = ex['cor bruta'], iv = ex.invariantes;
  $('pp-exp-note').textContent = `Com cor bruta, escurecer a foto a 30 % faz o modelo acusar ${pct(cb.false_alarm[g0], 0)} dos capacetes (eram ${pct(cb.false_alarm[g1], 0)}): ele aprendeu que escuro é cabeça descoberta, porque cabelo é escuro, e qualquer cena escura dispara. Clarear 2× faz o contrário: só ${pct(cb.recall_head[g2], 0)} das cabeças descobertas são sinalizadas. A AUC quase não muda (${fmt(Math.min(...cb.auc), 3)} a ${fmt(Math.max(...cb.auc), 3)}), porque a ordem entre as cabeças se mantém; o que quebra é o limiar. Com os invariantes, até 30 % da exposição nada muda: ${pct(iv.recall_head[g0], 0)} sinalizadas e ${pct(iv.false_alarm[g0], 0)} acusados. Ao clarear 2×, os pixels claros saturam em 255, a cromaticidade deixa de ser invariante e as sinalizadas caem para ${pct(iv.recall_head[g2], 0)}.`;
  const lbl = ['Escuras', 'Médias', 'Claras'];
  table('pp-light', ['Luminosidade da caixa', 'Cabeças', 'Descobertas', 'AUC: cor bruta', 'AUC: invariantes', 'Sinalizadas: cor bruta', 'Sinalizadas: invariantes'],
    ['0', '1', '2'].map((b, i) => [lbl[i], int(S.invariantes.terciles[b].n), pct(S.invariantes.terciles[b].head_share, 0), fmt(S['cor bruta'].terciles[b].auc, 3), fmt(S.invariantes.terciles[b].auc, 3), pct(S['cor bruta'].terciles[b].recall_head, 0), pct(S.invariantes.terciles[b].recall_head, 0)]));
  const T = S.invariantes.terciles, iu = d.iou;
  const C = S['cor bruta'].terciles;
  $('pp-light-note').textContent = `Nas fotos como estão, os terços se separam em luminosidade ${fmt(d.lum_terciles[0], 0)} e ${fmt(d.lum_terciles[1], 0)} (escala 0–255). Com cor bruta, as cabeças descobertas sinalizadas vão de ${pct(C['0'].recall_head, 0)} nas caixas escuras a ${pct(C['2'].recall_head, 0)} nas claras: um operador sem capacete num ponto bem iluminado passa despercebido na metade das vezes. Com os invariantes, de ${pct(T['0'].recall_head, 0)} a ${pct(T['2'].recall_head, 0)}. Há um fator de confusão real: caixas escuras têm mais cabeças descobertas (${pct(T['0'].head_share, 0)} contra ${pct(T['2'].head_share, 0)} nas claras), porque cabelo é escuro e capacete costuma ser claro. Caixas deslocadas, como as de um detector, também custam: com IoU 0,7, a AUC dos invariantes cai para ${fmt(iu.invariantes.auc[1], 3)}; com IoU 0,5, para ${fmt(iu.invariantes.auc[2], 3)}. A localização pesa tanto quanto a classificação.`;
  done('pp');
}

// ---------------------------------------------------------------- #078
const SEN = { RGB: 'RGB', 'RGB + NIR': 'RGB + infravermelho próximo', 'multiespectral VNIR–SWIR': 'Multiespectral (+ 3 bandas SWIR)', hiperespectral: 'Hiperespectral (10 nm)' };
const MC = { cobre: [RED, '#e07b67', '#8c2d1b'], 'aço galvanizado': [SLATE, '#8a96a3', '#3b4550'], alumínio: [AMBER], madeira: [GREEN], cerâmica: ['#a0522d'] };

export async function initSpectra() {
  const d = (await data()).p078, S = d.sensors;
  set('sp', 'rgb', pct(S.RGB['1nn'].balanced, 0));
  set('sp', 'hyper', pct(S.hiperespectral['1nn'].balanced, 0));
  set('sp', 'clean', pct(d.noise_free_hyper, 0));
  const ci = d.classes.indexOf('cobre');
  set('sp', 'copper', pct(Math.max(...Object.values(S).map(s => s['1nn'].recall[ci])), 0));
  $('sp-kpi-note').textContent = `${d.samples} amostras reais (${d.classes.map((c, i) => `${c}: ${d.class_sizes[i]}`).join('; ')}; mais um alumínio), ${d.grid[0]}–${d.grid[1]} µm. Acerto balanceado = média do acerto das sete classes; o acaso daria 14 %.`;
  const seen = {};
  const series = d.spectra.map(s => {
    const k = (seen[s.class] = (seen[s.class] ?? -1) + 1);
    return { x: d.wl, y: s.refl, color: MC[s.class][k % MC[s.class].length], width: s.class === 'cobre' ? 2.4 : 1.6, dash: ['madeira', 'cerâmica'].includes(s.class) ? '5 4' : undefined, label: k === 0 || s.class === 'cobre' ? `${s.class}${s.class === 'cobre' ? ` (${s.name.includes('Copper') ? s.id.slice(0, 4) : ''})` : ''}` : undefined };
  });
  chart($('sp-chart'), series, { height: 320, xLabel: 'comprimento de onda (µm)', yLabel: 'reflectância', xFmt: v => fmt(v, 1), yFmt: v => pct(v, 0), yDomain: [0, 1],
    vlines: [0.47, 0.55, 0.62, 0.86, 1.25, 1.65, 2.2].map(x => ({ x, color: '#c9ced4', dash: '2 3' })) });
  const keys = Object.keys(SEN);
  table('sp-table', ['Classe (amostras)', ...keys.map(k => SEN[k])],
    [...d.classes.map((c, i) => [`${c} (${d.class_sizes[i]})`, ...keys.map(k => pct(S[k]['1nn'].recall[i], 0))]),
      ['<strong>Acerto balanceado</strong>', ...keys.map(k => `<strong>${pct(S[k]['1nn'].balanced, 0)}</strong>`)],
      ['Por média da classe', ...keys.map(k => pct(S[k].centroid.balanced, 0))],
      ['Alumínio classificado como', ...keys.map(k => S[k]['1nn'].holdout['alumínio'].pred)]]);
  $('sp-note').textContent = `A madeira acerta em todo sensor. O cobre não acerta em nenhum: cada amostra se parece mais com outro material do que com os outros dois cobres. Sem ruído, o hiperespectral dá ${pct(d.noise_free_hyper, 0)}, praticamente o mesmo que com ruído (${pct(S.hiperespectral['1nn'].balanced, 0)}): o limite não está no sensor, está na variação entre peças do mesmo material. Classificar pela média da classe em vez do vizinho mais próximo muda o resultado em poucos pontos para cima ou para baixo, sem mudar a conclusão. Na esteira, isso significa separar pela superfície o que a superfície identifica (madeira, cerâmica, parte do concreto) e mandar os metais para sensores de composição.`;
  done('sp');
}
