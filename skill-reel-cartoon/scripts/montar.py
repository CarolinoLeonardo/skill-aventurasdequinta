"""Monta a parte a partir do manifesto de edição.

Uso: python montar.py <pasta da parte> [--versao v01] [--quadros 3.0,55.2]
  --quadros  só exporta esses instantes em PNG (montagem/trabalho/quadros) para conferência, sem renderizar.
Lê: manifesto, faixas.json, legendas_alinhadas.json, config_montagem.json e <raiz>/06_Sons.
"""
import argparse, glob, json, math, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter
from comum import Parte, W, H, FPS, SR, citado, ffmpeg
import graficos as G
import sons

ap = argparse.ArgumentParser()
ap.add_argument("pasta")
ap.add_argument("--versao")
ap.add_argument("--quadros")
A = ap.parse_args()
P = Parte(A.pasta)
C = P.config
FIM_H, FIM = P.fim_historia(), P.fim_total()
ALINHADAS = json.load(open(os.path.join(P.montagem, "legendas_alinhadas.json"), encoding="utf-8"))
# onde a gravação diz algo diferente do roteiro, a legenda segue a voz
for fid, trocas in C.get("ajustes_texto", {}).items():
    novas = []
    for w in ALINHADAS[fid]:
        if w["p"] not in trocas:
            novas.append(w)
            continue
        partes = trocas[w["p"]].split()
        passo = (w["fim"] - w["ini"]) / len(partes)
        for k, txt in enumerate(partes):
            novas.append({**w, "p": txt, "ini": w["ini"] + passo * k, "fim": w["ini"] + passo * (k + 1),
                          "chave": w["chave"] and txt == w["p"],
                          "marca": w.get("marca") if k == len(partes) - 1 else 0})
    ALINHADAS[fid] = novas
DIR_G = os.path.join(P.montagem, "graficos")
DIR_I = os.path.join(P.montagem, "imagens")
os.makedirs(DIR_G, exist_ok=True)
os.makedirs(P.trabalho, exist_ok=True)

narracoes = P.camada("audio_narracao", "audio_dublagem", "audio_efeito_voz")
idfaixa = lambda l: os.path.splitext(os.path.basename(l["arquivo"]))[0]


def tempo(v):
    """Número, ou 'n05:espera+0.3' (início da palavra na linha do tempo; 'n05:espera$' = fim)."""
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"(\w+):([^+$-]+)(\$?)([+-][\d.]+)?$", v)
    fid, palavra, no_fim, delta = m.groups()
    linha = next(l for l in narracoes if idfaixa(l) == fid)
    w = next(w for w in ALINHADAS[fid] if w["p"].lower().strip("!?…") == palavra.lower())
    return linha["linha_ini_s"] - linha["arquivo_ini_s"] + w["fim" if no_fim else "ini"] + float(delta or 0)


# ---------------------------------------------------------------- imagem
def retocar(caminho, marcas):
    """Apaga marcas pequenas (ex.: umbigo) preenchendo com as cores dos lados. Não toca no original."""
    im = np.array(Image.open(caminho).convert("RGB")).astype(np.float32)
    for cx, cy, rx, ry in marcas:
        yy, xx = np.mgrid[cy - ry:cy + ry + 1, cx - rx:cx + rx + 1]
        d = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        # linha a linha, entre a cor à esquerda e à direita: preserva as faixas de sombra
        esq = np.median(im[cy - ry:cy + ry + 1, cx - rx - 8:cx - rx - 2], axis=1)
        dir_ = np.median(im[cy - ry:cy + ry + 1, cx + rx + 3:cx + rx + 9], axis=1)
        mix = np.linspace(0, 1, 2 * rx + 1)[None, :, None]
        novo = esq[:, None] * (1 - mix) + dir_[:, None] * mix
        peso = np.clip((1.15 - d) / 0.3, 0, 1)[..., None]
        reg = im[cy - ry:cy + ry + 1, cx - rx:cx + rx + 1]
        reg[:] = reg * (1 - peso) + novo * peso
    os.makedirs(DIR_I, exist_ok=True)
    saida = os.path.join(DIR_I, os.path.splitext(os.path.basename(caminho))[0] + "_retoque.png")
    Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(saida)
    return saida


def camera(linha):
    d = linha["detalhe"]
    cam = d.split("EDIÇÃO")[0]
    pc = re.search(r"(\d{3}) para (\d{3})", cam)
    z0, z1 = (int(pc[1]) / 100, int(pc[2]) / 100) if pc else (1.0, 1.0)
    baixo = cam.lower()
    if not pc:
        if "empurrão lento mínimo" in baixo:
            z1 = 1.03
        elif "afasta" in baixo:
            z0, z1 = 1.05, 1.0
        elif "aproximação" in baixo:
            z1 = 1.07
        elif "lateral" in baixo:
            z1 = 1.06
    lateral = "lateral" in baixo
    return {"z0": z1 if lateral else z0, "z1": z1, "lateral": lateral, "tremor": "tremor" in baixo,
            "foco": C.get("foco", {}).get(linha["corte"], [0.5, 0.5])}


class Cena:
    def __init__(self, linha):
        self.l = linha
        self.cam = camera(linha)
        self.arq = P.arquivo(linha["arquivo"])
        self.ini, self.fim = linha["linha_ini_s"], linha["linha_fim_s"]
        self.proc = self.img = None

    def abrir(self):
        if self.l["camada"] == "video_imagem":
            marcas = C.get("retoques", {}).get(os.path.basename(self.arq))
            self.img = Image.open(retocar(self.arq, marcas) if marcas else self.arq).convert("RGB")
        else:
            a, b = self.l["arquivo_ini_s"], self.l["arquivo_fim_s"]
            self.proc = subprocess.Popen(
                ["ffmpeg", "-v", "error", "-nostdin", "-ss", str(a), "-t", str(b - a), "-i", self.arq, "-an",
                 "-vf", "fps=30", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
            self.lidos = 0

    def bruto(self, n):
        """n = quadro dentro da cena; segura o último quadro quando o clipe acaba."""
        if self.img is not None and self.proc is None:
            return self.img
        while self.lidos <= n:
            buf = self.proc.stdout.read(720 * 1280 * 3)
            if len(buf) < 720 * 1280 * 3:
                break
            self.img = Image.frombytes("RGB", (720, 1280), buf)
            self.lidos += 1
        return self.img

    def quadro(self, n, t):
        im = self.bruto(n)
        c = self.cam
        p = min(1, max(0, (t - self.ini) / (self.fim - self.ini)))
        z = c["z0"] + (c["z1"] - c["z0"]) * p
        ow, oh = im.size
        sw, sh = ow / z, oh / z
        fx, fy = c["foco"]
        if c["lateral"]:
            fx = 0.08 + 0.84 * p
        x0, y0 = (ow - sw) * fx, (oh - sh) * fy
        dt = t - self.ini
        if c["tremor"] and dt < 0.35:
            amp = 9 * (1 - dt / 0.35)
            x0 = min(max(0, x0 + amp * math.sin(dt * 95)), ow - sw)
            y0 = min(max(0, y0 + amp * math.cos(dt * 77)), oh - sh)
        return im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + sw, y0 + sh))


# ---------------------------------------------------------------- gráficos
def salvar(img, nome):
    caminho = os.path.join(DIR_G, f"{P.id}_{nome}_v01.png")
    img.save(caminho)
    return caminho


def recorte(img):
    bb = img.getbbox()
    return img.crop(bb), ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)


def corte_de(t):
    return next((l["corte"] for l in P.video() if l["linha_ini_s"] <= t < l["linha_fim_s"]), None)


elementos = []  # (ini, fim, tipo, imagem, centro)
for l in P.camada("grafico_balao"):
    corte, texto = l["corte"], citado(l["detalhe"])
    pos = C["baloes"][corte]
    camada = G.balao(texto, pos["centro"], pos["ponta"])
    salvar(camada, f"balao_c{corte}")
    img, centro = recorte(camada)
    elementos.append((l["linha_ini_s"], l["linha_fim_s"], "balao", img, centro))
for l in P.camada("grafico_caixa_info"):
    img = G.caixa_info(citado(l["detalhe"]))
    salvar(img, f"caixa_c{l['corte']}")
    elementos.append((l["linha_ini_s"], l["linha_fim_s"], "caixa", img,
                      tuple(C.get("caixas", {}).get(l["corte"], [540, 390]))))
for l in P.camada("grafico_selo"):
    img = G.selo(re.search(r"Selo ([A-ZÀ-Ú ]+[A-ZÀ-Ú])", l["detalhe"])[1])
    salvar(img, f"selo_c{l['corte']}")
    elementos.append((l["linha_ini_s"], l["linha_fim_s"], "selo", img, tuple(C["selos"][l["corte"]])))
logo = os.path.join(P.raiz, "05_Marca", "marca_logo_horizontal_mono-clara_v01.png")
cartoes = []
for i, l in enumerate(P.camada("grafico_cartao"), 1):
    camada = G.cartao(citado(l["detalhe"]), logo, C.get("chamada", "Segue @aventurasdequinta"))
    salvar(camada, f"cartao_{i}")
    img, centro = recorte(camada)
    cartoes.append((l["linha_ini_s"], l["linha_fim_s"], "cartao", img, centro))

marca = P.arquivo(P.camada("grafico_marca_dagua")[0]["arquivo"])
marca = Image.open(marca).convert("RGBA").resize((124, 124), Image.LANCZOS)
marca.putalpha(marca.getchannel("A").point(lambda v: v * 200 // 255))


LIGACAO = set("a o e de da do um uma que com no na em por pelo pela se os as ao à é mas já não sem".split())


def grupos_de_legenda():
    sem = [(l["linha_ini_s"], l["linha_fim_s"]) for l in P.camada("audio_dublagem", "grafico_balao", "silencio")]
    sem += [(l["linha_ini_s"], l["linha_fim_s"]) for l in P.video() if "Sem legenda" in l["detalhe"]]
    saida = []
    for l in P.camada("audio_narracao"):
        fid = idfaixa(l)
        desloc = l["linha_ini_s"] - l["arquivo_ini_s"]
        frases, atual = [], []
        for w in ALINHADAS[fid]:
            atual.append(w)
            if w.get("marca"):
                frases.append(atual)
                atual = []
        if atual:
            frases.append(atual)
        for fr in frases:
            i = 0
            while i < len(fr):
                resto = len(fr) - i
                if resto <= 2:
                    n = resto
                else:  # 2 ou 3 palavras: não terminar em palavrinha de ligação nem deixar uma sozinha
                    def custo(n):
                        g = fr[i:i + n]
                        return (2 * (g[-1]["p"].lower() in LIGACAO) + 3 * (resto - n == 1)
                                + 2 * (len(" ".join(w["p"] for w in g)) > 19) + (0.5 if n == 2 else 0))
                    n = min((3, 2), key=custo)
                g = fr[i:i + n]
                pal = [("“" + w["p"] + "”" if w["p"] in C.get("aspas", []) else w["p"], w["chave"]) for w in g]
                saida.append([desloc + g[0]["ini"], desloc + g[-1]["fim"], pal])
                i += n
    saida.sort(key=lambda g: g[0])
    for k, g in enumerate(saida):
        prox = saida[k + 1][0] if k + 1 < len(saida) else FIM_H
        # pausa curta: a legenda fica até a próxima, senão o texto branco pisca
        g[1] = prox if prox - g[1] <= 0.65 else g[1] + 0.30
    for g in saida:  # some nas dublagens, balões e silêncios
        for a, b in sem:
            if a <= g[0] < b:
                g[0] = b
            elif g[0] < a < g[1]:
                g[1] = a
    return [g for g in saida if g[1] - g[0] > 0.1]


LEGENDAS = [(a, b, G.legenda(p, 92), p) for a, b, p in grupos_de_legenda()]


def escalar(img, s):
    return img if abs(s - 1) < 0.004 else img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))),
                                                     Image.BICUBIC)


def colar(q, img, centro, alfa=1.0):
    if alfa < 1:
        img = img.copy()
        img.putalpha(img.getchannel("A").point(lambda v: int(v * alfa)))
    q.paste(img, (round(centro[0] - img.width / 2), round(centro[1] - img.height / 2)), img)


def sobrepor(q, t):
    for i, (a, b, img, _) in enumerate(LEGENDAS):
        if a <= t < b:
            # entrada com "pulo" só depois de uma pausa; grupos emendados trocam quase sem movimento
            de = 0.96 if i and a - LEGENDAS[i - 1][1] < 0.05 else 0.86
            s = de + (1 - de) * min(1, (t - a) / 0.10)
            y = C.get("legenda_y_corte", {}).get(corte_de(t), C.get("legenda_y", 1360))
            colar(q, escalar(img, s), (W / 2 - 20, y))
    for a, b, tipo, img, centro in elementos:
        if not a <= t < b:
            continue
        x = t - a
        if tipo == "balao":
            colar(q, escalar(img, min(1.04, 0.6 + 3.2 * x) if x < 0.18 else 1.0), centro)
        elif tipo == "caixa":
            k = min(1, x / 0.18)
            colar(q, img, (centro[0], centro[1] - 90 * (1 - k) ** 2), min(k, (b - t) / 0.18, 1))
        else:
            colar(q, escalar(img, 1.3 - 0.3 * min(1, x / 0.15)), centro, min(1, x / 0.06))
    q.paste(marca, (40, 232), marca)


# ---------------------------------------------------------------- quadros
def render(destino_quadros=None):
    cenas = [Cena(l) for l in P.video()]
    total = round(FIM * FPS)
    escolhidos = None
    if destino_quadros:
        escolhidos = {min(total - 1, round(float(x) * FPS)) for x in A.quadros.split(",")}
    enc = None
    if not escolhidos:
        mudo = os.path.join(P.trabalho, "video_mudo.mp4")
        enc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
             "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-c:v", "libx264", "-preset", "medium",
             "-crf", "18", mudo], stdin=subprocess.PIPE)
    k, ultimo, fundo = 0, None, None
    limites = [round(c.ini * FPS) for c in cenas] + [round(FIM_H * FPS)]
    for n in range(total):
        t = n / FPS
        if n < limites[-1]:
            while n >= limites[k + 1]:
                if cenas[k].proc:  # fecha o decodificador da cena que acabou
                    cenas[k].proc.kill()
                    cenas[k].proc.wait()
                k += 1
            c = cenas[k]
            if c.img is None and c.proc is None:
                c.abrir()
            if escolhidos and n not in escolhidos and n != limites[-1] - 1:
                continue
            q = c.quadro(n - limites[k], t)
            ultimo = q.copy()
            sobrepor(q, t)
            escurece = (t - (FIM_H - 0.35)) / 0.7
            if escurece > 0:
                q = Image.blend(q, Image.new("RGB", q.size, (24, 12, 36)), min(1, escurece) * 0.72)
        else:
            if escolhidos and n not in escolhidos:
                continue
            if fundo is None:
                fundo = ultimo.filter(ImageFilter.GaussianBlur(14))
            k_ = min(1, 0.5 + (t - FIM_H) / 0.7)
            q = Image.blend(fundo, Image.new("RGB", fundo.size, (24, 12, 36)), 0.72 + 0.1 * k_)
            for a, b, _, img, centro in cartoes:
                if a <= t < b:
                    x = t - a
                    colar(q, escalar(img, 0.85 + 0.15 * min(1, x / 0.16)), centro, min(1, x / 0.12))
            q.paste(marca, (40, 232), marca)
        if escolhidos:
            if n in escolhidos:
                os.makedirs(destino_quadros, exist_ok=True)
                q.save(os.path.join(destino_quadros, f"q_{t:06.2f}.png"))
        else:
            enc.stdin.write(q.tobytes())
            if n % 300 == 0:
                print(f"quadro {n}/{total}", flush=True)
    for c in cenas:
        if c.proc and c.proc.poll() is None:
            c.proc.kill()
            c.proc.wait()
    if enc:
        enc.stdin.close()
        if enc.wait():
            sys.exit("ffmpeg falhou ao codificar o vídeo")
        return mudo


# ---------------------------------------------------------------- som
def limitar(x, teto=0.7):
    """Limitador de verdade (sem distorcer como um corte seco nos picos)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af",
                        f"alimiter=limit={teto}:attack=4:release=80:level=false", "-f", "f32le", "-"],
                       input=x.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).copy()


def ler(arq, filtros=None):
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", arq]
    if filtros:
        cmd += ["-af", filtros]
    r = subprocess.run(cmd + ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).copy()


def gravar(x, arq):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-c:a", "pcm_f32le", arq], input=x.astype(np.float32).tobytes(), check=True)


def medir(arq):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", arq, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace")
    fim = r.stderr[r.stderr.rfind("Summary:"):]
    return float(re.search(r"I:\s+(-?[\d.]+)", fim)[1]), float(re.search(r"Peak:\s+(-?[\d.]+)", fim)[1])


def rms_db(x):
    """Volume da parte com som (ignora silêncio)."""
    j = SR // 20
    e = np.array([np.mean(x[i:i + j] ** 2) for i in range(0, len(x) - j + 1, j)] or [np.mean(x ** 2)])
    e = e[e > e.max() * 0.01]
    return 10 * math.log10(e.mean() + 1e-12)


def somar(mix, x, ini):
    a = int(round(ini * SR))
    if a < 0:
        x, a = x[-a:], 0
    b = min(len(mix), a + len(x))
    mix[a:b] += x[:b - a]


def fade(x, ent, sai):
    a, b = min(len(x), int(ent * SR)), min(len(x), int(sai * SR))
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b)
    return x


def externo(nome):
    achados = [a for a in glob.glob(os.path.join(glob.escape(P.raiz), "06_Sons", nome + ".*"))
               if a.lower().endswith((".wav", ".mp3", ".ogg", ".m4a", ".flac"))]
    return achados[0] if achados else None


def mixar():
    n = int(round(FIM * SR))
    voz, fx, mus = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, np.float32)
    limpeza = "highpass=f=75,afftdn=nr=10:nf=-50,acompressor=threshold=-24dB:ratio=3:attack=8:release=140:knee=4"
    for l in narracoes:
        x = ler(P.arquivo(l["arquivo"]), limpeza)
        a, b = max(0, l["arquivo_ini_s"] - 0.06), l["arquivo_fim_s"] + 0.14
        x = x[int(a * SR):int(b * SR)]
        alvo = -22 if l["camada"] == "audio_efeito_voz" else -17
        x *= 10 ** ((alvo - rms_db(x)) / 20)
        x = limitar(x)
        somar(voz, fade(x, 0.02, 0.08), l["linha_ini_s"] - (l["arquivo_ini_s"] - a))
    banco = sons.gerar()
    for item in C.get("efeitos", []):
        quando, nome, db = item[:3]
        somar(fx, banco[nome] * 10 ** (db / 20), tempo(quando))
    faltam, usados = [], []
    for grupo, destino in (("ambientes", fx), ("musicas", mus)):
        for item in C.get(grupo, []):
            arq = externo(item["arquivo"])
            if not arq:
                faltam.append(item["arquivo"])
                continue
            a, b = tempo(item["ini"]), tempo(item["fim"])
            x = ler(arq)[int(item.get("de", 0) * SR):]  # "de" = ponto de partida dentro do arquivo
            tam = int((b - a) * SR)
            if item.get("repetir", True) and len(x) < tam:
                x = np.tile(x, tam // max(1, len(x)) + 1)
            x = x[:tam]
            x *= 10 ** ((item.get("db", -28) - rms_db(x)) / 20)
            somar(destino, fade(x, item.get("entra", 0.15), item.get("sai", 0.3)), a)
            usados.append(arq)
    # a trilha abaixa enquanto o Arquimago fala
    j = SR // 50
    ativo = np.array([np.abs(voz[i:i + j]).max() > 0.02 for i in range(0, n, j)], float)
    ativo = np.convolve(ativo, np.ones(15) / 15, "same").clip(0, 1)
    mus *= np.interp(np.arange(n), np.arange(len(ativo)) * j, 10 ** (-9 * ativo / 20))
    # silêncio marcado: trilha e efeitos param de uma vez (a voz gravada continua inteira)
    for l in P.camada("silencio"):
        a, b = int(l["linha_ini_s"] * SR), int(l["linha_fim_s"] * SR)
        for x in (fx, mus):
            x[a:b] = 0
    mix = voz + fx + mus
    bruto = os.path.join(P.trabalho, "mix_bruto.wav")
    pronto = os.path.join(P.trabalho, "mix.wav")
    gravar(mix, bruto)
    ganho = -14 - medir(bruto)[0]
    for _ in range(4):
        ffmpeg("-v", "error", "-y", "-i", bruto, "-af",
               f"volume={ganho:.2f}dB,aresample=192000,alimiter=limit=0.79:attack=3:release=60:level=false,"
               f"aresample={SR}", pronto)
        i, tp = medir(pronto)
        if abs(i + 14) <= 0.15:
            break
        ganho += -14 - i
    return pronto, faltam, usados


if A.quadros:
    render(os.path.join(P.trabalho, "quadros"))
    sys.exit()

versao = A.versao
if not versao:
    feitas = [int(m) for a in glob.glob(os.path.join(glob.escape(P.montagem), f"{P.id}_v*.mp4"))
              for m in re.findall(r"_v(\d+)\.mp4$", a)]
    versao = f"v{max(feitas, default=0) + 1:02d}"
saida = os.path.join(P.montagem, f"{P.id}_{versao}.mp4")
if os.path.exists(saida):
    sys.exit(f"{saida} já existe; use outra versão")
audio, faltam, usados = mixar()
mudo = render()
ffmpeg("-v", "error", "-y", "-i", mudo, "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
       "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", "-t", f"{FIM:.3f}", saida)

# ---------------------------------------------------------------- conferência
i, tp = medir(saida)
ncortes = len(P.video())
rel = {
    "arquivo": saida, "duracao_s": round(FIM, 2), "historia_s": round(FIM_H, 2), "cortes": ncortes,
    "cortes_por_90s": round(ncortes * 90 / FIM_H, 1), "lufs": i, "pico_dbtp": tp,
    "legendas": len(LEGENDAS),
    "legendas_durante_dublagem": sum(1 for a, b, *_ in LEGENDAS for l in P.camada("audio_dublagem")
                                     if a < l["linha_fim_s"] and b > l["linha_ini_s"]),
    "sons_externos_usados": usados, "sons_externos_faltando": sorted(set(faltam)),
}
with open(os.path.join(P.montagem, f"{P.id}_{versao}_conferencia.json"), "w", encoding="utf-8") as f:
    json.dump(rel, f, ensure_ascii=False, indent=1)
with open(os.path.join(P.trabalho, "legendas_tempos.txt"), "w", encoding="utf-8") as f:
    for a, b, _, p in LEGENDAS:
        f.write(f"{a:7.2f} {b:7.2f}  {' '.join(t for t, _ in p)}\n")
print(json.dumps(rel, ensure_ascii=False, indent=1))
