import {
  BaseEdge,
  type Edge,
  EdgeLabelRenderer,
  type EdgeProps,
  getBezierPath,
  Handle,
  type Node,
  type NodeProps,
  Position,
  useInternalNode,
} from '@xyflow/react';
import { ExternalLink } from 'lucide-react';
import type { Element, Finding, Line, Picture } from '../lib/api';
import { ends, type Rect } from '../lib/geometry';
import { RELATIONS, TYPES } from '../lib/kinds';

export type BoxNode = Node<
  { element: Element; color: string; dim: boolean; worst: Finding['severity'] | null; count: number },
  'item' | 'area'
>;
export type LineEdge = Edge<
  { line: Line; twoWay: boolean; flagged: boolean; direction: Picture['direction'] },
  'line'
>;

const SIDES = [Position.Top, Position.Right, Position.Bottom, Position.Left];
const Handles = () => SIDES.map((p) => <Handle key={p} id={p} type="source" position={p} />);

function Flag({ worst, count }: { worst: Finding['severity'] | null; count: number }) {
  if (!worst || worst === 'info') return null;
  const tone = worst === 'error' ? 'bg-danger' : 'bg-warning';
  return (
    <span
      className={`absolute -top-2 -right-2 grid h-5 min-w-5 place-items-center rounded-full px-1 text-[11px] font-semibold text-panel ${tone}`}
      title={`${count} ${count === 1 ? 'finding' : 'findings'}`}
    >
      {count}
    </span>
  );
}

const outline = (selected: boolean | undefined) =>
  selected
    ? { borderColor: 'var(--fleet-color-accent)', boxShadow: '0 0 0 1px var(--fleet-color-accent)' }
    : {};

export function ItemNode({ data, selected }: NodeProps<BoxNode>) {
  const { element: e, color, dim, worst, count } = data;
  const look = TYPES[e.type];
  const line = e.external || e.status === 'planned' ? 'border-dashed' : '';
  return (
    <div
      className={`relative flex h-full w-full flex-col justify-center gap-0.5 rounded-md border-[1.5px] bg-panel px-3 py-2 shadow-1 transition-opacity ${line} ${dim ? 'opacity-30' : ''}`}
      style={{ borderColor: color, ...outline(selected) }}
    >
      <div className="flex items-center gap-2" style={{ color }}>
        <look.icon className="size-4 shrink-0" />
        <span
          className={`min-w-0 flex-1 truncate text-sm font-semibold text-ink ${e.status === 'deprecated' ? 'line-through' : ''}`}
        >
          {e.name}
        </span>
        {e.external && <ExternalLink className="size-3 shrink-0" aria-label="External" />}
      </div>
      <p className="truncate font-mono text-[11px]" style={{ color }}>
        {e.technology || look.label}
      </p>
      {e.description && <p className="line-clamp-2 text-[11px] leading-snug text-dim">{e.description}</p>}
      <Flag worst={worst} count={count} />
      <Handles />
    </div>
  );
}

export function AreaNode({ data, selected }: NodeProps<BoxNode>) {
  const { element: e, color, dim, worst, count } = data;
  const look = TYPES[e.type];
  return (
    <div
      className={`relative h-full w-full rounded-md border-[1.5px] transition-opacity ${dim ? 'opacity-50' : ''}`}
      style={{
        borderColor: color,
        background: 'color-mix(in srgb, var(--fleet-color-bg-muted) 45%, transparent)',
        ...outline(selected),
      }}
    >
      <div className="flex h-10 items-center gap-2 px-3" style={{ color }}>
        <look.icon className="size-4 shrink-0" />
        <span className="truncate text-sm font-semibold text-ink">{e.name}</span>
        <span className="truncate font-mono text-[11px]">{e.technology || look.label}</span>
      </div>
      <Flag worst={worst} count={count} />
      <Handles />
    </div>
  );
}

function useRect(id: string): Rect | null {
  const node = useInternalNode(id);
  if (!node) return null;
  const { x, y } = node.internals.positionAbsolute;
  return { x, y, w: node.measured.width ?? node.width ?? 0, h: node.measured.height ?? node.height ?? 0 };
}

export function LineEdgeView({ id, source, target, data, selected, markerEnd }: EdgeProps<LineEdge>) {
  const a = useRect(source);
  const b = useRect(target);
  if (!a || !b || !data) return null;
  const { line, twoWay, flagged, direction } = data;
  const at = ends(a, b, twoWay ? 9 : 0, direction);
  const [path, x, y] = getBezierPath({
    sourceX: at.sx,
    sourceY: at.sy,
    sourcePosition: at.from,
    targetX: at.tx,
    targetY: at.ty,
    targetPosition: at.to,
  });
  const async = line.kinds.every((k) => k === 'publishes' || k === 'subscribes');
  const stroke = selected
    ? 'var(--fleet-color-accent)'
    : flagged
      ? 'var(--fleet-color-danger)'
      : 'var(--fleet-color-secondary)';
  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        markerEnd={markerEnd}
        interactionWidth={18}
        style={{ stroke, strokeWidth: selected ? 2.25 : 1.4, strokeDasharray: async ? '6 4' : undefined }}
      />
      <EdgeLabelRenderer>
        <span
          className={`pointer-events-none absolute truncate rounded-sm bg-bg px-1 text-[11px] ${selected ? 'text-accent' : 'text-dim'}`}
          style={{
            zIndex: 20,
            maxWidth: Math.min(
              176,
              Math.max(
                64,
                Math.abs(at.tx - at.sx) - 12,
                at.from === Position.Right || at.from === Position.Left ? 0 : 176,
              ),
            ),
            transform: `translate(-50%, -50%) translate(${x}px, ${y}px)`,
          }}
        >
          {line.label ||
            [...new Set(line.kinds)].map((k) => RELATIONS[k as keyof typeof RELATIONS]).join(', ')}
        </span>
      </EdgeLabelRenderer>
    </>
  );
}
