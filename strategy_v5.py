"""Estrategia FUNDOS/TOPOS v5 - desenho atual (validacao visual, SEM backtest).

Regras:
- FUNDO: candle com menor low de 6 candles; confirmacao = primeiro candle
  que fecha ACIMA da maxima do candle do fundo, sem fazer low menor -> LONG.
- TOPO: candle com maior high de 6; confirmacao = primeiro candle que
  fecha ABAIXO da minima do candle do topo, sem fazer high maior -> SHORT.
- Swing minimo de 0,5% entre extremos opostos (filtra ranges mortos).
- Sistema sempre posicionado: vira a mao na confirmacao oposta.
- Saida somente na virada oposta ou no stop de emergencia de 2%.
  SEM breakeven/trailing (cortavam as pernas no meio).
- Dados: candles BTCUSDT 15m da Aster (API publica). O grafico de
  referencia do operador usa Binance; divergencias pequenas existem.
- Banda desenhada no grafico: EMA21(high)/EMA21(low) com suavizacao /11
  (a mesma da automacao); ela e apenas pano de fundo visual nesta versao.
"""
import json, urllib.request, datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")
URL = "https://fapi.asterdex.com/fapi/v3/klines?symbol=BTCUSDT&interval=15m&limit=1500"
rows = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
now_ms = int(datetime.datetime.now().timestamp() * 1000)
cut = (now_ms // 900000) * 900000
C = []
for r in rows:
    if r[6] + 1 <= cut:
        C.append(dict(t=datetime.datetime.fromtimestamp(r[0] / 1000, TZ),
                      o=float(r[1]), h=float(r[2]), l=float(r[3]), c=float(r[4])))
emah = emal = None
band = []
for c in C:
    emah = c["h"] if emah is None else emah + (c["h"] - emah) / 11
    emal = c["l"] if emal is None else emal + (c["l"] - emal) / 11
    band.append((emah, emal))

W = 6
MIN_SWING = 0.005
raw = []  # (idx, side, extreme_price)
bot_e = top_e = None
for i in range(W, len(C)):
    loW = min(C[j]["l"] for j in range(i - W + 1, i + 1))
    hiW = max(C[j]["h"] for j in range(i - W + 1, i + 1))
    if C[i]["l"] <= loW:
        bot_e = i
    elif bot_e is not None:
        if C[i]["l"] < C[bot_e]["l"]:
            bot_e = i
        elif C[i]["c"] > C[bot_e]["h"] and C[i]["l"] >= C[bot_e]["l"]:
            raw.append((i, 1, C[bot_e]["l"])); bot_e = None
        elif i - bot_e > 4:
            bot_e = None
    if C[i]["h"] >= hiW:
        top_e = i
    elif top_e is not None:
        if C[i]["h"] > C[top_e]["h"]:
            top_e = i
        elif C[i]["c"] < C[top_e]["l"] and C[i]["h"] <= C[top_e]["h"]:
            raw.append((i, -1, C[top_e]["h"])); top_e = None
        elif i - top_e > 4:
            top_e = None

signals = []
last_top = last_bot = None
for (i, s, xp) in raw:
    if s == 1:
        if last_top is None or xp <= last_top * (1 - MIN_SWING):
            signals.append((i, s))
        last_bot = xp
    else:
        if last_bot is None or xp >= last_bot * (1 + MIN_SWING):
            signals.append((i, s))
        last_top = xp
sig = dict(signals)

W0 = datetime.datetime(2026, 12, 21, 22, 0, tzinfo=TZ)
trades = []
pos = None
for i, c in enumerate(C):
    if c["t"] < W0:
        continue
    if pos:
        s = pos["side"]
        adv = c["l"] if s > 0 else c["h"]
        hit = (s > 0 and adv <= pos["stop"]) or (s < 0 and adv >= pos["stop"])
        if hit:
            trades.append((pos["idx"], pos["entry"], s, i, pos["stop"], "stop 2%"))
            pos = None
            continue
        if i in sig and sig[i] == -s:
            trades.append((pos["idx"], pos["entry"], s, i, c["c"], "virada"))
            pos = dict(side=-s, idx=i, entry=c["c"], stop=c["c"] * (1 + s * 0.02))
    if pos is None and i in sig:
        s = sig[i]
        pos = dict(side=s, idx=i, entry=c["c"], stop=c["c"] * (1 - s * 0.02))
if pos:
    trades.append((pos["idx"], pos["entry"], pos["side"], len(C) - 1, C[-1]["c"], "ABERTA"))

for (ei, ep, s, xi, xp, why) in trades:
    pnl = s * (xp / ep - 1) * 100
    print(f"{'LONG' if s>0 else 'SHORT'} {C[ei]['t']:%d/%m %H:%M} @ {ep:,.0f} -> {C[xi]['t']:%d/%m %H:%M} @ {xp:,.0f} | {pnl:+.2f}% preco | {why}".replace(",", "."))

plt.rcParams.update({"figure.facecolor": "#0b0e14", "axes.facecolor": "#0b0e14",
                     "text.color": "#d6deeb", "axes.edgecolor": "#2a3242",
                     "axes.labelcolor": "#d6deeb", "xtick.color": "#8a94a6",
                     "ytick.color": "#8a94a6", "font.size": 11})
fig, axes = plt.subplots(2, 1, figsize=(15, 11), gridspec_kw={"hspace": 0.30})
days = [("2026-12-21 22:00", "2026-12-22 23:59", "22/12/2026"),
        ("2026-12-23 00:00", "2026-12-23 23:59", "23/12/2026")]
def T(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
for d, (d0, d1, label) in enumerate(days):
    ax = axes[d]
    t0, t1 = T(d0), T(d1)
    idx = [i for i, c in enumerate(C) if t0 <= c["t"] <= t1]
    for j in range(len(idx) - 1):
        i0, i1 = idx[j], idx[j + 1]
        ax.plot([C[i0]["t"], C[i1]["t"]], [band[i0][0], band[i1][0]], color="#5a6478", lw=0.7)
        ax.plot([C[i0]["t"], C[i1]["t"]], [band[i0][1], band[i1][1]], color="#5a6478", lw=0.7)
    ax.plot([C[i]["t"] for i in idx], [C[i]["c"] for i in idx], color="#4da3ff", lw=1.6)
    wdays = 9 / (24 * 60)
    for i in idx:
        c = C[i]
        col = "#26a69a" if c["c"] >= c["o"] else "#ef5350"
        ax.plot([c["t"], c["t"]], [c["l"], c["h"]], color=col, lw=0.8)
        ax.add_patch(plt.Rectangle((mdates.date2num(c["t"]) - wdays / 2, min(c["o"], c["c"])),
                                   wdays, max(abs(c["c"] - c["o"]), 1.0),
                                   facecolor=col, edgecolor=col, lw=0.5))
    for (ei, ep, s, xi, xp, why) in trades:
        pnl = s * (xp / ep - 1) * 100
        win = pnl > 0
        if t0 <= C[ei]["t"] <= t1:
            ax.scatter([C[ei]["t"]], [ep], marker="^" if s > 0 else "v", s=190,
                       color="#00e676" if s > 0 else "#ff9100", edgecolor="white", zorder=6)
            ax.annotate(f"{'LONG' if s>0 else 'SHORT'} {ep:,.0f}".replace(",", "."),
                        (C[ei]["t"], ep), textcoords="offset points",
                        xytext=(0, 14 if s > 0 else -22), ha="center", fontsize=10,
                        color="#00e676" if s > 0 else "#ff9100", fontweight="bold")
        if t0 <= C[xi]["t"] <= t1 and why != "ABERTA":
            ax.scatter([C[xi]["t"]], [xp], marker="x", s=160,
                       color="#00e676" if win else "#ff5252", linewidths=2.4, zorder=6)
            ax.annotate(f"{pnl:+.2f}% {why}", (C[xi]["t"], xp), textcoords="offset points",
                        xytext=(0, -24 if win else 14), ha="center", fontsize=10,
                        color="#00e676" if win else "#ff5252", fontweight="bold")
        if t0 <= C[ei]["t"] <= t1 and t0 <= C[xi]["t"] <= t1:
            ax.plot([C[ei]["t"], C[xi]["t"]], [ep, xp],
                    color="#00e676" if win else "#ff5252", lw=1.1, ls="--", alpha=0.55, zorder=4)
        if why == "ABERTA" and t0 <= C[ei]["t"] <= t1:
            ax.annotate("ABERTA", (C[xi]["t"], xp), textcoords="offset points",
                        xytext=(-4, 12), ha="right", fontsize=10, color="#ffd54f", fontweight="bold")
    ax.set_title(f"BTC/USDT 15m (Aster) — {label} — FUNDOS/TOPOS v5", fontsize=13, loc="left")
    ax.grid(alpha=0.14)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M", tz=TZ))
fig.suptitle("v5 restaurada: confirmacao na faixa inteira do candle do extremo | SEM backtest",
             fontsize=13, color="#d6deeb")
out = "/home/hatch/workspace/fundos_topos_22_23.png"
fig.savefig(out, dpi=110, bbox_inches="tight")
print(out)
