"""Renderiza um corte vertical 1080x1920 com rosto centralizado e legenda palavra a palavra.

Uso:
  python3 renderizar.py --src VIDEO --ini 12.3 --fim 110.0 --palavras transcricao.json \
      --saida corte.mp4 --titulo "TEXTO DO TOPO" --nome "Ricardo Melo" --arroba "@ricardomeloprosperidade" [--mb 23.5]
  --nome/--arroba: faixa amarela grande com o nome (abaixo da legenda). --marca é o texto pequeno antigo.
  Para live/webcam em que a pessoa se mexe, rode antes o seguir_rosto.py e passe o intermediário aqui.
"""
import argparse, json, math, subprocess, tempfile
from pathlib import Path

import cv2
import numpy as np

YUNET = "/home/claude/models/yunet.onnx"
W_OUT, H_OUT = 1080, 1920


def probe(src):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "json", src],
                         check=True, capture_output=True, text=True).stdout
    s = json.loads(out)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), float(num) / float(den)


def analisar_rostos(src, ini, fim, passo_s=0.2):
    """Amostra quadros, detecta cortes de câmera e a posição horizontal do rosto principal."""
    w, h, fps = probe(src)
    cap = cv2.VideoCapture(src)
    cap.set(cv2.CAP_PROP_POS_MSEC, ini * 1000)
    escala = 640 / w
    det = cv2.FaceDetectorYN.create(YUNET, "", (640, int(h * escala)), 0.6, 0.3, 5000)
    amostras, ant_hist = [], None
    t, prox = ini, ini
    while t < fim:
        ok, fr = cap.read()
        if not ok:
            break
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if t < prox:
            continue
        prox = t + passo_s
        peq = cv2.resize(fr, (640, int(h * escala)))
        cinza = cv2.cvtColor(peq, cv2.COLOR_BGR2GRAY)
        hist = cv2.calcHist([cinza], [0], None, [32], [0, 256])
        cv2.normalize(hist, hist)
        corte = ant_hist is not None and cv2.compareHist(ant_hist, hist, cv2.HISTCMP_BHATTACHARYYA) > 0.35
        ant_hist = hist
        _, faces = det.detect(peq)
        cx = None
        if faces is not None and len(faces):
            # rosto maior (mais próximo da câmera)
            f = max(faces, key=lambda r: r[2] * r[3])
            cx = (f[0] + f[2] / 2) / escala
        amostras.append({"t": t - ini, "cx": cx, "corte": corte})
    cap.release()
    return amostras, (w, h)


def planos(amostras, dur, w, h):
    """Agrupa em planos (entre cortes de câmera) e acha o x do recorte de cada um."""
    cw = int(round(h * 9 / 16 / 2) * 2)
    blocos, atual = [], []
    for a in amostras:
        if a["corte"] and atual:
            blocos.append(atual)
            atual = []
        atual.append(a)
    if atual:
        blocos.append(atual)
    res = []
    for k, b in enumerate(blocos):
        xs = [a["cx"] for a in b if a["cx"] is not None]
        centro = float(np.median(xs)) if xs else w / 2
        x = int(min(max(centro - cw / 2, 0), w - cw))
        t0 = 0.0 if k == 0 else b[0]["t"]
        res.append((t0, x))
    # junta planos curtos (< 0.6 s) ao anterior para evitar tremidas
    limpo = []
    for t0, x in res:
        if limpo and (t0 - limpo[-1][0] < 0.6 or abs(x - limpo[-1][1]) < 20):
            continue
        limpo.append((t0, x))
    return cw, limpo


def expr_x(trechos):
    # if aninhado: if(lt(t,t1),x0,if(lt(t,t2),x1,...))
    expr = str(trechos[-1][1])
    for i in range(len(trechos) - 2, -1, -1):
        expr = f"if(lt(t\\,{trechos[i + 1][0]:.3f})\\,{trechos[i][1]}\\,{expr})"
    return expr


def ass_tempo(s):
    s = max(0, s)
    h = int(s // 3600); m = int(s % 3600 // 60); sec = s % 60
    return f"{h}:{m:02d}:{sec:05.2f}"


def esc(t):
    return t.replace("\\", "").replace("{", "(").replace("}", ")")


def quebrar(texto, max_chars=24):
    """Quebra o título em até 3 linhas equilibradas."""
    palavras = texto.split()
    linhas, atual = [], ""
    for w in palavras:
        if atual and len(atual) + 1 + len(w) > max_chars:
            linhas.append(atual); atual = w
        else:
            atual = (atual + " " + w).strip()
    if atual:
        linhas.append(atual)
    return linhas[:3]


def gerar_ass(palavras, ini, fim, titulo, marca, caminho, nome="", arroba=""):
    ps = [dict(p) for p in palavras if p["e"] > ini and p["s"] < fim]
    for p in ps:
        p["s"] = max(p["s"], ini) - ini
        p["e"] = min(p["e"], fim) - ini
    # grupos de até 3 palavras, quebrando em pontuação ou pausa
    grupos, g = [], []
    for k, p in enumerate(ps):
        g.append(p)
        pausa = k + 1 < len(ps) and ps[k + 1]["s"] - p["e"] > 0.35
        if len(g) == 3 or p["w"].endswith((".", ",", "?", "!", ":")) or pausa:
            grupos.append(g); g = []
    if g:
        grupos.append(g)

    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W_OUT}
PlayResY: {H_OUT}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Leg,Montserrat,86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1
Style: Titulo,Montserrat,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,-1,0,0,0,100,100,0,0,3,18,0,8,70,70,150,1
Style: Marca,Montserrat,40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,3,10,0,8,60,60,330,1
Style: Nome,Montserrat,74,&H00000000,&H00000000,&H0000E5FF,&H0000E5FF,-1,0,0,0,100,100,2,0,3,16,0,8,60,60,0,1
Style: Arroba,Montserrat,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,3,12,0,8,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    dur = fim - ini
    ev = []
    linhas = quebrar(titulo.upper()) if titulo else []
    if linhas:
        texto_titulo = "\\N".join(esc(l) for l in linhas)
        ev.append(f"Dialogue: 2,{ass_tempo(0)},{ass_tempo(dur)},Titulo,,0,0,0,,{texto_titulo}")
    if marca and not nome:
        y_marca = 150 + len(linhas) * 80 + (70 if linhas else 0)
        ev.append(f"Dialogue: 2,{ass_tempo(0)},{ass_tempo(dur)},Marca,,0,0,{y_marca},,{esc(marca)}")
    if nome:
        # faixa de nome grande (estilo letreiro de TV) logo abaixo da legenda, fora do rosto
        ev.append(f"Dialogue: 3,{ass_tempo(0)},{ass_tempo(dur)},Nome,,0,0,0,,{{\\an8\\pos(540,1392)}}{esc(nome.upper())}")
        if arroba:
            ev.append(f"Dialogue: 3,{ass_tempo(0)},{ass_tempo(dur)},Arroba,,0,0,0,,{{\\an8\\pos(540,1512)}}{esc(arroba)}")
    for gr in grupos:
        txt = [esc(p["w"].upper()) for p in gr]
        for k, p in enumerate(gr):
            s = p["s"]
            e = gr[k + 1]["s"] if k + 1 < len(gr) else p["e"]
            if e - s < 0.05:
                continue
            partes = [("{\\c&H0000E5FF&}" + w + "{\\c&H00FFFFFF&}") if j == k else w for j, w in enumerate(txt)]
            ev.append(f"Dialogue: 1,{ass_tempo(s)},{ass_tempo(e)},Leg,,0,0,0,,{{\\pos(540,1290)}}{' '.join(partes)}")
    Path(caminho).write_text(cab + "\n".join(ev) + "\n", encoding="utf-8")


def renderizar(a):
    dur = a.fim - a.ini
    amostras, (w, h) = analisar_rostos(a.src, a.ini, a.fim)
    cw, trechos = planos(amostras, dur, w, h)
    palavras = json.loads(Path(a.palavras).read_text())["palavras"]
    tmp = Path(tempfile.mkdtemp(prefix="corte_"))
    ass = tmp / "leg.ass"
    gerar_ass(palavras, a.ini, a.fim, a.titulo, a.marca, ass, a.nome, a.arroba)

    vf = (f"crop=w={cw}:h={h}:x='{expr_x(trechos)}':y=0,"
          f"scale={W_OUT}:{H_OUT}:flags=lanczos,setsar=1,ass={ass}")
    af = f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,afade=t=in:d=0.08,afade=t=out:st={max(0, dur - 0.15):.3f}:d=0.15"
    alvo_bits = a.mb * 1e6 * 8 * 0.97
    v_kbps = int(min(6000, (alvo_bits / dur - 128_000) / 1000))
    base = ["ffmpeg", "-y", "-v", "error", "-ss", f"{a.ini:.3f}", "-to", f"{a.fim:.3f}", "-i", a.src,
            "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-b:v", f"{v_kbps}k", "-maxrate", f"{int(v_kbps * 1.6)}k", "-bufsize", f"{int(v_kbps * 3)}k",
            ]
    log = str(tmp / "2pass")
    subprocess.run(base + ["-pass", "1", "-passlogfile", log, "-an", "-f", "mp4", "/dev/null"], check=True)
    subprocess.run(base + ["-pass", "2", "-passlogfile", log, "-af", af, "-c:a", "aac", "-b:a", "128k",
                           "-movflags", "+faststart", a.saida], check=True)
    tam = Path(a.saida).stat().st_size / 1e6
    print(json.dumps({"saida": a.saida, "mb": round(tam, 2), "duracao": round(dur, 2), "video_kbps": v_kbps,
                      "planos": trechos, "recorte_largura": cw}, ensure_ascii=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--ini", type=float, required=True)
    ap.add_argument("--fim", type=float, required=True)
    ap.add_argument("--palavras", required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--titulo", default="")
    ap.add_argument("--marca", default="")
    ap.add_argument("--nome", default="", help="nome grande em faixa amarela (ex.: Ricardo Melo)")
    ap.add_argument("--arroba", default="", help="@ abaixo do nome (ex.: @ricardomeloprosperidade)")
    ap.add_argument("--mb", type=float, default=23.5)
    renderizar(ap.parse_args())
