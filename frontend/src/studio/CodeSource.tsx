import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, Folder, FolderUp } from 'lucide-react';
import { useRef, useState } from 'react';
import { api, type Code } from '../lib/api';
import { type Picked, readPicked } from '../lib/files';
import { Button } from '../ui/ui';

/** Choose code: a folder the server may read, or files from this computer. */
export function CodeSource({
  value,
  onChange,
}: {
  value: Code | null;
  onChange: (code: Code | null) => void;
}) {
  const [at, setAt] = useState('');
  const [picked, setPicked] = useState<Picked | null>(null);
  const [reading, setReading] = useState(false);
  const folderInput = useRef<HTMLInputElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const roots = useQuery({ queryKey: ['folders', ''], queryFn: () => api.folders('') });
  const inside = useQuery({ queryKey: ['folders', at], queryFn: () => api.folders(at), enabled: !!at });

  const take = async (list: FileList | null) => {
    if (!list?.length) return;
    setReading(true);
    const found = await readPicked(list);
    setReading(false);
    setPicked(found);
    setAt('');
    onChange(Object.keys(found.files).length ? { files: found.files, name: found.name } : null);
  };
  const open = (path: string) => {
    setAt(path);
    setPicked(null);
    onChange(path ? { path, name: path.split('/').at(-1) } : null);
  };
  const shown = at ? inside.data?.items : roots.data?.items;

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => folderInput.current?.click()} disabled={reading}>
          <FolderUp /> Choose a folder
        </Button>
        <Button onClick={() => fileInput.current?.click()} disabled={reading}>
          Choose files
        </Button>
        <input
          ref={folderInput}
          type="file"
          className="hidden"
          aria-label="Folder of code"
          {...{ webkitdirectory: '' }}
          onChange={(e) => take(e.target.files)}
        />
        <input
          ref={fileInput}
          type="file"
          multiple
          className="hidden"
          aria-label="Files of code"
          onChange={(e) => take(e.target.files)}
        />
      </div>
      <p className="text-xs text-dim">
        Files go to your own studio server and are not kept. <code className="font-mono">.env</code> files,
        dependencies and build output are left out.
      </p>
      {reading && <p role="status">Reading files…</p>}
      {picked && (
        <p className="text-[13px]" role="status">
          {Object.keys(picked.files).length
            ? `${Object.keys(picked.files).length} files from ${picked.name || 'your selection'}, ${picked.skipped} left out.`
            : 'None of these files can be read as architecture. Try the folder that holds the code.'}
        </p>
      )}
      {!!roots.data?.items.length && (
        <div className="rounded-md border">
          <div className="flex items-center gap-1 border-b px-2 py-1.5 text-[13px]">
            {at && (
              <button
                type="button"
                aria-label="Up one folder"
                className="rounded-sm p-1 hover:bg-muted"
                onClick={() => open(at.split('/').slice(0, -1).join('/'))}
              >
                <ChevronLeft className="size-4" />
              </button>
            )}
            <span className={at ? 'font-mono text-xs' : 'text-dim'}>
              {at || 'Folders this server can read'}
            </span>
            {at && value?.path === at && (
              <span className="ml-auto text-xs font-medium text-success">Chosen</span>
            )}
          </div>
          <ul className="max-h-56 overflow-y-auto p-1">
            {shown?.map((path) => (
              <li key={path}>
                <button
                  type="button"
                  onClick={() => open(path)}
                  className="flex w-full items-center gap-2 rounded-sm px-2 py-1 text-left text-[13px] hover:bg-muted"
                >
                  <Folder className="size-4 text-dim" />
                  {path.split('/').at(-1)}
                </button>
              </li>
            ))}
            {shown?.length === 0 && <li className="px-2 py-1 text-[13px] text-dim">No folders inside.</li>}
          </ul>
        </div>
      )}
    </div>
  );
}
