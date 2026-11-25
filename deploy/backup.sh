#!/bin/sh
# SRS REL-6, REL-13, REL-14 (DEC-153): a backup of the database, run in a postgres image (docker-compose.prod.yml).
#   backup.sh once before-upgrade   one dump, before the new release migrates the database; the backend starts only after it
#   backup.sh daily                 one dump now and every 24 hours after, keeping the newest $BACKUP_KEEP (14)
# Each dump has its SHA-256 beside it, and the images folder as it was then; a dump that fails leaves no file, so the newest file is always a whole one.
# PGHOST, PGUSER, PGPASSWORD and PGDATABASE come from the service; /backups is a volume. Copy it off this machine (docs/DEPLOYMENT.md).
set -eu
KEEP="${BACKUP_KEEP:-14}"
DIR="${BACKUP_DIR:-/backups}"

dump() {
  name="ovulite_$(date -u +%Y-%m-%d_%H%M%S)${1:+_$1}.dump"
  until pg_isready -q; do sleep 2; done
  if pg_dump -Fc -f "$DIR/$name.part"; then
    mv "$DIR/$name.part" "$DIR/$name"
    (cd "$DIR" && sha256sum "$name" > "$name.sha256")
    if [ -d "${UPLOADS_DIR:-/uploads}" ]; then  # the images people graded
      tar -czf "$DIR/$name.images.tar.gz.part" -C "${UPLOADS_DIR:-/uploads}" . && mv "$DIR/$name.images.tar.gz.part" "$DIR/$name.images.tar.gz"
    fi
    echo "backup written: $name ($(wc -c < "$DIR/$name") bytes)"
  else
    rm -f "$DIR/$name.part"
    echo "BACKUP FAILED: $name" >&2
    return 1
  fi
}

case "${1:-}" in
  once) dump "${2:-}" ;;
  daily)
    while true; do
      dump "" || true
      ls -1t "$DIR"/ovulite_*.dump 2>/dev/null | grep -v before-upgrade | tail -n +"$((KEEP + 1))" | while read -r old; do rm -f "$old" "$old.sha256" "$old.images.tar.gz"; done
      sleep 86400
    done ;;
  *) echo "usage: backup.sh once [label] | daily" >&2; exit 2 ;;
esac
