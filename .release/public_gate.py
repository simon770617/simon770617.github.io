"""Validate an approved static Pages tree and optionally stage only its approved bytes."""
import argparse
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

ORIGIN = "https://yunchungtang.com"
SITE_SECTIONS = ("", "profile/", "research/", "publications/", "projects/", "teaching/", "engagement/", "cv/")
ROUTES = {"/" + lang + section for lang in ("", "en/") for section in SITE_SECTIONS}
JOURNALS = {"/journal/": "/profile/", "/en/journal/": "/en/profile/"}
CONTROLS = {
    ".github/workflows/play-care-check.yml", ".github/workflows/play-care-deploy.yml",
    ".release/approval.json", ".release/public_gate.py", ".release/verify_live.py",
}
FORMATS = {".html", ".css", ".js", ".xml", ".txt", ".webp", ".woff2", ".pdf"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
SENSITIVE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|AKIA[A-Z0-9]{16})\b"
    r"|(?:file:///|/Users/[^/\s<>]+/|[A-Z]:\\Users\\|[\w-]+\.synology\.me)"
    r"|(?<![\w-])(?:\+886[\s-]*9|09)[\d ()-]{8,13}(?![\w-])"
    r"|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
    re.I,
)
TEXT_FORMATS = {".html", ".css", ".js", ".xml", ".txt"}
CONTACT_FRAGMENT = '<a class="home-contact-email" href="mailto:Simon770617@gmail.com">Simon770617@gmail.com</a>'
CONTACT_PAGES = {"index.html", "en/index.html"}


class GateError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise GateError(reason)


def digest(data):
    return sha256(data).hexdigest()


def path_is_safe(name):
    path = PurePosixPath(name)
    return (name == path.as_posix() and not path.is_absolute()
            and all(p not in {".", ".."} and not p.startswith(".") for p in path.parts)
            and re.fullmatch(r"[A-Za-z0-9_./-]+", name) is not None)


def approval(file, expected=None):
    require(file.is_file() and not file.is_symlink(), "approval missing or linked")
    raw = file.read_bytes()
    require(expected is None or digest(raw) == expected, "approval digest differs from authorization")
    approved = json.loads(raw, object_pairs_hook=unique_object)
    require(set(approved) == {"format", "site", "files", "cv_sha256", "deployment_eligible"} and
            approved["format"] == 1 and approved["site"] == ORIGIN
            and type(approved["deployment_eligible"]) is bool, "invalid approval schema")
    files = approved["files"]
    require(type(files) is dict and all(
        isinstance(k, str) and isinstance(v, str) and HEX.fullmatch(v)
        and (k in {"CNAME", ".nojekyll"} or (path_is_safe(k) and PurePosixPath(k).suffix in FORMATS))
        for k, v in files.items()
    ), "invalid approval path, extension or checksum")
    require(set(approved["cv_sha256"]) == {k for k in files if k.endswith(".pdf")}
            and "files/yun-chung-tang-cv.pdf" in approved["cv_sha256"]
            and all(files[k] == v for k, v in approved["cv_sha256"].items()), "PDF approval missing or inconsistent")
    return approved, digest(raw)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate approval key")
        result[key] = value
    return result


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.feed(text)
        self.close()
        self.ids = {attrs["id"] for _, attrs in self.tags if "id" in attrs}

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: v or "" for k, v in attrs}))

    def get(self, tag, **attrs):
        return [a for t, a in self.tags if t == tag and all(a.get(k) == v for k, v in attrs.items())]


def site_path(route):
    return route.lstrip("/") + "index.html"


def language_routes(route):
    zh = route if not route.startswith("/en/") else "/" + route[4:]
    return {"zh-TW": ORIGIN + zh, "en": ORIGIN + "/en" + zh}


def validate_markup(blobs):
    required = {"CNAME", ".nojekyll", "404.html", "robots.txt", "sitemap.xml"}
    require(required <= blobs.keys() and blobs["CNAME"].decode().strip() == urlsplit(ORIGIN).hostname,
            "required site entry or custom domain missing")
    expected_pages = {site_path(route) for route in ROUTES | JOURNALS.keys()} | {"404.html"}
    pages = {name: Page(data.decode()) for name, data in blobs.items() if name.endswith(".html")}
    require(set(pages) == expected_pages, "public page list differs from approved architecture")
    for route in sorted(ROUTES):
        page = pages[site_path(route)]
        description = page.get("meta", name="description")
        require(len(page.get("title")) == len(page.get("h1")) == len(description) == 1
                and description[0].get("content", "").strip()
                and page.get("html")[0].get("lang") == ("en-US" if route.startswith("/en/") else "zh-TW"),
                "missing page title, heading, description or language")
        require(page.get("link", rel="canonical") == [{"rel": "canonical", "href": ORIGIN + route}],
                "canonical mismatch")
        alternates = page.get("link", rel="alternate")
        require(len(alternates) == 2 and {a.get("hreflang"): a.get("href") for a in alternates} == language_routes(route),
                "alternate language mismatch")
        robots = page.get("meta", name="robots")
        require(len(robots) == 1 and "noindex" not in robots[0].get("content", "").lower(),
                "public page is not indexable")
    for route, target in JOURNALS.items():
        page = pages[site_path(route)]
        require(page.get("meta", name="robots")[0].get("content", "").startswith("noindex")
                and page.get("meta", **{"http-equiv": "refresh"})[0].get("content") == f"0; url={target}",
                "legacy redirect or noindex missing")
    require(pages["404.html"].get("meta", name="robots")[0].get("content", "").startswith("noindex"),
            "404 noindex missing")
    require(blobs["robots.txt"].decode().splitlines() == ["User-agent: *", "Disallow:", "Sitemap: " + ORIGIN + "/sitemap.xml"],
            "robots rules changed")
    root = ET.fromstring(blobs["sitemap.xml"])
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "h": "http://www.w3.org/1999/xhtml"}
    urls = root.findall("s:url", ns)
    require(len(urls) == len(ROUTES), "sitemap count mismatch")
    for item in urls:
        loc = item.findtext("s:loc", namespaces=ns) or ""
        route = loc.removeprefix(ORIGIN)
        require(loc == ORIGIN + route and route in ROUTES, "invalid sitemap URL")
        links = item.findall("h:link", ns)
        require(len(links) == 2 and {a.get("hreflang"): a.get("href") for a in links} == language_routes(route),
                "sitemap alternate mismatch")
    require({node.findtext("s:loc", namespaces=ns) for node in urls} == {ORIGIN + r for r in ROUTES}, "duplicate sitemap URL")
    for name, page in pages.items():
        for tag, attrs in page.tags:
            values = [attrs[k] for k in ("href", "src") if attrs.get(k)]
            for key in ("srcset", "imagesrcset"):
                values.extend(v.split()[0] for v in attrs.get(key, "").split(",") if v.strip())
            for value in values:
                part = urlsplit(value)
                local = (not part.scheme and not part.netloc) or part.netloc == urlsplit(ORIGIN).netloc
                require(not (tag in {"img", "script", "iframe", "link"} and
                             (part.scheme == "http" or value.startswith("//"))), "insecure subresource")
                if not local:
                    continue
                path = unquote(part.path)
                require(not path or (path.startswith("/") and "\\" not in path and
                                     all(x not in {".", ".."} for x in path.split("/"))), "unsafe local URL")
                target = name if not path else site_path(path) if path.endswith("/") else path.lstrip("/")
                require(target in blobs, "missing local link")
                require(not part.fragment or target not in pages or unquote(part.fragment) in pages[target].ids,
                        "broken local fragment")


def check(root, allowed, repository=False, stage=None):
    require(root.is_dir() and not root.is_symlink(), "candidate root missing or linked")
    expected = allowed["files"]
    blobs = {}
    extra_dirs = {str(PurePosixPath(p).parent) for p in list(expected) + (list(CONTROLS) if repository else [])}
    extra_dirs |= {str(parent) for p in tuple(extra_dirs) for parent in PurePosixPath(p).parents}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if repository and (name == ".git" or name.startswith(".git/")):
            continue
        require(not path.is_symlink(), "symbolic link in candidate")
        if path.is_dir():
            require(name in extra_dirs, "unexpected directory")
            continue
        require(path.is_file() and path.stat().st_nlink == 1, "non-regular or hard-linked file")
        if repository and name in CONTROLS:
            continue
        require(name in expected, "file absent from the approved allowlist")
        data = path.read_bytes()
        require(digest(data) == expected[name], "candidate file SHA-256 mismatch")
        if PurePosixPath(name).suffix in TEXT_FORMATS:
            text = data.decode()
            if name in CONTACT_PAGES:
                text = text.replace(CONTACT_FRAGMENT, "", 1)
            require(not SENSITIVE.search(text) and not SENSITIVE.search(unescape(text)),
                    "possible private data in public text")
        if name in allowed["cv_sha256"]:
            require(data.startswith(b"%PDF-") and digest(data) == allowed["cv_sha256"][name], "PDF failed approved hash")
        blobs[name] = data
    require(blobs.keys() == expected.keys(), "approved file missing")
    validate_markup(blobs)
    if stage is not None:
        stage.mkdir(parents=True, exist_ok=False)
        for name, data in blobs.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    return len(blobs)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("site", type=Path)
    cli.add_argument("approval", type=Path)
    cli.add_argument("--approval-sha")
    cli.add_argument("--repository", action="store_true")
    cli.add_argument("--require-release", action="store_true")
    cli.add_argument("--stage", type=Path)
    args = cli.parse_args()
    try:
        approved, seal = approval(args.approval, args.approval_sha)
        if args.require_release:
            require(args.approval_sha is not None and approved["deployment_eligible"], "approval is not eligible for deployment")
        print(f"PASS: {check(args.site, approved, args.repository, args.stage)} public files; approval {seal}")
    except (ValueError, OSError, KeyError, IndexError, TypeError, ET.ParseError) as exc:
        cli.exit(1, f"Public gate rejected: {exc if type(exc) is GateError else type(exc).__name__}\n")


if __name__ == "__main__":
    main()
