#!/usr/bin/env bash
# Only a verified standby may receive an update. Fail closed on an older stack.
set -euo pipefail
sha=${GITHUB_SHA:?}
test "$(git rev-parse HEAD)" = "$sha"
source="$IMAGE:sha-$sha"
base=$(docker image inspect "$source" -f '{{index .Config.Labels "net.4mr.rollout-base"}}')
[[ "$base" =~ ^[0-9a-f]{40}$ ]] && git merge-base --is-ancestor "$base" "$sha" || exit 1
guard() {
  test "$(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/publish" --jq .object.sha)" = "$sha"
}
push_node() {
  case "$1" in g0|g1) ;; *) return 1 ;; esac
  guard
  tag="$IMAGE:world-$1"
  docker tag "$source" "$tag"
  docker push "$tag"
  docker pull "$tag"
  test "$(docker image inspect "$tag" -f '{{.Id}}')" = "$(docker image inspect "$source" -f '{{.Id}}')"
}
verify=(python deploy/cluster/verify_rollout.py)
git diff --quiet "$base" "$sha" -- 'mygame/**/migrations/*.py' || {
  echo "Use a maintenance window for schema changes" >&2; exit 1;
}
# A supervised first installation or a retry can already have both images.
# Keep the same two consecutive independent observations and 15s freshness.
# An already-complete rollout must tolerate slow CI-to-production round trips.
for n in g1 g0; do
  if "${verify[@]}" complete --commit "$sha" --node "$n" --timeout 90 >/dev/null; then
    guard
    exit 0
  fi
done
first=$("${verify[@]}" plan --commit "$sha" --base "$base")
push_node "$first"
second=$("${verify[@]}" taken --commit "$sha" --base "$base" --node "$first" --timeout 1200)
test "$second" != "$first"
python deploy/verify.py https://g.4mr.cn/mud/ --commit "$sha"
test "$second" = "$("${verify[@]}" taken --commit "$sha" --base "$base" --node "$first" --timeout 45)"
push_node "$second"
test "$first" = "$("${verify[@]}" complete --commit "$sha" --node "$first" --timeout 900)"
guard
