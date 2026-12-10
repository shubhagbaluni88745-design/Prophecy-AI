import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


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
            parsed = urlparse(url)
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            self._respect_rate_limit()
            with httpx.Client(timeout=6.0, follow_redirects=True) as client:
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
        last_exc: Optional[Exception] = None
        req_headers = {"User-Agent": "ProphecyAI-RealEstateIntelligence/1.0 (+research)"}
        if headers:
            req_headers.update(headers)
        for attempt in range(self.max_retries + 1):
            try:
                self._respect_rate_limit()
                with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                    resp = client.get(url, params=params, headers=req_headers)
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
