"""BE-AC-07: a Viewer calling any write endpoint receives FORBIDDEN.

The routes are read from the app itself, so a write endpoint added later is covered
without touching this test.
"""
import re
import uuid

PUBLIC = {"/api/v1/auth/register", "/api/v1/auth/login", "/api/v1/auth/refresh",
          "/api/v1/auth/accept-invite"}
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def write_routes(app) -> list[tuple[str, str]]:
    found = []
    for path, operations in app.openapi()["paths"].items():
        if not path.startswith("/api/v1") or path in PUBLIC:
            continue
        for method in sorted(m.upper() for m in operations if m.upper() in WRITE_METHODS):
            found.append((method, re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)))
    return found


async def test_be_ac_07_viewer_gets_forbidden_on_every_write_endpoint(app, client,
                                                                      viewer_headers):
    # Arrange
    routes = write_routes(app)

    # Act
    responses = {(m, p): await client.request(m, p, json={}, headers=viewer_headers)
                 for m, p in routes}

    # Assert
    assert len(routes) >= 20  # sanity: the app's write endpoints were found
    wrong = {k: (r.status_code, r.text[:80]) for k, r in responses.items()
             if r.status_code != 403 or r.json()["error"]["code"] != "FORBIDDEN"}
    assert wrong == {}
