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


def amostras(corpo):
    w = wave.open(io.BytesIO(base64.b64decode(corpo["contents"][0]["parts"][0]["inlineData"]["data"])))
    n = w.getnframes()
    return w, struct.unpack(f"<{n}h", w.readframes(n))


def audio(corpo):
    w, am = amostras(corpo)
    return w.getframerate(), w.getnchannels(), len(am) / w.getframerate(), max(map(abs, am))


def frequencia(corpo):
    """Pelo número de vezes que a onda cruza o zero em 1 s, longe do começo e do fim."""
    am = amostras(corpo)[1]; am = am[len(am) // 2 - 8000:][:16000]
    return sum((a < 0) != (b < 0) for a, b in zip(am, am[1:])) / 2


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
    # em função, e não em texto: a segurança da página (CSP) barra texto quando a primeira conferência ainda não passou
    pag.wait_for_function("() => document.querySelector('.muda audio').duration > 1.5"); pag.screenshot(path="/tmp/web3.png")
    pag.click("text=Tentar de novo com o Flash"); expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
    assert pedidos[-1][0] == "gemini-3.8-flash" and pag.locator(".muda").count() == 0 and pag.locator("#texto p").count() == 1

    # recusou (com erro ou sem devolver texto): o áudio não some, nem recarregando a página, e dá para tentar de novo
    CURTO = "Object.assign(CFG, {min: 3, max: 5, salvar: 1, espera: .3})"
    for recusa, motivo in ((lambda: plano.append(400), "erro 400"), (lambda: mudo.extend([""] * 4), "não devolveu texto")):
        pag.click("#gravar"); pag.click("#gravar"); pag.wait_for_timeout(2500); recusa(); pag.click("#gravar")
        expect(pag.locator("#status")).to_contain_text("1 parte não virou texto", timeout=15000)
        expect(pag.locator(".muda")).to_contain_text(motivo); expect(pag.locator("#resumir")).to_be_disabled()
        pag.reload(); pag.evaluate(CURTO); expect(pag.locator(".muda")).to_contain_text(motivo)
        pag.wait_for_function("() => document.querySelector('.muda audio').duration > 1.5"); pag.screenshot(path="/tmp/web4.png")
        pag.click("#gravar"); expect(pag.locator("#status")).to_contain_text("áudio que não virou texto")  # avisa antes de apagar
        pedidos.clear(); pag.click("text=Tentar de novo"); expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
        assert audio(pedidos[0][1])[2] >= 1.5 and pag.locator(".muda").count() == 0 and pag.locator("#texto p").count() == 1
        pag.evaluate("apagarAte = 0"); pag.select_option("#fonte", "mic")

    # aberta em outra aba no meio da gravação: a segunda espera, sem gastar pedido, e assume quando a primeira fecha
    pag.click("#gravar"); pag.click("#gravar"); pag.evaluate("CFG.min = CFG.max = 60"); pag.wait_for_timeout(2500); pedidos.clear()
    dois = ctx.new_page(); dois.on("pageerror", lambda e: erros.append(str(e))); dois.goto(URL)
    expect(dois.locator("#status")).to_contain_text("outra aba"); expect(dois.locator("#gravar")).to_be_disabled(); dois.screenshot(path="/tmp/web5.png")
    dois.wait_for_timeout(1500); assert not pedidos and pag.inner_text("#rotulo") == "Parar", len(pedidos)
    pag.close(run_before_unload=False); pag = dois; expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
    expect(pag.locator("#gravar")).to_be_enabled(); assert len(pedidos) == 1 and audio(pedidos[0][1])[2] >= 1.5
    pag.evaluate(CURTO); pag.select_option("#fonte", "mic")

    # fechou no meio: o que já estava gravado volta e é transcrito
    pag.click("#gravar"); pag.click("#gravar"); pag.evaluate("CFG.min = CFG.max = 60"); pag.wait_for_timeout(3500); pedidos.clear()
    pag.close(run_before_unload=False); pag = ctx.new_page(); pag.on("pageerror", lambda e: erros.append(str(e))); pag.goto(URL)
    expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000); assert len(pedidos) == 1 and audio(pedidos[0][1])[2] >= 1.5

    pag.set_viewport_size({"width": 390, "height": 800}); assert pag.evaluate("document.documentElement.scrollWidth") <= 390
    assert not erros, erros
    ctx.close()

    # som de outra guia, de verdade. Sem os aparelhos falsos, que entregam sempre o mesmo som, e sem o --mute-audio
    # do Playwright, que deixa toda guia muda. A guia toca 700 Hz; muda, a página tem que dizer que não chegou som.
    ctx = p.chromium.launch_persistent_context(os.path.join(tmp, "perfil2"), channel="chrome", headless=True, ignore_default_args=["--mute-audio"], args=[
        "--no-sandbox", "--no-proxy-server", "--auto-select-tab-capture-source-by-title=Aula de teste", "--autoplay-policy=no-user-gesture-required"])
    ctx.route("https://generativelanguage.googleapis.com/**", gemini)
    pag = ctx.new_page(); pag.on("pageerror", lambda e: erros.append(str(e))); pag.goto(URL)
    pag.fill("#chave", "boa" + "x" * 30); pag.click("text=Guardar chave"); expect(pag.locator("#status")).to_contain_text("guardada")
    aula = ctx.new_page(); aula.goto(URL + "README.md"); aula.set_content("<title>Aula de teste</title>")
    aula.evaluate("() => { const c = window.c = new AudioContext(), o = new OscillatorNode(c, {frequency: 700}), v = window.v = new GainNode(c, {gain: .3}); o.connect(v).connect(c.destination); o.start(); }")
    for volume in (.3, 0):
        aula.evaluate("x => { v.gain.value = x; }", volume); pag.bring_to_front(); pag.evaluate("apagarAte = Date.now() + 15000"); pedidos.clear()
        pag.click("#gravar"); expect(pag.locator("#rotulo")).to_have_text("Parar"); pag.wait_for_timeout(3500); pag.click("#gravar")
        if volume:
            expect(pag.locator("#status")).to_have_text("Pronto.", timeout=15000)
            hz, pico = frequencia(pedidos[0][1]), audio(pedidos[0][1])[3]; assert 690 <= hz <= 710 and 9000 <= pico <= 11000, (hz, pico)
        else:
            expect(pag.locator(".muda")).to_contain_text("não chegou som"); assert not pedidos
    assert not erros, erros
    ctx.close(); print("tudo certo")
