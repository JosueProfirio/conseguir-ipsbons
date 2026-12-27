# Prompt de restauração — OpenCode Infinite (Rune) + rotas

Copie o bloco abaixo e cole no chat do agente do **OpenCode** na máquina nova, com este repositório aberto (ou informe no início o caminho dele). O agente vai rodar comandos no PowerShell e pode pedir UAC/senha para instalar programas.

## Prompt completo (copie tudo entre as linhas)

```text
Você está numa máquina Windows recém-formatada (ou nova) e deve restaurar a configuração do OpenCode Infinite (Rune) e as rotas de saída descritas no repositório `conseguir-ipsbons` (pasta atual). Execute os passos em ordem, usando PowerShell. Não peça confirmação para passos reversíveis; peça só quando o Windows exigir UAC/senha ou quando precisar de um caminho de backup. Ao final, responda em português, curto e direto.

CONTEXTO TÉCNICO
- O gateway free-tier do OpenCode limita por IP de saída/dia: ao estourar devolve HTTP 429 / FreeUsageLimitError. O Rune troca de rota/IP sozinho com auto=true e autoRoute=true (attempts=15).
- A sessão sai por `opencode-cli serve --service` → app Rune (proxy local http://127.0.0.1:18120) → rota definida em %APPDATA%\rune-opencode\infinite.json → gateway.
- Rotas validadas neste projeto: WARP, PSIPHON, LANTERN (com o app conectado), listas HTTP/SOCKS5, TOR, NONE e AUTO. WINDSCRIBE só funciona com o app conectado antes de o Rune usar o modo.
- O único teste confiável do gateway é o CLI oficial (scripts/probe-route.py). NUNCA use curl direto no gateway como teste: ele retorna 429 até em IP limpo. `curl.exe -x http://127.0.0.1:18120 https://api.ipify.org` serve apenas para ver o IP de saída atual.
- O bucket diário zera às 00:00 UTC (21:00 UTC-3).

PASSO 1 — RECONHECER O AMBIENTE
- Confirme que a pasta atual é o repositório (scripts/, config/infinite.json, PROMPT-RESTORE.md). Se não estiver, peça o caminho ou clone com `gh repo clone JosueProfirio/conseguir-ipsbons` (repositório privado; se `gh auth status` falhar, peça ao usuário para autenticar).
- Confirme PowerShell e Python 3 (`python --version`). Confirme git/gh se disponíveis.
- Verifique o que já está instalado:
  - Rune: %LOCALAPPDATA%\Programs\OpenCode Infinite Rune\opencode-desktop.exe
  - WARP: C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe
  - Windscribe: C:\Program Files\Windscribe\windscribe-cli.exe
  - Lantern: C:\Program Files\Lantern\lantern.exe
  - Core do Psiphon: %LOCALAPPDATA%\Programs\Psiphon3\psiphon-tunnel-core.exe
- Se o Rune estiver rodando, feche-o antes dos passos 2-4 (`taskkill /IM opencode-desktop.exe /F` se necessário).

PASSO 2 — RESTAURAR O BACKUP (SE EXISTIR)
- Procure um zip de backup do Rune com nome `rune-YYYYMMDD-HHMMSS.zip` ou a pasta `rune-backup\rune-*` em: pasta do repositório, Downloads, OneDrive/Google Drive sincronizados e unidades removíveis. Se encontrar mais de um, use o mais recente; se houver dúvida, pergunte o caminho ao usuário.
- Se existir backup: com o Rune fechado, rode:
  `python scripts/rune-restore.py "<caminho-do-zip-ou-pasta>" --yes`
  Isso restaura infinite.json, listas de proxies, chats (opencode.db), banco do app Rune, configs do Tor/Psiphon, prefs do Lantern/Windscribe e o core do Psiphon.
- Se NÃO existir backup: siga sem ele; no passo 4 aplique a config do repositório com `python scripts/apply-config.py`. Avise no relatório final que chats/configs antigos não foram restaurados.

PASSO 3 — INSTALAR O QUE FALTAR (pode exigir UAC; avise o usuário antes)
- Python 3 (se faltar): `winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements` (ou peça ao usuário para instalar).
- Rune: se não estiver instalado, baixe e execute `OpenCode-Infinite-Desktop.exe` das releases https://gitlab.com/jekooo/opencode-infinite/-/releases (se o GitLab responder 429, tente de novo alguns minutos depois ou peça o instalador ao usuário). Instala em %LOCALAPPDATA%\Programs\OpenCode Infinite Rune.
- WARP: `winget install -e --id Cloudflare.Warp --accept-package-agreements --accept-source-agreements`
- Windscribe (opcional; precisa da conta do usuário): `winget install -e --id Windscribe.Windscribe --accept-package-agreements --accept-source-agreements`
- Lantern:
  `curl.exe -L -o "$env:TEMP\lantern-installer.exe" https://github.com/getlantern/lantern/releases/latest/download/lantern-installer.exe`
  e execute o instalador.
- Core do Psiphon (se não veio no backup): instale/abra o cliente oficial https://psiphon.ca/psiphon3.exe para obter o core ou peça o arquivo ao usuário; o Rune espera o executável em %LOCALAPPDATA%\Programs\Psiphon3\psiphon-tunnel-core.exe. Se não conseguir, pule a rota PSIPHON e avise (as outras continuam funcionando).
- Depois de instalar, abra o Rune e aguarde o proxy 127.0.0.1:18120 responder.

PASSO 4 — APLICAR A CONFIGURAÇÃO DO RUNE
- Se você restaurou backup, confira %APPDATA%\rune-opencode\infinite.json: deve ter mode "AUTO", auto true, attempts 15, autoRoute true, warpEngine "auto", custom com 12 linhas e socks com 5.
- Se não restaurou backup, ou se o infinite.json atual estiver diferente de config/infinite.json, rode:
  `python scripts/apply-config.py --dry-run`
  `python scripts/apply-config.py`
  (o script faz backup .bak-<timestamp> do atual; o Rune aplica a quente)
- Garanta que o arquivo final tenha mode "AUTO", auto true, autoRoute true e attempts 15.

PASSO 5 — CONECTAR AS ROTAS QUE DEPENDEM DE APP
- WARP: confira o serviço com `Get-Service warp-svc` (deve estar Running). O Rune chama `warp-cli connect` ao usar a rota WARP; não precisa deixar a janela do app aberta.
- Lantern: rode `python scripts/lantern-connect.py --status`. Se retornar conectado (tun0), ok. Se não, rode `python scripts/lantern-connect.py` (ele abre o app, clica no toggle central e espera o tun0 + IP). Se falhar, peça ao usuário para abrir o Lantern e clicar em conectar manualmente.
- Windscribe (só se o usuário quiser usar a rota): conecte com `& "C:\Program Files\Windscribe\windscribe-cli.exe" connect best` e confira com `status`.
- Tor, HTTP, SOCKS5 e Psiphon são acionados pelo Rune conforme o modo/AUTO.

PASSO 6 — VALIDAR COM O ORÁCULO
- Com o Rune aberto, rode: `python scripts/probe-route.py`
- Espere: `OK ... pong` e exit 0.
- Se LIMITED: aguarde 10 s e repita (até 3 vezes) — o Rune deve rotacionar sozinho. Se continuar, vá para o passo 7.
- Se TIMEOUT ou OTHER: vá para o passo 7.
- Se OK: pule para o passo 8.

PASSO 7 — DIAGNÓSTICO E FALLBACK DE ROTA (se o probe falhou)
- Veja o IP de saída atual: `curl.exe -sS -m 6 -x http://127.0.0.1:18120 https://api.ipify.org`
- Teste rotas isoladas, sempre com backup e rollback: copie o infinite.json atual para `.bak-diag`, mude apenas o campo "mode" (com python ou editando o JSON e gravando de forma atômica), aguarde ~15 s, rode `python scripts/probe-route.py` e veja o IP. Ordem sugerida: WARP → LANTERN (se conectado) → PSIPHON → TOR → AUTO.
- Faça um teste de cada vez e nunca deixe de restaurar mode=AUTO no final. O Rune aplica a quente; se a rota travar, feche o Rune, restaure o backup do infinite.json e reabra.
- Se nada responder, pare e reporte o erro exato ao usuário.

PASSO 8 — LIMPEZA E RELATÓRIO
- Remova as sessões de teste `cli-probe` usando o próprio CLI (não edite opencode.db manualmente): na pasta %TEMP%\opencode\cli_probe (crie se não existir), use o opencode-cli.exe mais recente encontrado em %APPDATA%\rune-opencode\cli\*\ com `session list --format json` e, para cada sessão com title "cli-probe", rode `session delete <id>`.
- NÃO faça commit de backups, zips, infinite-tokens.json nem bancos — eles estão no .gitignore e contêm dados pessoais.
- Responda ao usuário em português, em tópicos curtos:
  1. Backup restaurado? (caminho e data) ou "sem backup, só config do repo".
  2. Apps instalados/encontrados (Rune, WARP, Windscribe, Lantern, Psiphon core).
  3. Rotas conectadas (WARP/Lantern/Windscribe) e modo final do Rune (deve ser AUTO).
  4. Resultado do último probe (OK/LIMITED/TIMEOUT/OTHER + tempo e IP de saída).
  5. Pendências (ex.: Lantern precisa de clique manual, Windscribe sem login, PSIPHON sem core, GitLab 429).
```

## Versão curta (atalho)

Se o repositório já estiver aberto na máquina:

```text
Leia o arquivo PROMPT-RESTORE.md neste repositório e execute a restauração completa que ele descreve: restaurar backup se existir, instalar o que faltar, aplicar a configuração do Rune, conectar Lantern/WARP, validar com scripts/probe-route.py e reportar em português.
```
