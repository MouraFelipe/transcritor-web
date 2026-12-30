# Transcritor web

Grava e transcreve no navegador, sem instalar nada. Versão de teste.

**Abrir:** https://mourafelipe.github.io/transcritor-web/

- Usa a API do Gemini com a chave da própria pessoa. A chave fica no `localStorage` do navegador e só é enviada ao Google.
- O som do computador funciona no Chrome, Edge e Brave do PC. No celular, só o microfone.
- O áudio é cortado em partes de cerca de 2 minutos, numa pausa da fala. Cada parte fica no navegador (IndexedDB) até virar texto.
- Os modelos mais novos são descobertos na hora: Flash-Lite para transcrever e Flash para resumir. Se um estiver sem limite, tenta o outro.

## Testes

`python3 testes/teste.py` abre a página no Chrome com um Gemini de mentira.
