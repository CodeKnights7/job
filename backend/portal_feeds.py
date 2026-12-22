"""Ingest a publisher-supplied RSS/Atom feed that the operator has permission to read."""
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree
import re

from .alerts import PORTALS
from .services import clean


async def read_portal_feed(reader,portal,url):
    host,path=PORTALS[portal]
    origin=urlsplit(url).netloc
    seen=set()
    items={}
    while url:
        if url in seen or len(seen)>=500:
            raise ValueError('Repeated feed page or pagination limit reached')
        seen.add(url)
        response=await reader.request(url)
        root=ElementTree.fromstring(response.content)
        channel=root.find('{*}channel')
        container=channel if channel is not None else root
        if root.tag.rsplit('}',1)[-1] not in ('rss','feed'):
            raise ValueError('Expected publisher RSS or Atom')
        for entry in [*container.findall('{*}item'),*container.findall('{*}entry')]:
            links=entry.findall('{*}link')
            link=next((node.get('href') or node.text for node in links if node.get('rel','alternate')=='alternate'),None)
            if not link: continue
            parts=urlsplit(link)
            if parts.scheme!='https' or not re.fullmatch(host,parts.hostname or '',re.I) or not re.search(path,parts.path,re.I):
                continue
            title=clean(entry.findtext('{*}title'))
            if not title: continue
            role,separator,company=title.partition(' at ')
            description=clean(entry.findtext('{*}description') or entry.findtext('{*}content') or entry.findtext('{*}summary'))
            items[link]=dict(source=portal+'-feed',title=role,company=entry.findtext('{*}company') or (company if separator else 'Unknown'),
                             location=entry.findtext('{*}location') or 'Unspecified',url=link,description=description)
        following=next((node.get('href') for node in container.findall('{*}link') if node.get('rel')=='next'),None)
        url=urljoin(str(response.url),following) if following else None
        if url and urlsplit(url).netloc!=origin: raise ValueError('Feed pagination changed host')
    return list(items.values())
