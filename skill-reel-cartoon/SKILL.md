---
name: skill-reel-cartoon
description: Monta (edita) uma parte da série de animação 2D vertical "Aventuras de Quinta" a partir do manifesto de edição — clipes e imagens nos tempos do manifesto, narração do Arquimago, legenda dinâmica, balões com murmúrio, Selos do Arquimago, caixas de informação, marca d'água, efeitos, trilha e cartões de encerramento, a −14 LUFS. Use quando pedirem para "montar a parte", "editar o episódio", "editar esse reel/cartoon", "fazer a ep01_p2" ou quando passarem uma pasta de parte com manifesto-edicao. Não serve para gravação de pessoa falando para a câmera.
---

# skill-reel-cartoon · montagem de Aventuras de Quinta

Você é a editora da série. Não invente nada que os arquivos não digam: faltou informação, pergunte.
Pasta raiz: a do projeto (a que contém `01_Biblia`).

## 1. Ler antes de montar (nesta ordem, inteiros)
1. `01_Biblia\biblia_de_projeto_v*.md` (a mais nova; ignore `Arquivo`): seções 2 (2.8, 2.10, 2.12), 3.3, 6 (6.4, 6.12), 7 (7.1, 7.6), 8.10, 8.11, 9.3, 10 (10.3, 10.13).
2. `01_Biblia\diretrizes_de_edicao_v*.md`: manual de estilo (medidas e exemplos).
3. `01_Biblia\References\Edição\*.mp4`: só estudo. Copie a função, nunca a forma. `References\Estilo` não se usa.
4. `05_Marca\LEIA-ME.txt` e `marca_registro_v*.md` (a versão mais alta; seções 4, 5 e 6.1). Se divergir da Bíblia, manda a Bíblia.
5. Na pasta da parte: o `rot_*_manifesto-edicao_vNN.csv` **que o dono da série informar** (fonte dos tempos; cada parte tem o seu), decupagem,
   falas, notas-geração ou prompts-vídeo, `montagem\faixas.json`, `clipes`, `keyframes`, `montagem\audio`.
   Ignore `_arquivo`, `04_Ancoras` e `03_HQs`.

Na primeira resposta de cada parte: resumo curto do que entendeu, o que não bate entre os arquivos, o que
está defeituoso nas imagens e as perguntas em aberto. **Só monte depois da resposta.**

## Regras que valem para toda parte (atualizadas em 01/jan/2027)
- **Ritmo:** 25 a 40 cortes a cada 90 s de história, com rajadas de 0,5 a 1,5 s na ação e planos longos nas
  falas e nas caixas. **Clipes:** cerca de 65% dos cortes (de 60 a 70%); o resto são imagens paradas com
  movimento de câmera (Bíblia 6.4, diretrizes §4 e §15).
- **Câmera: na geração e na montagem.** O clipe pode chegar com movimento da Omni ou parado. Antes de montar,
  cada clipe é analisado, e a montagem só acrescenta o que falta do que a coluna `detalhe` pede. Ver "Câmera".
- **Clipes:** sempre lidos sem áudio (`-an`); 24 → 30 fps sem mudar a duração; um clipe pode aparecer em
  vários cortes, cada um com o seu trecho (`arquivo_ini_s` a `arquivo_fim_s`).
- **Clipe bloqueado no Flow** (Bíblia 7.6): anime na edição a partir da imagem aprovada, antes de montar.
  Animação limitada, poses paradas; boca alterna aberta e fechada a cada 4 quadros só no tempo da fala; boca e
  olhos retocados sobre a própria imagem (salvos em `montagem\animacao`), sem redesenhar o personagem nem mexer
  em placas; sem som; nome normal do clipe (`epNN_pN_cXXX_vNN.mp4`). Mostre um quadro de cada fase da boca antes.
  Exemplo: `02_Episodios\001_Piloto\Parte 2\montagem\animacao\animar_zog.py`.
- **Boca do Arquimago** visível num clipe ou numa imagem está aceita (Bíblia 2.8). Os outros só mexem a boca
  durante a própria fala em balão.
- **Legenda:** some nas dublagens, nos silêncios e nos cortes marcados "sem legenda".
- **Saída:** 1080×1920, 30 fps, áudio 48 kHz estéreo, −14 LUFS, pico ≤ −1 dBTP.
- **Marca d'água:** `05_Marca\marca_marcadagua_video-1080x1920_v02.png`, em tela cheia, do começo ao fim
  (cartões incluídos), em todas as partes. A `marca_marcadagua_150_v01.png` é só do YouTube.
- **Peças** (balões, legenda Almendra Bold, selos, caixas, cartões): manual de marca, fontes de `05_Marca\fontes`.
  Só o balão normal está implementado; grito, pensamento, sussurro e onomatopeia param a montagem com aviso
  (implemente conforme o manual 5.3 e 5.4 quando um manifesto pedir).
- **Sons baixados:** `06_Sons`, só com licença anotada no `LEIA-ME.md` (o `montar.py` confere).
- **Encerramento:** 5 s pela regra; se o manifesto trouxer outra duração (Parte 1: 7 s, a pedido), vale o manifesto.
- **Abertura** "Na última aventura de quinta…" a partir da Parte 2 (diretrizes, seção 3), conforme o manifesto.

## 2. Decisões já tomadas (28/dez/2026) — não perguntar de novo
- Saída **1080×1920, 30 fps**.
- Legenda **Almendra Bold**; balões e caixas **Baloo 2**; selos e cartões **Lilita One** (OFL, em `fontes/`).
- Efeitos simples são sintetizados (`scripts/sons.py`). Música e sons orgânicos o dono da série baixa para
  `06_Sons\` (nomes e licença em `06_Sons\LEIA-ME.md`).
- Tempo das palavras da legenda: realinhado pelo áudio (`alinhar.py`), sem mexer em cortes.
- Onde a gravação difere do roteiro, a legenda segue a voz (`ajustes_texto`); liste as diferenças no relatório.
- Risada que passa alguns décimos do fim da história entra no primeiro cartão.
- Sem vinheta: o encerramento definitivo são os dois cartões do manifesto, com
  "Segue @aventurasdequinta" no segundo (chave `chamada` do config).

Continua sendo pergunta: qualquer mudança de corte, tempo ou ordem que o manifesto não preveja, e o que
fazer com defeito de imagem (na Parte 1 a escolha foi apagar só o umbigo do Gentil e usar o resto).

## Câmera (o `montar.py` lê do texto "CÂMERA (montagem)")
| Pedido no `detalhe` | O que é feito | Padrão sem percentual |
|---|---|---|
| aproximação lenta / empurrão (lento ou forte) "100 a N%" | amplia ao longo do plano | 107% |
| o mesmo "em 'PALAVRA'" | o empurrão acontece em 0,45 s, no começo da palavra | — |
| deslocamento lateral (curto, lento) | ampliado, anda de um lado ao outro | 106% |
| pan vertical "sobe"/"desce" ("imagem a N%") | ampliado, a janela sobe ou desce devagar | 115% |
| "reenquadrar a N%, descendo" | pan vertical descendo | 115% |
| zoom de impacto (com tremor) | 100 para N% em 0,15 s e tremor de 5 quadros | 130% |
| quadro de impacto (N quadros) | 1 a 2 quadros de clarão; única exceção ao corte seco além da fusão da lembrança | 2 |
| tremor curto / leve / crescente / no final | 6 quadros no instante / na risada / cresce no plano / no fim | — |
| câmera parada | nada | — |

O instante do efeito vem, nesta ordem, de `camera[corte].instante` no config, de um tempo escrito entre
parênteses, da palavra citada em `em '...'` ou do começo do corte. Evento que só se vê no clipe ("no chute",
"na colada", "na queda", "no instante do puxão"): extraia os quadros a 30 fps, ache o instante e ponha no config.

**Limite de ampliação:** 120% em imagem de 756×1344 e em clipe de 720p. Se o manifesto pedir mais, o `montar.py`
limita a 120% e registra em `limitados_a_120`; avise. Acima disso só em imagem gerada em resolução maior.
O limite é o da ampliação feita na montagem (o que o clipe já empurrou na geração não perde resolução).

### Movimento que o clipe já traz (`scripts/analisar_camera.py`)
O `montar.py` mede cada trecho usado (fluxo óptico nas bordas do quadro), antes de montar, e grava
`montagem\camera_clipes.json`: parada, aproximando, afastando, deslocamento lateral ou pan vertical.

| Clipe | Pedido no manifesto | O que a montagem faz |
|---|---|---|
| parado | qualquer | aplica o pedido |
| aproximando (ou afastando) | empurrão no mesmo sentido | só o que falta; nada se o clipe já chega lá |
| aproximando (ou afastando) | sentido contrário | nada (brigaria) |
| aproximando (ou afastando) | lateral ou pan | soma o deslocamento |
| lateral ou pan | lateral ou pan | nada (repetiria ou brigaria) |
| lateral ou pan | empurrão | soma o empurrão |
| qualquer | zoom de impacto, tremor, quadro de impacto | sempre aplica |

**Trecho marcado `conferir: true`** (objeto grande se mexendo, close sem fundo, medidas que discordam): olhe os
quadros do trecho e escreva o que a câmera faz de verdade em `config["camera"][corte]["geracao"]` (ex.:
`"parada"`, `"aproximando"`, com `"escala_geracao": 1.08` se a medida da ampliação também estiver errada).
A conferência alerta enquanto houver corte sem essa revisão. Exemplo real: um cesto erguido pelo personagem foi
lido como pan vertical (c202).

## 3. Montar
`S` = pasta desta skill. `P` = pasta da parte.
```bash
python "$S/scripts/alinhar.py" "$P"                 # montagem/legendas_alinhadas.json (large-v3, alguns minutos)
python "$S/scripts/analisar_camera.py" "$P"/clipes/*.mp4   # movimento que cada clipe já traz (avulso)
# escreva P/montagem/config_montagem.json (ver abaixo)
MAN=rot_ep01_p1_manifesto-edicao_vNN.csv           # o que for informado
python "$S/scripts/montar.py" "$P" --manifesto $MAN --quadros 1,13,43,55.2,105.3,119   # sem renderizar
python "$S/scripts/montar.py" "$P" --manifesto $MAN  # montagem/<ep>_<parte>_vNN.mp4 (próxima versão livre)
```
Confira no `alinhar.py` o texto "ouvido" contra o roteiro: se a gravação disser outra coisa, pergunte qual vale.
**Depois de alinhar, confira os cortes que caem pela fala** (coluna `corte_pela_fala_s`): compare o início real
da primeira palavra do trecho com o `linha_ini_s`. Diferença acima de 0,3 s: monte como o manifesto manda e
leve a tabela de tempos para aprovação. Na Parte 1, tempos estimados erravam até 3 s.

### config_montagem.json (um por parte; o da Parte 1 é o modelo)
| Chave | Conteúdo |
|---|---|
| `id` | nome de saída quando o manifesto não o traz (ex.: `"ep01_p2t"` num teste) |
| `baloes` | por corte: `centro` e `ponta` (perto da boca) no quadro 1080×1920; olhe o quadro antes (peça marcada "arquivo pronto" no manifesto é usada como está) |
| `selos`, `caixas` | por corte: centro; nunca sobre rosto nem sobre a legenda |
| `foco` | por corte: ponto [x, y] de 0 a 1 para onde a aproximação vai |
| `retoques` | por imagem: elipses [cx, cy, rx, ry] a apagar (só o que o dono da série aprovar) |
| `prontas` | por imagem: arquivo já retocado em `montagem\imagens`, usado sem gerar outro |
| `aspas` | palavras mostradas entre aspas |
| `legenda_y`, `legenda_y_corte` | altura da legenda (padrão 1360); por corte quando ela cobrir um rosto |
| `ajustes_texto` | por faixa: palavra do roteiro → o que a gravação realmente diz |
| `pecas` | `{"caixa_c03a": "ep01_p1_caixa_c03_v01.png"}`: reaproveita uma peça salva com outro número de corte |
| `desloca` | por corte do balão, ou `cartao_1`/`cartao_2`: [dx, dy] para afastar a peça da marca d'água sem redesenhar |
| `efeitos` | [instante, nome do efeito, dB]; instante em segundos ou `"n05:espera+0.3"`; 4º item `"no_silencio"` soa mesmo no silêncio |
| `camera` | `{"16": {"instante": 41.18}}`: momento do evento visto no clipe; `"geracao"` e `"escala_geracao"`: movimento que o clipe já tem, conferido no olho |
| `alerta_contato` | `{"28": "umbigo"}`: marca o corte em vermelho na imagem de contato |
| `acelera` | `{"02": {"de": 0.55, "vel": 1.8}}`: trecho acelerado (até 1,8x) para o evento caber no corte; avise |
| `folha` | folha seca animada na montagem (Parte 2, corte 20) |
| `ambientes`, `musicas` | arquivos de `06_Sons` com `ini`, `fim`, `db` |

Peças salvas em `montagem\graficos` são reaproveitadas e nunca sobrescritas; texto novo gera a versão seguinte.

O `montar.py` lê do manifesto: cortes, trechos, posição das falas, silêncios, textos de balão, caixa, selo e
cartão, e o movimento de câmera (percentuais, "lateral", "tremor"). Os efeitos saem da coluna `detalhe` e da
decupagem: passe-os para `efeitos`.

## 4. Conferir e entregar
- Veja quadros do mp4 final (um por corte): rosto livre, texto fora das bordas, área segura y 220–1500,
  balão apontando para quem fala.
- **Umbigo no Gentil:** amplie a barriga em cada corte em que ele aparece (imagem e vários quadros do clipe).
  Se aparecer, ponha o corte em `alerta_contato` antes de renderizar e avise.
- O `*_conferencia.json` de toda parte traz: cortes, cortes a cada 90 s (faixa de 25 a 40), imagens e clipes com
  percentual (clipes de 60 a 70%), os clipes com movimento da geração e o que a montagem acrescentou em cada um
  (`clipes_com_movimento_da_geracao`), `clipes_acima_de_120` (deve ficar vazia), `limitados_a_120`,
  `clipes_para_conferir_no_olho`, maior ampliação por corte, lista dos efeitos de câmera (corte, tipo e tempo), duração, LUFS, pico, legendas durante dublagem, balão e silêncio
  (zero), marca d'água em todos os quadros e áudio vindo dos clipes (nenhum). Sai também a imagem de contato.
- Metas: −14 LUFS e pico ≤ −1 dBTP. Resolva os alertas antes de entregar ou explique por que ficaram.
- **Comparar duas montagens:** `python "$S/scripts/comparar.py" <A.mp4> <manifestoA.csv> <B.mp4> <manifestoB.csv> <saida.jpg> [conferencia.json de B]`
  gera os quadros lado a lado a cada 2 s e os números das duas (cortes, imagens/clipes, plano médio e mais curto,
  duração, LUFS).
- Relate: duração, cortes, volume, sincronia e sumiço da legenda nas dublagens, boca dos personagens contra a
  dublagem, balões com murmúrio, sons que faltam e a lista do que criou (`montagem\graficos`).
- Diga o que só se julga ouvindo e assistindo (voz, mixagem, ritmo da piada): você não ouve o vídeo.
- Nunca publique nem envie o vídeo.

## 5. Nomes e versões
Parte montada: `ep01_p1_v01`. Nunca "final", nunca sobrescreva uma versão. Não altere arquivos originais.

**Trilha:** antes de usar uma faixa, veja a curva de volume dela e escolha o ponto de partida (chave `de`, em
segundos, em `musicas`/`ambientes`). Faixas prontas costumam ter segundos de silêncio no começo.

**Cartões finais têm som:** a trilha segue até o fim do vídeo, mais alta que sob a voz (numa segunda camada
com entrada suave), terminando no final natural da faixa; cada cartão entra com um efeito (`tchan`, `ding`).
