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

   It should say `Backed up to /data/backups/inventory-2026-12-20.tar.gz` and then how many backups were
   copied.
4. Run it every day with cron: `crontab -e` (or `sudo crontab -e`), then add this line, with your
   paths:

   ```
   15 3 * * * /home/me/inventory/scripts/backup.sh /mnt/backups/inventory >> /home/me/inventory-backup.log 2>&1
   ```

   That's every day at 3:15. Check `inventory-backup.log` the next day.

Disk use: each archive holds every photo, so 14 archives take about 14 times the size of your photos
(in the volume and in the backup folder). Pass a smaller KEEP if space gets tight.

A backup that only lives on the same disk dies with the disk: copy the folder somewhere else
from time to time (a USB drive, another computer, a cloud drive).

### Restore a backup

The steps never delete your current data before the backup is known to be good: the backup is
unpacked on the side first, your current files are moved aside (not deleted), and you delete them
only once the app looks right. Run the commands on the server (`sudo` if your user can't run
`docker`). First set three names once, in the same terminal, so the commands below can be pasted
as they are:

```sh
TAG=latest                       # the same as the TAG variable of your stack in Portainer
BACKUPS=/mnt/backups/inventory   # the folder the backups were copied to
IMAGE=ghcr.io/graloop/inventory:$TAG
```

1. In Portainer: **Stacks**, `inventory`, **Stop this stack**. (The app must not be writing while
   the files are replaced.)
2. List the backups and copy the exact name of the one you want:

   ```sh
   ls -l "$BACKUPS"
   ```

   Then `FILE=inventory-2026-12-19.tar.gz` (your name, from that list).
3. Unpack it into `/data/restore.tmp`, a side folder in the volume. This runs the Inventory image
   just to unpack, as the app's own user, so the app can still write to the files afterwards:

   ```sh
   docker run --rm --entrypoint sh -v inventory_data:/data -v "$BACKUPS":/backup:ro "$IMAGE" \
     -c "rm -rf /data/restore.tmp && mkdir /data/restore.tmp && tar -xzf /backup/$FILE -C /data/restore.tmp && mkdir -p /data/restore.tmp/photos"
   ```

4. Check it before going on. This should list `inventory.db` and the `photos` folder (empty only
   if you had no photos that day), then print `('ok',)`:

   ```sh
   docker run --rm --entrypoint sh -v inventory_data:/data "$IMAGE" -c "ls -l /data/restore.tmp /data/restore.tmp/photos | head -20"
   docker run --rm --entrypoint python -v inventory_data:/data "$IMAGE" \
     -c "import sqlite3; print(sqlite3.connect('/data/restore.tmp/inventory.db').execute('PRAGMA integrity_check').fetchone())"
   ```

   Anything else (an error, no `inventory.db`): stop here. Your data hasn't been touched; try
   another backup from step 2.
5. Move the current database and photos aside into `/data/before-restore`, not deleted:

   ```sh
   docker run --rm --entrypoint sh -v inventory_data:/data "$IMAGE" \
     -c "test ! -e /data/before-restore && mkdir /data/before-restore && mkdir -p /data/photos && mv /data/inventory.db* /data/photos /data/before-restore/"
   ```

   If it says nothing and returns to the prompt, it worked. If `/data/before-restore` already
   exists, an earlier restore left it: it refuses rather than mix them. Look at it, and delete or
   move it yourself first.
6. Move the restored files in:

   ```sh
   docker run --rm --entrypoint sh -v inventory_data:/data "$IMAGE" \
     -c "mv /data/restore.tmp/inventory.db /data/restore.tmp/photos /data/ && rmdir /data/restore.tmp"
   ```

7. In Portainer: **Start this stack**. Open the page: the boards and photos are as they were that
   day. Look at a few boards and open a photo.
8. Only when it all looks right, delete the files that were moved aside:

   ```sh
   docker run --rm --entrypoint sh -v inventory_data:/data "$IMAGE" -c "rm -rf /data/before-restore"
   ```

   If it doesn't look right, stop the stack, and move `inventory.db*` and `photos` back from
   `/data/before-restore` the same way (they are your untouched originals).

## Never put the page on the internet

The page and `/api/*` have no login and hold your photos. So:

- **The router**: no port forwarding of 8040 to the server, no "DMZ" host, UPnP off if you can.
- **No tunnel or public host name** for the page, and no "share this port" feature of any
  service: they would publish the app to anyone with the address.
- **Check from outside**: on the phone, with Wi-Fi off and the WireGuard tunnel off (mobile data only), `http://<your public
  IP>:8040` and the home address must **not** open.
- Docker's published ports can go around `ufw`; the router not forwarding anything is what
  actually keeps the internet out.

## Away from home: the WireGuard tunnel

You already have a WireGuard tunnel that reaches the home network, and it's the only way to open
the page away from home. Nothing about the page is opened on the router.

1. On the phone, turn the WireGuard tunnel **on**.
2. Open the same home address as at home: `http://<server's home IP>:8040`
   (for example `http://192.168.1.50:8040`). The home-screen icon works too.
3. Turn the tunnel off when you're done, if you like.

**If the page doesn't open with the tunnel on**: the tunnel's `AllowedIPs` (in the phone's
WireGuard config) must include the home network, e.g. `192.168.1.0/24` (your own network: the
first three numbers of the server's IP followed by `.0/24`). Without it the phone doesn't send
that address through the tunnel.

**Which ports are open**: WireGuard's own UDP port is the only port forwarded on the router for
this. Never forward 8040: the page has no login, so that would hand your inventory and photos to
anyone. The only other thing on the internet is the connector's host name, and the app refuses
everything but `/mcp` and its login on it.

### Optional: the firewall on the server

If the server uses `ufw`, allow 8040 only from the home network and the WireGuard tunnel's
addresses (use your own: the home network as above, and the tunnel's range, the address of `wg0`
on the server, e.g. `10.8.0.0/24`):

```sh
sudo ufw allow from 192.168.1.0/24 to any port 8040 proto tcp
sudo ufw allow from 10.8.0.0/24 to any port 8040 proto tcp
```

If the server itself runs WireGuard, `sudo ufw allow in on wg0 to any port 8040 proto tcp` does the
same by interface. Docker's published ports can go around `ufw`; the router not forwarding
anything is what actually keeps the internet out. Check from outside: on the phone, with Wi-Fi
**and** the tunnel off (mobile data only), the address must **not** open.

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
