import { ArrowDownUp, ArrowLeftRight, Download, Plus, RotateCcw } from 'lucide-react';
import { DropdownMenu } from 'radix-ui';
import { toast } from 'sonner';
import { api } from '../lib/api';
import { download, svgToPng } from '../lib/files';
import { explain } from '../lib/http';
import { type Lens, LENSES } from '../lib/kinds';
import { blankView, freeId, ownView } from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { IconButton, Select } from '../ui/ui';
import { useStudioData } from './context';

export function ViewBar({ lens, onLens }: { lens: Lens; onLens: (lens: Lens) => void }) {
  const model = useModel();
  const { edit, show, select, drawn } = useStudio();
  const { views, view } = useStudioData();

  const change = (fn: (v: NonNullable<typeof view>) => void) =>
    view &&
    edit((m) => {
      const v = ownView(m, views, view.id);
      if (v) fn(v);
    });

  const add = () => {
    let id = '';
    edit((m) => {
      ownView(m, views, '');
      id = freeId(m.views, 'New view');
      m.views.push(blankView({ id, name: 'New view', kind: 'container' }));
    });
    show(id);
    select({});
  };

  const picture = async (as: 'svg' | 'png') => {
    if (!view) return;
    try {
      const { files } = await api.files(model, 'svg', { view: view.id });
      const svg = files[0].content;
      download(`${view.id}.${as}`, as === 'svg' ? svg : await svgToPng(svg), 'image/svg+xml');
    } catch (e) {
      toast.error('The picture was not made', { description: explain(e) });
    }
  };

  return (
    <div className="flex h-10 shrink-0 items-center gap-1 border-b bg-panel pr-2">
      <div role="tablist" aria-label="Views" className="flex h-full min-w-0 items-stretch overflow-x-auto">
        {views.map((v) => (
          <button
            key={v.id}
            type="button"
            role="tab"
            aria-selected={v.id === view?.id}
            onClick={() => {
              show(v.id);
              select({});
            }}
            className="shrink-0 border-b-2 border-transparent px-3 text-[13px] text-dim hover:text-ink aria-selected:border-accent aria-selected:font-medium aria-selected:text-ink"
          >
            {v.name}
          </button>
        ))}
      </div>
      <IconButton label="Add a view" onClick={add}>
        <Plus />
      </IconButton>
      <div className="flex-1" />
      <label className="flex shrink-0 items-center gap-1.5 text-xs text-dim max-md:hidden">
        Colour by
        <Select
          value={lens}
          onPick={(x) => onLens(x as Lens)}
          choices={Object.entries(LENSES)}
          className="!min-h-7 !w-auto !py-0"
        />
      </label>
      <IconButton
        label={drawn === 'TB' ? 'Lay out left to right' : 'Lay out top to bottom'}
        disabled={!view}
        onClick={() => change((v) => (v.direction = drawn === 'TB' ? 'LR' : 'TB'))}
      >
        {drawn === 'TB' ? <ArrowLeftRight /> : <ArrowDownUp />}
      </IconButton>
      <IconButton
        label="Tidy up: forget where things were dragged"
        disabled={!view || Object.keys(view.positions).length === 0}
        onClick={() => change((v) => (v.positions = {}))}
      >
        <RotateCcw />
      </IconButton>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger asChild>
          <button
            type="button"
            aria-label="Download this view"
            disabled={!view}
            className="inline-flex size-8 items-center justify-center rounded-sm text-dim hover:bg-muted hover:text-ink disabled:opacity-40"
          >
            <Download className="size-4" />
          </button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content
            align="end"
            className="z-(--fleet-layer-overlay) min-w-40 rounded-md border bg-panel p-1 text-[13px] shadow-2"
          >
            {(['svg', 'png'] as const).map((as) => (
              <DropdownMenu.Item
                key={as}
                onSelect={() => picture(as)}
                className="cursor-pointer rounded-sm px-2 py-1.5 outline-none data-highlighted:bg-muted"
              >
                Download as {as.toUpperCase()}
              </DropdownMenu.Item>
            ))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    </div>
  );
}
