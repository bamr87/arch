import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import type { Constraint, Decision, Model, Quality, Selector } from '../lib/api';
import { KINDS, TYPES } from '../lib/kinds';
import { useLinked } from '../lib/hooks';
import { freeId } from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { Button, type Choice, Empty, IconButton, ManyField, SelectField, TextField } from '../ui/ui';
import { elementChoices, required } from './Inspector';
import { ListPane, Page } from './ListPane';

type Tab = 'decisions' | 'qualities' | 'constraints';
const TABS: Record<Tab, { title: string; one: string; empty: string }> = {
  decisions: {
    title: 'Decisions',
    one: 'a decision',
    empty: 'Write down what was chosen, what else was possible, and what it costs. Each one becomes an ADR.',
  },
  qualities: {
    title: 'Qualities',
    one: 'a quality goal',
    empty:
      'Say how good the system must be, as a scenario with a number, so the design can be judged against it.',
  },
  constraints: {
    title: 'Rules',
    one: 'a rule',
    empty:
      'State what may not connect to what. The checks, the command line and your pipeline all enforce it.',
  },
};
const STATUS: Choice[] = ['proposed', 'accepted', 'rejected', 'deprecated', 'superseded'].map((s) => [s, s]);
const ATTRIBUTES: Choice[] = [
  'performance',
  'reliability',
  'security',
  'maintainability',
  'compatibility',
  'interaction',
  'flexibility',
  'safety',
  'cost',
].map((a) => [a, a]);

const blank = { id: null, kind: null, type: null, tag: null, zone: null, under: null };
const today = () => new Date().toLocaleDateString('sv');

export function Decisions() {
  const model = useModel();
  const { edit } = useStudio();
  const [picked, setPicked] = useState(useLinked().select);
  const [tab, setTab] = useState<Tab>(
    () => (Object.keys(TABS) as Tab[]).find((t) => model[t].some((x) => x.id === picked)) ?? 'decisions',
  );
  // What waits for an answer comes first.
  const items =
    tab === 'decisions'
      ? model.decisions.toSorted((a, b) => Number(b.status === 'proposed') - Number(a.status === 'proposed'))
      : model[tab];
  const item = items.find((x) => x.id === picked) ?? items[0];

  const add = () => {
    const id = freeId(items, `New ${TABS[tab].one.split(' ').at(-1)}`);
    edit((m) => {
      if (tab === 'decisions')
        m.decisions.push({
          id,
          title: 'New decision',
          status: 'proposed',
          date: today(),
          context: '',
          options: [],
          decision: '',
          consequences: '',
          elements: [],
          source: '',
        });
      if (tab === 'qualities')
        m.qualities.push({ id, attribute: 'performance', scenario: 'When…', measure: '', elements: [] });
      if (tab === 'constraints')
        m.constraints.push({
          id,
          description: 'New rule',
          severity: 'error',
          source: { ...blank },
          target: { ...blank },
          allow: false,
        });
    });
    setPicked(id);
  };
  const remove = (id: string) =>
    edit((m) => {
      (m[tab] as { id: string }[]) = m[tab].filter((x) => x.id !== id);
    });

  const rows = {
    decisions: (tab === 'decisions' ? (items as Decision[]) : []).map((d) => ({
      id: d.id,
      title: d.title,
      note: [d.status, d.date, d.source ? 'from the code' : ''].filter(Boolean).join(', '),
    })),
    qualities: model.qualities.map((q) => ({ id: q.id, title: q.scenario, note: q.attribute })),
    constraints: model.constraints.map((c) => ({ id: c.id, title: c.description, note: c.severity })),
  }[tab];

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div
        role="tablist"
        aria-label="Kinds of decisions"
        className="flex h-10 shrink-0 border-b bg-panel px-2"
      >
        {(Object.keys(TABS) as Tab[]).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className="border-b-2 border-transparent px-3 text-[13px] text-dim hover:text-ink aria-selected:border-accent aria-selected:font-medium aria-selected:text-ink"
          >
            {TABS[t].title} <span className="text-dim">{model[t].length}</span>
          </button>
        ))}
      </div>
      <div className="flex min-h-0 flex-1">
        {item ? (
          <>
            <ListPane
              title={TABS[tab].title}
              addLabel={`Add ${TABS[tab].one}`}
              rows={rows}
              current={item.id}
              onPick={setPicked}
              onAdd={add}
            />
            <Page>
              <div className="grid max-w-3xl gap-4" key={`${tab}/${item.id}`}>
                <div className="flex justify-end">
                  <IconButton
                    label={`Remove this ${TABS[tab].one.split(' ').slice(1).join(' ')}`}
                    onClick={() => remove(item.id)}
                  >
                    <Trash2 />
                  </IconButton>
                </div>
                {tab === 'decisions' && <DecisionForm d={item as Decision} />}
                {tab === 'qualities' && <QualityForm q={item as Quality} />}
                {tab === 'constraints' && <RuleForm c={item as Constraint} />}
              </div>
            </Page>
          </>
        ) : (
          <Page>
            <Empty
              title={`No ${TABS[tab].title.toLowerCase()} yet`}
              action={
                <Button variant="primary" onClick={add}>
                  <Plus /> Add {TABS[tab].one}
                </Button>
              }
            >
              {TABS[tab].empty}
            </Empty>
          </Page>
        )}
      </div>
    </div>
  );
}

/** Change one item of a list in the model, found by its id. */
function useItem<K extends Tab>(tab: K, id: string) {
  const { edit } = useStudio();
  return (fn: (x: Model[K][number]) => void) =>
    edit((m) => {
      const at = (m[tab] as Model[K][number][]).find((x) => x.id === id);
      if (at) fn(at);
    });
}

function DecisionForm({ d }: { d: Decision }) {
  const model = useModel();
  const change = useItem('decisions', d.id);
  return (
    <>
      {d.source && (
        <p className="text-[13px] text-dim">
          A summary of the record <code className="font-mono text-xs">{d.source}</code>. Change it there, and
          Drift brings a new status here.
        </p>
      )}
      <TextField
        label="Title"
        value={d.title}
        refuse={required}
        onCommit={(v) => change((x) => (x.title = v.trim()))}
      />
      <div className="grid grid-cols-2 gap-3">
        <SelectField
          label="Status"
          value={d.status}
          choices={STATUS}
          onPick={(v) => change((x) => (x.status = v as Decision['status']))}
        />
        <TextField label="Date" type="date" value={d.date} onCommit={(v) => change((x) => (x.date = v))} />
      </div>
      <TextField
        label="Context"
        hint="What is true that forces a choice?"
        rows={4}
        value={d.context}
        onCommit={(v) => change((x) => (x.context = v))}
      />
      <TextField
        label="Options"
        hint="One on each line, the chosen one too."
        rows={3}
        value={d.options.join('\n')}
        onCommit={(v) =>
          change(
            (x) =>
              (x.options = v
                .split('\n')
                .map((o) => o.trim())
                .filter(Boolean)),
          )
        }
      />
      <TextField
        label="Decision"
        rows={3}
        value={d.decision}
        onCommit={(v) => change((x) => (x.decision = v))}
      />
      <TextField
        label="Consequences"
        hint="What gets easier, and what gets harder."
        rows={4}
        value={d.consequences}
        onCommit={(v) => change((x) => (x.consequences = v))}
      />
      <ManyField
        label="Affects"
        value={d.elements}
        choices={elementChoices(model)}
        onChange={(v) => change((x) => (x.elements = v))}
      />
    </>
  );
}

function QualityForm({ q }: { q: Quality }) {
  const model = useModel();
  const change = useItem('qualities', q.id);
  return (
    <>
      <SelectField
        label="Attribute"
        value={q.attribute}
        choices={ATTRIBUTES}
        onPick={(v) => change((x) => (x.attribute = v as Quality['attribute']))}
      />
      <TextField
        label="Scenario"
        hint="Who does what, under which conditions."
        rows={3}
        value={q.scenario}
        refuse={required}
        onCommit={(v) => change((x) => (x.scenario = v))}
      />
      <TextField
        label="Measure"
        hint="The number that decides, such as 95% of responses within 400 ms."
        value={q.measure}
        onCommit={(v) => change((x) => (x.measure = v))}
      />
      <ManyField
        label="Depends on"
        value={q.elements}
        choices={elementChoices(model)}
        onChange={(v) => change((x) => (x.elements = v))}
      />
    </>
  );
}

function RuleForm({ c }: { c: Constraint }) {
  const change = useItem('constraints', c.id);
  return (
    <>
      <TextField
        label="The rule, as a sentence"
        value={c.description}
        refuse={required}
        onCommit={(v) => change((x) => (x.description = v))}
      />
      <div className="grid grid-cols-2 gap-3">
        <SelectField
          label="Meaning"
          value={c.allow ? 'only' : 'never'}
          choices={[
            ['never', 'The first may never connect to the second'],
            ['only', 'The first may only connect to the second'],
          ]}
          onPick={(v) => change((x) => (x.allow = v === 'only'))}
        />
        <SelectField
          label="Breaking it is"
          value={c.severity}
          choices={[
            ['error', 'an error'],
            ['warning', 'a warning'],
          ]}
          onPick={(v) => change((x) => (x.severity = v as Constraint['severity']))}
        />
      </div>
      <div className="grid grid-cols-2 gap-4 max-lg:grid-cols-1">
        <Match title="First" s={c.source} onChange={(s) => change((x) => (x.source = s))} />
        <Match title="Second" s={c.target} onChange={(s) => change((x) => (x.target = s))} />
      </div>
    </>
  );
}

function Match({ title, s, onChange }: { title: string; s: Selector; onChange: (s: Selector) => void }) {
  const model = useModel();
  const any: Choice = ['', 'Any'];
  const set = (key: keyof Selector) => (v: string) => onChange({ ...s, [key]: v || null });
  return (
    <fieldset className="grid gap-3 rounded-md border bg-panel p-3">
      <legend className="px-1 text-[13px] font-semibold">{title}: elements that match all of</legend>
      <SelectField
        label="Element"
        value={s.id ?? ''}
        choices={[any, ...elementChoices(model)]}
        onPick={set('id')}
      />
      <SelectField
        label="Role"
        value={s.type ?? ''}
        choices={[any, ...Object.entries(TYPES).map(([id, t]): Choice => [id, t.label])]}
        onPick={set('type')}
      />
      <SelectField
        label="C4 level"
        value={s.kind ?? ''}
        choices={[any, ...Object.entries(KINDS)]}
        onPick={set('kind')}
      />
      <SelectField
        label="Trust zone"
        value={s.zone ?? ''}
        choices={[
          any,
          ['public', 'Public'],
          ['dmz', 'DMZ'],
          ['private', 'Private'],
          ['restricted', 'Restricted'],
        ]}
        onPick={set('zone')}
      />
      <SelectField
        label="Anywhere inside"
        value={s.under ?? ''}
        choices={[any, ...elementChoices(model)]}
        onPick={set('under')}
      />
      <TextField
        label="Tag"
        value={s.tag ?? ''}
        onCommit={(v) => onChange({ ...s, tag: v.trim() || null })}
      />
    </fieldset>
  );
}
