# Cortes On Time — roteiro de cada rodada

Objetivo: produzir e agendar cortes para campeonatos da Cut.Pro (pagos por views), com o mínimo de ação do João.
Contas do projeto (nunca usar as contas pessoais do João): Instagram @cortesontime, YouTube @cortesontimebr (Gmail cortesontime@gmail.com), Cut.Pro (workspace "cortesontime"), GitHub cortesontime-collab/cortes (ponte pública: apagar os vídeos depois de agendar).

## Peças
- PC do João (Windows): pasta `C:\Users\jpsva\Hotmart\Cortes` com `iniciar.bat` (servidor local em http://127.0.0.1:8765, só localhost).
  - Pedido de download: gravar um JSON em `pedidos\NNN-id.json` com device_commit_files:
    `{"id":"x","url":"https://www.youtube.com/watch?v=ID","modo":"video","altura":1080,"trechos":["00:10:00-00:12:30"]}`
    (`modo` "audio" baixa só o áudio m4a; `trechos` é opcional).
  - Status: abrir http://127.0.0.1:8765/status no navegador do app. Arquivos ficam em `baixados\<id>\`.
  - Trazer para a sandbox: device_stage_files (até 400 MB por arquivo). Vídeo longo: baixar o áudio, transcrever, escolher os trechos e baixar só os trechos.
- Sandbox: `ferramentas/transcrever.py` e `ferramentas/renderizar.py`. Precisam de `pip install sherpa-onnx` e dos modelos em `/home/claude/models`:
  - https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2 (extrair)
  - https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx
  - https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx (salvar como yunet.onnx)
- Postagem: Cut.Pro > Agenda > Novo post, no navegador do app. Injetar o vídeo pela página da Cut.Pro:
  `fetch('https://raw.githubusercontent.com/cortesontime-collab/cortes/main/v/ARQ.mp4')` → File → DataTransfer → `input[type=file].files` → disparar `change`.
  Depois: marcar as 2 contas; botão "Marcações de campeonato" (insere as hashtags e @ exigidos); escrever o gancho antes das marcações (limite de 100 caracteres); "Agendar"; data pelo seletor (abrir o campo Data, setas do teclado, Enter); horário digitado + Tab.

## Regras aprendidas
- Cut.Pro grátis: vídeo de no máximo 120 s (acima disso o envio falha sem aviso: VIDEO_TOO_LONG). Plano grátis: 2 posts por dia por conta.
- Campeonato Ricardo Melo 4.0 (até 12/12/2026): corte com no mínimo 90 s; rosto do Ricardo visível o tempo todo; nome ou @ dele escrito no vídeo; só vídeos da aba Conteúdo; sem marca d'água da Cut.Pro; não repostar o mesmo corte; só contam views do Brasil; Instagram e YouTube. Marcações: #cutpro #vidaquantica @ricardomeloprosperidade.
- Posts das contas conectadas entram no campeonato sozinhos, inclusive no YouTube. A revisão leva cerca de 21 h.
- Horários: 11:30 e 19:30.
- Cortes de ~23 MB cabem no GitHub e no limite de 25 MB do device_commit_files.
- Publicar ou agendar exige o "sim" do João na sessão. Preparar tudo e pedir um "sim" por lote.

## Vídeos já usados (não repetir trechos)
- 5kJq2yH4dSE (Quer ter uma Vida Quântica?): 418–515 s, 108–221 s, 271–390 s
- 2WTKq6daQio (Vida Extraordinária): 40–156 s, 412–526 s
- 0-kmgI7jzEw (Podcast Família): áudio já baixado em `baixados\rm-fam-audio`, ainda sem cortes
