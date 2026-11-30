"""TLS helpers for outbound OpenAI WebSockets on macOS / Python.org installs."""

from __future__ import annotations

import os
import ssl

import certifi


def configure_process_truststore() -> str:
    """
    Point OpenSSL at certifi's CA bundle for this process.

    Python.org macOS builds often ship without usable system CAs, which breaks
    websockets TLS to api.openai.com (httpx usually works via its own bundle).
    """
    cafile = certifi.where()
    os.environ.setdefault("SSL_CERT_FILE", cafile)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", cafile)
    os.environ.setdefault("CURL_CA_BUNDLE", cafile)
    return cafile


def openai_ssl_context() -> ssl.SSLContext:
    """Use certifi CA bundle (fixes CERTIFICATE_VERIFY_FAILED on some Mac Pythons)."""
    cafile = configure_process_truststore()
    return ssl.create_default_context(cafile=cafile)
