import { Plus } from 'lucide-react';
import type { ReactNode } from 'react';
import { IconButton } from '../ui/ui';

export interface Row {
  id: string;
  title: string;
  note?: string;
}

/** A list on the left that picks what the rest of the page edits. */
export function ListPane({
  title,
  rows,
  current,
  onPick,
  onAdd,
  addLabel,
}: {
  title: string;
  rows: Row[];
  current: string | undefined;
  onPick: (id: string) => void;
  onAdd: () => void;
  addLabel: string;
}) {
  return (
    <aside
      aria-label={title}
      className="flex w-60 shrink-0 flex-col border-r bg-panel max-lg:w-44 max-md:w-32"
    >
      <header className="flex h-10 shrink-0 items-center border-b pr-1 pl-3">
        <h2 className="flex-1 truncate text-[13px] font-semibold">{title}</h2>
        <IconButton label={addLabel} onClick={onAdd}>
          <Plus />
        </IconButton>
      </header>
      <ul className="min-h-0 flex-1 overflow-y-auto p-1.5">
        {rows.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              aria-current={r.id === current || undefined}
              onClick={() => onPick(r.id)}
              className="w-full rounded-sm px-2 py-1.5 text-left hover:bg-muted aria-[current]:bg-muted"
            >
              <span className="block truncate text-[13px] font-medium">{r.title}</span>
              {r.note && <span className="block truncate text-xs text-dim">{r.note}</span>}
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}

export function Page({ children }: { children: ReactNode }) {
  return <div className="min-w-0 flex-1 overflow-y-auto px-6 py-5 max-md:px-3">{children}</div>;
}
