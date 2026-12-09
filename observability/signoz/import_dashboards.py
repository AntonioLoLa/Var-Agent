"""Import the dashboards in observability/signoz/dashboards/ into the local SigNoz.

Usage: `make signoz-dashboard`. Standard library only; replaces a dashboard with the same title.
"""

import json
import os
import sys
import urllib.request
from pathlib import Path

URL = os.environ.get("SIGNOZ_URL", "http://localhost:8085")
EMAIL = os.environ.get("SIGNOZ_ADMIN_EMAIL", "admin@var-agent.dev")
PASSWORD = os.environ.get("SIGNOZ_ADMIN_PASSWORD", "VarAgent-Dev-2026!")


def call(method: str, path: str, body: dict | None = None, token: str | None = None) -> dict:
    request = urllib.request.Request(
        URL + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"}
        | ({"Authorization": f"Bearer {token}"} if token else {}),
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read() or b"{}")


def main() -> None:
    org = call("GET", f"/api/v2/sessions/context?email={EMAIL}")["data"]["orgs"][0]["id"]
    login = {"email": EMAIL, "password": PASSWORD, "orgId": org}
    token = call("POST", "/api/v2/sessions/email_password", login)["data"]["accessToken"]

    existing = {d["data"]["title"]: d["id"] for d in call("GET", "/api/v1/dashboards", token=token)["data"]}
    for path in sorted(Path(__file__).parent.glob("dashboards/*.json")):
        dashboard = json.loads(path.read_text())
        if (old := existing.get(dashboard["title"])) is not None:
            call("DELETE", f"/api/v1/dashboards/{old}", token=token)
        created = call("POST", "/api/v1/dashboards", dashboard, token=token)["data"]
        print(f"{dashboard['title']}: {URL}/dashboard/{created['id']}")


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        sys.exit(f"SigNoz is not reachable at {URL} ({exc}); run `make up` first")
