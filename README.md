# conseguir-ipsbons

**Rotas de saída do OpenCode Infinite (Rune): testes reais, configuração e restauração em uma máquina nova.**

Este repositório registra como o Rune escapa do `FreeUsageLimitError` (HTTP 429) do gateway free-tier do OpenCode trocando o IP de saída, quais rotas foram testadas, como reproduzir os testes e como salvar/restaurar tudo depois de formatar o PC. O prompt pronto para uma IA do OpenCode fazer a restauração está em [`PROMPT-RESTORE.md`](PROMPT-RESTORE.md).

## Como funciona

- O gateway free-tier (`opencode/deepseek-v4.1-flash-free`) aplica um bucket diário **por IP de saída**. Quando o IP estoura, responde `FreeUsageLimitError` (429).
- O Rune sobe um proxy local em `http://127.0.0.1:18120` e encaminha o tráfego pela rota definida em `%APPDATA%\rune-opencode\infinite.json`.
- Com `auto: true` e `autoRoute: true`, o Rune troca de rota/IP sozinho quando leva 429 (até `attempts: 15`).
- Fluxo de uma sessão: `opencode-cli serve --service` → app Rune (proxy `18120`) → rota escolhida (`AUTO`: WARP, Psiphon, Lantern, etc.) → gateway.
- O bucket zera às **00:00 UTC** (21:00 no horário de Brasília, UTC-3).

### Regra de ouro para testar

O gateway **não aceita requisição crua**: `curl` direto no endpoint devolve 429 mesmo de IP limpo. O único oráculo confiável é o próprio CLI do Rune:

```powershell
$cli = (Get-ChildItem "$env:APPDATA\rune-opencode\cli" -Recurse -Filter opencode-cli.exe |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
$env:HTTPS_PROXY = "http://127.0.0.1:18120"
$env:HTTP_PROXY  = "http://127.0.0.1:18120"
& $cli run --model opencode/deepseek-v4.1-flash-free --format json --title cli-probe "Reply with exactly: pong"
```

- `pong` → rota limpa.
- `FreeUsageLimitError` → este IP já gastou o bucket do dia.
- O script [`scripts/probe-route.py`](scripts/probe-route.py) encapsula isso: limpa `HTTP(S)_PROXY` do ambiente antes de montar o env e injeta o proxy do Rune.
- `curl -x http://127.0.0.1:18120 https://api.ipify.org` serve **só** para ver o IP de saída atual do Rune — não é teste do gateway.

### Troca de modo com segurança

Toda troca de `mode` foi feita num único script: backup de `infinite.json` → escrever o novo `mode` (o Rune aplica a quente) → monitorar o IP de saída via `http://127.0.0.1:18120` com `curl -x` → rodar o CLI probe → restaurar `WARP`/`AUTO` se falhar.

Isso evita deixar o Rune preso num modo que não responde (aconteceu com `PROXY`, `SOCKS` e `WINDSCRIBE`) e derrubar a sessão junto.

## Rotas testadas (26/12/2026)

| Rota | Como funciona | Resultado | Observações |
|---|---|---|---|
| **WARP** | Cloudflare One Client (`warp-svc` + `warp-cli`); Rune usa `warpEngine: auto` e o proxy local `127.0.0.1:40000` | **OK** — pong 3/3, ~2 s | Exit `104.28.x.x`; rotaciona sozinho ao queimar. Rota mais estável do `AUTO`. |
| **PSIPHON** | Core oficial em `%LOCALAPPDATA%\Programs\Psiphon3\psiphon-tunnel-core.exe` + `%APPDATA%\rune-opencode\psiphon.config.json` | **OK** — pong (~6 s) | Exit `107.170.34.166` no teste. O processo `psiphon-tunnel-core` fica rodando. |
| **LANTERN** | App Lantern v11.0.1 (`C:\Program Files\Lantern\lantern.exe`) conectado; sobe o adaptador `tun0` (`sing-tun Tunnel`) | **OK** — pong 2,7 s com `mode=LANTERN` | Exit `163.176.48.66` (GRU/BR) no teste. Plano grátis: **512 MB/dia**. Conectado, vira a rota default do PC inteiro. |
| **WINDSCRIBE** | App + `"C:\Program Files\Windscribe\windscribe-cli.exe" connect best` | CLI direto **OK** (~2,3 s, Miami - Vice, exit `135.136.5.104`); `mode=WINDSCRIBE` no Rune **falhou** | O Rune não conecta o app sozinho: alguém precisa conectar antes. Sem o app conectado, o proxy `18120` cai. |
| **NONE (IP próprio)** | Sem VPN; sai pelo IPv4 da operadora (`177.37.186.61` no teste) | **OK** e depois queimou | Sem rotação; não é plano B confiável. |
| **PROXY (HTTP)** | Lista `custom` em `infinite.json` (`host:port` por linha) | 600 candidatos → 19 vivos → 12 pongs no CLI; `mode=PROXY` no Rune **não respondeu** (~50 s) | 12 proxies ficaram em `custom`. Proxies públicos morrem em horas. |
| **SOCKS5** | Lista `socks` (`socks5://host:port` por linha) | 1000 candidatos → 6 vivos → 5 pongs no CLI; `mode=SOCKS` **não respondeu** (~55 s) | 5 proxies ficaram em `socks`. |
| **TOR** | Tor embutido no Rune (`resources\tor`) | **OK** em 5 exits; queima em minutos | Fallback rápido, não durável. |
| **AUTO** | Rune escolhe/rotaciona entre as rotas configuradas | **OK** — pong 2,6 s (com Lantern conectado) | Modo recomendado: `auto: true`, `attempts: 15`, `autoRoute: true`. |
| **MULLVAD** | App Mullvad VPN | **Não testado** | Não estava instalado e exige conta paga. |
| **URNETWORK** | Proxy hospedado URnetwork | **Descartado** | Exige plano Pro (`proxy_pro_required`). `urnProxy`/`urnClient` foram removidos do `config/infinite.json` por conterem credencial. |

### Detalhes do LANTERN (o que funciona e o que não funciona)

- O pacote do app **não** traz `lantern-radiance.exe`; o Rune espera por esse binário ou pelo app conectado.
- Tentar controlar o daemon `LanternSvc`/`lanternd.exe` diretamente não funcionou: o pipe `\\.\pipe\Lantern\lantern` fechava as conexões sem resposta na configuração atual.
- O que funcionou: clicar no toggle central da janela do app (`ORG_GETLANTERN_LANTERN_WINDOW`). O app sobe `tun0` em ~30 s e o Rune passa a usar `mode=LANTERN`.
- [`scripts/lantern-connect.py`](scripts/lantern-connect.py) automatiza isso: abre a janela, clica no toggle e espera `tun0` + IP de saída. `--status` só consulta.
- Se o clique automático falhar (escala/monitor diferente), abra o Lantern e clique no toggle manualmente.
- Para economizar os 512 MB/dia, desconecte o Lantern quando não estiver usando; o `AUTO` cai para WARP/Psiphon.

## Estrutura do repositório

```
conseguir-ipsbons/
├─ config/
│  └─ infinite.json          # config do Rune sanitizada (modo AUTO, listas de proxies)
├─ scripts/
│  ├─ apply-config.py        # aplica config/infinite.json no Rune (com backup do atual)
│  ├─ probe-route.py         # oráculo: CLI real via proxy 127.0.0.1:18120
│  ├─ lantern-connect.py     # conecta o app Lantern (toggle) e espera o tun0
│  ├─ rune-backup.py         # backup completo (pasta + .zip)
│  └─ rune-restore.py        # restaura backup (pasta ou .zip)
├─ PROMPT-RESTORE.md         # prompt pronto para colar numa IA do OpenCode
└─ README.md
```

Fora do git (veja `.gitignore`): `rune-backup/`, `*.zip`, `.bak-*`/`.pre-restore-*`, `infinite-tokens.json` e bancos de sessão.

### `config/infinite.json` — campos

- `mode`: rota ativa (`AUTO`, `WARP`, `PSIPHON`, `WINDSCRIBE`, `PROXY`, `SOCKS`, `TOR`, `LANTERN`, `NONE`).
- `auto`, `autoRoute`, `attempts`: rotação automática no 429 e número de tentativas.
- `warpEngine`: `auto`.
- `custom`: proxies HTTP, um `host:port` por linha (12 no teste).
- `socks`: proxies SOCKS5, um `socks5://host:port` por linha (5 no teste).
- `proxy`, `socksCurrent`: entradas selecionadas no momento.
- `burned`, `burnedAt`: IPs queimados e timestamp; zerados no repo.
- Demais flags (`fast`, `country`, `rotateUrl`, `vpnLocations`, `warpStable`, `failClosed`, `chainProxiesViaWarp`, `rotateForever`, `autoResumeGoal`): mantidas como estavam.
- `urnProxy`/`urnClient`: **removidos** do config do repo (credencial do URnetwork).
- As listas de proxies públicos são um retrato de 26/12/2026 e podem ter caído; servem de exemplo e podem ser substituídas por proxies que você testar.

## Scripts

### `scripts/apply-config.py`

Copia `config/infinite.json` → `%APPDATA%\rune-opencode\infinite.json` e guarda o atual como `.bak-<data-hora>`. O Rune relê o arquivo a quente (não precisa reiniciar).

```powershell
python scripts/apply-config.py --dry-run
python scripts/apply-config.py
```

### `scripts/probe-route.py`

Roda o CLI real com `HTTP(S)_PROXY=http://127.0.0.1:18120`:

- `OK` (exit 0) — rota limpa;
- `LIMITED` (exit 1) — IP queimado (`FreeUsageLimitError`);
- `TIMEOUT` (exit 3) — rota não respondeu;
- `OTHER` (exit 4) — outro erro.

```powershell
python scripts/probe-route.py
```

Cada probe cria uma sessão `cli-probe` no projeto temporário `%TEMP%\opencode\cli_probe`. Para limpá-las use o próprio CLI, **nunca** edite `opencode.db` na mão:

```powershell
$cli = (Get-ChildItem "$env:APPDATA\rune-opencode\cli" -Recurse -Filter opencode-cli.exe |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
Push-Location "$env:TEMP\opencode\cli_probe"
& $cli session list --format json
& $cli session delete <sessionID>
Pop-Location
```

### `scripts/lantern-connect.py`

```powershell
python scripts/lantern-connect.py --status   # só informa (exit 0 se tun0 ativo)
python scripts/lantern-connect.py            # abre, clica no toggle e espera o tun0
```

### `scripts/rune-backup.py` e `scripts/rune-restore.py`

```powershell
python scripts/rune-backup.py                                  # rune-backup/rune-AAAAMMDD-HHMMSS/ + .zip
python scripts/rune-backup.py --dest D:\Backups --with-cli     # opções: destino e incluir CLI
python scripts/rune-restore.py rune-backup\rune-AAAAMMDD-HHMMSS.zip          # pede confirmação
python scripts/rune-restore.py rune-backup\rune-AAAAMMDD-HHMMSS.zip --yes    # sem perguntar
```

O restore aceita pasta ou `.zip` (extrai para uma pasta temporária), faz cópia `.pre-restore-<data>` do que já existe e sobrescreve. **Feche o Rune antes de restaurar.**

O backup inclui:

- `%APPDATA%\rune-opencode\`: `infinite.json`, `infinite-tokens.json`, `psiphon.config.json`, `infinite/`, `psiphon/`, `tor/` (sem cache/tor-data) e `opencode.sqlite` (+ WAL/SHM, cópia bruta);
- `%USERPROFILE%\.local\share\opencode\opencode.db` (chats; cópia consistente via SQLite backup API) e `agents-md/`;
- `%USERPROFILE%\.config\opencode\opencode.json` e `service.json`;
- `%APPDATA%\org.getlantern\lantern\shared_preferences.json` e `%APPDATA%\Windscribe\` (arquivos ≤ 5 MB);
- `psiphon-tunnel-core.exe` (core do Psiphon).

Não inclui: os programas instalados (Rune, WARP, Windscribe, Lantern), o perfil do WARP e o `C:\ProgramData\Lantern` — isso se resolve reinstalando os apps e reconectando.

> O `.zip` contém histórico de chats e configurações pessoais (incluindo `infinite-tokens.json`). Guarde em nuvem/pen drive separado, **nunca** no repositório Git. O `.gitignore` já bloqueia esses arquivos.

## Reinstalar depois de formatar (passo a passo)

1. Instale o **Python 3** e clone o repositório (ele é privado; autentique com `gh auth login` e `gh repo clone JosueProfirio/conseguir-ipsbons`) — ou baixe o `.zip` do GitHub.
2. Instale o **OpenCode Infinite (Rune)**: instalador `OpenCode-Infinite-Desktop.exe` nas releases do projeto (`https://gitlab.com/jekooo/opencode-infinite/-/releases`; se o GitLab limitar o IP, tente de novo). O app instala em `%LOCALAPPDATA%\Programs\OpenCode Infinite Rune`.
3. Instale as rotas (UAC vai aparecer):
   - **Cloudflare WARP**: `winget install -e --id Cloudflare.Warp --accept-package-agreements --accept-source-agreements`
   - **Windscribe** (opcional, exige conta): `winget install -e --id Windscribe.Windscribe --accept-package-agreements --accept-source-agreements`
   - **Lantern**: `curl.exe -L -o "$env:TEMP\lantern-installer.exe" https://github.com/getlantern/lantern/releases/latest/download/lantern-installer.exe` e execute o instalador.
   - **Psiphon core**: vem no backup; sem backup, use o cliente oficial (`https://psiphon.ca/psiphon3.exe`) para obter o core ou pule a rota PSIPHON.
4. **Feche o Rune.** Restaure o backup (se tiver o `.zip`):
   ```powershell
   python scripts/rune-restore.py caminho\para\rune-AAAAMMDD-HHMMSS.zip
   ```
   Sem backup: `python scripts/apply-config.py` (aplica `config/infinite.json` do repo).
5. Abra o Rune e aguarde o proxy `127.0.0.1:18120` responder.
6. Conecte o que depende de app:
   - Lantern: `python scripts/lantern-connect.py` (ou clique manual no toggle);
   - Windscribe (se for usar): `& "C:\Program Files\Windscribe\windscribe-cli.exe" connect best`;
   - WARP, Tor, Psiphon, HTTP e SOCKS5 são acionados pelo Rune conforme o modo/AUTO.
7. Valide: `python scripts/probe-route.py` → espera `OK ... pong` (exit 0).
8. Limpe as sessões `cli-probe` criadas no passo 7.

### Atalho: prompt para a IA do OpenCode

Copie o bloco de [`PROMPT-RESTORE.md`](PROMPT-RESTORE.md) e cole no chat do agente na máquina nova, com o repositório aberto. O prompt manda a IA inspecionar o sistema, restaurar backup/config, instalar o que faltar, conectar as rotas, rodar o probe e reportar.

## Solução de problemas

- **`FreeUsageLimitError` mesmo com rota nova**: confirme que está testando com o CLI (não `curl`); aguarde a rotação (`auto: true`) e tente de novo; outro processo pode ter queimado o IP.
- **Rune parado / proxy 18120 sem resposta**: feche o Rune, restaure `infinite.json` de um `.bak-*` ou rode `apply-config.py` com `mode` em `AUTO`/`WARP`, reabra.
- **`mode=WINDSCRIBE` falhou**: o app não estava conectado; rode `windscribe-cli.exe connect best` antes.
- **`mode=LANTERN` retorna "The Lantern app is not connected"**: conecte o app (toggle) ou rode `lantern-connect.py`.
- **`mode=PROXY`/`SOCKS` travou**: proxies da lista caíram ou o modo não está saudável nesta build; volte para `AUTO`.
- **Limite diário**: zera às 00:00 UTC (21:00 UTC-3); cada IP tem seu próprio bucket.
- **GitLab 429**: a página de releases do Rune bloqueia temporariamente IPs compartilhados; tente outro IP ou baixe o instalador em outro momento.

## Estado validado

- `infinite.json`: `mode=AUTO`, `auto=true`, `autoRoute=true`, `attempts=15`, `warpEngine=auto`, `custom` com 12 proxies, `socks` com 5 proxies.
- Último teste com o CLI real: `OK ... pong` em ~2,7 s via Rune.
- Rotas que deram pong no CLI real: WARP, PSIPHON, LANTERN (app conectado), WINDSCRIBE (CLI direto), NONE (uma vez), TOR, HTTP/SOCKS5 (listas) e AUTO.
