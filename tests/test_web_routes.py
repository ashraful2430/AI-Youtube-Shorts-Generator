"""V61 Gate A: security checks for the new /app and /legacy routes added to studio.py.
Exercises the real built web/dist against a real HTTP server; writes nothing new."""
import sys
import tempfile
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio

assert studio.APP_INDEX.is_file(), "web/dist/index.html must exist (run `npm run build` in web/) before this test"
asset_dir = studio.APP_DIR / "assets"
real_js = next(p for p in asset_dir.iterdir() if p.suffix == ".js")

assert (studio.MEMES_ROOT / "manifest.json").is_file(), "assets/memes/manifest.json must exist before this test"
real_overlay = next((studio.MEMES_ROOT / "overlays").glob("*.svg"))
real_overlay_url = "/memes/overlays/" + real_overlay.name

with tempfile.TemporaryDirectory() as temp:
    studio.ROOT = Path(temp)
    studio.RUNS = studio.ROOT / "work" / "runs"
    with studio.ThreadingHTTPServer((studio.HOST, 0), studio.Handler) as server:
        studio.PORT = server.server_port
        base = f"http://{studio.HOST}:{studio.PORT}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(base + "/") as res:
                assert res.status == 200
                csp = res.headers.get("Content-Security-Policy")
                assert "script-src 'self';" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0]

            with urlopen(base + "/legacy") as res:
                assert res.status == 200
                csp = res.headers.get("Content-Security-Policy")
                assert "unsafe-inline" in csp.split("script-src")[1].split(";")[0]

            with urlopen(base + f"/app/assets/{real_js.name}") as res:
                assert res.status == 200
                assert "javascript" in (res.headers.get("Content-Type") or "")
                assert res.headers.get("X-Content-Type-Options") == "nosniff"

            with urlopen(base + "/api/memes") as res:
                assert res.status == 200
                import json
                payload = json.loads(res.read())
                assert len(payload["assets"]) >= 229, "meme manifest looks truncated"

            with urlopen(base + real_overlay_url) as res:
                assert res.status == 200
                assert "svg" in (res.headers.get("Content-Type") or "")
                assert res.headers.get("X-Content-Type-Options") == "nosniff"

            blocked = [
                "/app/assets/..%2f..%2fstudio.py",
                "/app/assets/..%5cstudio.py",
                "/app/assets/x.py",
                "/app/assets/" + real_js.name + "/../../studio.py",
                "/memes/..%2f..%2fstudio.py",
                "/memes/..%5c..%5cstudio.py",
                "/memes/collect_assets.py",
                "/memes/" + real_overlay.name + "/../../studio.py",
            ]
            for path in blocked:
                try:
                    urlopen(base + path)
                    raise AssertionError(f"{path} unexpectedly allowed")
                except HTTPError as e:
                    assert e.code == 404, f"{path} -> {e.code}, expected 404"

            for path in ("/", f"/app/assets/{real_js.name}", "/legacy"):
                try:
                    urlopen(Request(base + path, headers={"Host": "foreign.example"}))
                    raise AssertionError(f"{path} with foreign Host unexpectedly allowed")
                except HTTPError as e:
                    assert e.code == 403
                try:
                    urlopen(Request(base + path, headers={"Origin": "http://evil.example"}))
                    raise AssertionError(f"{path} with foreign Origin unexpectedly allowed")
                except HTTPError as e:
                    assert e.code == 403
        finally:
            server.shutdown()
            thread.join()

print("web route checks passed (/, /legacy, /app/assets, /memes, traversal, nosniff, CSP, host/origin)")
