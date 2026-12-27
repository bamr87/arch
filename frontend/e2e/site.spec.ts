import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './helpers';

/** The public site of this repository, built once and opened from disk, where it has to work too. */
const root = resolve(import.meta.dirname, '../..');
const python = process.env.PYTHON ?? join(root, 'backend/.venv/bin/python');
let folder = '';
const at = (page: string) => pathToFileURL(join(folder, page)).href;

test.beforeAll(() => {
  folder = mkdtempSync(join(tmpdir(), 'arch-site-'));
  execFileSync(python, ['-m', 'archstudio', 'site', root, '-o', folder, '--name', 'arch'], { stdio: 'pipe' });
});
test.afterAll(() => rmSync(folder, { recursive: true, force: true }));

const PAGES = [
  'index.html',
  'architecture.html',
  'views/containers.html',
  'parts/archstudio.html',
  'flows/conflict.html',
  'views/backend.html',
  'api.html',
  'documents/index.html',
  'documents/docs/guide.html',
  'graph.html',
  'decisions/index.html',
  'governance.html',
  'about.html',
  'agents.html',
  'map.html',
  '404.html',
];

for (const colorScheme of ['light', 'dark'] as const)
  test(`every kind of page is accessible in the ${colorScheme} theme`, async ({ page }) => {
    test.setTimeout(90_000);
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    const found: string[] = [];
    for (const path of PAGES) {
      await page.goto(at(path));
      const { violations } = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
        // Without this it fetches the style sheets again, which a page opened from disk may not.
        .options({ preload: false })
        .analyze();
      found.push(
        ...violations.map((v) => `${path}: ${v.id}: ${v.nodes.map((n) => n.target.join(' '))[0] ?? ''}`),
      );
    }
    expect(found).toEqual([]);
  });

test('every kind of page fits a phone', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  for (const path of PAGES) {
    await page.goto(at(path));
    expect(await page.evaluate(() => document.documentElement.scrollWidth), path).toBeLessThanOrEqual(390);
  }
});

test('a reader gets from a drawing to a part, its code and its decisions', async ({ page }) => {
  await page.goto(at('index.html'));
  await page
    .getByRole('link', { name: /Architecture/ })
    .first()
    .click();
  await page.getByRole('link', { name: 'Containers' }).first().click();
  await page.locator('svg a').filter({ hasText: 'Studio server' }).first().click();
  await expect(page.getByRole('heading', { level: 1, name: 'Studio server' })).toBeVisible();
  await page.keyboard.press('/');
  await page.getByRole('dialog').getByRole('searchbox').fill('yaml files in git');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1, name: /Keep models as YAML files/ })).toBeVisible();
});

test('the graph shows what a thing is tied to', async ({ page }) => {
  await page.goto(at('graph.html'));
  await page.getByLabel('Find').fill('store');
  await page.getByLabel('Find').press('Enter');
  await expect(page.getByRole('link', { name: /Keep models as YAML files/ }).first()).toBeVisible();
});

test('without JavaScript everything can still be read', async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto(at('graph.html'));
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await page.getByText(/^Parts \(/).click();
  await expect(page.getByRole('link', { name: 'Studio server' }).first()).toBeVisible();
  await context.close();
});
