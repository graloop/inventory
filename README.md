# Inventory

My salvaged boards and their parts, my supplies (screws, inserts, wire...) and the bags they're
in, on the home server, so I can tell what I already have before buying. Photograph a board; the
Claude extension in Chrome reads the parts; a read-only claude.ai connector answers "do I
have...?". Details and rules are in [CLAUDE.md](CLAUDE.md).

## On the laptop

Needs Python 3.11+ and Node (for prettier).

`npm install`, then `npm start` and open http://127.0.0.1:8000. `npm test` and `npm run lint` run
the checks.

The page has no login: keep it on your home network and **never forward port 8040 on your
router**.

Work in progress.

## License

MIT, see [LICENSE](LICENSE).
