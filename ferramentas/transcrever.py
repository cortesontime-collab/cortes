"""Transcreve um vídeo/áudio com marcação de tempo por palavra.

Uso: python3 transcrever.py ENTRADA SAIDA.json [--txt SAIDA.txt]
Gera JSON {"palavras": [{"w","s","e"}...], "duracao"} e um texto legível
com linhas "[mm:ss] frase" para escolher os trechos.
"""
import argparse, json, subprocess, sys, wave
from pathlib import Path

import numpy as np
import sherpa_onnx

MODELOS = Path("/home/claude/models")
PARAKEET = MODELOS / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
SR = 16000


def carregar_audio(caminho: str) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", caminho, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def reconhecedor():
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(PARAKEET / "encoder.int8.onnx"),
        decoder=str(PARAKEET / "decoder.int8.onnx"),
        joiner=str(PARAKEET / "joiner.int8.onnx"),
        tokens=str(PARAKEET / "tokens.txt"),
        model_type="nemo_transducer",
        num_threads=2,
    )


def segmentos_de_fala(audio: np.ndarray):
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(MODELOS / "silero_vad.onnx")
    cfg.silero_vad.min_silence_duration = 0.35
    cfg.silero_vad.min_speech_duration = 0.25
    cfg.silero_vad.max_speech_duration = 25
    cfg.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
    janela = cfg.silero_vad.window_size
    segs = []
    for i in range(0, len(audio), janela):
        vad.accept_waveform(audio[i:i + janela])
        while not vad.empty():
            segs.append((vad.front.start, np.array(vad.front.samples, dtype=np.float32)))
            vad.pop()
    vad.flush()
    while not vad.empty():
        segs.append((vad.front.start, np.array(vad.front.samples, dtype=np.float32)))
        vad.pop()
    return segs


def para_palavras(tokens, tempos, inicio, fim):
    palavras = []
    pendente = None  # token só de espaço: a próxima peça começa palavra nova
    for tok, t in zip(tokens, tempos):
        comeca = tok.startswith("▁") or tok.startswith(" ")
        texto = tok.replace("▁", " ").strip()
        if not texto:
            pendente = t
            continue
        if comeca or pendente is not None or not palavras:
            palavras.append({"w": texto, "s": inicio + (pendente if pendente is not None else t), "e": None})
            pendente = None
        else:
            palavras[-1]["w"] += texto
    for k, p in enumerate(palavras):
        prox = palavras[k + 1]["s"] if k + 1 < len(palavras) else fim
        p["e"] = round(min(prox, p["s"] + 1.2), 3)
        p["s"] = round(p["s"], 3)
    return [p for p in palavras if p["w"].strip()]


def linhas_legiveis(palavras, alvo=12.0):
    linhas, atual, ini = [], [], None
    for p in palavras:
        if ini is None:
            ini = p["s"]
        atual.append(p["w"])
        fim_frase = p["w"].endswith((".", "?", "!"))
        if (p["e"] - ini >= alvo and fim_frase) or p["e"] - ini >= alvo * 2:
            linhas.append((ini, " ".join(atual)))
            atual, ini = [], None
    if atual:
        linhas.append((ini, " ".join(atual)))
    return [f"[{int(s // 60):02d}:{s % 60:04.1f}] {t}" for s, t in linhas]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("saida")
    ap.add_argument("--txt")
    a = ap.parse_args()

    audio = carregar_audio(a.entrada)
    rec = reconhecedor()
    palavras = []
    segs = segmentos_de_fala(audio)
    for n, (ini_amostra, amostras) in enumerate(segs):
        st = rec.create_stream()
        st.accept_waveform(SR, amostras)
        rec.decode_stream(st)
        r = st.result
        ini = ini_amostra / SR
        palavras += para_palavras(list(r.tokens), list(r.timestamps), ini, ini + len(amostras) / SR)
        print(f"\r{n + 1}/{len(segs)} trechos de fala", end="", file=sys.stderr)
    print(file=sys.stderr)
    out = {"duracao": len(audio) / SR, "palavras": palavras}
    Path(a.saida).write_text(json.dumps(out, ensure_ascii=False))
    if a.txt:
        Path(a.txt).write_text("\n".join(linhas_legiveis(palavras)))


if __name__ == "__main__":
    main()
