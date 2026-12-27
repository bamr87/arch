import { box, expect, openView, properties, save, test } from './helpers';

test('an element picked in the outline can be changed, undone and saved', async ({ page, id }) => {
  await openView(page, id);
  await page.getByRole('tab', { name: 'Outline' }).click();
  await page.getByRole('button', { name: 'Shop API', exact: true }).click();
  await expect(box(page, 'Shop API')).toHaveClass(/selected/);

  const name = properties(page).getByLabel('Name', { exact: true });
  await name.fill('Orders API');
  await name.press('Enter');
  await expect(box(page, 'Orders API')).toBeVisible();
  await expect(page.getByText('Not saved')).toBeVisible();

  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Undo/ }).click();
  await expect(box(page, 'Shop API')).toBeVisible();
  await page.getByRole('button', { name: /^Redo/ }).click();
  await save(page);
  await page.reload();
  await page.getByRole('tab', { name: 'Containers' }).click();
  await expect(box(page, 'Orders API')).toBeVisible();
});

test('a new id is carried into relations, operations and flows', async ({ page, id, request }) => {
  await openView(page, id);
  await box(page, 'Shop API').click();
  const field = properties(page).getByLabel('Id', { exact: true });
  await field.fill('web');
  await expect(properties(page).getByRole('alert')).toHaveText('Another element has this id');
  await field.fill('orders-api');
  await field.press('Enter');
  await save(page);
  const { model } = await (await request.get(`/api/v1/models/${id}`)).json();
  expect(JSON.stringify(model)).not.toContain('"api"');
  expect(model.operations[0].element).toBe('orders-api');
});

test('shapes are added by click and by drag, connected, and removed with undo', async ({ page, id }) => {
  await openView(page, id);
  await page.getByRole('button', { name: 'Cache' }).click();
  await expect(box(page, 'New cache')).toBeVisible();
  await expect(properties(page).getByRole('heading', { name: 'New cache' })).toBeVisible();

  const group = page.locator('.react-flow__node-area').first();
  const area = (await group.boundingBox())!;
  await page.getByRole('button', { name: 'Search index' }).dragTo(page.locator('.react-flow__pane'), {
    targetPosition: { x: 420, y: 120 },
  });
  await expect(box(page, 'New search index')).toBeVisible();
  expect(area.width).toBeGreaterThan(0);

  const from = box(page, 'Shop API');
  await from.hover();
  await from
    .locator('.react-flow__handle-bottom')
    .dragTo(box(page, 'New cache').locator('.react-flow__handle-top'), {
      force: true,
    });
  await expect(properties(page).getByRole('heading', { name: 'Shop API uses New cache' })).toBeVisible();

  await box(page, 'New cache').click();
  await page.keyboard.press('Delete');
  await expect(box(page, 'New cache')).toHaveCount(0);
  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(box(page, 'New cache')).toBeVisible();
});

test('a dragged box stays where it was put, until the view is tidied', async ({ page, id }) => {
  await openView(page, id, 'Context');
  const target = box(page, 'Payment provider');
  const start = (await target.boundingBox())!;
  await page.mouse.move(start.x + 60, start.y + 20);
  await page.mouse.down();
  await page.mouse.move(start.x + 60, start.y + 180, { steps: 8 });
  await page.mouse.up();
  await save(page);
  await page.reload();
  await expect(target).toBeVisible();
  const other = (await box(page, 'Customer').boundingBox())!;
  await expect.poll(async () => (await target.boundingBox())!.y - other.y).toBeGreaterThan(60);
  await page.getByRole('button', { name: /^Tidy up/ }).click();
  await expect
    .poll(async () =>
      Math.abs((await target.boundingBox())!.y - (await box(page, 'Customer').boundingBox())!.y),
    )
    .toBeLessThan(5);
});

test('a lens recolours the canvas and explains itself', async ({ page, id }) => {
  await openView(page, id);
  await page.getByLabel('Colour by').selectOption('zone');
  const legend = page.locator('.react-flow__panel').filter({ hasText: 'not set' });
  await expect(legend).toContainText('restricted');
  await expect(legend).toContainText('dmz');
});

test('a view downloads as SVG and PNG', async ({ page, id }) => {
  await openView(page, id);
  for (const kind of ['SVG', 'PNG']) {
    const file = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Download this view' }).click();
    await page.getByRole('menuitem', { name: `Download as ${kind}` }).click();
    expect((await file).suggestedFilename()).toBe(`containers.${kind.toLowerCase()}`);
  }
});

test('a view of picked elements shows them, and its long list stays inside the panel', async ({
  page,
  id,
}) => {
  await openView(page, id);
  await page.getByRole('button', { name: 'Add a view' }).click();
  await properties(page).getByLabel('Shows', { exact: true }).selectOption('custom');
  await properties(page)
    .getByLabel(/^Elements:/)
    .click();
  for (const name of ['Customer', 'Web app', 'Shop API', 'Order worker', 'Shop database'])
    await properties(page).getByRole('checkbox', { name, exact: true }).check();
  await expect(page.locator('.react-flow__node')).toHaveCount(5);
  const inside = await properties(page).evaluate((e) => e.scrollWidth <= e.clientWidth);
  expect(inside).toBe(true);
});

test('leaving with unsaved changes asks first', async ({ page, id }) => {
  await openView(page, id);
  await page.getByRole('button', { name: 'Worker', exact: true }).click();
  await page.getByRole('link', { name: 'Library' }).click();
  const ask = page.getByRole('dialog', { name: 'Leave without saving?' });
  await ask.getByRole('button', { name: 'Stay' }).click();
  await expect(box(page, 'New worker')).toBeVisible();
  await page.getByRole('link', { name: 'Library' }).click();
  await ask.getByRole('button', { name: 'Save and leave' }).click();
  await expect(page).toHaveURL(/library/);
});

test('a save over someone else’s change is refused until the person decides', async ({
  page,
  id,
  request,
}) => {
  await openView(page, id);
  await page.getByRole('button', { name: 'Worker', exact: true }).click();
  await expect(page.getByText('Not saved')).toBeVisible();
  const { model, revision } = await (await request.get(`/api/v1/models/${id}`)).json();
  const theirs = { ...model, description: 'Theirs' };
  await request.put(`/api/v1/models/${id}`, { data: theirs, headers: { 'If-Match': revision } });
  await expect(page.getByText('and the file has changed')).toBeVisible();
  await page.keyboard.press('ControlOrMeta+s');
  const ask = page.getByRole('dialog', { name: 'The file changed on disk' });
  await ask.getByRole('button', { name: 'Load theirs' }).click();
  await expect(properties(page).getByLabel('Description')).toHaveValue('Theirs');
});
