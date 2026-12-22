"""Read employer-advertised Workday sitemaps and structured public posting details."""
from bisect import bisect_right
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

import httpx
from protego import Protego

from .accenture import SitemapPage
from .discovery import Page
from .roles import role_family


async def read_workday(reader,host,cursor='',batch=30):
    if not host.endswith('.myworkdayjobs.com') or not all(c.isalnum() or c in '.-' for c in host):
        raise ValueError('Expected a published Workday tenant hostname')
    robots=await reader.request('https://'+host+'/robots.txt')
    def owned(url):
        parts=urlsplit(url)
        return parts.scheme=='https' and parts.hostname==host
    queue=[url for url in Protego.parse(robots.text).sitemaps if owned(url)]
    if not queue: raise ValueError('No public Workday sitemap advertised')
    seen=set()
    urls=set()
    while queue:
        url=queue.pop(0)
        if url in seen: continue
        if len(seen)>=100: raise ValueError('Workday sitemap index limit reached')
        seen.add(url)
        response=await reader.request(url)
        root=ElementTree.fromstring(response.content)
        if root.tag.rsplit('}',1)[-1]=='sitemapindex':
            queue.extend(node.text for node in root.findall('./{*}sitemap/{*}loc') if node.text and owned(node.text))
        elif root.tag.rsplit('}',1)[-1]=='urlset':
            urls.update(node.text for node in root.findall('./{*}url/{*}loc') if node.text and owned(node.text) and '/job/' in urlsplit(node.text).path)
        else:
            raise ValueError('Unexpected Workday sitemap format')
    if not urls: raise ValueError('No recognizable public posting URLs in Workday sitemap')
    def target(url):
        slug=unquote(urlsplit(url).path.rsplit('/',1)[-1]).rsplit('_',1)[0].replace('-',' ').replace('_',' ')
        return role_family(slug)
    candidates=sorted(u for u in urls if target(u))
    start=bisect_right(candidates,cursor)
    selected=(candidates[start:]+candidates[:start])[:batch]
    result=SitemapPage(urls,selected[-1] if selected else '',set())
    for url in selected:
        try:
            response=await reader.request(url)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (404,410): raise
            result.active_ids.discard(url)
            continue
        page=Page(str(response.url))
        page.feed(response.text)
        items=list(page.postings(''))
        if page.expired_posting and not items: result.active_ids.discard(url)
        result.extend(dict(item,source_id=url,url=url) for item in items)
    return result
