# Materiais e visão física com dados reais

Fase 6a do [plano científico](../PLANO-CIENTIFICO.md). Projetos #080, #076 e #105. A fase 6b (#073, #075, #078, #071, #072, #074, #077, #079, #103) fica para PRs próprios.

| Projeto | Dados | Página |
|---|---|---|
| #080 Metalografia | 961 micrografias de MEV de aço de ultra-alto carbono (UHCSDB, CC BY 3.0 US), não versionadas pelo tamanho | [/cases/vision/080/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/080/) |
| #076 Defeitos de superfície | 1.800 imagens do banco NEU (pesquisa, sem licença de redistribuição), não versionadas | [/cases/vision/076/](https://gabriel-automotive-industrial-lab.vercel.app/cases/vision/076/) |
| #105 Raio-X de fundidos | Simulação física com o coeficiente de atenuação do alumínio do NIST | [/cases/motorsport/105/](https://gabriel-automotive-industrial-lab.vercel.app/cases/motorsport/105/) |

Código: [`materials/images.py`](../../materials/images.py) (operadores em NumPy/SciPy), [`microstructure.py`](../../materials/microstructure.py), [`surface.py`](../../materials/surface.py), [`radiography.py`](../../materials/radiography.py). Dados do site: `python scripts/fetch_git_dataset.py uhcs`, `... neu` e `python scripts/build_materials_6a.py` (≈ 6 min) → `site/data/materials-6a.json` e duas micrografias anotadas em `site/assets/uhcs/`. Testes: `python -m unittest tests.test_materials_6a`.

---

## 1. Procedência

**UHCSDB.** DeCost, Hecht, Francis, Webler, Picard e Holm (2017), *Integrating Materials and Manufacturing Innovation* 6:197–205, CC BY 3.0 US. O repositório original (hdl:11256/940) e o site uhcsdb.materials.cmu.edu não respondem. Os arquivos vêm do espelho `rydia001/UHCS_micrographs_mirror` no GitHub, commit `e2be912` (Zenodo 10.5281/zenodo.23050463), recuperado do Internet Archive pelo autor do espelho. Cada micrografia e o `metadata.csv` conferem com o SHA-256 do manifesto do espelho; o `README.md` do espelho mudou depois do manifesto e não é usado. A conferência é de integridade, não de origem. São 961 imagens de 43 amostras; 158 sem amostra identificada; cinco aumentos principais.

**NEU.** Song e Yan (2013), *Applied Surface Science* 285:858–864. São 1.800 imagens de 200 × 200 pixels, 300 por classe, do espelho `aviralchharia/Surface-Defect-Detection-in-Hot-Rolled-Steel-Strips`, commit `2a1e01d`. O manifesto guarda o SHA-256 da lista ordenada `<caminho>\t<sha256>` de todos os arquivos. A divisão train/valid/test do espelho (276/12/12 por classe) não é usada.

**NIST.** μ/ρ do alumínio a 100 keV = 0,1704 cm²/g (Hubbell e Seltzer, NIST SRD 126), densidade 2,70 g/cm³: μ = 0,460 cm⁻¹.

---

## 2. #080 — classificação sem vazamento

Descritores: 34 números por imagem em escala física comum (reamostrada para 0,2 µm/px quando mais fina): LBP uniforme invariante à rotação em raios 1, 2 e 4, fração de partículas claras, dois gradientes e o log da escala. Classificador: regressão logística padronizada, 5 dobras, 798 imagens com amostra identificada.

| Divisão | Acerto | Acerto balanceado |
|---|---|---|
| Por imagem (estratificada) | 85,7 % | 61,9 % |
| Por amostra (GroupKFold) | 77,3 % | 46,4 % |

Por classe, dividindo por amostra: rede de carbonetos 98 % (31 amostras), esferoidita 92 % (32), perlita 80 % (9), esferoidita + Widmanstätten 29 % (23), perlita + esferoidita 18 % (6), martensita 8 % (2), perlita + Widmanstätten 0 % (5).

## 3. #080 — coalescimento: medição inconclusiva

Esferoidita, elétrons secundários, um único aumento (barra de 10 µm, 0,097 µm/px), 151 imagens com recozimento registrado. Segmentação: imagem menos fundo gaussiano de 8 µm, suavização de 0,1 µm, limiar na média + k desvios, abertura, preenchimento de buracos; raio ponderado por área. O expoente de log r × log t a 800 °C e 970 °C vai de −0,14 a 0,11 nas 10 variantes (k de 0,5 a 1,5, com e sem preenchimento). A teoria LSW prevê 1/3.

Diagnóstico: em elétrons secundários, a partícula grande é clara só na borda virada para o detector e cinza por dentro. A segmentação por intensidade mede bordas, o raio satura, e o expoente muda de sinal com o limiar. Além disso, o banco tem quase sempre uma amostra por condição e resfriamentos diferentes. Estas imagens, segmentadas assim, não testam a lei de t^(1/3); o teste pediria elétrons retroespalhados ou máscaras anotadas. O plano previa tamanho de grão ASTM E112 e Hall–Petch, mas os contornos de grão não aparecem nessas micrografias de aço esferoidizado.

## 4. #076 — descritores físicos de defeitos

Onze descritores: Frangi (β = 0,5, escalas de 1 a 4 px) para linhas escuras e claras (média, percentil 99, área acima de 0,2), determinante da Hessiana em σ = 2,5 restrito a poros escuros (média, percentil 99), coerência do tensor de estrutura, contraste local e em escala grossa.

| Descritores | Números | Aleatória (5 dobras) | Bloco (treino 1–240, teste 241–300) |
|---|---|---|---|
| Físicos | 11 | 94,9 % | 97,8 % |
| Textura (LBP) | 30 | 97,9 % | 97,5 % |
| Os dois | 41 | 99,4 % | 99,7 % |
| Histograma de cinza bruto (atalho) | 18 | 71,2 % | 55,3 % |

O histograma sozinho fica bem acima do acaso (16,7 %), um sinal de assinatura de aquisição por classe, e perde força na divisão por bloco; os descritores de forma não. Por importância de permutação, os descritores mais usados são a coerência direcional, a média do Frangi escuro, o contraste local e a resposta a poros. A resposta a poros não separa os pites: é mais alta no craquelado e na carepa.

## 5. #105 — POD radiográfica por simulação física

Placa de alumínio de 20 mm, 100 keV monoenergético, pixel de 0,1 mm, 20.000 fótons incidentes por pixel, espalhamento de 30 % do primário, borrão gaussiano de 1,5 px, ruído de Poisson. Detector: fundo local subtraído, filtro casado ao borrão, limiar em 2.000 janelas sem defeito para 1 chamada falsa a cada 100. POD log-logística de acerto/erro (MIL-HDBK-1823A) em 1.500 janelas por cenário; a90/95 por bootstrap paramétrico (300 reajustes).

| Cenário | a50 | a90 | a90/95 |
|---|---|---|---|
| Referência | 0,41 mm | 0,59 mm | 0,62 mm |
| Dose 4× | 0,32 | 0,43 | 0,45 |
| Parede de 40 mm | 0,48 | 0,71 | 0,75 |
| Borrão 2× | 0,51 | 0,72 | 0,75 |
| Espalhamento = primário | 0,46 | 0,65 | 0,69 |

O a90 cai com a dose com expoente −0,21 (de 5.000 a 160.000 fótons), perto do −1/4 do modelo de Rose para poros maiores que o borrão.

---

## 6. Limites

- #080: dados de uma liga e de um laboratório; poucas amostras em várias classes; o coalescimento não foi medido com validade (seção 3).
- #076: um defeito por imagem e só rótulos de classe; o banco é fácil para métodos modernos; as imagens não podem ser exibidas.
- #105: sem radiografias reais; feixe monoenergético (sem endurecimento), espalhamento uniforme, detector que olha no ponto certo. A curva é otimista em relação a um ensaio real.
