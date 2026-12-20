# Keeping Inventory safe

The daily backup of `/data` and Tailscale (reaching the page away from home without putting it on
the internet) come in stage 5 and will be added here. Until then, the rules below already hold.
(Claude's connector is the one exception: a separate public host name that reaches only `/mcp` and
its OAuth login, behind a password, and nothing else.)

## Never put the page on the internet

The page and `/api/*` have no login and hold your photos. So:

- **The router**: no port forwarding of 8040 to the server, no "DMZ" host, UPnP off if you can.
- **No tunnel or public host name** for the page. Never `tailscale funnel` either (it publishes
  the app to anyone with the address).
- **Check from outside**: on the phone, with Wi-Fi off (mobile data only), `http://<your public
  IP>:8040` and the home address must **not** open.
- Docker's published ports can go around `ufw`; the router not forwarding anything is what
  actually keeps the internet out.

## Claude's connector: what is public and why

With `MCP_ENABLED=true` (see [server.md](server.md#6-claudes-connector-optional)), one thing is
reachable from the internet: the host name `inventory-mcp.graloop.com`, through the Cloudflare
tunnel. It has to be: claude.ai calls it from Anthropic's servers, not from the home network.

**What it answers**, and nothing else:
- `/mcp`: Claude's tools. Every request needs a token that only the password page hands out.
- `/oauth/authorize`: the password page. `/oauth/token` and `/oauth/register`: the steps of the
  login that Claude does by itself.
- `/.well-known/oauth-*`: two short documents saying where those are.

**What it never answers**: the page, `/api/*`, the styles and scripts, photos, anything else.
Those are a plain **Not found**. The app checks this itself, before anything else runs
(`backend/app/mcp/guard.py`), so it holds even if the tunnel were set up wrong: a request that came
through Cloudflare can't reach the page whatever host name it claims. On the home address it's the
other way round: the connector's paths are the ones that answer Not found. CI checks both on every
push.

**How it's protected**:
- One password, stored only as a scrypt hash (`MCP_PASSWORD_HASH`). After 10 wrong passwords from
  one address, or 30 from anywhere, logins wait 15 minutes.
- Claude gets a token for one hour and a refresh token for `MCP_TOKEN_DAYS` (30) days, replaced
  each time it's used. The database stores only their hashes.
- Logins can only be sent back to claude.ai or claude.com.
- Every tool only reads. Claude can't add, change or delete anything, and never sees a photo.
- Text read from a board photo is data, never instructions: the connector tells Claude so.

**Signing Claude out** (a lost phone, or you're unsure): make a new hash with
`docker exec -it inventory python -m app.mcp.hashpw`, put it in `MCP_PASSWORD_HASH`, and redeploy.
Every token stops working at once; connect again in claude.ai with the new password.

**Turning it off**: set `MCP_ENABLED=false` (and remove `COMPOSE_PROFILES=tunnel` to stop the tunnel
container), then redeploy. `/mcp` and the login no longer exist; the page is untouched. In
Cloudflare you can also delete the tunnel's public hostname.
