"""Mede o movimento de câmera que um clipe já traz da geração (fluxo óptico entre quadros).

Uso avulso: python analisar_camera.py <clipe.mp4> [ini_s fim_s] ...   (um ou mais clipes, sem intervalo = inteiro)
O montar.py chama analisar() em cada trecho usado e grava montagem/camera_clipes.json.

Só lê o vídeo. A cada 4 quadros acha, por RANSAC, a semelhança (escala + deslocamento) que a maior parte
das bordas do quadro segue, isto é, o fundo. As semelhanças são compostas do começo ao fim do trecho.
A conta é refeita com o quadro inteiro: se as duas discordarem (objeto grande se mexendo, close sem fundo),
o trecho sai com "conferir": true e vale o que se vê no clipe (config["camera"][corte]["geracao"]).
"""
import json, math, sys
import cv2
import numpy as np

LARG = 360          # largura de trabalho
PASSO = 4           # quadros entre comparações
MIN_ESCALA = 0.01   # 1% de ampliação no trecho já é movimento
MIN_DESLOC = 0.008  # 0,8% da largura (ou altura): um pan que começa devagar anda pouco num trecho curto
MIN_CONF = 0.75     # abaixo disso, conferir no olho


def _pontos(g, regiao):
    """Cantos espalhados numa grade, para um personagem detalhado não dominar a conta.
    regiao: "bordas" deixa de fora o miolo (personagens e objetos); "cima" e "baixo" são as faixas de 35%;
    None é o quadro inteiro."""
    h, w = g.shape
    mask = np.full_like(g, 255)
    if regiao == "bordas":
        mask[int(h * 0.14):int(h * 0.86), int(w * 0.18):int(w * 0.82)] = 0
    elif regiao == "cima":
        mask[int(h * 0.35):] = 0
    elif regiao == "baixo":
        mask[:int(h * 0.65)] = 0
    pts = []
    for i in range(6):
        for j in range(4):
            y0, y1, x0, x1 = i * h // 6, (i + 1) * h // 6, j * w // 4, (j + 1) * w // 4
            if not mask[y0:y1, x0:x1].any():
                continue
            # só a célula entra na conta: procurar no quadro inteiro 24 vezes é lento
            p = cv2.goodFeaturesToTrack(g[y0:y1, x0:x1], 25, 0.01, 5, mask=mask[y0:y1, x0:x1])
            if p is not None:
                pts.append(p + np.array([x0, y0], np.float32))
    return np.concatenate(pts) if pts else None


def _passo(a, b, regiao):
    p = _pontos(a, regiao)
    if p is None or len(p) < 12:
        return None
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, winSize=(21, 21), maxLevel=3)
    volta, ok2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, winSize=(21, 21), maxLevel=3)
    bons = (ok[:, 0] == 1) & (ok2[:, 0] == 1) & (np.linalg.norm((p - volta)[:, 0], axis=1) < 0.7)
    if bons.sum() < 12:
        return None
    m, dentro = cv2.estimateAffinePartial2D(p[bons], q[bons], method=cv2.RANSAC, ransacReprojThreshold=0.8,
                                            maxIters=2000, confidence=0.995)
    if m is None:
        return None
    return np.vstack([m, [0, 0, 1]]), float(dentro.mean())


def analisar(arquivo, ini=0.0, fim=None):
    v = cv2.VideoCapture(arquivo)
    if not v.isOpened():
        sys.exit(f"Não consegui abrir o clipe: {arquivo}")
    fps = v.get(cv2.CAP_PROP_FPS) or 24
    total = int(v.get(cv2.CAP_PROP_FRAME_COUNT))
    a = int(round(ini * fps))
    b = min(total, int(round(fim * fps))) if fim is not None else total
    tam = [int(v.get(cv2.CAP_PROP_FRAME_WIDTH)), int(v.get(cv2.CAP_PROP_FRAME_HEIGHT))]
    quadros, n = [], 0
    while n < b:
        if not v.grab():
            break
        if n >= a:
            f = v.retrieve()[1]
            g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            quadros.append(cv2.resize(g, (LARG, round(g.shape[0] * LARG / g.shape[1])), interpolation=cv2.INTER_AREA))
        n += 1
    v.release()
    if len(quadros) < 2:
        return {"movimento": "parada", "escala": 1.0, "dx": 0.0, "dy": 0.0, "confianca": 0.0, "conferir": True,
                "tamanho": tam}
    borda, inteiro = _medir(quadros, "bordas"), _medir(quadros, None)
    difere = borda["movimento"] != inteiro["movimento"]
    r = borda if borda["confianca"] else inteiro
    r["conferir"] = r["conferir"] or difere
    if difere:
        r["quadro_inteiro"] = inteiro["movimento"]
    # a câmera move o quadro todo junto: se o alto ou o pé do quadro contam outra história, é objeto se mexendo
    for nome in ("cima", "baixo"):
        f = _medir(quadros, nome)
        if f["confianca"] and (abs(f["dx"] - r["dx"]) > 0.08 or abs(f["dy"] - r["dy"]) > 0.08
                               or abs(f["escala"] - r["escala"]) > 0.07):
            r["conferir"] = True
            r["faixa_de_" + nome] = f["movimento"]
    r["tamanho"] = tam
    return r


def _medir(quadros, regiao):
    h, w = quadros[0].shape
    idx = list(range(0, len(quadros) - 1, PASSO)) + [len(quadros) - 1]
    acum, conf, falhas = np.eye(3), [], 0
    for i, j in zip(idx, idx[1:]):
        r = _passo(quadros[i], quadros[j], regiao)
        if r is None:
            falhas += 1
            continue
        acum = r[0] @ acum
        conf.append(r[1])
    escala = math.hypot(acum[0, 0], acum[1, 0])
    centro = acum @ np.array([w / 2, h / 2, 1])
    # a câmera anda ao contrário do que a imagem anda
    dx, dy = -(centro[0] - w / 2) / w, -(centro[1] - h / 2) / h
    movimentos = []
    if escala - 1 >= MIN_ESCALA:
        movimentos.append("aproximando")
    elif 1 - escala >= MIN_ESCALA:
        movimentos.append("afastando")
    # um empurrão que mira fora do centro já desloca o quadro até cerca de metade do que amplia: isso não é pan
    folga = abs(escala - 1) * 0.6
    if abs(dx) - folga >= MIN_DESLOC:
        movimentos.append("deslocamento lateral para a " + ("direita" if dx > 0 else "esquerda"))
    if abs(dy) - folga >= MIN_DESLOC:
        movimentos.append("pan vertical " + ("descendo" if dy > 0 else "subindo"))
    c = float(np.median(conf)) if conf else 0.0
    return {"movimento": " + ".join(movimentos) or "parada", "escala": round(escala, 3),
            "dx": round(float(dx), 3), "dy": round(float(dy), 3), "confianca": round(c, 2),
            "conferir": c < MIN_CONF or falhas > len(idx) // 4}


if __name__ == "__main__":
    args, i = sys.argv[1:], 0
    while i < len(args):
        arq, ini, fim = args[i], 0.0, None
        i += 1
        if i + 1 < len(args) and args[i].replace(".", "").isdigit():
            ini, fim = float(args[i]), float(args[i + 1])
            i += 2
        print(json.dumps({"arquivo": arq.replace("\\", "/").split("/")[-1], **analisar(arq, ini, fim)}, ensure_ascii=False))
