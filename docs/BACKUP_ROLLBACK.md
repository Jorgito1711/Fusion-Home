# Backups and rollback

The database lives in the Docker volume `fusion-home_fusion_data` (`/data`). The master encryption key
lives in a separate volume, `fusion-home_fusion_keys` (`/keys`). Never delete either volume.
`docker compose down` keeps both. `docker compose down -v` DELETES them: do not use `-v`.

## Automatic copies
- Before every database migration: `/data/backups/premigration-v<N>-<date>.db` (never deleted automatically).
- Every 24 hours: `/data/backups/daily-<date>.db` (the last 14 are kept).
- On demand: `POST /api/backups`.
The app refuses to start, without changing anything, if the database is newer than the code.

## Before any update (do this every time)
    cd ~/fusion-home
    docker run --rm -v fusion-home_fusion_data:/data -v "$PWD":/out alpine tar czf /out/fusion-data-$(date +%F).tgz -C /data .
    docker run --rm -v fusion-home_fusion_keys:/keys -v "$PWD":/out alpine tar czf /out/fusion-keys-$(date +%F).tgz -C /keys .
    git tag backup-$(date +%F)
Copy both `.tgz` files to a safe place. Keep the keys file apart from the data file: together they
unlock the stored credentials. A database copy without the key cannot decrypt them.

## Roll back
    docker compose stop
    docker compose run --rm --no-deps web ls -l /data/backups
    docker compose run --rm --no-deps web sh -c 'cp /data/fusion.db /data/fusion.db.broken && cp /data/backups/FILE.db /data/fusion.db && rm -f /data/fusion.db-wal /data/fusion.db-shm'
    git checkout <previous-tag>
    docker compose up -d --build

## If the key volume is lost
Credentials stored for Home Assistant and cameras cannot be recovered. The app will not start until you
restore the key volume. Restore it from your keys backup, or ask for the reset procedure: it removes only
those credentials and you enter them again.
