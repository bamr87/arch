import { lazy } from 'react';

/** Loaded with the first page that shows prose. */
export const Markdown = lazy(() => import('./Markdown').then((m) => ({ default: m.Markdown })));
