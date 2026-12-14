"""Live integration smoke test for a real public research connector.

This intentionally contacts Wikipedia's public API. Unit tests remain isolated
and mocked; this script verifies outbound DNS/TLS/API behavior in CI.
"""
import connectors


def main():
    result = connectors.run_connector("wikipedia", "Python programming language")
    items = result.get("results", [])
    if not items:
        raise SystemExit("LIVE_CONNECTOR_SMOKE_FAILED: Wikipedia returned no results")
    first = items[0]
    if not first.get("title") or not str(first.get("url", "")).startswith("https://"):
        raise SystemExit("LIVE_CONNECTOR_SMOKE_FAILED: result is missing a title or HTTPS source")
    print("LIVE_CONNECTOR_SMOKE_OK")
    print("source=wikipedia")
    print("result_title=" + str(first["title"])[:160])
    print("source_url=" + str(first["url"])[:300])


if __name__ == "__main__":
    main()
