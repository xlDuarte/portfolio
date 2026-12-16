# Estimativa de CAPEX por classe de referência com contratos reais de obras

Fase 9o do [plano científico](../PLANO-CIENTIFICO.md): projeto #021.

**Página:** [/cases/021/](https://gabriel-automotive-industrial-lab.vercel.app/cases/021/).

**Dados:** ações de contrato do Departamento do Interior dos EUA no USAspending (domínio público). É a cópia fixada e conferida do #089 (`data/hf/usaspending-interior.json`).

**Recorte:**

- grupos de produto ou serviço Y (construção de estruturas) e Z (manutenção, reforma e reparo de imóveis);
- assinatura nos anos fiscais 2016–2021;
- valor assinado de US$ 150 mil ou mais.

São 3.579 contratos, com US$ 4,58 bilhões assinados: 1.156 de construção e 2.423 de reforma.

**Código:** [`capex/reference.py`](../../capex/reference.py) reúne:

- montagem dos contratos e do crescimento por prazo;
- acréscimos e seus intervalos;
- perda quantílica;
- simulação de programa;
- classes de porte.

**Como gerar os dados do site:** `scripts/build_capex_9o.py`, que leva cerca de 4 s.

**Testes:** `python -m unittest tests.test_capex_9o`.

## Medida

No FPDS, `base_and_all_options_value` de cada ação de contrato é a mudança que ela provoca no valor com todas as opções. A soma das ações reproduz o valor potencial final do contrato quando ele está preenchido. Assim:

- o valor assinado é o da ação inicial (modificação 0);
- o valor numa data é a soma até ela;
- o crescimento em H anos é o valor na data da assinatura + H anos dividido pelo valor assinado.

O horizonte de 4 anos é o mesmo para todos os anos de assinatura. Isso evita descartar contratos ainda abertos e o viés de olhar só os encerrados. O crescimento inclui opções exercidas e mudanças de escopo; é crescimento do contrato, não só erro de estimativa.

## Resultados

**Crescimento em 4 anos:**

| Medida | Valor |
|---|---|
| P50 | +2,0 % |
| P80 | +12,7 % |
| P90 | +23,4 % |
| P95 | +38,1 % |
| Média por contrato | +7,3 % |
| Média ponderada pelo valor | +10,4 % |

- **Sem acréscimo:** 34 % dos contratos.
- **Acréscimos grandes:** 25 % crescem mais de 10 % e 9 % mais de 25 %.
- **Momento do acréscimo:** do crescimento de 4 anos, 40 % já aparece no 1º ano e 75 % até o 2º.
- **Porte:** obras maiores crescem mais (Spearman 0,22 entre valor assinado e crescimento).

**Classe de referência fora do tempo** (Flyvbjerg, 2006). Acréscimos calculados com 1.620 contratos de 2016–2018 e testados em 1.959 de 2019–2021:

| Orçamento | Acréscimo [IC 95 %] | Cobertura em 2019–2021 [IC] |
|---|---|---|
| P50 | +2,0 % [1,5; 2,5] | 49,9 % [47,7; 52,1] |
| P80 | +13,1 % [11,5; 14,7] | 81,1 % [79,3; 82,7] |
| P90 | +24,5 % [21,8; 27,2] | 91,4 % [90,1; 92,6] |

**Por porte** (quartis do valor assinado em 2016–2018):

| Quartil | Cobertura do P80 único | Cobertura do P80 do próprio quartil |
|---|---|---|
| Quartil de cima (> US$ 749 mil) | 74 % | 84 % (P80 do quartil = +18 %) |
| Quartil de baixo | 86 % | 79 % |

Com o P80 do próprio quartil, todos os quartis ficam entre 79 % e 84 %. A perda quantílica média melhora pouco (0,0006, IC de −0,0000 a 0,0012); o que melhora é onde o erro cai.

**Programa:** cada contrato de 2019–2021 recebe um crescimento sorteado da classe de 2016–2018, em 4.000 sorteios.

| Simulação | P80 do total | Posição do real (+10,0 %) |
|---|---|---|
| Sorteio da classe inteira | +9,6 % | percentil 84 |
| Sorteio dentro do mesmo quartil de porte | +12,2 % | percentil 40 |
| P80 de um contrato isolado | +13,1 % | — |

A diversificação economiza pouco quando o risco cresce com o tamanho das obras.

**Prazo** (assinados em 2016–2019, prazo inicial de 30 dias ou mais):

- 68 % terminaram depois do prazo assinado.
- Prazo final sobre o assinado: mediana 1,37 e P80 2,4.
- Os prorrogados cresceram +4,0 % no valor na mediana; os que terminaram no prazo, 0 %.

## Limites

- **Valor contratado, não custo da obra:** projeto, fiscalização e outros contratos ficam de fora.
- **Preço fixo:** em contrato de preço fixo, parte do risco fica com o construtor e não aparece aqui.
- **Sorteios independentes:** choques comuns, como inflação de materiais, deixariam a cauda do programa mais pesada.
- **Classe de referência estreita:** um único órgão federal americano. Para outro dono de obra, o método se transfere; os números precisam da própria classe de referência.
