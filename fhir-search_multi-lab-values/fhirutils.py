"""Generic helpers shared by the FHIR tools in this directory.

Everything that talks to a FHIR server lives in `FhirClient`. Functions that only work on plain
Python data (Bundles as dicts, lists, counters) are module-level functions.

Usage in a notebook:

    from fhirutils import FhirClient
    client = FhirClient.from_environment_file(dry_run=True)
    for bundle in client.iterate_bundle_pages("Patient?_count=100"):
        ...
"""

import json
import logging
import os
import ssl
import time
from typing import Generator, Iterator
from urllib.parse import parse_qs, urlparse

import requests
from dotenv import dotenv_values
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib3.util.ssl_ import create_urllib3_context

log = logging.getLogger("fhirutils")


# ── TLS ───────────────────────────────────────────────────────────────────────

class NonStrictX509HttpAdapter(HTTPAdapter):
    """HTTPAdapter whose TLS context does not enforce `ssl.VERIFY_X509_STRICT`.

    Otherwise identical to the default context of urllib3: the CA bundle (e.g. from
    `REQUESTS_CA_BUNDLE`) is still loaded by requests, and chain and hostname verification stay on.
    """

    def init_poolmanager(self, *args, **kwargs):
        ssl_context = create_urllib3_context()
        ssl_context.verify_flags &= ~ssl.VERIFY_X509_STRICT
        kwargs["ssl_context"] = ssl_context
        return super().init_poolmanager(*args, **kwargs)


# ── Logging ───────────────────────────────────────────────────────────────────

def get_logger(name: str) -> logging.Logger:
    """Configure console logging (once) and return a named logger for a tool."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    return logging.getLogger(name)


# ── FHIR server client ────────────────────────────────────────────────────────

class FhirClient:
    """Client for one FHIR server: holds the HTTP session, credentials and the dry-run switch.

    With `dry_run=True` the client is effectively read-only: all read requests (searches, paging)
    are executed, but every write is only logged as "would do X" and skipped. Skipped writes
    return `None`.
    """

    def __init__(
        self,
        base_url: str,
        username: str | None = None,
        password: str | None = None,
        bearer_token: str | None = None,
        verify_ssl: bool = True,
        retries: int = 3,
        dry_run: bool = False,
        strict_x509: bool = True,
    ):
        self.base_url = base_url.rstrip("/")
        self.dry_run = dry_run
        self.session = self._build_session(username, password, bearer_token, verify_ssl, retries, strict_x509)

    @classmethod
    def from_environment_file(
        cls,
        environment_file: str = ".env",
        verify_ssl: bool = True,
        retries: int = 3,
        dry_run: bool = False,
        strict_x509: bool = True,
    ) -> "FhirClient":
        """Create a client from a `.env` file (variables: FHIR_BASE_URL, FHIR_USERNAME, FHIR_PASSWORD, FHIR_BEARER_TOKEN).

        A relative path is resolved against the notebook's working directory.
        See `_build_session` for the meaning of `strict_x509`.
        """
        if not os.path.isfile(environment_file):
            raise FileNotFoundError(
                f"Environment file {environment_file!r} not found. "
                "Create it with FHIR_BASE_URL and, if required, FHIR_USERNAME and FHIR_PASSWORD or FHIR_BEARER_TOKEN."
            )
        values = dotenv_values(environment_file)
        if not values.get("FHIR_BASE_URL"):
            raise ValueError(f"FHIR_BASE_URL is not set in {environment_file!r}")
        return cls(
            base_url=values["FHIR_BASE_URL"],
            username=values.get("FHIR_USERNAME") or None,
            password=values.get("FHIR_PASSWORD") or None,
            bearer_token=values.get("FHIR_BEARER_TOKEN") or None,
            verify_ssl=verify_ssl,
            retries=retries,
            dry_run=dry_run,
            strict_x509=strict_x509,
        )

    @staticmethod
    def _build_session(
        username: str | None,
        password: str | None,
        bearer_token: str | None,
        verify_ssl: bool,
        retries: int,
        strict_x509: bool = True,
    ) -> requests.Session:
        """Return a requests Session with retry logic and optional auth (bearer token wins).

        With `strict_x509=False` the strict X.509 profile check (`ssl.VERIFY_X509_STRICT`, enabled by
        default since Python 3.13) is turned off. Certificates, chain and hostname are still verified;
        only the extra RFC 5280 conformance checks are skipped, e.g. "Basic Constraints of CA cert not
        marked critical" for non-conformant corporate CA certificates.
        """
        session = requests.Session()
        retry = Retry(
            total=retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "PUT"],
        )
        adapter_class = HTTPAdapter if strict_x509 else NonStrictX509HttpAdapter
        session.mount("https://", adapter_class(max_retries=retry))
        session.mount("http://", HTTPAdapter(max_retries=retry))
        session.verify = verify_ssl
        session.headers.update({
            "Accept": "application/fhir+json",
            "Content-Type": "application/fhir+json",
        })
        if bearer_token:
            session.headers["Authorization"] = f"Bearer {bearer_token}"
        elif username and password:
            session.auth = (username, password)
        return session

    def _resolve_url(self, query: str) -> str:
        """Turn a relative query like 'Patient?_count=10' into a full URL; full URLs pass through."""
        if query.startswith(("http://", "https://")):
            return query
        return f"{self.base_url}/{query.lstrip('/')}"

    def _skip_write_in_dry_run(self, description: str) -> bool:
        """Log and return True if writes are disabled."""
        if self.dry_run:
            log.info("[DRY RUN] Would %s", description)
        return self.dry_run

    # ── Reads (always executed, also in dry-run mode) ─────────────────────────

    def search(self, query: str, use_post_search: bool = False) -> dict:
        """Run a search and return the response Bundle.

        `query` is relative to the base URL (e.g. 'Patient?_count=10') or a full URL. With
        `use_post_search` the parameters are sent as form data to `[type]/_search`, which avoids
        URL length limits. This is still a read and therefore also runs in dry-run mode.
        """
        full_url = self._resolve_url(query)
        if use_post_search:
            parsed_url = urlparse(full_url)
            search_url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path.rstrip('/')}/_search"
            response = self.session.post(
                search_url,
                data=parse_qs(parsed_url.query),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30,
            )
        else:
            response = self.session.get(full_url, timeout=30)
        response.raise_for_status()
        bundle = response.json()
        if bundle.get("resourceType") != "Bundle":
            raise ValueError(f"Expected Bundle, got {bundle.get('resourceType')!r}")
        return bundle

    def iterate_bundle_pages(
        self,
        query: str,
        page_delay: float = 0.0,
        use_post_search: bool = False,
        log_pages: bool = True,
    ) -> Generator[dict, None, None]:
        """Run a search and follow Bundle.link[next], yielding each page Bundle.

        Only the first request honours `use_post_search`; the next-links are plain GET URLs.
        With `log_pages=False` the per-page log line is suppressed (for callers with many pages that
        report their own progress).
        """
        page = 0
        bundle: dict | None = self.search(query, use_post_search)
        while bundle:
            page += 1
            if log_pages:
                log.info("Fetched page %d", page)
            yield bundle
            next_url = get_next_link(bundle)
            if not next_url:
                break
            if page_delay > 0:
                time.sleep(page_delay)
            bundle = self.search(next_url)

    # ── Writes (skipped in dry-run mode) ──────────────────────────────────────

    def post_bundle(self, bundle: dict) -> dict | None:
        """POST a batch/transaction Bundle to the base URL; returns the response Bundle.

        Returns None in dry-run mode.
        """
        count = len(bundle.get("entry", []))
        if self._skip_write_in_dry_run(f"POST a {bundle.get('type')} Bundle with {count} entries → {self.base_url}/"):
            return None
        log.info("POSTing %s Bundle with %d entries → %s/", bundle.get("type"), count, self.base_url)
        response = self.session.post(f"{self.base_url}/", json=bundle, timeout=60)
        try:
            response.raise_for_status()
        except requests.HTTPError:
            log.error("HTTP %s:\n%s", response.status_code, response.text[:2000])
            raise
        return response.json()

    def put_or_post_resource(self, resource: dict) -> requests.Response | None:
        """Store one resource: PUT `[type]/[id]` if it has an id, otherwise POST `[type]`.

        The response is returned without raising on HTTP errors so callers can tally status codes.
        Returns None in dry-run mode. Raises ValueError if `resourceType` is missing.
        """
        resource_type = resource.get("resourceType")
        if not resource_type:
            raise ValueError("Resource has no resourceType")
        resource_id = resource.get("id")

        if resource_id:
            url = f"{self.base_url}/{resource_type}/{resource_id}"
            if self._skip_write_in_dry_run(f"PUT {url}"):
                return None
            return self.session.put(url, data=json.dumps(resource), timeout=60)

        url = f"{self.base_url}/{resource_type}"
        if self._skip_write_in_dry_run(f"POST {url}"):
            return None
        return self.session.post(url, data=json.dumps(resource), timeout=60)


# ── Functions on plain data ───────────────────────────────────────────────────

def get_next_link(bundle: dict) -> str | None:
    """Return the URL of Bundle.link[relation=next], or None on the last page."""
    return next(
        (link["url"] for link in bundle.get("link", []) if link.get("relation") == "next"),
        None,
    )


def extract_ids(bundle: dict, resource_type: str) -> list[str]:
    """Pull the IDs of all resources of the given type from a search Bundle's entries."""
    return [
        entry["resource"]["id"]
        for entry in bundle.get("entry", [])
        if entry.get("resource", {}).get("resourceType") == resource_type
        and entry.get("resource", {}).get("id")
    ]


def summarise_batch_response(response_bundle: dict) -> tuple[int, int]:
    """Log failed entries of a batch response Bundle; return (ok_count, fail_count)."""
    ok = fail = 0
    for entry in response_bundle.get("entry", []):
        status = entry.get("response", {}).get("status", "")
        if status.startswith("2"):
            ok += 1
        else:
            fail += 1
            log.warning("  Entry failed  status=%s  outcome=%s",
                        status, entry.get("response", {}).get("outcome", ""))
    log.info("  Batch result  ✓ %d  ✗ %d", ok, fail)
    return ok, fail


def dict_reorder_with_first_key(dictionary: dict, first_key: str) -> dict:
    """Return a copy of the dictionary with `first_key` moved to the front (if present)."""
    if first_key in dictionary:
        return {first_key: dictionary[first_key]} | dictionary
    return dictionary


# ── Generic Python helpers ────────────────────────────────────────────────────

def tally(counters: dict, key, increment: int = 1) -> dict:
    """Add `increment` to `counters[key]`, starting at 0 if the key is new."""
    counters[key] = counters.get(key, 0) + increment
    return counters


def chunks(items, chunk_size: int) -> Iterator[list]:
    """Yield successive lists of at most `chunk_size` items."""
    item_list = list(items)
    for start in range(0, len(item_list), chunk_size):
        yield item_list[start:start + chunk_size]
