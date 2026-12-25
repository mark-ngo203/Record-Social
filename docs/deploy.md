# Deploying

Record Social runs on one server with Docker Compose. [`docker-compose.prod.yml`](../docker-compose.prod.yml) starts three containers:

- **caddy**: the only one open to the internet. It gets the HTTPS certificate and passes requests on.
- **backend**: the API, reachable only through Caddy.
- **db**: Postgres, reachable only by the backend. Its data is in the `postgres-data` volume.

`docker-compose.yml` is for development only. Don't run it on the server.

## First deploy

The server needs Docker, inbound ports 80 and 443 open, and a DNS `A` record pointing the domain at it.

```bash
git clone https://github.com/mark-ngo203/Record-Social.git
cd Record-Social
cp deploy/env.example .env
chmod 600 .env
nano .env     # set DOMAIN, POSTGRES_PASSWORD and JWT_SECRET_KEY
```

Generate each secret with `openssl rand -hex 32`. Then run the deploy steps below, skipping 1 and 2: the first deploy runs `main`, which is tagged `v0.1.0` once it works.

Postgres reads `POSTGRES_PASSWORD` only when it creates an empty database. Changing it in `.env` later doesn't change the real password, and the backend will fail to connect.

## Every deploy

Run from the repo's main folder on the server. Each step must succeed before the next one.

```bash
# 1. Back up the database
mkdir -p ~/backups
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > ~/backups/$(date +%F-%H%M).dump

# 2. Get the version to deploy (use the real tag)
git fetch --tags origin
git checkout v0.1.1

# 3. Build it while the old version keeps running
docker compose build --pull

# 4. Apply new migrations. If this fails, stop: the old version is still running.
docker compose run --rm backend uv run alembic upgrade head

# 5. Switch to the new version and wait until it is healthy
docker compose up -d --wait

# 6. Check it from outside the server
curl -fsS --max-time 10 https://YOUR_DOMAIN/health
```

Migrations come before the health check because `/health` only checks that the database answers. It returns 200 even if the tables don't exist.

Between steps 4 and 5 the old code runs on the new schema, so a migration must not remove or rename something the running version still uses. Do that in a later release.

## Rolling back

Check out the previous tag and repeat steps 3, 5 and 6. This doesn't undo migrations.

To put back the data from a backup, which **replaces everything written since it was taken**:

```bash
docker compose stop backend
docker compose exec -T db sh -c 'pg_restore --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < ~/backups/FILE.dump
docker compose up -d --wait
```

Backups in `~/backups` are lost if the server's disk is. Keep copies somewhere else.

## Looking at a running server

```bash
docker compose ps                   # is everything healthy?
docker compose logs -f backend      # app logs
docker compose logs caddy           # HTTPS certificate problems
```

Never run `docker compose down -v` here: `-v` deletes the database.
