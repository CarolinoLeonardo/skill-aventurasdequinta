"""Efeitos simples sintetizados (originais, sem licença de terceiros).

Uso: python sons.py <pasta de saída>   → grava um .wav por efeito para ouvir.
Sons orgânicos (pássaros, lareira, ronco...) e música NÃO são sintetizados: vêm de 06_Sons.
"""
import os, sys, wave
import numpy as np

SR = 48000
rng = np.random.default_rng(7)


def t(d):
    return np.arange(int(SR * d)) / SR


def env(n, ataque=0.005, queda=None, final=0.01):
    x = np.arange(n) / SR
    e = np.minimum(1, x / ataque)
    if queda:
        e *= np.exp(-np.maximum(0, x - ataque) / queda)
    r = max(1, int(SR * final))
    e[-r:] *= np.linspace(1, 0, r)
    return e


def seno(f, d=None):
    f = np.full(int(SR * d), f, float) if d else f
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def ruido(d, lo, hi):
    n = int(SR * d)
    spec = np.fft.rfft(rng.standard_normal(n))
    fr = np.fft.rfftfreq(n, 1 / SR)
    spec[(fr < lo) | (fr > hi)] = 0
    x = np.fft.irfft(spec, n)
    return x / (np.abs(x).max() + 1e-9)


def junta(total, *pecas):
    out = np.zeros(int(SR * total))
    for ini, x, g in pecas:
        a = int(SR * ini)
        b = min(len(out), a + len(x))
        out[a:b] += x[:b - a] * g
    return out


def nota(f, d, queda=0.15, harm=((1, 1), (2, .4), (3, .15))):
    x = sum(g * seno(f * h, d) for h, g in harm)
    return x * env(len(x), 0.003, queda)


def baque(f0, f1, d, queda):
    f = np.geomspace(f0, f1, int(SR * d))
    return seno(f) * env(len(f), 0.002, queda)


def estalo(lo, hi, d, queda):
    x = ruido(d, lo, hi)
    return x * env(len(x), 0.001, queda)


def murmurio(base, silabas, d, nasal):
    """Resmungo sem palavras: dente de serra com formantes que mudam a cada sílaba."""
    pecas = []
    passo = d / silabas
    for i in range(silabas):
        n = int(SR * passo * 0.9)
        f0 = base * (1 + 0.16 * rng.uniform(-1, 1)) * np.linspace(1.06, 0.92, n)
        fase = np.cumsum(f0) / SR
        f1, f2 = [(420, 900), (600, 1100), (350, 1900), (500, 800)][rng.integers(4)]
        v = np.zeros(n)
        for h in range(1, 26):
            fh = base * h
            peso = np.exp(-((fh - f1) / 220) ** 2) + 0.6 * np.exp(-((fh - f2 * nasal) / 300) ** 2) + 0.12 / h
            v += peso * np.sin(2 * np.pi * h * fase) / h ** 0.3
        pecas.append((i * passo, v * np.hanning(n) ** 0.6, 1))
    return junta(d, *pecas)


def arpejo(fs, passo, dur, queda=0.2):
    return junta(passo * (len(fs) - 1) + dur, *[(i * passo, nota(f, dur, queda), 1) for i, f in enumerate(fs)])


def gerar():
    s = {}
    s["tilintar"] = junta(0.7, (0, nota(2637, .6, .18), 1), (0.04, nota(3520, .5, .12), .5))
    x = seno(196, 2.5) + .5 * seno(294.5, 2.5) + .25 * seno(392.7, 2.5)
    s["zumbido"] = x * np.minimum(1, t(2.5) / .6) * np.minimum(1, (2.5 - t(2.5)) / .6) * (1 + .25 * seno(3.1, 2.5))
    s["passinhos"] = junta(1.6, *[(i * .27, nota(f, .18, .05, ((1, 1), (2, .5), (4, .2))), 1)
                                  for i, f in enumerate([392, 440, 392, 466, 415])])
    s["plink"] = nota(1760, .4, .09)
    s["rangido"] = (seno(np.linspace(310, 520, int(SR * .5))) * (1 + seno(np.linspace(28, 46, int(SR * .5))))
                    + .3 * ruido(.5, 900, 2500)) * np.hanning(int(SR * .5))
    s["papel"] = junta(1.2, *[(i, estalo(2500, 9000, .09, .03), rng.uniform(.3, 1))
                              for i in np.sort(rng.uniform(0, 1.05, 16))])
    s["tchac"] = junta(.35, (0, estalo(900, 7000, .12, .03), 1), (0, baque(420, 180, .2, .05), .8))
    s["freada"] = (seno(np.geomspace(1500, 260, int(SR * .45))) * .7 + ruido(.45, 800, 5000) * .6) \
        * env(int(SR * .45), .01, .2)
    s["ding"] = junta(1.0, (0, nota(1319, .9, .28), 1), (0.09, nota(1976, .85, .3), .8))
    s["pop"] = baque(900, 220, .14, .035)
    s["carimbo"] = junta(.5, (0, baque(180, 55, .4, .09), 1), (0, estalo(300, 3500, .09, .02), .7))
    s["pow"] = junta(.9, (0, baque(160, 40, .8, .2), 1), (0, estalo(80, 2500, .3, .07), .9))
    s["passos"] = junta(1.4, *[(i * .36, baque(140, 70, .16, .04), 1) for i in range(4)])
    n = int(SR * .5)
    s["whoosh"] = ruido(.5, 300, 4000) * np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    s["tapa"] = junta(.3, (0, estalo(600, 6000, .14, .03), 1), (0, baque(220, 90, .15, .04), .7))
    s["deslizar"] = ruido(.7, 1500, 6000) * np.hanning(int(SR * .7))
    s["mola"] = seno(220 + 140 * seno(14, .7) * np.exp(-t(.7) * 4)) * env(int(SR * .7), .005, .22)
    s["tchan"] = junta(.9, (0, nota(523, .18, .1), 1), (.14, nota(659, .7, .3), .9), (.14, nota(784, .7, .3), .9),
                       (.14, nota(1047, .7, .3), .6))
    f = np.geomspace(1300, 240, int(SR * .9))
    s["fiu"] = seno(f * (1 + .02 * seno(11, .9))) * env(len(f), .02, .5, .2)
    s["vento-falso"] = ruido(1.6, 200, 1400) * np.sin(np.pi * np.linspace(0, 1, int(SR * 1.6))) ** 1.5
    s["pft"] = junta(.3, (0, ruido(.22, 200, 2200) * env(int(SR * .22), .004, .05), 1), (0, baque(300, 90, .12, .03), .6))
    s["palminhas"] = junta(1.3, *[(i * .34, estalo(900, 4500, .07, .015), 1) for i in range(4)])
    grilo = seno(4300, .045) * env(int(SR * .045), .004)
    s["grilo"] = junta(1.3, *[(a + b * .06, grilo, 1) for a in (0.15, .8) for b in range(4)])
    s["tic-tac"] = junta(2.4, *[(i * .6, estalo(2000 if i % 2 else 1400, 5000, .05, .008), 1) for i in range(4)])
    s["tink"] = nota(4186, .35, .07, ((1, 1), (2.76, .4)))
    s["tum"] = baque(150, 50, .35, .09)
    s["tropeco"] = junta(.8, (0, estalo(300, 2500, .1, .025), .8), (.28, baque(120, 45, .45, .12), 1))
    s["marcha"] = junta(2.8, *[(a, baque(130, 75, .14, .035), g) for a, g in
                               [(0, 1), (.33, .6), (.55, .8), (.98, 1), (1.22, .5), (1.6, .9), (2.05, .7), (2.4, 1)]])
    s["murmurio-fuinha"] = murmurio(330, 4, .42, 1.25)
    s["murmurio-gentil"] = murmurio(105, 2, .34, .85)
    s["murmurio-tobias"] = murmurio(190, 3, .36, 1.0)
    return {k: (v / (np.abs(v).max() + 1e-9) * 0.8).astype(np.float32) for k, v in s.items()}


if __name__ == "__main__":
    destino = sys.argv[1]
    os.makedirs(destino, exist_ok=True)
    for nome, x in gerar().items():
        with wave.open(os.path.join(destino, f"sfx_{nome}_v01.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((x * 32767).astype("<i2").tobytes())
    print(len(os.listdir(destino)), "efeitos em", destino)
