// Entry for the phase-3 science sections. Each page carries one root element; only the matching
// module is loaded (code splitting keeps the shared chart helpers in one chunk).
const pages = [
  ['se', () => import('./estimation.js')],
  ['rk', () => import('./ranking.js')],
  ['bm', () => import('./benchmark.js')],
  ['nv', () => import('./bearings.js').then(m => ({ init: m.initNVH }))],
  ['an', () => import('./bearings.js').then(m => ({ init: m.initAnomaly }))],
  ['sg', () => import('./bearings.js').then(m => ({ init: m.initSignatures }))],
  ['ru', () => import('./degradation.js').then(m => ({ init: m.initRUL }))],
  ['pu', () => import('./degradation.js').then(m => ({ init: m.initPump }))],
  ['ol', () => import('./degradation.js').then(m => ({ init: m.initOil }))],
  ['cp', () => import('./energy.js').then(m => ({ init: m.initChangepoint }))],
  ['pk', () => import('./energy.js').then(m => ({ init: m.initPeak }))],
  ['cl', () => import('./energy.js').then(m => ({ init: m.initClimate }))],
  ['fu', () => import('./thermal.js').then(m => ({ init: m.initFurnace }))],
  ['bh', () => import('./thermal.js').then(m => ({ init: m.initBath }))],
  ['tf', () => import('./thermal.js').then(m => ({ init: m.initTariff }))],
  ['pl', () => import('./thermal.js').then(m => ({ init: m.initPlume }))],
  ['ip', () => import('./operations.js').then(m => ({ init: m.initIntermittent }))],
  ['sq', () => import('./operations.js').then(m => ({ init: m.initSS }))],
  ['lt', () => import('./operations.js').then(m => ({ init: m.initLeadTime }))],
  ['dk', () => import('./operations.js').then(m => ({ init: m.initDocks }))],
  ['oc', () => import('./operations.js').then(m => ({ init: m.initOccupancy }))],
  ['dr', () => import('./operations7b.js').then(m => ({ init: m.initDisruption }))],
  ['kt', () => import('./operations7b.js').then(m => ({ init: m.initKit }))],
  ['tl', () => import('./operations7b.js').then(m => ({ init: m.initTools }))],
  ['su', () => import('./operations7b.js').then(m => ({ init: m.initSetup }))],
  ['ps', () => import('./operations7c.js').then(m => ({ init: m.initPitstops }))],
  ['fd', () => import('./operations7c.js').then(m => ({ init: m.initDelays }))],
  ['rt', () => import('./operations7c.js').then(m => ({ init: m.initRoutes }))],
  ['mc', () => import('./materials6a.js').then(m => ({ init: m.initMicro }))],
  ['sd', () => import('./materials6a.js').then(m => ({ init: m.initSurface }))],
  ['xr', () => import('./materials6a.js').then(m => ({ init: m.initXray }))],
  ['tk', () => import('./perception6b.js').then(m => ({ init: m.initTrack }))],
  ['md', () => import('./perception6b.js').then(m => ({ init: m.initDistance }))],
  ['cb', () => import('./perception6b.js').then(m => ({ init: m.initCalib }))],
  ['ct', () => import('./perception6b.js').then(m => ({ init: m.initCount }))],
  ['ey', () => import('./vision6c.js').then(m => ({ init: m.initEyes }))],
  ['pp', () => import('./vision6c.js').then(m => ({ init: m.initHelmet }))],
  ['sp', () => import('./vision6c.js').then(m => ({ init: m.initSpectra }))],
  ['hu', () => import('./vision6d.js').then(m => ({ init: m.initHu }))],
  ['rf', () => import('./vision6d.js').then(m => ({ init: m.initRelief }))],
  ['fx', () => import('./markets8a.js').then(m => ({ init: m.initFx }))],
  ['vr', () => import('./markets8a.js').then(m => ({ init: m.initStocks }))],
  ['mt', () => import('./markets8a.js').then(m => ({ init: m.initMetals }))],
  ['fg', () => import('./planning8b.js').then(m => ({ init: m.initForgings }))],
  ['hs', () => import('./planning8b.js').then(m => ({ init: m.initHierarchy }))],
  ['tr', () => import('./planning8b.js').then(m => ({ init: m.initTraffic }))],
  ['bg', () => import('./customers9a.js').then(m => ({ init: m.initBGNBD }))],
  ['lv', () => import('./customers9a.js').then(m => ({ init: m.initCLV }))],
  ['rm', () => import('./customers9a.js').then(m => ({ init: m.initRFM }))],
  ['qc', () => import('./quality9b.js').then(m => ({ init: m.initPChart }))],
  ['ar', () => import('./quality9b.js').then(m => ({ init: m.initCUSUM }))],
];
for (const [id, load] of pages) {
  const root = document.getElementById(id);
  if (!root) continue;
  load().then(m => m.init()).catch(err => {
    const s = document.getElementById(`${id}-status`);
    if (s) s.textContent = `Não foi possível carregar os dados da análise (${err.message}).`;
  });
}
