# WhatsApp Transcritor (local)

Transcreve mensagens de voz do **WhatsApp Web** usando o Whisper rodando no seu PC.
Nenhum áudio sai do computador.

```
web.whatsapp.com ──(extensão)──► http://127.0.0.1:8765 ──► faster-whisper (CPU)
```

## Estrutura

- `server/`: servidor Python (FastAPI + faster-whisper). Escuta só em `127.0.0.1:8765`.
- `extension/`: extensão Manifest V3 para Brave, Edge e Chrome.

## Uso

0. **Instalação** (só na primeira vez, precisa de Python 3.12 e Node.js): na pasta do projeto, rode `npm run setup`.
1. **Ligue o servidor:** na pasta do projeto, rode `npm start` e espere aparecer "Servidor pronto". Para desligar, use Ctrl+C.
2. **Instale a extensão** (só na primeira vez):
   - Brave: abra `brave://extensions`. Edge: `edge://extensions`. Chrome: `chrome://extensions`.
   - Ative o **Modo de desenvolvedor**.
   - Clique em **Carregar sem compactação** e selecione a pasta `extension`.
3. Abra o `web.whatsapp.com` ou recarregue a página se já estiver aberta.
4. Cada mensagem de voz ganha um botão **📝 Transcrever**.
   - Plano B: o botão verde flutuante 📝 transcreve o **último áudio que você tocou**.

As transcrições ficam salvas na extensão. Para apagá-las, use o popup da extensão.

## Configuração (variáveis de ambiente)

No PowerShell: `$env:WT_MODEL="small"; npm start`

| Variável      | Padrão           | Observação |
|---------------|------------------|------------|
| `WT_MODEL`    | `large-v3-turbo` | `small` é bem mais rápido, com qualidade menor |
| `WT_LANGUAGE` | `pt`             | vazio = detecção automática |
| `WT_THREADS`  | nº de núcleos    | |
| `WT_PROMPT`   | (vazio)          | texto de contexto para o Whisper; pode fazer o modelo inventar frases |
| `WT_PORT`     | `8765`           | se mudar, ajuste também `extension/background.js` e o `manifest.json` |

## Se os botões sumirem

O WhatsApp muda o HTML de vez em quando. Ajuste os seletores em `PLAY_SELECTORS`
no início de `extension/content.js`. O botão flutuante continua funcionando mesmo nesse caso.
