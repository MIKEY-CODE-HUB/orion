"""Shared M7/M10 HTTPS egress boundary for public research."""

import hashlib
import http.client
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit

TEXT_TYPES = frozenset({"text/html", "text/plain", "text/markdown", "application/xhtml+xml"})
TRANSITION_NETWORKS = tuple(ipaddress.ip_network(text) for text in (
    "::/96", "::ffff:0:0/96", "64:ff9b::/96", "64:ff9b:1::/48", "2001::/32", "2002::/16",
))
SECRET_PARAMETER = re.compile(
    r"(?:^|[?&;])[^=&;]*(?:password|passwd|secret|token|cookie|authorization|credential|"
    r"api[-_]?key|signature|session|jwt|x-amz-|x-goog-)[^=&;]*=", re.IGNORECASE,
)


class ResearchBlocked(ValueError):
    def __init__(self, reason):
        super().__init__(f"SECURITY_VIOLATION: {reason}")
        self.reason = reason


class ResearchUnavailable(RuntimeError):
    def __init__(self, reason):
        super().__init__(f"BLOCKED_PROVIDER_UNAVAILABLE: {reason}")
        self.reason = reason


@dataclass
class NetworkUsage:
    requests: int = 0
    redirects: int = 0
    bytes_read: int = 0


@dataclass(frozen=True)
class PublicPage:
    url: str
    text: str
    content_type: str
    sha256: str
    last_modified: str | None


def is_safe_public_ip(ip):
    return (
        ip.is_global and not ip.is_multicast and not ip.is_reserved
        and not (ip.version == 6 and ip.is_site_local)
        and not any(ip in network for network in TRANSITION_NETWORKS)
    )


class PinnedIPHTTPSConnection(http.client.HTTPSConnection):
    """Connect to the validated numeric address and use the original hostname for TLS."""

    def __init__(self, pinned_ip, target_hostname, port=443, timeout=5.0, context=None):
        context = context if context is not None else ssl.create_default_context()
        super().__init__(host=target_hostname, port=port, timeout=timeout, context=context)
        self.pinned_ip = pinned_ip

    def connect(self):
        raw_sock = socket.create_connection((self.pinned_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw_sock, server_hostname=self.host)
        except BaseException:
            raw_sock.close()
            raise


def public_https_url(url):
    if not url or len(url) > 2048 or any(char.isspace() or ord(char) < 32 for char in url) or "\\" in url:
        raise ResearchBlocked("malformed URL")
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").rstrip(".").encode("idna").decode("ascii")
        port = parsed.port
    except (ValueError, UnicodeError):
        raise ResearchBlocked("malformed URL") from None
    if parsed.scheme != "https":
        raise ResearchBlocked("Only https:// scheme is permitted")
    if not hostname or parsed.username is not None or parsed.password is not None:
        raise ResearchBlocked("invalid or credential-bearing hostname")
    if port not in (None, 443):
        raise ResearchBlocked("nonstandard HTTPS port")
    if (
        hostname in {"localhost", "metadata.google.internal", "instance-data"}
        or hostname.endswith((".localhost", ".local", ".internal", ".home.arpa"))
        or "." not in hostname and ":" not in hostname
    ):
        raise ResearchBlocked("local or metadata hostname")
    if SECRET_PARAMETER.search(unquote(parsed.query)):
        raise ResearchBlocked("credential-like URL parameters")
    if "%" in hostname:
        raise ResearchBlocked("invalid hostname")
    try:
        literal = ipaddress.ip_address(hostname)
    except ValueError:
        if not re.fullmatch(r"[a-z0-9.-]{1,253}", hostname):
            raise ResearchBlocked("invalid hostname") from None
    else:
        if not is_safe_public_ip(literal):
            raise ResearchBlocked("literal IP is not a public global address")
    netloc = f"[{hostname}]" if ":" in hostname else hostname
    if any(not re.fullmatch(r"[A-Za-z0-9._~!$&'()*+,;=:@/?%-]*", part)
           for part in (parsed.path, parsed.query)):
        raise ResearchBlocked("URL path and query must be percent-encoded")
    return urlunsplit(("https", netloc, parsed.path or "/", parsed.query, ""))


def _pin(hostname):
    try:
        addresses = socket.getaddrinfo(hostname, 443, socket.AF_UNSPEC, socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(info[4][0]) for info in addresses]
    except (OSError, ValueError):
        raise ResearchUnavailable("dns_failed") from None
    if not ips:
        raise ResearchUnavailable("dns_no_addresses")
    if any(not is_safe_public_ip(ip) for ip in ips):
        raise ResearchBlocked("resolved IP is not a public global address")
    return str(min(ips, key=lambda ip: ip.version))


def fetch_public_https(url, *, timeout=4, max_redirects=2, max_bytes=256 * 1024,
                       accepted_types=TEXT_TYPES, usage=None):
    """Return the final verified URL and the bounded uncompressed response."""
    usage = usage if usage is not None else NetworkUsage()
    for hop in range(max_redirects + 1):
        url = public_https_url(url)
        parsed = urlsplit(url)
        pinned_ip = _pin(parsed.hostname)
        connection = PinnedIPHTTPSConnection(pinned_ip, parsed.hostname, timeout=timeout)
        path = parsed.path + ("?" + parsed.query if parsed.query else "")
        try:
            usage.requests += 1
            connection.request("GET", path, headers={
                "User-Agent": "ORION-Research/1.0",
                "Accept": ", ".join(sorted(accepted_types)),
                "Accept-Encoding": "identity",
                "Connection": "close",
            })
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location or hop == max_redirects:
                    raise ResearchBlocked("redirect limit or invalid redirect")
                url = urljoin(url, location)
                usage.redirects += 1
                continue
            if response.status != 200:
                raise ResearchUnavailable(f"http_{response.status}")
            content_type = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type not in accepted_types:
                raise ResearchBlocked("unsupported content type")
            if (response.getheader("Content-Encoding") or "identity").strip().lower() != "identity":
                raise ResearchBlocked("encoded response is unsupported")
            length = response.getheader("Content-Length")
            if length and (not length.isascii() or not length.isdigit() or len(length) > 10 or int(length) > max_bytes):
                raise ResearchBlocked("response exceeds byte limit")
            body = bytearray()
            while True:
                chunk = response.read(min(65536, max_bytes + 1 - len(body)))
                if not chunk:
                    break
                usage.bytes_read += len(chunk)
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise ResearchBlocked("response exceeds byte limit")
            if length and len(body) != int(length):
                raise ResearchUnavailable("incomplete_response")
            return PublicPage(url, body.decode("utf-8", errors="replace"), content_type,
                              hashlib.sha256(body).hexdigest(), response.getheader("Last-Modified"))
        except ssl.SSLError:
            raise ResearchUnavailable("tls_failed") from None
        except TimeoutError:
            raise ResearchUnavailable("socket_timeout") from None
        except (OSError, http.client.HTTPException, UnicodeError):
            raise ResearchUnavailable("connection_failed") from None
        finally:
            connection.close()
