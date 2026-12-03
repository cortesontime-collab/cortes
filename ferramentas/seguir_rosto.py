"""Recorte vertical que acompanha o rosto (para lives/webcam em que a pessoa se mexe).

Gera um vídeo intermediário já em 9:16 (sem legenda), com o rosto maior sempre dentro do quadro.
Depois é só passar esse arquivo no renderizar.py com --ini 0 e as palavras deslocadas.

Uso:
  python3 seguir_rosto.py --src VIDEO --ini 8.3 --fim 112.5 --saida inter.mp4 [--altura 960] [--topo 0]
  --altura: altura da faixa usada da imagem original (menor = mais zoom; corta tarjas no rodapé)
  --topo:   linha onde a faixa começa
"""
import argparse, json, subprocess
import cv2
import numpy as np

YUNET = "/home/claude/models/yunet.onnx"


def probe(src):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate", "-of", "json", src],
                         check=True, capture_output=True, text=True).stdout
    s = json.loads(out)["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return int(s["width"]), int(s["height"]), float(num) / float(den)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--ini", type=float, required=True)
    ap.add_argument("--fim", type=float, required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--altura", type=int, default=0)
    ap.add_argument("--topo", type=int, default=0)
    ap.add_argument("--suave", type=float, default=1.6, help="janela da média móvel (s)")
    a = ap.parse_args()

    w, h, fps = probe(a.src)
    alt = a.altura or h
    larg = int(round(alt * 9 / 16 / 2) * 2)
    dur = a.fim - a.ini
    esc = 640 / w
    pw, ph = 640, int(round(h * esc))
    det = cv2.FaceDetectorYN.create(YUNET, "", (pw, ph), 0.6, 0.3, 5000)

    # 1) passada de análise: centro do maior rosto a cada ~0,2 s
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{a.ini:.3f}", "-to", f"{a.fim:.3f}", "-i", a.src,
                            "-vf", f"fps=5,scale={pw}:{ph}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                           stdout=subprocess.PIPE)
    ts, xs = [], []
    k = 0
    while True:
        b = dec.stdout.read(pw * ph * 3)
        if len(b) < pw * ph * 3:
            break
        fr = np.frombuffer(b, np.uint8).reshape(ph, pw, 3)
        _, faces = det.detect(fr)
        t = k / 5.0
        if faces is not None and len(faces):
            f = max(faces, key=lambda r: r[2] * r[3])
            ts.append(t); xs.append((f[0] + f[2] / 2) / esc)
        k += 1
    dec.wait()
    if not xs:
        raise SystemExit("nenhum rosto encontrado")
    grade = np.arange(0, dur + 0.2, 0.2)
    cx = np.interp(grade, ts, xs)
    n = max(1, int(round(a.suave / 0.2)))
    kern = np.ones(n) / n
    pad = np.pad(cx, (n // 2, n - 1 - n // 2), mode="edge")
    liso = np.convolve(pad, kern, mode="valid")
    xcorte = np.clip(liso - larg / 2, 0, w - larg)

    # 2) passada de recorte quadro a quadro
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{a.ini:.3f}", "-to", f"{a.fim:.3f}", "-i", a.src,
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y",
                            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{larg}x{alt}", "-r", f"{fps:.6f}", "-i", "-",
                            "-ss", f"{a.ini:.3f}", "-to", f"{a.fim:.3f}", "-i", a.src,
                            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "12",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-shortest", a.saida],
                           stdin=subprocess.PIPE)
    i = 0
    tam = w * h * 3
    while True:
        b = dec.stdout.read(tam)
        if len(b) < tam:
            break
        fr = np.frombuffer(b, np.uint8).reshape(h, w, 3)
        t = i / fps
        x = int(round(np.interp(t, grade, xcorte) / 2) * 2)
        enc.stdin.write(np.ascontiguousarray(fr[a.topo:a.topo + alt, x:x + larg]).tobytes())
        i += 1
    enc.stdin.close(); enc.wait(); dec.wait()
    print(json.dumps({"saida": a.saida, "quadros": i, "largura": larg, "altura": alt,
                      "x_min": int(xcorte.min()), "x_max": int(xcorte.max())}))


if __name__ == "__main__":
    main()
