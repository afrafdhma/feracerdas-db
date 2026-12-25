"""Smoke-test an already running Compose stack from its public entry point."""
import json
from urllib.request import urlopen


def main():
    with urlopen("http://127.0.0.1:8080/health", timeout=5) as response:
        if json.load(response) != {"service": "api", "status": "ok"}:
            raise AssertionError("API health mismatch")
    with urlopen("http://127.0.0.1:8080/", timeout=5) as response:
        if b'id="credentials"' not in response.read():
            raise AssertionError("login page missing")


if __name__ == "__main__":
    main()
