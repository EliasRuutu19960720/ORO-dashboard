import httpx
import json

# search extrinsic functions related to neuron registration on sn15
r = httpx.get(
    "https://api.taomarketcap.com/internal/v1/extrinsics/",
    params={"subnet": 15, "limit": 50, "success": True},
    timeout=60,
)
data = r.json()
funcs = {}
for row in data.get("results", []):
    for call in row.get("calls") or []:
        fn = call.get("function") or call.get("name") or ""
        funcs[fn] = funcs.get(fn, 0) + 1
print("top functions", sorted(funcs.items(), key=lambda x: -x[1])[:30])

# try hotkey filter
hk = "5EF9gD3SXHCwpd2bx3SFYQbDL9ptEQFRUEu4jmXJm7VUYLU"
for p in [
    {"subnet": 15, "hotkey": hk, "limit": 5},
    {"subnet": 15, "from_hotkey": hk, "limit": 5},
    {"subnet": 15, "signer_hotkey": hk, "limit": 5},
]:
    r2 = httpx.get("https://api.taomarketcap.com/internal/v1/extrinsics/", params=p, timeout=30)
    print("params", p, "status", r2.status_code, "count", len(r2.json().get("results", [])) if r2.status_code == 200 else 0)
    if r2.status_code == 200 and r2.json().get("results"):
        print(json.dumps(r2.json()["results"][0], indent=2)[:600])
