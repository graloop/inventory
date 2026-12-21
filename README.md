# Inventory

My salvaged boards and their parts, my supplies (screws, inserts, wire...) and the bags they're
in, on the home server, so I can tell what I already have before buying. Photograph a board (on the
**Transition** tab nothing else is needed); the Claude extension in Chrome names it, files it under
its device and reads the parts; a read-only claude.ai connector answers "do I have...?". Details and rules are in [CLAUDE.md](CLAUDE.md).

## On the laptop

Needs Python 3.11+ and Node (for prettier).

`npm install`, then `npm start` and open http://127.0.0.1:8000. `npm test` and `npm run lint` run
the checks.

The page has no login: keep it on your home network and **never forward port 8040 on your
router**.

## On the home server

Every push to `main` publishes the image `ghcr.io/graloop/inventory`; Portainer runs it with
[docker-compose.yml](docker-compose.yml) at `http://<server-ip>:8040`, on the home network only.
Never forward the port or point a public tunnel at the page: it has no login. The one exception
is Claude's connector: a separate public hostname that only reaches `/mcp` and its OAuth login,
behind a password. The app refuses everything else on that hostname by itself.

- [docs/server.md](docs/server.md): the Portainer stack, the address on the home Wi-Fi, the phone's
  home screen and camera, updating, and Claude's connector (step 6).
- [docs/safety.md](docs/safety.md): what stays private and what Claude's connector makes public,
  the daily backup and how to restore it, and reaching the page away from home through your
  WireGuard tunnel.

## Settings

Set in `.env` on the laptop, or as the stack's environment variables in Portainer.

| Variable | Default | Meaning |
|---|---|---|
| `DATA_DIR` | `./data` (`/data` in the container) | Where `inventory.db` and `photos/` live |
| `TZ` | `America/Toronto` | The timezone |
| `APP_URL` | `""` | The page's home address, for the links Claude's connector gives. Empty: no links |
| `ENABLE_API_DOCS` | `false` | Swagger at `/docs` |
| `MCP_ENABLED` | `false` | Mounts `/mcp` and the OAuth routes only when true |
| `MCP_HOST` | `""` | The connector's public hostname, e.g. `inventory-mcp.graloop.com`. Required when enabled |
| `MCP_PASSWORD_HASH` | `""` | scrypt hash of the connector password, from `python -m app.mcp.hashpw`. Never the password |
| `MCP_TOKEN_DAYS` | `30` | How long Claude stays connected (refresh token). Access tokens last 1 h |

## License

MIT, see [LICENSE](LICENSE).
