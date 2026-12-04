#!/bin/sh
# Runs on the NAS with a verified application bundle or --check.
set -eu
cd "$1"
project=$(pwd -P)
die() { echo "Deployment failed: $*" >&2; exit 1; }

[ ! -L backend ] && [ ! -L frontend ] && [ ! -L .deploy-backups ] || die "unexpected link in deployment directories"
[ -f docker-compose.yml ] && [ -f backend/.env ] && [ -f frontend/.env ] ||
    die "expected the existing Compose project and both NAS .env files in $project"
command -v curl >/dev/null || die "curl is required for the HTTP check"
if docker compose version >/dev/null 2>&1; then
    dc() { docker compose -p "$project_name" "$@"; }
else
    command -v docker-compose >/dev/null || die "Docker Compose is unavailable"
    dc() { docker-compose -p "$project_name" "$@"; }
fi

# DSM can give a stack a different name from its directory. Reuse its actual
# project and compose files so it keeps its existing network and data mounts.
project_name=
for cid in $(docker ps -q --filter label=com.docker.compose.service=postgres); do
    workdir=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$cid")
    [ -d "$workdir" ] && [ "$(cd "$workdir" && pwd -P)" = "$project" ] || continue
    [ -z "$project_name" ] || die "more than one running database project in $project"
    project_name=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$cid")
    configs=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$cid")
    case "$configs" in ''|'<no value>') configs="$project/docker-compose.yml";; esac
    COMPOSE_FILE=$(printf '%s' "$configs" | tr ',' ':')
    export COMPOSE_FILE
done
[ -n "$project_name" ] || die "no running Compose PostgreSQL project found in $project"
dc config -q
[ -n "$(dc ps -q postgres)" ] && [ -n "$(dc ps -q redis)" ] || die "PostgreSQL and Redis must already be running"
if [ "$2" = --check ]; then
    echo "NAS access and configuration verified for $project_name."
    exit 0
fi
bundle=$(cd "$2" && pwd -P)

umask 077
mkdir .deploy-lock 2>/dev/null || die "could not acquire $project/.deploy-lock (another deployment may be running)"
restore=0
backup=
finish() {
    rc=$?
    trap - EXIT HUP INT TERM
    if [ "$restore" = 1 ]; then
        echo "Restoring previous application sources and image tags." >&2
        while IFS= read -r rel; do
            old="$backup/previous/$rel"
            if [ -e "$old" ] || [ -L "$old" ] || [ -f "$backup/absent/$rel" ]; then
                if [ -e "$rel" ] || [ -L "$rel" ]; then
                    mv "$rel" "$backup/failed/$rel" || { rc=1; continue; }
                fi
                if [ -e "$old" ] || [ -L "$old" ]; then mv "$old" "$rel" || rc=1; fi
            fi
        done < "$bundle/managed-paths.txt"
        while read -r image tag; do
            docker image tag "$image" "$tag" || rc=1
        done < "$backup/previous-images"
    fi
    rmdir .deploy-lock || rc=1
    if [ "$rc" != 0 ] && [ -n "$backup" ]; then echo "Deployment work and backups: $backup" >&2; fi
    exit "$rc"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM
run_name=$(basename "$bundle")
backup="$project/.deploy-backups/$(date +%Y%m%d-%H%M%S)-$run_name"
mkdir -p .deploy-backups
mkdir "$backup"
echo "Backing up database for $project_name to $backup"
dc exec -T postgres sh -ec 'exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$backup/database.dump.part"
[ -s "$backup/database.dump.part" ] || die "empty database backup"
dc exec -T postgres pg_restore --list < "$backup/database.dump.part" > /dev/null
mv "$backup/database.dump.part" "$backup/database.dump"

# Move only the managed build inputs. Keep NAS env files, Compose files and
# other component-root files (such as mounted credentials) where they are.
cp -Rp "$bundle/app" "$backup/new"
for tree in previous absent failed; do mkdir -p "$backup/$tree/backend" "$backup/$tree/frontend"; done
: > "$backup/previous-images"
for service in backend frontend; do
    cid=$(dc ps -q "$service")
    if [ -n "$cid" ]; then docker inspect -f '{{.Image}} {{.Config.Image}}' "$cid" >> "$backup/previous-images"; fi
done
restore=1
while IFS= read -r rel; do
    if [ -e "$rel" ] || [ -L "$rel" ]; then mv "$rel" "$backup/previous/$rel"; else : > "$backup/absent/$rel"; fi
    mv "$backup/new/$rel" "$rel"
done < "$bundle/managed-paths.txt"
echo "Building backend and frontend with the NAS configuration..."
dc build backend frontend

# Startup can apply database migrations. Preserve backups for recovery instead
# of rolling back only half of the running application's state.
restore=0
echo "Activating backend and frontend..."
dc up -d --no-deps --no-build --force-recreate backend frontend
mapping=$(dc port frontend 80)
port=${mapping##*:}
case "$port" in ''|*[!0-9]*) die "cannot determine frontend HTTP port";; esac
status() {
    curl --noproxy '*' -s -o /dev/null -w '%{http_code}' --max-time 3 \
        -H 'Host: mymanito.wara.synology.me' -H 'X-Forwarded-Proto: https' "http://127.0.0.1:$port$1"
}
echo "Checking the web page and proxied Django API..."
attempt=0
while [ "$attempt" -lt 60 ]; do
    if [ "$(status /)" = 200 ] && [ "$(status /api/notifications/)" = 401 ]; then
        echo "Deployment complete. Database and previous sources: $backup"
        exit 0
    fi
    attempt=$((attempt + 1))
    sleep 2
done
dc ps
die "HTTP checks failed after activation. Check backend/frontend logs before restoring any data."
