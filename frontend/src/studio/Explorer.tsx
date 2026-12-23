import { ChevronRight } from 'lucide-react';
import { useMemo, useState } from 'react';
import type { Element } from '../lib/api';
import { PALETTE, TYPES } from '../lib/kinds';
import { canShow, find } from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { DRAG, useAdd } from './Canvas';
import { useStudioData } from './context';

export function Explorer() {
  const [tab, setTab] = useState<'add' | 'tree'>('add');
  return (
    <aside
      aria-label="Elements"
      className="flex w-60 shrink-0 flex-col border-r bg-panel max-lg:w-48 max-md:hidden"
    >
      <div role="tablist" aria-label="Elements" className="flex h-10 shrink-0 border-b">
        {(['add', 'tree'] as const).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className="flex-1 border-b-2 border-transparent text-[13px] text-dim hover:text-ink aria-selected:border-accent aria-selected:font-medium aria-selected:text-ink"
          >
            {t === 'add' ? 'Add' : 'Outline'}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">{tab === 'add' ? <Shapes /> : <Outline />}</div>
    </aside>
  );
}

function Shapes() {
  const model = useModel();
  const { selection } = useStudio();
  const { view, views } = useStudioData();
  const add = useAdd(view, views);
  const target = find(model, selection.elements[0]) ?? null;
  return (
    <div className="grid gap-4 p-3">
      {PALETTE.map((group) => (
        <section key={group.title}>
          <h2 className="mb-1.5 text-xs font-medium text-dim">{group.title}</h2>
          <div className="grid grid-cols-2 gap-1.5 max-lg:grid-cols-1">
            {group.types.map((type) => {
              const { icon: Icon, label, tone, kind } = TYPES[type];
              const fits = !!view && canShow(view, kind);
              return (
                <button
                  key={type}
                  type="button"
                  draggable={fits}
                  disabled={!fits}
                  title={
                    fits
                      ? 'Drag onto the drawing, or click to add'
                      : `${view?.name ?? 'This view'} does not show this`
                  }
                  onDragStart={(e) => {
                    e.dataTransfer.setData(DRAG, type);
                    e.dataTransfer.effectAllowed = 'copy';
                  }}
                  onClick={() => add(type, target)}
                  className="flex h-8 items-center gap-1.5 rounded-sm border bg-panel px-2 text-left text-xs hover:border-current hover:bg-muted disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Icon className="size-3.5 shrink-0" style={{ color: `var(--arch-tone-${tone})` }} />
                  <span className="truncate">{label}</span>
                </button>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}

function Outline() {
  const model = useModel();
  const [query, setQuery] = useState('');
  const children = useMemo(() => {
    const out = new Map<string | null, Element[]>();
    for (const e of model.elements) out.set(e.parent, [...(out.get(e.parent) ?? []), e]);
    return out;
  }, [model]);
  const q = query.trim().toLowerCase();
  const hits = q
    ? model.elements.filter((e) =>
        `${e.name} ${e.id} ${e.technology} ${e.tags.join(' ')}`.toLowerCase().includes(q),
      )
    : null;
  return (
    <>
      <div className="sticky top-0 border-b bg-panel p-2">
        <input
          type="search"
          aria-label="Filter elements"
          placeholder={`Filter ${model.elements.length} elements`}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="control"
        />
      </div>
      <ul className="p-1.5">
        {(hits ?? children.get(null) ?? []).map((e) => (
          <Branch key={e.id} e={e} children_={hits ? new Map() : children} />
        ))}
      </ul>
      {hits?.length === 0 && <p className="px-3 text-[13px] text-dim">No element matches.</p>}
    </>
  );
}

function Branch({ e, children_ }: { e: Element; children_: Map<string | null, Element[]> }) {
  const { selection, select } = useStudio();
  const inside = children_.get(e.id) ?? [];
  const [open, setOpen] = useState(true);
  const { icon: Icon, tone, label } = TYPES[e.type];
  const chosen = selection.elements.includes(e.id);
  return (
    <li>
      <div className={`flex items-center rounded-sm ${chosen ? 'bg-muted' : 'hover:bg-muted'}`}>
        {inside.length > 0 ? (
          <button
            type="button"
            aria-label={`${open ? 'Close' : 'Open'} ${e.name}`}
            aria-expanded={open}
            onClick={() => setOpen(!open)}
            className="grid size-6 shrink-0 place-items-center text-dim"
          >
            <ChevronRight className={`size-3.5 transition-transform ${open ? 'rotate-90' : ''}`} />
          </button>
        ) : (
          <span className="w-6 shrink-0" />
        )}
        <button
          type="button"
          aria-current={chosen || undefined}
          title={`${label}, ${e.id}`}
          onClick={() => select({ elements: [e.id] })}
          className="flex min-w-0 flex-1 items-center gap-2 py-1 pr-2 text-left text-[13px]"
        >
          <Icon className="size-3.5 shrink-0" style={{ color: `var(--arch-tone-${tone})` }} />
          <span className="truncate">{e.name}</span>
        </button>
      </div>
      {open && inside.length > 0 && (
        <ul className="ml-3 border-l pl-1">
          {inside.map((c) => (
            <Branch key={c.id} e={c} children_={children_} />
          ))}
        </ul>
      )}
    </li>
  );
}
