import { useQuery } from '@tanstack/react-query';
import { Moon, Search, Sun, SunMoon } from 'lucide-react';
import { type ReactNode, Suspense, useEffect, useState } from 'react';
import { Link, NavLink, Outlet } from 'react-router';
import { api } from '../lib/api';
import { setTheme, type Theme, useTheme } from '../lib/hooks';
import { MOD } from '../lib/platform';
import { Busy, IconButton, Tip } from '../ui/ui';
import { CommandPalette } from './CommandPalette';
import { ErrorBoundary } from './ErrorBoundary';

const NEXT: Record<Theme, Theme> = { auto: 'light', light: 'dark', dark: 'auto' };
const ICON = { auto: SunMoon, light: Sun, dark: Moon };

export function AppShell() {
  const [palette, setPalette] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPalette((open) => !open);
      }
    };
    addEventListener('keydown', onKey);
    return () => removeEventListener('keydown', onKey);
  }, []);

  return (
    <div className="flex h-full flex-col">
      <a
        href="#main-content"
        className="absolute top-2 left-2 z-(--fleet-layer-dialog) -translate-y-16 rounded-sm bg-panel px-3 py-2 focus:translate-y-0 focus:shadow-2"
      >
        Skip to content
      </a>
      <header className="flex h-12 shrink-0 items-center gap-1 border-b bg-panel px-3">
        <Link to="/" className="mr-3 flex items-center gap-2 rounded-sm pr-1 text-[15px] font-semibold">
          <img src="/favicon.svg" alt="" className="size-6" />
          arch
        </Link>
        <nav aria-label="Main" className="flex gap-1">
          <Tab to="/">Models</Tab>
          <Tab to="/library">Library</Tab>
        </nav>
        <div className="flex-1" />
        <button
          type="button"
          onClick={() => setPalette(true)}
          className="mr-1 flex h-8 items-center gap-2 rounded-sm border px-2 text-[13px] text-dim hover:bg-muted hover:text-ink"
        >
          <Search className="size-4" />
          <span className="hidden sm:inline">Search or run</span>
          <kbd className="hidden font-mono text-xs sm:inline">{MOD}K</kbd>
        </button>
        <ReadyDot />
        <ThemeToggle />
      </header>
      <main id="main-content" tabIndex={-1} className="flex min-h-0 flex-1 flex-col outline-none">
        <ErrorBoundary>
          <Suspense fallback={<Busy />}>
            <Outlet />
          </Suspense>
        </ErrorBoundary>
      </main>
      <CommandPalette open={palette} onOpenChange={setPalette} />
    </div>
  );
}

function Tab({ to, children }: { to: string; children: ReactNode }) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      className="rounded-sm px-2.5 py-1.5 text-[13px] font-medium text-dim hover:bg-muted hover:text-ink aria-[current=page]:bg-muted aria-[current=page]:text-ink"
    >
      {children}
    </NavLink>
  );
}

function ThemeToggle() {
  const { theme } = useTheme();
  const Icon = ICON[theme];
  return (
    <IconButton label={`Theme: ${theme}. Switch to ${NEXT[theme]}`} onClick={() => setTheme(NEXT[theme])}>
      <Icon />
    </IconButton>
  );
}

function ReadyDot() {
  const ready = useQuery({ queryKey: ['ready'], queryFn: api.ready, refetchInterval: 30_000, retry: false });
  const ok = ready.data?.status === 'ok';
  const text = ready.isPending ? 'Checking the server' : ok ? 'Server ready' : 'The server does not answer';
  return (
    <Tip text={text}>
      <button
        type="button"
        onClick={() => ready.refetch()}
        className="inline-flex size-8 items-center justify-center rounded-sm hover:bg-muted"
        aria-label={text}
      >
        <span
          className={`size-2 rounded-full ${ready.isPending ? 'bg-dim' : ok ? 'bg-success' : 'bg-danger'}`}
        />
      </button>
    </Tip>
  );
}
