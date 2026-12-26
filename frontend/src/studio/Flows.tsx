import { ArrowDown, ArrowUp, Plus, Trash2, X } from 'lucide-react';
import { useState } from 'react';
import { api, type Step } from '../lib/api';
import { useLinked, useLive } from '../lib/hooks';
import { freeId } from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { Mermaid } from '../ui/Mermaid';
import { Button, Empty, IconButton, Select, TextControl, TextField } from '../ui/ui';
import { elementChoices, required } from './Inspector';
import { ListPane, Page } from './ListPane';

export function Flows() {
  const model = useModel();
  const { edit } = useStudio();
  const [picked, setPicked] = useState(useLinked().select);
  const flow = model.flows.find((f) => f.id === picked) ?? model.flows[0];
  const drawn = useLive(model, async (m, signal) => {
    if (!m.flows.some((f) => f.steps.length)) return {};
    const { files } = await api.files(m, 'mermaid', {}, signal);
    return Object.fromEntries(files.map((f) => [f.path, f.content]));
  });
  const parts = elementChoices(model, (e) => e.kind !== 'node');

  const add = () => {
    const id = freeId(model.flows, 'New flow');
    edit((m) => m.flows.push({ id, name: 'New flow', description: '', steps: [] }));
    setPicked(id);
  };
  if (!flow)
    return (
      <Page>
        <Empty
          title="No flows yet"
          action={
            <Button variant="primary" onClick={add}>
              <Plus /> Add a flow
            </Button>
          }
        >
          Tell one scenario as an ordered exchange, such as placing an order. It is drawn as a sequence
          diagram.
        </Empty>
      </Page>
    );

  const change = (fn: (f: typeof flow) => void) =>
    edit((m) => {
      const at = m.flows.find((f) => f.id === flow.id);
      if (at) fn(at);
    });
  const step = (i: number, fn: (s: Step) => void) => change((f) => fn(f.steps[i]));
  const move = (i: number, by: number) => change((f) => f.steps.splice(i + by, 0, ...f.steps.splice(i, 1)));
  const text = drawn.data?.[`flow-${flow.id}.mmd`];

  return (
    <>
      <ListPane
        title="Flows"
        addLabel="Add a flow"
        rows={model.flows.map((f) => ({ id: f.id, title: f.name, note: `${f.steps.length} steps` }))}
        current={flow.id}
        onPick={setPicked}
        onAdd={add}
      />
      <Page>
        <div key={flow.id} className="mb-4 flex items-start gap-3">
          <div className="grid flex-1 gap-3">
            <TextField
              label="Name"
              value={flow.name}
              refuse={required}
              onCommit={(v) => change((f) => (f.name = v.trim()))}
            />
            <TextField
              label="Description"
              value={flow.description}
              onCommit={(v) => change((f) => (f.description = v))}
            />
          </div>
          <IconButton
            label={`Remove ${flow.name}`}
            onClick={() => edit((m) => (m.flows = m.flows.filter((f) => f.id !== flow.id)))}
          >
            <Trash2 />
          </IconButton>
        </div>
        <ol className="grid gap-1.5">
          {flow.steps.map((s, i) => (
            <li key={i} className="flex flex-wrap items-center gap-1.5 rounded-md border bg-panel p-1.5">
              <span className="w-6 text-right font-mono text-xs text-dim">{i + 1}</span>
              <Select
                aria-label={`Step ${i + 1} from`}
                className="!w-40"
                value={s.from}
                choices={parts}
                onPick={(v) => step(i, (x) => (x.from = v))}
              />
              <Select
                aria-label={`Step ${i + 1} kind`}
                className="!w-32"
                value={s.kind}
                choices={[
                  ['call', 'calls'],
                  ['async', 'sends to'],
                  ['return', 'answers'],
                ]}
                onPick={(v) => step(i, (x) => (x.kind = v as Step['kind']))}
              />
              <Select
                aria-label={`Step ${i + 1} to`}
                className="!w-40"
                value={s.to}
                choices={parts}
                onPick={(v) => step(i, (x) => (x.to = v))}
              />
              <div className="min-w-40 flex-1">
                <TextControl
                  aria-label={`Step ${i + 1} message`}
                  value={s.message}
                  onCommit={(v) => step(i, (x) => (x.message = v))}
                />
              </div>
              <IconButton label={`Move step ${i + 1} up`} disabled={i === 0} onClick={() => move(i, -1)}>
                <ArrowUp />
              </IconButton>
              <IconButton
                label={`Move step ${i + 1} down`}
                disabled={i === flow.steps.length - 1}
                onClick={() => move(i, 1)}
              >
                <ArrowDown />
              </IconButton>
              <IconButton label={`Remove step ${i + 1}`} onClick={() => change((f) => f.steps.splice(i, 1))}>
                <X />
              </IconButton>
            </li>
          ))}
        </ol>
        <Button
          className="mt-2"
          disabled={parts.length < 2}
          onClick={() =>
            change((f) => {
              const last = f.steps.at(-1);
              const from = last?.to ?? parts[0][0];
              const to = parts.find(([id]) => id !== from)?.[0] ?? from;
              f.steps.push({ from, to, message: 'message', kind: 'call' });
            })
          }
        >
          <Plus /> Add a step
        </Button>
        {text && (
          <div className="mt-6 rounded-md border bg-panel p-4">
            <Mermaid text={text} label={`Sequence diagram of ${flow.name}`} />
          </div>
        )}
      </Page>
    </>
  );
}
