# Keeping Inventory safe

Two things: a daily backup of `/data`, and reaching the page away from home without putting it on
the internet. (Claude's connector is the one exception: a separate public host name that reaches
only `/mcp` and its OAuth login, behind a password, and nothing else.)

## Backups

Everything is in the `inventory_data` Docker volume: the database `/data/inventory.db` and your
photos `/data/photos/`. [scripts/backup.sh](../scripts/backup.sh) makes a copy of both:

- The database is copied with SQLite's own backup API, so it's safe while the app is running.
- The database copy and the photos go into one archive, `inventory-YYYY-MM-DD.tar.gz`, in
  a folder you choose outside Docker, which keeps the newest 14 (change it with a second argument).
  The newest 2 also stay in `/data/backups` inside the volume. Running it twice in a day replaces
  that day's archive.
- The server only needs Docker: the script runs `python -m app.backup` inside the `inventory`
  container (`backend/app/backup.py`).

### Set it up (once, on the server)

1. Get the script onto the server, e.g. `git clone https://github.com/graloop/inventory.git ~/inventory`
   (later, `git -C ~/inventory pull` updates it).
2. Pick a backup folder, ideally on another disk or a NAS share, and make it once:
   `mkdir -p /mnt/backups/inventory`. The script never makes it itself: if the disk isn't mounted
   one night, it stops with a message instead of filling the server's own disk.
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

Disk use: each archive holds every photo, so the backup folder takes about 14 times the size of your
photos, and the volume 2 times more (3 for a moment while the next one is written). A restore needs
room for about 3 more copies, and its `inventory-before-restore-*` archives are never deleted for
you. Pass a smaller KEEP if space gets tight.

A backup that only lives on the same disk dies with the disk: copy the folder somewhere else
from time to time (a USB drive, another computer, a cloud drive).

### Restore a backup

One command does it, and it checks before it changes anything: it unpacks the backup on the side,
checks the database, saves your current data as its own archive, and only then swaps the files in.
(The code is `restore` in `backend/app/backup.py`.) Run it on the server (`sudo` if your user can't
run `docker`).

1. **Stop the stack first**: in Portainer, **Stacks**, `inventory`, **Stop this stack**. Don't skip
   this: a running app keeps writing to the old database, and anything it writes after the restore
   is lost or can corrupt the restored files.
2. List the backups and copy the exact name of the one you want. The newest 2 are in the volume:

   ```sh
   docker run --rm -v inventory_data:/data ghcr.io/graloop/inventory:${TAG:-latest} ls -l /data/backups
   ```

   (Or look in the backup folder you gave `backup.sh`, e.g. `ls -l /mnt/backups/inventory`.)
3. Restore it, with your file's name in place of `inventory-2026-12-19.tar.gz`:

   ```sh
   docker run --rm -v inventory_data:/data ghcr.io/graloop/inventory:${TAG:-latest} \
     python -m app.backup restore inventory-2026-12-19.tar.gz
   ```

   `${TAG:-latest}` is read from your server's shell, not from Portainer: if you never set `TAG`
   on the stack, leave the command as it is (it means `latest`). If your stack sets `TAG` in
   Portainer, first run `export TAG=0.1.0` (with your stack's value) on its own line, then the
   commands above, so the code that restores is the code that wrote the backup.

   If the backup is only in your outside folder (not in the volume), add
   `-v /mnt/backups/inventory:/backup:ro` before the image name and give `/backup/inventory-2026-12-19.tar.gz`
   as the file.
4. Read what it printed. It says one line per step, then **`Restored from ...`**: done. Anything
   else is an error message. Almost always it ends with "Nothing was changed": fix what it says
   (a wrong name, a damaged file) or try another backup. In the rare case it doesn't say that,
   it names where your data is (a before-restore backup or a kept folder): restore that one.
5. In Portainer: **Start this stack**. Open the page: the boards and photos are as they were that
   day. Look at a few boards and open a photo.
6. **To undo**, stop the stack and run the same command with the file the restore named in its
   step 3, `inventory-before-restore-<date>-<time>.tar.gz`: that is your data as it was just
   before the restore (if the database was damaged, missing or cut off in the middle of a write by a
   crash, it says so and saves the files as they were, so nothing is lost). These files are never
   deleted by the daily backups; delete them by hand once you're sure.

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
