"""Elementos com a identidade da marca: legenda, balões, caixas, selos e cartões (quadro 1080x1920)."""
import math, os
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from comum import FONTES, W, H

MARROM, CREME, OURO = (46, 29, 20), (244, 241, 234), (217, 162, 58)
VERMELHO, VERMELHO_S, ROXO, ROXO_S = (200, 70, 58), (158, 51, 41), (75, 42, 123), (54, 25, 94)


def usar_fontes(pasta):
    """Fontes da marca: <raiz>/05_Marca/fontes. As cópias da skill só valem se a pasta não existir."""
    global PASTA_FONTES
    if os.path.isdir(pasta):
        PASTA_FONTES = pasta


PASTA_FONTES = FONTES
PESOS = {"balao": ("Baloo2-Bold.ttf", 700), "apoio": ("Baloo2-ExtraBold.ttf", 800)}


def fonte(nome, tam):
    if nome == "legenda":
        return ImageFont.truetype(os.path.join(PASTA_FONTES, "Almendra-Bold.ttf"), tam)
    if nome == "titulo":
        return ImageFont.truetype(os.path.join(PASTA_FONTES, "LilitaOne-Regular.ttf"), tam)
    arquivo, peso = PESOS[nome]
    estatica = os.path.join(PASTA_FONTES, arquivo)
    if os.path.exists(estatica):
        return ImageFont.truetype(estatica, tam)
    f = ImageFont.truetype(os.path.join(FONTES, "Baloo2.ttf"), tam)
    f.set_variation_by_axes([peso])
    return f


def medir(txt, f, borda=0):
    x0, y0, x1, y1 = f.getbbox(txt, stroke_width=borda)
    return x1 - x0, y1 - y0


def com_sombra(img, dx=8, dy=10, alfa=170):
    base = Image.new("RGBA", (img.width + dx, img.height + dy), (0, 0, 0, 0))
    a = img.getchannel("A").point(lambda v: v * alfa // 255)
    base.paste(Image.new("RGBA", img.size, MARROM + (255,)), (dx, dy), a)
    base.alpha_composite(img, (0, 0))
    return base


def quebrar(texto, f, largura):
    linhas, atual = [], ""
    for p in texto.split():
        t = (atual + " " + p).strip()
        if atual and f.getlength(t) > largura:
            linhas.append(atual)
            atual = p
        else:
            atual = t
    return linhas + [atual]


def legenda(palavras, base=84, largura=880):
    """palavras: [(texto, é_chave)]. Devolve RGBA com as palavras alinhadas pela linha de base."""
    fontes = [fonte("legenda", round(base * (1.42 if k else 1))) for _, k in palavras]
    linhas, atual, larg = [], [], 0
    esp = base * 0.28
    for (t, k), f in zip(palavras, fontes):
        lw = f.getlength(t)
        if atual and larg + esp + lw > largura:
            linhas.append((atual, larg))
            atual, larg = [], 0
        larg += (esp if atual else 0) + lw
        atual.append((t, k, f, lw))
    linhas.append((atual, larg))
    alturas = [max(f.size for _, _, f, _ in l) for l, _ in linhas]
    img = Image.new("RGBA", (int(max(l for _, l in linhas)) + 60, int(sum(a * 1.16 for a in alturas)) + 50))
    d = ImageDraw.Draw(img)
    y = 20
    for (linha, larg), alt in zip(linhas, alturas):
        x = (img.width - larg) / 2
        for t, k, f, lw in linha:
            d.text((x, y + alt * 0.92), t, font=f, anchor="ls", fill=OURO if k else CREME,
                   stroke_width=11 if k else 9, stroke_fill=MARROM)
            x += lw + esp
        y += alt * 1.16
    return com_sombra(img, 6, 8, 200)


def balao(texto, centro, ponta):
    """Balão branco com contorno marrom. Devolve camada RGBA do quadro inteiro e o ponto da ponta."""
    f = fonte("balao", 66)
    linhas = quebrar(texto, f, 680)
    lw = max(f.getlength(l) for l in linhas)
    lh = 76
    w, h = lw + 110, lh * len(linhas) + 70
    cx, cy = centro
    s = 2  # desenha em dobro e reduz (bordas lisas)
    cam = Image.new("RGBA", (W * s, H * s))
    d = ImageDraw.Draw(cam)
    cx = min(max(cx, w / 2 + 40), W - w / 2 - 90)
    caixa = [(cx - w / 2) * s, (cy - h / 2) * s, (cx + w / 2) * s, (cy + h / 2) * s]
    px, py = ponta
    ang = math.atan2(py - cy, px - cx)
    perp = ang + math.pi / 2
    bx, by = cx + math.cos(ang) * min(w, h) * 0.30, cy + math.sin(ang) * min(w, h) * 0.30
    rabo = [((bx + math.cos(perp) * 38) * s, (by + math.sin(perp) * 38) * s), (px * s, py * s),
            ((bx - math.cos(perp) * 38) * s, (by - math.sin(perp) * 38) * s)]
    raio = min(h / 2, 70) * s
    d.polygon(rabo, fill=(255, 255, 255, 255))
    d.line(rabo, fill=MARROM, width=9 * s, joint="curve")
    d.rounded_rectangle(caixa, raio, fill=(255, 255, 255, 255), outline=MARROM, width=9 * s)
    # apaga o contorno onde o rabo encontra o balão
    interno = [((bx + math.cos(perp) * 30) * s, (by + math.sin(perp) * 30) * s),
               ((bx + (px - bx) * 0.72) * s, (by + (py - by) * 0.72) * s),
               ((bx - math.cos(perp) * 30) * s, (by - math.sin(perp) * 30) * s)]
    d.polygon(interno, fill=(255, 255, 255, 255))
    y = cy - lh * len(linhas) / 2
    for l in linhas:
        d.text((cx * s, (y + lh / 2) * s), l, font=fonte("balao", 66 * s), anchor="mm", fill=MARROM)
        y += lh
    return com_sombra(cam.resize((W, H), Image.LANCZOS), 8, 10, 130).crop((0, 0, W, H))


def caixa_info(texto):
    """Cartão de pergaminho pequeno."""
    f = fonte("apoio", 56)
    linhas = [t.strip() for t in texto.split("·")]
    rot = linhas[0] if len(linhas) > 1 else None
    principal = linhas[-1]
    f_rot = fonte("apoio", 36)
    corpo = quebrar(principal, f, 720)
    w = int(max([f.getlength(l) for l in corpo] + ([f_rot.getlength(rot.upper())] if rot else [])) + 110)
    h = 64 * len(corpo) + (46 if rot else 0) + 56
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 36, fill=CREME, outline=MARROM, width=9)
    d.rounded_rectangle([15, 15, w - 16, h - 16], 24, outline=OURO, width=4)
    y = 24
    if rot:
        d.text((w / 2, y + 24), rot.upper(), font=f_rot, anchor="mm", fill=VERMELHO_S)
        y += 46
    for l in corpo:
        d.text((w / 2, y + 34), l, font=f, anchor="mm", fill=MARROM)
        y += 64
    return com_sombra(img.rotate(2, Image.BICUBIC, expand=True))


def selo(texto):
    """Carimbo de cera: disco vermelho irregular com o julgamento atravessado."""
    f = fonte("titulo", 108)
    linhas = quebrar(texto, f, 700)
    tw = max(f.getlength(l) for l in linhas)
    meia = 84 + 56 * (len(linhas) - 1)
    D = max(520, int(tw * 0.9))
    s = 2
    img = Image.new("RGBA", (int(max(D, tw + 90)) * s, D * s))
    d = ImageDraw.Draw(img)
    cx, cy = img.width / 2, img.height / 2
    R = D * 0.44 * s
    pts = [(cx + math.cos(a) * R * (1 + 0.055 * math.sin(a * 9) + 0.03 * math.sin(a * 4 + 1)),
            cy + math.sin(a) * R * (1 + 0.055 * math.sin(a * 9) + 0.03 * math.sin(a * 4 + 1)))
           for a in [i * math.tau / 240 for i in range(240)]]
    d.polygon(pts, fill=VERMELHO)
    d.line(pts + pts[:2], fill=MARROM, width=9 * s, joint="curve")
    d.ellipse([cx - R * .76, cy - R * .76, cx + R * .76, cy + R * .76], outline=VERMELHO_S, width=14 * s)
    fw = tw * s + 70 * s
    d.rounded_rectangle([cx - fw / 2, cy - meia * s, cx + fw / 2, cy + meia * s], 30 * s, fill=CREME,
                        outline=MARROM, width=9 * s)
    for i, l in enumerate(linhas):
        dy = (i - (len(linhas) - 1) / 2) * 112 * s
        d.text((cx, cy + dy), l, font=fonte("titulo", 108 * s), anchor="mm", fill=VERMELHO_S)
    img = img.resize((img.width // s, img.height // s), Image.LANCZOS).rotate(7, Image.BICUBIC, expand=True)
    return com_sombra(img)


def _titulo(d, xy, texto, tam, cor, borda=11):
    f = fonte("titulo", tam)
    x, y = xy
    d.text((x + 7, y + 9), texto, font=f, anchor="mm", fill=MARROM, stroke_width=borda, stroke_fill=MARROM)
    d.text((x, y), texto, font=f, anchor="mm", fill=cor, stroke_width=borda, stroke_fill=MARROM)


def cartao(texto, logo=None, chamada=None):
    """Cartão de encerramento. texto: 'Parte 1 · Título · concluída' ou 'Próxima parte: Título'."""
    cam = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(cam)
    proxima = texto.lower().startswith("próxima")
    if proxima:
        rotulo, titulo = [t.strip() for t in texto.split(":", 1)]
        rodape = None
    else:
        rotulo, titulo, rodape = [t.strip() for t in texto.split("·")]
    linhas = quebrar(titulo.upper(), fonte("titulo", 112), 820)
    chamada = chamada if proxima else None
    alt = 300 + 130 * len(linhas) + (130 if rodape else 0) + (120 if chamada else 0)
    painel = Image.new("RGBA", (940, alt))
    p = ImageDraw.Draw(painel)
    p.rounded_rectangle([0, 0, 939, alt - 1], 60, fill=ROXO, outline=MARROM, width=12)
    p.rounded_rectangle([20, 20, 919, alt - 21], 44, outline=CREME, width=6)
    f = fonte("apoio", 52)
    rw = f.getlength(rotulo.upper()) + 90
    p.rounded_rectangle([470 - rw / 2, 70, 470 + rw / 2, 165], 48, fill=OURO, outline=MARROM, width=8)
    p.text((470, 116), rotulo.upper(), font=f, anchor="mm", fill=MARROM)
    y = 270
    for l in linhas:
        _titulo(p, (470, y), l, 112, CREME)
        y += 130
    if rodape:
        _titulo(p, (470, y + 45), rodape.upper(), 84, OURO)
    if chamada:
        fc = fonte("apoio", 56)
        cw = fc.getlength(chamada) + 80
        p.rounded_rectangle([470 - cw / 2, y - 5, 470 + cw / 2, y + 95], 48, fill=CREME, outline=MARROM, width=8)
        p.text((470, y + 45), chamada, font=fc, anchor="mm", fill=MARROM)
    painel = com_sombra(painel.rotate(3, Image.BICUBIC, expand=True), 12, 16)
    cam.alpha_composite(painel, ((W - painel.width) // 2, 1010 - painel.height // 2))
    if logo and os.path.exists(logo):
        lg = Image.open(logo).convert("RGBA")
        lg.thumbnail((720, 260), Image.LANCZOS)
        cam.alpha_composite(lg, ((W - lg.width) // 2, max(390, 1010 - painel.height // 2 - lg.height - 50)))
    return cam
