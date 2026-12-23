# Inventory on the home server

How Inventory gets from GitHub to the home server, and onto the phone. It runs as a Portainer
stack and is only reachable on the home network.

> **Home network only.** The page has no login: anyone who can open it can change your
> inventory and see your photos. So **never forward port 8040 on the router**, and never point a
> tunnel or a public host name at the page. (To reach it away from home, turn on your WireGuard tunnel; see
> [safety.md](safety.md#away-from-home-the-wireguard-tunnel).)
>
> **The one exception** is Claude's connector: a separate public host name, `MCP_HOST`
> (`inventory-mcp.graloop.com`), through a Cloudflare tunnel. On it the app only answers `/mcp` and
> its OAuth login (behind a password) and a 404 to everything else, the page and `/api/*`
> included. It's off unless `MCP_ENABLED=true`. The connector only reads: it never changes
> anything and never shows photos.

## How it fits together

1. You push to `main` on GitHub.
2. GitHub Actions (`.github/workflows/ci.yml`) runs the tests, builds the Docker image, tries it
   (also on every other branch, but only `main` publishes), and publishes it as
   `ghcr.io/graloop/inventory` with three tags: `latest`, the version number (e.g. `0.1.0`) and
   `sha-<short commit>`.
3. Portainer pulls that image and runs it with `docker-compose.yml`. Your boards and photos live in
   the `inventory_data` Docker volume (`/data/inventory.db` and `/data/photos/` inside the
   container), never in the image or on GitHub, so updating the app never touches them.

## 1. Publish the image (once)

1. Push to `main`. On GitHub, open the repository, then **Actions**, and wait for the **CI** run to
   go green (a few minutes).
2. The image is now under your profile, **Packages**, `inventory`.
3. **Make the package public.** A new ghcr.io package is private, and Portainer can't pull a
   private one without a password. The code and the image are public anyway (MIT, and your
   boards and photos are never in them), so the simplest is: open the `inventory` package,
   **Package settings**, **Danger Zone**, **Change visibility**, **Public**. Once is enough.

   If you'd rather keep it private: on GitHub make a token (Settings, Developer settings,
   Personal access tokens, Tokens (classic)) with only `read:packages`, then in Portainer go to
   **Registries**, **Add registry**, **GitHub** (or Custom, URL `ghcr.io`), username `graloop`,
   the token as the password.

## 2. Create the stack in Portainer

1. Open Portainer, your environment, **Stacks**, **Add stack**.
2. Name: `inventory`.
3. Pick one:
   - **Web editor**: paste the whole of [docker-compose.yml](../docker-compose.yml).
   - **Repository**: URL `https://github.com/graloop/inventory`, reference `refs/heads/main`,
     compose path `docker-compose.yml`. Portainer then reads the file from GitHub.
4. **Environment variables** (all optional for now):
   - `TZ` = `America/Toronto` (the default).
   - `APP_URL` = `http://<server-ip>:8040`, the page's home address (step 3 below). Claude's
     connector uses it to give you a link to each board. Empty: no links. If you open the page by
     a name with a dot in it (like `inventory.graloop.com` through your home reverse proxy), put
     that name here (`https://inventory.graloop.com`): the app only answers home names (IP numbers,
     one-word names like `homeserver`, names ending in `.local` or `.lan`) and this one, so a web
     page from elsewhere can't reach it by pointing its own name at your server.
   - `TAG` = `latest` (the default). Put a version number (`0.1.0`) or `sha-abc1234` to run an
     older version.
5. **Deploy the stack**. In **Containers**, `inventory` should show **running**, then **healthy**
   after about 30 seconds (the image checks `/api/health` by itself).

## 3. Open it on the home Wi-Fi

The address is `http://<server-ip>:8040`, for example `http://192.168.1.50:8040`.

Finding the server's IP:
- It's the address you already type to open Portainer, without its port (`:9443` or `:9000`).
- Or on the server itself: `hostname -I` (Linux) and take the first number, usually
  `192.168.x.x` or `10.x.x.x`.
- Or in your router's page, under the connected devices.

Tip: in the router, give the server a fixed address (a "DHCP reservation") so it never changes
and the phone's bookmark keeps working.

Open the address on your laptop and phone, on the home Wi-Fi. The version is shown in Settings.
It's `http://`, not `https://`: that's normal on the home network.

## 4. The phone: home screen and camera

1. Open `http://<server-ip>:8040` in **Safari** (not Chrome: only Safari can do this on iPhone).
2. Tap **Share** (the square with an arrow), **Add to Home Screen**, **Add**.
3. The pink loop icon opens Inventory full screen.

Android: Chrome, the three dots, **Add to Home screen**.

**Check the camera from the home-screen icon** (not from Safari: it's a different place and can
behave differently). Use a fake board or any object, nothing private:

1. Open Inventory from the home screen icon. On **Add board**, pick or make a device, type a
   board name.
2. Press **Take photo**. The phone asks for the camera (allow it once). Take a photo and accept it.
3. Press save. The board shows in the **Boards** list with its photo, marked unread.
4. Do it again with **Upload** and pick a photo from the photo library. A photo from the iPhone
   library (HEIC) must show too.
5. Open **Transition**, press **Take photo**, take one, and press **Save photos**: a board "#N"
   shows in the list below with its photo.
6. Open the test boards and delete them (two clicks) so none stays in your inventory.

If **Take photo** does nothing or the photo doesn't save, write down which of the two (camera,
upload) and what the screen said, and fix that before going on.

## 5. Updating

1. Change the code, then raise `VERSION` in `backend/app/version.py` (e.g. `"0.1.0"` to `"0.2.0"`).
2. Commit and push to `main`. Wait for the **CI** run to go green.
3. In Portainer: **Stacks**, `inventory`, **Update the stack** (or **Pull and redeploy** for a
   repository stack) with **Re-pull image** turned on, **Update**.
4. Reload the page: Settings shows the new version. Your boards and photos are still there
   (they're in the `inventory_data` volume). A new database column is added by itself at startup.

Something wrong with the new version? Set `TAG` to the previous version number in the stack's
environment variables and update the stack again.

## 6. Claude's connector (optional)

This lets Claude (claude.ai on the web, the desktop app and the phone) answer "do I have...?"
from any project chat, through its own public host name, `inventory-mcp.graloop.com`, behind a
password. The page itself stays home-network only. What that means for safety is in
[safety.md](safety.md#claudes-connector-what-is-public-and-why).

1. **Make the password's hash.** On the server, once the new image is running:

   ```sh
   docker exec -it inventory python -m app.mcp.hashpw
   ```

   Type a long password twice (at least 12 characters; nothing shows while typing). It prints
   one line starting with `scrypt:`: that's the hash, not the password. Keep the password in your
   password manager; you type it once in claude.ai.
2. **Make the tunnel.** Cloudflare Zero Trust, **Networks**, **Tunnels**, **Create a tunnel**,
   **Cloudflared**, name it `inventory`. Copy the token it shows (the long text after
   `--token`). Don't install anything: the stack runs cloudflared.
3. **Give it ONE public hostname.** In the tunnel, **Public Hostname**, **Add**:
   subdomain `inventory-mcp`, domain `graloop.com`, path `^/(mcp|oauth|\.well-known)`, service
   **HTTP** `inventory:8000`. Never add a hostname for the page itself.
4. **Optional WAF rule** (Security, WAF, Custom rules): allow `/mcp` and `/oauth/token` only
   from Anthropic's published IP ranges. Don't restrict `/oauth/authorize`: that's the password
   page, and it opens on your own phone or laptop.
5. **Stack variables in Portainer** (Stacks, `inventory`, Editor, Environment variables):
   - `MCP_ENABLED` = `true`
   - `MCP_HOST` = `inventory-mcp.graloop.com`
   - `MCP_PASSWORD_HASH` = the whole `scrypt:...` line from step 1
   - `CLOUDFLARE_TUNNEL_TOKEN` = the token from step 2
   - `COMPOSE_PROFILES` = `tunnel` (starts the cloudflared container)

   A hash made by an older version starts with `scrypt$`. It still works if it arrives whole, but
   compose reads each `$` as a variable and drops part of the hash, even from Portainer's
   **Environment variables** box. If the log says `MCP_PASSWORD_HASH is damaged or cut short`, make a
   new one with step 1 (no quotes needed). A new hash signs Claude out: connect again (step 7).

   Then **Update the stack** with **Re-pull image and redeploy** on. In `docker logs inventory` you
   should see `Claude's connector is on at https://inventory-mcp.graloop.com/mcp`. A setting that's
   wrong is said there too, and only keeps the connector off.
6. **Check what's public.** From the phone on mobile data (Wi-Fi off):
   `https://inventory-mcp.graloop.com/` must say **Not found**, and so must `/api/boards`.
   `https://inventory-mcp.graloop.com/.well-known/oauth-authorization-server` shows a few lines of
   text: that's the only kind of thing it answers.
7. **Connect claude.ai.** Settings, **Connectors**, **Add custom connector**, URL
   `https://inventory-mcp.graloop.com/mcp`, **Add**, then **Connect**. The pink Inventory page
   opens: type the password. Back in Claude, ask "Use connection_check", then in a project chat
   "Do I have an A4988?".

Every tool of this connector only reads, so there is nothing to set to "Needs approval".

## 7. Backups and away from home

- **Daily backup** of the database and photos, with cron: add this line with `crontab -e` on the
  server (paths are yours; steps and restore in [safety.md](safety.md#backups)):

  ```
  15 3 * * * /home/me/inventory/scripts/backup.sh /mnt/backups/inventory >> /home/me/inventory-backup.log 2>&1
  ```

- **Away from home**: turn on your WireGuard tunnel on the phone, then open the same home
  address, `http://<server's home IP>:8040`. If it doesn't open, check the tunnel's `AllowedIPs`
  includes the home network. Never forward 8040 on the router; the connector's host name stays the
  only thing on the internet ([safety.md](safety.md#away-from-home-the-wireguard-tunnel)).

## If something doesn't work

- **The page only says "Not found"**: you opened it by a name the app doesn't know as a home name.
  Put that name in `APP_URL` (step 2) and redeploy, or use the IP address.
- **The page doesn't open**: is the container running in Portainer? Are you on the home Wi-Fi
  (not mobile data)? Did you type `:8040`?
- **Portainer says "pull access denied" or "unauthorized"**: the package is still private
  (step 1.3).
- **Take photo does nothing on the phone**: check Safari's camera permission (Settings, Safari,
  Camera) and try again from the home-screen icon.
- **Logs**: Portainer, Containers, `inventory`, **Logs**.

## Trying the image on a laptop

To build from this folder instead of pulling from ghcr.io:

```sh
docker compose -f docker-compose.yml -f docker-compose.build.yml up -d --build
```

Then open `http://localhost:8040`. (CI does the same kind of check on every push, so you only
need this to see the page from the image itself.)
