import React, { useId } from 'react';
import { Check, CircleAlert, CircleCheck, Info, LoaderCircle, Search } from 'lucide-react';

// The shared building blocks. Icons sit directly on the surface in the colour of
// what they stand for (the tone-* classes in tokens.css), never on a tile.

/** The surface every panel is built on. */
export function Card({ title, subtitle, icon: Icon, tone = 'accent', action, id, className = '', children }) {
  return (
    <section className={`panel ${className}`} id={id}>
      {title && (
        <header className="panel-head">
          <div className="panel-title">
            {Icon && <Icon size={20} className={`tone-${tone}`} />}
            <div>
              <h2>{title}</h2>
              {subtitle && <p>{subtitle}</p>}
            </div>
          </div>
          {action}
        </header>
      )}
      <div className="panel-body">{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, icon: Icon, children }) {
  return (
    <header className="page-head">
      <div>
        {Icon && <Icon size={34} strokeWidth={1.6} className="tone-accent" />}
        <div>
          <h1>{title}</h1>
          {description && <p>{description}</p>}
        </div>
      </div>
      {children}
    </header>
  );
}

/** One figure. Goes inside a <dl className="stats">. */
export function Stat({ label, value, icon: Icon, tone = 'accent' }) {
  return (
    <div className="stat">
      {Icon && <Icon size={20} className={`tone-${tone}`} />}
      <div><dt>{label}</dt><dd>{value}</dd></div>
    </div>
  );
}

const PILL_ICONS = { ok: CircleCheck, bad: CircleAlert };

export function Pill({ tone, children }) {
  const Icon = PILL_ICONS[tone];
  return <span className={`pill ${tone ? `pill-${tone}` : ''}`}>{Icon && <Icon size={12} />}{children}</span>;
}

const NOTICE_ICONS = { error: CircleAlert, success: CircleCheck, info: Info };

/** A message about the whole form or page. Errors are read out at once. */
export function Notice({ tone = 'info', children }) {
  const Icon = NOTICE_ICONS[tone];
  return (
    <div className={`notice notice-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      <Icon size={16} /><span>{children}</span>
    </div>
  );
}

/** Says what is missing and, where there is one, offers the next step. */
export function EmptyState({ icon: Icon, title, as: Title = 'strong', children, action }) {
  return (
    <div className="empty">
      <Icon size={30} strokeWidth={1.6} />
      <Title>{title}</Title>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

export function LoadingPage() {
  return <div className="loading-page" role="status" aria-label="Loading"><LoaderCircle size={32} className="spin" /></div>;
}

/** A labelled control: an input unless `children` renders something else with the id. */
export function Field({ label, wide, children, ...props }) {
  const id = useId();
  return (
    <div className={`field ${wide ? 'wide' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {children ? children(id) : <input id={id} className="input" {...props} />}
    </div>
  );
}

export function SearchInput({ label, ...props }) {
  return <div className="search"><Search size={16} /><input className="input" aria-label={label} {...props} /></div>;
}

export function CheckRow({ title, hint, checked, onChange }) {
  return (
    <label className="check-row">
      <input type="checkbox" checked={checked} onChange={onChange} />
      <span><strong>{title}</strong><small>{hint}</small></span>
    </label>
  );
}

/** Toggle chips. `options` holds names, or [value, name] pairs. */
export function Chips({ label, options, isSelected, onToggle, isDisabled = () => false }) {
  return (
    <div className="chips" role="group" aria-label={label}>
      {options.map(option => {
        const [value, name] = Array.isArray(option) ? option : [option, option];
        const selected = isSelected(value);
        return (
          <button key={value} type="button" aria-pressed={selected} disabled={isDisabled(value)}
            className={`genre-chip ${selected ? 'selected' : ''}`} onClick={() => onToggle(value)}>{name}</button>
        );
      })}
    </div>
  );
}

export function Steps({ labels, step }) {
  return (
    <div>
      <div className="steps" aria-hidden="true">
        {labels.map((label, index) => <span key={label} className={index <= step ? 'on' : ''} />)}
      </div>
      <p className="steps-label">Step {step + 1} of {labels.length} · {labels[step]}</p>
    </div>
  );
}

/** The foot of a settings card. `form` is what useSubmit returns. */
export function SaveRow({ form, label, busyLabel = 'Saving…', disabled = false }) {
  return (
    <>
      {form.err && <Notice tone="error">{form.err}</Notice>}
      <div className="form-actions">
        {form.msg && <span className="saved" role="status"><Check size={15} /> {form.msg}</span>}
        <button type="button" className="btn btn-primary btn-sm" onClick={form.submit} disabled={disabled || form.loading}>
          {form.loading ? busyLabel : label}
        </button>
      </div>
    </>
  );
}
