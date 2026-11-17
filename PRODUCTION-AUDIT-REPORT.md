# PMS Digital Solutions: final production audit

17 November 2026. Branch: `maintenance/production-audit`. Base: `5bbd74a`, the existing local SEO implementation. That SEO work is included in this branch and has not been merged or deployed.

## Findings and fixes

No Critical issue was identified. The PMS site is already well optimized; its stylesheet, fonts, artwork, pricing, business copy, animations and resource-loading strategy were preserved. No speculative CSS cleanup or framework change was made.

| Severity | Confirmed finding | Resolution |
| --- | --- | --- |
| High, development tooling | npm identified advisories in the separate IslandTrail demo's Vite and source-map-js packages. These packages are not PMS production dependencies. | Lockfile-only security patches: Vite 6.4.3 to 6.4.6; source-map-js 1.2.1 to 1.2.2. Only those two package entries changed; package.json and all other versions are unchanged. Final npm audit: zero known vulnerabilities. |
| Medium | The live PMS homepage had no CSP, nosniff, frame, referrer or permissions response policies. | Added conservative headers and a generated CSP. Scripts remain local; approved inline script/stylesheet-loader hashes preserve existing behavior. Unapproved inline script execution is blocked in browser tests. |
| Medium, retained legacy code | `api/contact.js` threw on non-string inputs and unhandled provider/network failures, had no request-field bounds or fetch timeout, and returned provider diagnostics to callers. | Added type/length/email/control-character validation, escaped-content regression coverage, a 10-second provider timeout, generic errors and no-store responses. All tests mock fetch; no email was sent. The handler remains excluded from Netlify output and is not the current website's form backend. |
| Low, lead reliability | The custom email validator accepted addresses such as `bad@@example.com`. | Require exactly one @ in the email pattern; invalid input cannot open an enquiry draft. Valid enquiry behavior is unchanged. |
| Low | W3C identified five HTML/ARIA structural errors: unscoped fallback styles in body and two decorative list items with conflicting presentation roles. | Moved the no-JavaScript style block into head and removed the two roles while preserving aria-hidden and layout. Structural errors are now zero. |
| Low, static demo | Sterling service/article selectors accepted inherited object keys such as `constructor` and `__proto__`, causing runtime errors. | Restrict selections to own properties and retain the normal default page for unknown selections. |
| Low, tests | Demo mobile tests waited indefinitely for lazy images that were never requested by scrolling directly to the footer; generated QA screenshots appeared as untracked files. | Request those images explicitly in the asset-check test, preserving production lazy loading. Ignore generated `showcase/qa/` output. |

The package advisories are documented in the [Vite/launch-editor advisory](https://github.com/advisories/GHSA-587h-7wmj-h5pm) and [source-map-js advisory](https://github.com/advisories/GHSA-68fv-2mgg-jv7q). The full npm before/after results are saved under `.local/production-audit/`.

## Files changed

- `script.js`: the email validation correction only.
- `index.html`: the fallback stylesheet relocation and two decorative-role corrections only.
- `netlify.toml`: nosniff, frame denial, strict-origin referrer policy and unused camera/microphone/geolocation restrictions.
- `scripts/build-site.mjs`: generates CSP hashes from published inline scripts, normalizes HTML line endings, permits the existing stylesheet handler, and preserves preview noindex behavior.
- `api/contact.js`: defensive validation and handled upstream failures; no delivery-provider or recipient change.
- `professional-demo/js/main.js`: own-property checks for service/article lookups.
- `travel-website/package-lock.json`: the two security patches; `travel-website/tests/website.spec.js` and `.gitignore`: reliable asset checks and ignored test output.
- `tests/contact-api.test.cjs`: fully mocked API regressions; `tests/check-seo-browser.py`: CSP/negative injection checks, malformed email and legacy/demo regressions, and frozen-build comparisons. `tests/check-seo.py` drops an implementation-specific noscript count now covered by browser behavior checks.
- `README.md` and this report: operating and audit notes.

Unused-code review found no safe, worthwhile production removal. CSS layers and overrides implement the current visual refinements; embedded critical CSS is intentional. Runtime JavaScript has no unnecessary console logging or third-party script loading. Its innerHTML/insertAdjacentHTML calls use fixed SVG strings, while user/query text goes into value/textContent or URI-encoded drafts. The independent demo's lint/build checks found no unused imports or broken references. Unused archived artwork was retained because it is not fetched by the current page and deleting it would offer no demonstrated loading benefit.

## Security and deployment verification

The generated policy restricts scripts to self and approved hashes, blocks plugin objects and framing, disallows base elements, and limits images/fonts/connections to the existing requirements. Inline styles remain allowed because the present design uses them extensively; script `unsafe-inline` and `unsafe-eval` are not allowed. The narrow `unsafe-hashes` permission preserves the existing asynchronous stylesheet event handler. [CSP hash guidance](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src)

Security headers are exercised by the local browser fixture, using the declarations that Netlify will apply. Netlify supports generated `_headers` files in the publish directory. [Netlify custom headers](https://docs.netlify.com/manage/routing/headers/)

Read-only production checks confirmed:

- HTTPS apex and www/HTTP redirect behavior work. Netlify already serves HSTS with max-age=31536000; this was preserved.
- Environment and Git paths checked (`/.env`, `/resend.env`, `/.git/config`) return 404. Common literal credential/private-key patterns were absent from tracked source and the matching Git-history scan; ignored environment files were never printed. This is a pattern-based review, not a guarantee that every possible secret format is detectable.
- `/api/contact.js` currently returns HTTP 200 as public JavaScript source. No file contents or credentials were retrieved by that check. The existing allowlisted build excludes it, so the approved deployment will stop publishing it as a static asset.
- Current HTML, JavaScript and fonts use Netlify's revalidating cache policy. Unhashed filenames were not assigned long immutable caching. Asset paths and MIME types are valid.
- robots.txt and sitemap.xml still return 404 on the live deployment. They are present and valid in this branch's publish output, pending approval and deployment of the prior SEO work.

No DNS, certificates, nameservers, account settings or production infrastructure were changed. Existing Vercel deployment settings were preserved. Grammarly/extension behavior was not accommodated in website code; Chrome tests use isolated browser contexts.

## SEO, functionality and visual checks

Passed:

- Static PMS build and dependency-free SEO tests: one canonical and H1, unique metadata, correct production URLs, valid JSON-LD with one Organization and four Services, valid XML sitemap containing only the homepage, permissive robots rules, local resources and fragment links, and exclusion of non-public source/environment files.
- Generated security headers coexist with noindex in deploy-preview and branch-deploy builds. The final production-context output has CSP and no global noindex.
- Original PMS regression suite: all 12 check groups, including 320-1440px layouts, desktop/touch/mobile navigation, keyboard focus, internal scrolling, all service selections, both pricing categories/currencies, portfolio filters, quote prefills, validation and email/WhatsApp draft feedback.
- Built-site browser checks with CSP enforced: normal interactions, blocked unapproved inline scripts, malformed email rejection, four legacy redirects with query-prefilled enquiries, no-JavaScript services/pricing/navigation/contact, and safe handling of inherited demo query values.
- Nine IslandTrail tests: 390/430/768/1024/1440px pages, images, navigation/history, inquiry validation, keyboard/lightbox behavior and automated accessibility. Demo forms are explicitly labelled and send/store nothing.
- All nine linked portfolio destinations returned HTTP 200. Direct WhatsApp and the reference links checked also responded successfully.
- Two Node API test groups cover malformed requests, method/config failures, mocked provider success/rejection, network/timeout/non-JSON failures and HTML escaping. No real provider call, customer enquiry or message was sent.
- JavaScript syntax, Python compilation, demo ESLint/build and Git whitespace checks.

Visual verification compared the frozen pre-audit build with the final build for six sections at 1440px and 390px. Every checked element had identical geometry and sampled computed styling; CSS and all asset bytes were unchanged. Eleven of twelve PNGs were byte-identical in the final run. Image-containing desktop views showed capture/rasterization differences across repeated runs, while computed geometry/styles and source artwork matched; those screenshots were visually reviewed. The test records PNG equality separately rather than treating encoding/raster differences as a layout defect.

W3C now reports zero HTML/ARIA structural errors. Its 74 CSS diagnostics against unchanged generated critical CSS remain; examples include modern @property syntax, custom-property transitions and margin-trim feature probes. These were not used as a reason to rewrite working visual CSS. Informational void-element slash messages also remain.

## Equivalent local performance comparison

Three cold-cache runs per profile with the same Chrome, gzip server and measurement script; mobile uses 390px, 1.6 Mbps, 150 ms latency and 4x CPU slowdown. No other browser test suite ran during these measurements.

| Profile | LCP before / after | CLS before / after | Startup long-task blocking before / after |
| --- | --- | --- | --- |
| Desktop | 0.168 / 0.188 s | 0.000 / 0.000 | 37 / 1 ms |
| Simulated mobile | 1.640 / 1.468 s | 0.001 / 0.000 | 506 / 221 ms |

Compressed content size changed by five bytes per profile. Local LCP/CLS remain within their targets; small timings and blocking differences should not be attributed causally to these fixes. The security headers were behavior-tested separately; the performance server does not model the Netlify edge or its header compression.

The user's Lighthouse 100/100/100/100 and Agentic Browsing 2/2 results are retained as the supplied baseline, not newly reproduced scores. The custom startup blocking measure is neither Lighthouse TBT nor INP. Cold automated interaction samples can exceed 200 ms; field INP remains unverified. No real-user performance guarantee is made.

## Outstanding owner actions

1. Review this maintenance branch together with its base SEO commit. Nothing was pushed, merged or deployed. Approve the existing Netlify project's deployment before these changes can affect production.
2. After deployment, check the live CSP/header responses, asynchronous styles, old `.html` and extensionless redirects with enquiry query parameters, contact draft actions, and real mobile/desktop rendering. Confirm robots.txt/sitemap.xml return 200; `/api/contact.js` and unknown/source URLs should return 404.
3. Complete Search Console/Bing verification and sitemap submission using `SEO-AEO-REPORT.md`. No account verification or indexing outcome is claimed by this audit.
4. The current enquiry flow intentionally opens drafts for the visitor to review and send; it is not automatic delivery. Verify real email/WhatsApp app handoff on representative devices yourself. No live enquiry was sent during testing.
5. If the old Vercel contact endpoint is still used elsewhere, review its deployment/configuration and provider-side abuse controls before relying on it. Repository fixes do not patch an already-running old deployment. The current static PMS form needs no server CAPTCHA because it does not send to an anonymous backend. No infrastructure was changed to retire or protect that old service.
6. Rerun Lighthouse under the original comparable conditions after approved deployment, and monitor field Core Web Vitals. Plan a separate supported-toolchain review for the demo; npm warned that its current ESLint version is out of support, but this audit avoided unrelated major upgrades.

Evidence is in ignored `.local/production-audit/`, `.local/seo-checks/` and `.local/design-checks/`. The local commit is named `Address production audit security and reliability findings`; the final handoff provides its hash.
