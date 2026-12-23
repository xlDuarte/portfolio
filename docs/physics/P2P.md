# Do pedido ao pagamento: o processo de compras de uma fabricante de tintas

Fase 9v do [plano científico](../PLANO-CIENTIFICO.md): projeto #006.

**Página:** [/cases/006/](https://gabriel-automotive-industrial-lab.vercel.app/cases/006/).

**Dados:** BPI Challenge 2019 (van Dongen, 4TU.ResearchData, CC BY 4.0), log de eventos de uma multinacional de tintas e revestimentos com operação na Holanda.

- **Conteúdo:** 251.734 itens de 76.349 documentos de compra, 1.595.923 eventos e 42 atividades.
- **Cópia usada:** arquivo XES oficial (729 MB), fixado em [`data/bpi2019/manifest.json`](../../data/bpi2019/manifest.json) por SHA-256. O MD5 é igual ao publicado, e as contagens são iguais às da descrição.
- **Anonimização, feita pelos autores:** empresas, fornecedores e usuários são códigos; os valores foram multiplicados por um fator não divulgado.

**Código:** [`p2p/log.py`](../../p2p/log.py) (leitura do XES) e [`p2p/process.py`](../../p2p/process.py) (medidas).

**Como gerar os dados do site:** `scripts/fetch_bpi2019.py` e `scripts/build_p2p_9v.py`.

**Testes:** `python -m unittest tests.test_p2p_9v`.

## Medida

| Item | Definição |
|---|---|
| Amostra | 234.245 itens criados em 2018, com conferência de três vias e valor positivo |
| Etapas | Primeiro recebimento, primeira fatura registrada e primeiro pagamento, contados da criação do item |
| Censura | Item em aberto: 2019-01-17. Item apagado: data em que foi apagado |
| Fatura antes do pedido | Data da fatura do fornecedor mais de um dia antes da data do pedido (o log só traz o dia da fatura) |
| Mesma pessoa | Usuário humano que criou o item e lançou o primeiro recebimento |
| Espera do pagamento | Dias entre a primeira fatura (até setembro) e o pagamento; efeitos fixos de fornecedor e de mês, erros agrupados por fornecedor |
| Componentes de variância | Correlação intraclasse de log(1 + dias até o recebimento), um agrupamento por vez |
| Atraso | Recebimento mais de 30 dias depois do pedido, ou ainda não recebido. O log não traz a data prometida |
| Histórico do fornecedor | Só itens cujo resultado já era conhecido na data do pedido, puxado para a média geral com peso de 20 itens |
| Modelo | Logística e árvores com gradiente; ajuste em fevereiro–junho, teste em agosto–novembro de 2018; IC por reamostragem de fornecedores |

## Resultados

- **Prazos (mediana):** 10 dias até o recebimento, 26 até a fatura e 84 até o pagamento. 14 % não chegam em 30 dias.
- **Por área:** recebimento em 6 dias em vendas, 14 em embalagens e 65 em dióxido de titânio.
- **Variantes:** 11.973 sequências de atividades no log completo; 9.030 aparecem uma vez, e as 5 mais comuns cobrem 45 % dos itens.
- **Exceções:**

  | Exceção | Itens | Parte |
  |---|---|---|
  | Mesma pessoa pediu e recebeu | 5.072 | 2,17 % |
  | Fatura anterior ao pedido | 2.940 | 1,26 % |
  | Pago sem recebimento | 566 | 0,24 % |
  | Pago antes do recebimento | 89 | 0,04 % |

- **Espera do pagamento:** fatura registrada antes do recebimento soma 5,4 dias [2,6; 8,2] (15 na comparação simples de medianas). Mudança de preço ou de quantidade não se distingue de zero.
- **Variância do prazo:** pedido 89 %, fornecedor 65 %, comprador 55 %, área 30 %. As partes se sobrepõem.
- **Previsão de atraso:**

  | Modelo | AUC [IC 95 %] | Brier |
  |---|---|---|
  | Só o histórico do fornecedor | 0,891 [0,833; 0,929] | 0,068 |
  | Logística | 0,893 [0,855; 0,924] | 0,066 |
  | Árvores | 0,902 [0,866; 0,930] | 0,066 |

  Nenhum ganho sobre o histórico se distingue de zero. Nos 288 itens de fornecedores sem histórico, a AUC da logística é 0,50.

## Limites

- A economia negociada, objetivo do projeto original, não pode ser medida: o log não tem cotação nem preço de referência.
- As exceções são sinais para auditoria, não prova de irregularidade. Um mesmo código de usuário pode ser uma conta compartilhada.
- É uma empresa e um ano. Os efeitos sobre o pagamento são associações.
