import { Plus, X } from 'lucide-react';
import { useState } from 'react';
import type { Operation } from '../lib/api';
import { operationKey } from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { Button, type Choice, Empty, IconButton, Select, TextControl } from '../ui/ui';
import { elementChoices } from './Inspector';
import { Page } from './ListPane';

const METHODS: Choice[] = (['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const).map((m) => [m, m]);

export function Apis() {
  const model = useModel();
  const { edit } = useStudio();
  const [query, setQuery] = useState('');
  const servers = elementChoices(
    model,
    (e) => ['service', 'webapp', 'gateway', 'function', 'model'].includes(e.type) && e.kind !== 'component',
  );
  const entities: Choice[] = [['', 'Nothing'], ...model.entities.map((e): Choice => [e.id, e.name])];

  const add = () =>
    edit((m) => {
      const element = m.operations.at(-1)?.element ?? servers[0]?.[0];
      if (!element) return;
      let path = '/things';
      for (let n = 2; m.operations.some((o) => o.element === element && o.path === path); n++)
        path = `/things-${n}`;
      m.operations.push({
        element,
        method: 'GET',
        path,
        summary: '',
        request: null,
        response: null,
        many: false,
        source: '',
      });
    });

  if (!model.operations.length)
    return (
      <Page>
        <Empty
          title="No operations yet"
          action={
            <Button variant="primary" onClick={add} disabled={!servers.length}>
              <Plus /> Add an operation
            </Button>
          }
        >
          {servers.length
            ? 'List what each service answers to. OpenAPI documents, a FastAPI service and a typed client come from here.'
            : 'Add a service to the design first. Operations belong to a service.'}
        </Empty>
      </Page>
    );

  const change = (o: Operation, fn: (o: Operation) => void) => {
    const next = { ...o };
    fn(next);
    const key = operationKey(o);
    if (operationKey(next) !== key && model.operations.some((x) => operationKey(x) === operationKey(next)))
      return;
    edit((m) => {
      const i = m.operations.findIndex((x) => operationKey(x) === key);
      if (i >= 0) m.operations[i] = next;
    });
  };
  const q = query.trim().toLowerCase();
  const rows = model.operations.filter((o) =>
    `${o.method} ${o.path} ${o.summary} ${o.element}`.toLowerCase().includes(q),
  );

  return (
    <Page>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-lg font-semibold">Operations</h2>
        <input
          type="search"
          aria-label="Filter operations"
          placeholder={`Filter ${model.operations.length} operations`}
          className="control !w-56"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <Button onClick={add}>
          <Plus /> Add an operation
        </Button>
      </div>
      <div className="relative overflow-x-auto rounded-md border bg-panel">
        <table className="w-full min-w-[920px] text-[13px]">
          <thead>
            <tr className="border-b text-left text-xs text-dim [&_th]:px-2 [&_th]:py-2 [&_th]:font-medium">
              <th>Service</th>
              <th className="w-24">Method</th>
              <th>Path</th>
              <th>What it does</th>
              <th>Takes</th>
              <th>Returns</th>
              <th>List</th>
              <th className="w-8">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((o) => {
              const name = `${o.method} ${o.path}`;
              return (
                <tr key={operationKey(o)} className="border-b last:border-0 [&_td]:px-1.5 [&_td]:py-1.5">
                  <td>
                    <Select
                      aria-label={`Service of ${name}`}
                      value={o.element}
                      choices={
                        servers.some(([id]) => id === o.element)
                          ? servers
                          : [...servers, [o.element, o.element] as const]
                      }
                      onPick={(v) => change(o, (x) => (x.element = v))}
                    />
                  </td>
                  <td>
                    <Select
                      aria-label={`Method of ${name}`}
                      value={o.method}
                      choices={METHODS}
                      onPick={(v) => change(o, (x) => (x.method = v as Operation['method']))}
                    />
                  </td>
                  <td>
                    <TextControl
                      aria-label={`Path of ${name}`}
                      mono
                      value={o.path}
                      refuse={(v) => (v.startsWith('/') ? undefined : 'Starts with /')}
                      onCommit={(v) => change(o, (x) => (x.path = v.trim()))}
                    />
                  </td>
                  <td>
                    <TextControl
                      aria-label={`What ${name} does`}
                      value={o.summary}
                      onCommit={(v) => change(o, (x) => (x.summary = v))}
                    />
                  </td>
                  <td>
                    <Select
                      aria-label={`${name} takes`}
                      value={o.request ?? ''}
                      choices={entities}
                      onPick={(v) => change(o, (x) => (x.request = v || null))}
                    />
                  </td>
                  <td>
                    <Select
                      aria-label={`${name} returns`}
                      value={o.response ?? ''}
                      choices={entities}
                      onPick={(v) => change(o, (x) => (x.response = v || null))}
                    />
                  </td>
                  <td>
                    <input
                      type="checkbox"
                      aria-label={`${name} returns a list`}
                      className="size-4 accent-(--fleet-color-primary)"
                      checked={o.many}
                      onChange={(e) => change(o, (x) => (x.many = e.target.checked))}
                    />
                  </td>
                  <td>
                    <IconButton
                      label={`Remove ${name}`}
                      onClick={() =>
                        edit(
                          (m) =>
                            (m.operations = m.operations.filter((x) => operationKey(x) !== operationKey(o))),
                        )
                      }
                    >
                      <X />
                    </IconButton>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Page>
  );
}
