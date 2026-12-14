"""Strict URL and redirect policy for private Ollama transport."""
import ipaddress
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


def validate_ollama_url(url):
    """Allow HTTPS for remote hosts and plain HTTP only for loopback."""
    if not isinstance(url, str) or not url or url != url.strip():
        raise ValueError("JASSIM_OLLAMA_URL must be a valid absolute HTTP(S) URL")
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("JASSIM_OLLAMA_URL contains an invalid host or port") from exc
    if parsed.scheme not in ("http", "https") or not hostname:
        raise ValueError("JASSIM_OLLAMA_URL must use HTTP or HTTPS and include a host")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("JASSIM_OLLAMA_URL must not contain embedded credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("JASSIM_OLLAMA_URL must not contain a query or fragment")
    if any(ord(char) < 32 for char in url):
        raise ValueError("JASSIM_OLLAMA_URL contains invalid control characters")
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("JASSIM_OLLAMA_URL port is outside the valid range")

    normalized_host = hostname.lower().rstrip(".")
    loopback = normalized_host == "localhost"
    if not loopback:
        try:
            loopback = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            loopback = False
    # Docker Compose keeps the Ollama service on a private bridge network. Permit
    # its exact service DNS name and port, but do not permit arbitrary cleartext hosts.
    docker_ollama = normalized_host == "ollama" and port == 11434
    if parsed.scheme == "http" and not (loopback or docker_ollama):
        raise ValueError(
            "Remote Ollama endpoints must use HTTPS; HTTP is allowed only for loopback "
            "or the private Docker Compose ollama:11434 service"
        )
    return parsed


def _origin(parsed):
    default_port = 443 if parsed.scheme == "https" else 80
    return parsed.scheme.lower(), (parsed.hostname or "").lower().rstrip("."), parsed.port or default_port


class SameOriginRedirectHandler(HTTPRedirectHandler):
    """Reject redirects that could downgrade TLS or leak a bearer token."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            old = validate_ollama_url(req.full_url)
            new = validate_ollama_url(newurl)
        except ValueError as exc:
            raise HTTPError(newurl, code, "Unsafe Ollama redirect blocked", headers, fp) from exc
        if _origin(old) != _origin(new):
            raise HTTPError(newurl, code, "Cross-origin Ollama redirect blocked", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def build_ollama_opener():
    """Build an opener that only follows same-origin, policy-compliant redirects."""
    return build_opener(SameOriginRedirectHandler())
