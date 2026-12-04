import { CASES, PER_WORLD, WORLDS } from '../content/works';
import { buildDotMatrix } from './dotmatrix';

// "All projects" (the flat grid, one section per world) and the case view: the title rises word by word, the description
// line by line, and the image comes up as a matrix of dots. ← → step through the projects of the case's own world.
// onCaseClose lets the scene fly the camera back out of the screen it entered.
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const esc = (t: string) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');

export function buildOverlays(onCaseClose: () => void = () => {}) {
  const gridEl = $('grid'), caseEl = $('case'), cards = $('cards');
  $('count').textContent = String(CASES.length);
  const sections = WORLDS.map((w, wi) => {
    const sec = document.createElement('section'); sec.className = `sec w${wi}`; sec.setAttribute('aria-labelledby', `sec${wi}`);
    sec.innerHTML = `<h3 id="sec${wi}"><span class="dot"></span>${esc(w.name)}<sup>${w.works.length}</sup></h3><div class="cards"></div>`;
    const grid = sec.querySelector('.cards')!;
    CASES.filter(c => c.world === wi).forEach(c => {
      const b = document.createElement('button'); b.className = 'card'; b.style.transitionDelay = Math.min(c.local * 22, 500) + 'ms';
      b.innerHTML = `<span class="im"><img loading="lazy" decoding="async" src="${c.src}" alt="${c.title.replace(/[<>"]/g, '')}"></span><span class="cap"><span>${esc(c.title)}<small>${esc(c.tag)}</small></span><span>${c.n}</span></span>`;
      b.addEventListener('click', () => openCase(CASES.indexOf(c)));
      grid.appendChild(b);
    });
    cards.appendChild(sec);
    return sec;
  });
  let current = 0, world = 0;
  const anyOpen = () => gridEl.classList.contains('on') || caseEl.classList.contains('on');
  const sync = () => document.body.classList.toggle('locked', anyOpen());
  function openGrid() {
    gridEl.classList.add('on'); sync();
    gridEl.scrollTop = world === 0 ? 0 : sections[world].offsetTop - 70;   // open on the world you are in
  }
  const caseTitle = $('caseTitle'), caseTag = $('caseTag'), caseDesc = $('caseDesc'), caseImg = $<HTMLImageElement>('caseImg'); const caseLink = $<HTMLAnchorElement>('caseLink');
  const dots = buildDotMatrix(caseEl.querySelector<HTMLElement>('.shot')!);
  // Split each paragraph into the lines the browser actually wraps it into, so the lines can rise one by one.
  function layoutLines() {
    const c = CASES[current]; let k = 0;
    caseDesc.innerHTML = '';
    for (const para of c.desc.split(/\n\s*\n/)) {
      const p = document.createElement('p'); caseDesc.appendChild(p);
      const words = para.trim().split(/\s+/);
      p.innerHTML = words.map(w => `<span style="white-space:nowrap">${esc(w)}</span>`).join(' ');   // hyphenated words must not break while measuring
      const lines: string[][] = []; let top: number | null = null;
      ([...p.children] as HTMLElement[]).forEach((sp, i) => {
        if (top === null || Math.abs(sp.offsetTop - top) > 2) { lines.push([]); top = sp.offsetTop; }
        lines[lines.length - 1].push(words[i]);
      });
      p.innerHTML = lines.map(l => `<span class="ln"><span style="--d:${(0.5 + k++ * 0.055).toFixed(3)}s">${esc(l.join(' '))}</span></span>`).join('');
    }
  }
  // via3d: the camera flew into the screen, so the shot settles from slightly larger instead of rising from below
  function openCase(i: number, via3d = false) {
    current = (i + CASES.length) % CASES.length; const c = CASES[current];
    caseEl.dataset.world = String(c.world);
    caseEl.classList.remove('play');
    caseEl.classList.toggle('fly', via3d);
    caseImg.src = c.src; caseImg.alt = c.title;
    $('caseNum').textContent = `${WORLDS[c.world].name} · ${c.n} / ${PER_WORLD}`;
    const words = c.title.split(' ');
    caseTitle.innerHTML = words.map((w, k) => `<span class="w"><span style="--d:${(0.22 + k * 0.08).toFixed(2)}s">${esc(w)}</span></span>`).join(' ');
    caseTag.innerHTML = `<span class="ln"><span style="--d:${(0.32 + words.length * 0.08).toFixed(2)}s">${esc(c.tag)}</span></span>`;
    caseLink.href = c.href; caseLink.setAttribute('aria-label', `Abrir o projeto ${c.title} no site`);
    caseEl.classList.add('on'); sync();
    caseEl.scrollTop = 0;
    layoutLines();
    void caseEl.offsetWidth;
    requestAnimationFrame(() => requestAnimationFrame(() => caseEl.classList.add('play')));
    void dots.play(c.src);
  }
  let relayout = 0;
  addEventListener('resize', () => { if (!caseEl.classList.contains('on')) return; clearTimeout(relayout); relayout = setTimeout(layoutLines, 120); });
  document.fonts?.ready.then(() => { if (caseEl.classList.contains('on')) layoutLines(); });
  function closeTop() {
    const wasCase = caseEl.classList.contains('on');
    (wasCase ? caseEl : gridEl).classList.remove('on'); sync();
    if (wasCase) onCaseClose();
  }
  $('gridBtn').addEventListener('click', openGrid);
  document.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeTop));
  // stepping wraps around inside the case's own world
  const step = (d: number) => { const c = CASES[current]; openCase(c.world * PER_WORLD + (c.local + d + PER_WORLD) % PER_WORLD, caseEl.classList.contains('fly')); };
  $('prev').addEventListener('click', () => step(-1));
  $('next').addEventListener('click', () => step(1));
  addEventListener('keydown', e => {
    if (!anyOpen()) return;
    if (e.key === 'Escape') closeTop();
    if (caseEl.classList.contains('on')) { if (e.key === 'ArrowLeft') step(-1); if (e.key === 'ArrowRight') step(1); }
  });
  // the scene tells the overlays which world is on screen, so the grid opens on it
  const setWorld = (w: number) => { world = w; };
  return { anyOpen, openCase, setWorld };
}
