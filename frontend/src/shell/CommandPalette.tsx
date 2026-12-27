import { useQuery } from '@tanstack/react-query';
import { Command } from 'cmdk';
import { type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { api } from '../lib/api';
import { setTheme } from '../lib/hooks';
import { TYPES } from '../lib/kinds';
import { useStudio } from '../lib/store';
import { SECTIONS } from '../studio/sections';

const GROUP =
  '[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-3 [&_[cmdk-group-heading]]:pb-1 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-dim';

export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const go = useNavigate();
  const { id, model, select, undo, redo } = useStudio();
  const models = useQuery({ queryKey: ['models'], queryFn: api.models, enabled: open });
  const library = useQuery({ queryKey: ['library', ''], queryFn: () => api.library(), enabled: open });
  const run = (action: () => void) => () => {
    onOpenChange(false);
    action();
  };

  return (
    <Command.Dialog
      open={open}
      onOpenChange={onOpenChange}
      label="Search or run"
      overlayClassName="fixed inset-0 z-(--fleet-layer-overlay) bg-scrim"
      contentClassName="fixed top-[12vh] left-1/2 z-(--fleet-layer-dialog) w-[calc(100vw-32px)] max-w-xl -translate-x-1/2 overflow-hidden rounded-md border bg-panel shadow-2"
    >
      <Command.Input
        placeholder={
          model
            ? `Find an element of ${model.name}, a page or an action`
            : 'Find a model, a page or an action'
        }
        className="w-full border-b bg-transparent px-4 py-3 text-[15px] outline-none placeholder:text-dim"
      />
      <Command.List className="max-h-[52vh] overflow-y-auto pb-2">
        <Command.Empty className="px-4 py-6 text-dim">Nothing has that name.</Command.Empty>
        {model && (
          <>
            <Command.Group heading="Elements" className={GROUP}>
              {model.elements.map((e) => {
                const Icon = TYPES[e.type].icon;
                return (
                  <Item
                    key={e.id}
                    value={`element ${e.id} ${e.name}`}
                    onSelect={run(() => {
                      select({ elements: [e.id] });
                      go(`/m/${id}`);
                    })}
                  >
                    <Icon className="size-4 text-dim" />
                    {e.name}
                    <span className="ml-auto text-xs text-dim">{TYPES[e.type].label}</span>
                  </Item>
                );
              })}
            </Command.Group>
            <Command.Group heading="This model" className={GROUP}>
              {SECTIONS.filter((s) => !s.fits || (model && s.fits(model))).map((s) => (
                <Item key={s.path} value={`open ${s.title}`} onSelect={run(() => go(`/m/${id}/${s.path}`))}>
                  <s.icon className="size-4 text-dim" />
                  {s.title}
                </Item>
              ))}
              <Item value="undo" onSelect={run(undo)}>
                Undo
              </Item>
              <Item value="redo" onSelect={run(redo)}>
                Redo
              </Item>
            </Command.Group>
          </>
        )}
        <Command.Group heading="Models" className={GROUP}>
          {models.data?.map((m) => (
            <Item key={m.id} value={`model ${m.id} ${m.name}`} onSelect={run(() => go(`/m/${m.id}`))}>
              {m.name}
            </Item>
          ))}
          <Item value="new model" onSelect={run(() => go('/?new'))}>
            New model
          </Item>
          <Item value="import extract from code" onSelect={run(() => go('/?import'))}>
            Import from code
          </Item>
        </Command.Group>
        <Command.Group heading="Library" className={GROUP}>
          {library.data?.map((p) => (
            <Item
              key={`${p.section}/${p.id}`}
              value={`library ${p.section} ${p.title} ${p.tags.join(' ')}`}
              onSelect={run(() => go(`/library/${p.section}/${p.id}`))}
            >
              {p.title}
              <span className="ml-auto text-xs text-dim">{p.section}</span>
            </Item>
          ))}
        </Command.Group>
        <Command.Group heading="Theme" className={GROUP}>
          {(['light', 'dark', 'auto'] as const).map((t) => (
            <Item key={t} value={`${t} theme colour`} onSelect={run(() => setTheme(t))}>
              {t === 'auto' ? 'Follow the system' : `Use the ${t} theme`}
            </Item>
          ))}
        </Command.Group>
      </Command.List>
    </Command.Dialog>
  );
}

function Item({ children, ...rest }: { value: string; onSelect: () => void; children: ReactNode }) {
  return (
    <Command.Item
      {...rest}
      className="mx-2 flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1.5 text-[13px] data-[selected=true]:bg-muted"
    >
      {children}
    </Command.Item>
  );
}
