"""Public demo mode (CRM_PUBLIC_DEMO=1), for the copy that runs on the internet.

Anyone can open it and switch to any user, so it must not reach other servers: webhooks are
off (nobody can make the server call a URL they choose), and without CRM_SMTP_HOST every
e-mail stays in the demo database. The customer portal then shows the sign-in link on screen.
"""

from __future__ import annotations

import os

WEBHOOKS_OFF = (
    "Vo verejnom deme sú webhooky vypnuté, aby server neposielal dáta na cudzie adresy. "
    "Lokálne cez docker compose fungujú aj s n8n."
)


def public_demo() -> bool:
    return os.environ.get("CRM_PUBLIC_DEMO") == "1"
