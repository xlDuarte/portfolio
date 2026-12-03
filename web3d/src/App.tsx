// The page markup, rendered once. The scene (src/scene/) finds its parts by id and class, so keep them when you edit.
// Gabriel Reis Duarte's 3D lab: every link points at the main site, LinkedIn or GitHub.
export function App() {
  return (
    <>
      <canvas id="gl" aria-hidden="true" />
      <div className="vignette" />
      <div className="grain" />

      <div className="ui">
        <header>
          <a className="logo" href="/" aria-label="Gabriel Duarte, página inicial"><i>Gabriel</i><span>Duarte</span></a>
          <nav>
            <a className="pill blue" href="https://www.linkedin.com/in/gabrielrduarte" rel="noopener">Contato</a>
            <a className="pill white" href="/">Site</a>
          </nav>
        </header>

        <section className="hero" id="hero">
          <p className="side l">Dados, física e software para operações industriais e para o automobilismo de desempenho.</p>
          <h1><span>Sou <em>Gabriel.</em></span><span>Analista de <em>dados</em>.</span></h1>
          <p className="side r">Dado real quando existe, rótulo claro quando não. Cada projeto mostra a origem e o limite.</p>
        </section>

        <div className="bl">
          <div id="hint">
            <svg width="10" height="12" viewBox="0 0 10 12" fill="none" stroke="#fff" strokeOpacity=".5" strokeWidth="1.1"><path d="M5 0v11M.8 6.8 5 11l4.2-4.2" /></svg>
            <span>Role para entrar no laboratório</span>
          </div>
          <div id="hint2" style={{ opacity: 0 }}><span>Arraste um anel para girar · toque num projeto para abrir</span></div>
        </div>
        <div className="br">
          <button className="pill glass gridbtn" id="gridBtn" aria-haspopup="dialog">
            <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor"><rect width="6" height="6" rx="1.2" /><rect x="8" width="6" height="6" rx="1.2" /><rect y="8" width="6" height="6" rx="1.2" /><rect x="8" y="8" width="6" height="6" rx="1.2" /></svg>
            Todos os projetos
          </button>
          <p>Onde me encontrar:</p>
          <div className="row">
            <a className="pill line" href="https://www.linkedin.com/in/gabrielrduarte" rel="noopener">→ LinkedIn</a>
            <a className="pill line" href="https://github.com/xlDuarte/portfolio" rel="noopener">→ GitHub</a>
            <a className="pill line" href="/sobre/">→ Sobre</a>
          </div>
        </div>
      </div>

      <div id="tip" aria-hidden="true"><img alt="" /><div><small className="n" /><b /><small className="t" /></div></div>

      <div className="overlay" id="grid" role="dialog" aria-modal="true" aria-label="Todos os projetos">
        <div className="ov-head">
          <h2>Todos os projetos<sup id="count" /></h2>
          <button className="pill white" data-close="">
            <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.3"><circle cx="7" cy="7" r="5.6" /><ellipse cx="7" cy="7" rx="2.4" ry="5.6" /><path d="M1.4 7h11.2" /></svg>
            Voltar ao 3D
          </button>
        </div>
        <div className="cards" id="cards" />
        <p className="credit">Personagem 3D: <a href="https://sketchfab.com/3d-models/rp-nathan-animated-003-walking-6a557f8156ce4dff9427b23fcd79c2b2" rel="noopener">“Rp_nathan_animated_003_walking”</a>, de raguilerar8980, <a href="https://creativecommons.org/licenses/by/4.0/" rel="noopener">CC BY 4.0</a> (textura recolorida, animação de respiração da Mixamo). Cena baseada no modelo marlen-portfolio do uberdesigner.ai.</p>
      </div>

      <div className="overlay" id="case" role="dialog" aria-modal="true" aria-labelledby="caseTitle">
        <div className="ov-head">
          <span id="caseNum" className="num" />
          <div className="row">
            <button className="pill line" id="prev" aria-label="Projeto anterior">←</button>
            <button className="pill line" id="next" aria-label="Próximo projeto">→</button>
            <button className="pill white" data-close="">Fechar</button>
          </div>
        </div>
        <article className="wrap">
          <div className="shot"><img id="caseImg" alt="" /></div>
          <div className="info">
            <div className="lead"><h3 id="caseTitle" /><p className="tag" id="caseTag" /><a className="pill line open" id="caseLink" href="/">Abrir o projeto ↗</a></div>
            <div className="desc" id="caseDesc" />
          </div>
        </article>
      </div>

      <div id="track" />
    </>
  );
}
