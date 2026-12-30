"""Abre a página no Chrome com um Gemini de mentira. Uso: python3 testes/teste.py (precisa de playwright e do Chrome)."""
import base64, functools, http.server, io, json, math, os, struct, tempfile, threading, wave
from playwright.sync_api import expect, sync_playwright

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Mudo(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def tom(caminho, seg=30):
    """Som com pausas: 1,5 s de tom e 0,5 s de silêncio."""
    with wave.open(caminho, "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i / 17)) if i % 96000 < 72000 else 0) for i in range(48000 * seg)))


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Mudo, directory=RAIZ))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://localhost:{srv.server_port}/"
MODELOS = ["gemini-2.5-flash", "gemini-3.8-flash", "gemini-3.8-flash-lite", "gemini-3.10-flash-lite", "gemini-3.8-flash-image"]
pedidos, plano, mudo = [], [], []


def gemini(route):
    r = route.request
    if r.method == "OPTIONS":
        return route.fulfill(status=204, headers={"access-control-allow-origin": "*", "access-control-allow-headers": "*"})
    cab = {"access-control-allow-origin": "*", "content-type": "application/json"}
    if r.headers.get("x-goog-api-key", "").startswith("ruim"):
        return route.fulfill(status=400, headers=cab, body='{"error":{"message":"API key not valid"}}')
    if "/models?" in r.url:
        return route.fulfill(headers=cab, body=json.dumps({"models": [{"name": "models/" + m, "supportedGenerationMethods": ["generateContent"]} for m in MODELOS]}))
    corpo, modelo = r.post_data_json, r.url.split("/models/")[1].split(":")[0]
    pedidos.append((modelo, corpo))
    if plano:
        return route.fulfill(status=plano.pop(0), headers=cab, body="{}")
    parte = corpo["contents"][0]["parts"][0]
    if mudo:
        texto = mudo.pop()
    else:
        texto = f"frase {len(pedidos)} da aula." if "inlineData" in parte else "Título: **Will e going to**\n\nAula sobre futuro.\n- Regra"
    route.fulfill(headers=cab, body=json.dumps({"candidates": [{"content": {"parts": [{"text": texto}]}}],
                                                "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 10}}))


def audio(corpo):
    w = wave.open(io.BytesIO(base64.b64decode(corpo["contents"][0]["parts"][0]["inlineData"]["data"])))
    n = w.getnframes(); am = struct.unpack(f"<{n}h", w.readframes(n))
    return w.getframerate(), w.getnchannels(), n / w.getframerate(), max(map(abs, am))


with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    som = os.path.join(tmp, "som.wav"); tom(som)
    ctx = p.chromium.launch_persistent_context(os.path.join(tmp, "perfil"), channel="chrome", headless=True, args=[
        "--no-sandbox", "--no-proxy-server", "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", f"--use-file-for-fake-audio-capture={som}",
        "--auto-select-tab-capture-source-by-title=Aula de teste", "--autoplay-policy=no-user-gesture-required"])
    ctx.route("https://generativelanguage.googleapis.com/**", gemini)
    pag = ctx.new_page(); erros = []
    pag.on("pageerror", lambda e: erros.append(str(e))); pag.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and erros.append(m.text))
    pag.goto(URL)

    pag.click("#gravar"); expect(pag.locator("#status")).to_contain_text("chave")
    pag.fill("#chave", "ruim" + "x" * 30); pag.click("text=Guardar chave"); expect(pag.locator("#chaveMsg")).to_contain_text("recusou")
    pag.fill("#chave", "boa" + "x" * 30); pag.click("text=Guardar chave"); expect(pag.locator("#status")).to_contain_text("guardada")

    # microfone: corta em partes, na ordem, com contexto da anterior
    pag.evaluate("Object.assign(CFG, {min: 3, max: 5, salvar: 1, espera: .3})")
    pag.click("text=Aula de inglês"); pag.select_option("#fonte", "mic"); pag.click("#gravar")
    pag.wait_for_timeout(9000); pag.screenshot(path="/tmp/web1.png"); pag.click("#gravar")
    expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
    n = len(pedidos); assert n >= 2 and pag.locator("#texto p").count() == n, (n, pag.inner_text("#texto"))
    assert {m for m, _ in pedidos} == {"gemini-3.10-flash-lite"}
    taxa, canais, seg, pico = audio(pedidos[0][1]); assert (taxa, canais) == (16000, 1) and 3 <= seg <= 5.3 and pico > 2000, (taxa, canais, seg, pico)
    ins = pedidos[1][1]["systemInstruction"]["parts"][0]["text"]; assert "frase 1 da aula." in ins and "em inglês" in ins
    total = sum(audio(c)[2] for _, c in pedidos); assert 8 <= total <= 10.5, total

    # resumo usa o Flash; o arquivo sai com tudo
    pag.click("#resumir"); expect(pag.locator("#resumoTitulo")).to_have_text("Will e going to"); assert pedidos[-1][0] == "gemini-3.8-flash"
    with pag.expect_download() as d:
        pag.click("#baixar")
    t = open(d.value.path(), encoding="utf-8").read(); assert "frase 1 da aula." in t and "Aula sobre futuro." in t and "Pedidos ao Gemini" in t
    pag.screenshot(path="/tmp/web2.png", full_page=True)

    # pede um segundo clique antes de apagar; sem limite, troca de modelo; todos sem limite, espera e tenta de novo
    pag.click("#gravar"); expect(pag.locator("#status")).to_contain_text("apaga"); assert pag.locator("#texto p").count() == n
    pedidos.clear(); plano[:] = [429, 503, 429, 429, 429]
    pag.click("#gravar"); pag.wait_for_timeout(2500); pag.click("#gravar")
    expect(pag.locator("#status")).to_have_text("Pronto.", timeout=20000); assert pag.locator("#texto p").count() == 1 and len(pedidos) == 6, [m for m, _ in pedidos]

    # sem fala: mostra o aviso, guarda o áudio e tenta com o Flash
    pag.click("#gravar"); mudo[:] = ["[sem fala]"]; pag.click("#gravar"); pag.wait_for_timeout(2500); pag.click("#gravar")
    expect(pag.locator(".muda")).to_contain_text("não ouviu fala", timeout=15000)
    pag.wait_for_function("document.querySelector('.muda audio').duration > 1.5"); pag.screenshot(path="/tmp/web3.png")
    pag.click("text=Tentar de novo com o Flash"); expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
    assert pedidos[-1][0] == "gemini-3.8-flash" and pag.locator(".muda").count() == 0 and pag.locator("#texto p").count() == 1

    # fechou no meio: o que já estava gravado volta e é transcrito
    pag.click("#gravar"); pag.click("#gravar"); pag.evaluate("CFG.min = CFG.max = 60"); pag.wait_for_timeout(3500); pedidos.clear()
    pag.close(run_before_unload=False); pag = ctx.new_page(); pag.on("pageerror", lambda e: erros.append(str(e))); pag.goto(URL)
    expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000); assert len(pedidos) == 1 and audio(pedidos[0][1])[2] >= 1.5

    # som de outra guia, pela janela de compartilhar
    aula = ctx.new_page(); aula.goto(URL + "README.md"); aula.set_content(f"<title>Aula de teste</title><audio autoplay loop src='data:audio/wav;base64,{base64.b64encode(open(som,'rb').read()).decode()}'></audio>"); aula.wait_for_timeout(800)
    pag.bring_to_front(); pag.evaluate("CFG.min = CFG.max = 60"); pag.select_option("#fonte", "pc"); pedidos.clear()
    pag.click("#gravar"); pag.click("#gravar"); pag.wait_for_timeout(4500)
    print("guia:", pag.inner_text("#status"), "|", pag.inner_text("#rotulo"))
    if pag.inner_text("#rotulo") == "Parar":
        pag.click("#gravar"); expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
        assert pedidos and audio(pedidos[0][1])[3] > 1500; print("guia: som chegou, pico", audio(pedidos[0][1])[3])
    pag.set_viewport_size({"width": 390, "height": 800}); assert pag.evaluate("document.documentElement.scrollWidth") <= 390
    assert not erros, erros
    ctx.close(); print("tudo certo")
