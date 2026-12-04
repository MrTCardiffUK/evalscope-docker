# Evalscope Docker packaging

Dedicated Linux AMD64, CPU-only image for [modelscope/evalscope](https://github.com/modelscope/evalscope). This repository packages upstream source; it does not run an inference server. Python dependencies and compiled frontend assets are installed at build time. No private endpoint, model ID or credential is included in the image or build arguments.

## Portainer deployment

1. Wait for the first successful **Build, test and publish** run on `main`. The image is `ghcr.io/mrtcardiffuk/evalscope-docker:latest`.
2. Set the GHCR package visibility to public if anonymous pulls are wanted. A public source repository does not automatically make its package public. Alternatively configure a GHCR registry credential in Portainer with read-only package access.
3. Create a Docker Standalone stack in Portainer and paste `compose.yaml`. **No inference URL, API key or model ID is required to deploy or start the dashboard.** All variables in `.env.example` are optional.
4. In the dashboard, choose an OpenAI-compatible connection and enter the endpoint (including `/v1`), model ID and API key for each evaluation. Save connection presets to switch between oMLX or other compatible servers without redeploying. For an unauthenticated server, use a non-secret placeholder such as `EMPTY`.
5. Default binding is loopback. To reach it from your LAN, set `BIND_ADDRESS` to the NAS's LAN interface address. Browse to port **9005**. These upstream interfaces are not an authentication boundary; use a private network or an authenticated reverse proxy.

The stack uses a named `/data` volume, UID/GID 10001, a read-only image filesystem, writable `/tmp`, no added Linux capabilities, and a health check. New Docker named volumes inherit the image's ownership. If substituting a bind mount, pre-create it writable by UID/GID 10001. Back up `/data` before updates. This example targets standalone Docker Compose, not Swarm.

Environment credentials are runtime configuration and visible to Docker/Portainer administrators. Never put them in a Dockerfile, image build argument, repository secret intended for image baking, or screenshot of a stack. No custom GitHub secrets are required to build: publishing uses the short-lived `GITHUB_TOKEN`.

## Automatic source updates and security rebuilds

- Pull requests and pushes to `main` build the exact source SHA in `upstream.json`.
- Daily scheduled builds (04:17 UTC, Monday–Saturday) resolve upstream's default branch HEAD to an immutable 40-character SHA, then fetch and build that exact source revision. Sunday at 04:17 UTC performs the weekly security rebuild. Scheduled and manually dispatched builds pull fresh base images and bypass build cache, refreshing Python and OS dependencies. GitHub may delay schedules.
- Every build compiles the frontend, runs `pip check`, starts the image without network access, tests its dashboard with no inference settings, checks per-run configuration and mock HTTP request serialization, checks non-root/CPU-only operation, and checks persistence across restart.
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

The offline smoke test proves installation-free startup without inference settings, static UI serving, CPU-only packages and writable persistent state. It exercises the real evaluation request parser and verifies two independent endpoint/key/model configurations, subject selection, generation settings and separate judge HTTP serialization using a mock transport. It does not download datasets, run full benchmark scoring, or prove compatibility with your private inference server. Dataset downloads and real inference require runtime networking.

## Upstream and licensing

Upstream source and its license notices are retained in the build. EvalScope is Apache-2.0 licensed. Third-party libraries and system packages retain their respective licenses. This packaging repository is independent of upstream and does not imply endorsement.

## EvalScope use

The React dashboard is served by Gunicorn on 9005 with one worker and eight threads. A single worker preserves upstream's in-process task registry. Results and caches live under `/data`. The `service` and `perf` extras are included; optional GPU, RAG, agent sandbox and benchmark-specific extras are not installed automatically at runtime.

### Per-evaluation controls

The pinned upstream revision already supplies these controls; this image does not patch its UI or backend:

| Setting | Where to configure it |
| --- | --- |
| Server, credentials, tested model | Shared model connection panel; choose **OpenAI-compatible** for oMLX. Enter the exact server model ID and `/v1` URL. |
| Saved defaults | Save a connection preset and an evaluation template in the browser. Container environment variables do not prefill the UI. |
| Benchmark | Evaluation form's Datasets field, e.g. `gsm8k` or `mmlu`. |
| Subject/subset | More Parameters → Dataset Args JSON, e.g. `{"mmlu":{"subset_list":["abstract_algebra"]}}`. Names are benchmark-specific; there is no universal subject picker. |
| Generation | More Parameters includes Max Tokens, temperature, top-p, top-k, timeout, streaming, repeats, reasoning effort, reasoning tokens and enable-thinking. |
| Judge | More Parameters → Extra Config JSON, using the separate `judge` object below. There is no dedicated judge-model picker. |

Reasoning effort is passed through to the server; accepted values and whether it has an effect depend on the model/server. Reasoning tokens is intended for Anthropic; enable-thinking sends `extra_body.enable_thinking` for compatible implementations. Do not assume every oMLX model supports every displayed control. The UI also offers other protocols/local models, but this CPU API-focused image does not guarantee optional local/GPU/agent dependencies.

For a benchmark that supports LLM judging, enter this in **Extra Config**, replacing the example judge connection independently of the tested model:

```json
{
  "judge": {
    "strategy": "llm",
    "models": [{
      "model_id": "your-judge-model-id",
      "api_url": "http://judge-host.example:8000/v1",
      "api_key": "replace-at-run-time",
      "eval_type": "openai_api",
      "generation_config": {"max_tokens": 1024}
    }]
  }
}
```

A judge scores the tested model's answers; it is not the model under test. Judge applicability and scoring contracts depend on the benchmark. Leave judge configuration out for ordinary rule-scored runs. Extra Config accepts only upstream's supported top-level keys (`agent_config`, `judge`, `sandbox`, `generation_config`, `model_args`, `eval_config`); unknown keys are ignored. A `generation_config` object there **replaces**, rather than merges with, the generation form values, so include all desired settings in it.

Connection presets and templates are browser-local. Remembering a connection API key is opt-in, and changing the connection origin clears its key. Advanced Extra Config is not persisted/exported in saved templates, so re-enter judge configuration when needed. Treat browser storage, task outputs, logs and backups as sensitive.

### Optional CLI defaults

The legacy `OMLX_BASE_URL`, `OMLX_API_KEY` and `OMLX_MODEL` Portainer variables remain available as optional defaults for this explicit CLI invocation only. Compose maps the first two to `OPENAI_API_BASE_URL` and `OPENAI_API_KEY`. These are not dashboard defaults or mandatory service configuration; the upstream API takes connection values in each request.

```sh
docker compose exec evalscope sh -c 'evalscope eval --model "$OMLX_MODEL" --api-url "$OPENAI_API_BASE_URL" --api-key "${OPENAI_API_KEY:-EMPTY}" --eval-type openai_api --datasets gsm8k --limit 5 --work-dir /data/outputs'
```

Set the optional model and URL before using that command, or supply explicit CLI arguments per invocation. Use the dashboard for runs visible in its active-task registry. Benchmark datasets download on demand; benchmark-specific extras may require a custom image.

### Verified upstream source

Behavior above was checked at `e75dbf259525a1afbcc7da74114b22d23080767e`:

- [Startup and runtime config](https://github.com/modelscope/evalscope/blob/e75dbf259525a1afbcc7da74114b22d23080767e/evalscope/service/app.py)
- [UI connection and evaluation payloads](https://github.com/modelscope/evalscope/blob/e75dbf259525a1afbcc7da74114b22d23080767e/evalscope/web/src/components/tasks/taskConfig.ts)
- [Evaluation controls](https://github.com/modelscope/evalscope/blob/e75dbf259525a1afbcc7da74114b22d23080767e/evalscope/web/src/components/eval/EvalConfigForm.tsx)
- [Browser preset storage](https://github.com/modelscope/evalscope/blob/e75dbf259525a1afbcc7da74114b22d23080767e/evalscope/web/src/components/tasks/configStorage.ts)
- [Backend request validation](https://github.com/modelscope/evalscope/blob/e75dbf259525a1afbcc7da74114b22d23080767e/evalscope/service/blueprints/eval.py) and [typed judge configuration](https://github.com/modelscope/evalscope/blob/e75dbf259525a1afbcc7da74114b22d23080767e/evalscope/config.py)

Scheduled builds track newer upstream commits, so UI details can change; configuration integration checks gate publication.
