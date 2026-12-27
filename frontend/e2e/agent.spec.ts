import type { APIRequestContext } from '@playwright/test';
import { box, expect, openView, properties, save, test } from './helpers';

/** Call a tool of the MCP server on the running studio, the way an agent does. */
async function tool(request: APIRequestContext, name: string, args: object): Promise<string[]> {
  const answer = await request.post('/mcp', {
    data: { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } },
    headers: { Accept: 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-06-18' },
  });
  const { result } = await answer.json();
  const text = result.content.map((c: { text: string }) => c.text);
  expect(result.isError ?? false, text.join()).toBe(false);
  return text;
}

test('what an agent saves shows in the open studio, and undo takes it back', async ({
  page,
  id,
  request,
}) => {
  await openView(page, id);
  await box(page, 'Shop database').click();
  const [, revision] = await tool(request, 'get_model', { model: id });
  await tool(request, 'edit_model', {
    model: id,
    revision: revision.replace('revision: ', ''),
    edits: [{ op: 'put', section: 'elements', id: 'api', fields: { name: 'Agent API' } }],
  });
  await expect(box(page, 'Agent API')).toBeVisible();
  await expect(page.getByText('Someone else saved this model')).toBeVisible();
  await expect(page.getByText('Saved', { exact: true })).toBeVisible();
  await expect(properties(page).getByRole('heading', { name: 'Shop database' })).toBeVisible();

  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: /^Undo/ }).click();
  await expect(box(page, 'Shop API')).toBeVisible();
  await save(page);
  const [text] = await tool(request, 'get_model', { model: id });
  expect(text).toContain('name: Shop API');
});

test('a link from an agent opens what it means', async ({ page, id, request }) => {
  const open = async (args: object) => {
    const [link] = await tool(request, 'studio_link', { model: id, ...args });
    const { pathname, search } = new URL(link);
    await page.goto(pathname + search);
  };
  await open({ view: 'containers', select: ['api'] });
  await expect(page.getByRole('tab', { name: 'Containers' })).toHaveAttribute('aria-selected', 'true');
  await expect(box(page, 'Shop API')).toHaveClass(/selected/);
  await open({ view: 'containers', select: ['api:writes:db'] });
  await expect(
    properties(page).getByRole('heading', { name: 'Shop API writes to Shop database' }),
  ).toBeVisible();
  await open({ page: 'data', select: ['orders'] });
  await expect(page.getByLabel('Name', { exact: true })).toHaveValue(/order/i);
  await open({ page: 'checks' });
  await expect(page.getByRole('tab', { name: /^Findings/ })).toBeVisible();
});
