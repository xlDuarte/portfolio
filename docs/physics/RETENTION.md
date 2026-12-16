# Retenção de contas B2B: ponte de receita, silêncio e risco de parada

Fase 9k do [plano científico](../PLANO-CIENTIFICO.md): projeto #095.

**Página:** [/cases/advanced/095/](https://gabriel-automotive-industrial-lab.vercel.app/cases/advanced/095/).

**Dados:** as faturas limpas do Online Retail II (Chen, UCI nº 502, CC BY 4.0), versionadas em `data/online-retail/invoices.csv.gz` e conferidas em `data/online-retail/manifest.json`. São as mesmas das fases 9a e 9h. Os clientes são lojistas que compram no atacado de um fornecedor britânico de presentes. É uma carteira B2B recorrente sem contrato assinado.

**Código:** [`customers/retention.py`](../../customers/retention.py) reúne:

- janelas por conta;
- ponte de receita e bootstrap de contas;
- cortes de referência (landmarks) e taxa de retorno com bootstrap por conta;
- coorte de risco com rótulo de parada;
- probabilidade de zero compras do MBG/NBD;
- tabela de cobertura (paradas e receita).

**Como gerar os dados do site:** `python scripts/build_retention_9k.py` (cerca de 5 s).

**Testes:** `python -m unittest tests.test_retention_9k`.

## Ponte de receita

**População:** contas com compra entre 1/12/2009 e 30/11/2010. A ponte compara esse ano com 1/12/2010 a 30/11/2011, a mesma estação. A receita é a bruta das faturas, sem descontar notas de crédito; a provisão de devoluções está no #088.

**Definições.** Para cada conta, B é a receita do primeiro ano e N a do segundo. As somas abaixo são divididas pela soma de B.

| Componente | Definição |
|---|---|
| Churn | B das contas com N = 0 |
| Contração | B − N das contas com 0 < N < B |
| Expansão | N − B das contas com N > B |
| GRR | 1 − churn − contração |
| NRR | soma de N / soma de B = GRR + expansão |

**Intervalos:** 1.000 reamostragens de contas (500 por quartil).

**Resultado.**

| Medida | Valor | IC 95 % |
|---|---|---|
| Contas | 4.239 | |
| Contas que pararam | 36,1 % | [34,8; 37,5] |
| Churn | 12,6 % | [10,8; 15,1] |
| Contração | 25,4 % | [22,6; 28,5] |
| Expansão | 19,4 % | [14,7; 26,3] |
| GRR | 61,9 % | [58,2; 65,5] |
| NRR | 81,3 % | [75,1; 88,2] |

**Leitura:**

- A contração custou cerca de duas vezes o churn.
- O quartil de contas maiores tem 78 % da receita e só 11 % de contas que pararam.
- No quartil menor, 63 % das contas pararam, mas o NRR dele passa de 100 % (IC largo) porque as contas que ficaram cresceram.

**Sazonalidade:** em semestres seguidos, o NRR vai de 102 % a 58 % e a 117 %. A variação vem do Natal, não de mudança na base. Por isso a página só usa como resultado a comparação ano contra ano.

## Quando uma conta silenciosa está perdida

**Cortes de referência:** o primeiro dia de cada mês, de jun/2010 a jun/2011 (13 cortes). Em cada corte entram as contas com pelo menos 2 dias de compra antes dele. Para cada uma se registram:

- o silêncio, em dias desde a última compra;
- se ela comprou de novo nos 182 dias seguintes.

São 32.380 pares de conta e corte, de 3.302 contas. A mesma conta aparece em vários cortes, então os intervalos reamostram contas inteiras (500 réplicas). Faixas com menos de 30 pares não são publicadas.

**Frequentes:** contas com 6 ou mais dias de compra no ano anterior ao corte.

**Regras de inatividade.** Para cada limite de dias:

- a parcela das contas que a regra marca;
- a parcela das marcadas que voltou em 6 meses (falsa perda);
- das contas que não voltaram, a parcela que a regra marcou.

| Regra | Contas marcadas | Marcadas que voltaram | Idem, só frequentes | Das que não voltaram, marcadas |
|---|---|---|---|---|
| 60 dias | 48 % | 53 % | 73 % | 68 % |
| 90 dias | 35 % | 48 % | 62 % | 55 % |
| 180 dias | 13 % | 38 % | 33 % | 24 % |
| 270 dias | 4 % | 26 % | 25 % | 9 % |

**Limite:** a volta só é observada em 6 meses. Quem volta depois conta como perdido, então a parcela que volta é um piso.

## Risco de parada

**Coorte:** contas com pelo menos 2 faturas nos 182 dias antes do corte.

**Parada:** nenhuma fatura nos 182 dias seguintes.

**Treino e teste:** treino em 1/6/2010 (1.482 contas, 15,5 % de paradas) e teste em 1/6/2011 (1.377 contas, 15,8 %). Os dois cortes caem na mesma estação.

**Variáveis**, todas calculadas só na janela de 182 dias para terem o mesmo sentido nos dois anos:

- log(1 + recência);
- log do número de faturas;
- log da receita;
- tendência: log(1 + receita do trimestre recente) − log(1 + receita do trimestre anterior);
- log das linhas por fatura;
- cliente do Reino Unido.

**Modelos:**

- regressões logísticas (recência, RFM e completa), padronizadas pela média e pelo desvio do treino;
- árvores com gradiente (profundidade 3, 300 iterações, taxa 0,05);
- MBG/NBD, com três variantes descritas abaixo.

**MBG/NBD.** A probabilidade de nenhuma compra em (T, T + t] é

P₀ = 1 − P(ativa) + P(ativa) · ((α + T)/(α + T + t))^(r + x).

Uma conta ativa só pode sair logo depois de uma compra. Então zero compras significa que ela já tinha saído, ou que continuou ativa sem nenhum evento de Poisson, com a taxa a posteriori Gama(r + x, α + T). O modelo não usa o rótulo, o que permite reajustá-lo na data do escore com as compras anteriores a ela. As três variantes:

- **Parâmetros de jun/2010:** com só 6 meses de dados, a saída não é identificável. O ajuste leva b a cerca de 2 × 10¹² e a P(ativa) a ≈ 1.
- **Reajustado em jun/2011 com o histórico completo:** 4.908 contas vistas até a data.
- **Reajustado em jun/2011 só com a janela de 6 meses:** separa o ganho de histórico do ganho de modelo.

**Métricas:**

- AUC com IC de DeLong e diferença pareada contra a logística completa;
- Brier;
- intercepto de calibração com inclinação fixa e inclinação da recalibração logística;
- parcela das paradas nos 20 % de maior risco.

**Resultado em 2011:**

| Modelo | AUC [IC 95 %] | Diferença para a completa [IC] | Previsto | Intercepto / inclinação |
|---|---|---|---|---|
| Logística: recência | 0,664 [0,621; 0,706] | −0,087 [−0,124; −0,049] | 15,0 % | +0,06 / 1,10 |
| Logística: RFM | 0,738 [0,704; 0,771] | −0,013 [−0,024; −0,001] | 15,2 % | +0,05 / 1,22 |
| Logística: completa | 0,750 [0,717; 0,783] | referência | 15,4 % | +0,03 / 1,24 |
| Árvores com gradiente | 0,721 [0,686; 0,755] | −0,029 [−0,061; +0,002] | 15,5 % | +0,02 / 0,72 |
| MBG/NBD, parâmetros de 2010 | 0,763 [0,728; 0,798] | +0,013 [−0,022; +0,048] | 12,3 % | +0,33 / 0,71 |
| MBG/NBD reajustado, histórico completo | 0,808 [0,778; 0,838] | +0,058 [+0,027; +0,089] | 17,0 % | −0,10 / 1,33 |
| MBG/NBD reajustado, só 6 meses | 0,739 [0,705; 0,772] | −0,012 [−0,042; +0,019] | 19,4 % | −0,28 / 0,93 |

A taxa observada de paradas em 2011 é 15,8 %.

**Leitura:** o ganho do MBG/NBD vem do histórico mais longo, não da forma do modelo. Com só a janela de 6 meses, ele empata com a logística.

**Ordem de contato.** Nos 20 % primeiros da lista:

| Ordenar por | Paradas cobertas | Receita das paradas coberta |
|---|---|---|
| Risco de parada | 46 % | 21 % |
| Receita da janela | 7 % | 42 % |
| Risco × receita | 24 % | 55 % |

## Limites

- **O que um modelo de parada não vê:** a contração custa mais que o churn. A base não tem motivo de saída, contato comercial nem preço.
- **O que o escore faz:** ordena contas para atenção. Ele não mede o efeito de uma ação de retenção, porque isso exigiria um experimento.
- **Unidade de cliente:** o identificador é o código de cliente da planilha. Uma rede com várias lojas pode aparecer como contas separadas.
- **Receita com devoluções:** as devoluções (#088) reduziriam a receita das contas que mais devolvem. A ponte usa receita bruta.
