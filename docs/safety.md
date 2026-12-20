# Keeping Inventory safe

Two things: a daily backup of `/data`, and reaching the page away from home without putting it on
the internet. (Claude's connector is the one exception: a separate public host name that reaches
only `/mcp` and its OAuth login, behind a password, and nothing else.)

## Backups

Everything is in the `inventory_data` Docker volume: the database `/data/inventory.db` and your
photos `/data/photos/`. [scripts/backup.sh](../scripts/backup.sh) makes a copy of both:

- The database is copied with SQLite's own backup API, so it's safe while the app is running.
- The database copy and the photos go into one archive, `inventory-YYYY-MM-DD.tar.gz`, in
  `/data/backups` inside the volume, and also in a folder you choose outside Docker. Only the newest
  14 are kept in each (change it with a second argument). Running it twice in a day replaces that
  day's archive.
- The server only needs Docker: the script runs `python -m app.backup` inside the `inventory`
  container (`backend/app/backup.py`).

### Set it up (once, on the server)

1. Get the script onto the server, e.g. `git clone https://github.com/graloop/inventory.git ~/inventory`
   (later, `git -C ~/inventory pull` updates it).
2. Pick a backup folder, ideally on another disk or a NAS share: e.g. `/mnt/backups/inventory`.
3. Try it by hand (`sudo` if your user can't run `docker`):

   ```sh
   ~/inventory/scripts/backup.sh /mnt/backups/inventory
   ```

   It should print `/data/backups/inventory-2026-12-20.tar.gz` and then say how many backups were
   copied.
4. Run it every day with cron: `crontab -e` (or `sudo crontab -e`), then add this line, with your
   paths:

   ```
   15 3 * * * /home/me/inventory/scripts/backup.sh /mnt/backups/inventory >> /home/me/inventory-backup.log 2>&1
   ```

   That's every day at 3:15. Check `inventory-backup.log` the next day.

A backup that only lives on the same disk dies with the disk: copy the folder somewhere else
from time to time (a USB drive, another computer, a cloud drive).

### Restore a backup

1. In Portainer: **Stacks**, `inventory`, **Stop this stack**. (The app must not be writing while
   the files are replaced.)
2. On the server, put the backup back into the volume. This runs the Inventory image just to
   unpack the archive, as the app's own user, so the app can still write to the files afterwards. It
   first removes the current database and photos, then unpacks the backup's:

   ```sh
   docker run --rm --entrypoint sh \
     -v inventory_data:/data -v /mnt/backups/inventory:/backup:ro \
     ghcr.io/graloop/inventory:latest \
     -c 'rm -rf /data/photos /data/inventory.db* && tar -xzf /backup/inventory-2026-12-19.tar.gz -C /data'
   ```

   (Change the folder and the date to the backup you want. The folder before `:/backup` is where
   the archives are on the server.)
3. In Portainer: **Start this stack**. Open the page: the boards and photos are as they were that
   day.

## Never put the page on the internet

The page and `/api/*` have no login and hold your photos. So:

- **The router**: no port forwarding of 8040 to the server, no "DMZ" host, UPnP off if you can.
- **No tunnel or public host name** for the page. Never `tailscale funnel` either (it publishes
  the app to anyone with the address).
- **Check from outside**: on the phone, with Wi-Fi off (mobile data only), `http://<your public
  IP>:8040` and the home address must **not** open.
- Docker's published ports can go around `ufw`; the router not forwarding anything is what
  actually keeps the internet out.

## Away from home: Tailscale only

[Tailscale](https://tailscale.com) makes a private network between your own devices (your
"tailnet"). The phone reaches the server through it from anywhere, and nobody else can.
Nothing is opened on the router.

1. Make a free Tailscale account.
2. On the server, install Tailscale and connect it (Linux):

   ```sh
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   ```

   Open the link it prints and sign in.
3. On the phone, install **Tailscale** from the App Store (or Play Store) and sign in with the
   same account.
4. Find the server's Tailscale address: `tailscale ip -4` on the server (a `100.x.y.z` number), or
   its name in the Tailscale app. With **MagicDNS** on (the default), the name works too.
5. On the phone, with Tailscale on, open `http://100.x.y.z:8040` or `http://<server-name>:8040`
   and add that address to the home screen as in [server.md](server.md#4-the-phone-home-screen-and-camera).
   It also works at home.

### Never `tailscale funnel`

`tailscale funnel` puts the app **on the public internet** for anyone with the address. The page
has no login, so that would hand your inventory and photos to anyone. Never use it, just like port
forwarding or a Cloudflare tunnel pointed at the page. The only thing on the internet is the
connector's own host name, and the app refuses everything but `/mcp` and its login on it.

### Optional: the firewall on the server

If the server uses `ufw`, allow 8040 only from the home network and Tailscale (use your own
network: the first three numbers of the server's IP followed by `.0/24`):

```sh
sudo ufw allow from 192.168.1.0/24 to any port 8040 proto tcp
sudo ufw allow in on tailscale0 to any port 8040 proto tcp
```

Docker's published ports can go around `ufw`; the router not forwarding anything is what actually
keeps the internet out. Check from outside: on the phone, with Wi-Fi **and** Tailscale off (mobile
data only), the address must **not** open.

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
