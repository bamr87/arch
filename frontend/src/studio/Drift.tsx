import { useMutation } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import { toast } from 'sonner';
import { api, type Code, type Difference, type Drift } from '../lib/api';
import { explain } from '../lib/http';
import { useModel, useStudio } from '../lib/store';
import { Button, Problem } from '../ui/ui';
import { CodeSource } from './CodeSource';
import { Page } from './ListPane';

const GROUPS: { change: Difference['change']; title: string; note: string; action: string }[] = [
  {
    change: 'undocumented',
    title: 'In the code only',
    note: 'Built, but not in this design.',
    action: 'Add to the design',
  },
  {
    change: 'missing',
    title: 'In the design only',
    note: 'Designed, but not found in the code. Mark it planned if it is still to come.',
    action: 'Remove from the design',
  },
  {
    change: 'changed',
    title: 'Different',
    note: 'Both have it, and they disagree.',
    action: 'Take the code’s version',
  },
];

export function DriftPage() {
  const model = useModel();
  const { edit } = useStudio();
  // The page of a landscape links here with the folder it compared.
  const [params] = useSearchParams();
  const linked = params.get('code');
  const [code, setCode] = useState<Code | null>(linked ? { path: linked } : null);
  // Kept apart from the request, so the list stays in place while the next comparison runs.
  const [result, setResult] = useState<Drift | null>(null);
  const compare = useMutation({
    mutationFn: (code: Code) => api.drift(useStudio.getState().model ?? model, code),
    onSuccess: setResult,
    onError: () => setResult(null),
  });

  const { mutate } = compare;
  useEffect(() => {
    if (linked) mutate({ path: linked });
  }, [linked, mutate]);

  const adopt = useMutation({
    mutationFn: ({ found, items }: { found: Drift['found']; items: Difference[] }) =>
      api.adopt(useStudio.getState().model ?? model, found, items),
    onSuccess: (next) => {
      edit((m) => Object.assign(m, next));
      if (code) compare.mutate(code);
    },
    onError: (e) => toast.error('The design was not changed', { description: explain(e) }),
  });
  const busy = adopt.isPending || compare.isPending;
  const take = (items: Difference[]) => result && adopt.mutate({ found: result.found, items });

  return (
    <Page>
      <div className="grid max-w-4xl gap-6">
        <header>
          <h2 className="text-lg font-semibold">Does the code still match the design?</h2>
          <p className="mt-1 text-dim">
            Pick the code this model describes. Each difference can go into the design, or stay as work to do
            in the code. In a pipeline, <code className="font-mono text-xs">archstudio drift</code> does the
            same and fails the build.
          </p>
        </header>
        <CodeSource value={code} onChange={setCode} />
        <div>
          <Button
            variant="primary"
            disabled={!code || compare.isPending}
            onClick={() => code && compare.mutate(code)}
          >
            {compare.isPending ? 'Comparing…' : 'Compare'}
          </Button>
        </div>
        {compare.error && <Problem title="The comparison did not run">{explain(compare.error)}</Problem>}
        {result && (
          <div aria-live="polite" className="grid gap-6">
            {result.warnings.map((w) => (
              <p key={w} className="text-[13px] text-warning">
                {w}
              </p>
            ))}
            {!result.differences.length && (
              <p className="rounded-md border bg-panel px-4 py-3 font-medium text-success">
                The model matches the code.
              </p>
            )}
            {GROUPS.map((g) => {
              const items = result.differences.filter((d) => d.change === g.change);
              if (!items.length) return null;
              return (
                <section key={g.change}>
                  <div className="mb-2 flex flex-wrap items-end gap-2">
                    <div className="flex-1">
                      <h3 className="font-semibold">
                        {g.title} <span className="font-normal text-dim">{items.length}</span>
                      </h3>
                      <p className="text-[13px] text-dim">{g.note}</p>
                    </div>
                    {items.length > 1 && (
                      <Button disabled={busy} onClick={() => take(items)}>
                        {g.action}, all of them
                      </Button>
                    )}
                  </div>
                  <ul className="rounded-md border bg-panel">
                    {items.map((d) => (
                      <li
                        key={`${d.what}/${d.id}/${d.field}`}
                        className="flex flex-wrap items-center gap-3 border-b px-4 py-2 text-[13px] last:border-0"
                      >
                        <span className="w-20 text-xs text-dim">{d.what}</span>
                        <span className="min-w-48 flex-1">
                          {d.message}
                          {d.source && <code className="block font-mono text-xs text-dim">{d.source}</code>}
                        </span>
                        <Button
                          variant="ghost"
                          disabled={busy}
                          aria-label={`${g.action}: ${d.message}`}
                          onClick={() => take([d])}
                        >
                          {g.action}
                        </Button>
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })}
          </div>
        )}
      </div>
    </Page>
  );
}
