# Como reativar a skill-reel-cartoon em um novo chat

A `skill-reel-cartoon` monta as partes da série *Aventuras de Quinta*. Ela fica em uma pasta no computador,
não dentro da conversa: **arquivar ou apagar um chat não remove a skill.**

## 1. No mesmo computador (caso normal)

1. Abra o app do Claude e vá na aba **Code**. A aba Chat não enxerga os arquivos do projeto.
2. Comece uma sessão nova e escolha a **pasta do projeto** (a que contém `01_Biblia`).
3. Digite:

```
/skill-reel-cartoon monte a parte que está em <pasta da parte>
```

Também funciona pedir em palavras: "montar a parte 2" ou "editar o episódio".

No terminal, abra o `claude` dentro da pasta do projeto e use o mesmo comando.

A skill responde primeiro com um resumo, o que não bate entre os arquivos e as perguntas. Ela só monta depois
da sua resposta.

## 2. Conferir se a skill está instalada

No PowerShell:

```
Test-Path "$env:USERPROFILE\.claude\skills\skill-reel-cartoon\SKILL.md"
```

Se aparecer `True`, está instalada. Se aparecer `False`, siga o passo 3.

## 3. Reinstalar (pasta apagada ou computador novo)

1. Em https://github.com/CarolinoLeonardo/skill-aventurasdequinta clique em **Code > Download ZIP**.
2. Extraia o ZIP.
3. Copie **somente a pasta `skill-reel-cartoon`** para `%USERPROFILE%\.claude\skills\`.
   O restante do repositório é a skill de reel original, que é outra coisa.
4. Confira que o arquivo ficou em `.claude\skills\skill-reel-cartoon\SKILL.md`, sem uma pasta a mais no meio.
5. Abra uma sessão nova.

## 4. Programas que a skill usa

O jeito mais simples é pedir na sessão nova: "instale o que a skill-reel-cartoon precisa".

| Programa | Para quê | Onde a skill procura |
|---|---|---|
| ffmpeg | montar o vídeo e o áudio | no PATH |
| Python 3 com Pillow, numpy e OpenCV (`opencv-python-headless`) | scripts de montagem | no PATH |
| whisper.cpp (`whisper-cli`) | sincronizar a legenda | no PATH ou em `%USERPROFILE%\tools\whisper-cpp\Release` |
| Modelo `ggml-large-v3.bin` (cerca de 3 GB) | transcrição | `%USERPROFILE%\.cache\whisper-cpp\` |

## 5. O que não está no GitHub

- **O projeto da série** (vídeos, imagens, narração, músicas, sons e manifestos). Faça uma cópia de segurança
  da pasta inteira.
- **O `config_montagem.json` de cada parte**, que fica em `<pasta da parte>\montagem\`. O da Parte 1 serve de
  modelo para as próximas.
- **A memória do projeto**, que o Claude guarda no computador. Em outro computador ela começa vazia; as regras
  principais estão no `SKILL.md`.

A cópia da skill no GitHub **não se atualiza sozinha**. Depois de mudar a skill, peça: "envie a versão nova da
skill-reel-cartoon para o GitHub".
