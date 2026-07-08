"""Busca metadados (titulo/icone) de um link para preview no Mural > Atividades.

Protecao contra SSRF: qualquer host (inclusive apos redirect) tem seu DNS
resolvido e cada IP resolvido e' validado contra faixas privadas/loopback/
link-local/multicast/reservadas antes de qualquer requisicao HTTP ser feita.

A requisicao HTTP em si e' feita diretamente contra o IP ja validado (via
extensao `sni_hostname` do httpx/httpcore, que mantem o SNI e a verificacao
de certificado corretos para o hostname original) em vez de deixar o httpx
resolver o host de novo. Sem isso have'ria uma janela de TOCTOU classica de
"DNS rebinding": um DNS malicioso poderia responder um IP publico na nossa
validacao e um IP interno (ex.: 169.254.169.254) na resolucao seguinte feita
pelo proprio httpx, milissegundos depois.

Qualquer falha (timeout, DNS que nao resolve, IP bloqueado, erro HTTP, parse
que falha) faz a funcao retornar None - nunca deixamos uma excecao subir e
quebrar a criacao da atividade por causa de um link ruim/malicioso.
"""
from __future__ import annotations

import ipaddress
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, urlunparse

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


def _resolve_and_validate_host(host: str) -> str | None:
    """Resolve o DNS do host, garante que NENHUM IP resolvido e' privado/interno
    e retorna um dos IPs validados para a conexao ser feita diretamente nele
    (evita nova resolucao de DNS mais tarde e a janela de rebinding)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError):
        return None
    if not infos:
        return None
    resolved_ip = None
    for info in infos:
        ip_str = str(info[4][0]).split("%", 1)[0]
        if _is_blocked_ip(ip_str):
            return None
        if resolved_ip is None:
            resolved_ip = ip_str
    return resolved_ip


def _pinned_request_target(url: str) -> tuple[str, str] | None:
    """Valida o host da URL e retorna (url_com_ip_pinado, hostname_original),
    ou None se a URL/host nao passar na validacao de SSRF."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    host = parsed.hostname
    if not host:
        return None
    ip = _resolve_and_validate_host(host)
    if not ip:
        return None
    ip_literal = f"[{ip}]" if ":" in ip else ip
    port = f":{parsed.port}" if parsed.port else ""
    pinned_netloc = f"{ip_literal}{port}"
    pinned_url = urlunparse((parsed.scheme, pinned_netloc, parsed.path or "/", parsed.params, parsed.query, parsed.fragment))
    return pinned_url, host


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


async def fetch_link_preview(url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> dict | None:
    """Retorna {"titulo": str|None, "icone_url": str|None} ou None em qualquer falha.

    `transport` so existe para os testes injetarem um `httpx.MockTransport`
    sem rede real; em producao nunca e' passado (usa o transporte padrao)."""
    try:
        return await _fetch_link_preview_unsafe(url, transport=transport)
    except Exception:
        return None


async def _fetch_link_preview_unsafe(url: str, *, transport: httpx.AsyncBaseTransport | None = None) -> dict | None:
    current_url = (url or "").strip()
    if not current_url:
        return None

    async with httpx.AsyncClient(follow_redirects=False, timeout=TIMEOUT_SECONDS, transport=transport) as client:
        for _ in range(MAX_REDIRECTS + 1):
            target = _pinned_request_target(current_url)
            if not target:
                return None
            pinned_url, host = target
            # Conecta direto no IP ja validado (extensao sni_hostname preserva SNI e
            # verificacao de certificado pelo hostname original) em vez de deixar o
            # httpx resolver o DNS de novo, o que fecha a janela de DNS rebinding.
            request = client.build_request(
                "GET", pinned_url, headers={"host": host}, extensions={"sni_hostname": host}
            )
            response = await client.send(request, stream=True)
            try:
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
            finally:
                await response.aclose()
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
