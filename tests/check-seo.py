"""Validate the public build with Python's standard library. Run the build first."""
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tomllib
from urllib.parse import unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'dist'
BASE = 'https://pmsdigitalsolutions.com/'


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = []
        self.jsonld = []
        self.script = None
        self.template_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'template':
            self.template_depth += 1
        if self.template_depth:
            return
        self.elements.append((tag, attrs))
        if tag == 'script' and attrs.get('type') == 'application/ld+json':
            self.script = ''

    def handle_endtag(self, tag):
        if tag == 'template':
            self.template_depth -= 1
        if tag == 'script' and self.script is not None:
            self.jsonld.append(json.loads(self.script))
            self.script = None

    def handle_data(self, data):
        if self.script is not None:
            self.script += data


def check():
    html = (SITE / 'index.html').read_text(encoding='utf-8')
    page = Page()
    page.feed(html)
    metas = [a for t, a in page.elements if t == 'meta']
    metadata = {a.get('name', a.get('property')): a.get('content') for a in metas}
    names = [a.get('name', a.get('property')) for a in metas if 'name' in a or 'property' in a]
    assert len(names) == len(set(names)), 'Duplicate metadata'
    assert len([1 for t, _ in page.elements if t == 'title']) == 1
    assert len([1 for t, _ in page.elements if t == 'h1']) == 1
    assert any(a.get('charset', '').lower() == 'utf-8' for a in metas)
    assert 'width=device-width' in metadata['viewport']
    assert 'noindex' not in metadata.get('robots', '')
    canonicals = [a['href'] for t, a in page.elements if t == 'link' and a.get('rel') == 'canonical']
    assert canonicals == [BASE]
    for name in ['description', 'og:type', 'og:title', 'og:description', 'og:url', 'og:site_name', 'og:image', 'og:image:alt', 'twitter:card', 'twitter:title', 'twitter:description', 'twitter:image', 'twitter:image:alt']:
        assert metadata[name], f'Missing {name}'
    assert metadata['og:url'] == BASE
    assert metadata['twitter:card'] == 'summary_large_image'
    assert metadata['og:description'] == metadata['twitter:description'] == metadata['description']
    assert metadata['og:title'] == metadata['twitter:title']

    ids = [a['id'] for _, a in page.elements if 'id' in a]
    assert len(ids) == len(set(ids)), 'Duplicate active/fallback IDs'
    for tag, attrs in page.elements:
        if tag == 'img':
            assert 'alt' in attrs and attrs.get('width') and attrs.get('height')
        refs = [attrs[k] for k in ['href', 'src'] if k in attrs]
        refs += [part.strip().split()[0] for part in attrs.get('srcset', '').split(',') if part.strip()]
        for ref in refs:
            url = urlsplit(urljoin(BASE, ref))
            if url.netloc != 'pmsdigitalsolutions.com' or url.scheme not in ['http', 'https']:
                continue
            target = SITE / unquote(url.path.lstrip('/') or 'index.html')
            assert target.is_file(), f'Broken local resource: {ref}'
            if url.fragment and target.name == 'index.html':
                assert unquote(url.fragment) in ids, f'Broken section: {ref}'
    # Also check resources referenced only by the stylesheet (fonts, masks and patterns).
    for ref in re.findall(r'url\([\'"]?([^\)\'"\s]+)', (SITE / 'style.css').read_text(encoding='utf-8')):
        if not ref.startswith(('data:', 'http', '#', '%23')):
            assert (SITE / ref).is_file(), f'Broken CSS resource: {ref}'

    assert len(page.jsonld) == 1
    schema = page.jsonld[0]
    assert schema['@context'] == 'https://schema.org'
    nodes = schema['@graph']
    by_id = {node['@id']: node for node in nodes}
    assert len(by_id) == len(nodes)
    assert Counter(n['@type'] for n in nodes) == {'Organization': 1, 'WebSite': 1, 'WebPage': 1, 'Service': 4}
    assert by_id[BASE + '#organization']['email'] == 'pmsdigitalsolutions63@gmail.com'
    def references(value):
        if isinstance(value, dict):
            if set(value) == {'@id'}:
                assert value['@id'] in by_id, 'Unresolved schema entity'
            for child in value.values():
                references(child)
        elif isinstance(value, list):
            for child in value:
                references(child)
    references(schema)
    for forbidden in ['aggregateRating', 'review', 'award', 'streetAddress', 'FAQPage']:
        assert forbidden not in json.dumps(schema)

    sitemap = ET.parse(SITE / 'sitemap.xml').getroot()
    assert sitemap.tag == '{http://www.sitemaps.org/schemas/sitemap/0.9}urlset'
    assert [el.text for el in sitemap.findall('.//{*}loc')] == [BASE]
    assert not sitemap.findall('.//{*}lastmod'), 'Do not invent content dates'
    robots = RobotFileParser()
    robots.parse((SITE / 'robots.txt').read_text(encoding='utf-8').splitlines())
    assert robots.site_maps() == [BASE + 'sitemap.xml']
    for agent in ['Googlebot', 'Bingbot', '*']:
        for path in ['/', '/style.css', '/script.js', '/assets/optimized/emerald.webp', '/assets/fonts/manrope.woff2']:
            assert robots.can_fetch(agent, BASE.rstrip('/') + path)

    config = tomllib.loads((ROOT / 'netlify.toml').read_text(encoding='utf-8'))
    assert config['build']['command'] == 'node scripts/build-site.mjs'
    assert config['build']['publish'] == 'dist'
    assert config['build']['processing']['html']['pretty_urls'] is False
    assert any(h['for'] == '/professional-demo/*' and h['values']['X-Robots-Tag'] == 'noindex' for h in config['headers'])
    rules = [line.split() for line in (SITE / '_redirects').read_text().splitlines() if line and not line.startswith('#')]
    assert len({r[0] for r in rules}) == len(rules)
    for rule in rules:
        assert len(rule) == 3 and rule[2] == '301!'
        assert rule[0] != rule[1] and rule[0] != '/*', 'Loop or SPA catch-all'
    for name in ['services', 'portfolio', 'about', 'contact']:
        for path in ['/' + name, '/' + name + '.html']:
            assert [path, '/#' + name, '301!'] in rules
        legacy = (SITE / (name + '.html')).read_text(encoding='utf-8')
        assert legacy.count('rel="canonical"') == 1 and f'href="{BASE}"' in legacy
    assert not (SITE / 'api').exists() and not (SITE / 'travel-website').exists()
    for path in SITE.rglob('*'):
        assert not path.name.startswith('.'), 'Hidden file in publish directory'
        assert path.suffix not in {'.env', '.py', '.md'}, 'Non-public file in publish directory'
        if path.suffix in {'.html', '.xml', '.txt', '.js'}:
            text = path.read_text(encoding='utf-8')
            assert 'pms-digital-solutions.vercel.app' not in text
            assert 'pm-digital-solutions.vercel.app' not in text
    assert '<!-- seo-fallback:' not in html
    assert html.count('<noscript>') == 3, 'Missing generated content fallbacks'
    print('PASS: metadata, canonical, 7 JSON-LD entities, XML, robots, links/assets, image attributes, redirects, Netlify configuration and publish isolation.')


if __name__ == '__main__':
    check()
