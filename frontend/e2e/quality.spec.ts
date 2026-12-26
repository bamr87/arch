import AxeBuilder from '@axe-core/playwright';
import { expect, test } from './helpers';

const PAGES = [
  '/',
  '/?new',
  '/?import',
  '/library',
  '/library/frameworks/c4-model',
  '/library/reference/web-app',
  '/m/shop',
  '/m/shop/data',
  '/m/shop/apis',
  '/m/shop/flows',
  '/m/shop/decisions',
  '/m/shop/checks',
  '/m/shop/drift',
  '/m/shop/generate',
  '/m/shop/yaml',
  '/m/estate/systems',
];

for (const colorScheme of ['light', 'dark'] as const)
  for (const path of PAGES)
    test(`${path} is accessible in the ${colorScheme} theme`, async ({ page }) => {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
      await page.goto(path);
      await page.waitForLoadState('networkidle');
      const { violations } = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
        .analyze();
      expect(
        violations.map(
          (v) =>
            `${v.id}: ${v.nodes
              .map((n) => n.target.join(' '))
              .slice(0, 4)
              .join(' | ')}`,
        ),
      ).toEqual([]);
    });

for (const path of PAGES)
  test(`${path} fits a phone`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto(path);
    await page.waitForLoadState('networkidle');
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  });
