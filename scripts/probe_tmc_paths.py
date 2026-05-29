import httpx

prefixes = [
    "subnet-registrations",
    "subnet_registrations",
    "registrations-list",
    "registrations_list",
    "neuron-registration-events",
    "neuron_registration_events",
    "registration-events",
    "deregistration-events",
    "neuron-deregistrations",
    "removed-neurons",
    "to-be-removed",
]
for name in prefixes:
    for fmt in [
        f"/internal/v1/subnets/{name}/?netuid=15",
        f"/internal/v1/subnets/15/{name}/",
        f"/internal/v1/subnets/{name}/15/",
    ]:
        url = "https://api.taomarketcap.com" + fmt
        r = httpx.get(url, follow_redirects=True, timeout=15)
        if r.status_code == 200 and r.content and r.content[:1] == b"{":
            print("HIT", fmt, r.text[:200])
        elif r.status_code not in (301, 404):
            print(fmt, r.status_code, r.text[:80])
