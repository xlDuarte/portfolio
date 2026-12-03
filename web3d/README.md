# Laboratório 3D

Uma porta de entrada em three.js para o portfólio: 36 projetos giram em quatro anéis curvos ao redor de uma figura 3D
em pé sobre uma montanha de pedra escura. Publicada em `/3d/` do site
(https://gabriel-automotive-industrial-lab.vercel.app/3d/). As demais páginas do site não mudam.

- **Anel 1:** Fórmula 1 (modelos, análise de corrida, simulador de volta, aero ativa, energia, pneus, replay, direção
  de prova, ritmo por setor).
- **Anel 2:** Porsche Cup e condição de máquinas (vibração, NVH, RUL, bombas, lubrificante).
- **Anel 3:** energia e física industrial (forno, pluma, tarifa, pico de carga, clima, banho químico, linha de base,
  SMED, frota).
- **Anel 4:** operações e BI (OEE, OTIF, CAPEX, churn, previsão, volatilidade, MLOps) e as portas dos dois nichos.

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
src/content/works.ts      os 36 projetos: tela, título, linha, descrição e link
src/scene/                a cena (config, shaders, mundo, figura, sobreposições, laço de quadros)
public/works/             as 36 telas, 1152 × 720, capturadas das páginas do site
public/assets/            figura (glTF + idle), textura, montanha e mapa de rocha
public/fonts/             Geist e Instrument Serif Italic (OFL)
```

Para trocar uma tela, capture a página em 16:10, salve em `public/works/` com 1152 × 720 e edite `works.ts`. Os anéis
comportam `rings × perRing` (4 × 9) de `src/scene/config.ts`.

## Créditos

- Design e código da cena: modelo "marlen-portfolio" do uberdesigner.ai (ubernatural), adaptado com conteúdo, textos
  e telas próprios.
- Personagem 3D: “Rp_nathan_animated_003_walking”, de raguilerar8980 no Sketchfab, licença CC BY 4.0
  (https://sketchfab.com/3d-models/rp-nathan-animated-003-walking-6a557f8156ce4dff9427b23fcd79c2b2,
  https://creativecommons.org/licenses/by/4.0/). Alterações: textura recolorida, o "Breathing Idle" da Mixamo
  redirecionado ao rig e gravado em `public/assets/designer.json`.
- three.js (MIT). Geist e Instrument Serif (SIL Open Font License 1.1).
