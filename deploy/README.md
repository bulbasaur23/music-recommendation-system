# Running Segue on Azure

Segue's API runs as an **Azure Container App** that sleeps when nobody visits. The site is an **Azure Static Web App** (Free plan) that opens at once and says "Waking up the server" while the API starts. The data lives in **Supabase** (free plan, Mumbai). Both Azure parts run on an **Azure for Students** subscription: no card, $100 of credit, renewable each year while you're a student. When the credit or the year runs out, Azure switches the subscription off; it never bills you. **Never press "Upgrade"**: that is the only way to start paying.

A merge to `main` that passes CI redeploys everything by itself (`.github/workflows/deploy.yml`).

```
browser ──> Static Web App (the React site, Free plan, always on)
   │
   └──HTTPS──> Container App segue-api (0–1 copies, 2 vCPU / 4 GiB, port 8000)
                  └──> Supabase Postgres (session pooler, :5432)

GitHub Actions: CI ✓ → amd64 image → ghcr.io/alanjopaul/segue:<sha>
                     → migrate Supabase with that image (deploy/migrate.sh)
                     → az containerapp update (MUSICREC_RELEASE=<sha>) → wait until /api/ready names <sha> (else previous image back)
                     → build the site with VITE_API_BASE → publish to the Static Web App
GitHub Actions: every 6 h → crawl → Supabase (never migrates; skips a schema it doesn't match)
```

**What it costs.** The Static Web App's Free plan costs nothing. The Container App only costs while a copy is running: Azure's free monthly allowance (180,000 vCPU-seconds and 360,000 GiB-seconds) covers about 25 running hours a month at 2 vCPU / 4 GiB, and the $100 credit (about 40 more hours a month if spread over the year) covers what goes over. A copy stops about 5 minutes after the last request, so one isolated visit runs it for about 11 minutes (start + visit + cool-down): roughly 130 isolated visits a month for free, about 350 with the credit. The image lives on GitHub's registry (free for a public image), so there's no Azure registry to pay for.

**Waking up.** The first visit after a quiet spell starts a copy: Azure holds the request (up to about 4 minutes) while the image starts and CLAP and the catalog load. The site polls `/api/ready` with short time-outs until then and sends no searches, analyses or uploads meanwhile. Bots are told to stay away (`/robots.txt` says `Disallow: /`), so they don't wake it.

## Files

| File | What it does |
|---|---|
| `migrate.sh` | migrates Supabase with the **new** image: asks `python -m app.db.schema_check`; `behind`/`missing` → `alembic upgrade head`; `ahead` (a rollback) → leaves it; the image must be `ghcr.io/alanjopaul/segue:<40-hex commit>`; the URL reaches the container by name only |
| `../.github/workflows/deploy.yml` | the deploy itself (steps above) |
| `../frontend/public/staticwebapp.config.json` | the site's routing on Static Web Apps: page addresses → `index.html`; `index.html` never cached; hashed assets cached a year |

## First-time setup

Order matters: the image has to exist before the Container App can use it, and the empty database gets its tables from the first real deploy.

1. **Azure for Students.** Sign up at azure.microsoft.com/free/students with your college email (you must be 18+ and a full-time student). No card is asked for. Don't press "Upgrade", ever.
2. **Supabase.** New project in **ap-south-1 (Mumbai)**. Copy the **Session pooler** connection string (port **5432**: the direct connection is IPv6-only, and the transaction pooler on 6543 breaks the crawl's advisory lock). Turn it into SQLAlchemy form: `postgresql+psycopg://…?sslmode=require`. Keep it in your password manager; it goes into Azure and GitHub below, and nowhere else.
3. **Merge to `main`.** The Deploy workflow builds the amd64 image and pushes `ghcr.io/alanjopaul/segue:<sha>` and `:latest`; the Azure steps are skipped because the repo variables don't exist yet. Note the merge commit's full id (the Deploy run's page shows it): step 4 uses exactly that image. Don't use `:latest` there: until this run finishes it can still be the old ARM image from the Oracle setup, which Azure can't start. The `segue` package must be **public** (GitHub → your profile → Packages → `segue` → Package settings → Change visibility), so Azure pulls it without a login.
4. **Azure Cloud Shell** (portal.azure.com → the `>_` icon → Bash). Paste these in order. Where a command reads a value with `read -rsp`, paste the value at the prompt: it isn't echoed or kept in the shell history.

   ```bash
   RG=segue-rg; LOC=centralindia; ENV=segue-env; APP=segue-api; SITE=segue-site
   IMAGE=ghcr.io/alanjopaul/segue:<the 40-character commit id from step 3>
   az provider register --namespace Microsoft.App --wait
   az provider register --namespace Microsoft.OperationalInsights --wait
   az provider register --namespace Microsoft.Web --wait
   az group create --name "$RG" --location "$LOC"
   ```
   A student subscription may only use a few regions (a policy, "Allowed resource deployment regions"). List yours, and check which of them offer Container Apps:
   ```bash
   az policy assignment list --query "[].{policy:displayName, regions:parameters.listOfAllowedLocations.value}" -o json
   az provider show --namespace Microsoft.App --query "resourceTypes[?resourceType=='managedEnvironments'].locations | [0]" -o tsv | tr '\t' '\n'
   ```
   On this subscription (2026-12-22) the allowed regions were `indonesiacentral`, `koreacentral`, `indiasouthcentral`, `austriaeast`, `eastasia`, and Container Apps wasn't offered in `indiasouthcentral`, so the API runs in **`eastasia`** (`LOC_API` below). The resource group itself was accepted in `centralindia`.

   The site (Static Web Apps has a few regions only; the site is served from Microsoft's edge anyway):
   ```bash
   az staticwebapp create --name "$SITE" --resource-group "$RG" --location eastasia --sku Free
   SITE_HOST=$(az staticwebapp show --name "$SITE" --resource-group "$RG" --query defaultHostname -o tsv)
   echo "site: https://$SITE_HOST"
   ```

   The API (logs stream from the console; no Log Analytics workspace, so nothing to pay for):
   ```bash
   LOC_API=eastasia
   az containerapp env create --name "$ENV" --resource-group "$RG" --location "$LOC_API" --logs-destination none
   ```
   Then the hidden prompt **on its own** (paste the connection string only after the prompt appears; pasting it together with the commands can put it on a command line, where an error message prints it):
   ```bash
   read -rsp "Supabase session pooler URL: " DB_URL; echo
   [[ "$DB_URL" == postgresql+psycopg://*:5432/postgres?sslmode=require ]] && echo "format ok" || echo "format wrong"
   ```
   The password must be letters and numbers only (`openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c 32; echo` makes one): `@ : / ? # % &` break the address. Then the app:
   ```bash
   az containerapp create --name "$APP" --resource-group "$RG" --environment "$ENV" \
     --image "$IMAGE" \
     --ingress external --target-port 8000 \
     --min-replicas 0 --max-replicas 1 --cpu 2 --memory 4Gi \
     --secrets database-url="$DB_URL" \
     --env-vars MUSICREC_DATABASE_URL=secretref:database-url \
       MUSICREC_DB_POOL_SIZE=3 MUSICREC_DB_MAX_OVERFLOW=1 \
       "MUSICREC_CORS_ORIGINS=[\"https://$SITE_HOST\"]"
   unset DB_URL
   API_URL="https://$(az containerapp show --name "$APP" --resource-group "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
   echo "api: $API_URL"
   ```

   GitHub's login to Azure (OIDC: GitHub proves who it is with a short-lived token for this repo's `production` environment; no password is stored anywhere):
   ```bash
   APP_ID=$(az ad app create --display-name segue-deploy --query appId -o tsv)
   az ad sp create --id "$APP_ID" --output none
   az ad app federated-credential create --id "$APP_ID" --parameters '{
     "name": "segue-production",
     "issuer": "https://token.actions.githubusercontent.com",
     "subject": "repo:AlanJopaul/music-recommendation-system:environment:production",
     "audiences": ["api://AzureADTokenExchange"]}'
   # GitHub now sends the owner and repository IDs in the subject; register that form too
   # (Azure must match it exactly; the login error AADSTS700213 prints the subject it got)
   az ad app federated-credential create --id "$APP_ID" --parameters '{
     "name": "segue-production-ids",
     "issuer": "https://token.actions.githubusercontent.com",
     "subject": "repo:AlanJopaul@209919025/music-recommendation-system@1491519801:environment:production",
     "audiences": ["api://AzureADTokenExchange"]}'
   sleep 60   # let the new app registration reach every directory server before the role
   az role assignment create --assignee "$APP_ID" --role Contributor \
     --scope "$(az group show --name "$RG" --query id -o tsv)"
   echo "AZURE_CLIENT_ID=$APP_ID"
   echo "AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)"
   echo "AZURE_SUBSCRIPTION_ID=$(az account show --query id -o tsv)"
   ```
   If `az ad app create` is refused (some college directories don't let students register apps), stop here and ask; deploys can then be run from Cloud Shell by hand.

   The site's upload token (a secret: copy it straight into GitHub):
   ```bash
   az staticwebapp secrets list --name "$SITE" --resource-group "$RG" --query properties.apiKey -o tsv
   ```

5. **GitHub** (repository → Settings):
   - **Environments** → `production` (GitHub creates it on the first Deploy run that names it; otherwise **New environment**; the OIDC login above is tied to this name). Under **Deployment branches and tags** choose **Selected branches and tags** and add `main`, so nothing but `main` can use it (the workflow checks this too).
   - **Secrets and variables → Actions → Secrets:** `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` (from the echo lines), `SWA_DEPLOYMENT_TOKEN` (the upload token), `MUSICREC_DATABASE_URL` (the pooler URL; the crawl uses it too).
   - **Variables:** `AZURE_RESOURCE_GROUP` = `segue-rg`, `AZURE_CONTAINERAPP` = `segue-api`, `API_URL` = the `api:` line (no trailing slash).
6. **First deploy:** Actions → Deploy → Run workflow (leave `tag` empty). It builds, migrates the empty database (`missing` → upgrade), points the API at the new image with `MUSICREC_RELEASE=<sha>`, waits until `/api/ready` answers ready **and** names that commit, and publishes the site. Then open the site's address.
7. **Budget alerts:** portal → Cost Management → Budgets → add one for the **subscription** (not the billing account), reset period Annually, with alerts at 25%, 50%, 75% and 90%. The amount is in the subscription's own currency: `9000` in rupees (about $100 in December 2026), `100` in dollars. A budget only sends emails. If it still shows 0 once the credit has started to drop, it doesn't count credit: check the remaining credit at microsoftazuresponsorships.com/Balance once a week instead.
8. **Trusted proxy** (each visitor gets their own rate limit): nothing to do. Every deploy sets `MUSICREC_TRUSTED_PROXIES` to the private address ranges Azure's ingress calls from (`deploy.yml`, "Update the API"). To check it, open the site and run `az containerapp logs show --name segue-api --resource-group segue-rg --tail 20`: request lines show a public address, not `192.168.…`.
9. **Catalog:** variable `CRAWL_ENABLED` = `true`, then Actions → Catalog crawl → Run workflow → tick **backfill** (up to 350 min, 5,000 songs). Share the link after the first backfill.

## Everyday

- **Deploy:** merge to `main`; when CI passes, Deploy builds, migrates, updates the API and publishes the site (about 10 minutes).
- **Roll back:** Actions → Deploy → Run workflow → `tag` = an earlier commit id whose image exists. Nothing is rebuilt; the schema is never downgraded (every migration works with the previous release, and `migrate.sh`, always `main`'s copy in a rollback, sees `ahead`). Only commits from Task 11's Azure deploy onward can be rolled back to.
- **API changes stay compatible with the previous site.** The API is updated first and the site last; for a few minutes the old site talks to the new API, and a cached page can talk to it for longer.
- **Logs:** `az containerapp logs show --name segue-api --resource-group segue-rg --follow` (in Cloud Shell).
- **Is it asleep?** `az containerapp replica list --name segue-api --resource-group segue-rg -o table` (empty = asleep).
- **Cost:** portal → Cost Management → Cost analysis, or the sponsorship balance page.
- **Connections:** Supabase's session pooler has about 15 connections on the free plan (check Database → Connection pooling). The migration (1) runs before the new copy starts, so the worst moments are API 4 + crawl 6 + migration 1 = 11, then two API copies overlapping for a moment (8) + crawl 6 = 14.
- **A crawl stuck on "Install ffmpeg"** (normally about 12 s) is a stalled Ubuntu mirror, not our code. `.github/scripts/install-ffmpeg.sh` stops a stuck apt command after 150 seconds and starts again, up to 3 times, and the step ends after 10 minutes at most. So let it work; if it still fails, run the workflow again later. Nothing was written to the database.
- **If publishing the site fails,** the new API is already live (it works with the previous site); fix the cause and re-run the workflow before the next release, or the site falls two releases behind the API.

## If the GitHub account is renamed

GitHub forwards the old repository links, but the image and Azure's login don't follow: the image can only be pulled under the new name, and Azure compares GitHub's login name letter by letter. This happened in December 2026 (`bulbasaur23` → `AlanJopaul`).

1. **In the code:** the new name, in lower case, in `deploy.yml`, `migrate.sh`, their tests and this file.
2. **In Azure Cloud Shell (Bash), before merging that change,** let the new name log in. This replaces the old name, which anyone could register on GitHub once it's free:
   ```bash
   APP_ID=$(az ad app list --display-name segue-deploy --query "[0].appId" -o tsv)
   az ad app federated-credential list --id "$APP_ID" --query "[].{name:name, subject:subject}" -o table
   az ad app federated-credential update --id "$APP_ID" --federated-credential-id segue-production --parameters '{
     "issuer": "https://token.actions.githubusercontent.com",
     "subject": "repo:AlanJopaul/music-recommendation-system:environment:production",
     "audiences": ["api://AzureADTokenExchange"]}'
   az ad app federated-credential update --id "$APP_ID" --federated-credential-id segue-production-ids --parameters '{
     "issuer": "https://token.actions.githubusercontent.com",
     "subject": "repo:AlanJopaul@209919025/music-recommendation-system@1491519801:environment:production",
     "audiences": ["api://AzureADTokenExchange"]}'
   ```
3. **Point the running API at the new image name** (same version, so nothing else changes):
   ```bash
   OLD=$(az containerapp show --name segue-api --resource-group segue-rg --query 'properties.template.containers[0].image' -o tsv)
   az containerapp update --name segue-api --resource-group segue-rg --image "ghcr.io/alanjopaul/segue:${OLD##*:}" --output none
   ```
4. **Merge.** If the deploy stops at "Log in to Azure" with `AADSTS700213`, the error prints the subject GitHub sent: put exactly that in step 2.
