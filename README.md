# Evalscope Docker packaging

Dedicated Linux AMD64, CPU-only image for [modelscope/evalscope](https://github.com/modelscope/evalscope). This repository packages upstream source; it does not run an inference server. Python dependencies and compiled frontend assets are installed at build time. No private endpoint, model ID or credential is included in the image or build arguments.

## Portainer deployment

1. Wait for the first successful **Build, test and publish** run on `main`. The image is `ghcr.io/mrtcardiffuk/evalscope-docker:latest`.
2. Set the GHCR package visibility to public if anonymous pulls are wanted. A public source repository does not automatically make its package public. Alternatively configure a GHCR registry credential in Portainer with read-only package access.
3. Create a Docker Standalone stack in Portainer and paste `compose.yaml`. Add the variables from `.env.example` in Portainer's environment settings, replacing the generic placeholders there. Do not commit a populated environment file.
4. Set `OMLX_BASE_URL` to your remote inference server's URL **including `/v1`**, and `OMLX_API_KEY` to its API key. If your server deliberately has authentication disabled, supply a non-secret placeholder because the client requires a value. Set `OMLX_MODEL` to an exact model ID from that server.
5. Default binding is loopback. To reach it from your LAN, set `BIND_ADDRESS` to the NAS's LAN interface address. Browse to port **9005**. These upstream interfaces are not an authentication boundary; use a private network or an authenticated reverse proxy.

The stack uses a named `/data` volume, UID/GID 10001, a read-only image filesystem, writable `/tmp`, no added Linux capabilities, and a health check. New Docker named volumes inherit the image's ownership. If substituting a bind mount, pre-create it writable by UID/GID 10001. Back up `/data` before updates. This example targets standalone Docker Compose, not Swarm.

Environment credentials are runtime configuration and visible to Docker/Portainer administrators. Never put them in a Dockerfile, image build argument, repository secret intended for image baking, or screenshot of a stack. No custom GitHub secrets are required to build: publishing uses the short-lived `GITHUB_TOKEN`.

## Automatic source updates and security rebuilds

- Pull requests and pushes to `main` build the exact source SHA in `upstream.json`.
- Daily scheduled builds (04:17 UTC, Monday–Saturday) resolve upstream's default branch HEAD to an immutable 40-character SHA, then fetch and build that exact source revision. Sunday at 04:17 UTC performs the weekly security rebuild. Scheduled and manually dispatched builds pull fresh base images and bypass build cache, refreshing Python and OS dependencies. GitHub may delay schedules.
- Every build compiles the frontend, runs `pip check`, starts the image without network access, tests its dashboard, checks non-root/CPU-only operation, and checks persistence across restart.
- Trivy produces an advisory vulnerability report. Findings do **not** block publication; scanner failures and build/test failures do. Review the retained reports before adopting an image in a sensitive environment. A rebuild cannot fix vulnerabilities for which upstream has no patched dependency.
- Only passing trusted `main` builds publish. PRs never log in to GHCR or publish. The exact locally tested image is pushed; no untested second build is published.
- Tags are `latest` and `upstream-<12-character SHA>-build-<run ID>-<attempt>`. Source revision labels, packaging revision labels and the dependency inventory in `/opt/dependencies.txt` identify what was built. Each build's reports are retained for 30 days.
- Scheduled updates track upstream development HEAD automatically, not only releases. A failing update leaves the previously published `latest` intact. This is intentional automatic delivery, not a guarantee of application-level compatibility with every local model.
- Dependabot opens weekly updates for actions and base-image declarations. Actions are pinned to commit SHAs.

Schedules only run once the workflow is on the default branch; GitHub can disable schedules on inactive public repositories. Enable Actions and grant workflow package-write permission if organization policy restricts it. Monitor failed workflow notifications.

Portainer does not itself replace a running container when GHCR changes. Configure your own WUD trigger to redeploy this stack, or use Portainer's pull-and-redeploy option. No private WUD settings or credentials are supplied here. For controlled rollouts and rollback, set `IMAGE_TAG` to an immutable build tag (or pin an image digest) instead of `latest`, then redeploy. Restore the volume backup if upstream changed stored data incompatibly.

## Local build and validation

```sh
docker build --pull --platform linux/amd64 -t evalscope-test .
bash tests/smoke.sh evalscope-test
```

`UPSTREAM_REF` accepts a full source commit SHA only. Changing it is a build-time source selection, never a place for connection details. Node 24 compiles the UI; Python 3.11 runs the service. CPU PyTorch is installed from the CPU wheel index and constrained during dependency resolution. No CUDA runtime or GPU reservation is used. Runtime language-model inference goes to your external endpoint; no language-model weights are baked in.

The offline smoke test proves installation-free startup, static UI serving, CPU-only packages and writable persistent state. It does not prove a real inference request, tool loop, or every optional benchmark/document extension against your private server. Perform that deployment acceptance test using runtime-only configuration. Dataset downloads, legal-source retrieval and inference still require runtime networking.

## Upstream and licensing

Upstream source and its license notices are retained in the build. EvalScope is Apache-2.0 licensed. Third-party libraries and system packages retain their respective licenses. This packaging repository is independent of upstream and does not imply endorsement.

## EvalScope use

The React dashboard is served by Gunicorn on 9005 with one worker and eight threads. A single worker preserves upstream's in-process task registry. Results and caches live under `/data`. The `service` and `perf` extras are included; optional GPU, RAG, agent sandbox and benchmark-specific extras are not installed automatically at runtime.

For API evaluation, choose `openai_api` and supply the remote model and API URL in the dashboard, or use the CLI. The dashboard does not necessarily prefill values from environment variables. The CLI example expands deployment-only variables inside the running container:

```sh
docker compose exec evalscope sh -c 'evalscope eval --model "$OMLX_MODEL" --api-url "$OPENAI_API_BASE_URL" --api-key "$OPENAI_API_KEY" --eval-type openai_api --datasets gsm8k --limit 5 --work-dir /data/outputs'
```

Set `OMLX_MODEL` in the service environment for that CLI example. Credentials supplied through the dashboard can be saved in task configurations in the data volume; protect backups. Benchmark datasets are downloaded on demand. Review benchmark-specific requirements before running a benchmark beyond the included core/performance profile.
