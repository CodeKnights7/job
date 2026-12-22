"""Bounded, robots-aware requests for public career pages and job feeds."""
import asyncio
import ipaddress
import socket
import time
from protego import Protego
from urllib.parse import urljoin, urlsplit

import httpx

AGENT = "CareerCompass"
HEADERS = {"User-Agent": AGENT + "/2.0 (personal career-page monitor)"}


async def public_host(url):
    parts=urlsplit(url)
    if parts.scheme!='https' or not parts.hostname or parts.username or parts.password or parts.port not in (None,443):
        raise ValueError('Expected a public HTTPS URL')
    addresses=await asyncio.to_thread(socket.getaddrinfo,parts.hostname,443)
    if not addresses or any(not ipaddress.ip_address(x[4][0]).is_global for x in addresses):
        raise ValueError('Expected a public host')
    return parts.hostname


class PublicReader:
    def __init__(self, client, allowed_hosts=None):
        self.allowed_hosts=allowed_hosts
        self.client = client
        self.rules = {}
        self.next_request = {}
        self.locks = {}

    async def request(self, url, **kwargs):
        for hop in range(6):
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
                raise ValueError("Expected a public HTTPS URL")
            host = parts.hostname
            if self.allowed_hosts is not None and host not in self.allowed_hosts: raise ValueError('Redirect outside approved publisher host')
            async with self.locks.setdefault(host, asyncio.Lock()):
                if host not in self.rules:
                    robots_url='https://'+host+'/robots.txt'
                    for _ in range(6):
                        if self.allowed_hosts is not None and urlsplit(robots_url).hostname not in self.allowed_hosts: raise ValueError('Unexpected robots redirect')
                        await public_host(robots_url)
                        robots=await self.client.get(robots_url,follow_redirects=False)
                        if not robots.is_redirect: break
                        robots_url=urljoin(robots_url,robots.headers['location'])
                    if robots.status_code in (404, 410):
                        rule = Protego.parse('')
                    elif robots.status_code == 200:
                        rule = Protego.parse(robots.text)
                    else:
                        raise ValueError(f"robots.txt unavailable (HTTP {robots.status_code})")
                    self.rules[host] = rule
                rule = self.rules[host]
                effective=str(httpx.URL(url).copy_merge_params(kwargs['params'])) if kwargs.get('params') else url
                if not rule.can_fetch(effective, AGENT):
                    raise ValueError("Restricted by robots.txt")
                for attempt in range(3):
                    await asyncio.sleep(max(0, self.next_request.get(host, 0) - time.monotonic()))
                    self.next_request[host] = time.monotonic() + max(0.3, rule.crawl_delay(AGENT) or 0)
                    try:
                        response = await self.client.get(url, follow_redirects=False, **kwargs)
                    except httpx.TransportError:
                        if attempt == 2:
                            raise
                        await asyncio.sleep(2 ** attempt)
                        continue
                    if response.status_code not in (429, 502, 503, 504) or attempt == 2:
                        break
                    retry = response.headers.get("retry-after", "")
                    if retry and (not retry.isdigit() or int(retry) > 20):
                        response.raise_for_status()
                    await asyncio.sleep(int(retry) if retry else 2 ** attempt)
            if response.is_redirect:
                url = urljoin(str(response.url), response.headers["location"])
                kwargs.pop("params", None)
                continue
            response.raise_for_status()
            return response
        raise ValueError("Too many career-page redirects")

