// Cortes On Time — servidor local. Só escuta em 127.0.0.1 (o próprio PC).
// 1) Lê pedidos em pedidos\*.json e baixa os trechos com o yt-dlp.
// 2) Entrega os vídeos de prontos\ para o navegador do app Claude.

const PORTA = 8765;
const WIN = Deno.build.os === "windows";
const SEP = WIN ? "\\" : "/";
const j = (...p: string[]) => p.join(SEP);

const RAIZ = Deno.cwd();
const FERR = j(RAIZ, "ferramentas");
const YTDLP = j(FERR, WIN ? "yt-dlp.exe" : "yt-dlp");
const DENO = j(FERR, WIN ? "deno.exe" : "deno");
const PEDIDOS = j(RAIZ, "pedidos");
const FEITOS = j(PEDIDOS, "feitos");
const BAIXADOS = j(RAIZ, "baixados");
const PRONTOS = j(RAIZ, "prontos");

for (const d of [PEDIDOS, FEITOS, BAIXADOS, PRONTOS]) await Deno.mkdir(d, { recursive: true });

const CORS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, OPTIONS",
  "Access-Control-Allow-Headers": "*",
  "Access-Control-Allow-Private-Network": "true",
  "Cache-Control": "no-store",
};

const log = (...a: unknown[]) => console.log(new Date().toLocaleTimeString("pt-BR"), ...a);

const URL_OK = /^https:\/\/((www|m)\.)?(youtube\.com|youtu\.be|twitch\.tv|kick\.com)\//i;
const TRECHO_OK = /^\d{1,2}:\d{2}(:\d{2})?(\.\d+)?-\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$/;
const ID_OK = /^[A-Za-z0-9_-]{1,40}$/;
const NOME_OK = /^[A-Za-z0-9._-]{1,100}$/;

type Pedido = { id: string; url: string; modo?: string; altura?: number; trechos?: string[] };

async function baixar(p: Pedido) {
  if (!p || typeof p.id !== "string" || !ID_OK.test(p.id)) throw new Error("id inválido");
  if (typeof p.url !== "string" || !URL_OK.test(p.url)) throw new Error("link não permitido");
  const trechos = Array.isArray(p.trechos) ? p.trechos.map(String) : [];
  if (trechos.some((t) => !TRECHO_OK.test(t))) throw new Error("trecho inválido");
  const audio = p.modo === "audio";
  const altura = Math.min(Math.max(Math.floor(Number(p.altura) || 720), 144), 1080);

  const pasta = j(BAIXADOS, p.id);
  await Deno.mkdir(pasta, { recursive: true });
  const args = [
    "--no-playlist", "--newline", "--no-mtime", "--retries", "10", "--fragment-retries", "10",
    "--js-runtimes", `deno:${DENO}`, "--ffmpeg-location", FERR,
  ];
  if (audio) {
    args.push("-f", "ba[ext=m4a]/ba", "-o", j(pasta, `${p.id}.%(ext)s`));
  } else {
    args.push(
      "-f", `bv*[height<=${altura}][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=${altura}]+ba/b[height<=${altura}]/b`,
      "--merge-output-format", "mp4",
    );
    if (trechos.length) {
      for (const t of trechos) args.push("--download-sections", `*${t}`);
      args.push("-o", j(pasta, `${p.id}_%(section_start)d.%(ext)s`));
    } else {
      args.push("-o", j(pasta, `${p.id}.%(ext)s`));
    }
  }
  args.push(p.url);

  log(`baixando ${p.id} (${audio ? "áudio" : `vídeo ${altura}p`}${trechos.length ? `, ${trechos.length} trecho(s)` : ""})...`);
  const inicio = new Date().toISOString();
  const r = await new Deno.Command(YTDLP, { args, cwd: pasta, stdout: "piped", stderr: "piped" }).output();
  const texto = new TextDecoder().decode(r.stdout) + "\n" + new TextDecoder().decode(r.stderr);
  await Deno.writeTextFile(j(pasta, "log.txt"), texto);

  const arquivos: { nome: string; bytes: number }[] = [];
  for await (const e of Deno.readDir(pasta)) {
    if (e.isFile && !/\.(txt|json|part|ytdl|temp)$/i.test(e.name) && !e.name.includes(".part")) {
      arquivos.push({ nome: e.name, bytes: (await Deno.stat(j(pasta, e.name))).size });
    }
  }
  const status = {
    id: p.id, ok: r.success, codigo: r.code, arquivos, inicio, fim: new Date().toISOString(),
    final_do_log: texto.slice(-2000),
  };
  await Deno.writeTextFile(j(pasta, "status.json"), JSON.stringify(status, null, 2));
  log(r.success ? `pronto: ${p.id} (${arquivos.map((a) => a.nome).join(", ")})` : `ERRO em ${p.id} — veja baixados${SEP}${p.id}${SEP}log.txt`);
}

async function vigiarPedidos() {
  while (true) {
    try {
      const nomes: string[] = [];
      for await (const e of Deno.readDir(PEDIDOS)) if (e.isFile && e.name.endsWith(".json")) nomes.push(e.name);
      nomes.sort();
      for (const nome of nomes) {
        const caminho = j(PEDIDOS, nome);
        let p: Pedido | null = null;
        try { p = JSON.parse(await Deno.readTextFile(caminho)); } catch { log(`pedido ilegível: ${nome}`); }
        await Deno.rename(caminho, j(FEITOS, `${Date.now()}_${nome}`));
        if (p) {
          try { await baixar(p); } catch (err) { log(`pedido ${nome} recusado: ${(err as Error).message}`); }
        }
      }
    } catch (err) {
      log("erro lendo pedidos:", (err as Error).message);
    }
    await new Promise((r) => setTimeout(r, 3000));
  }
}

async function status() {
  const baixados: unknown[] = [];
  for await (const e of Deno.readDir(BAIXADOS)) {
    if (!e.isDirectory) continue;
    try {
      baixados.push(JSON.parse(await Deno.readTextFile(j(BAIXADOS, e.name, "status.json"))));
    } catch {
      baixados.push({ id: e.name, ok: null });
    }
  }
  const prontos: { nome: string; bytes: number }[] = [];
  for await (const e of Deno.readDir(PRONTOS)) {
    if (e.isFile) prontos.push({ nome: e.name, bytes: (await Deno.stat(j(PRONTOS, e.name))).size });
  }
  return { servidor: "cortes-on-time", versao: 1, baixados, prontos };
}

const TIPOS: Record<string, string> = { mp4: "video/mp4", mov: "video/quicktime", jpg: "image/jpeg", png: "image/png" };

Deno.serve({
  hostname: "127.0.0.1",
  port: PORTA,
  onListen: () => log(`servidor ligado em http://127.0.0.1:${PORTA} — deixe esta janela aberta.`),
}, async (req) => {
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
  const url = new URL(req.url);
  if (url.pathname === "/status") return Response.json(await status(), { headers: CORS });
  const m = url.pathname.match(/^\/prontos\/([^/]+)$/);
  if (m) {
    const nome = decodeURIComponent(m[1]);
    if (NOME_OK.test(nome)) {
      try {
        const info = await Deno.stat(j(PRONTOS, nome));
        const f = await Deno.open(j(PRONTOS, nome), { read: true });
        const ext = nome.split(".").pop()!.toLowerCase();
        return new Response(f.readable, {
          headers: { ...CORS, "Content-Type": TIPOS[ext] ?? "application/octet-stream", "Content-Length": String(info.size) },
        });
      } catch {
        return new Response("não encontrado", { status: 404, headers: CORS });
      }
    }
  }
  return new Response("Cortes On Time", { status: 404, headers: CORS });
});

vigiarPedidos();
