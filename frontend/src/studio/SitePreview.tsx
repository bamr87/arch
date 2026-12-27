import { useMemo } from 'react';
import type { GeneratedFile } from '../lib/api';

/** A page of a generated site. Its links lead from file to file, and nothing in it runs. */
export function SitePreview({
  file,
  files,
  onOpen,
}: {
  file: GeneratedFile;
  files: GeneratedFile[];
  onOpen: (path: string) => void;
}) {
  const page = useMemo(() => {
    const css = files.find((f) => f.path === 'assets/site.css')?.content ?? '';
    const style = `<style>${css.replace(/@font-face\s*\{[^}]*\}/g, '')}</style>`;
    return file.content
      .replace(/<link rel="stylesheet"[^>]*>/, () => style)
      .replace(/<script src=[^>]*><\/script>/g, '');
  }, [file, files]);

  const follow = (doc: Document) =>
    doc.addEventListener('click', (e) => {
      const href = (e.target as Element).closest('a')?.getAttribute('href');
      if (!href) return;
      e.preventDefault();
      const to = new URL(href, `https://site.invalid/${file.path}`);
      const path = decodeURIComponent(to.pathname.slice(1));
      if (to.host !== 'site.invalid') window.open(to, '_blank', 'noopener');
      else if (path === file.path) doc.getElementById(decodeURIComponent(to.hash.slice(1)))?.scrollIntoView();
      else if (files.some((f) => f.path === path)) onOpen(path);
    });

  return (
    <iframe
      title={`Preview of ${file.path}`}
      // Same origin so that its links can be followed here. Without `allow-scripts` no script in it runs.
      sandbox="allow-same-origin"
      srcDoc={page}
      onLoad={(e) => e.currentTarget.contentDocument && follow(e.currentTarget.contentDocument)}
      className="h-[70vh] w-full bg-panel"
    />
  );
}
