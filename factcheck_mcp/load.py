"""Get source texts from the caller, from public web pages or from files under one allowed folder."""
from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import urllib.request
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit

import certifi

from . import __version__

MAX_BYTES = 5_000_000
TIMEOUT = 20
root: Path | None = None  # set by --root; without it no file is ever read


class NotAllowed(ValueError):
    pass


def _public(url: str) -> None:
    """Refuse anything but public web addresses, so a page cannot steer the server into a private network."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NotAllowed(f"only http and https addresses are read: {url}")
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))
    except (OSError, UnicodeError):
        raise ValueError(f"host not found: {parts.hostname}") from None
    if any(not ipaddress.ip_address(info[4][0].split("%")[0]).is_global for info in found):
        raise NotAllowed(f"not a public address: {parts.hostname}")


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _text(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<(br|/p|/div|/li|/h\d|/blockquote|/tr)\b[^>]*>", "\n", page)
    return unescape(re.sub(r"<[^>]+>", " ", page))


def from_url(url: str) -> str:
    _public(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": f"factcheck-mcp/{__version__} (+https://github.com/Paulneumanndev/factcheck-mcp)"})
    tls = urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where()))
    with urllib.request.build_opener(_Redirects, tls).open(req, timeout=TIMEOUT) as r:
        kind = r.headers.get_content_type()
        if not (kind.startswith("text/") or kind in ("application/xhtml+xml", "application/json", "application/xml")):
            raise ValueError(f"cannot read {kind} as text: {url}")
        data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"larger than {MAX_BYTES} bytes: {url}")
        text = data.decode(r.headers.get_content_charset() or "utf-8", errors="replace")
    return _text(text) if "html" in kind else text


def from_file(name: str) -> str:
    if root is None:
        raise NotAllowed("reading files is off; start the server with --root FOLDER to allow it")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise NotAllowed(f"outside the allowed folder: {name}")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"larger than {MAX_BYTES} bytes: {name}")
    text = path.read_text(encoding="utf-8", errors="replace")
    return _text(text) if path.suffix.lower() in (".html", ".htm") else text


def load(ref: str) -> str:
    return from_url(ref) if ref.startswith(("http://", "https://")) else from_file(ref)
