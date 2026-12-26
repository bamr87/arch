import { useQuery } from '@tanstack/react-query';
import { ArrowLeftRight, ArrowRight, Plus, Trash2, X } from 'lucide-react';
import { type ReactNode, useState } from 'react';
import { Link } from 'react-router';
import { api, type Element, type Model, type Relation, type View } from '../lib/api';
import { KINDS, RELATIONS, TYPES } from '../lib/kinds';
import {
  connect,
  descendants,
  type ElementType,
  find,
  type Kind,
  ownView,
  relationKey,
  renameElement,
  slug,
} from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import {
  Button,
  CheckField,
  type Choice,
  IconButton,
  ManyField,
  Select,
  SelectField,
  Severity,
  TextControl,
  TextField,
} from '../ui/ui';
import { removeWithUndo } from './Canvas';
import { useStudioData } from './context';

const NONE: Choice = ['', 'Not set'];
export const elementChoices = (m: Model, keep: (e: Element) => boolean = () => true): Choice[] =>
  m.elements.filter(keep).map((e) => [e.id, e.name]);

const list = (text: string) => [
  ...new Set(
    text
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean),
  ),
];
const number = (text: string) => (text.trim() === '' ? null : Number(text));
const between = (low: number, high: number) => (v: string) => {
  const n = Number(v);
  return v.trim() === '' || (Number.isInteger(n) && n >= low && n <= high) ? undefined : `${low} to ${high}`;
};
export const required = (v: string) => (v.trim() ? undefined : 'This needs a value');

export function Inspector() {
  const model = useModel();
  const { selection } = useStudio();
  const element = selection.elements.length === 1 ? find(model, selection.elements[0]) : undefined;
  const relations = model.relations.filter((r) => selection.relations.includes(relationKey(r)));
  return (
    <aside
      aria-label="Properties"
      className="w-80 shrink-0 overflow-y-auto border-l bg-panel max-lg:w-64 max-md:hidden"
    >
      {element ? (
        <ElementPanel key={element.id} e={element} />
      ) : relations.length ? (
        relations.map((r) => <RelationPanel key={relationKey(r)} r={r} />)
      ) : selection.elements.length > 1 ? (
        <SeveralPanel ids={selection.elements} />
      ) : (
        <ViewPanel />
      )}
    </aside>
  );
}

function Section({ title, children, open = true }: { title: string; children: ReactNode; open?: boolean }) {
  return (
    <details open={open} className="border-b">
      <summary className="px-4 py-2.5 text-[13px] font-semibold">{title}</summary>
      <div className="grid gap-3 px-4 pb-4 *:min-w-0">{children}</div>
    </details>
  );
}

function ElementPanel({ e }: { e: Element }) {
  const model = useModel();
  const { edit, select } = useStudio();
  const { findings } = useStudioData();
  const set = <K extends keyof Element>(key: K, value: Element[K]) =>
    edit((m) => {
      const at = find(m, e.id);
      if (at) at[key] = value;
    });
  const setKind = (kind: Kind) =>
    edit((m) => {
      const at = find(m, e.id);
      if (!at) return;
      at.kind = kind;
      const parent = at.parent ? find(m, at.parent) : undefined;
      if (parent && (parent.kind === 'node') !== (kind === 'node')) at.parent = null;
    });
  const inside = descendants(model, e.id);
  const isNode = e.kind === 'node';
  const parents = elementChoices(
    model,
    (x) => x.id !== e.id && !inside.has(x.id) && (x.kind === 'node') === isNode && x.kind !== 'person',
  );
  const mine = findings.filter((f) => f.elements.includes(e.id) && !f.accepted);
  const Icon = TYPES[e.type].icon;

  return (
    <>
      <header className="flex items-center gap-2 border-b px-4 py-3">
        <Icon className="size-5 shrink-0" style={{ color: `var(--arch-tone-${TYPES[e.type].tone})` }} />
        <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold">{e.name}</h2>
        <IconButton label={`Remove ${e.name}`} onClick={() => removeWithUndo([e.id], [])}>
          <Trash2 />
        </IconButton>
      </header>
      {e.design && (
        <Link
          to={`/m/${e.design}`}
          className="flex items-center gap-2 border-b px-4 py-2.5 text-[13px] font-medium text-link hover:bg-muted"
        >
          Open its design <ArrowRight className="size-4" />
        </Link>
      )}
      <Section title="What it is">
        <TextField label="Name" value={e.name} onCommit={(v) => set('name', v.trim())} refuse={required} />
        <TextField
          label="Description"
          value={e.description}
          rows={3}
          onCommit={(v) => set('description', v)}
        />
        <div className="grid grid-cols-2 gap-2">
          <SelectField
            label="Role"
            value={e.type}
            onPick={(v) => set('type', v as ElementType)}
            choices={Object.entries(TYPES).map(([id, t]) => [id, t.label])}
          />
          <SelectField
            label="C4 level"
            value={e.kind}
            onPick={(v) => setKind(v as Kind)}
            choices={Object.entries(KINDS)}
          />
        </div>
        <TextField
          label="Technology"
          value={e.technology}
          placeholder="Python, FastAPI"
          onCommit={(v) => set('technology', v)}
        />
        <SelectField
          label="Inside"
          value={e.parent ?? ''}
          onPick={(v) => set('parent', v || null)}
          choices={[['', 'Nothing'], ...parents]}
        />
        <TextField
          label="Id"
          mono
          value={e.id}
          hint="Used in the YAML, in relations and in generated files."
          refuse={(v) =>
            !/^[a-z0-9][a-z0-9_-]{0,79}$/.test(v)
              ? 'Small letters, digits, - and _'
              : v !== e.id && find(model, v)
                ? 'Another element has this id'
                : undefined
          }
          onCommit={(v) => {
            edit((m) => renameElement(m, e.id, v));
            select({ elements: [v] });
          }}
        />
      </Section>
      <Section title="Relations">
        <Relations e={e} />
      </Section>
      {mine.length > 0 && (
        <Section title={`Findings (${mine.length})`}>
          {mine.map((f) => (
            <div key={f.key} className="text-[13px]">
              <Severity level={f.severity} />
              <p>{f.message}</p>
              <p className="mt-0.5 text-dim">{f.fix}</p>
            </div>
          ))}
          <Link to="checks" className="text-[13px] text-link underline">
            Open all checks
          </Link>
        </Section>
      )}
      <Section title="Trust and ownership">
        <div className="grid grid-cols-2 gap-2">
          <SelectField
            label="Trust zone"
            value={e.zone ?? ''}
            onPick={(v) => set('zone', (v || null) as Element['zone'])}
            choices={[
              ['', 'Inherited'],
              ['public', 'Public'],
              ['dmz', 'DMZ'],
              ['private', 'Private'],
              ['restricted', 'Restricted'],
            ]}
          />
          <SelectField
            label="Data class"
            value={e.data ?? ''}
            onPick={(v) => set('data', (v || null) as Element['data'])}
            choices={[
              NONE,
              ['public', 'Public'],
              ['internal', 'Internal'],
              ['confidential', 'Confidential'],
              ['regulated', 'Regulated'],
            ]}
          />
          <TextField
            label="Owner"
            value={e.owner}
            list={[...new Set(model.elements.map((x) => x.owner).filter(Boolean))]}
            onCommit={(v) => set('owner', v.trim())}
          />
          <SelectField
            label="Status"
            value={e.status}
            onPick={(v) => set('status', v as Element['status'])}
            choices={[
              ['live', 'Live'],
              ['planned', 'Planned'],
              ['deprecated', 'Deprecated'],
            ]}
          />
        </div>
        <CheckField
          label="External: outside this team's control"
          checked={e.external}
          onChange={(v) => set('external', v)}
        />
        <TextField
          label="Tags"
          value={e.tags.join(', ')}
          placeholder="core, pci"
          onCommit={(v) => set('tags', list(v))}
        />
      </Section>
      {e.kind === 'container' && (
        <Section title="How it runs">
          <ManyField
            label="Runs on"
            value={e.runs_on}
            choices={elementChoices(model, (x) => x.kind === 'node')}
            onChange={(v) => set('runs_on', v)}
          />
          <div className="grid grid-cols-2 gap-2">
            <TextField
              label="Copies"
              type="number"
              value={e.replicas?.toString() ?? ''}
              refuse={between(0, 1000)}
              onCommit={(v) => set('replicas', number(v))}
            />
            <TextField
              label="Port"
              type="number"
              value={e.port?.toString() ?? ''}
              refuse={between(1, 65535)}
              onCommit={(v) => set('port', number(v))}
            />
          </div>
          <TextField label="Image" mono value={e.image} onCommit={(v) => set('image', v.trim())} />
          <Settings env={e.env} onChange={(v) => set('env', v)} />
        </Section>
      )}
      <Section title="Links" open={!!(e.url || e.source || e.design)}>
        {e.kind === 'system' && <DesignField e={e} onPick={(v) => set('design', v)} />}
        <TextField label="URL" value={e.url} onCommit={(v) => set('url', v.trim())} />
        {e.source && (
          <p className="text-xs text-dim">
            Found in <code className="font-mono">{e.source}</code>
          </p>
        )}
      </Section>
    </>
  );
}

/** The model that shows what is inside a system. */
function DesignField({ e, onPick }: { e: Element; onPick: (id: string | null) => void }) {
  const models = useQuery({ queryKey: ['models'], queryFn: api.models });
  const choices: Choice[] = (models.data ?? []).map((m) => [m.id, m.name]);
  // A link to a model that is not in this folder is still shown.
  if (e.design && !choices.some(([id]) => id === e.design)) choices.push([e.design, e.design]);
  return (
    <SelectField
      label="Design"
      value={e.design ?? ''}
      onPick={(v) => onPick(v || null)}
      choices={[NONE, ...choices]}
    />
  );
}

function Relations({ e }: { e: Element }) {
  const model = useModel();
  const { edit, select } = useStudio();
  const row = (r: Relation) => {
    const out = r.from === e.id;
    const other = find(model, out ? r.to : r.from);
    return (
      <li key={relationKey(r)}>
        <button
          type="button"
          onClick={() => select({ relations: [relationKey(r)] })}
          className="-mx-2 w-full rounded-sm px-2 py-1 text-left text-[13px] hover:bg-muted"
        >
          {!out && <span className="font-medium">{other?.name} </span>}
          <span className="text-dim">{r.label || RELATIONS[r.kind]}</span>
          {out && <span className="font-medium"> {other?.name}</span>}
          {!out && <span className="text-dim"> this</span>}
        </button>
      </li>
    );
  };
  const mine = model.relations.filter((r) => r.from === e.id || r.to === e.id);
  return (
    <>
      {mine.length > 0 && <ul>{mine.map(row)}</ul>}
      <Select
        aria-label={`Connect ${e.name} to`}
        value=""
        onPick={(to) => {
          let key: string | null = null;
          edit((m) => {
            key = connect(m, e.id, to);
          });
          if (key) select({ relations: [key] });
        }}
        choices={[['', 'Connect to…'], ...elementChoices(model, (x) => x.id !== e.id)]}
      />
    </>
  );
}

function Settings({
  env,
  onChange,
}: {
  env: Record<string, string>;
  onChange: (env: Record<string, string>) => void;
}) {
  const [adding, setAdding] = useState(false);
  const rows = Object.entries(env);
  return (
    <div className="grid gap-1.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-dim">Settings</span>
        <IconButton label="Add a setting" onClick={() => setAdding(true)}>
          <Plus />
        </IconButton>
      </div>
      {rows.map(([name, value]) => (
        <div key={name} className="grid grid-cols-[1fr_1fr_auto] items-center gap-1">
          <code className="truncate font-mono text-xs" title={name}>
            {name}
          </code>
          <TextControl
            aria-label={`Value of ${name}`}
            mono
            value={value}
            onCommit={(v) => onChange({ ...env, [name]: v })}
          />
          <IconButton
            label={`Remove ${name}`}
            onClick={() => onChange(Object.fromEntries(rows.filter(([n]) => n !== name)))}
          >
            <X />
          </IconButton>
        </div>
      ))}
      {adding && (
        <TextControl
          aria-label="Name of the new setting"
          mono
          value=""
          placeholder="DATABASE_URL"
          onCommit={(v) => {
            const name = v.trim();
            if (name && !(name in env)) onChange({ ...env, [name]: `\${${name}}` });
            setAdding(false);
          }}
        />
      )}
      <p className="text-xs text-dim">
        Write a secret as ${'{NAME}'}. The real value never belongs in a model.
      </p>
    </div>
  );
}

const TRI: Choice[] = [
  ['', 'Unknown'],
  ['yes', 'Yes'],
  ['no', 'No'],
];
const tri = (v: boolean | null) => (v === null ? '' : v ? 'yes' : 'no');
const fromTri = (v: string) => (v === '' ? null : v === 'yes');

function RelationPanel({ r }: { r: Relation }) {
  const model = useModel();
  const { edit, select } = useStudio();
  const { findings } = useStudioData();
  const key = relationKey(r);
  const change = (fn: (r: Relation) => void) => {
    const next = { ...r };
    fn(next);
    const to = relationKey(next);
    if (to !== key && model.relations.some((x) => relationKey(x) === to)) return;
    edit((m) => {
      const at = m.relations.findIndex((x) => relationKey(x) === key);
      if (at >= 0) m.relations[at] = next;
    });
    const { relations } = useStudio.getState().selection;
    select({ relations: relations.length ? relations.map((x) => (x === key ? to : x)) : [to] });
  };
  const mine = findings.filter((f) => f.relation === key && !f.accepted);
  const name = (id: string) => find(model, id)?.name ?? id;
  return (
    <section className="border-b">
      <header className="flex items-center gap-1 px-4 py-3">
        <h2 className="min-w-0 flex-1 text-[14px] font-semibold">
          {name(r.from)} <span className="font-normal text-dim">{RELATIONS[r.kind]}</span> {name(r.to)}
        </h2>
        <IconButton label="Turn it around" onClick={() => change((x) => ([x.from, x.to] = [r.to, r.from]))}>
          <ArrowLeftRight />
        </IconButton>
        <IconButton label="Remove this relation" onClick={() => removeWithUndo([], [key])}>
          <Trash2 />
        </IconButton>
      </header>
      <div className="grid gap-3 px-4 pb-4">
        <SelectField
          label="Kind"
          value={r.kind}
          onPick={(v) => change((x) => (x.kind = v as Relation['kind']))}
          choices={Object.entries(RELATIONS)}
        />
        <TextField
          label="Label"
          value={r.label}
          placeholder="places orders"
          onCommit={(v) => change((x) => (x.label = v))}
        />
        <TextField
          label="Technology"
          value={r.technology}
          placeholder="HTTPS, JSON"
          onCommit={(v) => change((x) => (x.technology = v))}
        />
        <div className="grid grid-cols-2 gap-2">
          <SelectField
            label="Encrypted"
            value={tri(r.encrypted)}
            choices={TRI}
            onPick={(v) => change((x) => (x.encrypted = fromTri(v)))}
          />
          <SelectField
            label="Authenticated"
            value={tri(r.authenticated)}
            choices={TRI}
            onPick={(v) => change((x) => (x.authenticated = fromTri(v)))}
          />
        </div>
        {mine.map((f) => (
          <div key={f.key} className="text-[13px]">
            <Severity level={f.severity} />
            <p>{f.message}</p>
            <p className="mt-0.5 text-dim">{f.fix}</p>
          </div>
        ))}
        {r.source && (
          <p className="text-xs text-dim">
            Found in <code className="font-mono">{r.source}</code>
          </p>
        )}
      </div>
    </section>
  );
}

function SeveralPanel({ ids }: { ids: string[] }) {
  const model = useModel();
  const { edit, show, select } = useStudio();
  const { views } = useStudioData();
  const set = (change: (e: Element) => void) =>
    edit((m) => m.elements.filter((e) => ids.includes(e.id)).forEach(change));
  return (
    <div className="grid gap-3 p-4">
      <h2 className="text-[15px] font-semibold">{ids.length} elements</h2>
      <TextField label="Set the owner of all" value="" onCommit={(v) => set((e) => (e.owner = v.trim()))} />
      <TextField
        label="Add a tag to all"
        value=""
        onCommit={(v) => set((e) => (e.tags = [...new Set([...e.tags, ...list(v)])]))}
      />
      <Button
        onClick={() => {
          let id = '';
          edit((m) => {
            ownView(m, views, '');
            id = slug(`selection ${m.views.length + 1}`);
            m.views.push({
              id,
              name: 'Selection',
              kind: 'custom',
              scope: null,
              include: ids,
              exclude_tags: [],
              direction: null,
              positions: {},
            });
          });
          show(id);
          select({});
        }}
      >
        Make a view of these
      </Button>
      <Button variant="danger" onClick={() => removeWithUndo(ids, [])}>
        <Trash2 /> Remove all
      </Button>
      <p className="text-xs text-dim">{ids.map((id) => find(model, id)?.name).join(', ')}</p>
    </div>
  );
}

const VIEW_KINDS: Record<View['kind'], string> = {
  landscape: 'Landscape: people and systems',
  context: 'Context: one system and its neighbours',
  container: 'Containers: what runs',
  component: 'Components: inside a container',
  deployment: 'Deployment: where it runs',
  custom: 'Custom: exactly what you pick',
};

function ViewPanel() {
  const model = useModel();
  const { edit, show } = useStudio();
  const { view, views } = useStudioData();
  const set = <K extends keyof View>(key: K, value: View[K]) =>
    view &&
    edit((m) => {
      const v = ownView(m, views, view.id);
      if (v) v[key] = value;
    });
  const scopes = { context: 'system', container: 'system', component: 'container' } as Partial<
    Record<View['kind'], Kind>
  >;
  const level = view && scopes[view.kind];
  const tags = [...new Set(model.elements.flatMap((e) => e.tags))];
  return (
    <>
      {view && (
        <Section title="This view">
          <TextField
            label="Name"
            value={view.name}
            refuse={required}
            onCommit={(v) => set('name', v.trim())}
          />
          <SelectField
            label="Shows"
            value={view.kind}
            onPick={(v) => set('kind', v as View['kind'])}
            choices={Object.entries(VIEW_KINDS)}
          />
          {level && (
            <SelectField
              label="Only around"
              value={view.scope ?? ''}
              onPick={(v) => set('scope', v || null)}
              choices={[['', 'Everything'], ...elementChoices(model, (e) => e.kind === level)]}
            />
          )}
          {view.kind === 'custom' && (
            <ManyField
              label="Elements"
              value={view.include}
              choices={elementChoices(model, (e) => e.kind !== 'node')}
              onChange={(v) => set('include', v)}
            />
          )}
          {tags.length > 0 && (
            <ManyField
              label="Hide elements tagged"
              value={view.exclude_tags}
              choices={tags.map((t) => [t, t])}
              onChange={(v) => set('exclude_tags', v)}
            />
          )}
          {views.length > 1 && (
            <Button
              variant="danger"
              onClick={() => {
                edit((m) => {
                  ownView(m, views, view.id);
                  m.views = m.views.filter((v) => v.id !== view.id);
                });
                show(views.find((v) => v.id !== view.id)?.id ?? '');
              }}
            >
              <Trash2 /> Remove this view
            </Button>
          )}
        </Section>
      )}
      <Section title="This model">
        <TextField
          label="Name"
          value={model.name}
          refuse={required}
          onCommit={(v) => edit((m) => (m.name = v.trim()))}
        />
        <TextField
          label="Description"
          rows={4}
          value={model.description}
          onCommit={(v) => edit((m) => (m.description = v))}
        />
        <TextField label="Owner" value={model.owner} onCommit={(v) => edit((m) => (m.owner = v.trim()))} />
        <p className="text-xs text-dim">
          {model.elements.length} elements, {model.relations.length} relations, {model.entities.length}{' '}
          entities, {model.operations.length} operations
        </p>
      </Section>
    </>
  );
}
