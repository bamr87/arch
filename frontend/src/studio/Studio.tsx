import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Redo2, Save, Undo2 } from 'lucide-react';
import { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { Link, NavLink, Outlet, useBlocker, useParams } from 'react-router';
import { toast } from 'sonner';
import { api } from '../lib/api';
import { useLinked, useLive, useTitle } from '../lib/hooks';
import { ApiError, explain } from '../lib/http';
import { useDirty, useStudio } from '../lib/store';
import { MOD } from '../lib/platform';
import { Busy, Button, Dialog, Empty, IconButton } from '../ui/ui';
import { StudioContext } from './context';
import { SECTIONS } from './sections';

export function Studio() {
  const { id = '' } = useParams();
  const { open, close, id: openId } = useStudio();
  const stored = useQuery({
    queryKey: ['model', id],
    queryFn: () => api.model(id),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

  useEffect(() => {
    if (stored.data) open(stored.data);
  }, [stored.data, open]);
  useEffect(() => close, [id, close]);

  if (stored.error) {
    const gone = stored.error instanceof ApiError && stored.error.status === 404;
    return (
      <Empty
        title={gone ? `There is no model called ${id}` : 'This model cannot be opened'}
        action={
          <Link to="/" className="text-link underline">
            See all models
          </Link>
        }
      >
        {gone ? 'It may have been renamed or deleted.' : explain(stored.error)}
      </Empty>
    );
  }
  return openId === id && stored.data ? (
    <Workbench reload={() => stored.refetch()} />
  ) : (
    <Busy>Opening the model</Busy>
  );
}

function Workbench({ reload }: { reload: () => Promise<unknown> }) {
  const { id, model, revision, past, future, undo, redo, viewId, markSaved, show, select } = useStudio();
  const dirty = useDirty();
  const queries = useQueryClient();
  const [saving, setSaving] = useState(false);
  const [conflict, setConflict] = useState(false);
  const version = useQuery({ queryKey: ['version'], queryFn: api.version, staleTime: Infinity });
  const readOnly = version.data?.read_only ?? false;
  useTitle(model?.name ?? '');

  const linked = useLinked();
  useEffect(() => {
    if (linked.view) show(linked.view);
    if (!linked.select) return;
    const names = linked.select.split(',');
    select({
      elements: names.filter((n) => !n.includes(':')),
      relations: names.filter((n) => n.includes(':')),
    });
  }, [linked.view, linked.select, show, select]);

  // An agent, a person or git may change the file while it is open here.
  const onDisk = useQuery({
    queryKey: ['revision', id],
    queryFn: async () => {
      const found = await api.revision(id);
      const clean = () => useStudio.getState().model === useStudio.getState().saved;
      if (found === useStudio.getState().revision || !clean()) return found;
      const theirs = await api.model(id);
      const now = useStudio.getState();
      if (now.id === id && clean() && now.revision !== theirs.revision) {
        now.follow(theirs);
        queries.invalidateQueries({ queryKey: ['models'] });
        toast('Someone else saved this model', {
          description: 'You are looking at their version. Undo takes it back.',
        });
      }
      return theirs.revision;
    },
    refetchInterval: 2000,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  });
  const behind = dirty && !saving && !!onDisk.data && onDisk.data !== revision;

  const checked = useLive(
    model,
    (m, signal) => (m ? api.checks(m, signal) : Promise.reject(new Error('closed'))),
    200,
  );
  const own = model?.views;
  const suggested = useLive(
    own?.length ? null : model,
    (m, signal) => (m ? api.views(m, signal) : Promise.resolve([])),
    0,
  );
  const views = useMemo(() => (own?.length ? own : (suggested.data ?? [])), [own, suggested.data]);
  const view = views.find((v) => v.id === viewId) ?? views[0];

  const save = useCallback(async () => {
    // A field hands its text over when it loses focus.
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    const { model, saved, text, revision } = useStudio.getState();
    if (!model || model === saved) return;
    setSaving(true);
    try {
      const done =
        text === null ? await api.save(id, model, revision) : await api.saveText(id, text, revision);
      markSaved(model, done.revision);
      queries.setQueryData(['revision', id], done.revision);
      queries.invalidateQueries({ queryKey: ['models'] });
      toast.success('Saved', { duration: 1500 });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setConflict(true);
      else toast.error('Not saved', { description: explain(e) });
    } finally {
      setSaving(false);
    }
  }, [id, markSaved, queries]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return;
      const key = e.key.toLowerCase();
      if (key === 's') {
        e.preventDefault();
        void save();
      }
      // Text fields and the YAML editor have an undo of their own.
      const typing = (e.target as HTMLElement).closest('input, textarea, .cm-editor');
      if (typing) return;
      if (key === 'z') {
        e.preventDefault();
        if (e.shiftKey) redo();
        else undo();
      }
      if (key === 'y') {
        e.preventDefault();
        redo();
      }
    };
    addEventListener('keydown', onKey);
    return () => removeEventListener('keydown', onKey);
  }, [save, undo, redo]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener('beforeunload', warn);
    return () => removeEventListener('beforeunload', warn);
  }, [dirty]);

  const blocker = useBlocker(
    ({ nextLocation }) => dirty && !(nextLocation.pathname + '/').startsWith(`/m/${id}/`),
  );

  const data = useMemo(
    () => ({
      findings: checked.data?.findings ?? [],
      threats: checked.data?.threats ?? [],
      checking: checked.busy,
      views,
      view,
      problem: checked.error ? explain(checked.error) : '',
      save,
      saving,
      readOnly,
    }),
    [checked, views, view, save, saving, readOnly],
  );
  const open = data.findings.filter((f) => !f.accepted && f.severity !== 'info').length;

  if (!model) return null;
  return (
    <StudioContext value={data}>
      <div className="flex h-11 shrink-0 items-center gap-1 border-b bg-panel px-3">
        <h1 className="min-w-0 truncate text-[14px] font-semibold">{model.name}</h1>
        <span className="mr-auto pl-2 text-xs whitespace-nowrap text-dim" aria-live="polite">
          {readOnly ? 'Read only' : saving ? 'Saving' : dirty ? 'Not saved' : 'Saved'}
          {behind && ', and the file has changed'}
        </span>
        <IconButton label={`Undo (${MOD}Z)`} disabled={!past.length} onClick={undo}>
          <Undo2 />
        </IconButton>
        <IconButton label={`Redo (${MOD}Shift Z)`} disabled={!future.length} onClick={redo}>
          <Redo2 />
        </IconButton>
        <Button variant="primary" className="ml-1" disabled={!dirty || saving || readOnly} onClick={save}>
          <Save /> Save
        </Button>
      </div>
      <div className="flex min-h-0 flex-1 max-md:flex-col">
        <nav
          aria-label="Model"
          className="flex w-[76px] shrink-0 flex-col gap-0.5 overflow-auto border-r bg-panel p-1.5 max-md:w-full max-md:flex-row max-md:border-r-0 max-md:border-b"
        >
          {SECTIONS.filter((s) => s.fits?.(model) ?? true).map((s) => (
            <NavLink
              key={s.path}
              to={s.path}
              end={!s.path}
              className="relative flex shrink-0 flex-col items-center gap-1 rounded-sm px-1 py-2 text-[11px] text-dim hover:bg-muted hover:text-ink aria-[current=page]:bg-muted aria-[current=page]:font-medium aria-[current=page]:text-ink"
            >
              <s.icon className="size-[18px]" />
              {s.title}
              {s.path === 'checks' && open > 0 && (
                <span className="absolute top-1 right-2.5 grid h-4 min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-semibold text-panel">
                  {open}
                  <span className="sr-only"> open findings</span>
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="flex min-h-0 min-w-0 flex-1">
          <Suspense fallback={<Busy />}>
            <Outlet />
          </Suspense>
        </div>
      </div>

      <Dialog
        open={blocker.state === 'blocked'}
        onOpenChange={(on) => !on && blocker.reset?.()}
        title="Leave without saving?"
        description={`The changes to ${model.name} are only in this tab.`}
      >
        <div className="flex flex-wrap justify-end gap-2">
          <Button onClick={() => blocker.reset?.()}>Stay</Button>
          <Button variant="danger" onClick={() => blocker.proceed?.()}>
            Discard changes
          </Button>
          <Button
            variant="primary"
            onClick={async () => {
              await save();
              if (useStudio.getState().model === useStudio.getState().saved) blocker.proceed?.();
              else blocker.reset?.();
            }}
          >
            Save and leave
          </Button>
        </div>
      </Dialog>
      <Dialog
        open={conflict}
        onOpenChange={setConflict}
        title="The file changed on disk"
        description="Someone, an agent or another tab, saved this model after you opened it."
      >
        <div className="flex flex-wrap justify-end gap-2">
          <Button onClick={() => setConflict(false)}>Keep editing</Button>
          <Button
            onClick={async () => {
              const theirs = await api.model(id);
              useStudio.setState({ revision: theirs.revision });
              setConflict(false);
              await save();
            }}
          >
            Save mine over it
          </Button>
          <Button
            variant="primary"
            onClick={async () => {
              setConflict(false);
              await reload();
            }}
          >
            Load theirs
          </Button>
        </div>
      </Dialog>
    </StudioContext>
  );
}
