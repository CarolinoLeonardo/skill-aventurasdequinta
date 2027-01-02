"""Monta a parte a partir do manifesto de edição.

Uso: python montar.py <pasta da parte> --manifesto rot_..._vNN.csv [--versao v01] [--quadros 3.0,55.2]
  --quadros  só exporta esses instantes em PNG (montagem/trabalho/quadros) para conferência, sem renderizar.
Lê: manifesto, faixas.json, legendas_alinhadas.json, config_montagem.json e <raiz>/06_Sons.
"""
import argparse, glob, json, math, os, re, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from PIL.PngImagePlugin import PngInfo
from comum import Parte, W, H, FPS, SR, citado, ffmpeg
import graficos as G
import sons
from analisar_camera import analisar

ap = argparse.ArgumentParser()
ap.add_argument("pasta")
ap.add_argument("--manifesto", required=True)  # o criador informa qual, a cada parte
ap.add_argument("--versao")
ap.add_argument("--quadros")
A = ap.parse_args()
P = Parte(A.pasta, A.manifesto)
C = P.config
G.usar_fontes(os.path.join(P.raiz, "05_Marca", "fontes"))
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
        if not partes:  # palavra do roteiro que não foi dita
            continue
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


def idfaixa(l):
    """nar_ep01_p2_n04_dub_v01 -> n04_dub (o mesmo nome usado no faixas.json e em montagem/audio)."""
    return re.sub(r"^nar_ep\d+_p\d+_|_v\d+$", "", os.path.splitext(os.path.basename(l["arquivo"]))[0])


def arquivo_de_voz(l):
    """Gravação do manifesto; se já houver a cópia convertida em montagem/audio, usa essa."""
    wav = os.path.join(P.montagem, "audio", idfaixa(l) + ".wav")
    if os.path.basename(l["arquivo"]).startswith("nar_") and os.path.exists(wav):
        return wav
    return P.arquivo(l["arquivo"])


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


def tempo_da_palavra(palavra, linha):
    """Começo, na linha do tempo, da palavra falada dentro (ou quase) do corte."""
    alvo = re.sub(r"[^\w]", "", palavra.lower())
    for l in P.camada("audio_narracao", "audio_dublagem"):
        desloc = l["linha_ini_s"] - l["arquivo_ini_s"]
        for w in ALINHADAS.get(idfaixa(l), []):
            t = desloc + w["ini"]
            if re.sub(r"[^\w]", "", w["p"].lower()) == alvo and linha["linha_ini_s"] - 0.3 <= t < linha["linha_fim_s"]:
                return max(t, linha["linha_ini_s"])
    return None


def camera(linha, gen=None):
    """Lê o movimento de câmera da coluna detalhe (diretrizes §4, Bíblia 10.13).
    config["camera"][corte] completa o que o texto não diz: {"instante": s} para eventos vistos no clipe.
    gen = movimento que o clipe já traz (analisar_camera): não se repete nem se briga com ele; só se
    acrescenta o que falta. Zoom de impacto, tremor e quadro de impacto são sempre da montagem."""
    d, ini, fim = linha["detalhe"], linha["linha_ini_s"], linha["linha_fim_s"]
    foco = C.get("foco", {}).get(linha["corte"], [0.5, 0.5])
    cam = {"z0": 1.0, "z1": 1.0, "foco": foco, "pan": None, "rampa": None, "tremores": [], "claroes": [], "efeitos": [],
           "notas": []}
    mov = gen["movimento"] if gen else "parada"
    anda = bool(re.search(r"lateral|pan", mov))  # o clipe já desliza para um lado, sobe ou desce
    amplia = "aproximando" in mov or "afastando" in mov

    def efeito(tipo, a, b=None):
        cam["efeitos"].append({"corte": linha["corte"], "tipo": tipo, "de_s": round(a, 2),
                               "ate_s": round(fim if b is None else b, 2)})

    if "ANIMADO NA EDIÇÃO" in d:  # a câmera já está dentro do clipe
        return cam
    m = re.search(r"CÂMERA \(montagem\):\s*([^|]+)", d)
    texto = m[1] if m else d.split("EDIÇÃO")[0]
    baixo = texto.lower()
    cfg = C.get("camera", {}).get(linha["corte"], {})

    pc = (re.search(r"(\d{3})%? (?:para|a) (\d{3})", texto) or re.search(r"em (\d{3})%.*?até (\d{3})%", texto))
    so = re.search(r"\ba (\d{3})%", texto)  # "imagem a 115%", "a 120%"
    z0, z1 = (int(pc[1]) / 100, int(pc[2]) / 100) if pc else (1.0, None)
    if not pc and so:
        z0 = z1 = int(so[1]) / 100

    # instante do evento: config, tempo escrito, palavra citada ou começo do corte
    instante = cfg.get("instante")
    escrito = re.search(r"\((\d+,\d+) s\)", texto)
    palavra = re.search(r"em '([^']+)'", texto)
    if instante is None and escrito:
        instante = float(escrito[1].replace(",", "."))
    if instante is None and palavra:
        instante = tempo_da_palavra(palavra[1], linha)
        if instante is None:
            sys.exit(f"Corte {linha['corte']}: não achei a palavra '{palavra[1]}' para o efeito de câmera")
    pede_evento = re.search(r"no instante do|na colada|no chute|na queda", baixo)
    if instante is None and pede_evento:
        sys.exit(f"Corte {linha['corte']}: diga em config['camera'] o instante de '{pede_evento[0]}' (veja o clipe)")
    t0 = ini if instante is None else instante

    if "zoom de impacto" in baixo:
        cam["z0"], cam["z1"] = z0, z1 or 1.3
        cam["rampa"] = (t0, 0.15, "linear")
        efeito(f"zoom de impacto {round(z0 * 100)} a {round(cam['z1'] * 100)}%", t0, t0 + 0.15)
        cam["tremores"].append((t0 + 0.15, 5 / FPS, 14, "decai"))
        efeito("tremor de 5 quadros", t0 + 0.15, t0 + 0.15 + 5 / FPS)
    elif anda and ("pan vertical" in baixo or "descendo com" in baixo or "lateral" in baixo):
        cam["notas"].append(f"deslocamento pedido não somado: o clipe já tem {mov}")
    elif "pan vertical" in baixo or "descendo com" in baixo:
        cam["z0"] = cam["z1"] = z1 or 1.15
        desce = "desc" in baixo or "cima para baixo" in baixo
        cam["pan"] = (0.0, 1.0) if desce else (1.0, 0.0)
        efeito(f"pan vertical {'descendo' if desce else 'subindo'} a {round(cam['z1'] * 100)}%", ini)
    elif "lateral" in baixo:
        if pc and z1 < z0 and "aproximando" in mov:
            cam["z0"] = cam["z1"] = z0
            cam["notas"].append("abertura do quadro não somada: brigaria com a aproximação do clipe")
        elif pc and z1 < z0:  # "106 a 100%": abre o quadro enquanto desliza
            cam["z0"], cam["z1"] = z0, z1
        else:
            cam["z0"] = cam["z1"] = z1 or 1.06
        cam["pan_x"] = (0.2, 0.8) if "curto" in baixo else (0.08, 0.92)
        efeito(f"deslocamento lateral a {round(cam['z1'] * 100)}%", ini)
    elif "parad" not in baixo.replace("parado no silêncio", ""):
        if not pc:
            if "empurrão lento mínimo" in baixo:
                z1 = 1.03
            elif "afasta" in baixo:
                z0, z1 = 1.05, 1.0
            elif "aproximação" in baixo:
                z1 = 1.07
        if z1 and abs(z1 - z0) > 0.001 and amplia:
            aprox = "aproximando" in mov
            falta = z1 / z0 / gen["escala"]  # quanto o clipe ainda não faz do que o manifesto pede
            if (z1 > z0) != aprox:
                cam["notas"].append(f"não somado: brigaria com o clipe, que está {mov}")
            elif (falta <= 1.02) if aprox else (falta >= 0.98):
                cam["notas"].append(f"não repetido: o clipe já está {mov} ({round(gen['escala'] * 100)}%)")
            else:
                cam["notas"].append(f"só o que falta: o clipe já chega a {round(gen['escala'] * 100)}%")
            if (z1 > z0) != aprox or ((falta <= 1.02) if aprox else (falta >= 0.98)):
                cam["z0"] = cam["z1"] = z0
                z1 = z0
            else:
                z1 = z0 * falta
        if z1 and abs(z1 - z0) > 0.001:
            cam["z0"], cam["z1"] = z0, z1
            tipo = "empurrão forte" if z1 - z0 >= 0.155 else "afastamento" if z1 < z0 else "aproximação"
            if instante is not None and (palavra or pede_evento):  # o empurrão acontece na palavra ou no evento
                dur = max(0.2, min(0.45, fim - t0 - 0.08))
                cam["rampa"] = (min(t0, fim - dur), dur, "suave")
                efeito(f"{tipo} {round(z0 * 100)} a {round(z1 * 100)}% " + ("na palavra" if palavra else "no evento"), cam["rampa"][0], cam["rampa"][0] + dur)
            else:
                cala = [s["linha_ini_s"] for s in P.camada("silencio") if ini < s["linha_ini_s"] < fim]
                if "parado no silêncio" in baixo and cala:  # anda até o silêncio e para
                    cam["rampa"] = (ini, cala[0] - ini, "linear")
                efeito(f"{tipo} {round(z0 * 100)} a {round(z1 * 100)}%", ini, cala[0] if cam["rampa"] else None)
    elif so and not pc:  # "parado a 110%": quadro fixo já ampliado
        cam["z0"] = cam["z1"] = z1
        efeito(f"quadro fixo a {round(z1 * 100)}%", ini)

    # tremores pedidos à parte do zoom de impacto
    if "tremor" in baixo and "zoom de impacto" not in baixo:
        if "leve" in baixo:
            risos = [l for l in P.camada("audio_efeito_voz") if ini <= l["linha_ini_s"] < fim]
            a, b = (risos[0]["linha_ini_s"], min(fim, risos[0]["linha_fim_s"])) if "risad" in baixo and risos else (ini, fim)
            cam["tremores"].append((a, b - a, 4, "fixo"))
            efeito("tremor leve", a, b)
        elif "crescente" in baixo:
            cam["tremores"].append((ini, fim - ini, 11, "cresce"))
            efeito("tremor crescente", ini)
        elif "no final" in baixo:
            cam["tremores"].append((fim - 0.35, 0.35, 9, "cresce"))
            efeito("tremor no fim", fim - 0.35)
        else:
            cam["tremores"].append((t0, 6 / FPS, 14, "decai"))
            efeito("tremor curto de 6 quadros", t0, t0 + 6 / FPS)
    if cam["tremores"] and max(cam["z0"], cam["z1"]) < 1.03:
        cam["z0"] = cam["z1"] = 1.03  # sem folga o tremor não aparece

    clarao = re.search(r"quadro de impacto(?: de)? \(?(\d) quadros?", baixo) or \
        re.search(r"quadro de impacto[^;.|]*?\((\d) quadros?\)", baixo)
    if clarao or "quadro de impacto" in baixo:
        n = int(clarao[1]) if clarao else 2
        cam["claroes"] = [(round(t0 * FPS) + k, (0.85, 0.5)[min(k, 1)]) for k in range(n)]
        efeito(f"quadro de impacto ({n} quadros)", t0, t0 + n / FPS)
    return cam


def trecho_do_clipe(linha):
    """Segundos do arquivo que o corte usa (considera o acelerado)."""
    ac = C.get("acelera", {}).get(linha["corte"])
    if ac:
        return ac["de"], ac["de"] + (linha["linha_fim_s"] - linha["linha_ini_s"]) * ac["vel"]
    return linha["arquivo_ini_s"], linha["arquivo_fim_s"]


def movimento_da_geracao(linha, arq):
    """Mede o clipe antes de montar. config["camera"][corte]["geracao"] vale sobre a medida (visto no olho)."""
    gen = analisar(arq, *trecho_do_clipe(linha))
    cfg = C.get("camera", {}).get(linha["corte"], {})
    if "geracao" in cfg:
        gen.update(medido=gen["movimento"], movimento=cfg["geracao"], conferir=False)
        gen["escala"] = cfg.get("escala_geracao", 1.0 if cfg["geracao"] == "parada" else gen["escala"])
    return gen


class Cena:
    def __init__(self, linha):
        self.l = linha
        self.arq = P.arquivo(linha["arquivo"])
        clipe = linha["camada"] == "video_clipe"
        self.gen = movimento_da_geracao(linha, self.arq) if clipe else None
        self.cam = camera(linha, self.gen)
        # 720p e 756×1344: no máximo 120%, peça o manifesto o que pedir
        tam = self.gen["tamanho"] if clipe else Image.open(self.arq).size
        pedido = max(self.cam["z0"], self.cam["z1"])
        self.limitado = None
        if min(tam) <= 756 and pedido > 1.2005:
            self.limitado = round(pedido * 100)
            self.cam["z0"], self.cam["z1"] = min(self.cam["z0"], 1.2), min(self.cam["z1"], 1.2)
            for e in self.cam["efeitos"]:
                if str(self.limitado) in e["tipo"]:
                    e["tipo"] += " (limitado a 120%)"
        self.ini, self.fim = linha["linha_ini_s"], linha["linha_fim_s"]
        self.proc = self.img = None
        self.zmax, self.tam_original = 1.0, None

    def abrir(self):
        if self.l["camada"] == "video_imagem":
            nome = os.path.basename(self.arq)
            pronta = C.get("prontas", {}).get(nome)
            marcas = C.get("retoques", {}).get(nome)
            if pronta:  # cópia já retocada em montagem/imagens: usa como está
                origem = os.path.join(DIR_I, pronta)
            else:
                origem = retocar(self.arq, marcas) if marcas else self.arq
            self.img = Image.open(origem).convert("RGB")
            self.tam_original = self.img.size
        else:
            a, b = self.l["arquivo_ini_s"], self.l["arquivo_fim_s"]
            arq, filtro = self.arq, "fps=30"
            conv = os.path.join(P.montagem, "clipes30", os.path.splitext(os.path.basename(arq))[0] + "_30fps.mp4")
            if os.path.exists(conv):
                arq = conv
            ac = C.get("acelera", {}).get(self.l["corte"])  # {"de": início no clipe, "vel": até 1.8}
            if ac:
                a, b = ac["de"], ac["de"] + (self.fim - self.ini) * ac["vel"]
                filtro = f"setpts=(PTS-STARTPTS)/{ac['vel']},fps=30"
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                "-of", "csv=p=0", arq], capture_output=True, text=True, check=True)
            self.tam = tuple(int(x) for x in r.stdout.strip().split(",")[:2])
            self.tam_original = self.tam
            self.proc = subprocess.Popen(
                ["ffmpeg", "-v", "error", "-nostdin", "-ss", str(a), "-t", str(b - a), "-i", arq, "-an",
                 "-vf", filtro, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
            self.lidos = 0

    def bruto(self, n):
        """n = quadro dentro da cena; segura o último quadro quando o clipe acaba."""
        if self.img is not None and self.proc is None:
            return self.img
        while self.lidos <= n:
            tam = self.tam[0] * self.tam[1] * 3
            buf = self.proc.stdout.read(tam)
            if len(buf) < tam:
                break
            self.img = Image.frombytes("RGB", self.tam, buf)
            self.lidos += 1
        return self.img

    def zoom(self, t):
        c = self.cam
        if c["rampa"]:
            a, dur, curva = c["rampa"]
            p = min(1, max(0, (t - a) / dur))
            if curva == "suave":
                p = 1 - (1 - p) ** 2
        else:
            p = min(1, max(0, (t - self.ini) / (self.fim - self.ini)))
        return c["z0"] + (c["z1"] - c["z0"]) * p

    def quadro(self, n, t):
        im = self.bruto(n)
        c = self.cam
        p = min(1, max(0, (t - self.ini) / (self.fim - self.ini)))
        suave = p * p * (3 - 2 * p)
        z = self.zoom(t)
        self.zmax = max(self.zmax, z)
        ow, oh = im.size
        sw, sh = ow / z, oh / z
        fx, fy = c["foco"]
        if c["pan"]:
            fy = c["pan"][0] + (c["pan"][1] - c["pan"][0]) * suave
        if c.get("pan_x"):
            fx = c["pan_x"][0] + (c["pan_x"][1] - c["pan_x"][0]) * p
        x0, y0 = (ow - sw) * fx, (oh - sh) * fy
        for a, dur, amp, modo in c["tremores"]:
            dt = t - a
            if -1e-6 <= dt < dur - 1e-6:
                forca = 1 - dt / dur * 0.6 if modo == "decai" else 0.15 + 0.85 * dt / dur if modo == "cresce" else 1
                k = amp * forca * ow / W  # amplitude em pixels do quadro final
                quadro_n = round(t * FPS)
                x0 = min(max(0, x0 + k * (1 if quadro_n % 2 else -1) * (0.7 + 0.3 * math.sin(quadro_n * 2.3))), ow - sw)
                y0 = min(max(0, y0 + k * math.sin(quadro_n * 4.1)), oh - sh)
        return im.resize((W, H), Image.LANCZOS, box=(x0, y0, x0 + sw, y0 + sh))


# ---------------------------------------------------------------- gráficos
def peca(nome, chave, gerar):
    """Reaproveita a peça já salva em montagem/graficos; nunca sobrescreve.
    config["pecas"] aponta outro arquivo (ex.: corte dividido); texto diferente gera a versão seguinte."""
    apontada = C.get("pecas", {}).get(nome)
    if apontada:
        return Image.open(os.path.join(DIR_G, apontada)).convert("RGBA")
    feitas = sorted(glob.glob(os.path.join(glob.escape(DIR_G), f"{P.id}_{nome}_v*.png")))
    if feitas:
        img = Image.open(feitas[-1])
        if img.info.get("chave", chave) == chave:  # peças antigas não têm a chave: valem como estão
            return img.convert("RGBA")
    img = gerar()
    info = PngInfo()
    info.add_text("chave", chave)
    img.save(os.path.join(DIR_G, f"{P.id}_{nome}_v{len(feitas) + 1:02d}.png"), pnginfo=info)
    return img


def pronta(l):
    """Peça que o manifesto entrega pronta ("arquivo pronto"): usa o arquivo, sem gerar outra."""
    if "arquivo pronto" in l["detalhe"] and l["arquivo"].lower().endswith(".png"):
        return Image.open(P.arquivo(l["arquivo"])).convert("RGBA")
    return None


def recorte(img, corte=None):
    bb = img.getbbox()
    dx, dy = C.get("desloca", {}).get(corte, (0, 0))
    return img.crop(bb), ((bb[0] + bb[2]) / 2 + dx, (bb[1] + bb[3]) / 2 + dy)


def corte_de(t):
    return next((l["corte"] for l in P.video() if l["linha_ini_s"] <= t < l["linha_fim_s"]), None)


CONHECIDAS = {"grafico_balao", "grafico_caixa_info", "grafico_selo", "grafico_cartao", "grafico_marca_dagua"}
for l in P.linhas:
    if l["camada"].startswith("grafico") and l["camada"] not in CONHECIDAS:
        sys.exit(f"Camada gráfica que a skill ainda não monta: {l['camada']}")
    if l["camada"] == "grafico_balao" and re.search(r"balão (de )?(grito|pensamento|sussurro)", l["detalhe"], re.I):
        sys.exit(f"Tipo de balão ainda não implementado (manual 5.3): {l['detalhe']}")

elementos = []  # (ini, fim, tipo, imagem, centro)
for l in P.camada("grafico_balao"):
    corte, texto = l["corte"], citado(l["detalhe"])
    camada = pronta(l)
    if camada is None:
        pos = C["baloes"][corte]
        camada = peca(f"balao_c{corte}", f"{texto}|{pos}", lambda: G.balao(texto, pos["centro"], pos["ponta"]))
    img, centro = recorte(camada, corte)
    elementos.append((l["linha_ini_s"], l["linha_fim_s"], "balao", img, centro))
for l in P.camada("grafico_caixa_info"):
    texto = citado(l["detalhe"])
    img = pronta(l) or peca(f"caixa_c{l['corte']}", texto, lambda: G.caixa_info(texto))
    elementos.append((l["linha_ini_s"], l["linha_fim_s"], "caixa", img,
                      tuple(C.get("caixas", {}).get(l["corte"], [540, 390]))))
for l in P.camada("grafico_selo"):
    texto = citado(l["detalhe"]).upper() or re.search(r"Selo ([A-ZÀ-Ú ]+[A-ZÀ-Ú])", l["detalhe"])[1]
    img = pronta(l) or peca(f"selo_c{l['corte']}", texto, lambda: G.selo(texto))
    elementos.append((l["linha_ini_s"], l["linha_fim_s"], "selo", img, tuple(C["selos"][l["corte"]])))
logo = os.path.join(P.raiz, "05_Marca", "marca_logo_horizontal_mono-clara_v01.png")
cartoes = []
for i, l in enumerate(P.camada("grafico_cartao"), 1):
    texto, chamada = citado(l["detalhe"]), C.get("chamada", "Segue @aventurasdequinta")
    camada = pronta(l) or peca(f"cartao_{i}", f"{texto}|{chamada}", lambda: G.cartao(texto, logo, chamada))
    img, centro = recorte(camada, f"cartao_{i}")
    cartoes.append((l["linha_ini_s"], l["linha_fim_s"], "cartao", img, centro))

# marca d'água do manual (5.7): peça de quadro inteiro, sem reescalar, do começo ao fim
arq_marca = P.arquivo(P.camada("grafico_marca_dagua")[0]["arquivo"])
marca = Image.open(arq_marca).convert("RGBA")
if marca.size != (W, H):
    sys.exit(f"O manifesto aponta uma marca d'água antiga ({os.path.basename(arq_marca)}). "
             "Use marca_marcadagua_video-1080x1920_v02.png.")
AREA_MARCA = marca.getchannel("A").getbbox()


def sobre_a_marca():
    """Peças que encostam na marca d'água (precisam mudar de lugar)."""
    achadas = []
    for a, b, tipo, img, (cx, cy) in elementos + cartoes:
        x0, y0 = round(cx - img.width / 2), round(cy - img.height / 2)
        reg = img.getchannel("A").crop((AREA_MARCA[0] - x0, AREA_MARCA[1] - y0, AREA_MARCA[2] - x0, AREA_MARCA[3] - y0))
        if reg.point(lambda v: 255 if v > 60 else 0).getbbox():
            achadas.append(f"{tipo} em {a:.2f}s")
    return achadas


LIGACAO = set("a o e de da do um uma que com no na em por pelo pela se os as ao à é mas já não sem".split())


def grupos_de_legenda():
    sem = [(l["linha_ini_s"], l["linha_fim_s"]) for l in P.camada("audio_dublagem", "grafico_balao", "silencio")]
    sem += [(l["linha_ini_s"], l["linha_fim_s"]) for l in P.video() if re.search(r"sem legenda(?! no silêncio| nova)", l["detalhe"], re.I)]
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


def desenhar_folha():
    k = 4
    img = Image.new("RGBA", (96 * k, 96 * k))
    d = ImageDraw.Draw(img)
    contorno = [(8, 52), (22, 30), (40, 22), (50, 27), (62, 18), (66, 30), (84, 30), (78, 44), (90, 56), (68, 60),
                (60, 74), (42, 70), (24, 72), (20, 60)]
    d.polygon([(x * k, y * k) for x, y in contorno], fill=(176, 122, 58, 255))
    d.line([(x * k, y * k) for x, y in contorno + contorno[:1]], fill=(62, 40, 24, 255), width=4 * k, joint="curve")
    for a, b in [((4, 56), (76, 40)), ((32, 50), (38, 32)), ((48, 46), (60, 64)), ((58, 44), (62, 30))]:
        d.line([(a[0] * k, a[1] * k), (b[0] * k, b[1] * k)], fill=(62, 40, 24, 255), width=3 * k)
    return img.resize((96, 96), Image.LANCZOS)


FOLHA = desenhar_folha()


def folha(q, cfg, p):
    """Rola da esquerda para a direita, quicando no chão; poses de 2 em 2 quadros."""
    p = round(p * cfg.get("passos", 40)) / cfg.get("passos", 40)
    x = cfg["x0"] + (cfg["x1"] - cfg["x0"]) * p
    pulo = abs(math.sin(p * math.pi * 5))
    y = cfg["y"] - 46 * pulo
    sombra = Image.new("RGBA", q.size)
    r = 34 - 10 * pulo
    ImageDraw.Draw(sombra).ellipse([x - r, cfg["y"] + 34, x + r, cfg["y"] + 46], fill=(40, 28, 16, 80))
    q.paste(sombra, (0, 0), sombra)
    img = FOLHA.rotate(-p * 1500, Image.BICUBIC)
    img = escalar(img, cfg.get("tam", 1))
    q.paste(img, (round(x - img.width / 2), round(y - img.height / 2)), img)


# ---------------------------------------------------------------- quadros
CENAS = []


def render(destino_quadros=None):
    cenas = CENAS[:] = [Cena(l) for l in P.video()]
    # registro da análise de cada clipe, feito antes de montar o primeiro quadro
    with open(os.path.join(P.montagem, "camera_clipes.json"), "w", encoding="utf-8") as f:
        json.dump({c.l["corte"]: {"arquivo": os.path.basename(c.arq), **c.gen} for c in cenas if c.gen},
                  f, ensure_ascii=False, indent=1)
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
            if c.l["corte"] in C.get("folha", {}):
                q = q.copy()
                folha(q, C["folha"][c.l["corte"]], (t - c.ini) / (c.fim - c.ini))
            ultimo = q.copy()
            for quadro_n, forca in c.cam["claroes"]:
                if quadro_n == n:
                    q = Image.blend(q, Image.new("RGB", q.size, (255, 246, 214)), forca)
            sobrepor(q, t)
            escurece = (t - (FIM_H - 0.35)) / 0.7
            if escurece > 0:
                q = Image.blend(q, Image.new("RGB", q.size, (24, 12, 36)), min(1, escurece) * 0.72)
            q.paste(marca, (0, 0), marca)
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
            q.paste(marca, (0, 0), marca)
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
    if not achados:
        return None
    leia = os.path.join(P.raiz, "06_Sons", "LEIA-ME.md")
    tabela = open(leia, encoding="utf-8").read().split("## Origem e licença")[-1] if os.path.exists(leia) else ""
    if not re.search(rf"^\|\s*{re.escape(nome)}\s*\|[^|\n]+\|[^|\n]*\S[^|\n]*\|", tabela, re.M):
        sys.exit(f"Som sem licença anotada em 06_Sons/LEIA-ME.md: {nome}")
    return achados[0]


def mixar():
    n = int(round(FIM * SR))
    voz, fx, mus = np.zeros(n, np.float32), np.zeros(n, np.float32), np.zeros(n, np.float32)
    limpeza = "highpass=f=75,afftdn=nr=10:nf=-50,acompressor=threshold=-24dB:ratio=3:attack=8:release=140:knee=4"
    for l in narracoes:
        x = ler(arquivo_de_voz(l), limpeza)
        a, b = max(0, l["arquivo_ini_s"] - 0.06), l["arquivo_fim_s"] + 0.14
        x = x[int(a * SR):int(b * SR)]
        alvo = -22 if l["camada"] == "audio_efeito_voz" else -17
        x *= 10 ** ((alvo - rms_db(x)) / 20)
        x = limitar(x)
        somar(voz, fade(x, 0.02, 0.08), l["linha_ini_s"] - (l["arquivo_ini_s"] - a))
    banco = sons.gerar()
    solto = np.zeros(n, np.float32)  # "no_silencio": soa mesmo dentro de um silêncio marcado
    for item in C.get("efeitos", []):
        quando, nome, db = item[:3]
        somar(solto if "no_silencio" in item[3:] else fx, banco[nome] * 10 ** (db / 20), tempo(quando))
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
    mix = voz + fx + mus + solto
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
       "-b:a", "192k", "-ar", str(SR), "-ac", "2", "-movflags", "+faststart", "-t", f"{FIM:.3f}", saida)

# ---------------------------------------------------------------- conferência


def marca_em_todos_os_quadros(video):
    """Compara, quadro a quadro, a área opaca da marca d'água com o arquivo da marca."""
    a = np.array(marca, np.float32)
    ys, xs = np.nonzero(a[..., 3] > 200)
    y0, x0 = ys.min() // 2 * 2, xs.min() // 2 * 2
    h, w = (ys.max() + 2 - y0) // 2 * 2, (xs.max() + 2 - x0) // 2 * 2
    m = a[y0:y0 + h, x0:x0 + w, 3] > 230
    ref = a[y0:y0 + h, x0:x0 + w, :3][m]
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-i", video, "-vf", f"format=rgb24,crop={w}:{h}:{x0}:{y0}",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    total = com = 0
    while True:
        buf = proc.stdout.read(w * h * 3)
        if len(buf) < w * h * 3:
            break
        total += 1
        com += np.abs(np.frombuffer(buf, np.uint8).reshape(h, w, 3)[m].astype(np.float32) - ref).mean() < 25
    proc.wait()
    return int(com), total


i, tp = medir(saida)
ncortes = len(P.video())
nimg = len(P.camada("video_imagem"))
pimg = round(100 * nimg / ncortes, 1)
com_marca, nquadros = marca_em_todos_os_quadros(saida)
ampliacao = {c.l["corte"]: {"pct": round(c.zmax * 100), "arquivo": os.path.basename(c.arq),
                            "origem": "x".join(map(str, c.tam_original))} for c in CENAS}
acima = [k for c, (k, v) in zip(CENAS, ampliacao.items()) if v["pct"] > 120 and min(c.tam_original) <= 756]
com_movimento = [{"corte": c.l["corte"], "arquivo": os.path.basename(c.arq), "geracao": c.gen["movimento"],
                  "ampliacao_da_geracao_pct": round(c.gen["escala"] * 100),
                  "pedido": (re.search(r"CÂMERA \(montagem\):\s*([^|]+)", c.l["detalhe"]) or [None, ""])[1].strip(),
                  "acrescentado": "; ".join(e["tipo"] for e in c.cam["efeitos"]) or "nada",
                  "notas": c.cam["notas"]}
                 for c in CENAS if c.gen and c.gen["movimento"] != "parada"]
no_olho = [c.l["corte"] for c in CENAS if c.gen and c.gen["conferir"]]
clipes_acima = [k for c, (k, v) in zip(CENAS, ampliacao.items()) if c.gen and v["pct"] > 120]
pclip = round(100 - pimg, 1)
sonda = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,sample_rate,channels", "-of", "json", saida],
                       capture_output=True, text=True, check=True)
fluxos = {f["codec_type"]: f for f in json.loads(sonda.stdout)["streams"]}
por90 = round(ncortes * 90 / FIM_H, 1)
rel = {
    "arquivo": saida, "manifesto": os.path.basename(P.manifesto), "marca_dagua": os.path.basename(arq_marca),
    "video": f"{fluxos['video']['width']}x{fluxos['video']['height']} {fluxos['video']['r_frame_rate']} fps",
    "audio": f"{fluxos['audio']['sample_rate']} Hz, {fluxos['audio']['channels']} canais",
    "imagens_paradas": nimg, "clipes": ncortes - nimg, "percentual_imagens": pimg,
    "percentual_clipes": pclip, "clipes_na_faixa_60_70": 60 <= pclip <= 70,
    "clipes_com_movimento_da_geracao": com_movimento, "clipes_para_conferir_no_olho": no_olho,
    "clipes_acima_de_120": clipes_acima,
    "limitados_a_120": [f"corte {c.l['corte']}: pedia {c.limitado}%" for c in CENAS if c.limitado],
    "imagens_diferentes": len({l["arquivo"] for l in P.camada("video_imagem")}),
    "audio_dos_clipes": "nenhum: os clipes são lidos com -an",
    "fontes_de_voz": [os.path.basename(arquivo_de_voz(l)) for l in narracoes], "pecas_sobre_a_marca": sobre_a_marca(),
    "alertas": ([] if 25 <= por90 <= 40 else ["ritmo fora de 25 a 40 cortes por 90 s"])
               + ([] if 60 <= pclip <= 70 else ["clipes fora de 60 a 70%"])
               + ([f"conferir no olho o movimento de câmera nos cortes {', '.join(no_olho)}"] if no_olho else [])
               + ([f"ampliação acima de 120% nos cortes {', '.join(acima)}"] if acima else [])
               + ([] if com_marca == nquadros else [f"marca d'água ausente em {nquadros - com_marca} quadros"])
               + ([] if abs(i + 14) <= 0.5 and tp <= -1 else ["volume fora de -14 LUFS / -1 dBTP"])
               + [f"{aviso} no corte {corte}" for corte, aviso in C.get("alerta_contato", {}).items()], "duracao_s": round(FIM, 2), "historia_s": round(FIM_H, 2), "cortes": ncortes,
    "cortes_por_90s": por90, "cortes_na_faixa_25_40": 25 <= por90 <= 40, "lufs": i, "pico_dbtp": tp,
    "marca_dagua_nos_quadros": f"{com_marca} de {nquadros}",
    "maior_ampliacao_pct": max(v["pct"] for v in ampliacao.values()),
    "ampliacao_maxima_por_corte": ampliacao, "cortes_acima_de_120": acima,
    "efeitos_de_camera": [e for c in CENAS for e in c.cam["efeitos"]],
    "legendas_em_corte_sem_legenda": sum(1 for a, b, *_ in LEGENDAS for l in P.video()
                                         if re.search(r"sem legenda(?! no silêncio| nova)", l["detalhe"], re.I)
                                         and a < l["linha_fim_s"] - 0.01 and b > l["linha_ini_s"] + 0.01),
    "umbigo_no_gentil": C.get("alerta_contato", {}) or "nenhum visto na conferência dos quadros",
    "legendas": len(LEGENDAS),
    "legendas_durante_dublagem": sum(1 for a, b, *_ in LEGENDAS for l in P.camada("audio_dublagem")
                                     if a < l["linha_fim_s"] and b > l["linha_ini_s"]),
    "legendas_durante_balao": sum(1 for a, b, *_ in LEGENDAS for l in P.camada("grafico_balao")
                                  if a < l["linha_fim_s"] - 0.01 and b > l["linha_ini_s"] + 0.01),
    "legendas_durante_silencio": sum(1 for a, b, *_ in LEGENDAS for l in P.camada("silencio")
                                     if a < l["linha_fim_s"] - 0.01 and b > l["linha_ini_s"] + 0.01),
    "sons_externos_usados": usados, "sons_externos_faltando": sorted(set(faltam)),
}


def imagem_de_contato(destino, colunas=8):
    """Um quadro por corte do vídeo pronto (e um por cartão), com número e tempo."""
    pontos = [(l["corte"], l["linha_ini_s"], l["linha_ini_s"] + 0.6 * (l["linha_fim_s"] - l["linha_ini_s"]))
              for l in P.video()] + [("enc", a, a + 0.7 * (b - a)) for a, b, *_ in cartoes]
    lw, lh = 270, 480
    folha_ = Image.new("RGB", (colunas * lw, -(-len(pontos) // colunas) * (lh + 34)), (30, 20, 40))
    d = ImageDraw.Draw(folha_)
    fonte = G.fonte("apoio", 24)
    for i, (corte, ini, t) in enumerate(pontos):
        b = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{t:.3f}", "-i", saida, "-frames:v", "1", "-vf",
                            f"scale={lw}:{lh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        x, y = (i % colunas) * lw, (i // colunas) * (lh + 34)
        folha_.paste(Image.frombytes("RGB", (lw, lh), b), (x, y + 34))
        d.text((x + 8, y + 4), f"{corte}  ·  {ini:.2f} s", font=fonte, fill=(245, 232, 200))
        aviso = C.get("alerta_contato", {}).get(corte)
        if aviso:  # alerta visual (ex.: umbigo no Gentil)
            d.rectangle([x, y + 34, x + lw - 1, y + 34 + lh - 1], outline=(230, 40, 40), width=8)
            d.rectangle([x + 8, y + 42, x + lw - 9, y + 76], fill=(230, 40, 40))
            d.text((x + 16, y + 46), aviso, font=fonte, fill=(255, 255, 255))
    folha_.save(destino, quality=90)


contato = os.path.join(P.montagem, f"{P.id}_{versao}_contato.jpg")
imagem_de_contato(contato)
rel["imagem_de_contato"] = os.path.basename(contato)
with open(os.path.join(P.montagem, f"{P.id}_{versao}_conferencia.json"), "w", encoding="utf-8") as f:
    json.dump(rel, f, ensure_ascii=False, indent=1)
with open(os.path.join(P.trabalho, "legendas_tempos.txt"), "w", encoding="utf-8") as f:
    for a, b, _, p in LEGENDAS:
        f.write(f"{a:7.2f} {b:7.2f}  {' '.join(t for t, _ in p)}\n")
print(json.dumps(rel, ensure_ascii=False, indent=1))
