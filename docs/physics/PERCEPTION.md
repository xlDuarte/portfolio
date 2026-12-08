# Percepção com dados reais: rastreamento, distância, calibração e contagem

Fase 6b do [plano científico](../PLANO-CIENTIFICO.md): projetos #079, #077, #103 e #073. Os demais projetos de visão (#071, #072, #074, #075, #078) ficam para a fase 6c.

| Projeto | Dados | Página |
|---|---|---|
| #079 Rastreamento no pátio | KITTI Tracking: 21 sequências reais com rótulos anotados no LiDAR, mais as detecções PointRCNN publicadas pelo AB3DMOT. Não versionado | [/cases/vision/079/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/079/) |
| #077 Distância para AGV/ADAS | Os mesmos rótulos do KITTI e a calibração de cada sequência | [/cases/vision/077/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/077/) |
| #103 Visão onboard | 13 pares estéreo de tabuleiro de xadrez do OpenCV (Apache 2.0), versionados em `data/opencv-stereo/` | [/cases/motorsport/103/](https://gabriel-automotive-industrial-lab.vercel.app/cases/motorsport/103/) |
| #073 Contagem de peças | Fotos de moedas do Roboflow 100, CC BY 4.0. Não versionado | [/cases/vision/073/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/073/) |

**Código:**
- [`perception/kitti.py`](../../perception/kitti.py): leitores do KITTI.
- [`tracking.py`](../../perception/tracking.py): rastreadores, avaliação CLEAR MOT e estimativa de ruídos.
- [`calibration.py`](../../perception/calibration.py).
- [`counting.py`](../../perception/counting.py).

**Dados do site:**
1. `python scripts/fetch_git_dataset.py kitti`
2. `python scripts/fetch_hf.py fetch rf100-coins` (precisa de `pyarrow` para ler o parquet)
3. `python scripts/build_perception_6b.py`, cerca de 30 min, gera `site/data/perception-6b.json` e duas fotos anotadas em `site/assets/coins/`.

**Testes:** `python -m unittest tests.test_perception_6b`.

---

## 1. Procedência

**KITTI Tracking** (Geiger, Lenz e Urtasun, CVPR 2012):
- Rótulos e calibração sob CC BY-NC-SA 3.0. O portal oficial exige cadastro.
- Rótulos das 21 sequências de treino, calibração e detecções PointRCNN vêm do repositório do AB3DMOT (Weng et al., IROS 2020), commit `61f3bd7`. O código e as detecções desse repositório têm licença acadêmica não comercial.
- O manifesto `data/kitti/manifest.json` guarda o SHA-256 da lista ordenada `<caminho>\t<sha256>` dos 64 arquivos.
- A conferência é de integridade do espelho fixado, não de origem.
- Um teste confere a coerência física dos rótulos: altura da caixa ≈ f·H/Z para carros visíveis.
- A pasta de detecções se chama `val`, mas cobre as 21 sequências. A divisão treino/validação (10/11 sequências) é a do AB3DMOT.

**OpenCV:**
- Pasta `samples/data` do repositório `opencv/opencv`, commit `4cd9152`, Apache 2.0.
- 13 pares `left/right` 01–14 (falta o 10) e a calibração de referência `left_intrinsics.yml`.
- A câmera não é documentada. O tamanho da casa, 25 mm, vem desse arquivo de referência.

**Roboflow 100, conjunto coins:**
- Ciaglia et al., 2022, CC BY 4.0, repositório `Francesco/coins-1apki` no Hugging Face, commit `ec1591c`.
- O manifesto `data/hf/rf100-coins.json` fixa a árvore de arquivos, e cada arquivo é conferido pelo SHA-256 do LFS.
- Usadas as 960 fotos da divisão de teste com 3 a 9 moedas e nenhum outro objeto.
- As demais divisões têm moedas isoladas em close e parafusos sobre aglomerado.

**Avaliados e não adotados:**
- `Francesco/marbles`: imagens renderizadas, não fotos.
- `trifork/plastic-pellets`: sem licença.
- BBBC/DSB 2018: núcleos celulares, outro domínio, e o portal da Broad não responde.

---

## 2. #079: associação com e sem modelo de movimento

As mesmas detecções alimentam três rastreadores:
- **Centroide:** o método do projeto original, com atribuição ótima pelo húngaro.
- **IoU:** atribuição pela sobreposição com a última caixa da trilha.
- **SORT:** filtro de Kalman de velocidade constante em [u, v, s, r] mais o húngaro sobre a IoU com a previsão.

Os ruídos do filtro são estimados nas sequências de treino. R vem das diferenças entre detecção e rótulo; Q, das segundas diferenças das trajetórias anotadas. Os demais parâmetros (limiar de confiança, idade máxima, IoU mínima, confirmação e modelo de ruído) saem de uma busca em grade no treino, por MOTA. A avaliação CLEAR MOT reimplementa as regras 2D do KITTI.

Validação: 11 sequências, 7.063 carros anotados.

| Rastreador | MOTA [IC 95 %] | Trocas de identidade | FP | FN |
|---|---|---|---|---|
| Centroide | 83,5 % [79,4; 89,4] | 265 | 197 | 706 |
| IoU | 86,1 % [83,2; 90,3] | 72 | 387 | 523 |
| SORT | 87,8 % [84,6; 91,8] | 13 | 329 | 518 |

Diferenças pareadas por bootstrap das sequências:
- SORT − centroide: [+1,7; +7,1] p.p.
- SORT − IoU: [+1,0; +2,9] p.p.

Apagando 30 % das detecções ao acaso, as trocas de identidade vão a 690 (centroide), 234 (IoU) e 49 (SORT).

**Consistência do filtro:** em 10.158 atualizações, o NIS médio é 2,6 e o mediano 0,35, contra 4 e 3,36 de uma qui-quadrado com 4 graus de liberdade. 6,6 % ficam acima do quantil de 95 %.

O ruído de caixa tem cauda pesada: caixas cortadas na borda da imagem e oclusões produzem saltos. O desvio padrão infla a variância para o caso típico e ainda subestima a cauda. Com ruído estimado de forma robusta, o NIS médio vai a 21. Nenhuma gaussiana descreve os dois regimes.

O teste unitário com dados simulados do próprio modelo dá NIS médio de 4 ± 0,4, o que separa a implementação do modelo.

## 3. #077: distância monocular

Carros inteiros, pouco ocultos, com mais de 25 px de altura e até 50 m. São 10.160 no treino e 5.778 na validação. Dois métodos:
- **Tamanho aparente:** Z = f·H/h.
- **Plano do chão:** Z = f·h<sub>c</sub>/(v − c<sub>v</sub>).

H = 1,52 m e h<sub>c</sub> = 1,61 m são medianas do treino, e uma correção log-linear de cada método é ajustada no treino. A referência é a distância do centro da caixa 3D anotada sobre o LiDAR.

| Faixa | Tamanho: viés / erro típico | Chão: viés / erro típico |
|---|---|---|
| 0–10 m | +0,9 % / 6,4 % | +14,3 % / 7,2 % |
| 10–20 m | +2,0 % / 7,1 % | +7,5 % / 13,7 % |
| 20–30 m | +0,2 % / 5,8 % | −3,7 % / 8,9 % |
| 30–40 m | +2,9 % / 5,7 % | −1,4 % / 30,5 % |
| 40–50 m | −2,3 % / 8,5 % | −12,9 % / 25,9 % |

Erro típico = 1,4826 × desvio absoluto mediano.

**Tamanho aparente:**
- 82 % dos carros ficam dentro de ±10 %.
- O erro típico de 6,1 % fica perto da variação da altura dos carros no treino (7,8 %), que a teoria dá como limite constante.

**Plano do chão:**
- 40 % ficam dentro de ±10 %, e o erro cresce com a distância, como prevê uma inclinação entre a pista e a câmera (erro ∝ Z·θ/h<sub>c</sub>).
- O ajuste no treino dá θ efetivo de 0,25°, mas a validação cresce mais rápido. A inclinação muda de uma sequência para outra: o desvio da altura da câmera sobre a base dos carros é 0,28 m.

**Ruído real do detector:**
- O PointRCNN desvia 4,2 % e 3,7 % da altura nas bordas de cima e de baixo da caixa, em relação aos rótulos.
- Com esse ruído, o erro pelo tamanho sobe para 8,3 %; pelo chão, que só usa a borda de baixo, quase não muda.

## 4. #103: calibração e movimento com incerteza

**Câmera esquerda:**
- Método de Zhang com proporção fixa.
- f = 536,1 px e centro (342,4; 235,6) px.
- Referência: 535,9 px e (342,3; 235,6) px.
- Erro de reprojeção de 0,41 px (referência: 0,39 px).

Três incertezas da distância focal:

| Método | Desvio |
|---|---|
| OpenCV (Jacobiana) | 0,92 px |
| Bootstrap das vistas | 1,50 px |
| Jackknife das vistas | 2,08 px |

**Efeito da vista 02:**
- Ela tem erro de 1,22 px; as outras ficam entre 0,16 e 0,46 px.
- Sem ela, o erro cai para 0,23 px e f muda −2,0 px, mais que dois desvios analíticos.
- Mesmo sem ela, o bootstrap é 1,5 vez o desvio analítico.

Conclusão: o desvio de calibração que o OpenCV reporta subestima a incerteza real.

**Movimento entre as câmeras:**
- A estimativa conjunta (stereoCalibrate) dá base de 83,6 mm e rotação de 0,39°.
- Estimada em cada par separadamente, a base varia com desvio de 0,92 mm.
- A propagação por Monte Carlo do ruído dos cantos prevê 1,01 mm: χ²/n = 0,68 (p = 0,79).
- A rotação se comporta igual (0,21° observados, 0,24° previstos).
- Para o movimento, o modelo de erro explica a dispersão.

**Profundidade por estéreo:** σ<sub>Z</sub> = Z²·σ<sub>d</sub>/(f·B), com σ<sub>d</sub> = 0,62 px. Dá 14 mm a 1 m e 34 cm a 5 m.

## 5. #073: contagem de peças encostadas

Segmentação:
- Distância de cor em CIELAB até um fundo estimado por mediana de 61 px.
- Limiar em k desvios robustos.
- Descarte de manchas pequenas, na borda ou pouco convexas.

Três contagens:
- Componentes conectados.
- Área da mancha ÷ área mediana.
- Máximos da transformada de distância como sementes de watershed (separação mínima de 0,7 raio típico, altura mínima de 0,5 raio).

Parâmetros por método escolhidos em 30 % das fotos; números nos outros 70 %. Moedas encostadas: caixas anotadas a até 2 px.

Avaliação: 674 fotos, 35 delas com moedas encostadas.

| Método | Erro médio por foto [IC 95 %] | Com moedas encostadas | Separadas | Contagens exatas |
|---|---|---|---|---|
| Componentes conectados | 0,45 [0,39; 0,51] | 1,54 [1,20; 1,91] | 0,39 | 71 % |
| Área ÷ área típica | 0,96 [0,88; 1,05] | 0,74 [0,51; 1,03] | 0,98 | 41 % |
| Transformada de distância + watershed | 0,40 [0,34; 0,47] | 0,74 [0,49; 1,06] | 0,39 | 74 % |

Diferenças pareadas (componentes − watershed):
- Nas fotos com contato: [0,49; 1,14] moeda por foto.
- No total: [0,005; 0,088].
- Nas separadas, os dois métodos empatam, como deveriam.

A divisão por área conta a mais em 40 % das fotos. Com moedas de tamanhos diferentes e perspectiva, a área mediana não é a de uma moeda.

O erro que sobra vem de moedas foscas sobre madeira e de moedas pequenas ao fundo. A segmentação, não o contato, limita o resultado.

---

## 6. Limites

- **#079:**
  - As detecções usam LiDAR e o detector pode ter visto estas cenas no treino; a qualidade de detecção é otimista.
  - A câmera do KITTI se move; num pátio a câmera é fixa.
  - A avaliação segue as regras do KITTI, mas não é a oficial.
- **#077:**
  - Carros, não placas.
  - A referência é o centro da caixa 3D, e a correção ajustada absorve a diferença média até o ponto de contato com a pista.
  - Só até 50 m.
- **#103:**
  - Calibração de bancada, sem vídeo onboard.
  - A escala métrica depende dos 25 mm declarados no arquivo de referência.
- **#073:**
  - Moedas como análogo de peças estampadas, não uma linha de produção.
  - Fotos da mesma sessão podem cair nos dois lados do sorteio.
  - Possíveis moedas não anotadas.
