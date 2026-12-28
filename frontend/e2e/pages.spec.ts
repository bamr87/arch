import { box, expect, openView, properties, save, test } from './helpers';

test('a model starts from a reference design', async ({ page, request }) => {
  await page.goto('/library/reference/event-driven');
  await page.getByRole('link', { name: 'Start a model from this' }).click();
  await page.getByLabel('Name of the system').fill('From a reference');
  await page.getByRole('button', { name: 'Create' }).click();
  await expect(page.getByRole('heading', { name: 'From a reference' })).toBeVisible();
  await expect(page.locator('.react-flow__node').first()).toBeVisible();

  await page.goto('/');
  await page.getByRole('button', { name: 'Delete From a reference' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('link', { name: /From a reference/ })).toHaveCount(0);
  expect((await request.get('/api/v1/models/from-a-reference')).status()).toBe(404);
});

test('the studio shows how it is built, as a model when it is saved here', async ({ page, request }) => {
  const how = page.getByRole('link', { name: 'How this studio is built' });
  await page.goto('/');
  await how.click();
  await expect(page).toHaveURL(/\/library\/reference\/arch$/);
  await expect(page.getByRole('img', { name: 'containers.svg of arch' })).toBeVisible();

  const { body } = await (await request.get('/api/v1/library/reference/arch')).json();
  const model = await (await request.post('/api/v1/parse', { data: { text: body } })).json();
  expect((await request.post('/api/v1/models', { data: { id: 'arch', model } })).status()).toBe(201);
  await page.goto('/');
  await expect(how).toHaveAttribute('href', '/m/arch');
  await how.click();
  await page.getByRole('tab', { name: 'Containers' }).click();
  await expect(box(page, 'Studio server')).toBeVisible();
  await request.delete('/api/v1/models/arch');
});

test('a system opens the design that shows its inside', async ({ page, id, request }) => {
  const { model, revision } = await (await request.get(`/api/v1/models/${id}`)).json();
  model.elements.push({ id: 'supplier', kind: 'system', type: 'system', name: 'Supplier', external: true });
  await request.put(`/api/v1/models/${id}`, { data: model, headers: { 'If-Match': revision } });
  await page.goto(`/m/${id}?select=supplier`);
  await properties(page).getByText('Links', { exact: true }).click();
  await properties(page).getByLabel('Design', { exact: true }).selectOption(id);
  await properties(page).getByRole('link', { name: 'Open its design' }).click();
  await expect(page).toHaveURL(new RegExp(`/m/${id}$`));
});

test('the designs of a landscape are compared, made and brought up to date', async ({ page, request }) => {
  await page.goto('/m/estate');
  await page.getByRole('link', { name: 'Systems' }).click();
  await page.getByRole('button', { name: 'code', exact: true }).click();
  await page.getByRole('button', { name: 'Compare', exact: true }).click();
  await expect(page.getByText('has none of these systems')).toBeVisible();
  await page.getByText('Compared with').click();
  await page.getByRole('button', { name: 'estate', exact: true }).click();
  await page.getByRole('button', { name: 'Compare', exact: true }).click();
  await expect(page.getByText('0 of 2 designs match their code, 2 to bring up to date')).toBeVisible();
  const row = (name: string) => page.getByRole('row').filter({ has: page.getByRole('rowheader', { name }) });

  // Each difference can be seen on its own before anything is taken.
  await row('till').getByRole('link', { name: '1 difference' }).click();
  await expect(page.getByText('db (container) is not in the model')).toBeVisible();
  await page.goBack();

  await row('till').getByRole('button', { name: 'Take the code’s side of till' }).click();
  await expect(row('till').getByText('Updated')).toBeVisible();
  const till = await (await request.get('/api/v1/models/till')).json();
  expect(till.model.elements.map((e: { id: string }) => e.id)).toEqual(['till', 'web', 'db']);

  await row('stock').getByRole('button', { name: 'Make it of stock' }).click();
  await expect(row('stock').getByText('Made')).toBeVisible();
  await page.reload();
  await expect(page.getByText('2 of 2 designs match their code')).toBeVisible();
  await row('stock').getByRole('link', { name: '1', exact: true }).click();
  await expect(page.getByLabel('Title')).toHaveValue('Count every night');
  await expect(page.getByText('docs/adr/0001-count-every-night.md')).toBeVisible();
});

test('code from this computer becomes a model', async ({ page, request }) => {
  await page.goto('/?import');
  await page.getByLabel('Files of code').setInputFiles([
    {
      name: 'compose.yml',
      mimeType: 'text/yaml',
      buffer: Buffer.from('services: {front: {image: x, depends_on: [db]}, db: {image: "postgres:18"}}'),
    },
    { name: '.env', mimeType: 'text/plain', buffer: Buffer.from('TOKEN=secret') },
  ]);
  await expect(page.getByText('1 files from your selection, 1 left out.')).toBeVisible();
  await page.getByRole('button', { name: 'Read the code' }).click();
  await expect(page.getByText('3 elements, 1 relations')).toBeVisible();
  await page.getByRole('button', { name: 'Create the model' }).click();
  await expect(page).toHaveURL(/\/m\//);
  await page.getByRole('tab', { name: 'Containers' }).click();
  await expect(box(page, 'front')).toBeVisible();
  await request.delete(`/api/v1/models/${page.url().split('/').at(-1)}`);
});

test('differences with the code can be taken into the design', async ({ page, id }) => {
  await page.goto(`/m/${id}/drift`);
  await page.getByRole('button', { name: 'code', exact: true }).click();
  await page.getByRole('button', { name: 'shop', exact: true }).click();
  await page.getByRole('button', { name: 'Compare' }).click();
  const mailer = page.getByRole('button', { name: 'Add to the design: mailer (container)' });
  await mailer.click();
  // What comes with it shows next: the design now has both ends of the mailer's relation.
  await expect(page.getByRole('listitem').filter({ hasText: /^relation/ })).toHaveCount(1);
  await expect(mailer).toHaveCount(0);
  await expect(page.getByText('Not saved')).toBeVisible();
});

test('a relation that only the code has is added to the design', async ({ page, id }) => {
  await page.goto(`/m/${id}/drift`);
  await page.getByRole('button', { name: 'code', exact: true }).click();
  await page.getByRole('button', { name: 'shop', exact: true }).click();
  await page.getByRole('button', { name: 'Compare' }).click();
  await page.getByRole('button', { name: 'Add to the design: mailer (container)' }).click();
  const relation = page.getByRole('listitem').filter({ hasText: /^relation/ });
  await expect(relation).toHaveCount(1);
  await relation.getByRole('button', { name: /^Add to the design/ }).click();
  await expect(page.getByText('The model matches the code.')).toBeVisible();
});

test('a large data model is drawn around one entity, and whole on request', async ({ page, id, request }) => {
  const { model, revision } = await (await request.get(`/api/v1/models/${id}`)).json();
  for (let n = 0; n < 12; n++)
    model.entities.push({ ...model.entities[0], id: `more-${n}`, name: `More${n}` });
  await request.put(`/api/v1/models/${id}`, { data: model, headers: { 'If-Match': revision } });
  await page.goto(`/m/${id}/data?select=more-3`);
  const drawing = page.getByRole('img', { name: 'Entity diagram' });
  await expect(drawing).toContainText('More3');
  await expect(drawing).not.toContainText('More4');
  await page.getByRole('button', { name: /^Show all/ }).click();
  await expect(drawing).toContainText('More4');
  // Wide as it is, its text stays large enough to read, and the rest is a scroll away.
  const scale = await drawing
    .locator('svg')
    .first()
    .evaluate((svg: SVGSVGElement) => svg.getBoundingClientRect().width / svg.viewBox.baseVal.width);
  expect(scale).toBeGreaterThan(0.59);
  expect(await drawing.evaluate((el) => el.scrollWidth > el.clientWidth && el.scrollLeft > 0)).toBe(true);
});

test('data, operations and flows feed what is generated', async ({ page, id }) => {
  await page.goto(`/m/${id}/data`);
  await page.getByRole('button', { name: 'Add a field' }).click();
  const field = page.getByLabel('Name of field', { exact: true });
  await field.fill('nickname');
  await field.press('Enter');
  await expect(page.getByRole('img', { name: 'Entity diagram' })).toContainText('nickname');

  await page.getByRole('link', { name: 'APIs' }).click();
  await page.getByRole('button', { name: 'Add an operation' }).click();
  await page.getByLabel('Path of GET /things').fill('/coupons');
  await page.getByLabel('Path of GET /things').press('Enter');

  await page.getByRole('link', { name: 'Flows' }).click();
  await page.getByLabel('Step 1 message').fill('fills the cart');
  await page.getByLabel('Step 1 message').press('Enter');
  await expect(page.getByRole('img', { name: /^Sequence diagram/ })).toContainText('fills the cart');

  await page.getByRole('link', { name: 'Generate' }).click();
  await page.getByRole('button', { name: 'SQL schema' }).click();
  await expect(page.getByRole('region', { name: 'db.sql' })).toContainText('nickname');
  await page.getByLabel('Dialect').selectOption('sqlite');
  await expect(page.getByRole('region', { name: 'db.sql' })).toContainText('nickname');
  await page.getByRole('button', { name: 'OpenAPI', exact: true }).click();
  await expect(page.getByRole('region', { name: 'api.openapi.json' })).toContainText('/coupons');
  const file = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download all' }).click();
  expect((await file).suggestedFilename()).toBe('openapi.zip');
});

test('a public site is made from a design and its repository, and can be walked through', async ({
  page,
  id,
}) => {
  await page.goto(`/m/${id}/generate`);
  await page.getByRole('button', { name: 'Public site' }).click();
  const preview = page.frameLocator('iframe[title^="Preview of"]');
  await page.getByRole('button', { name: 'index.html', exact: true }).click();
  await expect(preview.getByRole('heading', { level: 1, name: `Shop ${id}` })).toBeVisible();
  await expect(page.getByRole('button', { name: /^documents\// })).toHaveCount(0);

  await page.getByRole('button', { name: 'Add its repository' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'code', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'shop', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Done' }).click();
  await expect(page.getByRole('button', { name: 'documents/README.html' })).toBeVisible();
  await preview.getByRole('link', { name: 'Governance' }).first().click();
  await expect(page.getByRole('region', { name: 'governance.html' })).toBeVisible();
  await expect(preview.getByRole('heading', { level: 1, name: 'Governance' })).toBeVisible();

  await page.getByLabel('Address it will have').fill('https://acme.test/shop/');
  await page.getByLabel('Address it will have').press('Enter');
  await expect(page.getByRole('button', { name: 'sitemap.xml' })).toBeVisible();
});

test('a finding is shown, accepted with a reason, and reopened', async ({ page, id }) => {
  await openView(page, id);
  await box(page, 'Shop database').click();
  await properties(page).getByLabel('Trust zone').selectOption('public');
  await page.getByRole('link', { name: /^Checks/ }).click();
  const finding = page.getByRole('article').filter({ hasText: 'Shop database' }).first();
  await finding.getByRole('button', { name: 'Accept' }).click();
  await page.getByLabel('Why is this fine?').fill('Only in this test.');
  await page.getByRole('dialog').getByRole('button', { name: 'Accept' }).click();
  await expect(page.getByText('Only in this test.')).toBeVisible();
  await page.getByRole('button', { name: 'Reopen' }).click();
  await finding.getByRole('button', { name: 'Show' }).click();
  await expect(properties(page).getByRole('heading', { name: 'Shop database' })).toBeVisible();
});

test('YAML is checked while it is typed, and comments survive a save', async ({ page, id, request }) => {
  await page.goto(`/m/${id}/yaml`);
  const editor = page.locator('.cm-content');
  await expect(editor).toContainText('schema: arch-model/v1');
  await editor.click();
  await page.keyboard.press('ControlOrMeta+Home');
  await page.keyboard.type('nonsense: 1\n');
  await expect(page.getByText('The rest of the studio shows the last valid version.')).toBeVisible();
  for (let i = 0; i < 12; i++) await page.keyboard.press('Backspace');
  await page.keyboard.type('# kept by hand\n');
  await expect(page.getByText('This file is the model.')).toBeVisible();
  await expect(page.getByText('Not saved')).toBeVisible();
  await save(page);
  await page.getByRole('link', { name: 'Design' }).click();
  await properties(page).getByLabel('Owner').fill('someone else');
  await properties(page).getByLabel('Owner').press('Enter');
  await save(page);
  const { text } = await (await request.get(`/api/v1/models/${id}/text`)).json();
  expect(text).toMatch(/^# kept by hand\n/);
  expect(text).toContain('owner: someone else');
});

test('a decision written in the studio becomes a record', async ({ page, id }) => {
  await page.goto(`/m/${id}/decisions`);
  await page.getByRole('button', { name: 'Add a decision' }).click();
  await page.getByLabel('Title').fill('Use one region');
  await page.getByLabel('Context').fill('Two regions cost twice as much.');
  await page.getByRole('link', { name: 'Generate' }).click();
  await page.getByRole('button', { name: 'Decision records' }).click();
  await page.getByRole('button', { name: /use-one-region|new-decision/ }).click();
  await expect(page.getByRole('heading', { name: /Use one region/ })).toBeVisible();
});

test('the command palette finds elements, pages and actions', async ({ page, id }) => {
  await openView(page, id);
  await page.keyboard.press('ControlOrMeta+k');
  await page.getByPlaceholder(/^Find an element/).fill('worker');
  await page.keyboard.press('Enter');
  await expect(properties(page).getByRole('heading', { name: 'Order worker' })).toBeVisible();
  await page.keyboard.press('ControlOrMeta+k');
  await page.getByPlaceholder(/^Find an element/).fill('dark theme');
  await page.keyboard.press('Enter');
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
});

test('an unknown address and an unknown model both say so', async ({ page }) => {
  await page.goto('/nowhere');
  await expect(page.getByRole('heading', { name: 'There is no page here' })).toBeVisible();
  await page.goto('/m/never-made');
  await expect(page.getByRole('heading', { name: 'There is no model called never-made' })).toBeVisible();
});
