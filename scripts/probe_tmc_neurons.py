import json

import httpx

r = httpx.get(
    "https://api.taomarketcap.com/internal/v1/subnets/neurons/15",
    headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
    timeout=60,
)
print("status", r.status_code, "len", len(r.content))
if r.status_code == 200 and r.content:
    data = r.json()
    print("count", len(data))
    print(json.dumps(data[0], indent=2))

# registration ranking / removed
for path in [
    "/internal/v1/subnets/15/deregistration-ranking",
    "/internal/v1/subnets/deregistration-ranking/15",
    "/internal/v1/subnets/15/registrations",
    "/internal/v1/subnets/neurons/deregistered/15",
]:
    url = "https://api.taomarketcap.com" + path
    try:
        res = httpx.get(url, timeout=20, headers={"Accept": "application/json"})
        print(path, res.status_code, res.text[:150])
    except Exception as exc:
        print(path, exc)
