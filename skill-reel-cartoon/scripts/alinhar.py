"""Realinha o tempo de cada palavra pelo áudio (não mexe em cortes).

Uso: python alinhar.py <pasta da parte>
O texto vem do faixas.json; o tempo vem do Whisper large-v3 (DTW) conferido com as pausas reais.
Sai: montagem/legendas_alinhadas.json  (o faixas.json não é alterado).
"""
import difflib, json, os, re, shutil, subprocess, sys
from comum import Parte, ffmpeg

MODELO = os.path.expanduser("~/.cache/whisper-cpp/ggml-large-v3.bin")


def norm(s):
    return re.sub(r"[^\wà-úç]", "", s.lower())


def transcrever(p, ids):
    pasta = os.path.join(p.trabalho, "asr")
    os.makedirs(pasta, exist_ok=True)
    faltam = []
    for i in ids:
        wav = os.path.join(pasta, f"{i}.wav")
        orig = os.path.join(p.montagem, "audio", f"{i}.wav")
        if not os.path.exists(wav) or os.path.getmtime(orig) > os.path.getmtime(wav):
            shutil.copy(orig, wav)
        js = wav + ".json"
        if not os.path.exists(js) or os.path.getmtime(wav) > os.path.getmtime(js):
            faltam.append(f"{i}.wav")
    if faltam:
        cli = shutil.which("whisper-cli") or os.path.expanduser("~/tools/whisper-cpp/Release/whisper-cli.exe")
        subprocess.run([cli, "-m", os.environ.get("WHISPER_MODEL", MODELO), "-l", "pt", "-t", "16",
                        "-nfa", "--dtw", "large.v3", "-ojf", *faltam], cwd=pasta, check=True,
                       capture_output=True)
    return pasta


def palavras_asr(js):
    d = json.load(open(js, encoding="utf-8", errors="replace"))
    ws = []
    for seg in d["transcription"]:
        for t in seg["tokens"]:
            x = t["text"]
            if x.startswith("[_") or not x.strip():
                continue
            dtw = t.get("t_dtw", -1)
            fim = dtw / 100 if dtw >= 0 else t["offsets"]["to"] / 1000
            if x.startswith(" ") or not ws:
                ws.append({"p": x.strip(), "fins": [fim]})
            else:
                ws[-1]["p"] += x
                ws[-1]["fins"].append(fim)
    # pontuação solta não é palavra
    return [{"p": w["p"], "fim": max(w["fins"])} for w in ws if norm(w["p"])]


def ilhas_de_fala(wav, total):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", "silencedetect=noise=-38dB:d=0.16",
                        "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    ini = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    fim = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    fim += [total] * (len(ini) - len(fim))
    ilhas, t = [], 0.0
    for a, b in zip(ini, fim):
        if a - t > 0.08:
            ilhas.append((t, a))
        t = b
    if total - t > 0.08:
        ilhas.append((t, total))
    # pausa curta é consoante dentro da palavra (flo-res-ta), não pausa de fala
    juntas = ilhas[:1]
    for a, b in ilhas[1:]:
        if a - juntas[-1][1] < 0.28:
            juntas[-1] = (juntas[-1][0], b)
        else:
            juntas.append((a, b))
    return juntas


def silabas(p):
    return max(1, len(re.findall(r"[aeiouáéíóúâêôãõà]+", p.lower())))


def alinhar(faixa, asr, ilhas):
    pal = faixa["palavras"]
    a = [norm(w["p"]) for w in pal]
    b = [norm(w["p"]) for w in asr]
    fim = [None] * len(pal)
    casadas = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        # "replace" do mesmo tamanho é a mesma palavra dita ou escrita um pouco diferente
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                fim[i1 + k] = asr[j1 + k]["fim"]
            casadas += i2 - i1 if op == "equal" else 0
    # palavras sem par: interpola entre as vizinhas, pesando por sílabas
    ancora_ini, ancora_fim = ilhas[0][0], ilhas[-1][1]
    i = 0
    while i < len(pal):
        if fim[i] is None:
            j = i
            while j < len(pal) and fim[j] is None:
                j += 1
            t0 = fim[i - 1] if i else ancora_ini
            t1 = fim[j] if j < len(pal) else ancora_fim
            pesos = [silabas(pal[k]["p"]) for k in range(i, j)]
            soma = sum(pesos) + (silabas(pal[j]["p"]) if j < len(pal) else 0)
            ac = 0
            for k in range(i, j):
                ac += pesos[k - i]
                fim[k] = t0 + (t1 - t0) * ac / soma
            i = j
        i += 1
    # cada palavra pertence à ilha onde termina; as bordas da ilha mandam no início e no fim
    dono = []
    for f in fim:
        k = min(range(len(ilhas)), key=lambda n: 0 if ilhas[n][0] <= f <= ilhas[n][1] + 0.08
                else min(abs(f - ilhas[n][0]), abs(f - ilhas[n][1])))
        dono.append(max(k, dono[-1] if dono else 0))
    saida = []
    for i, w in enumerate(pal):
        ia, ib = ilhas[dono[i]]
        primeira = i == 0 or dono[i - 1] != dono[i]
        ultima = i == len(pal) - 1 or dono[i + 1] != dono[i]
        ini = ia if primeira else saida[-1]["fim"]
        f = ib if ultima else min(max(fim[i], ini + 0.06), ib)
        saida.append({**w, "ini": round(ini, 3), "fim": round(max(f, ini + 0.06), 3)})
    return saida, casadas


def main():
    p = Parte(sys.argv[1])
    ids = [i for i, f in p.faixas.items() if f["tipo"] in ("narracao", "dublagem")]
    pasta = transcrever(p, ids)
    saida, relatorio = {}, []
    for i in ids:
        wav = os.path.join(pasta, f"{i}.wav")
        asr = palavras_asr(wav + ".json")
        pal, casadas = alinhar(p.faixas[i], asr, ilhas_de_fala(wav, p.faixas[i]["total"]))
        difs = [abs(x["ini"] - y["ini"]) for x, y in zip(pal, p.faixas[i]["palavras"])]
        saida[i] = pal
        relatorio.append((i, casadas, len(pal), max(difs), " ".join(w["p"] for w in asr)))
    with open(os.path.join(p.montagem, "legendas_alinhadas.json"), "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    for i, c, n, d, texto in relatorio:
        print(f"{i:8} casadas {c}/{n}  maior correção {d:.2f}s  | ouvido: {texto}")


if __name__ == "__main__":
    main()
