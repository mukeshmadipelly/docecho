"""Synthetic test helpers. Only use these with a temporary library."""
from secrets import token_urlsafe

from docecho.accounts import set_password


def sign_in(client, root, name="employee", *, reset=False):
    password = token_urlsafe(24)
    set_password(root, name, password, reset=reset)
    url = client.base_url.join("/api/login")
    result = client.post(str(url), json={"name":name,"password":password}).raise_for_status()
    client.headers["Authorization"] = "Bearer " + result.json()["token"]
