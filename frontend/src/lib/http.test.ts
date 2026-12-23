import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, explain, request } from './http';

const answer = (status: number, body: string) =>
  vi.stubGlobal('fetch', async () => new Response(body, { status }));
const failure = () => request('/x').catch((e: ApiError) => e) as Promise<ApiError>;
afterEach(() => vi.unstubAllGlobals());

describe('request', () => {
  it('turns the error envelope into an ApiError', async () => {
    const details = [{ field: 'elements[0].id', code: 'pattern', message: 'is not an id' }];
    answer(
      422,
      JSON.stringify({ error: { code: 'model.invalid', message: 'Bad', details, request_id: 'r' } }),
    );
    const e = await failure();
    expect(e).toMatchObject({ status: 422, code: 'model.invalid', requestId: 'r' });
    expect(explain(e)).toBe('elements[0].id: is not an id');
  });

  it('copes with an answer that is not ours', async () => {
    answer(502, '<html>Bad gateway</html>');
    expect(await failure()).toMatchObject({ status: 502, code: 'http.error' });
  });

  it('names a server that does not answer', async () => {
    vi.stubGlobal('fetch', async () => {
      throw new TypeError('Failed to fetch');
    });
    expect((await failure()).isNetwork).toBe(true);
  });
});
