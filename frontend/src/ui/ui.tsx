/** The studio's small set of controls. Behaviour comes from Radix; looks come from the tokens. */

import { X } from 'lucide-react';
import { Dialog as RadixDialog, Tooltip } from 'radix-ui';
import {
  type ButtonHTMLAttributes,
  type ComponentPropsWithoutRef,
  type KeyboardEvent,
  type ReactNode,
  useId,
  useState,
} from 'react';

type Variant = 'primary' | 'plain' | 'ghost' | 'danger';
const LOOK: Record<Variant, string> = {
  primary: 'bg-primary text-primary-ink border-transparent hover:opacity-90',
  plain: 'bg-panel text-ink hover:bg-muted',
  ghost: 'border-transparent text-ink hover:bg-muted',
  danger: 'bg-panel text-danger hover:bg-muted',
};

export function Button({
  variant = 'plain',
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type="button"
      className={`inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-sm border px-3 text-[13px] font-medium whitespace-nowrap transition-colors duration-[120ms] disabled:cursor-not-allowed disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0 ${LOOK[variant]} ${className}`}
      {...rest}
    />
  );
}

export function Tip({ text, children }: { text: string; children: ReactNode }) {
  return (
    <Tooltip.Root>
      <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
      <Tooltip.Portal>
        <Tooltip.Content
          sideOffset={6}
          className="z-(--fleet-layer-dialog) rounded-sm bg-ink px-2 py-1 text-xs text-bg shadow-1"
        >
          {text}
        </Tooltip.Content>
      </Tooltip.Portal>
    </Tooltip.Root>
  );
}

export function IconButton({
  label,
  on,
  className = '',
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; on?: boolean }) {
  return (
    <Tip text={label}>
      <button
        type="button"
        aria-label={label}
        aria-pressed={on}
        className={`inline-flex size-8 shrink-0 items-center justify-center rounded-sm text-dim transition-colors duration-[120ms] hover:bg-muted hover:text-ink disabled:cursor-not-allowed disabled:opacity-40 aria-pressed:bg-muted aria-pressed:text-ink [&_svg]:size-4 ${className}`}
        {...rest}
      />
    </Tip>
  );
}

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  wide,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-(--fleet-layer-overlay) bg-scrim" />
        <RadixDialog.Content
          {...(description ? {} : { 'aria-describedby': undefined })}
          className={`fixed top-[8vh] left-1/2 z-(--fleet-layer-dialog) flex max-h-[84vh] w-[calc(100vw-32px)] -translate-x-1/2 flex-col rounded-md border bg-panel shadow-2 ${wide ? 'max-w-3xl' : 'max-w-lg'}`}
        >
          <header className="flex items-start gap-4 border-b px-5 py-4">
            <div className="min-w-0 flex-1">
              <RadixDialog.Title className="text-base font-semibold">{title}</RadixDialog.Title>
              {description && (
                <RadixDialog.Description className="mt-1 text-[13px] text-dim">
                  {description}
                </RadixDialog.Description>
              )}
            </div>
            <RadixDialog.Close asChild>
              <button
                type="button"
                aria-label="Close"
                className="-mt-1 -mr-2 inline-flex size-8 items-center justify-center rounded-sm text-dim hover:bg-muted hover:text-ink"
              >
                <X className="size-4" />
              </button>
            </RadixDialog.Close>
          </header>
          <div className="overflow-y-auto px-5 py-4">{children}</div>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}

export function Labelled({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: (id: string, hintId: string | undefined) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="text-xs font-medium text-dim">
        {label}
      </label>
      {children(id, hint ? `${id}-hint` : undefined)}
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-dim">
          {hint}
        </p>
      )}
    </div>
  );
}

interface TextProps {
  value: string;
  onCommit: (value: string) => void;
  /** Return why a value is not allowed, or nothing. */
  refuse?: (value: string) => string | undefined;
  rows?: number;
  mono?: boolean;
  placeholder?: string;
  list?: string[];
  type?: 'text' | 'number' | 'date';
  className?: string;
}

/**
 * Text that is handed over when the person leaves the field or presses Enter. One change is one
 * undo step, and a half-typed value never reaches the model.
 */
export function TextControl({
  value,
  onCommit,
  refuse,
  rows,
  mono,
  list,
  className = '',
  ...rest
}: TextProps & { id?: string; 'aria-label'?: string; 'aria-describedby'?: string }) {
  const [draft, setDraft] = useState<string | null>(null);
  const listId = useId();
  const shown = draft ?? value;
  const problem = draft === null ? undefined : refuse?.(draft);
  const commit = () => {
    if (draft !== null && draft !== value && !problem) onCommit(draft);
    setDraft(null);
  };
  const common = {
    ...rest,
    value: shown,
    onBlur: commit,
    'aria-invalid': !!problem,
    className: `control ${mono ? 'font-mono' : ''} ${className}`,
  };
  return (
    <>
      {rows ? (
        <textarea {...common} rows={rows} onChange={(e) => setDraft(e.target.value)} />
      ) : (
        <input
          {...common}
          list={list ? listId : undefined}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e: KeyboardEvent) => {
            if (e.key === 'Enter') commit();
            if (e.key === 'Escape' && draft !== null) {
              e.stopPropagation();
              setDraft(null);
            }
          }}
        />
      )}
      {list && (
        <datalist id={listId}>
          {list.map((x) => (
            <option key={x} value={x} />
          ))}
        </datalist>
      )}
      {problem && (
        <p role="alert" className="text-xs text-danger">
          {problem}
        </p>
      )}
    </>
  );
}

export function TextField({ label, hint, ...rest }: TextProps & { label: string; hint?: string }) {
  return (
    <Labelled label={label} hint={hint}>
      {(id, hintId) => <TextControl id={id} aria-describedby={hintId} {...rest} />}
    </Labelled>
  );
}

export type Choice = readonly [value: string, label: string];

export function Select({
  choices,
  onPick,
  className = '',
  ...rest
}: Omit<ComponentPropsWithoutRef<'select'>, 'onChange'> & {
  choices: readonly Choice[];
  onPick: (value: string) => void;
}) {
  return (
    <select className={`control ${className}`} onChange={(e) => onPick(e.target.value)} {...rest}>
      {choices.map(([value, label]) => (
        <option key={value} value={value}>
          {label}
        </option>
      ))}
    </select>
  );
}

export function SelectField({
  label,
  hint,
  value,
  choices,
  onPick,
}: {
  label: string;
  hint?: string;
  value: string;
  choices: readonly Choice[];
  onPick: (value: string) => void;
}) {
  return (
    <Labelled label={label} hint={hint}>
      {(id, hintId) => (
        <Select id={id} aria-describedby={hintId} value={value} choices={choices} onPick={onPick} />
      )}
    </Labelled>
  );
}

export function CheckField({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-[13px]">
      <input
        type="checkbox"
        className="size-4 accent-(--fleet-color-primary)"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  );
}

/** Pick any number of ids. Each choice is a checkbox in a list that opens. */
export function ManyField({
  label,
  value,
  choices,
  onChange,
}: {
  label: string;
  value: string[];
  choices: readonly Choice[];
  onChange: (value: string[]) => void;
}) {
  const names = choices.filter(([id]) => value.includes(id)).map(([, name]) => name);
  return (
    <div className="grid min-w-0 gap-1">
      <span className="text-xs font-medium text-dim">{label}</span>
      <details className="min-w-0 rounded-sm border bg-panel text-[13px]">
        <summary className="truncate px-2 py-1.5" aria-label={`${label}: ${names.join(', ') || 'none'}`}>
          {names.join(', ') || 'None'}
        </summary>
        <div className="grid max-h-48 gap-1.5 overflow-y-auto border-t p-2">
          {choices.length === 0 && <p className="text-xs text-dim">There is nothing to pick yet.</p>}
          {choices.map(([id, name]) => (
            <CheckField
              key={id}
              label={name}
              checked={value.includes(id)}
              onChange={(on) => onChange(on ? [...value, id] : value.filter((x) => x !== id))}
            />
          ))}
        </div>
      </details>
    </div>
  );
}

export function Empty({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="mx-auto grid max-w-md justify-items-start gap-2 px-4 py-14">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children && <div className="text-dim">{children}</div>}
      {action && <div className="mt-2 flex flex-wrap gap-2">{action}</div>}
    </div>
  );
}

export function Problem({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div role="alert" className="rounded-md border border-danger bg-panel px-4 py-3 text-[13px]">
      <p className="font-medium text-danger">{title}</p>
      {children}
    </div>
  );
}

export function Busy({ children = 'Loading' }: { children?: ReactNode }) {
  return (
    <p role="status" className="p-6 text-dim">
      {children}…
    </p>
  );
}

const SEVERITY = { error: 'text-danger', warning: 'text-warning', info: 'text-dim' } as const;

export function Severity({ level }: { level: keyof typeof SEVERITY }) {
  return (
    <span className={`text-xs font-semibold ${SEVERITY[level]}`}>
      {level[0].toUpperCase() + level.slice(1)}
    </span>
  );
}
