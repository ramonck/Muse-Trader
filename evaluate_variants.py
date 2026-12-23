#!/usr/bin/env python3
"""Avalia variantes de CONFIRMACAO da estrategia Fundos/Topos contra os
pontos marcados pelo trader (ground truth) em 22-23/12/2026.

Uso: python3 evaluate_variants.py [A|B|C|D]   (sem argumento: roda todas)

Variantes de confirmacao (o restante da estrategia e identico):
  A = fecha alem da FAIXA INTEIRA do candle do extremo (v5 atual)
  B = fecha alem do MEIO do candle do extremo
  C = fecha alem do FECHAMENTO do candle do extremo (repique rapido)
  D = fecha acima/abaixo do fechamento anterior, sem novo extremo

Resultado conhecido (23/12/2026):
  A: 8/10 marcas, 0 shorts proibidos no pump, soma 2d +10,05% no preco
  B: 5/10 marcas, 0 proibidos, +10,58%
  C: 6/10 marcas, 1 proibido (shorta 17:00 no pump e stopa), ~0%
  D: 6/10 marcas, 1 proibido, +0,68%
"""
import sys, json, urllib.request, datetime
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


def signals(conf):
    W, raw = 6, []
    bot_e = top_e = None
    for i in range(W, len(C)):
        loW = min(C[j]["l"] for j in range(i - W + 1, i + 1))
        hiW = max(C[j]["h"] for j in range(i - W + 1, i + 1))
        if C[i]["l"] <= loW:
            bot_e = i
        elif bot_e is not None:
            e = bot_e
            if C[i]["l"] < C[e]["l"]:
                bot_e = i
            else:
                ok = {"A": C[i]["c"] > C[e]["h"],
                      "B": C[i]["c"] > (C[e]["h"] + C[e]["l"]) / 2,
                      "C": C[i]["c"] > C[e]["c"],
                      "D": C[i]["c"] > C[i - 1]["c"]}[conf] and C[i]["l"] >= C[e]["l"]
                if ok:
                    raw.append((i, 1, C[e]["l"])); bot_e = None
                elif i - e > 4:
                    bot_e = None
        if C[i]["h"] >= hiW:
            top_e = i
        elif top_e is not None:
            e = top_e
            if C[i]["h"] > C[e]["h"]:
                top_e = i
            else:
                ok = {"A": C[i]["c"] < C[e]["l"],
                      "B": C[i]["c"] < (C[e]["h"] + C[e]["l"]) / 2,
                      "C": C[i]["c"] < C[e]["c"],
                      "D": C[i]["c"] < C[i - 1]["c"]}[conf] and C[i]["h"] <= C[e]["h"]
                if ok:
                    raw.append((i, -1, C[e]["h"])); top_e = None
                elif i - e > 4:
                    top_e = None
    out, lt, lb = [], None, None
    for (i, s, xp) in raw:
        if s == 1:
            if lt is None or xp <= lt * 0.995:
                out.append((i, s))
            lb = xp
        else:
            if lb is None or xp >= lb * 1.005:
                out.append((i, s))
            lt = xp
    return dict(out)


def trades(sig):
    W0 = datetime.datetime(2026, 12, 21, 22, 0, tzinfo=TZ)
    tr, pos = [], None
    for i, c in enumerate(C):
        if c["t"] < W0:
            continue
        if pos:
            s = pos["side"]
            adv = c["l"] if s > 0 else c["h"]
            if (s > 0 and adv <= pos["stop"]) or (s < 0 and adv >= pos["stop"]):
                tr.append((pos["idx"], pos["entry"], s, i, pos["stop"], "stop"))
                pos = None
                continue
            if i in sig and sig[i] == -s:
                tr.append((pos["idx"], pos["entry"], s, i, c["c"], "virada"))
                pos = dict(side=-s, idx=i, entry=c["c"], stop=c["c"] * (1 + s * 0.02))
        if pos is None and i in sig:
            s = sig[i]
            pos = dict(side=s, idx=i, entry=c["c"], stop=c["c"] * (1 - s * 0.02))
    if pos:
        tr.append((pos["idx"], pos["entry"], pos["side"], len(C) - 1, C[-1]["c"], "ABERTA"))
    return tr


# Pontos marcados pelo trader no grafico (dia, hora BRT, lado). Tolerancia +-45min.
MARKS = [(22, "01:00", -1), (22, "03:00", 1), (22, "15:15", 1), (22, "19:15", -1),
         (23, "00:30", 1), (23, "01:30", -1), (23, "02:30", 1), (23, "04:45", -1),
         (23, "09:30", -1), (23, "12:30", 1)]
# Shorts PROIBIDOS: no meio da subida vertical (pump) de 22/12 ~17:00 e ~18:30.
BAD = [(22, 17 * 60), (22, 18 * 60 + 30)]


def score(conf, verbose=False):
    tr = trades(signals(conf))
    ents = [(C[ei]["t"], s) for (ei, ep, s, xi, xp, w) in tr]
    hit = 0
    for (d, hm, s) in MARKS:
        hh, mm = map(int, hm.split(":"))
        t0 = datetime.datetime(2026, 12, d, hh, mm, tzinfo=TZ)
        if any(e[1] == s and abs((e[0] - t0).total_seconds()) <= 2700 for e in ents):
            hit += 1
    bad = sum(1 for (d, mins) in BAD for e in ents
              if e[1] == -1 and e[0].day == d and abs(e[0].hour * 60 + e[0].minute - mins) <= 45)
    tot = sum(s * (xp / ep - 1) * 100 for (ei, ep, s, xi, xp, w) in tr)
    print(f"conf {conf}: marcas {hit}/10 | shorts proibidos no pump: {bad} | "
          f"trades {len(tr)} | soma preco 2d {tot:+.2f}%")
    if verbose:
        for (ei, ep, s, xi, xp, w) in tr:
            print(f"   {'LONG' if s > 0 else 'SHORT'} {C[ei]['t']:%d/%m %H:%M} @ {ep:,.0f} -> "
                  f"{C[xi]['t']:%H:%M} {s * (xp / ep - 1) * 100:+.2f}% {w}".replace(",", "."))
    return hit, bad, tot


if __name__ == "__main__":
    confs = [sys.argv[1]] if len(sys.argv) > 1 else list("ABCD")
    for c in confs:
        score(c, verbose=len(confs) == 1)
