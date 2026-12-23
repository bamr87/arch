import {
  Background,
  type Connection,
  ConnectionMode,
  Controls,
  MarkerType,
  MiniMap,
  Panel,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from '@xyflow/react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { toast } from 'sonner';
import { api, type Element, type Finding, type View } from '../lib/api';
import { useLive } from '../lib/hooks';
import { explain } from '../lib/http';
import { KINDS, type Lens, lensColor, lensValue, TYPES } from '../lib/kinds';
import {
  addElement,
  canShow,
  connect,
  type ElementType,
  find,
  ownView,
  removeElements,
  removeRelations,
  zoneOf,
} from '../lib/model';
import { useModel, useStudio } from '../lib/store';
import { Empty, Problem } from '../ui/ui';
import { useStudioData } from './context';
import { AreaNode, type BoxNode, ItemNode, type LineEdge, LineEdgeView } from './nodes';
import { ViewBar } from './ViewBar';

const nodeTypes = { item: ItemNode, area: AreaNode };
const edgeTypes = { line: LineEdgeView };
/** Room for a group's title above what is inside it. */
const HEADER = 44;
export const DRAG = 'application/x-arch-type';

const RANK = { error: 0, warning: 1, info: 2 } as const;

export function Canvas() {
  return (
    <ReactFlowProvider>
      <Drawing />
    </ReactFlowProvider>
  );
}

function Drawing() {
  const model = useModel();
  const { edit, select, selection } = useStudio();
  const { views, view, findings } = useStudioData();
  const [lens, setLens] = useState<Lens>('type');
  const flow = useReactFlow<BoxNode, LineEdge>();

  const ask = useMemo(() => ({ model, view }), [model, view]);
  const { data: drawing, error } = useLive(
    ask,
    async ({ model, view }, signal) =>
      view ? { of: view.id, picture: await api.picture(model, view, signal) } : null,
    30,
  );
  const picture = drawing?.picture;
  const viewId = drawing?.of ?? '';

  const [{ nodes, edges, of }, setDrawn] = useState<Drawn>(NOTHING_DRAWN);
  /** The newest nodes and edges. React Flow can report several changes before the next render. */
  const live = useRef<Drawn>(NOTHING_DRAWN);
  const put = useCallback((next: Partial<Drawn>) => {
    live.current = { ...live.current, ...next };
    setDrawn(live.current);
  }, []);
  /** A change made on the canvas. Only this way does the canvas change what is selected. */
  const changed = (next: Partial<Drawn>) => {
    const before = picked(live.current);
    put(next);
    const after = picked(live.current);
    if (JSON.stringify(before) !== JSON.stringify(after)) select(after);
  };

  const values = useMemo(
    () => [...new Set(model.elements.map((e) => lensValue(lens, e, zoneOf(model, e.id))))].filter(Boolean),
    [model, lens],
  );

  // The server decides what shows and where. This turns its answer into nodes, and keeps the selection.
  useEffect(() => {
    if (!picture) return;
    const flags = byElement(findings);
    const chosen = useStudio.getState().selection;
    const nodes = picture.boxes.flatMap((b): BoxNode[] => {
      const element = find(model, b.element);
      if (!element) return [];
      const value = lensValue(lens, element, zoneOf(model, element.id));
      const flag = flags.get(element.id) ?? [];
      return [
        {
          id: b.key,
          type: b.group ? 'area' : 'item',
          parentId: b.parent ?? undefined,
          position: { x: b.x, y: b.y },
          width: b.w,
          height: b.h,
          selected: chosen.elements.includes(b.element),
          zIndex: b.group ? 0 : 30, // groups, then lines (10), their labels (20), then boxes
          ariaLabel: `${element.name}, ${TYPES[element.type].label}`,
          data: {
            element,
            color: lensColor(lens, value, values),
            dim: lens !== 'type' && !value,
            worst: flag.map((f) => f.severity).sort((x, y) => RANK[x] - RANK[y])[0] ?? null,
            count: flag.filter((f) => f.severity !== 'info').length,
          },
        },
      ];
    });
    const pairs = new Set(picture.lines.map((x) => `${x.source}>${x.target}`));
    const bad = new Set(findings.filter((f) => f.severity === 'error' && !f.accepted).map((f) => f.relation));
    const name = (key: string) => find(model, key.split('/').at(-1) ?? '')?.name ?? key;
    const edges = picture.lines.map((line): LineEdge => ({
      id: `${line.source}>${line.target}`,
      type: 'line',
      zIndex: 10,
      source: line.source,
      target: line.target,
      selected: line.relations.some((k) => chosen.relations.includes(k)),
      ariaLabel: `${name(line.source)} ${line.label || line.kinds.join(', ')} ${name(line.target)}`,
      markerEnd: {
        type: MarkerType.ArrowClosed,
        width: 16,
        height: 16,
        color: 'var(--fleet-color-secondary)',
      },
      data: {
        line,
        twoWay: pairs.has(`${line.target}>${line.source}`),
        flagged: line.relations.some((k) => bad.has(k)),
        direction: picture.direction,
      },
    }));
    put({ nodes, edges, of: viewId });
    useStudio.setState({ drawn: picture.direction });
  }, [picture, viewId, model, findings, lens, values, put]);

  // A selection made elsewhere (explorer, palette, findings) shows on the canvas.
  useEffect(() => {
    const { nodes, edges } = live.current;
    put({
      nodes: mark(nodes, (n) => selection.elements.includes(n.data.element.id)),
      edges: mark(edges, (e) => !!e.data?.line.relations.some((k) => selection.relations.includes(k))),
    });
  }, [selection, put]);

  const fitted = useRef('');
  useEffect(() => {
    if (!of || fitted.current === of) return;
    fitted.current = of;
    requestAnimationFrame(() => void flow.fitView({ padding: '9%', maxZoom: 1.15 }));
  }, [of, flow]);

  /** Keep where things were moved to, in the view. */
  const keep = useCallback(
    (moved: BoxNode[]) => {
      if (!view || !picture) return;
      const before = new Map(picture.boxes.map((b) => [b.key, b]));
      const changed = moved.filter((n) => {
        const b = before.get(n.id);
        return (
          b && (Math.round(b.x) !== Math.round(n.position.x) || Math.round(b.y) !== Math.round(n.position.y))
        );
      });
      if (!changed.length) return;
      edit((m) => {
        const v = ownView(m, views, view.id);
        if (!v) return;
        v.direction ??= picture.direction;
        for (const n of changed) {
          const { x, y } = n.position;
          v.positions[n.id] = n.parentId
            ? [Math.max(8, Math.round(x)), Math.max(HEADER, Math.round(y))]
            : [Math.round(x), Math.round(y)];
        }
      });
    },
    [edit, picture, view, views],
  );

  const add = useAdd(view, views);

  const drop = (event: React.DragEvent) => {
    const type = event.dataTransfer.getData(DRAG) as ElementType;
    if (!type) return;
    event.preventDefault();
    const at = flow.screenToFlowPosition({ x: event.clientX, y: event.clientY });
    const over = nodes
      .filter((n) => n.type === 'area')
      .map((n) => ({ n, r: flow.getInternalNode(n.id)?.internals.positionAbsolute ?? { x: 0, y: 0 } }))
      .filter(
        ({ n, r }) => at.x > r.x && at.y > r.y && at.x < r.x + (n.width ?? 0) && at.y < r.y + (n.height ?? 0),
      )
      .at(-1);
    add(type, over?.n.data.element ?? null, {
      box: over?.n.id ?? null,
      x: at.x - (over?.r.x ?? 0) - 104,
      y: at.y - (over?.r.y ?? 0) - 46,
    });
  };

  const onConnect = (c: Connection) => {
    const element = (key: string) => nodes.find((n) => n.id === key)?.data.element.id;
    const [from, to] = [element(c.source), element(c.target)];
    if (!from || !to || from === to) return;
    let key: string | null = null;
    edit((m) => {
      key = connect(m, from, to);
    });
    if (key) select({ relations: [key] });
  };

  const remove = async (gone: { nodes: BoxNode[]; edges: LineEdge[] }) => {
    const picked = new Set(useStudio.getState().selection.elements);
    const ids = [...new Set(gone.nodes.map((n) => n.data.element.id))].filter((id) => picked.has(id));
    const keys = ids.length ? [] : gone.edges.flatMap((e) => e.data?.line.relations ?? []);
    removeWithUndo(ids, keys);
    return false; // The model decides what is left. The picture follows it.
  };

  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
      <ViewBar lens={lens} onLens={setLens} />
      <div
        className="relative min-h-0 flex-1"
        onDrop={drop}
        onDragOver={(e) => e.dataTransfer.types.includes(DRAG) && e.preventDefault()}
        onKeyUp={(e) => e.key.startsWith('Arrow') && keep(live.current.nodes)}
      >
        <ReactFlow<BoxNode, LineEdge>
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          onNodesChange={(changes) => changed({ nodes: changes.applyTo(live.current.nodes) })}
          onEdgesChange={(changes) => changed({ edges: changes.applyTo(live.current.edges) })}
          onNodeDragStop={(_, __, moved) => keep(moved)}
          onSelectionDragStop={(_, moved) => keep(moved)}
          onConnect={onConnect}
          onBeforeDelete={remove}
          connectionMode={ConnectionMode.Loose}
          deleteKeyCode={['Backspace', 'Delete']}
          minZoom={0.1}
          maxZoom={2.5}
          snapToGrid
          snapGrid={[4, 4]}
          elevateNodesOnSelect={false}
          zIndexMode="manual"
          aria-label={`Diagram: ${view?.name ?? 'empty'}`}
        >
          <Background gap={24} size={1.5} />
          <Controls
            showInteractive={false}
            position="bottom-left"
            className="overflow-hidden rounded-sm border shadow-1 [&_button]:size-7 [&_button]:border-b [&_button]:bg-panel [&_button]:p-1.5 [&_button:hover]:bg-muted [&_svg]:fill-ink"
          />
          <MiniMap
            pannable
            zoomable
            position="bottom-right"
            className="rounded-sm border max-md:hidden"
            style={{ width: 168, height: 112 }}
            nodeColor={(n) => (n.type === 'area' ? 'transparent' : (n as BoxNode).data.color)}
            nodeStrokeColor={(n) => (n as BoxNode).data.color}
          />
          {lens !== 'type' && (
            <Panel
              position="top-right"
              className="grid gap-1 rounded-sm border bg-panel px-3 py-2 text-xs shadow-1"
            >
              {values.map((v) => (
                <span key={v} className="flex items-center gap-2">
                  <span
                    className="size-2.5 rounded-full"
                    style={{ background: lensColor(lens, v, values) }}
                  />
                  {v}
                </span>
              ))}
              <span className="flex items-center gap-2 text-dim">
                <span className="size-2.5 rounded-full border" />
                {values.length ? 'not set' : 'Nothing sets this yet'}
              </span>
            </Panel>
          )}
        </ReactFlow>
        {!!error && (
          <div className="absolute inset-x-4 top-4">
            <Problem title="The diagram shows the last valid design">{explain(error)}</Problem>
          </div>
        )}
        {picture && picture.boxes.length === 0 && (
          <div className="pointer-events-none absolute inset-0 grid place-items-center">
            <Empty title={model.elements.length ? 'This view has nothing to show' : 'An empty drawing board'}>
              {model.elements.length
                ? 'Change what the view shows in the panel on the right, or add something from the left.'
                : 'Drag a shape from the left, or click one. Then pull a line from its edge to connect it.'}
            </Empty>
          </div>
        )}
      </div>
    </div>
  );
}

interface Drawn {
  nodes: BoxNode[];
  edges: LineEdge[];
  /** The view these belong to. */
  of: string;
}
const NOTHING_DRAWN: Drawn = { nodes: [], edges: [], of: '' };

function picked({ nodes, edges }: Pick<Drawn, 'nodes' | 'edges'>) {
  const elements = [...new Set(nodes.filter((n) => n.selected).map((n) => n.data.element.id))];
  const lines = elements.length ? [] : edges.filter((e) => e.selected);
  return { elements, relations: lines.flatMap((e) => e.data?.line.relations ?? []) };
}

/** Set `selected` where it differs, and return the same list when nothing does. */
function mark<T extends { selected?: boolean }>(all: T[], on: (x: T) => boolean): T[] {
  return all.some((x) => !!x.selected !== on(x)) ? all.map((x) => ({ ...x, selected: on(x) })) : all;
}

function byElement(findings: Finding[]): Map<string, Finding[]> {
  const out = new Map<string, Finding[]>();
  for (const f of findings) {
    if (f.accepted) continue;
    for (const id of f.elements) out.set(id, [...(out.get(id) ?? []), f]);
  }
  return out;
}

export function removeWithUndo(elements: string[], relations: string[]) {
  const { model, edit, undo } = useStudio.getState();
  if (!model || (!elements.length && !relations.length)) return;
  const names = elements.map((id) => find(model, id)?.name ?? id);
  edit((m) => {
    removeElements(m, elements);
    removeRelations(m, relations);
  });
  const what = names.length
    ? names.join(', ')
    : relations.length === 1
      ? 'the relation'
      : `${relations.length} relations`;
  toast(`Removed ${what}`, { action: { label: 'Undo', onClick: undo } });
}

interface Drop {
  box: string | null;
  x: number;
  y: number;
}

/** Add an element of a type where it fits in the view, or say why it does not. */
export function useAdd(view: View | undefined, views: View[]) {
  const { edit, select } = useStudio();
  return (type: ElementType, target: Element | null, at?: Drop) => {
    if (!view) return;
    const { kind, label } = TYPES[type];
    if (!canShow(view, kind)) {
      toast(`${view.name} does not show a ${KINDS[kind].toLowerCase()}`, {
        description: 'Switch to another view, or make one that does.',
      });
      return;
    }
    if (view.kind === 'deployment' && kind === 'container' && target?.kind !== 'node') {
      toast('Drop it on a node', { description: 'In a deployment view, a container shows where it runs.' });
      return;
    }
    if (kind === 'component' && !useStudio.getState().model?.elements.some((e) => e.kind === 'container')) {
      toast('Add a container first', { description: 'A component is a part of a container.' });
      return;
    }
    let id = '';
    edit((m) => {
      const v = ownView(m, views, view.id);
      if (!v) return;
      v.direction ??= useStudio.getState().drawn; // One more box must not turn the picture around.
      id = addElement(m, v, type, kind, `New ${label.toLowerCase()}`, target?.id ?? null);
      const parent = find(m, id)?.parent ?? null;
      const inside = at?.box === parent || (at?.box && view.kind === 'deployment');
      if (at && inside)
        v.positions[id] = at.box
          ? [Math.max(8, Math.round(at.x)), Math.max(HEADER, Math.round(at.y))]
          : [Math.round(at.x), Math.round(at.y)];
    });
    if (id) select({ elements: [id] });
  };
}
