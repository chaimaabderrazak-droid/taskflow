# TaskFlow - Task Management REST API

A small task-management backend built with FastAPI. The application is intentionally simple:
the goal of the project is to practice DevOps end to end (version control, CI/CD, containers,
Kubernetes, observability and security).

- **Repository:** https://github.com/chaimaabderrazak-droid/taskflow
- **Docker image:** `chaima129/taskflow` on Docker Hub (tags: `latest`, `1.0.0`, and one tag per commit SHA)

## Architecture

```text
 Developer --git push--> GitHub (Issues, branches, Pull Requests)
                              |
                              v
                GitHub Actions: test -> SAST (Semgrep) -> build image -> deploy (Kind)
                                                              |
                                                              v
                                                         Docker Hub
                                                              | pull
                    +-----------------------------------------+-----------------+
                    v                                                           v
        Docker Compose (local)                                      Minikube (local demo)
        api + Prometheus + Grafana                                  Deployment, Service, ConfigMap

 The API exposes /tasks, /health and /metrics/. It writes JSON logs and emits OpenTelemetry traces.
```

## Project structure

```text
app/                 API code: main.py, models.py, observability.py (90 lines in total)
tests/               Pytest tests
k8s/                 Kubernetes manifests (ConfigMap, Deployment, Service)
monitoring/          Prometheus configuration and Grafana provisioning + dashboard
reports/             SAST (Semgrep) and DAST (OWASP ZAP) reports
.github/workflows/   CI/CD pipeline
Dockerfile, docker-compose.yml
```

## Setup and local run

Requirements: Python 3.13, Git. Docker Desktop and Minikube are needed for the later sections.

```bash
git clone https://github.com/chaimaabderrazak-droid/taskflow.git
cd taskflow
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1      Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Interactive documentation (Swagger UI): http://127.0.0.1:8000/docs

Run the tests:

```bash
pytest -v
```

## API

| Method | Path | Description |
|---|---|---|
| POST | `/tasks` | Create a task (201) |
| GET | `/tasks` | List all tasks |
| GET | `/tasks/{id}` | Get one task (404 if unknown) |
| PUT | `/tasks/{id}` | Replace the task fields |
| PATCH | `/tasks/{id}/complete` | Mark a task as completed |
| DELETE | `/tasks/{id}` | Delete a task (204) |
| GET | `/health` | Health check |
| GET | `/metrics/` | Prometheus metrics |

A task has: `id`, `title` (1-100 characters), `description` (up to 500), `completed`, `created_at`.
Invalid input returns 422.

Examples (curl):

```bash
curl -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d '{"title":"Learn DevOps"}'
curl http://localhost:8000/tasks
curl -X PATCH http://localhost:8000/tasks/1/complete
curl -X DELETE http://localhost:8000/tasks/1
```

PowerShell:

```powershell
Invoke-RestMethod -Method Post http://localhost:8000/tasks -ContentType "application/json" -Body '{"title":"Learn DevOps"}'
```


## Docker

```bash
docker compose up --build -d     # API on :8000, Prometheus on :9090, Grafana on :3000
docker compose ps
docker compose down
```

Run only the published image:

```bash
docker run -p 8000:8000 chaima129/taskflow:latest
```

The image uses `python:3.13-slim`, runs as a non-root user and has a `HEALTHCHECK` on `/health`.
`-p 8000:8000` maps *host port : container port*. Grafana's password defaults to `admin` for local use only;
set the `GRAFANA_PASSWORD` environment variable to change it.

## CI/CD (GitHub Actions)

Workflow: `.github/workflows/ci-cd.yml`, triggered on pull requests and on pushes to `main`.

| Job | What it does |
|---|---|
| `test` | Installs dependencies, checks syntax, runs Pytest |
| `sast` | Runs Semgrep on `app/` and uploads the JSON report as an artifact |
| `build` | Builds the Docker image; on `main` it also logs in and pushes it to Docker Hub (tags `latest` and the commit SHA) |
| `deploy` | Creates a temporary Kind cluster, applies `k8s/`, deploys the exact SHA image and runs a smoke test on `/health` |

The Docker Hub access token is stored as the GitHub secret `DOCKERHUB_TOKEN`; no credential is in the repository.

**Limitation:** a GitHub-hosted runner cannot reach a Minikube cluster on a personal computer. The pipeline therefore
deploys to a temporary Kind cluster inside the runner. The same image is deployed to Minikube manually (see below).

## Observability

- **Metrics:** `http_requests_total`, `http_errors_total` and `http_request_duration_seconds` (histogram) at `/metrics/`,
  scraped by Prometheus every 5 seconds. A Grafana dashboard ("TaskFlow API") shows request rate, average and p95
  response time and errors.
- **Logs:** one JSON line per request (time, level, method, path, status, duration, trace ID). Responses with
  status 400 or higher are logged at `ERROR` level.
- **Tracing:** OpenTelemetry instruments FastAPI and prints spans to the console. The `trace_id` is repeated in the
  JSON log so that a log line can be matched with its trace.

Open Prometheus at http://localhost:9090 and Grafana at http://localhost:3000.

## Security

| Check | Tool | Result |
|---|---|---|
| SAST | Semgrep (`p/python`, `p/owasp-top-ten`), run in CI | 0 findings (`reports/semgrep.json`) |
| DAST | OWASP ZAP API scan against the running API | First scan: 2 low warnings (missing `X-Content-Type-Options` and `Cross-Origin-Resource-Policy` headers). After adding the headers: 0 warnings, 120 passed rules |

Reports: `reports/zap-report-before.html` and `reports/zap-report.html`.
A scan without findings does not prove the application is secure: it only covers what the rules can detect.

Run the DAST scan yourself (the API must be running on port 8000):

```bash
docker run --rm -v "$PWD/reports:/zap/wrk:rw" -t ghcr.io/zaproxy/zaproxy:stable zap-api-scan.py \
  -t http://host.docker.internal:8000/openapi.json -f openapi -r zap-report.html -J zap-report.json -I
```

## Kubernetes (Minikube)

```bash
minikube start --driver=docker
kubectl apply -f k8s/
kubectl rollout status deployment/taskflow
kubectl get pods,deployments,services
kubectl port-forward service/taskflow 18080:80     # then open http://localhost:18080/health
kubectl logs deployment/taskflow --tail 20
```

The manifests define a ConfigMap (`UVICORN_LOG_LEVEL`), a Deployment (1 replica, readiness and liveness probes on
`/health`, resource requests and limits) and a NodePort Service. If port 18080 is refused on Windows, pick another
local port.

## Workflow

- Tasks are tracked as GitHub Issues, and each one was implemented on its own branch and Pull Request (`Closes #N`).
- One peer review exchange was done with a classmate: comments received on this repository and comments given on
  their Pull Request.

## Limitations

- Tasks are stored in memory: they are lost when the application restarts, and for the same reason the API must run
  as a single instance (one Kubernetes replica).
- There is no authentication, by design.
- A real deployment would add a database, HTTPS and authentication.
