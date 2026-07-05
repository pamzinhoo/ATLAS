"""Busca metadados (titulo/icone) de um link para preview no Mural > Atividades.

Protecao contra SSRF: qualquer host (inclusive apos redirect) tem seu DNS
resolvido e cada IP resolvido e' validado contra faixas privadas/loopback/
link-local/multicast/reservadas antes de qualquer requisicao HTTP ser feita.

Qualquer falha (timeout, DNS que nao resolve, IP bloqueado, erro HTTP, parse
que falha) faz a funcao retornar None - nunca deixamos uma excecao subir e
quebrar a criacao da atividade por causa de um link ruim/malicioso.
"""
from __future__ import annotations

import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

TIMEOUT_SECONDS = 4.0
MAX_BYTES = 65536
MAX_REDIRECTS = 3


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    # Redundante com is_private/is_link_local acima, mas explicito por seguranca:
    # bloqueia metadata de nuvem (AWS/GCP/Azure) e o range link-local IPv6 (fe80::/10).
    if str(ip) == "169.254.169.254":
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.is_link_local:
        return True
    return False


def _resolve_and_validate_host(host: str) -> bool:
    """Resolve o DNS do host e garante que NENHUM IP resolvido e' privado/interno."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError):
        return False
    if not infos:
        return False
    for info in infos:
        ip_str = str(info[4][0]).split("%", 1)[0]
        if _is_blocked_ip(ip_str):
            return False
    return True


def _validate_url_host(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False
    host = parsed.hostname
    if not host:
        return False
    return _resolve_and_validate_host(host)


class _PreviewHTMLParser(HTMLParser):
    """Extrai og:site_name/og:title e o link de icone de um HTML (parcial)."""

    def __init__(self):
        super().__init__()
        self.og_site_name: str | None = None
        self.og_title: str | None = None
        self.icon_href: str | None = None

    def handle_starttag(self, tag, attrs):
        attrs_dict = {(k or "").lower(): v for k, v in attrs}
        if tag == "meta":
            prop = (attrs_dict.get("property") or attrs_dict.get("name") or "").lower()
            content = attrs_dict.get("content")
            if not content:
                return
            if prop == "og:site_name" and not self.og_site_name:
                self.og_site_name = content
            elif prop == "og:title" and not self.og_title:
                self.og_title = content
        elif tag == "link":
            rel = (attrs_dict.get("rel") or "").lower()
            href = attrs_dict.get("href")
            if href and not self.icon_href and rel in ("icon", "shortcut icon", "apple-touch-icon"):
                self.icon_href = href


async def _read_limited(response: httpx.Response) -> bytes:
    body = b""
    async for chunk in response.aiter_bytes():
        body += chunk
        if len(body) >= MAX_BYTES:
            break
    return body


async def fetch_link_preview(url: str) -> dict | None:
    """Retorna {"titulo": str|None, "icone_url": str|None} ou None em qualquer falha."""
    try:
        return await _fetch_link_preview_unsafe(url)
    except Exception:
        return None


async def _fetch_link_preview_unsafe(url: str) -> dict | None:
    current_url = (url or "").strip()
    if not current_url:
        return None

    async with httpx.AsyncClient(follow_redirects=False, timeout=TIMEOUT_SECONDS) as client:
        for _ in range(MAX_REDIRECTS + 1):
            if not _validate_url_host(current_url):
                return None
            async with client.stream("GET", current_url) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        return None
                    # Nao seguir redirect automaticamente: resolve a proxima URL e
                    # revalida host/IP dela no proximo loop, antes de qualquer request.
                    current_url = urljoin(current_url, location)
                    continue
                if response.status_code >= 400:
                    return None
                body = await _read_limited(response)
                break
        else:
            return None

    parser = _PreviewHTMLParser()
    try:
        parser.feed(body.decode("utf-8", errors="ignore"))
    except Exception:
        return None

    parsed_final = urlparse(current_url)
    base = f"{parsed_final.scheme}://{parsed_final.netloc}"

    icone_url = None
    if parser.icon_href:
        icone_url = urljoin(current_url, parser.icon_href)
    else:
        icone_url = f"{base}/favicon.ico"

    titulo = parser.og_site_name or parser.og_title

    return {"titulo": titulo, "icone_url": icone_url}
