# ${{ values.name }}

${{ values.description }}

## Development

### Prerequisites

- Python 3.12+
- Docker and the `pack` CLI (only to build the image locally)
- kubectl

### Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run locally
uvicorn app.main:app --reload --port ${{ values.port }}

# Run tests
pytest tests/ -v

# Lint (the same checks platform/apps/tekton/golden-path-pipeline.yaml runs)
ruff check app/ tests/
ruff format --check app/ tests/
```

### API Documentation

Once running, visit:

- Swagger UI: http://localhost:${{ values.port }}/docs
- ReDoc: http://localhost:${{ values.port }}/redoc

## Deployment

This service is deployed via GitOps using Argo CD. Push to the main branch to trigger deployment.
Argo CD runs it as two apps, one per environment: `${{ (values.repoUrl | parseRepoUrl).repo }}-staging` and
`${{ (values.repoUrl | parseRepoUrl).repo }}-prod`.

```bash
# Check deployment status
argocd app get ${{ (values.repoUrl | parseRepoUrl).repo }}-staging
argocd app get ${{ (values.repoUrl | parseRepoUrl).repo }}-prod
```

## Monitoring

- Metrics: the `${{ values.name }}` dashboard in your platform's Grafana
- Logs: Grafana's Explore view, with the Loki data source
- Traces: Grafana's Explore view, with the Tempo data source
