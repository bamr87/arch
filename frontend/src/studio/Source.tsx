import { yaml } from '@codemirror/lang-yaml';
import CodeMirror, { EditorView } from '@uiw/react-codemirror';
import { useEffect, useRef, useState } from 'react';
import { api, type Model } from '../lib/api';
import { useTheme } from '../lib/hooks';
import { ApiError, type Detail, explain } from '../lib/http';
import { useStudio } from '../lib/store';
import { Busy } from '../ui/ui';

const EXTENSIONS = [
  yaml(),
  EditorView.contentAttributes.of({ 'aria-label': 'The model as YAML', tabindex: '0' }),
];

export function Source() {
  const { id, model, text: typed, type } = useStudio();
  const { isDark } = useTheme();
  const [text, setText] = useState<string | null>(typed);
  const [problems, setProblems] = useState<Detail[]>([]);
  /** The model that the text in the editor stands for. */
  const shown = useRef<Model | null>(typed === null ? null : model);

  // Undo, or an edit made somewhere else, replaces the text.
  useEffect(() => {
    if (!model || shown.current === model) return;
    const stop = new AbortController();
    api.format(model, id, stop.signal).then(
      (r) => {
        shown.current = model;
        setText(r.text);
        setProblems([]);
      },
      (e) => stop.signal.aborted || setProblems([{ field: 'model', code: '', message: explain(e) }]),
    );
    return () => stop.abort();
  }, [model, id]);

  const timer = useRef<{ wait: ReturnType<typeof setTimeout>; stop: AbortController } | null>(null);
  const cancel = () => {
    if (!timer.current) return;
    clearTimeout(timer.current.wait);
    timer.current.stop.abort();
  };
  useEffect(() => cancel, []);

  const onChange = (next: string) => {
    if (next === text) return;
    setText(next);
    cancel();
    const stop = new AbortController();
    const wait = setTimeout(async () => {
      try {
        const parsed = await api.parse(next, stop.signal);
        if (stop.signal.aborted) return;
        type(next, parsed);
        shown.current = useStudio.getState().model;
        setProblems([]);
      } catch (e) {
        if (stop.signal.aborted) return;
        const details =
          e instanceof ApiError && e.details.length
            ? e.details
            : [{ field: '', code: '', message: explain(e) }];
        setProblems(details);
      }
    }, 350);
    timer.current = { wait, stop };
  };

  if (text === null) return <Busy>Writing the YAML</Busy>;
  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div className="min-h-0 flex-1">
        <CodeMirror
          value={text}
          onChange={onChange}
          extensions={EXTENSIONS}
          theme={isDark ? 'dark' : 'light'}
          height="100%"
          className="h-full"
        />
      </div>
      <div
        className="max-h-44 shrink-0 overflow-y-auto border-t bg-panel px-4 py-2 text-[13px]"
        aria-live="polite"
      >
        {problems.length ? (
          <>
            <p className="font-medium text-danger">The rest of the studio shows the last valid version.</p>
            <ul>
              {problems.map((p) => (
                <li key={p.field + p.message}>
                  <code className="font-mono text-xs text-dim">{p.field}</code> {p.message}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-dim">
            This file is the model. Edits here show everywhere, and comments are kept.
          </p>
        )}
      </div>
    </div>
  );
}
