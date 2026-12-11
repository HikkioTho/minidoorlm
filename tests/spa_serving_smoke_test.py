"""The API serves the built React app in production. Checks: pages and
deep links get index.html with a strict Content-Security-Policy, assets are
served, API paths are never swallowed, and path tricks can't read files
outside the build folder. Uses a temporary fake build."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

import backend_api  # noqa: E402


def main():
    original = backend_api.FRONTEND_DIST
    with tempfile.TemporaryDirectory() as tmp:
        dist = Path(tmp) / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<!doctype html><title>OpenDoor app</title>", encoding="utf-8")
        (dist / "assets" / "app-123.js").write_text("console.log(1)", encoding="utf-8")
        (Path(tmp) / "secret.txt").write_text("outside the build", encoding="utf-8")
        backend_api.FRONTEND_DIST = dist

        try:
            client = TestClient(backend_api.app)

            home = client.get("/")
            assert home.status_code == 200 and "OpenDoor app" in home.text
            csp = home.headers["content-security-policy"]
            assert "default-src 'self'" in csp and "connect-src 'self'" in csp
            assert home.headers["cache-control"] == "no-store"

            assert "OpenDoor app" in client.get("/profile").text, "Deep links load the app."

            asset = client.get("/assets/app-123.js")
            assert asset.status_code == 200 and "immutable" in asset.headers["cache-control"]

            assert client.get("/api/does-not-exist").status_code == 404
            assert client.get("/api/health").json()["ok"] is True
            assert "OpenDoor Lab" in client.get("/chat").text
            assert "Privacy" in client.get("/privacy").text

            for trick in ("/../secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt"):
                assert "outside the build" not in client.get(trick).text, trick
        finally:
            backend_api.FRONTEND_DIST = original

    print("spa serving smoke test passed")


if __name__ == "__main__":
    main()
