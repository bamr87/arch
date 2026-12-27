import { useEffect, useState, useSyncExternalStore } from 'react';
import { useSearchParams } from 'react-router';

export interface Live<T> {
  data: T | undefined;
  error: unknown;
  busy: boolean;
}

/**
 * The server's answer for a value that keeps changing. Waits for a pause, drops answers that are
 * out of date, and keeps showing the last good one while the next is on its way.
 */
export function useLive<K, T>(
  input: K,
  ask: (input: K, signal: AbortSignal) => Promise<T>,
  wait = 60,
): Live<T> {
  const [state, setState] = useState<Live<T>>({ data: undefined, error: null, busy: true });
  useEffect(() => {
    const stop = new AbortController();
    const timer = setTimeout(() => {
      setState((s) => ({ ...s, busy: true }));
      ask(input, stop.signal).then(
        (data) => stop.signal.aborted || setState({ data, error: null, busy: false }),
        (error) => stop.signal.aborted || setState((s) => ({ data: s.data, error, busy: false })),
      );
    }, wait);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
    // `ask` is a function literal at most call sites. The input decides when to ask again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [input, wait]);
  return state;
}

/** What a link asked for: `?view=` and `?select=a,b`. An agent sends a person to what it means this way. */
export function useLinked(): { view: string; select: string } {
  const [params] = useSearchParams();
  return { view: params.get('view') ?? '', select: params.get('select') ?? '' };
}

const query = (text: string) => ({
  get: () => window.matchMedia(text).matches,
  watch: (fn: () => void) => {
    const m = window.matchMedia(text);
    m.addEventListener('change', fn);
    return () => m.removeEventListener('change', fn);
  },
});
const dark = query('(prefers-color-scheme: dark)');

export type Theme = 'auto' | 'light' | 'dark';
const listeners = new Set<() => void>();
const watchTheme = (fn: () => void) => {
  listeners.add(fn);
  const stop = dark.watch(fn);
  return () => {
    listeners.delete(fn);
    stop();
  };
};
const chosen = () => (document.documentElement.dataset.theme ?? 'auto') as Theme;

export function setTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem('arch-theme', theme);
  } catch (e) {
    console.warn('The theme lasts for this visit only:', e);
  }
  listeners.forEach((fn) => fn());
}

export function useTheme(): { theme: Theme; isDark: boolean } {
  const theme = useSyncExternalStore(watchTheme, chosen);
  const system = useSyncExternalStore(dark.watch, dark.get);
  return { theme, isDark: theme === 'dark' || (theme === 'auto' && system) };
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = title ? `${title} · arch studio` : 'arch studio';
  }, [title]);
}
