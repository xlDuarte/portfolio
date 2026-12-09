# Prazo de entrega prometido com limites conformes, com pedidos reais da Olist

Fase 9g do [plano científico](../PLANO-CIENTIFICO.md): projeto #030.

**Página:** [/cases/030/](https://gabriel-automotive-industrial-lab.vercel.app/cases/030/).

**Dados:** 99.441 pedidos da Olist (2016–2018, CC BY-NC-SA 4.0), pelo manifesto `data/hf/olist.json`, que já servia às fases 7 e 8. Os arquivos só são baixados; o site publica agregados.

**Código:**

- [`eta/orders.py`](../../eta/orders.py): tabela de pedidos, variáveis conhecidas na compra e histórico do vendedor sem vazamento.
- [`eta/conformal.py`](../../eta/conformal.py): limite conforme unilateral fixo, por região (Mondrian), em janela móvel e adaptativo (ACI) com rótulos que chegam na entrega, além da fronteira de pontualidade contra prazo com bootstrap por semana.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch olist`
2. `python scripts/build_eta_9g.py` (cerca de 30 s)

O resultado vai para `site/data/eta-9g.json`. **Testes:** `python -m unittest tests.test_eta_9g`. Os testes que leem os CSVs da Olist são pulados quando os arquivos não estão baixados.

## Procedência e qualidade

A procedência está em `data/hf/olist.json`: espelho `bulutttt/olist-raw-data` @ `5acf1f3`, conferido arquivo a arquivo com `aviahYadler/Olist_Ecommerce_Dataset`.

| Etapa | Pedidos |
|---|---|
| Pedidos | 99.441 |
| Entregues com data de entrega | 96.470 |
| De um único vendedor | 95.195 |
| Treino (compras de 2017) | 42.948 |
| Calibração (jan–fev de 2018) | 13.472 |
| Teste (mar–ago de 2018) | 38.511 |

- **Censura:** 1,4 % dos pedidos comprados no teste ainda estavam em aberto (enviado, faturado, em processamento) quando a base termina, em 17/10/2018. Ficam de fora; como são os mais demorados, a cobertura dos meses finais fica levemente otimista.
- **Data da Olist:** é uma data de calendário. Conta como cumprida se a entrega ocorre até o fim daquele dia, então o prazo da Olist em dias vai da compra até a meia-noite seguinte à data prometida.
- **Peso e volume** do pedido são somas sobre os itens; produto sem medida conta como zero.

## Modelo

- **Algoritmo:** boosting por histograma com perda quantílica sobre log(1 + prazo), quantis de 50 % e 90 %, 400 árvores, taxa 0,05, semente 30.
- **Variáveis:** estado do cliente e do vendedor (categóricos), mesmo estado, itens, preço, frete, peso, volume, dia da semana, hora, prazo prometido pela Olist, e histórico do vendedor.
- **Histórico do vendedor:** média encolhida do log do prazo dos pedidos já entregues antes da compra, com `merge_asof` pela data de entrega e encolhimento k = 5 para a média do treino, mais a contagem por trás dela.
- **Erro da mediana:** 4,6 dias em média no teste. O quantil de 90 % cobre 90,2 % no teste e 82,1 % na calibração; janeiro e fevereiro foram meses lentos.

## Resultados

**Prazo da Olist no teste:** 92,9 % de entregas no prazo, com prazo médio de 22,8 dias. O pedido típico chega em 8,6 dias; a folga mediana é de 11,4 dias.

**Fronteira** (mesmo deslocamento constante para os dois, escolhido no próprio teste; compara a ordenação do risco, não uma regra pronta). Prazo médio do modelo menos o da Olist, para a mesma pontualidade, com bootstrap de 27 semanas de compra:

| Pontualidade | Diferença (dias) | IC 95 % |
|---|---|---|
| 85 % | −2,7 | [−3,4; −1,5] |
| 90 % | −2,5 | [−3,6; −1,2] |
| 92,9 % (Olist) | −1,6 | [−3,2; −1,0] |
| 95 % | −2,1 | [−3,1; −1,4] |
| 97 % | −2,1 | [−3,3; −1,0] |

**Limites conformes com alvo de 95 %:**

| Limite | Cobertura | Prazo médio (dias) | Pior mês |
|---|---|---|---|
| Fixo, calibrado em jan–fev | 97,9 % | 30,5 | março, 92,8 % |
| Fixo por região (Mondrian) | 97,9 % | 30,5 | março, 92,8 % |
| Janela móvel, 2.000 entregas mais recentes | 95,2 % | 26,8 | julho, 92,1 % |
| Adaptativo (ACI), passo 0,005 fixado antes | 94,9 % | 166,0 | março, 71,6 % |

- **Limite fixo:** herda a lentidão de jan–fev e promete demais quando o ritmo melhora.
- **Janela móvel:** acerta o alvo no total, mas cai para 83 % e 88 % nas compras da semana anterior à greve dos caminhoneiros de maio de 2018 e da semana em que ela começou. A coincidência é observada; a causa não é testada.
- **Comparação com a Olist na mesma meta:** mirando os 92,9 % da Olist, a janela móvel entrega 93,2 % com prazo médio de 24,2 dias, contra 22,8 da Olist. O ganho de ordenação da fronteira se perde na calibração online, porque o rótulo de um pedido só chega na entrega, de 1 a 3 semanas depois.
- **ACI com passo de 0,005 por pedido:** com cerca de 200 entregas por dia e rótulos atrasados, as falhas de março chegam em rajada. O nível cai até −6,4 e o limite vira o maior resíduo da calibração.
- **Sensibilidade, calculada depois de ver o resultado:** com passo 0,0005 e resíduos fixos, o ACI cobre 95,0 % com 25,4 dias. Em produção, esse passo teria de ser escolhido num período de validação separado.

**Por região:**

- **Data da Olist:** cumpre 85,7 % no Nordeste e 86,9 % no Norte, contra 93,6 % no Sudeste.
- **Cobertura:** a garantia conforme é marginal. Na janela móvel, o Norte fica em 94,3 %. Calibrar por região leva o Norte de 93,0 % para 95,1 % no limite fixo, mas a região tem só 616 pedidos no teste.

**Limites.** O prazo prometido também muda o comportamento do cliente e da operação; aqui ele é tratado só como previsão. Não há custo de atraso nem de venda perdida na base, então a taxa de pontualidade ideal não é escolhida.
