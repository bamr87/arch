/** Files in and out of the browser. */

const TEXT =
  /(\.(ya?ml|json|tf|tofu|py|m?[jt]sx?|vue|svelte|sql|toml|mmd|mermaid|md|txt|cfg|ini|prisma)|(^|\/)(Dockerfile[\w.-]*|Containerfile|Gemfile|go\.mod|Cargo\.toml|requirements[\w.-]*\.txt|manage\.py))$/i;
const SKIP =
  /(^|\/)(node_modules|\.git|\.venv|venv|dist|build|target|vendor|__pycache__|\.next|coverage|_site)\//;
/** Matches the server's limit, with room for JSON escaping. */
const MOST = 14_000_000;

export interface Picked {
  name: string;
  files: Record<string, string>;
  skipped: number;
}

export function wanted(path: string, size: number): boolean {
  return TEXT.test(path) && !SKIP.test(`/${path}`) && size < 1_000_000 && !/(^|\/)\.env(\.|$)/.test(path);
}

/** Read what an extractor could use. Everything else, and every `.env` file, stays on the computer. */
export async function readPicked(list: FileList | File[]): Promise<Picked> {
  const files: Record<string, string> = {};
  let skipped = 0;
  let total = 0;
  let name = '';
  for (const file of list) {
    const full = file.webkitRelativePath || file.name;
    const inFolder = full.includes('/');
    if (inFolder) name ||= full.split('/')[0];
    const path = inFolder ? full.slice(full.indexOf('/') + 1) : full;
    if (!wanted(path, file.size) || total + file.size > MOST) {
      skipped++;
      continue;
    }
    total += file.size;
    files[path] = await file.text();
  }
  return { name, files, skipped };
}

export function download(name: string, content: Blob | string, type = 'text/plain') {
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob([content], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name.split('/').pop() ?? name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Draw an SVG at twice its size, for places that take no SVG. */
export async function svgToPng(svg: string): Promise<Blob> {
  const image = new Image();
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth * 2;
  canvas.height = image.naturalHeight * 2;
  canvas.getContext('2d')?.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done, fail) =>
    canvas.toBlob((b) => (b ? done(b) : fail(new Error('This diagram is too large for a PNG')))),
  );
}
