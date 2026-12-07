# openclaw-n8n-stack

Example Docker Compose setup that runs OpenClaw, n8n and PostgreSQL together, with six example n8n workflows that OpenClaw can call. Review the configuration and security settings before you use it.

## Who it is for

People who run OpenClaw as a chat assistant gateway and want fixed, testable n8n workflows for API steps (CRM lookup, SMS, Airtable writes, calendar checks, audit records) instead of having the assistant build those requests itself.

## What is in the box

| Path | What it is |
|---|---|
| `docker-compose.yml` | PostgreSQL 16, n8n and the OpenClaw gateway on one private network. n8n and OpenClaw listen on 127.0.0.1 only. PostgreSQL has no published port |
| `.env.example` | Every variable the compose file reads, with placeholder values |
| `config/openclaw.json` | Gateway settings: an orchestrator and two specialists (`ops-agent`, `research-agent`), their tool allow and deny lists, and the n8n MCP server address. The models are called through OpenRouter |
| `workspace/*.md` | Instructions the gateway loads (identity, routing rules, tool list) |
| `workflows/` | Six example n8n workflows, all inactive |
| `scripts/init-workflows.sh` | Imports the workflows through the n8n API |
| `scripts/validate_stack.py` | Offline checks for the compose file, `.env.example` and the workflow files |
| `Makefile` | Short commands for `docker compose` |

## What is implemented and what is not

Implemented and checked by tests:

- Every variable the compose file uses is listed in `.env.example`. No host port is used twice.
- Every workflow file is valid JSON with a name and nodes, and every workflow file the docs mention exists.
- `sms-send-openphone.json` only reaches the send node when its check node passes. The check blocks when opt-in is not confirmed (`opted_out` must be `false`), on Sundays, outside 8:00 to 19:00 New York time, and when `to`, `from` or `message` is missing or the number is too short.
- The service health check calls OpenClaw and n8n at their compose service names and ports.

Not implemented or not verified, check before use:

- **Not run end to end.** The stack was validated with `docker compose config` and the offline tests only. The containers were not started here, and no workflow was run inside n8n.
- **Image tags.** n8n and OpenClaw use the `latest` tag, so a new release can change behavior. Pin versions you have tested.
- **Workflow import.** `init-workflows.sh` posts each file to the n8n API as is. Newer n8n versions may reject fields such as `active`. It is also not idempotent: running it twice creates duplicates.
- **Consent.** The SMS workflow trusts the caller's `opted_out` flag. There is no consent or history lookup.
- **Health check for PostgreSQL.** The workflow sends an HTTP request to PostgreSQL, which does not speak HTTP, so that check always reports a failure. Replace it with a real database check.
- **Airtable staging write.** The caller chooses the base and table. Restrict this before exposing the webhook.
- **MCP exposure.** Whether OpenClaw sees these workflows as tools depends on your n8n MCP settings and version.

## Prerequisites

- Docker with Compose v2, about 2 GB free memory
- An OpenRouter API key for the models in `config/openclaw.json`
- For the offline checks: Python 3.10 or newer with pytest, and Node.js 18 or newer
- For the workflows: accounts for the services each one calls (CRM, OpenPhone, Airtable, Google Calendar, Slack)

## Quick start

Run the offline checks. These steps were run and need no accounts:

```bash
git clone https://github.com/lorenzespinosa/openclaw-n8n-stack.git
cd openclaw-n8n-stack
python3 -m pip install pytest pyyaml
python3 scripts/validate_stack.py --repo .
python3 -m pytest test/
docker compose --env-file .env.example config -q
```

Expected: `STACK OK (with warnings)` (the two `latest` image tags), `61 passed`, and no output from `docker compose config`.

Start the stack (not run here):

```bash
cp .env.example .env
# Set every CHANGE_ME value (openssl rand -hex 32) and your OpenRouter key
docker compose up -d
docker compose ps                       # wait for healthy
curl http://localhost:5678/healthz      # n8n
curl http://localhost:18789/healthz     # OpenClaw
```

Open http://localhost:5678 and create the n8n owner account. Then, to import the workflows, create an API key in n8n (Settings, n8n API), put it in `.env` as `N8N_API_KEY`, and run `./scripts/init-workflows.sh`. Set credentials and test each workflow before you activate it.

`make help` lists the short commands (`make up`, `make ps`, `make health`, `make logs`, `make down`, `make reset`). `make reset` deletes all data.

## Environment variables

| Variable | Required | Default | Used for |
|---|---|---|---|
| `POSTGRES_PASSWORD` | Yes | | PostgreSQL password |
| `N8N_ENCRYPTION_KEY` | Yes | | Encrypts n8n credentials at rest. Keep a copy; losing it makes saved credentials unreadable |
| `OPENCLAW_GATEWAY_TOKEN` | Yes | | Token for the OpenClaw gateway |
| `OPENROUTER_API_KEY` | Yes | | Model calls from OpenClaw |
| `POSTGRES_USER` / `POSTGRES_DB` | No | `n8n` | Database user and name |
| `N8N_HOST` / `N8N_PORT` / `N8N_PROTOCOL` | No | `localhost` / `5678` / `http` | n8n address |
| `WEBHOOK_URL` | No | `http://localhost:5678/` | Base URL n8n shows for webhooks |
| `N8N_MCP_SERVER_ENABLED` | No | `true` | n8n MCP server for OpenClaw |
| `N8N_API_KEY` | No | | Only for `init-workflows.sh` |
| `OPENCLAW_PORT` | No | `18789` | OpenClaw port on 127.0.0.1 |
| `SLACK_BOT_TOKEN` / `SLACK_APP_TOKEN` | No | | Optional Slack connection |
| `TZ` | No | `America/New_York` | Time zone |

## Bundled workflows

| Workflow | File | Trigger |
|---|---|---|
| CRM contact lookup | `crm-contact-lookup.json` | `POST /webhook/mcp/crm-lookup` |
| SMS send (OpenPhone) | `sms-send-openphone.json` | `POST /webhook/mcp/sms-send` |
| Airtable staging write | `airtable-staging-write.json` | `POST /webhook/mcp/staging-write` |
| Calendar availability | `calendar-availability-check.json` | `POST /webhook/mcp/calendar-check` |
| Audit log writer | `audit-log-writer.json` | `POST /webhook/mcp/audit-log` |
| Service health check | `service-health-check.json` | Schedule |

Paths assume n8n's default `/webhook` prefix. Confirm the production URL n8n shows after setup.

## Safe use

- Keep both ports on 127.0.0.1. For outside access, put a reverse proxy with TLS and authentication in front.
- `.env` holds secrets and is ignored by git. Never commit it.
- `config/openclaw.json` denies shell access, and `ops-agent` may only run `curl` with approval (`"ask": "always"`). Review these lists before changing them.
- Get explicit opt-in before any SMS and keep a person in the loop for outbound messages.
- Send errors to a place someone reads: each webhook workflow returns an error response, but nothing retries or alerts on failure except the health check.

## Running tests

```bash
python3 -m pytest test/
python3 scripts/validate_stack.py --repo . --strict   # also fails on warnings
```

- `test/test_validate_stack.py`: the validator against small sample stacks and this repository.
- `test/test_workflows.py`: the SMS path and check logic (run with Node.js, skipped if `node` is missing) and the health check URLs.

CI runs the validator, the tests and `docker compose config` on every push to `main` and on pull requests.

## Troubleshooting

- Services do not start: `docker compose logs postgres`, `docker compose logs n8n`, `docker compose logs openclaw-gateway`. Most often `.env` is missing or a required value is empty.
- n8n is unhealthy: it waits for PostgreSQL. Check the PostgreSQL logs for login errors.
- OpenClaw cannot reach n8n: `docker compose exec openclaw-gateway wget -qO- http://n8n:5678/healthz`.
- Permission denied on `workspace/`: OpenClaw runs as UID 1000. `sudo chown -R 1000:1000 workspace/`.

## Related projects

- [OpenClaw](https://github.com/openclaw/openclaw)
- [n8n](https://github.com/n8n-io/n8n) and its [MCP Server Trigger node](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-langchain.mcptrigger/)

## License

MIT, see [LICENSE](LICENSE).

## Need this built and supported?

I set up and support automations like this for teams. See [lorenzespinosa.com](https://lorenzespinosa.com/).
