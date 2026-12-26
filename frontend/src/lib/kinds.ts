/** How each element type looks and what it is called. */

import {
  AppWindow,
  Archive,
  Box,
  Boxes,
  BrainCircuit,
  Clock,
  Cloud,
  Container,
  Cpu,
  Database,
  Globe,
  HardDrive,
  Layers,
  Library,
  ListOrdered,
  type LucideIcon,
  Monitor,
  Network,
  Puzzle,
  Search,
  Server,
  ShieldHalf,
  Smartphone,
  SquareTerminal,
  User,
  Workflow,
  Zap,
} from 'lucide-react';
import type { Element, Relation } from './api';
import type { ElementType, Kind } from './model';

export type Tone = 'people' | 'compute' | 'edge' | 'store' | 'message' | 'place';

interface Look {
  label: string;
  icon: LucideIcon;
  tone: Tone;
  kind: Kind;
}

export const TYPES: Record<ElementType, Look> = {
  user: { label: 'Person', icon: User, tone: 'people', kind: 'person' },
  system: { label: 'System', icon: Box, tone: 'compute', kind: 'system' },
  service: { label: 'Service', icon: Server, tone: 'compute', kind: 'container' },
  webapp: { label: 'Web app', icon: AppWindow, tone: 'edge', kind: 'container' },
  mobile: { label: 'Mobile app', icon: Smartphone, tone: 'edge', kind: 'container' },
  desktop: { label: 'Desktop app', icon: Monitor, tone: 'edge', kind: 'container' },
  cli: { label: 'Command line', icon: SquareTerminal, tone: 'edge', kind: 'container' },
  gateway: { label: 'Gateway', icon: ShieldHalf, tone: 'edge', kind: 'container' },
  worker: { label: 'Worker', icon: Cpu, tone: 'compute', kind: 'container' },
  job: { label: 'Job', icon: Clock, tone: 'compute', kind: 'container' },
  function: { label: 'Function', icon: Zap, tone: 'compute', kind: 'container' },
  pipeline: { label: 'Pipeline', icon: Workflow, tone: 'compute', kind: 'container' },
  model: { label: 'AI model', icon: BrainCircuit, tone: 'compute', kind: 'container' },
  library: { label: 'Library', icon: Library, tone: 'compute', kind: 'container' },
  database: { label: 'Database', icon: Database, tone: 'store', kind: 'container' },
  cache: { label: 'Cache', icon: HardDrive, tone: 'store', kind: 'container' },
  storage: { label: 'File storage', icon: Archive, tone: 'store', kind: 'container' },
  search: { label: 'Search index', icon: Search, tone: 'store', kind: 'container' },
  queue: { label: 'Queue', icon: ListOrdered, tone: 'message', kind: 'container' },
  module: { label: 'Component', icon: Puzzle, tone: 'compute', kind: 'component' },
  region: { label: 'Region', icon: Globe, tone: 'place', kind: 'node' },
  network: { label: 'Network', icon: Network, tone: 'place', kind: 'node' },
  cluster: { label: 'Cluster', icon: Boxes, tone: 'place', kind: 'node' },
  host: { label: 'Host', icon: Container, tone: 'place', kind: 'node' },
  namespace: { label: 'Namespace', icon: Layers, tone: 'place', kind: 'node' },
};
export const CLOUD = Cloud;

export const PALETTE: { title: string; types: ElementType[] }[] = [
  { title: 'Context', types: ['user', 'system'] },
  { title: 'Front', types: ['webapp', 'mobile', 'desktop', 'cli', 'gateway'] },
  { title: 'Compute', types: ['service', 'worker', 'job', 'function', 'pipeline', 'model', 'library'] },
  { title: 'Data', types: ['database', 'cache', 'storage', 'search', 'queue'] },
  { title: 'Inside', types: ['module'] },
  { title: 'Places', types: ['region', 'network', 'cluster', 'host', 'namespace'] },
];

export const KINDS: Record<Kind, string> = {
  person: 'Person',
  system: 'System',
  container: 'Container',
  component: 'Component',
  node: 'Deployment node',
};

export const RELATIONS: Record<Relation['kind'], string> = {
  calls: 'calls',
  uses: 'uses',
  reads: 'reads from',
  writes: 'writes to',
  publishes: 'publishes to',
  subscribes: 'subscribes to',
  depends: 'depends on',
};

/** A lens recolours the canvas by one property, to show how it is spread over the design. */
export const LENSES = {
  type: 'Role',
  zone: 'Trust zone',
  data: 'Data class',
  owner: 'Owner',
  status: 'Status',
} as const;
export type Lens = keyof typeof LENSES;

export function lensValue(lens: Lens, e: Element, zone: string | null): string {
  if (lens === 'zone') return zone ?? '';
  if (lens === 'data') return e.data ?? '';
  if (lens === 'owner') return e.owner;
  return lens === 'status' ? e.status : e.type;
}

const FIXED: Record<string, string> = {
  public: 'var(--arch-tone-2)',
  dmz: 'var(--arch-tone-6)',
  internal: 'var(--arch-tone-1)',
  private: 'var(--arch-tone-1)',
  confidential: 'var(--arch-tone-4)',
  restricted: 'var(--arch-tone-5)',
  regulated: 'var(--arch-tone-5)',
  live: 'var(--arch-tone-3)',
  planned: 'var(--arch-tone-1)',
  deprecated: 'var(--arch-tone-2)',
};

/** The colour of a value. Owners take the next free colour in the order given. */
export function lensColor(lens: Lens, value: string, all: string[]): string {
  if (!value) return 'var(--fleet-color-ink-muted)';
  if (lens === 'type') return `var(--arch-tone-${TYPES[value as ElementType].tone})`;
  return FIXED[value] ?? `var(--arch-tone-${(all.indexOf(value) % 6) + 1})`;
}
