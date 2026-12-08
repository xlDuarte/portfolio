# Gestos por momentos de Hu e leitura de gravação por relevo

Fase 6d do [plano científico](../PLANO-CIENTIFICO.md), com os projetos #072 e #075. Com ela, a fase 6 fica completa.

| Projeto | Dados | Página |
|---|---|---|
| #072 HMI por gestos | 3.000 fotos reais da amostra de 384 px do HaGRID (CC BY-SA 4.0), sem versionamento | [/cases/vision/072/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/072/) |
| #075 OCR em punção | **Simulação física** (modelo lambertiano); não há base aberta de fotos de gravações com iluminação controlada | [/cases/vision/075/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/075/) |

**Código:** [`perception/gestures.py`](../../perception/gestures.py) e [`perception/relief.py`](../../perception/relief.py).

**Como gerar os dados do site:**

1. Baixe a amostra do HaGRID: `python scripts/fetch_hf.py fetch hagrid-sample` (1 GB).
2. Rode `python scripts/build_vision_6d.py` (cerca de 5 min). Ele gera `site/data/vision-6d.json` e a figura `site/assets/relief/relief-panels.png`.

**Testes:** `python -m unittest tests.test_vision_6d`.

---

## 1. Procedência

**HaGRID:**

- Autoria: Kapitanov et al., WACV 2024, sob CC BY-SA 4.0.
- A amostra `cj-mills/hagrid-sample-30k-384p` (commit `40b00da`) tem 31.833 fotos de 18 gestos, com a caixa da mão, o gesto e o usuário anonimizado.
- O SHA-256 do zip coincide com o oid LFS do Hub.
- Das fotos, 24.782 têm um único gesto; as demais mostram também mãos sem gesto.

**#075 não usa dados reais.** A busca não achou base aberta de fotos de gravações em metal com várias iluminações conhecidas. A página e o aviso de topo dizem isso, e as imagens são rotuladas como sintéticas.

---

## 2. #072: o que a invariância custa

**Amostra e segmentação:**

- Foram usados 10 gestos, entre eles 4 pares que só diferem pela orientação: polegar para cima e para baixo, paz e paz invertida, pare e pare invertido, dois dedos e dois dedos invertidos.
- São 300 fotos por gesto, sempre as primeiras pelo identificador da imagem.
- A silhueta sai do GrabCut, iniciado na caixa anotada. Em 1.012 das 3.000 fotos sobraram menos de 200 px de mão; essas ficaram de fora.
- Restaram 1.988 silhuetas de 1.410 usuários.

**Descritores comparados:**

- os sete momentos de Hu, em escala logarítmica;
- os sete momentos centrais normalizados η<sub>pq</sub> com p + q = 2 e 3, invariantes à escala mas não à rotação;
- os pixels da silhueta, recortada e reduzida a 16 × 16.

**Invariância, medida em silhuetas reais.** A medida é a distância padronizada entre a silhueta antes e depois da transformação, dividida pela distância típica entre mãos diferentes. Usa-se a mediana de 200 silhuetas.

| Transformação | Hu | η | Pixels |
|---|---|---|---|
| rotação 30° | 0,006 | 1,26 | 1,04 |
| rotação 90° | 0,000 | 3,06 | 1,12 |
| rotação 180° | 0,000 | 0,80 | 1,25 |
| escala 0,5× | 0,034 | 0,033 | 0,145 |
| rotação 45° + escala 0,25× | 0,068 | 1,84 | 1,21 |

**Classificação.** Regressão logística com validação cruzada em 5 grupos por usuário.

| Descritor | Acerto [IC 95 %] | Troca: polegar cima × baixo | Paz | Pare | Dois dedos |
|---|---|---|---|---|---|
| Hu | 51,7 % [49,4; 54,0] | 44 % | 51 % | 38 % | 46 % |
| η | 54,9 % [52,7; 57,2] | 4 % | 44 % | 38 % | 47 % |
| Pixels | 57,8 % [55,6; 60,1] | 5 % | 31 % | 24 % | 16 % |

A "troca" é a fração, entre as previsões que caem dentro do par, que acerta o gesto mas erra a orientação.

**Conclusões:**

- Uma mão de cabeça para baixo tem os mesmos momentos de Hu.
- No par polegar para cima e para baixo, o Hu acerta a orientação pouco mais que no cara ou coroa. Os momentos de terceira ordem, que trocam de sinal na meia volta, acertam em 96 % das vezes.
- O acerto absoluto é limitado pela segmentação automática, igual para os três descritores.

## 3. #075: estéreo fotométrico contra sujeira

**Modelo da simulação:**

- 36 caracteres de 48 × 48 px, com perfil de punção de 2,5 px de profundidade.
- Albedo = 0,55 × (1 + contraste × campo suave), limitado a [0,05; 1].
- Quatro luzes a 45° de elevação.
- Ruído gaussiano e sombras próprias.
- Leitura pelo gabarito com maior correlação cruzada normalizada.

**Verificação sem ruído:** o estéreo fotométrico recupera o albedo com erro de 8·10⁻¹⁶. A altura integrada por Frankot–Chellappa tem correlação de 0,9998 com a verdadeira.

**Caracteres lidos, por contraste das manchas de albedo:**

| Contraste | 0 | 0,2 | 0,4 | 0,6 | 0,8 |
|---|---|---|---|---|---|
| Uma luz, ruído 1 % | 100 % | 100 % | 90 % | 79 % | 58 % |
| Luz difusa, ruído 1 % | 100 % | 39 % | 15 % | 13 % | 6 % |
| Estéreo fotométrico, ruído 1 % | 100 % | 100 % | 100 % | 100 % | 100 % |
| Estéreo fotométrico, ruído 3 % | 100 % | 99 % | 74 % | 32 % | 19 % |

**Gravação rasa** (1 px de profundidade, contraste 0,4): uma luz lê 38 % dos caracteres e o estéreo lê 100 %.

**Física do limite:**

- Nas manchas escuras, o sinal é ρ, e o ruído das normais cresce como σ/ρ.
- Com 3 % de ruído e sujeira forte, a vantagem do estéreo some.

---

## 4. Limites

**#072:**

- A segmentação é automática e não supervisionada; um terço das fotos foi descartado.
- Os pares "invertidos" não são rotações rígidas da silhueta, porque o braço continua entrando por baixo.
- Uma HMI real usaria landmarks da mão.

**#075:**

- É uma simulação, sem fotos.
- A superfície é fosca: o modelo não tem brilho especular, interreflexão nem sombra projetada.
- Os caracteres são de fonte Hershey, não de punção industrial.
