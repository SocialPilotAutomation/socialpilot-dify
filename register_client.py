"""One-time helper: register a Dify OAuth client with SocialPilot (dynamic client registration, RFC 7591).

Not part of the plugin package. Run it once, with the Redirect URI that Dify shows in
Tools > SocialPilot > OAuth client settings:

    python3 register_client.py "https://<your-dify>/console/api/oauth/plugin/<plugin-id>/socialpilot/socialpilot/callback"

It prints a client_id and client_secret. Paste both into Dify's OAuth client settings.
The secret is shown only here, so store it somewhere safe.
If you run SocialPilot's server yourself you can instead create the client in your identity
provider, with the same redirect URI, grant types authorization_code + refresh_token,
scopes "openid email" and a client secret.
"""

import json
import sys

import requests

REGISTER_URL = "https://mcp.socialpilot.co/oauth2/register"


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].startswith("https://"):
        print(__doc__)
        return 2
    payload = {
        "client_name": "Dify SocialPilot plugin",
        "redirect_uris": [sys.argv[1]],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": "client_secret_basic",
        "scope": "openid email",
    }
    resp = requests.post(REGISTER_URL, json=payload, timeout=30)
    if resp.status_code >= 400:
        print(f"Registration failed: HTTP {resp.status_code}\n{resp.text[:1000]}")
        return 1
    body = resp.json()
    print(json.dumps({k: body.get(k) for k in ("client_id", "client_secret", "redirect_uris", "scope")}, indent=2))
    if not body.get("client_secret"):
        print("\nSocialPilot issued no client secret. This plugin needs one: ask for a confidential client.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
