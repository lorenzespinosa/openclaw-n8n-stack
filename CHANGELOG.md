# Changelog

## [Unreleased]

### Added
- `scripts/validate_stack.py`, an offline validator for the compose file, `.env.example` and the workflow files, with tests.
- Tests for the SMS workflow gate and check logic and for the health check URLs.
- CI that runs the validator, the tests and `docker compose config`.

### Fixed
- The service health check now calls `openclaw-gateway:18789`, the real compose service and port.
- `init-workflows.sh` works with the BSD `head` on macOS and prints the HTTP status once.

### Removed
- n8n basic auth variables. n8n 1.0 and later ignore them and use an owner account instead.
- An unused second model provider key. `config/openclaw.json` only uses OpenRouter.

## [1.0.0] - 2025-08-01

### Added
- Docker Compose stack: OpenClaw + n8n + PostgreSQL
- Pre-configured multi-agent setup (orchestrator, ops-agent, research-agent)
- MCP integration between OpenClaw and n8n
- Identity stack templates (SOUL.md, AGENTS.md, USER.md, TOOLS.md)
- Workflow-routing examples; earlier cost-savings figures were illustrative, not measured
- Health checks on all 3 services
- Security hardening (no hardcoded tokens, .env-based config)
- One-command deploy: `docker compose up -d`
