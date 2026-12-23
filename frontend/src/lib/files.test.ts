import { describe, expect, it } from 'vitest';
import { readPicked, wanted } from './files';

describe('files chosen on this computer', () => {
  it('takes what an extractor reads and leaves the rest', () => {
    for (const path of [
      'docker-compose.yml',
      'api/Dockerfile',
      'infra/main.tf',
      'src/App.tsx',
      'requirements-dev.txt',
    ])
      expect(wanted(path, 100), path).toBe(true);
    for (const path of ['logo.png', 'node_modules/a/index.js', 'web/dist/app.js', 'x/.venv/lib/a.py'])
      expect(wanted(path, 100), path).toBe(false);
    expect(wanted('big.json', 5_000_000)).toBe(false);
  });

  it('never takes a settings file with secrets in it', () => {
    for (const path of ['.env', 'api/.env', '.env.local', 'web/.env.production.yml'])
      expect(wanted(path, 10), path).toBe(false);
  });

  it('drops the name of the chosen folder from the paths', async () => {
    const file = new File(['services: {}'], 'compose.yml');
    Object.defineProperty(file, 'webkitRelativePath', { value: 'shop/deploy/compose.yml' });
    const env = new File(['KEY=1'], '.env');
    expect(await readPicked([file, env])).toEqual({
      name: 'shop',
      files: { 'deploy/compose.yml': 'services: {}' },
      skipped: 1,
    });
  });
});
