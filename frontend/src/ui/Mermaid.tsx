import { useEffect, useId, useState } from 'react';
import { useTheme } from '../lib/hooks';

const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** Mermaid computes shades from its colours, so it needs values and cannot take `var()`. */
function colours(darkMode: boolean) {
  const [panel, muted, ink, dim, line, tone] = [
    '--fleet-color-bg-elevated',
    '--fleet-color-bg-muted',
    '--fleet-color-ink',
    '--fleet-color-secondary',
    '--fleet-color-border',
    '--arch-tone-compute',
  ].map(token);
  return {
    darkMode,
    background: panel,
    primaryColor: panel,
    primaryBorderColor: tone,
    primaryTextColor: ink,
    secondaryColor: muted,
    tertiaryColor: muted,
    lineColor: dim,
    textColor: ink,
    clusterBkg: muted,
    clusterBorder: line,
    edgeLabelBackground: panel,
    actorBkg: panel,
    actorBorder: tone,
    actorLineColor: line,
    signalColor: dim,
    signalTextColor: ink,
    sequenceNumberColor: panel,
    noteBkgColor: muted,
    noteTextColor: ink,
    rowOdd: panel,
    rowEven: muted,
  };
}

/** Draw Mermaid text. The library is large, so it is loaded the first time a diagram shows. */
export function Mermaid({ text, label }: { text: string; label: string }) {
  const { isDark } = useTheme();
  const id = `m${useId().replace(/\W/g, '')}`;
  const [state, setState] = useState<{ svg: string; error: string }>({ svg: '', error: '' });

  useEffect(() => {
    let stale = false;
    (async () => {
      try {
        const { default: mermaid } = await import('mermaid');
        mermaid.initialize({
          startOnLoad: false,
          securityLevel: 'strict',
          theme: 'base',
          themeVariables: colours(isDark),
          fontFamily: token('--fleet-font-sans'),
        });
        const { svg } = await mermaid.render(id, text);
        // The wrapper names the picture. The drawing inside says nothing more to a screen reader.
        const quiet = svg
          .replace(/^<svg /, '<svg aria-hidden="true" ')
          .replace(/ (role|aria-roledescription)="[^"]*"/g, '');
        if (!stale) setState({ svg: quiet, error: '' });
      } catch (e) {
        if (!stale) setState((s) => ({ ...s, error: e instanceof Error ? e.message : String(e) }));
      }
    })();
    return () => {
      stale = true;
    };
  }, [text, isDark, id]);

  if (state.error)
    return <p className="text-[13px] text-danger">This diagram cannot be drawn: {state.error}</p>;
  // Mermaid sanitizes its output in strict mode, and the page's policy runs no inline script.
  return (
    <div
      role="img"
      aria-label={label}
      className="overflow-auto [&_svg]:mx-auto [&_svg]:h-auto [&_svg]:max-w-full"
      dangerouslySetInnerHTML={{ __html: state.svg }}
    />
  );
}
