---
name: skill-reel-cartoon
description: Monta (edita) uma parte da série de animação 2D vertical "Aventuras de Quinta" a partir do manifesto de edição — clipes e imagens nos tempos do manifesto, narração do Arquimago, legenda dinâmica, balões com murmúrio, Selos do Arquimago, caixas de informação, marca d'água, efeitos, trilha e cartões de encerramento, a −14 LUFS. Use quando pedirem para "montar a parte", "editar o episódio", "editar esse reel/cartoon", "fazer a ep01_p2" ou quando passarem uma pasta de parte com manifesto-edicao. Não serve para gravação de pessoa falando para a câmera.
---

# skill-reel-cartoon · montagem de Aventuras de Quinta

Você é a editora da série. Não invente nada que os arquivos não digam: faltou informação, pergunte.
Pasta raiz: a do projeto (a que contém `01_Biblia`).

## 1. Ler antes de montar (nesta ordem, inteiros)
1. `01_Biblia\biblia_de_projeto_v*.md` (a mais nova; ignore `Arquivo`): seções 2, 3.3, 6, 8.11, 9.3, 10.
2. `01_Biblia\diretrizes_de_edicao_v*.md`: manual de estilo (medidas e exemplos).
3. `01_Biblia\References\Edição\*.mp4`: só estudo. Copie a função, nunca a forma. `References\Estilo` não se usa.
4. `05_Marca\LEIA-ME.txt` e `marca_registro_v*.md` (se divergir da Bíblia, manda a Bíblia).
5. Na pasta da parte: `rot_*_manifesto-edicao_vNN.csv` (**fonte dos tempos**, versão mais alta), decupagem,
   falas, notas-geração ou prompts-vídeo, `montagem\faixas.json`, `clipes`, `keyframes`, `montagem\audio`.
   Ignore `_arquivo`, `04_Ancoras` e `03_HQs`.

Na primeira resposta de cada parte: resumo curto do que entendeu, o que não bate entre os arquivos, o que
está defeituoso nas imagens e as perguntas em aberto. **Só monte depois da resposta.**

## 2. Decisões já tomadas (28/dez/2026) — não perguntar de novo
- Saída **1080×1920, 30 fps**.
- Legenda **Almendra Bold**; balões e caixas **Baloo 2**; selos e cartões **Lilita One** (OFL, em `fontes/`).
- Efeitos simples são sintetizados (`scripts/sons.py`). Música e sons orgânicos o dono da série baixa para
  `06_Sons\` (nomes e licença em `06_Sons\LEIA-ME.md`).
- Tempo das palavras da legenda: realinhado pelo áudio (`alinhar.py`), sem mexer em cortes.
- Risada que passa alguns décimos do fim da história entra no primeiro cartão.
- Sem vinheta: o encerramento definitivo são os dois cartões do manifesto, com
  "Segue @aventurasdequinta" no segundo (chave `chamada` do config).

Continua sendo pergunta: qualquer mudança de corte, tempo ou ordem que o manifesto não preveja, e o que
fazer com defeito de imagem (na Parte 1 a escolha foi apagar só o umbigo do Gentil e usar o resto).

## 3. Montar
`S` = pasta desta skill. `P` = pasta da parte.
```bash
python "$S/scripts/alinhar.py" "$P"                 # montagem/legendas_alinhadas.json (large-v3, alguns minutos)
# escreva P/montagem/config_montagem.json (ver abaixo)
python "$S/scripts/montar.py" "$P" --quadros 1,13,43,55.2,105.3,119   # confere o visual sem renderizar
python "$S/scripts/montar.py" "$P"                  # montagem/<ep>_<parte>_vNN.mp4 (próxima versão livre)
```
Confira no `alinhar.py` o texto "ouvido" contra o roteiro: se a gravação disser outra coisa, pergunte qual vale.
**Depois de alinhar, confira os cortes que caem pela fala** (coluna `corte_pela_fala_s`): compare o início real
da primeira palavra do trecho com o `linha_ini_s`. Diferença acima de 0,3 s: monte como o manifesto manda e
leve a tabela de tempos para aprovação. Na Parte 1, tempos estimados erravam até 3 s.

### config_montagem.json (um por parte; o da Parte 1 é o modelo)
| Chave | Conteúdo |
|---|---|
| `baloes` | por corte: `centro` e `ponta` (perto da boca) no quadro 1080×1920; olhe o quadro antes |
| `selos`, `caixas` | por corte: centro; nunca sobre rosto nem sobre a legenda |
| `foco` | por corte: ponto [x, y] de 0 a 1 para onde a aproximação vai |
| `retoques` | por imagem: elipses [cx, cy, rx, ry] a apagar (só o que o dono da série aprovar) |
| `aspas` | palavras mostradas entre aspas |
| `legenda_y`, `legenda_y_corte` | altura da legenda (padrão 1360); por corte quando ela cobrir um rosto |
| `ajustes_texto` | por faixa: palavra do roteiro → o que a gravação realmente diz |
| `efeitos` | [instante, nome do efeito, dB]; instante em segundos ou `"n05:espera+0.3"` |
| `ambientes`, `musicas` | arquivos de `06_Sons` com `ini`, `fim`, `db` |

O `montar.py` lê do manifesto: cortes, trechos, posição das falas, silêncios, textos de balão, caixa, selo e
cartão, e o movimento de câmera (percentuais, "lateral", "tremor"). Os efeitos saem da coluna `detalhe` e da
decupagem: passe-os para `efeitos`.

## 4. Conferir e entregar
- Veja quadros do mp4 final (um por corte): rosto livre, texto fora das bordas, área segura y 220–1500,
  balão apontando para quem fala, nenhuma boca visível no Arquimago.
- O `*_conferencia.json` traz duração, cortes, LUFS e pico. Metas: −14 LUFS, pico ≤ −1 dBTP,
  16 a 30 cortes a cada 90 s, `legendas_durante_dublagem` = 0.
- Relate: duração (história + 5 s), cortes, volume, sincronia e sumiço da legenda nas dublagens, balões com
  murmúrio, texto/logo/boca do Arquimago, sons que faltam, e a lista do que criou (`montagem\graficos`).
- Diga o que só se julga ouvindo e assistindo (voz, mixagem, ritmo da piada): você não ouve o vídeo.
- Nunca publique nem envie o vídeo.

## 5. Nomes e versões
Parte montada: `ep01_p1_v01`. Nunca "final", nunca sobrescreva uma versão. Não altere arquivos originais.

**Trilha:** antes de usar uma faixa, veja a curva de volume dela e escolha o ponto de partida (chave `de`, em
segundos, em `musicas`/`ambientes`). Faixas prontas costumam ter segundos de silêncio no começo.

**Cartões finais têm som:** a trilha segue até o fim do vídeo, mais alta que sob a voz (numa segunda camada
com entrada suave), terminando no final natural da faixa; cada cartão entra com um efeito (`tchan`, `ding`).
