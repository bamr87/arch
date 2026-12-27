import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
  addElement,
  blankElement,
  blankModel,
  blankRelation,
  blankView,
  canShow,
  connect,
  freeId,
  ownView,
  relationKey,
  removeElements,
  removeEntity,
  removeRelations,
  renameElement,
  setFieldName,
  slug,
  zoneOf,
} from './model';
import type { Model, Relation } from './api';

function shop() {
  const m = blankModel('Shop');
  m.elements = [
    blankElement({ id: 'user', kind: 'person', type: 'user', name: 'User' }),
    blankElement({ id: 'shop', kind: 'system', type: 'system', name: 'Shop', zone: 'private' }),
    blankElement({
      id: 'api',
      kind: 'container',
      type: 'service',
      name: 'API',
      parent: 'shop',
      runs_on: ['net'],
    }),
    blankElement({ id: 'db', kind: 'container', type: 'database', name: 'DB', parent: 'shop' }),
    blankElement({ id: 'net', kind: 'node', type: 'network', name: 'Net' }),
  ];
  m.relations = [blankRelation('user', 'api', 'uses'), blankRelation('api', 'db', 'uses')];
  const field = {
    type: 'uuid',
    pk: true,
    nullable: false,
    unique: false,
    ref: null,
    description: '',
  } as const;
  m.entities = [
    {
      id: 'order',
      name: 'Order',
      store: 'db',
      description: '',
      source: '',
      fields: [{ name: 'id', ...field }],
    },
    {
      id: 'line',
      name: 'Line',
      store: 'db',
      description: '',
      source: '',
      fields: [{ ...field, name: 'order_id', ref: 'order.id' }],
    },
  ];
  m.operations = [
    {
      element: 'api',
      method: 'GET',
      path: '/orders',
      summary: '',
      request: null,
      response: 'order',
      many: true,
      source: '',
    },
  ];
  m.flows = [
    { id: 'f', name: 'F', description: '', steps: [{ from: 'user', to: 'api', message: 'x', kind: 'call' }] },
  ];
  m.views = [
    blankView({
      id: 'v',
      name: 'V',
      kind: 'custom',
      include: ['api', 'db'],
      positions: { 'net/api': [1, 2] },
    }),
  ];
  return m;
}

describe('ids', () => {
  it('makes a readable id that is free', () => {
    expect(slug('  Café & Bar! ')).toBe('cafe-bar');
    expect(slug('!!!')).toBe('item');
    expect(freeId([{ id: 'api' }, { id: 'api-2' }], 'API')).toBe('api-3');
  });
});

describe('removing', () => {
  it('leaves nothing that points at what is gone', () => {
    const m = shop();
    removeElements(m, ['shop']);
    expect(m.elements.map((e) => e.id)).toEqual(['user', 'net']);
    expect(m.relations).toEqual([]);
    expect(m.operations).toEqual([]);
    expect(m.flows[0].steps).toEqual([]);
    expect(m.views[0].include).toEqual([]);
    expect(m.entities.every((e) => e.store === null)).toBe(true);
  });

  it('drops an entity together with the keys and operations that name it', () => {
    const m = shop();
    removeEntity(m, 'order');
    expect(m.entities[0].fields[0].ref).toBeNull();
    expect(m.operations[0].response).toBeNull();
  });
});

describe('renaming', () => {
  it('follows an element id everywhere', () => {
    const m = shop();
    renameElement(m, 'api', 'orders-api');
    expect(JSON.stringify(m)).not.toContain('"api"');
    expect(m.relations.map(relationKey)).toEqual(['user:uses:orders-api', 'orders-api:uses:db']);
    expect(m.views[0].positions).toEqual({ 'net/orders-api': [1, 2] });
  });

  it('follows a field into foreign keys, and clears them when it goes', () => {
    const m = shop();
    setFieldName(m, m.entities[0], 'id', 'uid');
    expect(m.entities[1].fields[0].ref).toBe('order.uid');
    setFieldName(m, m.entities[0], 'uid', null);
    expect(m.entities[1].fields[0].ref).toBeNull();
    expect(m.entities[0].fields).toEqual([]);
  });
});

describe('adding', () => {
  it('puts a container in the system it was dropped on, or next to its neighbour', () => {
    const m = shop();
    const v = blankView({ id: 'c', name: 'C', kind: 'container' });
    addElement(m, v, 'cache', 'container', 'On system', 'shop');
    addElement(m, v, 'cache', 'container', 'On neighbour', 'db');
    expect(m.elements.slice(-2).map((e) => [e.id, e.parent])).toEqual([
      ['on-system', 'shop'],
      ['on-neighbour', 'shop'],
    ]);
  });

  it('deploys a container dropped on a node', () => {
    const m = shop();
    addElement(
      m,
      blankView({ id: 'd', name: 'D', kind: 'deployment' }),
      'worker',
      'container',
      'Worker',
      'net',
    );
    expect(m.elements.at(-1)).toMatchObject({ id: 'worker', runs_on: ['net'], parent: 'shop' });
  });

  it('knows which view shows what', () => {
    expect(canShow(blankView({ id: 'l', name: 'L', kind: 'landscape' }), 'container')).toBe(false);
    expect(canShow(blankView({ id: 'd', name: 'D', kind: 'deployment' }), 'node')).toBe(true);
    expect(canShow(blankView({ id: 'c', name: 'C', kind: 'component' }), 'node')).toBe(false);
  });

  it('connects once, with the likeliest kind', () => {
    const m = shop();
    m.elements.push(blankElement({ id: 'q', kind: 'container', type: 'queue', name: 'Q' }));
    expect(connect(m, 'api', 'q')).toBe('api:publishes:q');
    connect(m, 'api', 'q');
    expect(m.relations.filter((r) => r.to === 'q')).toHaveLength(1);
    expect(connect(m, 'api', 'api')).toBeNull();
  });

  it('writes suggested views into the model before one changes', () => {
    const m = shop();
    m.views = [];
    const shown = [
      blankView({ id: 'a', name: 'A', kind: 'container' }),
      blankView({ id: 'b', name: 'B', kind: 'landscape' }),
    ];
    ownView(m, shown, 'b')!.name = 'Mine';
    expect(m.views.map((v) => v.name)).toEqual(['A', 'Mine']);
    expect(shown[1].name).toBe('B');
  });
});

describe('zones', () => {
  it('are inherited, and survive a loop in the tree', () => {
    const m = shop();
    expect(zoneOf(m, 'api')).toBe('private');
    expect(zoneOf(m, 'user')).toBeNull();
    m.elements[1].zone = null;
    m.elements[1].parent = 'api';
    expect(zoneOf(m, 'api')).toBeNull();
  });
});

/** The cases that `backend/tests/test_edit.py` reads too, so both editors change a model alike. */
describe('edits shared with the core', () => {
  const shared = JSON.parse(readFileSync('../backend/tests/edit_cases.json', 'utf8')) as {
    model: Model;
    cases: { name: string; edit: Record<string, never>; want: unknown }[];
  };
  const make = (m: Model, e: { op: string; section: string; id: string; to: string }, fields: Relation) => {
    const [entity, field] = (e.id ?? '').split('.');
    if (e.op === 'put') connect(m, fields.from, fields.to);
    else if (e.section === 'fields')
      setFieldName(
        m,
        m.entities.find((x) => x.id === entity)!,
        field,
        e.op === 'rename' ? e.to : null,
      );
    else if (e.op === 'rename') renameElement(m, e.id, e.to);
    else if (e.section === 'elements') removeElements(m, [e.id]);
    else if (e.section === 'entities') removeEntity(m, e.id);
    else removeRelations(m, [e.id]);
  };
  const facts = (m: Model) => ({
    elements: m.elements.map((e) => [e.id, e.parent, e.runs_on]),
    relations: m.relations.map(relationKey),
    entities: m.entities.map((e) => [e.id, e.store, e.fields.map((f) => [f.name, f.ref])]),
    operations: m.operations.map((o) => [o.element, o.path, o.request, o.response]),
    flows: m.flows.flatMap((f) => f.steps.map((s) => [s.from, s.to])),
    views: m.views.map((v) => [v.id, v.scope, v.include, Object.keys(v.positions).sort()]),
    about: [...m.decisions, ...m.qualities].map((x) => x.elements),
    constraints: m.constraints.map((c) => [c.source.under, c.target.id]),
    accepted: Object.keys(m.accepted).sort(),
  });
  it.each(shared.cases)('$name', ({ edit, want }) => {
    const m = structuredClone(shared.model);
    make(m, edit as never, (edit as { fields?: Relation }).fields as Relation);
    expect(facts(m)).toEqual(want);
  });
});
