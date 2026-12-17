import ipaddress
import socket
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal", "169.254.169.254"}


def validate_external_url(url: str) -> str:
    """
    SSRF guard for outbound connector requests.
    Allows only http/https public endpoints and blocks loopback, link-local,
    RFC1918 private networks, and internal cluster hostnames.
    """
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Unsupported or invalid external URL scheme: {url!r}")

    host = parsed.hostname.lower().rstrip(".")
    if host in BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError(f"Blocked internal/restricted host in URL: {host!r}")

    try:
        addr = ipaddress.ip_address(host)
        if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_reserved:
            raise ValueError(f"Blocked private/non-routable IP in URL: {host}")
    except ValueError as exc:
        if "Blocked" in str(exc):
            raise
        # Hostname rather than literal IP: verify DNS resolution does not map to private/loopback space
        try:
            infos = socket.getaddrinfo(host, None)
            for _, _, _, _, sockaddr in infos:
                ip_str = sockaddr[0]
                addr = ipaddress.ip_address(ip_str)
                if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_reserved:
                    raise ValueError(f"Host {host!r} resolves to non-routable IP {ip_str}")
        except socket.gaierror:
            # Unresolvable DNS in offline environments will fail safely during HTTP request
            pass
    return url


@dataclass
class ConnectorResult:
    source_slug: str
    connection_status: str  # connected | auth_required | adapter_only | unreachable | error
    records: List[Dict[str, Any]] = field(default_factory=list)
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseConnector(ABC):
    slug: str = "base"
    name: str = "Base Connector"
    category: str = "general"
    base_url: str = ""
    auth_required: bool = False
    license_notes: str = ""
    rate_limit_seconds: float = 1.0
    max_retries: int = 2

    def __init__(self) -> None:
        self._last_request_ts: float = 0.0

    def _respect_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < self.rate_limit_seconds:
            time.sleep(self.rate_limit_seconds - elapsed)
        self._last_request_ts = time.monotonic()

    def check_robots_allowed(self, url: str, user_agent: str = "ProphecyAIBot/1.0") -> bool:
        try:
            validate_external_url(url)
            parsed = urlparse(url)
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            self._respect_rate_limit()
            with httpx.Client(timeout=6.0, follow_redirects=False) as client:
                resp = client.get(robots_url, headers={"User-Agent": user_agent})
                if resp.status_code >= 400:
                    return True
                rp = RobotFileParser()
                rp.parse(resp.text.splitlines())
                return rp.can_fetch(user_agent, url)
        except Exception:
            return False

    def http_get_with_retry(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 10.0,
    ) -> httpx.Response:
        validate_external_url(url)
        last_exc: Optional[Exception] = None
        req_headers = {"User-Agent": "ProphecyAI-RealEstateIntelligence/1.0 (+research)"}
        if headers:
            req_headers.update(headers)
        for attempt in range(self.max_retries + 1):
            try:
                self._respect_rate_limit()
                with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                    resp = client.get(url, params=params, headers=req_headers)
                    if resp.status_code == 429 and attempt < self.max_retries:
                        retry_after = resp.headers.get("Retry-After", "1")
                        wait_sec = min(5.0, float(retry_after)) if retry_after.isdigit() else 1.0 * (2**attempt)
                        time.sleep(wait_sec)
                        continue
                    resp.raise_for_status()
                    return resp
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2**attempt))
        raise RuntimeError(f"GET {url} failed after retries: {last_exc}")

    @abstractmethod
    def check_health(self) -> ConnectorResult:
        """Check connectivity / configuration honestly without fabricating status."""

    @abstractmethod
    def fetch(self) -> ConnectorResult:
        """Fetch records or report honest integration requirement/failure."""
