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


def _resolve_and_pin_host(host: str, port: int) -> str | None:
    """Resolve o DNS do host UMA vez, garante que NENHUM IP resolvido e'
    privado/interno e retorna o primeiro IP validado para fixar a conexao.

    Fixar o IP fecha a janela de TOCTOU / DNS rebinding: sem isso, o httpx
    faria uma segunda resolucao de DNS na hora de conectar e um resolver
    malicioso poderia devolver um IP interno depois da validacao passar.
    """
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError, OSError):
        return None
    if not infos:
        return None
    pinned = None
    for info in infos:
        ip_str = str(info[4][0]).split("%", 1)[0]
        if _is_blocked_ip(ip_str):
            # Qualquer IP bloqueado no conjunto reprova o host inteiro.
            return None
        if pinned is None:
            pinned = ip_str
    return pinned


def _pin_url_to_ip(url: str) -> tuple[str, str, str] | None:
    """Valida o host de `url` e retorna (url_com_ip, host_header, sni_hostname)
    ou None se o esquema/host for invalido ou resolver para IP interno."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    host = parsed.hostname
    if not host:
        return None
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    ip = _resolve_and_pin_host(host, port)
    if not ip:
        return None
    ip_netloc = f"[{ip}]" if ":" in ip else ip
    if parsed.port:
        ip_netloc += f":{parsed.port}"
    url_com_ip = parsed._replace(netloc=ip_netloc).geturl()
    return url_com_ip, parsed.netloc, host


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
            pinned = _pin_url_to_ip(current_url)
            if not pinned:
                return None
            url_com_ip, host_header, sni_hostname = pinned
            # Conecta direto no IP ja validado (Host + SNI preservados para vhost
            # e verificacao de certificado TLS). Assim o httpx nao faz uma segunda
            # resolucao de DNS que abriria espaco para rebinding.
            request = client.build_request(
                "GET",
                url_com_ip,
                headers={"Host": host_header},
                extensions={"sni_hostname": sni_hostname},
            )
            response = await client.send(request, stream=True)
            try:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        return None
                    # Nao seguir redirect automaticamente: resolve a proxima URL e
                    # revalida/fixa host/IP dela no proximo loop, antes de qualquer request.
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
