import { expect, type Page, test as base } from '@playwright/test';

/** Every test gets a model of its own, and fails on anything the browser reports as an error. */
export const test = base.extend<{ id: string; errors: string[] }>({
  id: async ({ request }, use, info) => {
    const id = `t-${info.testId.slice(-12).replace(/[^a-z0-9]/g, '')}-${info.retry}`;
    const shop = await (await request.get('/api/v1/models/shop')).json();
    const made = await request.post('/api/v1/models', {
      data: { id, model: { ...shop.model, name: `Shop ${id}` } },
    });
    expect(made.status()).toBe(201);
    await use(id);
    await request.delete(`/api/v1/models/${id}`);
  },
  errors: [
    async ({ page }, use) => {
      const errors: string[] = [];
      page.on('pageerror', (e) => errors.push(e.message));
      page.on('console', (m) => {
        // The browser logs every refused request. The tests that provoke one check what the page says.
        if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) errors.push(m.text());
      });
      await use(errors);
      expect(errors).toEqual([]);
    },
    { auto: true },
  ],
});
export { expect };

export async function openView(page: Page, id: string, view = 'Containers') {
  await page.goto(`/m/${id}`);
  await page.getByRole('tab', { name: view, exact: true }).click();
  await expect(page.locator('.react-flow__node').first()).toBeVisible();
}

export const box = (page: Page, name: string) =>
  page.locator('.react-flow__node').filter({ hasText: name }).last();
export const properties = (page: Page) => page.getByRole('complementary', { name: 'Properties' });
export const save = async (page: Page) => {
  const stored = page.waitForResponse((r) => r.request().method() === 'PUT' && r.ok());
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await stored;
  await expect(page.getByRole('button', { name: 'Save', exact: true })).toBeDisabled();
};
