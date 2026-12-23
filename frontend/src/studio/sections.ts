import {
  Braces,
  CheckCheck,
  CodeXml,
  Database,
  GitCompareArrows,
  type LucideIcon,
  MessagesSquare,
  Scale,
  Shapes,
  Webhook,
} from 'lucide-react';
import { type ComponentType, lazy } from 'react';
import { Apis } from './Apis';
import { Checks } from './Checks';
import { Data } from './Data';
import { Decisions } from './Decisions';
import { Design } from './Design';
import { DriftPage } from './Drift';
import { Flows } from './Flows';
import { Generate } from './Generate';

// The YAML editor is large and most visits never open it.
const Source = lazy(() => import('./Source').then((m) => ({ default: m.Source })));

export const SECTIONS: { path: string; title: string; icon: LucideIcon; page: ComponentType }[] = [
  { path: '', title: 'Design', icon: Shapes, page: Design },
  { path: 'data', title: 'Data', icon: Database, page: Data },
  { path: 'apis', title: 'APIs', icon: Webhook, page: Apis },
  { path: 'flows', title: 'Flows', icon: MessagesSquare, page: Flows },
  { path: 'decisions', title: 'Decisions', icon: Scale, page: Decisions },
  { path: 'checks', title: 'Checks', icon: CheckCheck, page: Checks },
  { path: 'drift', title: 'Drift', icon: GitCompareArrows, page: DriftPage },
  { path: 'generate', title: 'Generate', icon: Braces, page: Generate },
  { path: 'yaml', title: 'YAML', icon: CodeXml, page: Source },
];
