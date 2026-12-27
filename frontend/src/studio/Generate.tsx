import { useQuery } from '@tanstack/react-query';
import { Check, Copy, Download, FileArchive, FolderGit2 } from 'lucide-react';
import { useMemo, useState } from 'react';
import { toast } from 'sonner';
import { api, type Code, type GeneratedFile, type Generator } from '../lib/api';
import { download } from '../lib/files';
import { useLive } from '../lib/hooks';
import { ApiError, explain } from '../lib/http';
import { useModel } from '../lib/store';
import { Markdown } from '../ui/lazy';
import { Mermaid } from '../ui/Mermaid';
import { Button, type Choice, Dialog, Empty, IconButton, Problem, SelectField, TextField } from '../ui/ui';
import { CodeSource } from './CodeSource';
import { useStudioData } from './context';
import { Page } from './ListPane';
import { SitePreview } from './SitePreview';

const GROUPS: Generator['group'][] = ['Diagrams', 'Code', 'Infrastructure', 'Documents'];

export function Generate() {
  const model = useModel();
  const { views } = useStudioData();
  const generators = useQuery({ queryKey: ['generators'], queryFn: api.generators, staleTime: Infinity });
  const [id, setId] = useState('svg');
  const [options, setOptions] = useState<Record<string, string>>({});
  const [path, setPath] = useState('');
  const [code, setCode] = useState<Code | null>(null);
  const [choosing, setChoosing] = useState(false);
  const generator = generators.data?.find((g) => g.id === id);

  const from = generator?.reads ? code : null;
  const ask = useMemo(() => ({ model, id, options, from }), [model, id, options, from]);
  const made = useLive(
    ask,
    ({ model, id, options, from }, signal) => api.files(model, id, options, signal, from),
    80,
  );
  const files = made.data?.files ?? [];
  const file = files.find((f) => f.path === path) ?? files[0];
  const serving = [...new Set(model.operations.map((o) => o.element))];

  const choices = (o: Generator['options'][number]): Choice[] => {
    if (o.kind === 'view') return [['', 'Every view'], ...views.map((v): Choice => [v.id, v.name])];
    if (o.kind === 'element')
      return [
        ['', 'Every service'],
        ...serving.map((s): Choice => [s, model.elements.find((e) => e.id === s)?.name ?? s]),
      ];
    if (o.kind === 'entity')
      return [['', 'Every entity'], ...model.entities.map((e): Choice => [e.id, e.name])];
    return o.choices.map((c) => [c, c]);
  };
  const zip = async () => {
    try {
      download(`${id}.zip`, await api.archive(model, id, options, from));
    } catch (e) {
      toast.error('The archive was not made', { description: explain(e) });
    }
  };

  return (
    <>
      <nav
        aria-label="Generators"
        className="w-60 shrink-0 overflow-y-auto border-r bg-panel p-2 max-lg:w-44 max-md:w-32"
      >
        {GROUPS.map((group) => (
          <section key={group} className="mb-3">
            <h2 className="px-2 py-1 text-xs font-medium text-dim">{group}</h2>
            {generators.data
              ?.filter((g) => g.group === group)
              .map((g) => (
                <button
                  key={g.id}
                  type="button"
                  aria-current={g.id === id || undefined}
                  onClick={() => {
                    setId(g.id);
                    setOptions({});
                    setPath('');
                  }}
                  className="w-full rounded-sm px-2 py-1.5 text-left text-[13px] hover:bg-muted aria-[current]:bg-muted aria-[current]:font-medium"
                >
                  {g.title}
                </button>
              ))}
          </section>
        ))}
      </nav>
      <Page>
        {generator && (
          <header className="mb-4 flex flex-wrap items-end gap-3">
            <div className="min-w-60 flex-1">
              <h2 className="text-lg font-semibold">{generator.title}</h2>
              <p className="text-[13px] text-dim">{generator.makes}.</p>
            </div>
            {generator.reads && (
              <Button onClick={() => setChoosing(true)}>
                <FolderGit2 /> {code ? code.name || 'Chosen files' : 'Add its repository'}
              </Button>
            )}
            {generator.options.map((o) => (
              <div key={o.id} className="w-44">
                {o.kind === 'text' ? (
                  <TextField
                    label={o.title}
                    placeholder="https://"
                    value={options[o.id] ?? ''}
                    refuse={(v) => (v && !/^https?:\/\//.test(v) ? 'Start with https://' : undefined)}
                    onCommit={(v) => setOptions({ ...options, [o.id]: v })}
                  />
                ) : (
                  <SelectField
                    label={o.title}
                    value={options[o.id] ?? o.default}
                    choices={choices(o)}
                    onPick={(v) => setOptions({ ...options, [o.id]: v })}
                  />
                )}
              </div>
            ))}
            <Button variant="primary" onClick={zip} disabled={!files.length || !!made.error}>
              <FileArchive /> Download all
            </Button>
          </header>
        )}
        <Dialog
          open={choosing}
          onOpenChange={setChoosing}
          title="The repository of this design"
          description="Its documents, features and facts then come with the design."
        >
          <CodeSource value={code} onChange={setCode} />
          <div className="mt-4 flex justify-end gap-2">
            {code && <Button onClick={() => setCode(null)}>Without a repository</Button>}
            <Button variant="primary" onClick={() => setChoosing(false)}>
              Done
            </Button>
          </div>
        </Dialog>
        {made.error ? (
          made.error instanceof ApiError && made.error.code === 'generate.not_possible' ? (
            <Empty title="This model is not ready for that">{explain(made.error)}</Empty>
          ) : (
            <Problem title="Nothing was generated">{explain(made.error)}</Problem>
          )
        ) : (
          file && (
            <div className="grid grid-cols-[220px_minmax(0,1fr)] gap-4 max-lg:grid-cols-1">
              <ul
                aria-label="Files"
                className="max-h-[75vh] self-start overflow-auto font-mono text-xs max-lg:max-h-48"
              >
                {files.map((f) => (
                  <li key={f.path}>
                    <button
                      type="button"
                      aria-current={f === file || undefined}
                      onClick={() => setPath(f.path)}
                      className="w-full rounded-sm px-2 py-1 text-left break-all hover:bg-muted aria-[current]:bg-muted aria-[current]:font-medium"
                    >
                      {f.path}
                    </button>
                  </li>
                ))}
              </ul>
              <Preview key={file.path} file={file} files={files} onOpen={setPath} />
            </div>
          )
        )}
      </Page>
    </>
  );
}

function Preview({
  file,
  files,
  onOpen,
}: {
  file: GeneratedFile;
  files: GeneratedFile[];
  onOpen: (path: string) => void;
}) {
  const site = file.path.endsWith('.html');
  const drawable = site || /\.(svg|mmd|md)$/.test(file.path);
  const [raw, setRaw] = useState(false);
  const [copied, setCopied] = useState(false);
  return (
    <section aria-label={file.path} className="min-w-0 overflow-hidden rounded-md border bg-panel">
      <header className="flex items-center gap-1 border-b py-1 pr-1 pl-3">
        <span className="min-w-0 flex-1 truncate font-mono text-xs">{file.path}</span>
        {drawable && (
          <Button variant="ghost" onClick={() => setRaw(!raw)}>
            {raw ? 'Show the result' : 'Show the text'}
          </Button>
        )}
        <IconButton
          label="Copy"
          onClick={async () => {
            await navigator.clipboard.writeText(file.content);
            setCopied(true);
            setTimeout(() => setCopied(false), 1500);
          }}
        >
          {copied ? <Check /> : <Copy />}
        </IconButton>
        <IconButton label="Download this file" onClick={() => download(file.path, file.content)}>
          <Download />
        </IconButton>
      </header>
      {site && !raw ? (
        <SitePreview file={file} files={files} onOpen={onOpen} />
      ) : drawable && !raw ? (
        <div className="max-h-[70vh] overflow-auto p-4">
          {file.path.endsWith('.svg') && (
            <img
              alt={file.path}
              src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(file.content)}`}
            />
          )}
          {file.path.endsWith('.mmd') && <Mermaid text={file.content} label={file.path} />}
          {file.path.endsWith('.md') && <Markdown>{file.content}</Markdown>}
        </div>
      ) : (
        <pre tabIndex={0} className="max-h-[70vh] overflow-auto p-4 font-mono text-xs leading-relaxed">
          {file.content}
        </pre>
      )}
    </section>
  );
}
