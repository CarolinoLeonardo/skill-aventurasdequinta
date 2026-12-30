"""Compara duas montagens: quadros lado a lado a cada 2 s e os números de cada uma.

Uso: python comparar.py A.mp4 manifestoA.csv B.mp4 manifestoB.csv saida.jpg [conferencia_de_B.json]
Só lê os vídeos e manifestos; grava a imagem e, se pedido, acrescenta "comparacao" na conferência de B.
"""
import csv, json, os, re, subprocess, sys
from PIL import Image, ImageDraw
import graficos as G
from comum import SKILL


def numeros(video, manifesto):
    linhas = list(csv.DictReader(open(manifesto, encoding="utf-8-sig", newline="")))
    cortes = [(l["camada"], float(l["linha_ini_s"]), float(l["linha_fim_s"])) for l in linhas
              if l["camada"] in ("video_clipe", "video_imagem")]
    historia = max(b for _, _, b in cortes)
    planos = sorted(b - a for _, a, b in cortes)
    img = sum(c == "video_imagem" for c, _, _ in cortes)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", video, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace").stderr
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                         capture_output=True, text=True, check=True).stdout
    n = len(cortes)
    return {"arquivo": os.path.basename(video), "manifesto": os.path.basename(manifesto),
            "cortes": n, "cortes_por_90s": round(n * 90 / historia, 1),
            "imagens": img, "clipes": n - img, "percentual_imagens": round(100 * img / n, 1),
            "percentual_clipes": round(100 * (n - img) / n, 1),
            "plano_medio_s": round(historia / n, 2), "plano_mais_curto_s": round(planos[0], 2),
            "plano_mais_longo_s": round(planos[-1], 2), "historia_s": round(historia, 2),
            "duracao_s": round(float(dur), 2), "lufs": float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])}


def quadros(video, lw, lh):
    """Um quadro a cada 2 s (0, 2, 4...)."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", video, "-vf",
                        f"select='not(mod(n\\,60))',scale={lw}:{lh}", "-fps_mode", "vfr", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    n = lw * lh * 3
    return [Image.frombytes("RGB", (lw, lh), r[i:i + n]) for i in range(0, len(r), n)]


def main():
    va, ma, vb, mb, saida = sys.argv[1:6]
    raiz = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(mb)), "..", "..", ".."))
    G.usar_fontes(os.path.join(raiz, "05_Marca", "fontes"))
    a, b = numeros(va, ma), numeros(vb, mb)
    lw, lh, col, topo, alt = 216, 384, 6, 70, 34
    fa, fb = quadros(va, lw, lh), quadros(vb, lw, lh)
    n = max(len(fa), len(fb))
    lp = 2 * lw + 24
    folha = Image.new("RGB", (col * lp, topo + -(-n // col) * (lh + alt)), (30, 20, 40))
    d = ImageDraw.Draw(folha)
    fonte, grande = G.fonte("apoio", 22), G.fonte("apoio", 30)
    d.text((16, 16), f"Esquerda: {a['arquivo']}    ·    Direita: {b['arquivo']}    ·    mesmo instante, a cada 2 s",
           font=grande, fill=(245, 232, 200))
    for i in range(n):
        x, y = (i % col) * lp + 8, topo + (i // col) * (lh + alt)
        d.text((x + 4, y + 4), f"{2 * i} s", font=fonte, fill=(245, 232, 200))
        for k, f in enumerate((fa, fb)):
            if i < len(f):
                folha.paste(f[i], (x + k * (lw + 4), y + alt))
    folha.save(saida, quality=88)
    rel = {"A": a, "B": b, "imagem": os.path.basename(saida)}
    if len(sys.argv) > 6:
        c = json.load(open(sys.argv[6], encoding="utf-8"))
        c["comparacao"] = rel
        json.dump(c, open(sys.argv[6], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rel, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
