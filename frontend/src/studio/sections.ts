import {
  Braces,
  CheckCheck,
  CodeXml,
  Database,
  GitCompareArrows,
  type LucideIcon,
  MessagesSquare,
  Network,
  Scale,
  Shapes,
  Webhook,
} from 'lucide-react';
import { type ComponentType, lazy } from 'react';
import type { Model } from '../lib/api';
import { Apis } from './Apis';
import { Checks } from './Checks';
import { Data } from './Data';
import { Decisions } from './Decisions';
import { Design } from './Design';
import { DriftPage } from './Drift';
import { Flows } from './Flows';
import { Generate } from './Generate';
import { Systems } from './Systems';

// The YAML editor is large and most visits never open it.
const Source = lazy(() => import('./Source').then((m) => ({ default: m.Source })));

interface Section {
  path: string;
  title: string;
  icon: LucideIcon;
  page: ComponentType;
  /** Left out of the menu of a model that has no use for it. */
  fits?: (m: Model) => boolean;
}

export const SECTIONS: Section[] = [
  { path: '', title: 'Design', icon: Shapes, page: Design },
  {
    path: 'systems',
    title: 'Systems',
    icon: Network,
    page: Systems,
    fits: (m) => m.elements.filter((e) => e.kind === 'system' && !e.external).length > 1,
  },
  { path: 'data', title: 'Data', icon: Database, page: Data },
  { path: 'apis', title: 'APIs', icon: Webhook, page: Apis },
  { path: 'flows', title: 'Flows', icon: MessagesSquare, page: Flows },
  { path: 'decisions', title: 'Decisions', icon: Scale, page: Decisions },
  { path: 'checks', title: 'Checks', icon: CheckCheck, page: Checks },
  { path: 'drift', title: 'Drift', icon: GitCompareArrows, page: DriftPage },
  { path: 'generate', title: 'Generate', icon: Braces, page: Generate },
  { path: 'yaml', title: 'YAML', icon: CodeXml, page: Source },
];
