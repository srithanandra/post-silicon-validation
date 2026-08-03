"""Quick smoke test for the PSV API."""
import json
import urllib.request

for path in ("/api/health", "/api/project", "/api/peripherals", "/api/reports", "/api/device"):
    r = urllib.request.urlopen(f"http://127.0.0.1:8000{path}")
    print(f"GET {path} -> {r.status}")

req = urllib.request.Request(
    "http://127.0.0.1:8000/api/validate",
    data=json.dumps({"mock": True, "peripheral_id": "identification"}).encode(),
    headers={"Content-Type": "application/json"},
    method="POST",
)
r = urllib.request.urlopen(req)
data = json.loads(r.read())
print("POST /api/validate ->", data["summary"])
