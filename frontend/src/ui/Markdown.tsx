import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Mermaid } from './Mermaid';

export function Markdown({ children }: { children: string }) {
  return (
    <article className="prose">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          pre: ({ children }) => {
            const props = (children as { props?: { className?: string; children?: string } })?.props;
            return props?.className?.includes('language-mermaid') ? (
              <Mermaid text={String(props.children)} label="Diagram" />
            ) : (
              <pre tabIndex={0}>{children}</pre>
            );
          },
          a: ({ href, children }) => (
            <a href={href} {...(/^https?:/.test(href ?? '') ? { target: '_blank', rel: 'noreferrer' } : {})}>
              {children}
            </a>
          ),
        }}
      >
        {children}
      </ReactMarkdown>
    </article>
  );
}
