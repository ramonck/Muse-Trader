# Fundos/Topos — estratégia de viradas no BTC 15m

Estratégia em desenho/validação visual (ainda **não** é a estratégia em
produção e **não** deve ser backtestada antes da lógica ser aprovada no
gráfico). Este repositório existe para resolver **um problema aberto de
desenho** (abaixo), mantendo intacto tudo o que já foi aprovado.

## A ideia

Operar as viradas da linha de fechamento nos fundos e topos do preço:

- **FUNDO**: candle com o menor low dos últimos 6 candles; confirmação =
  primeiro candle que fecha **acima da máxima** do candle do fundo, sem
  fazer low menor → **LONG**.
- **TOPO**: espelho → **SHORT**.
- **Swing mínimo de 0,5%** entre o extremo atual e o extremo oposto
  anterior (filtra o gira-gira de ranges mortos).
- Sistema **sempre posicionado**: vira a mão na confirmação oposta.
- Saída **somente** na virada oposta ou no **stop de emergência de 2%**.
  Sem breakeven/trailing (versões com trailing cortavam as pernas boas
  no meio: o long do pump de 22/12 saía em +2,74% em vez de +7,11%).

Dados: candles **BTCUSDT 15m da Aster** (API pública, sem chave).
O gráfico de referência do operador é Binance/TradingView — divergências
pequenas de candle existem e são esperadas.

## Arquivos

- `strategy_v5.py` — a estratégia atual (v5). Baixa os candles, simula
  22–23/12/2026 e desenha `chart_v5.png` com entradas/saídas.
- `evaluate_variants.py` — pontua variantes de **confirmação** contra os
  pontos marcados pelo operador no gráfico (ground truth, ±45 min).
- `chart_v5.png` — o gráfico atual da v5.
- `data/btcusdt_15m_aster.csv` — snapshot dos candles (14–23/12/2026)
  para reproduzir offline.

## Ground truth: pontos marcados pelo operador

| Dia | Hora (BRT) | Lado | Contexto |
|---|---|---|---|
| 22/12 | ~01:00 | SHORT | topo 45,85k após rali da noite |
| 22/12 | ~03:00 | LONG | fundo 44,85k |
| 22/12 | ~15:15 | LONG | base do pump (dia inteiro lateral em 45,0–45,5k) |
| 22/12 | ~19:15 | SHORT | topo do pump (pavio 49,6k) |
| 23/12 | ~00:30 | LONG | fundo 46,94k |
| 23/12 | ~01:30 | SHORT | topo 47,35k |
| 23/12 | ~02:30 | LONG | fundo 46,96k |
| 23/12 | ~04:45 | SHORT | topo 47,47k |
| 23/12 | ~09:30 | SHORT | topo 47,39k |
| 23/12 | ~12:30 | LONG | fundo do V 46,11k |

**Proibido**: short no meio da subida vertical do pump de 22/12
(~17:00 e ~18:30). A v5 não comete esse erro; variantes rápidas cometem.

## O problema aberto

A v5 acerta as pernas grandes (long do pump **+7,11%** no preço, short
do topo **+1,91%**, short de 23/12 09:45 **+1,20%**) e pontua **8/10**
nas marcações. Restam dois problemas:

1. **Madrugada de 23/12 (00:00–06:00) invertida.** Os swings são de
   0,5–0,9% num range de 0,9%. A confirmação da v5 (fechar além da faixa
   inteira do candle do extremo) consome o swing inteiro: ela shorta às
   00:15 **no fundo**, compra às 01:30 **no topo**, shorta às 02:00 na
   subida. Agravante concreto: após o fundo das 00:15 (low 46.936), o
   preço ficou 4 candles entre 47.000–47.030 — nenhum fechamento
   confirma virada antes do topo seguinte.
2. **Gira-gira no meio-dia de 22/12 (06:30–14:00).** Quatro viradas
   miúdas somando −2,16% no preço, em swings que acontecem no **meio**
   da banda (a linha colada no centro), enquanto os swings aprovados
   acontecem nas **bordas**. Amplitude não separa os dois grupos
   (0,87% nos ruins vs 0,82–0,87% nos bons da madrugada).

## O que já foi tentado (não repetir sem ideia nova)

Pontuação contra as marcações (`evaluate_variants.py`), base v5 idêntica,
mudando **só** a confirmação:

| Confirmação | Marcas | Shorts proibidos | Soma 2d (preço) |
|---|---|---|---|
| A — faixa inteira (v5) | **8/10** | 0 | **+10,05%** |
| B — meio do candle do extremo | 5/10 | 0 | +10,58% |
| C — fechamento do candle do extremo (repique) | 6/10 | **1 (17:00, stopado)** | ~0% |
| D — primeiro repique vs fechamento anterior | 6/10 | **1** | +0,68% |

Outras linhas já descartadas:

- **Fractal puro da linha** (dist = (close − centro da banda)/close;
  virada de 1 candle): acerta a madrugada 5/5, mas gera ~35 viradas em
  2 dias e shorta o pump duas vezes (dois stops de −2%).
- **Zonas de extremo relativo (janela 6h) + hook da linha**: perdia os
  pontos miúdos da madrugada (extremos rasos demais para os percentis).
- **Trailing/breakeven**: corta as pernas boas (ver acima).

## Restrições do projeto (importantes)

- **Mudanças cirúrgicas**: a v5 é a base aprovada ("quase lá"). Ajustar
  **somente** o pedaço problemático, mantendo o restante idêntico —
  reescrever a lógica inteira já regrediu o resultado duas vezes.
- **Validação primeiro no gráfico** de 22–23/12/2026 contra as
  marcações acima. Backtest longo só depois da lógica aprovada.
- Qualquer solução precisa continuar **sem shortar a vertical** do
  pump e **sem trailing** nas saídas.

## Como rodar

```bash
pip install matplotlib
python3 strategy_v5.py          # imprime os trades e gera chart_v5.png
python3 evaluate_variants.py    # pontua as 4 confirmacoes conhecidas
python3 evaluate_variants.py A  # detalha os trades de uma variante
```
