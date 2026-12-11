"""Read back approved Pages bytes and confirm the deployed commit."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from public_gate import ORIGIN, GateError, approval, digest, require, validate_markup

REPO = "https://api.github.com/repos/simon770617/simon770617.github.io"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url):
    return Request(url, headers={
        "User-Agent": "Play-and-Care-Release-Verification", "Cache-Control": "no-cache",
        "Accept-Encoding": "identity",
    })


def get(url):
    with urlopen(request(url), timeout=12) as response:
        return response.geturl(), response.status, response.headers, response.read()


def online_file(item):
    name, expected = item
    url = f"{ORIGIN}/{name.removesuffix('index.html')}"
    final, status, headers, data = get(url)
    require(final == url and status == 200 and digest(data) == expected, "online file differs")
    if name.endswith(".pdf"):
        require(headers.get_content_type() == "application/pdf", "online PDF content type differs")
    if name not in {"404.html", "journal/index.html", "en/journal/index.html"} and name.endswith(".html"):
        require("noindex" not in headers.get("X-Robots-Tag", "").casefold(), "public page excluded by HTTP header")
    return name, data


def status_only(url, status, output_url=None, checksum=None):
    try:
        with build_opener(NoRedirect()).open(request(url), timeout=12) as response:
            require(response.status == status, "online response status differs")
    except HTTPError as response:
        with response:
            require(response.code == status, "online response status differs")
            if output_url:
                require(response.headers.get("Location") == output_url, "canonical redirect differs")
            if checksum:
                require(digest(response.read()) == checksum, "online error page differs")


def verify_release(commit, manifest, seal, *, grace=4):
    require(re.fullmatch(r"[0-9a-f]{40}", commit) is not None, "commit must be a full SHA")
    approved, _ = approval(manifest, seal)
    files = approved["files"]
    verify = [(n, h) for n, h in files.items() if n not in {"CNAME", ".nojekyll"}]
    for attempt in range(1, grace + 1):
        try:
            remote = json.loads(get(REPO + "/git/ref/heads/main")[3])["object"]["sha"]
            require(commit == remote, "authorized commit is not current main")
            releases = json.loads(get(REPO + "/deployments?environment=github-pages&per_page=1")[3])
            require(releases and releases[0]["sha"] == commit, "latest Pages deployment differs")
            release_id = releases[0]["id"]
            statuses = json.loads(get(f"{REPO}/deployments/{release_id}/statuses")[3])
            require(statuses and statuses[0]["state"] == "success", "Pages deploy not yet successful")
            with ThreadPoolExecutor(max_workers=8) as pool:
                online = dict(pool.map(online_file, verify))
            validate_markup(online | {"CNAME": b"yunchungtang.com\n", ".nojekyll": b""})
            status_only("http://yunchungtang.com/", 301, ORIGIN + "/")
            status_only(ORIGIN + "/play-care-release-verify-missing/", 404, checksum=files["404.html"])
            return {"status": "success", "verified_at": datetime.now(timezone.utc).isoformat(),
                    "commit": commit, "deployment_id": release_id, "attempt": attempt, "approval_sha256": seal,
                    "https_files_matched": len(online), "pdfs": approved["cv_sha256"], "http_redirect": 301, "custom_404": 404}
        except (GateError, URLError, TimeoutError) as exc:
            if attempt == grace:
                raise GateError("deployed commit or public bytes did not verify within the retry limit") from exc
            time.sleep(12)
    raise GateError("no verification attempts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("approval_sha256")
    args = parser.parse_args()
    try:
        print(json.dumps(verify_release(args.commit, args.manifest, args.approval_sha256), indent=2))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Online verification stopped: {exc if type(exc) is GateError else type(exc).__name__}\n")

# Non-deploying CI rehearsal.
