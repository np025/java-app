import os, time, threading
import requests
from flask import Flask, render_template_string
from kubernetes import client, config

NAMESPACE = os.getenv("NAMESPACE", "demo")
MODEL = os.getenv("MODEL", "llama3.2")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://host.docker.internal:11434")
INTERVAL = 30

try:
    config.load_incluster_config()
except config.ConfigException:
    config.load_kube_config()
v1 = client.CoreV1Api()

findings, seen, status = [], set(), {"last_scan": "never", "error": ""}
BAD = {"CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull",
       "CreateContainerConfigError", "RunContainerError"}

def find_issues(pod):
    issues = []
    if pod.status.phase == "Pending":
        issues.append("Pending")
    for cs in pod.status.container_statuses or []:
        w, t = cs.state.waiting, cs.last_state.terminated
        if w and w.reason in BAD:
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
    return (f"Pod: {name}\nImage: {c.image}\nResource limits: {c.resources.limits}\n"
            f"Restarts: {cs.restart_count if cs else 0}\n"
            f"Last termination: reason={last.reason if last else None} "
            f"exit_code={last.exit_code if last else None}\n\nEVENTS:\n{ev}\n\nLOGS:\n{logs}")

def analyze(issues, context):
    prompt = f"""You are a Kubernetes SRE assistant. A Spring Boot app runs on a local
Docker Desktop cluster. Detected issues: {issues}

{context}

Reply briefly with:
1. ROOT CAUSE (1-2 lines)
2. EVIDENCE
3. FIX (exact kubectl commands)
4. PREVENTION (1 line)"""
    r = requests.post(f"{OLLAMA_URL}/api/chat", json={
        "model": MODEL, "stream": False,
        "messages": [{"role": "user", "content": prompt}]}, timeout=300)
    r.raise_for_status()
    return r.json()["message"]["content"]

def scan_loop():
    while True:
        try:
            for pod in v1.list_namespaced_pod(NAMESPACE).items:
                issues = find_issues(pod)
                name = pod.metadata.name
                if not issues:
                    seen.difference_update({k for k in seen if k[0] == name})
                    continue
                key = (name, tuple(issues))
                if key in seen:
                    continue
                seen.add(key)
                item = {"time": time.strftime("%H:%M:%S"), "pod": name,
                        "issues": ", ".join(issues), "analysis": "Analyzing..."}
                findings.insert(0, item)
                del findings[20:]
                try:
                    item["analysis"] = analyze(issues, collect_context(pod))
                except Exception as e:
                    item["analysis"] = f"AI call failed: {e}"
            status["error"] = ""
        except Exception as e:
            status["error"] = str(e)
        status["last_scan"] = time.strftime("%H:%M:%S")
        time.sleep(INTERVAL)

app = Flask(__name__)

PAGE = """<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=15>
<title>K8s AI Agent</title>
<style>body{font-family:system-ui;max-width:960px;margin:2rem auto;padding:0 1rem}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:6px 10px;text-align:left}
.bad{background:#fde2e2}.ok{background:#e3f6e3}
pre{white-space:pre-wrap;background:#f5f5f5;padding:10px;border-radius:6px}</style>
<h1>Kubernetes AI Agent</h1>
<p>Namespace: <b>{{ns}}</b> | Model: <b>{{model}}</b> | Last scan: {{s.last_scan}}
{% if s.error %}<br><span style=color:red>Error: {{s.error}}</span>{% endif %}</p>
<h2>Pods</h2>
<table><tr><th>Pod</th><th>Phase</th><th>Ready</th><th>Restarts</th></tr>
{% for p in pods %}<tr class="{{ 'ok' if p.ready else 'bad' }}"><td>{{p.name}}</td>
<td>{{p.phase}}</td><td>{{p.ready}}</td><td>{{p.restarts}}</td></tr>{% endfor %}</table>
<h2>AI findings</h2>
{% if not f %}<p>No issues detected.</p>{% endif %}
{% for i in f %}<h3>[{{i.time}}] {{i.pod}} — {{i.issues}}</h3><pre>{{i.analysis}}</pre>{% endfor %}"""

@app.route("/")
def index():
    pods = []
    for p in v1.list_namespaced_pod(NAMESPACE).items:
        cs = p.status.container_statuses or []
        pods.append({"name": p.metadata.name, "phase": p.status.phase,
                     "ready": bool(cs) and all(c.ready for c in cs),
                     "restarts": sum(c.restart_count for c in cs)})
    return render_template_string(PAGE, ns=NAMESPACE, model=MODEL,
                                  s=status, pods=pods, f=findings)

if __name__ == "__main__":
    threading.Thread(target=scan_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=8000)