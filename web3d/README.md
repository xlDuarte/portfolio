# Laboratório 3D

Uma porta de entrada em three.js para o portfólio, em dois mundos no mesmo scroll
(https://gabriel-automotive-industrial-lab.vercel.app/3d/). As demais páginas do site não mudam.

- **Mundo azul, automobilismo (24 projetos):** a câmera desce de cima da cabeça da figura até o lado dela, entre três
  anéis de oito telas: Fórmula 1; telemetria, Porsche Cup e MLOps; veículos e frota.
- **A virada:** rolando depois do fim, o horizonte gira 180°. As telas azuis afundam, o mundo escurece no meio da volta,
  o azul vira vermelho e a câmera sobe sobre o outro mundo, onde as telas voltam à superfície como no começo. Com
  "reduzir movimento" ligado no sistema, a virada vira um fade, sem o giro.
- **Mundo vermelho, indústria (24 projetos):** a mesma coreografia, com energia e física de processo; manutenção,
  materiais e vendas; operações e logística.

O indicador no topo mostra em qual mundo você está, "Todos os projetos" abre a grade no mundo atual e ← → percorrem
os projetos do mundo do caso aberto.

Cada tela é uma captura da página do próprio projeto. O caso aberto no 3D tem um link para essa página, onde ficam os
dados, o método e os limites.

## Rodar e publicar

```bash
cd web3d
npm ci
npm run dev        # http://localhost:5512
npm run build      # gera ../site/3d/ (commitado, servido pela Vercel)
```

O build usa `base: './'`: tudo é carregado por caminho relativo, sem CDN e sem requisição para fora do domínio, o que
respeita a CSP do `vercel.json`. Use exatamente three 0.170.0 e @types/three 0.170.0: outras versões mudam os chunks
de shader que a luz de contorno modifica.

## Onde fica cada coisa

```
src/App.tsx               a marcação (ids e classes que a cena procura)
src/content/works.ts      os dois mundos de 24 projetos: tela, título, linha, descrição e link
src/scene/                a cena (config com as fases do scroll e as paletas, shaders, mundo, figura, sobreposições, laço)
public/works/             as 48 telas, 960 × 600, capturadas das páginas do site
public/assets/            figura (glTF + idle), textura, montanha e mapa de rocha
public/fonts/             Geist e Instrument Serif Italic (OFL)
```

Para trocar uma tela, capture a página em 16:10, salve em `public/works/` com 960 × 600 e edite `works.ts`. Cada mundo
tem `rings × perRing` (3 × 8) telas de `src/scene/config.ts`; as telas do mundo vermelho só carregam quando a virada se
aproxima. As fases do scroll ficam em `PHASE` e as cores de cada mundo em `PALETTE`, no mesmo arquivo.

Não rode `tsc -b` aqui: ele grava `.js` ao lado dos `.ts`, e o Vite resolve o `.js` primeiro. O `npm run build` usa
`tsc --noEmit`.

## Créditos

- Design e código da cena: modelo "marlen-portfolio" do uberdesigner.ai (ubernatural), adaptado com conteúdo, textos
  e telas próprios.
- Personagem 3D: “Rp_nathan_animated_003_walking”, de raguilerar8980 no Sketchfab, licença CC BY 4.0
  (https://sketchfab.com/3d-models/rp-nathan-animated-003-walking-6a557f8156ce4dff9427b23fcd79c2b2,
  https://creativecommons.org/licenses/by/4.0/). Alterações: textura recolorida, o "Breathing Idle" da Mixamo
  redirecionado ao rig e gravado em `public/assets/designer.json`.
- three.js (MIT). Geist e Instrument Serif (SIL Open Font License 1.1).
