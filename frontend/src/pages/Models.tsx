import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { FileInput, Plus, Trash2 } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { toast } from 'sonner';
import { api, type Code, type Extraction, type Model, type Summary } from '../lib/api';
import { useTitle } from '../lib/hooks';
import { explain } from '../lib/http';
import { blankModel, freeId } from '../lib/model';
import { CodeSource } from '../studio/CodeSource';
import { Busy, Button, Dialog, Empty, IconButton, Labelled, Problem, SelectField } from '../ui/ui';

/** More than this, and finding one by eye takes too long. */
const MANY = 8;

/** The design of this studio. Every studio has it in its library, and this repository has it as a model too. */
const OWN = 'arch';

export function Models() {
  useTitle('');
  const [params, setParams] = useSearchParams();
  // An agent may add a model while this page is open.
  const models = useQuery({ queryKey: ['models'], queryFn: api.models, refetchInterval: 10_000 });
  const [deleting, setDeleting] = useState<Summary | null>(null);
  const [wanted, setWanted] = useState('');
  const words = wanted.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = (models.data ?? []).filter((m) => {
    const text = `${m.name} ${m.id} ${m.description}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
  const own = models.data?.some((m) => m.id === OWN) ? `/m/${OWN}` : `/library/reference/${OWN}`;
  const close = () => setParams({}, { replace: true });
  const actions = (
    <>
      <Button variant="primary" onClick={() => setParams({ new: '' })}>
        <Plus /> New model
      </Button>
      <Button onClick={() => setParams({ import: '' })}>
        <FileInput /> Import from code
      </Button>
    </>
  );

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-5xl px-6 py-8 max-md:px-3">
        <header className="mb-6 flex flex-wrap items-end gap-3">
          <div className="min-w-64 flex-1">
            <h1 className="text-2xl font-semibold">Models</h1>
            <p className="mt-1 text-dim">
              One model per system. Draw it, check it, and generate diagrams, code and infrastructure from it.{' '}
              <Link to={own} className="whitespace-nowrap text-link underline">
                How this studio is built
              </Link>
            </p>
          </div>
          {!!models.data?.length && actions}
        </header>
        {models.isPending && <Busy>Loading models</Busy>}
        {models.error && <Problem title="The models did not load">{explain(models.error)}</Problem>}
        {models.data?.length === 0 && (
          <Empty title="No models yet" action={actions}>
            Start from a reference design, or let the studio read a repository and draw what it finds.
          </Empty>
        )}
        {(models.data?.length ?? 0) > MANY && (
          <div className="mb-3 flex items-center gap-3">
            <input
              type="search"
              aria-label="Find a model"
              placeholder="Find a model"
              value={wanted}
              onChange={(e) => setWanted(e.target.value)}
              className="h-9 w-72 max-w-full rounded-md border border-strong bg-panel px-3 text-sm"
            />
            <span role="status" className="text-[13px] text-dim">
              {words.length ? `${shown.length} of ${models.data?.length}` : `${models.data?.length} models`}
            </span>
          </div>
        )}
        {!!shown.length && (
          <ul className="overflow-hidden rounded-md border bg-panel">
            {shown.map((m) => (
              <li
                key={m.id}
                className="flex items-center gap-3 border-b px-4 py-3 last:border-0 hover:bg-muted"
              >
                <Link to={`/m/${m.id}`} className="min-w-0 flex-1">
                  <span className="text-[15px] font-semibold">{m.name}</span>
                  <span className="ml-2 font-mono text-xs text-dim">{m.id}</span>
                  <span className="line-clamp-2 text-[13px] text-dim">
                    {m.error ? `Cannot be read: ${m.error}` : m.description}
                  </span>
                </Link>
                <Counts m={m} />
                <IconButton label={`Delete ${m.name}`} onClick={() => setDeleting(m)}>
                  <Trash2 />
                </IconButton>
              </li>
            ))}
          </ul>
        )}
      </div>
      <NewModel
        open={params.has('new')}
        from={params.get('new') ?? ''}
        onClose={close}
        models={models.data ?? []}
      />
      <ImportModel open={params.has('import')} onClose={close} models={models.data ?? []} />
      <DeleteModel model={deleting} onClose={() => setDeleting(null)} />
    </div>
  );
}

function Counts({ m }: { m: Summary }) {
  const { error = 0, warning = 0 } = m.findings;
  if (m.error) return <span className="text-xs font-medium text-danger">Broken file</span>;
  return (
    <span className="text-right text-xs whitespace-nowrap text-dim max-md:hidden">
      {m.elements} elements, {m.relations} relations
      <br />
      {error > 0 && (
        <span className="font-medium text-danger">{error === 1 ? '1 error' : `${error} errors`} </span>
      )}
      {warning > 0 && (
        <span className="font-medium text-warning">
          {warning === 1 ? '1 warning' : `${warning} warnings`}
        </span>
      )}
      {!error && !warning && <span className="font-medium text-success">Checks pass</span>}
      {m.proposed > 0 && (
        <>
          <br />
          <Link to={`/m/${m.id}/decisions`} className="text-link underline">
            {m.proposed === 1 ? '1 proposal' : `${m.proposed} proposals`}
          </Link>
        </>
      )}
    </span>
  );
}

function useCreate(models: Summary[]) {
  const go = useNavigate();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: (model: Model) => api.create(freeId(models, model.name), model),
    onSuccess: (stored) => {
      queries.invalidateQueries({ queryKey: ['models'] });
      go(`/m/${stored.id}`);
    },
  });
}

interface DialogProps {
  open: boolean;
  onClose: () => void;
  models: Summary[];
}

function NewModel({ open, onClose, models, from }: DialogProps & { from: string }) {
  const [name, setName] = useState('');
  const [picked, setPicked] = useState<string | null>(null);
  const start = picked ?? from;
  const library = useQuery({ queryKey: ['library', ''], queryFn: () => api.library() });
  const references = library.data?.filter((p) => p.section === 'reference') ?? [];
  const create = useCreate(models);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    let model = blankModel(name.trim());
    if (start) {
      try {
        const page = await api.page('reference', start);
        model = { ...(await api.parse(page.body)), name: name.trim() };
      } catch (error) {
        toast.error('The reference design did not load', { description: explain(error) });
        return;
      }
    }
    create.mutate(model);
  };
  return (
    <Dialog open={open} onOpenChange={onClose} title="New model">
      <form onSubmit={submit} className="grid gap-4">
        <Labelled label="Name of the system">
          {(id) => (
            <input
              id={id}
              className="control"
              required
              maxLength={120}
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          )}
        </Labelled>
        <SelectField
          label="Start from"
          value={start}
          onPick={setPicked}
          hint={references.find((r) => r.id === start)?.summary}
          choices={[['', 'An empty drawing board'], ...references.map((r) => [r.id, r.title] as const)]}
        />
        {create.error && <Problem title="The model was not created">{explain(create.error)}</Problem>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={!name.trim() || create.isPending}>
            Create
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function ImportModel({ open, onClose, models }: DialogProps) {
  const [code, setCode] = useState<Code | null>(null);
  const extractors = useQuery({ queryKey: ['extractors'], queryFn: api.extractors, staleTime: Infinity });
  const extract = useMutation({ mutationFn: api.extract });
  const create = useCreate(models);
  const found = extract.data;
  return (
    <Dialog
      wide
      open={open}
      onOpenChange={onClose}
      title="Import from code"
      description="The studio reads the files, without running anything, and draws what it finds."
    >
      <div className="grid gap-4">
        <CodeSource
          value={code}
          onChange={(c) => {
            setCode(c);
            extract.reset();
          }}
        />
        <details className="text-[13px]">
          <summary className="text-dim">What it understands</summary>
          <ul className="mt-2 grid gap-1">
            {extractors.data?.map((x) => (
              <li key={x.id}>
                <span className="font-medium">{x.title}</span> <span className="text-dim">{x.finds}</span>
              </li>
            ))}
          </ul>
        </details>
        {extract.error && <Problem title="The code was not read">{explain(extract.error)}</Problem>}
        {create.error && <Problem title="The model was not created">{explain(create.error)}</Problem>}
        {found && <Found x={found} titles={new Map(extractors.data?.map((e) => [e.id, e.title]))} />}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          {found && found.model.elements.length > 0 ? (
            <Button variant="primary" disabled={create.isPending} onClick={() => create.mutate(found.model)}>
              Create the model
            </Button>
          ) : (
            <Button
              variant="primary"
              disabled={!code || extract.isPending}
              onClick={() => code && extract.mutate(code)}
            >
              {extract.isPending ? 'Reading…' : 'Read the code'}
            </Button>
          )}
        </div>
      </div>
    </Dialog>
  );
}

function Found({ x, titles }: { x: Extraction; titles: Map<string, string> }) {
  const { elements, relations, entities, operations, decisions } = x.model;
  return (
    <div role="status" className="rounded-md border px-4 py-3 text-[13px]">
      {elements.length ? (
        <>
          <p className="font-medium">
            {elements.length} elements, {relations.length} relations, {entities.length} entities,{' '}
            {operations.length} operations{decisions.length > 0 && `, ${decisions.length} decisions`}
          </p>
          <p className="text-dim">From {x.used.map((u) => titles.get(u) ?? u).join(', ')}</p>
        </>
      ) : (
        <p>
          Nothing here describes a system the studio understands. Try the folder that holds the compose file
          or the code.
        </p>
      )}
      {x.warnings.map((w) => (
        <p key={w} className="mt-1 text-warning">
          {w}
        </p>
      ))}
    </div>
  );
}

function DeleteModel({ model, onClose }: { model: Summary | null; onClose: () => void }) {
  const queries = useQueryClient();
  const remove = useMutation({
    mutationFn: (id: string) => api.remove(id),
    onSuccess: () => {
      queries.invalidateQueries({ queryKey: ['models'] });
      onClose();
    },
    onError: (e) => toast.error('The model was not deleted', { description: explain(e) }),
  });
  return (
    <Dialog
      open={!!model}
      onOpenChange={onClose}
      title={`Delete ${model?.name}?`}
      description={`This deletes ${model?.id}.arch.yml from disk. If the file is in git, git still has it.`}
    >
      <div className="flex justify-end gap-2">
        <Button onClick={onClose}>Keep it</Button>
        <Button variant="danger" disabled={remove.isPending} onClick={() => model && remove.mutate(model.id)}>
          Delete
        </Button>
      </div>
    </Dialog>
  );
}
