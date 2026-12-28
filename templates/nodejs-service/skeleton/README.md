# ${{ values.name }}

${{ values.description }}

## Overview

This is a Node.js Express microservice following the Fawkes Golden Path. It includes:

- ✅ REST API with health, ready, and info endpoints
- ✅ Prometheus metrics
- ✅ Container image built with Cloud Native Buildpacks
- ✅ Kubernetes manifests
- ✅ CI/CD pipeline via Tekton
- ✅ Unit tests with Jest and BDD tests with Cucumber
- ✅ Security scanning with SonarQube and Trivy

## Prerequisites

- Node.js 20 LTS
- npm
- Docker and the `pack` CLI (only to build the image locally)
- kubectl (for deployment)

## Local Development

### Install

```bash
npm install
```

### Run

```bash
# Run in development mode with auto-reload
npm run dev

# Or run in production mode
npm start
```

The service will start on `http://localhost:3000`

### Test

```bash
# Run unit tests
npm test

# Run tests in watch mode
npm run test:watch

# Run BDD tests
npm run test:bdd

# Lint code
npm run lint
npm run lint:fix
```

## API Endpoints

- `GET /` - Root endpoint with service info
- `GET /health` - Health check endpoint
- `GET /ready` - Readiness check endpoint
- `GET /info` - Service information
- `GET /metrics` - Prometheus metrics

## Container Image

The golden path builds the image with Cloud Native Buildpacks (Paketo), so the service has no Dockerfile.
The buildpacks start the service from the `start` script in `package.json`.

### Build Image

```bash
pack build ${{ values.name }}:dev \
  --builder paketobuildpacks/ubuntu-noble-builder:0.0.255 \
  --env BP_NODE_VERSION='24.*'
```

### Run Container

```bash
docker run -p 3000:3000 ${{ values.name }}:dev
```

## Deployment

This service is deployed via GitOps using ArgoCD.

### Deploy to Kubernetes

```bash
# Apply manifests
kubectl apply -f k8s/

# Check deployment status
kubectl get deployment ${{ values.name }}
kubectl get pods -l app=${{ values.name }}
```

### Argo CD

Argo CD runs this service as two apps, one per environment: `${{ (values.repoUrl | parseRepoUrl).repo }}-staging` and `${{ (values.repoUrl | parseRepoUrl).repo }}-prod`.

```bash
# Check status
argocd app get ${{ (values.repoUrl | parseRepoUrl).repo }}-staging
argocd app get ${{ (values.repoUrl | parseRepoUrl).repo }}-prod
```

## Monitoring

- **Metrics**: the `${{ values.name }}` dashboard in your platform's Grafana
- **Logs**: Grafana's Explore view, with the Loki data source
- **Traces**: Grafana's Explore view, with the Tempo data source
- **Health**: `/health` on the host your platform's deployment configuration gives this service

## CI/CD Pipeline

The Tekton golden-path pipeline runs on every commit to `main`:

1. **Build**: Install dependencies
2. **Test**: Run unit and BDD tests
3. **Scan**: SonarQube SAST and Trivy container scan
4. **Package**: Build the image with Cloud Native Buildpacks
5. **Publish**: Push to Harbor registry
5. **Promote**: Open a PR against the GitOps repo

## Project Structure

```
.
├── src/
│   └── index.js            # Main application
├── tests/
│   ├── unit/
│   │   └── index.test.js   # Unit tests
│   └── bdd/
│       ├── features/
│       │   └── health.feature
│       └── step_definitions/
│           └── health_steps.js
├── k8s/
│   ├── deployment.yaml
│   ├── service.yaml
│   └── ingress.yaml
├── tekton-pipeline.yaml
├── package.json
├── jest.config.js
└── catalog-info.yaml
```

## Support

- **Mattermost**: #platform-support
- **Documentation**: the Fawkes documentation in your platform's Backstage
- **Issues**: https://github.com/paruff/fawkes/issues
