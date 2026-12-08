# Visão com dados reais: fadiga, EPI e triagem espectral

Fase 6c do [plano científico](../PLANO-CIENTIFICO.md), com os projetos #074, #071 e #078. #072 (gestos) e #075 (gravação em punção) ficam para a fase 6d.

| Projeto | Dados | Página |
|---|---|---|
| #074 Fadiga | EAR por quadro de 7.441 vídeos reais do CREMA-D, versionada em `data/crema-ear/` (4 MB) | [/cases/vision/074/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/074/) |
| #071 EPI | 1.111 fotos reais do Hard Hat Workers (CC0), fora do repositório | [/cases/vision/071/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/071/) |
| #078 Sucata | 33 espectros reais de laboratório da biblioteca ECOSTRESS (NASA/JPL), fora do repositório; sensores simulados | [/cases/vision/078/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/078/) |

**Código:**

- [`perception/fatigue.py`](../../perception/fatigue.py)
- [`perception/ppe.py`](../../perception/ppe.py)
- [`materials/spectral.py`](../../materials/spectral.py)

**Como gerar os dados do site:**

1. Baixe as fotos: `python scripts/fetch_hf.py fetch hard-hat`.
2. Baixe os espectros: `python scripts/fetch_hf.py fetch ecostress`.
3. Rode `python scripts/build_vision_6c.py` (cerca de 3 min). Ele gera `site/data/vision-6c.json`.

**Testes:** `python -m unittest tests.test_vision_6c`.

---

## 1. Procedência

**CREMA-D:**

- Origem: Cao et al., IEEE Trans. Affective Computing, 2014, sob ODbL 1.0 e DbCL 1.0. São 7.441 vídeos de 91 atores dizendo 12 frases em seis emoções.
- Os 478 pontos MediaPipe por quadro foram publicados por P. S. Abewickrama Singhe no repositório `PSewmuthu/Optimized_Video_Facial_Landmarks` (Apache 2.0), commit `a1a6bbe`, num parquet de 4,6 GB.
- `scripts/build_crema_ear.py` confere o SHA-256 desse arquivo, que é igual ao oid LFS do Hub. Depois lê só os 12 pontos dos olhos e grava a EAR de cada olho por quadro.
- Foram descartadas 1.527 linhas duplicadas, sobrando 567.579 quadros.
- **Lacunas nos dados:**
  - A taxa de quadros não está documentada, nem no README do CREMA-D. A conta supõe 30 quadros/s: a mediana é de 75 quadros por frase, e cada frase dura cerca de 2,5 s.
  - O tamanho do quadro também não está documentado. A EAR herda dele um fator de proporção desconhecido, que a normalização por ator cancela.

**Hard Hat Workers:**

- Espelho FiftyOne `Voxel51/hard-hat-detection`, commit `d11e7d6`, sob CC0 1.0.
- O manifesto `data/hf/hard-hat.json` fixa a árvore, e cada arquivo é conferido pelo SHA-256 do LFS ou pelo blob git.
- Subconjunto fixo das imagens cujo número começa com 1: 1.111 das 5.000, com 4.159 capacetes e 1.379 cabeças descobertas.

**ECOSTRESS 1.0:**

- Origem: Meerdink et al., 2019; Baldridge et al., 2009.
- A biblioteca é pública em speclib.jpl.nasa.gov e pede citação. O espelho `null-jones/ecostresslib` (commit `d0bd412`) não declara licença, por isso os espectros não são redistribuídos.
- Foram usados 33 espectros de materiais construídos medidos pela Johns Hopkins, de 0,40 a 2,50 µm.

**Avaliados e descartados:**

| Conjunto | Motivo |
|---|---|
| `MichalMlodawski/closed-open-eyes` | Imagens geradas por IA |
| `Bekhouche/Epan-EyeBlink2` | Sem licença |
| Repositórios do GitHub com espectros ECOSTRESS | Sem os dados |

---

## 2. #074 — o que a EAR acusa em pessoas alertas

EAR = (|p2 − p6| + |p3 − p5|) / (2|p1 − p4|), em que p1 e p4 são os cantos do olho e os outros pontos ficam nas pálpebras. Em cada quadro, a EAR é dividida pela EAR mediana do próprio ator, o que dá r. A EAR mediana varia de 0,27 a 0,49 entre atores.

A distribuição de r tem um pico de olho aberto em 1 e um vale em r = 0,31. Piscada é uma sequência de quadros com r abaixo do limiar que dura no máximo 0,5 s.

| Limiar de r | Piscadas | Por minuto, média por ator [IC 95 %] | 10 % – 90 % dos atores |
|---|---|---|---|
| 0,31 (vale) | 4.383 | 13,9 [11,7; 16,0] | 3,2 – 26,5 |
| 0,50 | 5.560 | 17,7 [15,5; 19,9] | 5,6 – 29,8 |
| 0,60 | 5.995 | 19,1 [16,8; 21,4] | 5,8 – 31,6 |

**Comparação com a literatura:**

- Bentivoglio et al. (1997) mediram 17 piscadas/min em repouso, 26 em conversa e 4,5 lendo, em 150 voluntários.
- O detector, que fala frases decoradas, fica perto do valor de repouso.
- Duas explicações seguem possíveis: a 30 quadros/s, piscadas curtas escapam; ou os atores contêm a piscada diante da câmera.
- A duração mediana das piscadas é de 3 quadros, cerca de 100 ms.

**PERCLOS** é a fração do tempo com o olho pelo menos 80 % fechado, isto é, r ≤ 0,2.

- Contando as piscadas, a mediana por ator é 1,2 % e o máximo 16 %.
- Das amostras com r ≤ 0,2, 83 % estão dentro de piscadas, mas o PERCLOS foi definido para fechamentos lentos.
- Sem as piscadas, a mediana é zero, mas 4 dos 91 atores passam de 2 %.

**Expressões disparam alarme falso:**

- Fechamento sustentado é olho abaixo do vale fora das piscadas, medido pela média dos atores.
- Na emoção nojo, ele ocupa 2,0 % dos quadros, contra 0,13 % na média das outras cinco emoções.
- A diferença pareada por ator tem IC 95 % de [0,9; 3,1] p.p.
- Em 38 % dos quadros abaixo do limiar, só um olho está fechado.

## 3. #071 — capacete ou cabeça, e a iluminação

A classificação usa as caixas anotadas, que funcionam como localização perfeita. O classificador é uma regressão logística com metade das fotos para treino e metade para teste, e os intervalos vêm de bootstrap das fotos.

| Descritores | AUC [IC 95 %] | Precisão média: descoberta / capacete | mAP |
|---|---|---|---|
| Cor bruta | 0,777 [0,740; 0,814] | 49,5 % / 91,4 % | 70,4 % |
| Cromaticidade + forma (invariantes à exposição) | 0,893 [0,862; 0,918] | 72,5 % / 96,0 % | 84,3 % |
| Todos | 0,912 [0,877; 0,940] | 79,0 % / 96,6 % | 87,8 % |

**Exposição sintética.** A foto de teste inteira é multiplicada por um fator, com valores limitados a 255. O limiar é fixado no treino para sinalizar 90 % das cabeças descobertas.

- **Cor bruta:**
  - Com a foto a 30 % da exposição, o modelo acusa 100 % dos capacetes; com exposição normal, acusa 49 %. Ele aprendeu que escuro é cabeça descoberta.
  - Com a foto 2× mais clara, sinaliza só 46 % das cabeças descobertas.
  - A AUC quase não muda nesses casos (de 0,742 a 0,778): a ordem das cabeças se mantém, o que quebra é o limiar.
- **Invariantes:**
  - Até 30 % da exposição, o resultado não muda (83 % das descobertas sinalizadas, 17 % dos capacetes acusados).
  - Com a foto 2× mais clara, as sinalizadas caem a 65 %, porque os pixels claros saturam.

**Fotos reais, divididas em terços de luminosidade da caixa:**

| Descritores | Escuras | Claras |
|---|---|---|
| Cor bruta (descobertas sinalizadas) | 98 % | 51 % |
| Invariantes (descobertas sinalizadas) | 85 % | 79 % |

As caixas escuras têm mais cabeças descobertas (37 % contra 13 % nas claras), porque cabelo é escuro.

**Localização imperfeita.** Com a caixa deslocada até IoU 0,7, a AUC dos invariantes cai a 0,872; com IoU 0,5, cai a 0,817.

## 4. #078 — triagem espectral de materiais de construção e metais

São 32 espectros em sete classes:

| Classe | Espectros |
|---|---|
| Cobre | 3 |
| Aço galvanizado | 3 |
| Concreto | 5 |
| Asfalto e betume | 12 |
| Cerâmica | 4 |
| Madeira | 2 |
| Borracha | 3 |

Há ainda um alumínio, classificado sem ser classe.

**Simulação dos sensores:**

- Respostas gaussianas para RGB, RGB + 0,86 µm, multiespectral com três bandas SWIR e hiperespectral de 10 nm.
- Fator de brilho uniforme entre 0,6 e 1,4, ruído de 0,5 ponto mais 2 %.
- Classificação por ângulo espectral, deixando uma amostra de fora (LOSO).

| Sensor | Acerto balanceado, vizinho mais próximo | Pela média da classe |
|---|---|---|
| RGB | 29 % | 30 % |
| RGB + NIR | 40 % | 24 % |
| Multiespectral VNIR–SWIR | 35 % | 40 % |
| Hiperespectral | 50 % | 57 % |

**O que limita a triagem:**

- Com 7 classes, o acaso daria 14 %.
- A madeira acerta em todos os sensores. O cobre não acerta em nenhum.
- Os três cobres são um limpo (reflectância crescente), um escurecido e um com pátina (mais refletivo no azul).
- A luz penetra num metal só algumas dezenas de nanômetros (λ/4πk), então o espectro mede a superfície da peça, não o metal.
- Sem ruído, o hiperespectral dá 49 %, igual ao valor com ruído. O limite está na variação entre peças, não no sensor.

---

## 5. Limites

- **#074:**
  - Atores alertas e expressões encenadas.
  - Taxa de quadros suposta.
  - Sem gabarito de piscada quadro a quadro.
  - Mede falso alarme, não sensibilidade à fadiga.
- **#071:**
  - Localização perfeita e mAP com caixas anotadas, não o mAP de um detector.
  - O escurecimento sintético não acrescenta o ruído de câmera do escuro.
  - Fotos de banco de imagens.
- **#078:**
  - Poucas amostras por classe, e materiais envelhecidos de telhado e construção, não sucata limpa.
  - Sensores aproximados.
