"""Browser QA of the built static site. Requires Playwright and installed Chrome."""
import asyncio
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from fnmatch import fnmatchcase
from pathlib import Path
from threading import Thread
import tomllib
from urllib.parse import urlsplit
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / '.local/seo-baseline'
OUT = ROOT / '.local/seo-checks'
OUT.mkdir(parents=True, exist_ok=True)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        # Apply the declared response headers locally so browser QA exercises CSP.
        # This models headers only; the Netlify edge still needs post-deploy verification.
        path = urlsplit(self.path).path
        headers = {}
        for rule in tomllib.loads((ROOT / 'netlify.toml').read_text(encoding='utf-8')).get('headers', []):
            if fnmatchcase(path, rule['for']):
                headers.update(rule['values'])
        generated = Path(self.directory) / '_headers'
        scope = None
        if generated.is_file():
            for line in generated.read_text(encoding='utf-8').splitlines():
                if not line.strip() or line.lstrip().startswith('#'):
                    continue
                if not line[0].isspace():
                    scope = line.strip()
                elif scope and fnmatchcase(path, scope):
                    name, value = line.strip().split(':', 1)
                    headers[name] = value.strip()
        for name, value in headers.items():
            self.send_header(name, value)
        super().end_headers()

    def translate_path(self, path):
        # Frozen pre-change HTML/CSS/JS; other baseline assets use their unchanged originals.
        requested = urlsplit(path).path
        if requested.startswith('/baseline/'):
            name = requested.removeprefix('/baseline/') or 'index.html'
            frozen = BASELINE / name
            return str(frozen if frozen.is_file() else ROOT / name)
        return super().translate_path(path)


async def main(base):
    result = {'checks': [], 'visual_comparisons': [], 'errors': [], 'interaction_samples_ms': []}
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome', headless=True)
        context = await browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        page = await context.new_page()
        page.on('pageerror', lambda e: result['errors'].append(str(e)))
        failures = []
        page.on('response', lambda r: failures.append(r.url) if r.status >= 400 else None)
        await page.add_init_script('''window.interactionSamples=[];
          window.policyViolations=[];
          addEventListener('securitypolicyviolation', e=>window.policyViolations.push(e.effectiveDirective));
          new PerformanceObserver(list=>{for(const e of list.getEntries())
            if(e.interactionId)window.interactionSamples.push(e.duration);
          }).observe({type:'event',buffered:true,durationThreshold:16});''')
        await page.goto(base + '/')
        for route, content_type in [('robots.txt', 'text/plain'), ('sitemap.xml', 'xml')]:
            response = await context.request.get(base + '/' + route)
            assert response.status == 200 and content_type in response.headers['content-type']
        for width in [1440, 390]:
            await page.set_viewport_size({'width': width, 'height': 900 if width == 1440 else 844})
            await page.locator('[data-service="2"]').click()
            await expect(page.locator('#service-panel')).to_contain_text('Full-stack applications')
            await page.locator('[data-pricing="port"]').click()
            await expect(page.locator('#pricing-content')).to_contain_text('Professional Portfolio')
            await page.locator('[data-filter="concept"]').click()
            assert await page.locator('[data-project-kind]:visible').count() == 6
            await page.locator('#service-panel [data-quote-type]').click()
            await expect(page.locator('#type')).to_have_value('Web application')
            if width == 390:
                await page.locator('#menu-toggle').click()
                await page.locator('#mobile-menu a[href="#pricing"]').click()
                await expect(page.locator('#menu-toggle')).to_have_attribute('aria-expanded', 'false')
            assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        await page.wait_for_timeout(250)
        result['interaction_samples_ms'] = await page.evaluate('window.interactionSamples')
        result['checks'].append('Built site: desktop/mobile tabs, packages, filters, enquiry prefill, menu, assets and SEO resource HTTP responses')
        assert await page.evaluate('window.policyViolations') == []
        homepage = await context.request.get(base + '/')
        assert homepage.headers['x-content-type-options'] == 'nosniff'
        assert homepage.headers['x-frame-options'] == 'DENY'
        assert "'unsafe-inline'" not in homepage.headers['content-security-policy'].split('script-src ')[1].split(';')[0]
        await page.locator('#name').fill('Safe audit example')
        await page.locator('#email').fill('bad@@example.com')
        await page.locator('#type').select_option('Business website')
        await page.locator('#details').fill('A test enquiry that will never be sent.')
        await page.evaluate('() => {window.unexpectedDraft=false;window.open=()=>{window.unexpectedDraft=true};}')
        await page.locator('#whatsapp-enquiry').click()
        await expect(page.locator('#email')).to_have_attribute('aria-invalid', 'true')
        assert await page.evaluate('window.unexpectedDraft') is False
        # Negative probe: an unapproved inline script must not run.
        await page.evaluate("const s=document.createElement('script');s.textContent='window.unapprovedScript=true';document.body.append(s)")
        assert await page.evaluate('window.unapprovedScript') is None
        assert await page.evaluate('window.policyViolations.includes("script-src-elem")')
        result['checks'].append('Security headers/CSP allow normal operation, block unapproved inline scripts, and malformed emails cannot open drafts')

        for kind, page_name, field, heading in [
            ('service', 'service-details', 'detail-title', 'Business Strategy Advisory'),
            ('article', 'article', 'article-title', '5 Signs Your Business Needs a Clearer Growth Strategy'),
        ]:
            for value in ['constructor', '__proto__']:
                await page.goto(f'{base}/professional-demo/{page_name}.html?{kind}={value}')
                await expect(page.locator('#' + field)).to_have_text(heading)
        result['checks'].append('Sterling demo rejects inherited property names in service/article query selections without runtime errors')
        for name in ['services', 'portfolio', 'about', 'contact']:
            await page.goto(f'{base}/{name}.html?service=Website%20Development')
            await expect(page).to_have_url(f'{base}/index.html?service=Website%20Development#{name}')
            await expect(page.locator('#details')).to_have_value('Interested in: Website Development\n\n')
            assert await page.evaluate('window.policyViolations') == []
        result['checks'].append('All four legacy HTML redirects preserve enquiry queries under CSP')

        # Confirm every approved service and both pricing categories work without executing scripts.
        for width in [1440, 390]:
            nojs = await browser.new_context(java_script_enabled=False, viewport={'width': width, 'height': 900})
            fallback = await nojs.new_page()
            await fallback.goto(base + '/')
            await expect(fallback.get_by_role('navigation', name='Page sections')).to_be_visible()
            # Playwright's text selector deliberately skips noscript subtrees; inspect their elements directly.
            for index, text in enumerate(['Product-led storefronts', 'Full-stack applications', 'Tailored systems']):
                article = fallback.locator('noscript article').nth(index)
                await expect(article).to_be_visible()
                await expect(article).to_contain_text(text)
            for index, text in enumerate(['Essential Portfolio', 'Professional Portfolio', 'Advanced Portfolio']):
                heading = fallback.locator('noscript .plan-card h3').nth(index)
                await expect(heading).to_be_visible()
                await expect(heading).to_contain_text(text)
            await expect(fallback.locator('#enquiry-form')).to_be_hidden()
            await expect(fallback.locator('a[href="mailto:pmsdigitalsolutions63@gmail.com"]').first).to_be_visible()
            assert await fallback.evaluate('document.documentElement.scrollWidth <= innerWidth')
            await fallback.goto(base + '/')
            await fallback.get_by_role('navigation', name='Page sections').get_by_role('link', name='Services', exact=True).click()
            assert fallback.url.endswith('#services')
            await fallback.screenshot(path=str(OUT / f'no-javascript-{width}.png'))
            await nojs.close()
        result['checks'].append('No JavaScript at desktop/mobile: all services, both package categories, navigation, direct contact and no GET form submission')

        # Compare the real build to the frozen pre-change site at matching viewports/sections.
        if (BASELINE / 'index.html').is_file():
            assert (BASELINE / 'style.css').read_bytes() == (ROOT / 'dist/style.css').read_bytes()
            for original in (BASELINE / 'assets').rglob('*'):
                if original.is_file():
                    assert original.read_bytes() == (ROOT / 'dist/assets' / original.relative_to(BASELINE / 'assets')).read_bytes()
            for width in [1440, 390]:
                height = 900 if width == 1440 else 844
                views = []
                for path in ['/baseline/', '/']:
                    view = await context.new_page()
                    await view.set_viewport_size({'width': width, 'height': height})
                    await view.goto(base + path)
                    await view.evaluate('document.fonts.ready')
                    await view.reload()
                    await view.evaluate('document.fonts.ready')
                    await view.add_style_tag(content='*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}.reveal{opacity:1!important;transform:none!important}section{content-visibility:visible!important}')
                    views.append(view)
                for section in ['home', 'services', 'pricing', 'portfolio', 'about', 'contact']:
                    pictures = []
                    layouts = []
                    for index, view in enumerate(views):
                        await view.locator('#' + section).evaluate('(el)=>el.scrollIntoView({behavior:"instant",block:"start"})')
                        await view.evaluate('document.fonts.ready')
                        # Decode visible images before the snapshot, including lazy portfolio previews.
                        await view.evaluate('Promise.all([...document.images].filter(i=>{const r=i.getBoundingClientRect();return r.top<innerHeight&&r.bottom>0}).map(i=>i.decode().catch(()=>{})))')
                        await view.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
                        layouts.append(await view.locator('#' + section).evaluate('''el => {
                          const properties = ['color','backgroundColor','fontFamily','fontSize','fontWeight','lineHeight',
                            'letterSpacing','display','visibility','opacity','transform','padding','borderRadius','borderColor',
                            'boxShadow','backgroundImage','objectFit','objectPosition','filter'];
                          return [el, ...el.querySelectorAll('*')].map(node => {
                            const rect = node.getBoundingClientRect(), style = getComputedStyle(node);
                            return {tag:node.tagName, x:rect.x, y:rect.y, width:rect.width, height:rect.height,
                              styles:properties.map(key=>style[key].replaceAll('/baseline/','/'))};
                          });
                        }'''))
                        picture = await view.screenshot(animations='disabled')
                        (OUT / f'{width}-{section}-{index}.png').write_bytes(picture)
                        pictures.append(picture)
                    assert layouts[0] == layouts[1], (width, section, layouts)
                    # Exact geometry/styles/assets are deterministic; transformed image
                    # rasterization at distinct URLs can produce different PNG bytes.
                    result['visual_comparisons'].append({'width': width, 'section': section,
                        'identical_png_bytes': pictures[0] == pictures[1], 'identical_layout_and_styles': True})
                for view in views:
                    await view.close()
        assert not failures, failures
        assert not result['errors'], result['errors']
        await browser.close()
    (OUT / 'results.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-dir', type=Path, default=BASELINE)
    BASELINE = parser.parse_args().baseline_dir.resolve()
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=str(ROOT / 'dist')))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        asyncio.run(main(f'http://127.0.0.1:{server.server_port}'))
    finally:
        server.shutdown()
        server.server_close()
