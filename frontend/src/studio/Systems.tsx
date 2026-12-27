import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { toast } from 'sonner';
import { api, type Design, type Element, type Summary } from '../lib/api';
import { explain } from '../lib/http';
import { useModel, useStudio } from '../lib/store';
import { Button, Problem } from '../ui/ui';
import { CodeSource } from './CodeSource';
import { useStudioData } from './context';
import { Page } from './ListPane';

const COLUMNS: { title: string; page: string; count: (s: Summary) => number }[] = [
  { title: 'Elements', page: '', count: (s) => s.elements },
  { title: 'Data', page: 'data', count: (s) => s.entities },
  { title: 'APIs', page: 'apis', count: (s) => s.operations },
  { title: 'Flows', page: 'flows', count: (s) => s.flows },
  { title: 'Decisions', page: 'decisions', count: (s) => s.decisions },
  { title: 'Proposed', page: 'decisions', count: (s) => s.proposed },
  { title: 'To look at', page: 'checks', count: (s) => (s.findings.error ?? 0) + (s.findings.warning ?? 0) },
];
const STATES: Record<Design['state'], string> = {
  current: 'Matches the code',
  differs: 'Differs',
  missing: 'No design yet',
  'no code': 'No code there',
  made: 'Made',
  updated: 'Updated',
};

/** The designs inside a landscape: what each one holds, and whether its code still agrees. */
export function Systems() {
  const model = useModel();
  const id = useStudio((s) => s.id);
  const { readOnly } = useStudioData();
  const queries = useQueryClient();
  const [params, setParams] = useSearchParams();
  const path = params.get('code') ?? '';
  const [chosen, setChosen] = useState(path);
  const [found, setFound] = useState<Record<string, Design>>({});
  const summaries = useQuery({ queryKey: ['models'], queryFn: api.models });
  const byId = new Map((summaries.data ?? []).map((s) => [s.id, s]));

  const run = useMutation({
    mutationFn: ({ path, take, systems }: { path: string; take: boolean; systems: string[] }) =>
      api.designs(id, { path, take, systems, dry_run: !take }),
    onSuccess: (rows, { take, systems }) => {
      const now = Object.fromEntries(rows.map((r) => [r.id, r]));
      setFound((was) => (systems.length ? { ...was, ...now } : now));
      if (!take) return;
      void queries.invalidateQueries({ queryKey: ['models'] });
      toast.success(rows.length === 1 ? `${rows[0].name} is up to date` : 'The designs are up to date');
    },
    onError: (e) => toast.error('The designs were not changed', { description: explain(e) }),
  });
  const { mutate } = run;
  useEffect(() => {
    if (path) mutate({ path, take: false, systems: [] });
  }, [path, mutate]);

  const systems = model.elements.filter((e) => e.kind === 'system' && !e.external);
  const total = (count: (s: Summary) => number) =>
    systems.reduce((n, e) => n + (e.design && byId.has(e.design) ? count(byId.get(e.design)!) : 0), 0);
  const rows = Object.values(found);
  const open = rows.filter((r) => r.state === 'differs' || r.state === 'missing');

  return (
    <Page>
      <div className="grid gap-6">
        <header className="max-w-3xl">
          <h2 className="text-lg font-semibold">Systems and their designs</h2>
          <p className="mt-1 text-dim">
            What each design holds, and whether the code still agrees with it. Choose the folder that has the
            registry and the code of the systems. On a command line,{' '}
            <code className="font-mono text-xs">archstudio populate</code> does the same.
          </p>
        </header>
        <details open={!path} className="max-w-3xl rounded-md border bg-panel px-4 py-3">
          <summary className="cursor-pointer font-medium">
            {path ? (
              <>
                Compared with <code className="font-mono text-xs">{path}</code>
              </>
            ) : (
              'Compare with the code'
            )}
          </summary>
          <div className="mt-3 grid justify-items-start gap-3">
            <div className="w-full">
              <CodeSource
                onServer
                value={chosen ? { path: chosen } : null}
                onChange={(c) => setChosen(c?.path ?? '')}
              />
            </div>
            <Button
              variant="primary"
              disabled={!chosen || run.isPending}
              onClick={() =>
                chosen === path ? mutate({ path, take: false, systems: [] }) : setParams({ code: chosen })
              }
            >
              Compare
            </Button>
          </div>
        </details>
        {run.error && <Problem title="The comparison did not run">{explain(run.error)}</Problem>}
        <div className="flex min-h-8 flex-wrap items-center gap-3" aria-live="polite">
          {run.isPending ? (
            <p role="status">
              Reading the code of {systems.length} systems. A large landscape takes a while.
            </p>
          ) : run.isSuccess && !rows.length ? (
            <p>
              <code className="font-mono text-xs">{path}</code> has none of these systems. It should be the
              folder with <code className="font-mono text-xs">_data/projects.yml</code> in it.
            </p>
          ) : (
            rows.length > 0 && (
              <>
                <p className="font-medium">
                  {rows.filter((r) => r.state === 'current' || r.state === 'updated').length} of {rows.length}{' '}
                  designs match their code
                  {open.length > 0 && `, ${open.length} to bring up to date`}
                </p>
                {open.length > 0 && !readOnly && (
                  <Button onClick={() => mutate({ path, take: true, systems: [] })}>
                    Take the code’s side in all of them
                  </Button>
                )}
              </>
            )
          )}
        </div>
        <div className="overflow-x-auto rounded-md border bg-panel">
          <table className="w-full text-[13px]">
            <thead className="border-b text-left text-xs text-dim">
              <tr>
                <th className="px-4 py-2 font-medium">System</th>
                {COLUMNS.map((c) => (
                  <th key={c.title} className="px-3 py-2 text-right font-medium">
                    {c.title}
                  </th>
                ))}
                <th className="px-4 py-2 font-medium">Code</th>
              </tr>
            </thead>
            <tbody>
              {systems.map((e) => (
                <Row
                  key={e.id}
                  e={e}
                  summary={byId.get(e.design ?? '')}
                  found={found[e.design ?? e.id]}
                  path={path}
                  busy={run.isPending || readOnly}
                  onTake={() => mutate({ path, take: true, systems: [e.id] })}
                />
              ))}
            </tbody>
            <tfoot className="border-t font-medium">
              <tr>
                <th className="px-4 py-2 text-left font-medium">All {systems.length} systems</th>
                {COLUMNS.map((c) => (
                  <td key={c.title} className="px-3 py-2 text-right tabular-nums">
                    {total(c.count).toLocaleString('en')}
                  </td>
                ))}
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      </div>
    </Page>
  );
}

function Row({
  e,
  summary,
  found,
  path,
  busy,
  onTake,
}: {
  e: Element;
  summary: Summary | undefined;
  found: Design | undefined;
  path: string;
  busy: boolean;
  onTake: () => void;
}) {
  const at = `/m/${e.design}`;
  const differs = found?.state === 'differs';
  return (
    <tr className="border-b last:border-0">
      <th scope="row" className="px-4 py-1.5 text-left font-medium">
        {summary ? (
          <Link to={at} className="text-link underline">
            {e.name}
          </Link>
        ) : (
          e.name
        )}
      </th>
      {COLUMNS.map((c) => {
        const n = summary ? c.count(summary) : 0;
        return (
          <td key={c.title} className="px-3 py-1.5 text-right tabular-nums">
            {n ? (
              <Link to={c.page ? `${at}/${c.page}` : at} className="hover:underline">
                {n}
              </Link>
            ) : (
              <span className="text-dim">{summary ? 0 : '–'}</span>
            )}
          </td>
        );
      })}
      <td className="px-4 py-1.5">
        {found && (
          <span className="flex flex-wrap items-center gap-x-3">
            {differs ? (
              <Link
                to={`${at}/drift?${new URLSearchParams({ code: `${path}/${found.folder}` })}`}
                className="font-medium text-warning underline"
              >
                {found.differences} {found.differences === 1 ? 'difference' : 'differences'}
              </Link>
            ) : (
              <span className={found.state === 'no code' ? 'text-dim' : 'text-success'}>
                {STATES[found.state]}
              </span>
            )}
            {(differs || found.state === 'missing') && (
              <Button variant="ghost" disabled={busy} onClick={onTake}>
                {differs ? 'Take the code’s side' : 'Make it'}
                <span className="sr-only"> of {e.name}</span>
              </Button>
            )}
          </span>
        )}
      </td>
    </tr>
  );
}
