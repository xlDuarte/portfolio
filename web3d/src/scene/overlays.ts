import { CASES } from '../content/works';

// "All works" (the flat grid) and the case view: the title rises word by word, the description line by line.
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const esc = (t: string) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');

export function buildOverlays() {
  const gridEl = $('grid'), caseEl = $('case'), cards = $('cards');
  $('count').textContent = String(CASES.length);
  CASES.forEach((c, i) => {
    const b = document.createElement('button'); b.className = 'card'; b.style.transitionDelay = Math.min(i * 22, 500) + 'ms';
    b.innerHTML = `<span class="im"><img loading="lazy" decoding="async" src="${c.src}" alt="${c.title.replace(/[<>"]/g, '')}"></span><span class="cap"><span>${esc(c.title)}<small>${c.tag}</small></span><span>${c.n}</span></span>`;
    b.addEventListener('click', () => openCase(i));
    cards.appendChild(b);
  });
  let current = 0;
  const anyOpen = () => gridEl.classList.contains('on') || caseEl.classList.contains('on');
  const sync = () => document.body.classList.toggle('locked', anyOpen());
  function openGrid() { gridEl.classList.add('on'); sync(); }
  const caseTitle = $('caseTitle'), caseTag = $('caseTag'), caseDesc = $('caseDesc'), caseImg = $<HTMLImageElement>('caseImg'); const caseLink = $<HTMLAnchorElement>('caseLink');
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
  function openCase(i: number) {
    current = (i + CASES.length) % CASES.length; const c = CASES[current];
    caseEl.classList.remove('play');
    caseImg.src = c.src; caseImg.alt = c.title;
    $('caseNum').textContent = `${c.n} / ${CASES.length}`;
    const words = c.title.split(' ');
    caseTitle.innerHTML = words.map((w, k) => `<span class="w"><span style="--d:${(0.22 + k * 0.08).toFixed(2)}s">${esc(w)}</span></span>`).join(' ');
    caseTag.innerHTML = `<span class="ln"><span style="--d:${(0.32 + words.length * 0.08).toFixed(2)}s">${esc(c.tag)}</span></span>`;
    caseLink.href = c.href; caseLink.setAttribute('aria-label', `Abrir o projeto ${c.title} no site`);
    caseEl.classList.add('on'); sync();
    caseEl.scrollTop = 0;
    layoutLines();
    void caseEl.offsetWidth;
    requestAnimationFrame(() => requestAnimationFrame(() => caseEl.classList.add('play')));
  }
  let relayout = 0;
  addEventListener('resize', () => { if (!caseEl.classList.contains('on')) return; clearTimeout(relayout); relayout = setTimeout(layoutLines, 120); });
  document.fonts?.ready.then(() => { if (caseEl.classList.contains('on')) layoutLines(); });
  function closeTop() { (caseEl.classList.contains('on') ? caseEl : gridEl).classList.remove('on'); sync(); }
  $('gridBtn').addEventListener('click', openGrid);
  document.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeTop));
  $('prev').addEventListener('click', () => openCase(current - 1));
  $('next').addEventListener('click', () => openCase(current + 1));
  addEventListener('keydown', e => {
    if (!anyOpen()) return;
    if (e.key === 'Escape') closeTop();
    if (caseEl.classList.contains('on')) { if (e.key === 'ArrowLeft') openCase(current - 1); if (e.key === 'ArrowRight') openCase(current + 1); }
  });
  return { anyOpen, openCase };
}
