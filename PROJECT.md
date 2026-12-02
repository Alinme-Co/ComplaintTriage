# Pharmaceutical complaint triage

## 1. General Information

| Field | Value |
| --- | --- |
| Project name | Jev pharmaceutical complaint triage |
| GitHub repo | [Alinme-Co/ComplaintTriage](https://github.com/Alinme-Co/ComplaintTriage) |
| Maintainer | Sepehr Radmard (sepehrr80@gmail.com) |
| Backup maintainer | N/A |
| Criticality | Low for the synthetic-data demo |
| Tech stack | Python 3.12.13, Python standard library, HTML and JavaScript, Docker Swarm |

The demo classifies pharmaceutical product complaints from text and photos. OpenRouter decision models suggest categories and deterministic rules route the results for human QA review. Use synthetic complaints and the bundled sample photos.

## 2. Relations to Other Services

This is one stateless service.

| Service | Direction | Protocol | Purpose |
| --- | --- | --- | --- |
| Browser | Calls Jev | HTTPS through Dokploy ingress | Load the demo and submit synthetic complaints |
| OpenRouter | Called by Jev | HTTPS | Return typed decision-model answers |

## 3. Branching and Environments

| Environment | Branch | Auto-deploy |
| --- | --- | --- |
| Stage | `stage` | Planned after Dokploy configuration |
| Production | `main` | Planned after Dokploy configuration and production approval |

Use reviewed PRs into `stage` and from `stage` into `main`. The initial rollout uses `stage` for container CI and `main` for Dokploy. Verify a deployed stage environment before future promotions when one is available. Tag the first verified production release `v0.1.0` and use semantic versioning for subsequent releases.

## 4. Domains and Networking

| Item | Stage | Production |
| --- | --- | --- |
| Domain | Platform-assigned stage hostname pending | Platform-assigned production hostname pending |
| Path prefix | `/` | `/` |
| Container port | `8080` | `8080` |
| Protocol | HTTPS at ingress, HTTP to the container | HTTPS at ingress, HTTP to the container |
| Access | Internal demo | Internal demo |
| Health check | `GET /healthz` | `GET /healthz` |

Keep the host port unpublished. Require authenticated or private-network ingress before enabling demo access. The app shares one key across all requests, including requests that fall back to a paid model.

## 5. Docker

| Item | Value |
| --- | --- |
| Dockerfile path | [`./Dockerfile`](./Dockerfile) |
| Compose file path | N/A. Use one Dokploy Dockerfile Application. |
| Base image | `python:3.12.13-slim-bookworm` |
| Runs as non-root | UID and GID `10001` |
| Healthcheck defined | Yes, local `GET /healthz` |
| Persistent volumes | N/A |

The build runs offline tests in an intermediate stage. The runtime includes only the server, classifier, demo page, and photos. `SIGTERM` closes the listener and drains active handlers within the Swarm stop grace period. Allow 30 seconds. A model call that runs longer may be interrupted.

## 6. Resources

| Service | Environment | CPU reservation | CPU limit | Memory reservation | Memory limit | Replicas |
| --- | --- | --- | --- | --- | --- | --- |
| Jev | Stage | 0.25 | 1.0 | 128 MiB | 512 MiB | 1 |
| Jev | Production | 0.25 | 1.0 | 128 MiB | 512 MiB | 1 |

Enter `250000000` and `1000000000` in Dokploy for CPU reservation and limit, and `134217728` and `536870912` for memory. These are starting allocations. Each replica accepts four concurrent classifications and returns `503` for additional requests. Measure concurrent photo submissions on stage before promotion. [Dokploy resource settings](https://docs.dokploy.com/docs/core/applications/advanced#resources)

## 7. Third-Party Services

| Service | Type / version | Stage | Production | Size / notes |
| --- | --- | --- | --- | --- |
| OpenRouter | HTTPS API, `/api/alpha/decisions` | Dedicated stage key | Dedicated production key | Set a spend limit per key. Complaint text and photos go to the selected provider. |
| Google Fonts | Optional browser font stylesheet | Public Sans | Public Sans | System fonts render if the stylesheet is unavailable. |

Databases, caches, object storage, queues, and application data backups are N/A. Before updating an existing production deployment, back up its Dokploy settings securely and record its active commit and image reference for rollback.

## 8. Observability

Alloy receiver usage requested in both environments:

- [ ] Metrics
- [x] Logs
- [ ] Traces

| Item | Value |
| --- | --- |
| Instrumentation | Container stdout collection via Alloy |
| Metrics endpoint | N/A |
| Log format | JSON startup, HTTP status and upstream error type. Request inputs are omitted. |

| Who | What | Environment |
| --- | --- | --- |
| Sepehr Radmard (sepehrr80@gmail.com) | Deployment and container logs | Stage and production |

## 9. Configuration and Secrets

| Variable | Required | Secret | Description |
| --- | --- | --- | --- |
| `OPENROUTER_API_KEY` | Yes | Yes | Set at runtime in Dokploy. Use a separate key per environment. |
| `HOST` | No | No | Defaults to `0.0.0.0` in Docker and `127.0.0.1` when started locally. |
| `PORT` | No | No | Defaults to `8080` in Docker and `8765` locally. Keep the Dokploy container port in sync if changed. |

See [`.env.example`](./.env.example) for the variable names and container defaults.

## 10. Operations

- **Migrations and scheduled jobs** are N/A.
- **Deploy** with a Dokploy Application for each environment. Connect the GitHub repository, select its environment branch, and set the build type to Dockerfile with `./Dockerfile` and context `.`. Set the runtime key, replica count and resources above. Route the assigned HTTPS hostname to `/` on port `8080` and restrict access at ingress. [Dokploy Dockerfile build settings](https://docs.dokploy.com/docs/core/applications/build-type)
- **Verify** using `/healthz`, the demo at `/`, and one synthetic complaint through `/api/classify`. Check container logs and measure CPU and memory under representative stage traffic. The health check tests the local HTTP server. The synthetic complaint checks the upstream key and model separately.
- **Rollback** to the previous known-good image or rebuild the previous reviewed commit using its matching Dokploy configuration. Restore backed-up deployment settings if needed. There is no application state to restore.
- **Known limitations** include a 6 MB raw-photo target, upstream rate limits, and routing benchmarks based on 40 synthetic complaints. The demo is for human-reviewed QA practice with synthetic data.
- **Runbook** for startup failures is to check the runtime key, container port, and service logs. For classification failures, check OpenRouter connectivity, model availability, and the environment key's limits. See the [README](./README.md) for local verification.

## 11. Checklist

- [x] Dockerfile uses a pinned base, non-root user, and health check.
- [x] Resource reservations and limits are documented for each environment.
- [ ] Assigned stage and production hostnames are confirmed. Container port `8080` is documented.
- [x] Third-party services and observability needs are declared.
- [x] `.env.example` contains variable names and safe defaults.
- [ ] Branch protection is enabled for `stage` and `main`.
- [ ] Platform review and live Dokploy smoke test are complete.
