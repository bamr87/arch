/** Edits to a model. Each one changes the draft it is given and keeps every reference valid. */

import type { Difference, Element, Entity, Model, Relation, View } from './api';

export type ElementType = Element['type'];
export type Kind = Element['kind'];

export const STORES: ReadonlySet<string> = new Set(['database', 'cache', 'queue', 'storage', 'search']);

export const relationKey = (r: Pick<Relation, 'from' | 'kind' | 'to'>) => `${r.from}:${r.kind}:${r.to}`;

export const slug = (text: string) =>
  text
    .normalize('NFKD')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 70) || 'item';

export function freeId(taken: Iterable<{ id: string }>, name: string): string {
  const used = new Set([...taken].map((x) => x.id));
  const base = slug(name);
  let id = base;
  for (let n = 2; used.has(id); n++) id = `${base}-${n}`;
  return id;
}

export function blankElement(
  fields: Partial<Element> & Pick<Element, 'id' | 'kind' | 'type' | 'name'>,
): Element {
  return {
    description: '',
    technology: '',
    parent: null,
    runs_on: [],
    external: false,
    owner: '',
    status: 'live',
    tags: [],
    zone: null,
    data: null,
    image: '',
    port: null,
    replicas: null,
    env: {},
    url: '',
    source: '',
    properties: {},
    ...fields,
  };
}

export function blankModel(name: string): Model {
  return {
    schema: 'arch-model/v1',
    name,
    description: '',
    owner: '',
    elements: [],
    relations: [],
    entities: [],
    operations: [],
    flows: [],
    views: [],
    decisions: [],
    qualities: [],
    constraints: [],
    accepted: {},
  };
}

export function blankRelation(from: string, to: string, kind: Relation['kind']): Relation {
  return { from, to, kind, label: '', technology: '', encrypted: null, authenticated: null, source: '' };
}

export const find = (m: Model, id: string) => m.elements.find((e) => e.id === id);

export function descendants(m: Model, id: string): Set<string> {
  const out = new Set<string>();
  const stack = [id];
  while (stack.length) {
    const at = stack.pop();
    for (const e of m.elements) {
      if (e.parent === at && !out.has(e.id)) {
        out.add(e.id);
        stack.push(e.id);
      }
    }
  }
  return out;
}

/** What a new line most likely means. The person can still change it. */
export function guessKind(from: Element, to: Element): Relation['kind'] {
  if (to.type === 'queue') return 'publishes';
  if (from.type === 'queue') return 'subscribes';
  if (STORES.has(to.type)) return 'uses';
  if (from.kind === 'component' && to.kind === 'component') return 'depends';
  return from.kind === 'person' ? 'uses' : 'calls';
}

export function connect(m: Model, from: string, to: string): string | null {
  const a = find(m, from);
  const b = find(m, to);
  if (!a || !b || a === b) return null;
  const added = blankRelation(from, to, guessKind(a, b));
  const key = relationKey(added);
  if (!m.relations.some((r) => relationKey(r) === key)) m.relations.push(added);
  return key;
}

/** Remove elements with everything inside them and everything that pointed at them. */
export function removeElements(m: Model, ids: string[]): void {
  const gone = new Set(ids);
  for (const id of ids) for (const d of descendants(m, id)) gone.add(d);
  const stays = (id: string) => !gone.has(id);
  m.elements = m.elements.filter((e) => stays(e.id));
  for (const e of m.elements) e.runs_on = e.runs_on.filter(stays);
  m.relations = m.relations.filter((r) => stays(r.from) && stays(r.to));
  for (const e of m.entities) if (e.store && gone.has(e.store)) e.store = null;
  m.operations = m.operations.filter((o) => stays(o.element));
  for (const f of m.flows) f.steps = f.steps.filter((s) => stays(s.from) && stays(s.to));
  m.views = m.views.filter((v) => !v.scope || stays(v.scope));
  for (const v of m.views) v.include = v.include.filter(stays);
  for (const x of [...m.decisions, ...m.qualities]) x.elements = x.elements.filter(stays);
  m.constraints = m.constraints.filter((c) =>
    [c.source.id, c.source.under, c.target.id, c.target.under].every((id) => !id || stays(id)),
  );
}

export function removeRelations(m: Model, keys: string[]): void {
  m.relations = m.relations.filter((r) => !keys.includes(relationKey(r)));
}

/** Give an element another id everywhere it is named. */
export function renameElement(m: Model, from: string, to: string): void {
  const swap = (id: string) => (id === from ? to : id);
  const maybe = (id: string | null) => (id === from ? to : id);
  for (const e of m.elements) {
    e.id = swap(e.id);
    e.parent = maybe(e.parent);
    e.runs_on = e.runs_on.map(swap);
  }
  for (const r of m.relations) [r.from, r.to] = [swap(r.from), swap(r.to)];
  for (const e of m.entities) e.store = maybe(e.store);
  for (const o of m.operations) o.element = swap(o.element);
  for (const f of m.flows) for (const s of f.steps) [s.from, s.to] = [swap(s.from), swap(s.to)];
  for (const v of m.views) {
    v.scope = maybe(v.scope);
    v.include = v.include.map(swap);
    v.positions = Object.fromEntries(
      Object.entries(v.positions).map(([key, at]) => [key.split('/').map(swap).join('/'), at]),
    );
  }
  for (const x of [...m.decisions, ...m.qualities]) x.elements = x.elements.map(swap);
  for (const c of m.constraints)
    for (const s of [c.source, c.target]) [s.id, s.under] = [maybe(s.id), maybe(s.under)];
}

export function removeEntity(m: Model, id: string): void {
  m.entities = m.entities.filter((e) => e.id !== id);
  for (const e of m.entities) for (const f of e.fields) if (f.ref?.split('.')[0] === id) f.ref = null;
  for (const o of m.operations) {
    if (o.request === id) o.request = null;
    if (o.response === id) o.response = null;
  }
}

/** Rename or drop a field, and carry foreign keys along. */
export function setFieldName(m: Model, entity: Entity, from: string, to: string | null): void {
  for (const e of m.entities)
    for (const f of e.fields) if (f.ref === `${entity.id}.${from}`) f.ref = to && `${entity.id}.${to}`;
  entity.fields = entity.fields.flatMap((f) => (f.name !== from ? [f] : to ? [{ ...f, name: to }] : []));
}

export function blankView(fields: Partial<View> & Pick<View, 'id' | 'name' | 'kind'>): View {
  return { scope: null, include: [], exclude_tags: [], direction: null, positions: {}, ...fields };
}

/** Bring one difference between the design and the code into the design. */
export function adopt(m: Model, found: Model, d: Difference): void {
  if (d.change === 'missing') {
    if (d.what === 'element') removeElements(m, [d.id]);
    if (d.what === 'relation') removeRelations(m, [d.id]);
    if (d.what === 'entity') removeEntity(m, d.id);
    if (d.what === 'operation') m.operations = m.operations.filter((o) => operationKey(o) !== d.id);
    return;
  }
  const has = (id: string | null) => !!id && m.elements.some((e) => e.id === id);
  if (d.what === 'element') {
    const e = found.elements.find((x) => x.id === d.id);
    if (!e) return;
    const old = m.elements.find((x) => x.id === d.id);
    if (old) Object.assign(old, { technology: e.technology, type: e.type, image: e.image, port: e.port });
    else
      m.elements.push({
        ...e,
        parent: has(e.parent) ? e.parent : e.kind === 'node' ? null : homeFor(m, e.kind),
        runs_on: e.runs_on.filter(has),
      });
  }
  if (d.what === 'relation') {
    const r = found.relations.find((x) => relationKey(x) === d.id);
    if (r && has(r.from) && has(r.to)) m.relations.push(r);
  }
  if (d.what === 'entity') {
    const e = found.entities.find((x) => x.id === d.id);
    if (!e) return;
    const known = (ref: string | null) => {
      const [id, field] = (ref ?? '').split('.');
      const target = id === e.id ? e : m.entities.find((x) => x.id === id);
      return target?.fields.some((f) => f.name === field);
    };
    m.entities = m.entities.filter((x) => x.id !== d.id);
    m.entities.push({
      ...e,
      store: has(e.store) ? e.store : null,
      fields: e.fields.map((f) => ({ ...f, ref: known(f.ref) ? f.ref : null })),
    });
  }
  if (d.what === 'operation') {
    const o = found.operations.find((x) => operationKey(x) === d.id);
    const entity = (id: string | null) => (m.entities.some((x) => x.id === id) ? id : null);
    if (o && has(o.element))
      m.operations.push({ ...o, request: entity(o.request), response: entity(o.response) });
  }
}

export const operationKey = (o: { element: string; method: string; path: string }) =>
  `${o.element}:${o.method}:${o.path}`;

/** Where a new element of this kind goes when nothing better is known. */
export function homeFor(m: Model, kind: Kind): string | null {
  if (kind === 'person' || kind === 'system' || kind === 'node') return null;
  const level = kind === 'component' ? 'container' : 'system';
  return m.elements.find((e) => e.kind === level && !e.external)?.id ?? null;
}

/** The trust zone an element is in: its own, an ancestor's, or that of the place it runs. */
export function zoneOf(m: Model, id: string, seen = new Set<string>()): string | null {
  const e = find(m, id);
  if (!e || seen.has(id)) return null;
  seen.add(id);
  if (e.zone) return e.zone;
  const above = e.parent ? zoneOf(m, e.parent, seen) : null;
  if (above) return above;
  for (const n of e.runs_on) {
    const zone = zoneOf(m, n, seen);
    if (zone) return zone;
  }
  return null;
}

/** Whether a view of this kind draws elements of this kind at all. */
export function canShow(view: View, kind: Kind): boolean {
  if (view.kind === 'deployment') return kind === 'node' || kind === 'container';
  if (kind === 'node') return false;
  if (view.kind === 'landscape' || view.kind === 'context') return kind === 'person' || kind === 'system';
  if (view.kind === 'container') return kind !== 'component';
  return true;
}

/** Add an element so that it shows in `view`, inside `target` when it can go there. */
export function addElement(
  m: Model,
  view: View,
  type: ElementType,
  kind: Kind,
  name: string,
  target: string | null,
): string {
  const id = freeId(m.elements, name);
  const at = target ? find(m, target) : undefined;
  const e = blankElement({ id, kind, type, name });
  if (kind === 'node') e.parent = at?.kind === 'node' ? at.id : null;
  else {
    const holder = kind === 'component' ? 'container' : 'system';
    const above = [at, at?.parent ? find(m, at.parent) : undefined].find((x) => x?.kind === holder);
    if (kind === 'component' || kind === 'container') e.parent = above?.id ?? homeFor(m, kind);
    if (at?.kind === 'node' && kind === 'container') e.runs_on = [at.id];
  }
  m.elements.push(e);
  if (view.kind === 'custom' && view.include.length) view.include.push(id);
  return id;
}

/** The view with this id. A suggested view is written into the model the first time it changes. */
export function ownView(m: Model, shown: View[], id: string): View | undefined {
  if (m.views.length === 0) m.views = structuredClone(shown);
  return m.views.find((v) => v.id === id);
}
