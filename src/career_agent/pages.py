"""Opt-in HTTPS extraction. Never follow a redirect or let a page expand permissions."""

import asyncio
import ipaddress
import json
import os
import re
from urllib.parse import urldefrag, urljoin, urlsplit

import aiohttp
from bs4 import BeautifulSoup
from protego import Protego

from .feeds import token
from .ingestion import budget
from .models import Job
from .sources import plain, throttle

AGENT = "CareerAgent"
ATS = {
    "jobs.smartrecruiters.com": "smartrecruiters",
    "careers.smartrecruiters.com": "smartrecruiters",
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
}
BLOCKED = (
    "smartrecruiters.com",
    "linkedin.com",
    "indeed.com",
    "globehiring.com",
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
)


def validate(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if (
        parts.scheme != "https"
        or parts.netloc != host
        or parts.query
        or any(piece in (".", "..") for piece in parts.path.split("/"))
        or "%" in parts.path
        or parts.fragment
        or len(url) > 1500
        or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,63}", host)
        or host.endswith(
            (".internal", ".local", ".localhost", ".lan", ".home", ".arpa", ".onion")
        )
        or any(host == suffix or host.endswith("." + suffix) for suffix in BLOCKED)
        or "\\" in url
        or any(ord(c) <= 32 for c in url)
    ):
        raise ValueError("Only public, approved HTTPS pages are permitted")
    return host


def trusted_ip(value):
    ip = ipaddress.ip_address(value)
    if (
        not ip.is_global
        or value == "168.63.129.16"
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_loopback
        or ip.is_link_local
    ):
        return False
    if ip.version == 6:
        return not (
            ip.ipv4_mapped
            or ip.sixtofour
            or ip.teredo
            or ip.is_site_local
            or ip in ipaddress.ip_network("64:ff9b::/96")
            or "%" in value
        )
    return True


class PublicResolver(aiohttp.ThreadedResolver):
    async def resolve(self, *args, **kwargs):
        # This is the connector's resolver. The socket uses these exact addresses.
        answers = await super().resolve(*args, **kwargs)
        if not answers or not all(trusted_ip(item["host"]) for item in answers):
            raise ValueError("Non-public DNS answer")
        return answers


async def read(session, url, robots=False):
    validate(url)
    cap = budget("CAREER_PAGE_BYTES", 750000, 2000000)
    async with session.get(url, allow_redirects=False) as resp:
        if robots and resp.status == 404:
            return ""
        expected = ("text/plain",) if robots else ("text/html", "application/xhtml+xml")
        if (
            resp.status != 200
            or resp.content_type not in expected
            or resp.headers.get("Content-Encoding", "identity") != "identity"
            or (resp.content_length or 0) > cap
        ):
            raise ValueError(f"Blocked status, redirect or content type ({resp.status})")
        data = bytearray()
        async for chunk in resp.content.iter_chunked(16384):
            data.extend(chunk)
            if len(data) > cap:
                raise ValueError("Page budget exceeded")
        text = data.decode("utf-8-sig", errors="replace")
        if re.search(r"captcha|cf-chl-|verify you are human|access denied", text, re.I):
            raise ValueError("Access challenge")
        return text


def board_link(url):
    parts = urlsplit(url)
    slug = parts.path.strip("/").split("/")[0]
    if (
        parts.scheme == "https"
        and parts.netloc in ATS
        and re.fullmatch("[A-Za-z0-9_-]{1,100}", slug)
    ):
        return ATS[parts.netloc], slug


def posting(data, page):
    raw = data.get("url") or page
    url = urljoin(page, raw)
    identifier = data.get("identifier")
    external = identifier.get("value") if isinstance(identifier, dict) else identifier
    external = str(external) if isinstance(external, (str, int)) else None
    uid = token(external or url)
    location = data.get("jobLocation") or {}
    if isinstance(location, list):
        location = location[0] if location else {}
    address = location.get("address") or {}
    if isinstance(address, dict):
        address = (
            ", ".join(
                a
                for a in (
                    address.get("addressLocality"),
                    address.get("addressRegion"),
                    address.get("addressCountry"),
                )
                if isinstance(a, str)
            )
            or None
        )
    return Job(
        job_id=f"career:{token(page)}:{uid}",
        source="career",
        company=data["hiringOrganization"]["name"],
        title=data["title"],
        location=address,
        description=plain(data.get("description")),
        source_url=url,
        posted_at=data.get("datePosted"),
        external_id=external,
    )


def extract(html, page):
    soup = BeautifulSoup(html, "html.parser")
    links = []
    jobs = []
    errors = []
    for tag in soup.select("a[href]")[:1000]:
        href = urldefrag(urljoin(page, tag["href"])).url
        if urlsplit(href).scheme != "https" or urlsplit(href).username is not None:
            continue
        if board_link(href) or re.search("career|jobs?|openings?|positions?", href, re.I):
            if board_link(href):
                links.append(href)
            else:
                try:
                    validate(href)
                except ValueError:
                    continue
                links.append(href)
        if len(links) >= 100:
            break
    for tag in soup.select('script[type="application/ld+json"]')[:50]:
        try:
            value = json.loads(tag.get_text())
        except (ValueError, RecursionError):
            errors.append("Malformed JSON-LD")
            continue
        nodes = value if isinstance(value, list) else [value]
        for item in nodes[:100]:
            if isinstance(item, dict) and isinstance(item.get("@graph"), list):
                nodes = nodes + item["@graph"][:100]
        for item in nodes[:200]:
            if not isinstance(item, dict):
                continue
            types = item.get("@type")
            if types != "JobPosting" and not (
                isinstance(types, list) and "JobPosting" in types
            ):
                continue
            try:
                jobs.append(posting(item, page))
            except (KeyError, ValueError, TypeError, AttributeError):
                errors.append("Invalid JobPosting")
    return list(dict.fromkeys(links)), jobs, errors


async def crawl(start, blocked=()):
    allowed = set(os.getenv("CAREER_ALLOWED_URLS", "").split())
    allowed.difference_update(blocked)
    host = validate(start)
    if start not in allowed:
        raise ValueError("Review terms and add this exact URL to CAREER_ALLOWED_URLS")
    pages = budget("CAREER_MAX_PAGES", 2, 5)
    depth = min(2, max(0, int(os.getenv("CAREER_DEPTH") or 0)))
    timeout = budget("CAREER_PAGE_SECONDS", 10, 20)
    queue = [(start, 0)]
    visited = set()
    async with (
        asyncio.timeout(timeout * (pages + 1)),
        aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(resolver=PublicResolver(), use_dns_cache=False),
            trust_env=False,
            cookie_jar=aiohttp.DummyCookieJar(),
            auto_decompress=False,
            timeout=aiohttp.ClientTimeout(total=timeout),
            headers={"User-Agent": AGENT, "Accept-Encoding": "identity"},
        ) as session,
    ):
        await throttle(host, 2)
        rules = Protego.parse(await read(session, f"https://{host}/robots.txt", True))
        delay = max(2, rules.crawl_delay(AGENT) or 0)
        rate = rules.request_rate(AGENT)
        if rate:
            if rate.start_time or rate.end_time or not rate.requests:
                raise ValueError("Unsupported robots schedule")
            delay = max(delay, rate.seconds / rate.requests)
        if delay > timeout:
            raise ValueError("Crawl delay exceeds budget")
        while queue and len(visited) < pages:
            page, level = queue.pop(0)
            if page in visited:
                continue
            visited.add(page)
            if validate(page) != host or not rules.can_fetch(page, AGENT):
                raise ValueError("Robots or origin restriction")
            if delay > 2:
                await asyncio.sleep(delay - 2)
            await throttle(host, delay)
            links, jobs, errors = extract(await read(session, page), page)
            yield page, links, jobs, errors
            if level < depth:
                queue.extend(
                    (link, level + 1)
                    for link in links
                    if link in allowed and urlsplit(link).hostname == host
                )
