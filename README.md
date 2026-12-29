# WhatsApp Transcritor (local)

Transcreve mensagens de voz do WhatsApp usando o Whisper rodando no seu PC.
Funciona no **navegador** (WhatsApp Web) e no **app do Windows** (WhatsApp Desktop).
Nenhum áudio sai do computador.

```
web.whatsapp.com ──(extensão)────────────► http://127.0.0.1:8765 ──► faster-whisper (CPU)
WhatsApp Desktop ──(DevTools, porta 9333)─► servidor local
```

## Instalação (obrigatória, só na primeira vez)

> **Importante:** depois de baixar ou clonar o projeto do GitHub, rode `npm run setup` **antes**
> do primeiro `npm start`. O ambiente Python (`server\.venv`) não vem no repositório; ele é criado
> no seu computador por esse comando.

### 1. Pré-requisitos

- **Windows 10 ou 11**
- **Python 3.12** ([python.org/downloads](https://www.python.org/downloads/)). Na instalação, marque
  **"Add python.exe to PATH"**. Outras versões do Python não servem.
- **Node.js** ([nodejs.org](https://nodejs.org/)), usado só para rodar os comandos `npm`
- Internet e cerca de **3 GB livres** (dependências + modelo do Whisper)

Para conferir, abra um terminal novo e rode `py -3.12 --version` (ou `python --version`)
e `node --version`.

### 2. Instalar

Abra o PowerShell **na pasta do projeto** e rode:

```powershell
npm run setup
```

O comando confere se o Python 3.12 está instalado, cria o `server\.venv`, instala as dependências
e testa o resultado. Ele termina com **"Instalação concluída!"**. Se der erro, a mensagem explica
o que fazer, e é só rodar `npm run setup` de novo depois.

Na primeira vez que você rodar `npm start`, o modelo do Whisper (~500 MB) será baixado.
Isso acontece uma vez só.

### Problemas comuns

| Mensagem | O que fazer |
|----------|-------------|
| `O sistema não pode encontrar o caminho especificado.` | Faltou instalar. Rode `npm run setup`. |
| `ERRO: o ambiente Python ainda não foi instalado.` | Rode `npm run setup`. |
| `ERRO: Python 3.12 não foi encontrado.` | Instale o Python 3.12 marcando "Add python.exe to PATH", feche e abra o terminal e rode `npm run setup`. |
| `ERRO: a instalação está incompleta.` / `está corrompido` | Rode `npm run setup` de novo (ele refaz o que faltou). |
| `a execução de scripts foi desabilitada` | Use `npm.cmd` no lugar de `npm` (ex.: `npm.cmd run setup`). |

Para conferir a instalação a qualquer momento: `npm run check`.

## Como usar

Nos dois casos, primeiro **ligue o servidor** na pasta do projeto e espere aparecer "Servidor pronto"
(para desligar, use Ctrl+C):

```powershell
npm start
```

> Se o PowerShell disser que "a execução de scripts foi desabilitada", use `npm.cmd start`
> ou rode uma vez `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.

Cada mensagem de voz ganha um botão **Transcrever**. Depois de transcrever, **Ocultar** / **Mostrar**
esconde ou mostra o texto (a escolha fica salva para cada mensagem) e **Refazer** transcreve de novo.

### No navegador (WhatsApp Web)

1. Instale a extensão (só na primeira vez):
   - Abra `brave://extensions`, `edge://extensions` ou `chrome://extensions`.
   - Ative o **Modo de desenvolvedor**.
   - Clique em **Carregar sem compactação** e selecione a pasta `extension`.
2. Abra o `web.whatsapp.com` (ou recarregue, se já estiver aberto).

### No app (WhatsApp Desktop para Windows)

O app é o WhatsApp Web dentro de um WebView2. O servidor se conecta a ele pela porta de
depuração e injeta os mesmos botões da extensão (`server/app_bridge.py`). Não precisa instalar a extensão.

1. Ative a depuração **só para o WhatsApp** (só na primeira vez). Rode num **PowerShell como administrador**:

   ```powershell
   New-Item 'HKCU:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments' -Force | Out-Null; New-ItemProperty 'HKCU:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments' -Name 'WhatsApp.Root.exe' -Value '--remote-debugging-port=9333' -Force
   ```

2. Feche o WhatsApp por completo (inclusive o ícone perto do relógio) e abra de novo:

   ```powershell
   Stop-Process -Name WhatsApp.Root -Force
   ```

3. Com o `npm start` rodando, o terminal mostra "WhatsApp Desktop conectado: botões injetados no app."

**Desativar:** `Remove-ItemProperty 'HKCU:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments' -Name 'WhatsApp.Root.exe'`

Atenção: com a depuração ligada, qualquer programa do seu PC consegue controlar o WhatsApp
pela porta 9333. A porta não fica aberta para a rede, só para o próprio computador.

### Navegador e app ao mesmo tempo

Funciona: o mesmo `npm start` atende os dois. Cada um guarda o próprio histórico
(a extensão no armazenamento dela, o app no `localStorage` do próprio app), e as transcrições
são feitas uma por vez.

## Estrutura

- `server/server.py`: servidor Python (FastAPI + faster-whisper). Escuta só em `127.0.0.1:8765`.
- `server/app_bridge.py`: ponte com o WhatsApp Desktop.
- `server/app_recorder.py`: plano B para o app (janela que grava o som do PC).
- `extension/`: extensão Manifest V3 para Brave, Edge e Chrome.
- `scripts/setup.js`: instalação (`npm run setup`).
- `scripts/check.js`: verificação que roda sozinha antes de `npm start` e `npm run app`.

Para mudar os botões, edite `extension/content.js` e `extension/content.css`. Esses arquivos valem
**para o navegador e para o app**. Depois de editar:

- **App:** reinicie o `npm start` e reabra o WhatsApp Desktop.
- **Navegador:** clique no ↻ da extensão e recarregue o WhatsApp Web.

## Plano B: janela de gravação

Se a ponte com o app quebrar, com o servidor ligado rode `npm run app` em outro terminal.
Clique em **Gravar**, dê play no áudio no WhatsApp e, quando terminar, clique em **Parar e transcrever**.
A janela grava o que sai na saída de som padrão, então evite outros sons tocando ao mesmo tempo.
Nela, o texto não fica salvo.

## Configuração (variáveis de ambiente)

No PowerShell: `$env:WT_MODEL="large-v3-turbo"; npm start`

| Variável        | Padrão           | Observação |
|-----------------|------------------|------------|
| `WT_MODEL`      | `small`          | `large-v3-turbo` tem qualidade melhor, mas é mais lento e usa mais RAM |
| `WT_LANGUAGE`   | `pt`             | vazio = detecção automática |
| `WT_THREADS`    | nº de núcleos    | |
| `WT_PROMPT`     | (vazio)          | texto de contexto para o Whisper; pode fazer o modelo inventar frases |
| `WT_PORT`       | `8765`           | se mudar, ajuste também `extension/background.js` e o `manifest.json` |
| `WT_DEBUG_PORT` | `9333`           | porta do WhatsApp Desktop; `0` desliga a ponte |

## Se os botões sumirem

O WhatsApp muda o HTML de vez em quando. Ajuste os seletores em `PLAY_SELECTORS`
no início de `extension/content.js`.
