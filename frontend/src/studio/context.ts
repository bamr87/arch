import { createContext, use } from 'react';
import type { Finding, Threat, View } from '../lib/api';

/** Answers from the server that more than one part of the studio shows. */
export interface StudioData {
  findings: Finding[];
  threats: Threat[];
  checking: boolean;
  /** The model's own views, or the suggested ones while it has none. */
  views: View[];
  view: View | undefined;
  /** Why the server refuses the model as it stands, or an empty string. */
  problem: string;
  save: () => Promise<void>;
  saving: boolean;
  readOnly: boolean;
}

export const StudioContext = createContext<StudioData | null>(null);

export function useStudioData(): StudioData {
  const data = use(StudioContext);
  if (!data) throw new Error('This component belongs inside the studio');
  return data;
}
