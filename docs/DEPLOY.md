# Deployment (the company VPS)

## What runs where

| Thing | Where |
|---|---|
| Code | `/opt/dpragent` (a git clone of this repo) |
| Secrets | `/opt/dpragent/.env` (not in git; template in `.env.example`) |
| Company files | `/opt/dpragent/private_assets/` (people.json, Word templates, extracted text) |
| Uploads + generated Word files | `/opt/dpragent/storage/` (owned by uid 10001, the container user) |
| Database files | `/opt/dpragent/pgdata/` |
| DB backups | `/opt/dpragent/backups/` (taken by deploy.sh before every update; last 14 kept) |
| Containers | `dpragent-db` (127.0.0.1:5440), `dpragent-api` (127.0.0.1:4700), `dpragent-worker` |
| Web | nginx site `/etc/nginx/sites-available/dpragent` → 127.0.0.1:4700, Let's Encrypt certificate by certbot |

**Other apps share this server.** DPR Studio only uses names that start with `dpragent`, its own ports (4700, 5440) and its own nginx file. Never run `docker compose down` in another app's folder, `docker system prune`, or a restart of all containers. Always run `sudo nginx -t` before `sudo systemctl reload nginx`.

## Update to the latest code

```bash
ssh appuser@dpragent.geoapp.in
cd /opt/dpragent
sudo bash deploy/deploy.sh   # backup DB -> git pull -> rebuild -> restart dpragent-* only -> health check
```

Run it with `sudo`: the repo folder and Docker need root, and without it the script stops at the backup step.

When a Word template in `backend/private_assets/` changes (they are not in git), copy it up first:
`scp backend/private_assets/*_base.docx appuser@dpragent.geoapp.in:/opt/dpragent/private_assets/`.

## First-time setup (already done; kept for reference)

```bash
sudo mkdir -p /opt/dpragent && sudo chown appuser: /opt/dpragent
git clone https://github.com/AfzalSurti/DPRAgent.git /opt/dpragent
cd /opt/dpragent
# copy private_assets/ from a laptop:  scp -r backend/private_assets appuser@dpragent.geoapp.in:/opt/dpragent/
cp .env.example .env && nano .env            # passwords, JWT secret, OpenRouter key
mkdir -p storage pgdata backups && sudo chown -R 10001 storage
sudo docker compose up -d --build
sudo cp deploy/nginx-dpragent.conf /etc/nginx/sites-available/dpragent
sudo ln -s /etc/nginx/sites-available/dpragent /etc/nginx/sites-enabled/dpragent
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d dpragent.geoapp.in    # https + redirect, renews by itself
sudo docker exec dpragent-api python -m app.demo   # optional sample project
sudo docker exec dpragent-api python -m app.demo --stage-data   # stage 2-8 sample data for an existing demo project
```

## Changing a setting

Edit `.env`, then `sudo docker compose up -d` (this recreates only the containers whose settings changed). Change the model and the monthly limit on the **Model & cost** page instead; they take effect without a restart.

## Backups and restore

```bash
# manual backup
sudo docker exec dpragent-db pg_dump -U dpragent dpragent | gzip > backups/manual_$(date +%F).sql.gz
# restore (stops the app first)
sudo docker compose stop dpragent-api dpragent-worker
gunzip -c backups/FILE.sql.gz | sudo docker exec -i dpragent-db psql -U dpragent -d dpragent
sudo docker compose start dpragent-api dpragent-worker
```

Also back up `storage/` (uploads and Word files). It is plain files: `tar czf storage_$(date +%F).tgz storage`.
