# Antivírus (ClamAV) nos uploads

Verifica o conteúdo de todo upload de atividade (`utils/uploads.py`) contra um
daemon ClamAV via rede, além das checagens de extensão/MIME/magic-bytes que já
existiam.

## Isso não roda sozinho — você precisa provisionar o clamd

O Python só fala com um daemon `clamd` já rodando em algum host; não existe
um "ClamAV embutido" no processo da API. Passos:

1. Suba um `clamd` acessível pela rede do backend. Opções comuns:
   - Um serviço separado no Render (imagem Docker `clamav/clamav`, porta 3310).
   - Uma VM/container próprio na sua infra atual.
2. Configure no ambiente do backend:
   - `CLAMAV_ENABLED=true`
   - `CLAMAV_HOST=<host do clamd>`
   - `CLAMAV_PORT=3310` (padrão)
3. Deploy.

Sem `CLAMAV_ENABLED=true`, nada muda — comportamento idêntico ao anterior.

## Comportamento em caso de falha

- **Produção** (`deployed_runtime()` true): se o clamd não responder, o upload
  é **rejeitado** (503) — falha fechado, para nunca aceitar um arquivo sem
  escanear.
- **Dev local**: se o clamd não responder, o upload é aceito mesmo assim (só
  loga um aviso) — para não travar quem está desenvolvendo sem clamd
  instalado na máquina.

## Escopo atual

Só `routers/atividades.py` passa pelo `utils/uploads.py` hoje (o próprio
módulo já documentava isso antes desta mudança). `mural.py`/`tarefas.py` têm
sua própria validação separada e não passam pelo scan ainda — se quiser
cobrir esses fluxos também, é o mesmo padrão: chamar
`utils.uploads.escanear_antivirus(content)` depois de ler os bytes.
