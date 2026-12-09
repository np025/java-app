# Java App with a Local Kubernetes AI Agent

This repository contains a small Spring Boot application and a Kubernetes
troubleshooting agent. The agent watches a Kubernetes namespace, displays pod
health in a local web page, and uses a locally running Ollama model to explain
detected problems and suggest fixes.

## Components

- **Spring Boot app** — Java 21 service with a health endpoint at
  `/actuator/health`.
- **Kubernetes AI agent** — Python script that watches pods and prints
  Ollama-generated diagnoses in the terminal.
- **Kubernetes AI web dashboard** — Flask page that displays pod status and
  AI findings. It reads pod, event, and log information from Kubernetes; it
  does not apply fixes automatically.
- **Ollama** — local model server. The dashboard and agent default to the
  `llama3.2` model.

## Requirements

- Java 21 and Maven
- Docker Desktop with Kubernetes enabled, or another local Kubernetes cluster
- `kubectl` configured to access that cluster
- [Ollama](https://ollama.com/) installed on the laptop

## Run the Spring Boot app

From the repository root:

```powershell
mvn spring-boot:run
```

Open [http://localhost:8080](http://localhost:8080) to see the app, or
[http://localhost:8080/actuator/health](http://localhost:8080/actuator/health)
to check its health. Run the tests with:

```powershell
mvn test
```

## Run the app in local Kubernetes

The local Kubernetes deployment expects an image tagged `demo-app:local`.
Build that image from the repository root, create the namespace, and apply the
deployment and service:

```powershell
docker build -f Dockerfile.local -t demo-app:local .
kubectl create namespace demo --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s-local/deployment.yaml
kubectl apply -f k8s-local/service.yaml
kubectl rollout status deployment/demo-app -n demo
```

The app's service is internal to the cluster. To open it locally, forward a
local port:

```powershell
kubectl port-forward -n demo service/demo-app 8080:80
```

Then visit [http://localhost:8080](http://localhost:8080).

## Run the local Ollama-powered dashboard

Download the model used by the agent and check that Ollama has it:

```powershell
ollama pull llama3.2
ollama list
```

Ensure Ollama is running and reachable from Docker Desktop Kubernetes at
`http://host.docker.internal:11434`. If the dashboard cannot reach Ollama,
check Ollama's listen address and your laptop firewall; only expose the Ollama
port to trusted local traffic.

Build and deploy the dashboard from the repository root:

```powershell
docker build -t ai-agent-web:local ./ai-agent-web
kubectl create namespace demo --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f ai-agent-web/k8s.yaml
kubectl rollout status deployment/ai-agent-web -n ai-agent-web
```

Forward the dashboard service to port `8081`:

```powershell
kubectl port-forward -n ai-agent-web service/ai-agent-web 8081:80
```

Open [http://localhost:8081](http://localhost:8081). The page refreshes
automatically, displays pod phase/readiness/restarts, and scans for issues
every 30 seconds. When it finds an issue, it sends Kubernetes context to the
local Ollama model and displays its root cause, evidence, suggested fix, and
prevention advice.

The dashboard uses the `ai-agent-web` namespace for its own pod and the `demo`
namespace for the application pods it monitors. Its Kubernetes role is
read-only.

### Dashboard screenshot

The dashboard shows pod health and the AI-generated findings, including
troubleshooting suggestions:

![Kubernetes AI Agent dashboard showing pod status and an AI finding](ai-agent-web/dashboard-screenshot.png)

## Troubleshooting: `Pending` / `ErrImagePull`

In the local dashboard test, a pod in namespace `demo` was `Pending` and had
`ErrImagePull`. The pod events showed Kubernetes could not find or pull the
configured image (`demo-app:doesnotexist`). The dashboard's AI finding
identified the image name/tag mismatch as the cause.

Check the image and recent events:

```powershell
kubectl get pods -n demo
kubectl describe pod <pod-name> -n demo
kubectl get events -n demo --sort-by=.lastTimestamp
```

For the local setup in this repository, build the image tag expected by
`k8s-local/deployment.yaml` and re-apply the manifest:

```powershell
docker build -f Dockerfile.local -t demo-app:local .
kubectl apply -f k8s-local/deployment.yaml
kubectl rollout status deployment/demo-app -n demo
```

If the deployment currently has the wrong image, update it to the built tag:

```powershell
kubectl set image deployment/demo-app demo-app=demo-app:local -n demo
kubectl rollout status deployment/demo-app -n demo
```

The local manifest uses `imagePullPolicy: IfNotPresent`, so a matching image
must be available to the local Kubernetes nodes. For a remote cluster, push the
image to a registry the nodes can access and configure the deployment with
that registry image (and credentials if the registry is private). Verify the
image name and tag before deploying.

## Repository layout

```text
src/                 Spring Boot application and tests
ai-agent/            Terminal-based Kubernetes watcher
ai-agent-web/        Flask dashboard, container definition, and Kubernetes YAML
k8s-local/           Local demo-app deployment and service
Dockerfile.local     Docker image build for the local demo app
```
