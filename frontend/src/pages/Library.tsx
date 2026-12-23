import { useQuery } from '@tanstack/react-query';
import { Check, Copy, Download } from 'lucide-react';
import { useDeferredValue, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { api, type LibraryEntry, type LibraryPage as Page } from '../lib/api';
import { download } from '../lib/files';
import { useLive, useTitle } from '../lib/hooks';
import { explain } from '../lib/http';
import { Markdown } from '../ui/lazy';
import { Busy, Button, Empty, Problem } from '../ui/ui';

const SECTIONS: Record<LibraryEntry['section'], { title: string; about: string }> = {
  frameworks: { title: 'Frameworks', about: 'Ways to describe, judge and decide.' },
  patterns: { title: 'Patterns', about: 'Shapes that solve a known problem, and what they cost.' },
  templates: { title: 'Templates', about: 'Documents to fill in.' },
  reference: { title: 'Reference designs', about: 'Whole models to start from.' },
};

export function Library() {
  useTitle('Library');
  const [params, setParams] = useSearchParams();
  const query = params.get('q') ?? '';
  const q = useDeferredValue(query);
  const found = useQuery({
    queryKey: ['library', q],
    queryFn: () => api.library(q),
    placeholderData: (old) => old,
  });
  const groups = Object.entries(SECTIONS).map(
    ([id, s]) => [s, found.data?.filter((p) => p.section === id) ?? []] as const,
  );
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-5xl px-6 py-8 max-md:px-3">
        <header className="mb-8 flex flex-wrap items-end gap-3">
          <div className="min-w-64 flex-1">
            <h1 className="text-2xl font-semibold">Library</h1>
            <p className="mt-1 text-dim">
              What the fleet knows about designing systems, close to where you design them.
            </p>
          </div>
          <input
            type="search"
            aria-label="Search the library"
            placeholder="Search, for example: retry"
            className="control !w-72"
            value={query}
            onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {}, { replace: true })}
          />
        </header>
        {found.isPending && <Busy>Loading the library</Busy>}
        {found.error && <Problem title="The library did not load">{explain(found.error)}</Problem>}
        {found.data?.length === 0 && <Empty title="Nothing matches">Try one word, or a broader one.</Empty>}
        {groups.map(
          ([s, pages]) =>
            pages.length > 0 && (
              <section key={s.title} className="mb-10">
                <h2 className="text-lg font-semibold">{s.title}</h2>
                <p className="mb-3 text-[13px] text-dim">{s.about}</p>
                <ul className="grid grid-cols-2 gap-x-8 border-t max-md:grid-cols-1">
                  {pages.map((p) => (
                    <li key={p.id} className="border-b">
                      <Link
                        to={`/library/${p.section}/${p.id}`}
                        className="block h-full py-3 hover:text-link"
                      >
                        <span className="font-medium">{p.title}</span>
                        <span className="mt-0.5 line-clamp-2 text-[13px] text-dim">{p.summary}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ),
        )}
      </div>
    </div>
  );
}

export function LibraryPage() {
  const { section = '', page = '' } = useParams();
  const found = useQuery({ queryKey: ['library', section, page], queryFn: () => api.page(section, page) });
  const all = useQuery({ queryKey: ['library', ''], queryFn: () => api.library() });
  useTitle(found.data?.title ?? 'Library');
  if (found.error)
    return (
      <Empty
        title="This page is not in the library"
        action={
          <Link to="/library" className="text-link underline">
            Open the library
          </Link>
        }
      >
        {explain(found.error)}
      </Empty>
    );
  if (!found.data) return <Busy>Loading the page</Busy>;
  const p = found.data;
  const related = p.related
    .map((key) => all.data?.find((x) => `${x.section}/${x.id}` === key))
    .filter((x) => x !== undefined);
  return (
    <div className="min-h-0 flex-1 overflow-y-auto" key={`${section}/${page}`}>
      <div className="mx-auto grid max-w-5xl grid-cols-[minmax(0,1fr)_200px] gap-10 px-6 py-8 max-lg:grid-cols-1 max-md:px-3">
        <div className="min-w-0">
          <nav aria-label="Breadcrumb" className="mb-3 text-[13px] text-dim">
            <Link to="/library" className="hover:text-link">
              Library
            </Link>{' '}
            / {SECTIONS[p.section].title}
          </nav>
          <h1 className="mb-2 text-2xl font-semibold">{p.title}</h1>
          <p className="mb-6 max-w-[72ch] text-[15px] text-dim">{p.summary}</p>
          {p.section === 'reference' ? <Reference page={p} /> : <Markdown>{p.body}</Markdown>}
        </div>
        <aside className="grid content-start gap-6">
          {p.section === 'templates' && <CopyPage page={p} />}
          {related.length > 0 && (
            <section>
              <h2 className="mb-1.5 text-[13px] font-semibold">Related</h2>
              <ul className="grid gap-1.5 text-[13px]">
                {related.map((x) => (
                  <li key={`${x.section}/${x.id}`}>
                    <Link to={`/library/${x.section}/${x.id}`} className="text-link hover:underline">
                      {x.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

function CopyPage({ page }: { page: Page }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="grid gap-2">
      <Button
        onClick={async () => {
          await navigator.clipboard.writeText(page.body);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        }}
      >
        {copied ? <Check /> : <Copy />} {copied ? 'Copied' : 'Copy as Markdown'}
      </Button>
      <Button onClick={() => download(`${page.id}.md`, page.body, 'text/markdown')}>
        <Download /> Download
      </Button>
    </div>
  );
}

function Reference({ page }: { page: Page }) {
  const drawn = useLive(page.body, async (text, signal) => {
    const model = await api.parse(text, signal);
    const { files } = await api.files(model, 'svg', {}, signal);
    return { files, model };
  });
  return (
    <div className="grid gap-6">
      <div>
        <Link
          to={`/?new=${page.id}`}
          className="inline-flex h-8 items-center rounded-sm bg-primary px-3 text-[13px] font-medium text-primary-ink hover:opacity-90"
        >
          Start a model from this
        </Link>
      </div>
      {drawn.error ? <Problem title="This design cannot be drawn">{explain(drawn.error)}</Problem> : null}
      {drawn.data?.files.map((f) => (
        <figure key={f.path} className="rounded-md border bg-panel p-3">
          <img
            alt={`${f.path} of ${page.title}`}
            src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(f.content)}`}
          />
          <figcaption className="mt-2 text-xs text-dim">
            {drawn.data?.model.views.find((v) => `${v.id}.svg` === f.path)?.name ?? f.path}
          </figcaption>
        </figure>
      ))}
      <details>
        <summary className="text-[13px] font-medium">The YAML</summary>
        <pre
          tabIndex={0}
          className="mt-2 max-h-[60vh] overflow-auto rounded-md border bg-panel p-4 font-mono text-xs"
        >
          {page.body}
        </pre>
      </details>
    </div>
  );
}
