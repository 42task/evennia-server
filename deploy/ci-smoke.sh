#!/usr/bin/env bash
set -euo pipefail
# A disposable network and schema. No credentials from a real deployment.
image=${1:?image name}
commit=${2:?expected revision}
python=${PYTHON:-python3}
# Keep the existing 13-player glasses check on a single line by default.
capacity=${STORM_TEST_LINE_CAPACITY:-30}
node --test deploy/webproxy/connection.test.mjs
"$python" -B -m unittest discover -s deploy/cluster -p 'test_*.py'
PYTHONPATH=deploy:mygame:mygame/server/conf "$python" -B deploy/test_rollout.py
docker run --rm -i --network none --platform linux/amd64 --entrypoint python \
  -e WORLD_NODE=g0 -e PYTHONPATH=/opt/evennia/deploy:/opt/evennia/mygame \
  "$image" -B - < deploy/test_ha.py
docker run --rm -i --network none --platform linux/amd64 --entrypoint python \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,size=8m --cap-drop ALL \
  "$image" -B - < deploy/test_public.py
PYTHONPATH=deploy "$python" -B -m unittest discover -s deploy/speech -p 'test_*.py'
docker run --rm --network none --platform linux/amd64 --entrypoint python \
  -e DJANGO_SETTINGS_MODULE=evennia.settings_default \
  -v "$PWD/mygame/server/conf/test_speech_ticket.py:/opt/evennia/mygame/server/conf/test_speech_ticket.py:ro" \
  -v "$PWD/mygame/server/conf/test_route.py:/opt/evennia/mygame/server/conf/test_route.py:ro" \
  -v "$PWD/mygame/server/conf/test_guest.py:/opt/evennia/mygame/server/conf/test_guest.py:ro" \
  "$image" -B -c 'from django.conf import settings
import unittest
settings.SECRET_KEY = "disposable-guest-tests"
unittest.main(module=None)' server.conf.test_speech_ticket server.conf.test_guest server.conf.test_route
run_id="mud-check-$$"
db="$run_id-db"
game="$run_id-game"
identity="$run_id-identity"
state_dir=$(mktemp -d)
cleanup() {
  if [ "$?" != 0 ]; then
    docker logs --tail 60 "$game" 2>&1 || true
  fi
  docker container rm -f -v "$game" "$db" "$identity" "$run_id-g0" "$run_id-g1" >/dev/null 2>&1 || true
  docker network rm "$run_id" >/dev/null 2>&1 || true
  rm -f "$state_dir/account.json" "$state_dir/cert.pem" "$state_dir/fixture.key"
  rm -f "$state_dir/old.json" "$state_dir/new.json" "$state_dir/base" "$state_dir/g0.json" "$state_dir/g1.json"
  rmdir "$state_dir"
}
trap cleanup EXIT
docker network create "$run_id" >/dev/null
# Only this disposable Docker network resolves the issuer to a fixture.
# The application uses its real verification path without a test login switch.
openssl req -newkey rsa:2048 -nodes -x509 -days 1 -subj /CN=g.4mr.cn \
  -addext subjectAltName=DNS:g.4mr.cn -keyout "$state_dir/fixture.key" \
  -out "$state_dir/cert.pem" 2>/dev/null
chmod 644 "$state_dir/cert.pem" "$state_dir/fixture.key"
docker run -d --platform linux/amd64 --network "$run_id" --network-alias g.4mr.cn \
  --name "$identity" --entrypoint python --cap-drop ALL --security-opt no-new-privileges \
  -v "$state_dir/cert.pem:/cert.pem:ro" -v "$state_dir/fixture.key:/fixture.key:ro" \
  -v "$PWD/deploy/ci-identity.py:/fixture.py:ro" "$image" /fixture.py >/dev/null
docker run -d --name "$db" --network "$run_id" --tmpfs /var/lib/mysql:rw,size=550m \
  -e MYSQL_RANDOM_ROOT_PASSWORD=yes -e MYSQL_DATABASE=evennia -e MYSQL_USER=evennia \
  -e MYSQL_PASSWORD=disposable-instance-only mysql:8.0 \
  --performance-schema=OFF --innodb-buffer-pool-size=64M \
  --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci >/dev/null
for i in {1..90}; do
  if docker exec "$db" mysqladmin --silent -h127.0.0.1 ping >/dev/null 2>&1; then break; fi
  sleep 1
done
docker exec "$db" mysqladmin --silent -h127.0.0.1 ping
game_key=$(openssl rand -hex 32)
docker run -d --platform linux/amd64 --network "$run_id" --name "$game" --init \
  --label stormcliff.multiplayer-test=true -e STORM_LINE_CAPACITY="$capacity" -e STORM_ROOM_CAPACITY="$capacity" \
  -p 127.0.0.1::8080 --cap-drop ALL --security-opt no-new-privileges --memory 640m \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m --pids-limit 96 \
  -v "$state_dir/cert.pem:/cert.pem:ro" -e SSL_CERT_FILE=/cert.pem \
  -e STORM_SPEECH=1 -v "$PWD/deploy/fixture_speech.py:/opt/evennia/deploy/speech/provider.py:ro" \
  -e EVENNIA_DB_HOST="$db" -e EVENNIA_DB_PASSWORD=disposable-instance-only \
  -e EVENNIA_SECRET_KEY="$game_key" "$image" >/dev/null
verify_round() {
  # Docker can reassign an ephemeral host port on restart.
  local origin
  origin="http://$(docker port "$game" 8080/tcp)/mud/"
  for i in {1..120}; do
    if ! docker inspect -f '{{.State.Running}}' "$game" | grep -qx true; then return 1; fi
    if curl -fsS --max-time 3 "${origin}version.json" >/dev/null 2>&1 && docker exec "$game" python /opt/evennia/deploy/runtime/healthcheck.py; then
      "$python" deploy/verify.py "$origin" --commit "$commit" --mode "$1" --state "$state_dir/account.json"
      if [ "$1" = resume ] && [ "$capacity" -ge 13 ]; then
        "$python" deploy/verify_glasses.py "$origin"
        "$python" deploy/verify_speech.py "$origin" --disposable-game "$game"
      fi
      return
    fi
    sleep 2
  done
  echo "Readiness timeout" >&2
  return 1
}
verify_round create
docker restart -t 25 "$game" >/dev/null
verify_round resume
"$python" deploy/verify_multiplayer.py --disposable-game "$game"

# Use the disposable schema above. No real world or upstream identity is involved.
docker stop -t 25 "$game" >/dev/null
printf '%s\n' 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' > "$state_dir/base"
printf '%s\n' '{"gitCommit":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}' > "$state_dir/old.json"
printf '%s\n' '{"gitCommit":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}' > "$state_dir/new.json"
chmod 644 "$state_dir/old.json" "$state_dir/new.json" "$state_dir/base"
start_node() {
  cp "$state_dir/$2.json" "$state_dir/$1.json"
  docker run -d --platform linux/amd64 --network "$run_id" --name "$run_id-$1" --init \
    --entrypoint python --label stormcliff.multiplayer-test=true -e WORLD_NODE="$1" -e WORLD_ROLLOUT=1 \
    -p 127.0.0.1::8080 --cap-drop ALL --security-opt no-new-privileges --memory 896m \
    --tmpfs /tmp:rw,noexec,nosuid,size=32m --pids-limit 192 \
    -v "$state_dir/$1.json:/opt/evennia/deploy/webproxy/version.json:ro" \
    -v "$state_dir/base:/opt/evennia/deploy/runtime/previous:ro" \
    -e STORM_SPEECH=1 -v "$PWD/deploy/fixture_speech.py:/opt/evennia/deploy/speech/provider.py:ro" \
    -e EVENNIA_DB_HOST="$db" -e EVENNIA_DB_PASSWORD=disposable-instance-only \
    -e EVENNIA_SECRET_KEY="$game_key" "$image" /opt/evennia/deploy/runtime/ha.py >/dev/null
}
start_node g0 old
start_node g1 old
"$python" -B deploy/verify_handoff.py "$run_id" "$state_dir" || {
  for n in g0 g1; do docker logs --tail 30 "$run_id-$n" || true; done
  exit 1
} < /dev/null
