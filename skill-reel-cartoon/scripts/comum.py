"""Leitura do projeto: manifesto (fonte dos tempos), faixas.json e caminhos da parte."""
import csv, glob, json, os, re, subprocess, sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTES = os.path.join(SKILL, "fontes")
W, H, FPS, SR = 1080, 1920, 30, 48000


def mais_novo(padrao):
    achados = glob.glob(padrao)
    if not achados:
        sys.exit(f"Não encontrei: {padrao}")
    return max(achados, key=lambda p: int(re.findall(r"_v(\d+)", p)[-1]))


class Parte:
    def __init__(self, pasta, manifesto=None):
        self.pasta = os.path.abspath(pasta)
        self.raiz = os.path.abspath(os.path.join(self.pasta, "..", "..", ".."))
        self.montagem = os.path.join(self.pasta, "montagem")
        self.trabalho = os.path.join(self.montagem, "trabalho")
        self.manifesto = (os.path.join(self.pasta, manifesto) if manifesto else
                          mais_novo(os.path.join(glob.escape(self.pasta), "rot_*_manifesto-edicao_v*.csv")))
        m = re.search(r"rot_(ep\d+)_(p\d+[a-z]*)_", os.path.basename(self.manifesto))
        self.ep, self.num = m.group(1), m.group(2)
        self.id = f"{self.ep}_{self.num}"
        with open(self.manifesto, encoding="utf-8-sig", newline="") as f:
            self.linhas = list(csv.DictReader(f))
        for l in self.linhas:
            for c in ("arquivo_ini_s", "arquivo_fim_s", "linha_ini_s", "linha_fim_s"):
                l[c] = float(l[c]) if l[c] else None
        with open(os.path.join(self.montagem, "faixas.json"), encoding="utf-8") as f:
            self.faixas = json.load(f)["faixas"]
        cfg = os.path.join(self.montagem, "config_montagem.json")
        self.config = json.load(open(cfg, encoding="utf-8")) if os.path.exists(cfg) else {}
        self.id = self.config.get("id", self.id)  # ex.: "ep01_p2t" num teste com manifesto sem o "t"

    def camada(self, *nomes):
        return [l for l in self.linhas if l["camada"] in nomes]

    def video(self):
        return sorted(self.camada("video_clipe", "video_imagem"), key=lambda l: l["linha_ini_s"])

    def fim_historia(self):
        return max(l["linha_fim_s"] for l in self.video())

    def fim_total(self):
        cartoes = self.camada("grafico_cartao")
        return max([l["linha_fim_s"] for l in cartoes] + [self.fim_historia()])

    def arquivo(self, caminho):
        """Caminho do manifesto; se a pasta do projeto mudou de lugar, procura dentro da raiz atual."""
        if os.path.exists(caminho):
            return caminho
        partes = caminho.replace("\\", "/").split("/")
        for i in range(1, len(partes)):
            alt = os.path.join(self.raiz, *partes[i:])
            if os.path.exists(alt):
                return alt
        sys.exit(f"Arquivo do manifesto não existe: {caminho}")


def citado(detalhe):
    """Primeiro texto entre aspas simples da coluna detalhe."""
    m = re.search(r"'(.+?)'(?=\W|$)", detalhe)
    return m.group(1) if m else ""


def ffmpeg(*args, **kw):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", *args], check=True, **kw)
