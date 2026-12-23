// @vitest-environment node
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const SRC = fileURLToPath(new URL('.', import.meta.url));
const css = readFileSync(join(SRC, 'theme.css'), 'utf8');
const LITERAL = /#[0-9a-f]{3,8}\b|\b(rgb|hsl|oklch)a?\(/i;

const block = (start: string) => {
  const from = css.indexOf(start);
  const body = css.slice(css.indexOf('{', from) + 1, css.indexOf('}', from));
  return Object.fromEntries([...body.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map((m) => [m[1], m[2]]));
};
const light = block(':root {');
const dark = { ...light, ...block(":root[data-theme='dark']") };

function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a: string, b: string) => {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

describe('theme', () => {
  it('is the only place with a colour in it', () => {
    const files = readdirSync(SRC, { recursive: true, encoding: 'utf8' }).filter(
      (f) => /\.(css|tsx?)$/.test(f) && !/theme\.(css|test\.ts)$|api\.gen/.test(f),
    );
    const found = files.filter((f) => LITERAL.test(readFileSync(join(SRC, f), 'utf8')));
    expect(files.length).toBeGreaterThan(20);
    expect(found).toEqual([]);
  });

  it('follows the system exactly like the dark theme', () => {
    expect({ ...light, ...block(":root[data-theme='auto']") }).toEqual(dark);
  });

  it.each([
    ['light', light],
    ['dark', dark],
  ])('has readable text on every surface in the %s theme', (_, t) => {
    const text = Object.keys(t).filter(
      (k) =>
        k.startsWith('--arch-tone-') ||
        /color-(ink|ink-muted|link|accent|success|warning|danger|info)$/.test(k),
    );
    expect(text.length).toBeGreaterThan(18);
    for (const surface of ['--fleet-color-bg', '--fleet-color-bg-elevated', '--fleet-color-bg-muted'])
      for (const k of text)
        expect(contrast(t[k], t[surface]), `${k} on ${surface}`).toBeGreaterThanOrEqual(4.5);
    expect(contrast(t['--fleet-color-primary-ink'], t['--fleet-color-primary'])).toBeGreaterThanOrEqual(4.5);
  });
});
