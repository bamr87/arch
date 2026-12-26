import { KeyRound, Plus, Trash2, X } from 'lucide-react';
import { useMemo, useState } from 'react';
import { api, type EntityField } from '../lib/api';
import { useLinked, useLive } from '../lib/hooks';
import { freeId, removeEntity, setFieldName, STORES } from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { Mermaid } from '../ui/Mermaid';
import {
  Button,
  type Choice,
  Empty,
  IconButton,
  Select,
  SelectField,
  TextControl,
  TextField,
} from '../ui/ui';
import { elementChoices, required } from './Inspector';
import { ListPane, Page } from './ListPane';

const FIELD_TYPES = [
  'string',
  'text',
  'integer',
  'bigint',
  'float',
  'decimal',
  'boolean',
  'date',
  'datetime',
  'uuid',
  'json',
  'bytes',
] as const satisfies EntityField['type'][];
const TYPE_CHOICES: Choice[] = FIELD_TYPES.map((t) => [t, t]);

export function Data() {
  const model = useModel();
  const { edit } = useStudio();
  const [picked, setPicked] = useState(useLinked().select);
  const entity = model.entities.find((e) => e.id === picked) ?? model.entities[0];
  // Past a dozen tables the whole diagram is too small to read, so it starts with what is around one.
  const many = model.entities.length > 12;
  const [all, setAll] = useState(false);
  const around = many && !all ? entity?.id : undefined;
  const ask = useMemo(() => ({ model, around }), [model, around]);
  const drawn = useLive(ask, async ({ model, around }, signal) => {
    if (!model.entities.length) return '';
    const { files } = await api.files(model, 'mermaid', around ? { entity: around } : {}, signal);
    return files.find((f) => f.path === 'entities.mmd')?.content ?? '';
  });

  const add = () => {
    const id = freeId(model.entities, 'New entity');
    edit((m) =>
      m.entities.push({
        id,
        name: 'New entity',
        store: m.elements.find((e) => e.type === 'database')?.id ?? null,
        description: '',
        fields: [
          { name: 'id', type: 'uuid', pk: true, nullable: false, unique: false, ref: null, description: '' },
        ],
        source: '',
      }),
    );
    setPicked(id);
  };

  if (!entity)
    return (
      <Page>
        <Empty
          title="No data model yet"
          action={
            <Button variant="primary" onClick={add}>
              <Plus /> Add an entity
            </Button>
          }
        >
          Describe what this system stores. The SQL schema, the API types and the entity diagram all come from
          here.
        </Empty>
      </Page>
    );

  const change = (fn: (e: typeof entity) => void) =>
    edit((m) => {
      const at = m.entities.find((e) => e.id === entity.id);
      if (at) fn(at);
    });
  const setField = (name: string, fn: (f: EntityField) => void) =>
    change((e) => {
      const f = e.fields.find((x) => x.name === name);
      if (f) fn(f);
    });
  const targets: Choice[] = [
    ['', 'None'],
    ...model.entities.flatMap((e) =>
      e.fields
        .filter((f) => f.pk || f.unique)
        .map((f): Choice => [`${e.id}.${f.name}`, `${e.name}.${f.name}`]),
    ),
  ];

  return (
    <>
      <ListPane
        title="Entities"
        addLabel="Add an entity"
        rows={model.entities.map((e) => ({ id: e.id, title: e.name, note: `${e.fields.length} fields` }))}
        current={entity.id}
        onPick={setPicked}
        onAdd={add}
      />
      <Page>
        <div className="mb-4 flex items-start gap-3" key={entity.id}>
          <div className="grid flex-1 grid-cols-2 gap-3 max-lg:grid-cols-1">
            <TextField
              label="Name"
              value={entity.name}
              refuse={required}
              onCommit={(v) => change((e) => (e.name = v.trim()))}
            />
            <SelectField
              label="Kept in"
              value={entity.store ?? ''}
              onPick={(v) => change((e) => (e.store = v || null))}
              choices={[['', 'Not decided'], ...elementChoices(model, (e) => STORES.has(e.type))]}
            />
            <div className="col-span-full">
              <TextField
                label="Description"
                value={entity.description}
                onCommit={(v) => change((e) => (e.description = v))}
              />
            </div>
          </div>
          <IconButton label={`Remove ${entity.name}`} onClick={() => edit((m) => removeEntity(m, entity.id))}>
            <Trash2 />
          </IconButton>
        </div>
        <div className="relative overflow-x-auto rounded-md border bg-panel">
          <table className="w-full min-w-[640px] text-[13px]">
            <thead>
              <tr className="border-b text-left text-xs text-dim [&_th]:px-2 [&_th]:py-2 [&_th]:font-medium">
                <th className="w-8">
                  <KeyRound className="size-3.5" aria-label="Primary key" />
                </th>
                <th>Field</th>
                <th>Type</th>
                <th>Points at</th>
                <th>Empty</th>
                <th>Unique</th>
                <th className="w-8">
                  <span className="sr-only">Remove</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {entity.fields.map((f) => (
                <tr key={f.name} className="border-b last:border-0 [&_td]:px-2 [&_td]:py-1.5">
                  <td>
                    <Tick
                      label={`${f.name} is part of the primary key`}
                      on={f.pk}
                      set={(v) => setField(f.name, (x) => (x.pk = v))}
                    />
                  </td>
                  <td>
                    <TextControl
                      aria-label={`Name of ${f.name}`}
                      mono
                      value={f.name}
                      refuse={(v) =>
                        required(v) ??
                        (v !== f.name && entity.fields.some((x) => x.name === v) ? 'Already used' : undefined)
                      }
                      onCommit={(v) =>
                        edit((m) => {
                          const at = m.entities.find((e) => e.id === entity.id);
                          if (at) setFieldName(m, at, f.name, v.trim());
                        })
                      }
                    />
                  </td>
                  <td>
                    <Select
                      aria-label={`Type of ${f.name}`}
                      value={f.type}
                      choices={TYPE_CHOICES}
                      onPick={(v) => setField(f.name, (x) => (x.type = v as EntityField['type']))}
                    />
                  </td>
                  <td>
                    <Select
                      aria-label={`${f.name} points at`}
                      value={f.ref ?? ''}
                      choices={
                        f.ref && !targets.some(([id]) => id === f.ref)
                          ? [...targets, [f.ref, f.ref] as const]
                          : targets
                      }
                      onPick={(v) => setField(f.name, (x) => (x.ref = v || null))}
                    />
                  </td>
                  <td>
                    <Tick
                      label={`${f.name} may be empty`}
                      on={f.nullable}
                      set={(v) => setField(f.name, (x) => (x.nullable = v))}
                    />
                  </td>
                  <td>
                    <Tick
                      label={`${f.name} is unique`}
                      on={f.unique}
                      set={(v) => setField(f.name, (x) => (x.unique = v))}
                    />
                  </td>
                  <td>
                    <IconButton
                      label={`Remove ${f.name}`}
                      onClick={() =>
                        edit((m) => {
                          const at = m.entities.find((e) => e.id === entity.id);
                          if (at) setFieldName(m, at, f.name, null);
                        })
                      }
                    >
                      <X />
                    </IconButton>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Button
          className="mt-2"
          onClick={() =>
            change((e) => {
              let name = 'field';
              for (let n = 2; e.fields.some((f) => f.name === name); n++) name = `field_${n}`;
              e.fields.push({
                name,
                type: 'string',
                pk: false,
                nullable: false,
                unique: false,
                ref: null,
                description: '',
              });
            })
          }
        >
          <Plus /> Add a field
        </Button>
        {drawn.data && (
          <section className="mt-8">
            <div className="mb-2 flex items-center gap-2">
              <h2 className="text-[13px] font-semibold">
                {around ? `${entity.name} and what it is joined to` : 'All entities'}
              </h2>
              {many && (
                <Button variant="ghost" onClick={() => setAll(!all)}>
                  {all ? `Only around ${entity.name}` : `Show all ${model.entities.length}`}
                </Button>
              )}
            </div>
            <div className="rounded-md border bg-panel p-4">
              <Mermaid text={drawn.data} label="Entity diagram" />
            </div>
          </section>
        )}
      </Page>
    </>
  );
}

function Tick({ label, on, set }: { label: string; on: boolean; set: (on: boolean) => void }) {
  return (
    <input
      type="checkbox"
      aria-label={label}
      checked={on}
      onChange={(e) => set(e.target.checked)}
      className="size-4 accent-(--fleet-color-primary)"
    />
  );
}
