/** The model being edited, with undo. Nothing here talks to the server. */

import { create } from 'zustand';
import type { Model, Stored } from './api';

export type Selection = { elements: string[]; relations: string[] };
export const NOTHING: Selection = { elements: [], relations: [] };
const DEPTH = 100;

interface Studio {
  id: string;
  model: Model | null;
  saved: Model | null;
  revision: string;
  /** YAML typed by hand that means exactly `model`. Saving it keeps new comments. */
  text: string | null;
  past: Model[];
  future: Model[];
  merging: string | null;
  selection: Selection;
  viewId: string;
  /** Which way the picture on the canvas runs. A view that does not say gets what fits. */
  drawn: 'LR' | 'TB' | null;

  open: (stored: Stored) => void;
  close: () => void;
  /** Change a copy of the model. Edits with the same `merge` key undo together. */
  edit: (change: (draft: Model) => void, merge?: string) => void;
  type: (text: string, model: Model) => void;
  undo: () => void;
  redo: () => void;
  markSaved: (model: Model, revision: string) => void;
  /** Somebody else saved, and nothing here is unsaved: show theirs. Undo brings back what was open. */
  follow: (stored: Stored) => void;
  select: (selection: Partial<Selection>) => void;
  show: (viewId: string) => void;
}

const EMPTY = {
  id: '',
  model: null,
  saved: null,
  revision: '',
  text: null,
  past: [],
  future: [],
  merging: null,
  selection: NOTHING,
  viewId: '',
  drawn: null,
};

export const useStudio = create<Studio>((set, get) => ({
  ...EMPTY,

  open: ({ id, model, revision }) =>
    set({ ...EMPTY, id, model, saved: model, revision, viewId: model.views[0]?.id ?? '' }),
  close: () => set(EMPTY),

  edit: (change, merge) => {
    const { model, past, merging } = get();
    if (!model) return;
    const draft = structuredClone(model);
    change(draft);
    const same = merge !== undefined && merge === merging;
    set({
      model: draft,
      text: null,
      past: same ? past : [...past.slice(1 - DEPTH), model],
      future: [],
      merging: merge ?? null,
      selection: prune(draft, get().selection),
    });
  },

  type: (text, model) => {
    get().edit((draft) => Object.assign(draft, model), 'yaml');
    set({ text });
  },

  undo: () => {
    const { past, model, future, selection } = get();
    const last = past.at(-1);
    if (!last || !model) return;
    set({
      model: last,
      text: null,
      past: past.slice(0, -1),
      future: [model, ...future],
      merging: null,
      selection: prune(last, selection),
    });
  },

  redo: () => {
    const { past, model, future, selection } = get();
    const next = future[0];
    if (!next || !model) return;
    set({
      model: next,
      text: null,
      past: [...past, model],
      future: future.slice(1),
      merging: null,
      selection: prune(next, selection),
    });
  },

  markSaved: (model, revision) => set({ saved: model, revision, merging: null }),

  follow: ({ model, revision }) => {
    const { model: before, past, selection } = get();
    if (!before) return;
    set({
      model,
      saved: model,
      revision,
      text: null,
      past: [...past.slice(1 - DEPTH), before],
      future: [],
      merging: null,
      selection: prune(model, selection),
    });
  },

  select: (selection) => {
    const next = { ...NOTHING, ...selection };
    const now = get().selection;
    const same = (a: string[], b: string[]) => a.length === b.length && a.every((x, i) => x === b[i]);
    if (!same(now.elements, next.elements) || !same(now.relations, next.relations)) set({ selection: next });
  },
  show: (viewId) => set({ viewId }),
}));

export const useDirty = () => useStudio((s) => s.model !== s.saved);

/** The open model. Only for components inside the studio, which renders nothing without one. */
export function useModel(): Model {
  const model = useStudio((s) => s.model);
  if (!model) throw new Error('No model is open');
  return model;
}

function prune(m: Model, s: Selection): Selection {
  const elements = s.elements.filter((id) => m.elements.some((e) => e.id === id));
  const relations = s.relations.filter((k) => m.relations.some((r) => `${r.from}:${r.kind}:${r.to}` === k));
  const same = elements.length === s.elements.length && relations.length === s.relations.length;
  return same ? s : { elements, relations };
}
