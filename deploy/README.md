# Running Segue on a server

Segue runs on a free **Oracle Cloud Always Free** ARM server (2 cores, 12 GB), behind **Caddy** (HTTPS), with its data in **Supabase** (free plan). A merge to `main` that passes CI redeploys it by itself (`.github/workflows/deploy.yml`).

```
browser ──HTTPS──> Caddy (:443, Let's Encrypt) ──> app (:8000, one uvicorn worker)
                                                    │  API + the built React site
                                                    └──> Supabase Postgres (session pooler, :5432)
GitHub Actions: CI ✓ → build arm64 image → ghcr.io/bulbasaur23/segue:<sha> → ssh deploy@server <sha>
GitHub Actions: every 6 h → crawl → Supabase (never migrates; skips a schema it doesn't match)
```

## Files

| File | On the server | What it does |
|---|---|---|
| `compose.yaml` | `/opt/segue/compose.yaml` | the `app` and `caddy` containers on a private network; only Caddy has ports (80, 443) |
| `Caddyfile` | `/opt/segue/Caddyfile` | HTTPS for `$SEGUE_DOMAIN`, compression, proxy to the app |
| `deploy.sh` | `/opt/segue/deploy.sh` | pull a tag → migrate with the new image → start → wait for `/api/ready` → roll back if it never gets there |
| `env.example` | `/opt/segue/.env` (mode 600) | the database URL and pool sizes: **secrets, never in git** |
| `bootstrap.sh` | run once | firewall, automatic updates, Docker, the `deploy` user, `/opt/segue` |

## First-time setup

1. **Oracle Cloud.** Sign up with home region **India West (Mumbai)** or **India South (Hyderabad)**; the region can't be changed later. Create an instance: shape `VM.Standard.A1.Flex` with 2 OCPUs and 12 GB, image Ubuntu 24.04, a 100 GB boot volume, and your own SSH public key. In the subnet's security list add ingress rules for TCP 80 and 443 from `0.0.0.0/0`. If it says "out of host capacity", try another availability domain or try again later. Note the public IP.
2. **DuckDNS.** Sign in at duckdns.org, claim `segue` (or the nearest free name) and set it to the server's IP. Wait until `nslookup segue.duckdns.org` returns that IP **before** step 4: Caddy asks Let's Encrypt for a certificate as soon as it starts, and repeated failures are rate-limited.
3. **Supabase.** New project in **ap-south-1 (Mumbai)**. Copy the **Session pooler** connection string (port 5432; the direct connection is IPv6-only, the transaction pooler on 6543 breaks the crawl's lock). Turn it into SQLAlchemy form: `postgresql+psycopg://…?sslmode=require`.
4. **The server.**
   ```bash
   ssh ubuntu@<ip>
   git clone https://github.com/bulbasaur23/music-recommendation-system.git
   sudo bash music-recommendation-system/deploy/bootstrap.sh
   sudo -u deploy nano /opt/segue/.env          # paste the database URL; check SEGUE_DOMAIN
   ```
5. **The deploy key** (on your own PC, not the server):
   ```bash
   ssh-keygen -t ed25519 -f segue-deploy -N "" -C segue-deploy
   ```
   On the server, put the **public** half (`segue-deploy.pub`) in `/home/deploy/.ssh/authorized_keys` as one line that starts with
   `command="/opt/segue/deploy.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty `.
   That key can then run `deploy.sh` and nothing else. Check it: `ssh -i segue-deploy deploy@<ip> nope` must print `refused: the tag must be…`.
6. **GitHub** (Settings → Secrets and variables → Actions):
   - secrets `DEPLOY_HOST` (the IP), `DEPLOY_SSH_KEY` (the **private** half, `segue-deploy`), `DEPLOY_KNOWN_HOSTS` (output of `ssh-keyscan -t ed25519 <ip>`), `MUSICREC_DATABASE_URL` (the same pooler URL, for the crawl);
   - variable `CRAWL_ENABLED` = `true` once the first deploy is up.
   After the first image push, make the package public: GitHub → your profile → Packages → `segue` → Package settings → Change visibility → Public (the server pulls without logging in).

## Everyday

- **Deploy:** merge to `main`; when CI passes, the Deploy workflow builds and updates the server (5–10 min).
- **Roll back:** Actions → Deploy → Run workflow → `tag` = an earlier commit id. The schema is never downgraded: every migration works with the previous release.
- **Logs:** `ssh ubuntu@<ip>`, then `cd /opt/segue && sudo docker compose logs -f app` (or `caddy`).
- **Memory** (Oracle reclaims a free server idle for 7 days with CPU, network **and** memory under 20%): `sudo docker stats --no-stream`.
- **Backfill:** Actions → Catalog crawl → Run workflow → tick **backfill** (up to 350 min, 5,000 songs by default). Watch the catalog with the crawl's summary and Supabase's database size (500 MB on the free plan).
- **Reboot:** both containers come back by themselves (`restart: unless-stopped`); the firewall rules are saved by `netfilter-persistent`.
