/** The API, typed from the committed OpenAPI document. */

import type { components } from './api.gen';
import { request, requestBlob } from './http';

type S = components['schemas'];

/** A response always carries every field, although a request may leave the defaults out. */
type Full<T> = T extends (infer U)[] ? Full<U>[] : T extends object ? { [K in keyof T]-?: Full<T[K]> } : T;

export type Model = Full<S['Model']>;
export type Element = Full<S['Element']>;
export type Relation = Full<S['Relation']>;
export type Entity = Full<S['Entity']>;
export type EntityField = Full<S['EntityField']>;
export type Operation = Full<S['Operation']>;
export type Flow = Full<S['Flow']>;
export type Step = Full<S['Step']>;
export type View = Full<S['View']>;
export type Decision = Full<S['Decision']>;
export type Quality = Full<S['Quality']>;
export type Constraint = Full<S['Constraint']>;
export type Selector = Full<S['Selector']>;
export type Picture = Full<S['Picture']>;
export type Box = Full<S['Box']>;
export type Line = Full<S['Line']>;
export type Finding = Full<S['Finding']>;
export type Threat = Full<S['Threat']>;
export type Generator = Full<S['Generator']>;
export type Extractor = Full<S['Extractor']>;
export type Extraction = Full<S['Extraction']>;
export type Drift = Full<S['Drift']>;
export type Difference = Full<S['Difference']>;
export type Design = Full<S['Design']>;
export type GeneratedFile = Full<S['File']>;
export type Summary = Full<S['Summary']>;
export type Stored = Full<S['Stored']>;
export type LibraryEntry = Full<S['Entry']>;
export type LibraryPage = Full<S['Page']>;
export type Rule = Full<S['Rule']>;
export type Version = Full<S['Version']>;

export interface Code {
  name?: string;
  files?: Record<string, string>;
  path?: string;
  only?: string[];
}

const V1 = '/api/v1';
const at = (id: string) => `${V1}/models/${encodeURIComponent(id)}`;
const post = <T>(path: string, body: unknown, signal?: AbortSignal) =>
  request<T>(V1 + path, { method: 'POST', body, signal });

export const api = {
  ready: () => request<Full<S['Health']>>('/readyz'),
  version: () => request<Version>('/version'),

  models: async () => {
    const all: Summary[] = [];
    let cursor: string | null = '';
    while (cursor !== null) {
      const page: Full<S['Summaries']> = await request(
        `${V1}/models?limit=200&cursor=${encodeURIComponent(cursor)}`,
      );
      all.push(...page.items);
      cursor = page.next_cursor;
    }
    return all;
  },
  model: (id: string) => request<Stored>(at(id)),
  revision: async (id: string) => (await request<Full<S['Revision']>>(`${at(id)}/revision`)).revision,
  create: (id: string, model: Model) => post<Stored>('/models', { id, model }),
  save: (id: string, model: Model, revision: string) =>
    request<Stored>(at(id), { method: 'PUT', body: model, headers: { 'If-Match': revision } }),
  saveText: (id: string, text: string, revision: string) =>
    request<Stored>(`${at(id)}/text`, { method: 'PUT', body: { text }, headers: { 'If-Match': revision } }),
  remove: (id: string) => request<void>(at(id), { method: 'DELETE' }),

  parse: (text: string, signal?: AbortSignal) => post<Model>('/parse', { text }, signal),
  format: (model: Model, like: string, signal?: AbortSignal) =>
    post<{ text: string }>(`/format?like=${encodeURIComponent(like)}`, model, signal),
  picture: (model: Model, view: View, signal?: AbortSignal) =>
    post<Picture>('/pictures', { model, view }, signal),
  views: (model: Model, signal?: AbortSignal) => post<View[]>('/views', model, signal),
  checks: (model: Model, signal?: AbortSignal) => post<Full<S['Checked']>>('/checks', model, signal),
  /** `code` is the repository, for a generator that reads its documents too. */
  files: (
    model: Model,
    generator: string,
    options: Record<string, string>,
    signal?: AbortSignal,
    code: Code | null = null,
  ) => post<{ files: GeneratedFile[] }>('/files', { model, generator, options, code }, signal),
  archive: (model: Model, generator: string, options: Record<string, string>, code: Code | null = null) =>
    requestBlob(`${V1}/archives`, { method: 'POST', body: { model, generator, options, code } }),

  folders: (path: string) => request<{ items: string[] }>(`${V1}/folders?path=${encodeURIComponent(path)}`),
  extract: (code: Code) => post<Extraction>('/extractions', code),
  drift: (model: Model, code: Code) => post<Drift>('/drift', { ...code, model }),
  designs: async (id: string, body: S['Populate']) =>
    (await request<{ items: Design[] }>(`${at(id)}/designs`, { method: 'POST', body })).items,
  adopt: (model: Model, found: Model, differences: Difference[]) =>
    post<Model>('/adoptions', { model, found, differences }),

  generators: async () => (await request<{ items: Generator[] }>(`${V1}/generators`)).items,
  extractors: async () => (await request<{ items: Extractor[] }>(`${V1}/extractors`)).items,
  rules: async () => (await request<{ items: Rule[] }>(`${V1}/rules`)).items,
  library: async (q = '') =>
    (await request<{ items: LibraryEntry[] }>(`${V1}/library?q=${encodeURIComponent(q)}`)).items,
  page: (section: string, id: string) =>
    request<LibraryPage>(`${V1}/library/${encodeURIComponent(section)}/${encodeURIComponent(id)}`),
};
