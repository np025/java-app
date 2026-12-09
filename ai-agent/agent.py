import os, time
import requests
from kubernetes import client, config

NAMESPACE = os.getenv("NAMESPACE", "demo")
MODEL = os.getenv("MODEL", "llama3.2")
INTERVAL = 30

config.load_kube_config()
v1 = client.CoreV1Api()
already_reported = set()

BAD_WAITING = {"CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull",
               "CreateContainerConfigError", "RunContainerError"}

def find_issues(pod):
    issues = []
    if pod.status.phase == "Pending":
        issues.append("Pending")
    for cs in pod.status.container_statuses or []:
        w = cs.state.waiting
        t = cs.last_state.terminated
        if w and w.reason in BAD_WAITING:
            issues.append(w.reason)
        if t and t.reason == "OOMKilled":
            issues.append("OOMKilled")
        if cs.state.running and not cs.ready:
            issues.append("RunningButNotReady")
    return issues

def collect_context(pod):
    name = pod.metadata.name
    events = v1.list_namespaced_event(
        NAMESPACE, field_selector=f"involvedObject.name={name}").items
    ev = "\n".join(f"{e.type} {e.reason}: {e.message}" for e in events[-8:])
    try:
        logs = v1.read_namespaced_pod_log(name, NAMESPACE, tail_lines=25, previous=True)
    except Exception:
        try:
            logs = v1.read_namespaced_pod_log(name, NAMESPACE, tail_lines=25)
        except Exception as e:
            logs = f"(no logs: {e})"
    c = pod.spec.containers[0]
    cs = pod.status.container_statuses[0] if pod.status.container_statuses else None
    last = cs.last_state.terminated if cs else None
    return (f"Pod: {name}\nImage: {c.image}\n"
            f"Resource limits: {c.resources.limits}\n"
            f"Restarts: {cs.restart_count if cs else 0}\n"
            f"Last termination: reason={last.reason if last else None} exit_code={last.exit_code if last else None}\n\n"
            f"EVENTS:\n{ev}\n\nLOGS:\n{logs}")

def analyze(issues, context):
    prompt = f"""You are a Kubernetes SRE assistant. A Spring Boot app runs on a local
Docker Desktop cluster. Detected issues: {issues}

{context}

Reply briefly with:
1. ROOT CAUSE (1-2 lines)
2. EVIDENCE (what in the events/logs shows this)
3. FIX (exact kubectl commands)
4. PREVENTION (1 line)"""
    r = requests.post("http://localhost:11434/api/chat", json={
        "model": MODEL,
        "stream": False,
        "messages": [{"role": "user", "content": prompt}],
    }, timeout=300)
    r.raise_for_status()
    return r.json()["message"]["content"]

print(f"Watching namespace '{NAMESPACE}' every {INTERVAL}s using {MODEL} ... Ctrl+C to stop")
while True:
    for pod in v1.list_namespaced_pod(NAMESPACE).items:
        issues = find_issues(pod)
        if not issues:
            continue
        key = (pod.metadata.name, tuple(issues))
        if key in already_reported:
            continue
        already_reported.add(key)
        print(f"\n{'='*60}\n[{time.strftime('%H:%M:%S')}] {pod.metadata.name}: {issues}\n{'='*60}")
        print(analyze(issues, collect_context(pod)))
    time.sleep(INTERVAL)