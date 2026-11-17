/** Dependency-free Netlify build. Publish only public files, never the repository. */
import { cp, lstat, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { dirname, join, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const output = join(root, 'dist');
if (!output.startsWith(root + sep) || output !== resolve(root, 'dist')) {
  throw new Error('The publish directory must be the workspace dist directory.');
}
try {
  if ((await lstat(output)).isSymbolicLink()) throw new Error('Refusing to replace a linked publish directory.');
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}

const html = await readFile(join(root, 'index.html'), 'utf8');
function template(id) {
  const match = html.match(new RegExp(`<template id="${id}">([\\s\\S]*?)</template>`));
  if (!match) throw new Error(`Missing content template: ${id}`);
  return match[1];
}
function staticContent(content) {
  return content
    .replace(/\s(?:id="service-panel"|role="tabpanel"|aria-labelledby="[^"]*")/g, '')
    .replace(/<button\b[^>]*>[\s\S]*?<\/button>/g, '<a class="btn btn-ghost mt-10" href="#contact">Discuss your project</a>');
}
// Reuse the approved tab content; no second copy of prices or service claims to maintain.
const services = [
  ['E-commerce Solutions', 'service-template-1'],
  ['Web Applications', 'service-template-2'],
  ['Custom Digital Solutions', 'service-template-3'],
].map(([name, id]) => `<article><h3 class="h2 mt-6">${name}</h3>${staticContent(template(id))}</article>`).join('\n');
const fallbacks = {
  services: `<noscript><div class="container-x">${services}</div></noscript>`,
  'portfolio-pricing': `<noscript><div class="container-x"><h3 class="h2 mt-6">Portfolio website packages</h3>${staticContent(template('pricing-template-port'))}</div></noscript>`,
};
let built = html;
for (const [name, content] of Object.entries(fallbacks)) {
  const marker = `<!-- seo-fallback:${name} -->`;
  if (built.split(marker).length !== 2) throw new Error(`Expected one fallback marker: ${name}`);
  built = built.replace(marker, () => content);
}

await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });
for (const name of ['style.css', 'script.js', 'about.html', 'contact.html', 'portfolio.html', 'services.html', 'robots.txt', 'sitemap.xml', '_redirects', 'assets', 'professional-demo']) {
  await cp(join(root, name), join(output, name), {
    recursive: true,
    filter: source => !source.endsWith('.md'),
  });
}
await writeFile(join(output, 'index.html'), built);
// A header (rather than robots disallow) lets crawlers see and honor preview noindex.
if (['deploy-preview', 'branch-deploy'].includes(process.env.CONTEXT)) {
  await writeFile(join(output, '_headers'), '/*\n  X-Robots-Tag: noindex\n');
}
console.log('Built the static PMS site in dist, including SEO files and non-JavaScript content.');
