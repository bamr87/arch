import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { api, type Finding, type Threat } from '../lib/api';
import { useStudio } from '../lib/store';
import { Button, Dialog, Empty, Labelled, Problem, Select, Severity } from '../ui/ui';
import { useStudioData } from './context';
import { Page } from './ListPane';

const STRIDE: Record<Threat['category'], string> = {
  spoofing: 'Spoofing',
  tampering: 'Tampering',
  repudiation: 'Repudiation',
  disclosure: 'Information disclosure',
  denial: 'Denial of service',
  elevation: 'Elevation of privilege',
};
const TONE = { open: 'text-danger', unknown: 'text-warning', mitigated: 'text-success' } as const;

export function Checks() {
  const { findings, threats, problem } = useStudioData();
  const [tab, setTab] = useState<'findings' | 'threats' | 'rules'>('findings');
  const open = findings.filter((f) => !f.accepted);
  const counts = {
    findings: open.length,
    threats: threats.filter((t) => t.status !== 'mitigated').length,
    rules: null,
  };
  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div role="tablist" aria-label="Checks" className="flex h-10 shrink-0 border-b bg-panel px-2">
        {(['findings', 'threats', 'rules'] as const).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className="border-b-2 border-transparent px-3 text-[13px] text-dim hover:text-ink aria-selected:border-accent aria-selected:font-medium aria-selected:text-ink"
          >
            {{ findings: 'Findings', threats: 'Threats', rules: 'What is checked' }[t]}{' '}
            <span className="text-dim">{counts[t]}</span>
          </button>
        ))}
      </div>
      <Page>
        {problem && (
          <div className="mb-4">
            <Problem title="The design is not valid, so these results are from before the last change">
              {problem}
            </Problem>
          </div>
        )}
        {tab === 'findings' && <Findings findings={findings} />}
        {tab === 'threats' && <Threats threats={threats} />}
        {tab === 'rules' && <Rules />}
      </Page>
    </div>
  );
}

function useShow() {
  const go = useNavigate();
  const { id, select } = useStudio();
  return (elements: string[], relation: string | null) => {
    select(relation ? { relations: [relation] } : { elements });
    go(`/m/${id}`);
  };
}

function Findings({ findings }: { findings: Finding[] }) {
  const { edit } = useStudio();
  const show = useShow();
  const [accepting, setAccepting] = useState<Finding | null>(null);
  const [reason, setReason] = useState('');
  const open = findings.filter((f) => !f.accepted);
  const accepted = findings.filter((f) => f.accepted);
  if (!findings.length)
    return (
      <Empty title="Nothing to fix">
        Every rule passes. Trust zones, data classes and encryption that nobody has set yet are not guessed
        at, so filling them in makes these checks sharper.
      </Empty>
    );
  return (
    <div className="grid max-w-4xl gap-2">
      {open.map((f) => (
        <article
          key={f.key}
          className="flex flex-wrap items-start gap-x-4 gap-y-2 rounded-md border bg-panel px-4 py-3"
        >
          <div className="w-16 pt-0.5">
            <Severity level={f.severity} />
          </div>
          <div className="min-w-60 flex-1">
            <h3 className="text-[14px] font-medium">{f.message}</h3>
            <p className="mt-0.5 text-[13px] text-dim">{f.fix}</p>
          </div>
          <div className="flex gap-1">
            <Button variant="ghost" onClick={() => show(f.elements, f.relation)}>
              Show
            </Button>
            <Button
              variant="ghost"
              onClick={() => {
                setReason('');
                setAccepting(f);
              }}
            >
              Accept
            </Button>
          </div>
        </article>
      ))}
      {!open.length && (
        <p className="text-dim">Everything that was found has been accepted, with a reason.</p>
      )}
      {accepted.length > 0 && (
        <section className="mt-6">
          <h2 className="mb-2 text-[13px] font-semibold">Accepted on purpose</h2>
          <ul className="grid gap-2">
            {accepted.map((f) => (
              <li key={f.key} className="flex items-start gap-3 rounded-md border px-4 py-2.5 text-[13px]">
                <div className="flex-1">
                  <p>{f.message}</p>
                  <p className="text-dim">{f.accepted}</p>
                </div>
                <Button variant="ghost" onClick={() => edit((m) => delete m.accepted[f.key])}>
                  Reopen
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <Dialog
        open={!!accepting}
        onOpenChange={() => setAccepting(null)}
        title="Accept this finding"
        description={accepting?.message}
      >
        <form
          className="grid gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!accepting || !reason.trim()) return;
            edit((m) => (m.accepted[accepting.key] = reason.trim()));
            setAccepting(null);
          }}
        >
          <Labelled
            label="Why is this fine?"
            hint="The next person who wonders reads this. It is saved with the model."
          >
            {(id, hint) => (
              <textarea
                id={id}
                aria-describedby={hint}
                rows={3}
                required
                className="control"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            )}
          </Labelled>
          <div className="flex justify-end gap-2">
            <Button onClick={() => setAccepting(null)}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={!reason.trim()}>
              Accept
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}

function Threats({ threats }: { threats: Threat[] }) {
  const show = useShow();
  const [status, setStatus] = useState('todo');
  const [category, setCategory] = useState('');
  const rows = threats.filter(
    (t) =>
      (status === 'todo' ? t.status !== 'mitigated' : !status || t.status === status) &&
      (!category || t.category === category),
  );
  if (!threats.length)
    return (
      <Empty title="No trust boundary to look at">
        Give elements a trust zone and a data class. Each relation that crosses from one zone to another is
        then examined for spoofing, tampering, disclosure and the rest of STRIDE.
      </Empty>
    );
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <p className="flex-1 text-[13px] text-dim">
          STRIDE over every relation that crosses a trust zone. &ldquo;Unknown&rdquo; means the model does not
          say.
        </p>
        <Select
          aria-label="Status"
          className="!w-40"
          value={status}
          onPick={setStatus}
          choices={[
            ['todo', 'Not mitigated'],
            ['', 'All'],
            ['open', 'Open'],
            ['unknown', 'Unknown'],
            ['mitigated', 'Mitigated'],
          ]}
        />
        <Select
          aria-label="Category"
          className="!w-52"
          value={category}
          onPick={setCategory}
          choices={[['', 'Every category'], ...Object.entries(STRIDE)]}
        />
      </div>
      <div className="overflow-x-auto rounded-md border bg-panel">
        <table className="w-full min-w-[720px] text-[13px]">
          <thead>
            <tr className="border-b text-left text-xs text-dim [&_th]:px-3 [&_th]:py-2 [&_th]:font-medium">
              <th>Status</th>
              <th>Category</th>
              <th>Threat</th>
              <th>What answers it</th>
              <th>
                <span className="sr-only">Show</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr
                key={`${t.category}/${t.relation ?? t.elements.join('+')}`}
                className="border-b align-top last:border-0 [&_td]:px-3 [&_td]:py-2.5"
              >
                <td className={`font-medium ${TONE[t.status]}`}>
                  {t.status[0].toUpperCase() + t.status.slice(1)}
                </td>
                <td className="whitespace-nowrap">{STRIDE[t.category]}</td>
                <td>{t.threat}</td>
                <td className="text-dim">{t.mitigation}</td>
                <td>
                  <Button variant="ghost" onClick={() => show(t.elements, t.relation)}>
                    Show
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && <p className="p-4 text-dim">Nothing matches these filters.</p>}
      </div>
    </>
  );
}

function Rules() {
  const rules = useQuery({ queryKey: ['rules'], queryFn: api.rules, staleTime: Infinity });
  return (
    <ul className="grid max-w-3xl gap-3">
      {rules.data?.map((r) => (
        <li key={r.id} className="grid grid-cols-[72px_1fr] gap-2">
          <Severity level={r.severity} />
          <div>
            <h3 className="font-medium">{r.title}</h3>
            <p className="text-[13px] text-dim">{r.why}</p>
          </div>
        </li>
      ))}
    </ul>
  );
}
