#!/usr/bin/env bash
set -euo pipefail
image="${1:?image required}"
name="smoke-${RANDOM}"
trap 'docker logs "$name"; docker rm -f -v "$name" >/dev/null' EXIT
docker run -d --name "$name" --network none --read-only --tmpfs /tmp:rw,size=1g \
  --cap-drop ALL --security-opt no-new-privileges \
  --mount type=volume,destination=/data "$image"
ready=false
for attempt in $(seq 1 90); do
  if docker exec "$name" python /usr/local/bin/healthcheck.py; then ready=true; break; fi
  sleep 2
done
[ "$ready" = true ]
docker exec -i "$name" python < tests/image_checks.py
docker exec -i "$name" python < tests/evaluation_checks.py
docker exec "$name" python -c 'import os, torch; assert os.getuid() == 10001; assert torch.version.cuda is None'
docker exec "$name" python -c 'import importlib.metadata as m; assert not any(d.metadata["Name"].lower().startswith("nvidia-") for d in m.distributions())'
docker exec "$name" python -c 'from pathlib import Path; Path("/data/persistence-test").write_text("ok")'
docker restart "$name"
ready=false
for attempt in $(seq 1 90); do
  if docker exec "$name" python /usr/local/bin/healthcheck.py; then ready=true; break; fi
  sleep 2
done
[ "$ready" = true ]
docker exec "$name" python -c 'from pathlib import Path; assert Path("/data/persistence-test").read_text() == "ok"'
