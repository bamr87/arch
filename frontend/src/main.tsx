import '@fontsource-variable/ibm-plex-sans';
import '@fontsource/ibm-plex-mono/400.css';
import '@fontsource/ibm-plex-mono/500.css';
import './styles.css';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Tooltip } from 'radix-ui';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { Toaster } from 'sonner';
import { ApiError } from './lib/http';
import { useTheme } from './lib/hooks';
import { Library, LibraryPage } from './pages/Library';
import { Models } from './pages/Models';
import { NotFound } from './pages/NotFound';
import { AppShell } from './shell/AppShell';
import { SECTIONS } from './studio/sections';
import { Studio } from './studio/Studio';

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: (count, error) =>
        count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Models /> },
      { path: 'library', element: <Library /> },
      { path: 'library/:section/:page', element: <LibraryPage /> },
      {
        path: 'm/:id',
        element: <Studio />,
        children: SECTIONS.map(
          (s) => ({ path: s.path || undefined, index: !s.path, element: <s.page /> }) as object,
        ),
      },
      { path: '*', element: <NotFound /> },
    ],
  },
]);

export function Toasts() {
  const { isDark } = useTheme();
  return <Toaster theme={isDark ? 'dark' : 'light'} position="bottom-right" />;
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <Tooltip.Provider delayDuration={400}>
        <RouterProvider router={router} />
        <Toasts />
      </Tooltip.Provider>
    </QueryClientProvider>
  </StrictMode>,
);
