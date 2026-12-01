import { useId, type ReactNode } from "react";
import type { ApiError } from "../api";

// ─── ErrorDisplay ─────────────────────────────────────────────────────────────

type ErrorDisplayProps = { error: ApiError; onDismiss?: () => void };

export function ErrorDisplay({ error, onDismiss }: ErrorDisplayProps) {
  const isAuth = error.status === 401;
  const title = error.kind === "timeout"
    ? "Request timed out"
    : error.kind === "network"
      ? "Connection problem"
      : error.status === 400
        ? "Request rejected"
        : error.status === 401
          ? "Authentication required"
          : error.status === 403
            ? "Permission denied"
            : error.status === 404
              ? "Resource not found"
              : error.status === 409
                ? "Workflow action blocked"
                : error.status === 422
                  ? "Check the submitted fields"
                  : error.status === 502
                    ? "AI service error"
                    : error.status >= 500
                      ? "Server error"
                      : "Request error";

  return (
    <div className="error-box" role="alert" aria-live="assertive">
      <div className="error-box__header">
        <span>{title}{error.status > 0 ? ` (${error.status})` : ""}</span>
        {onDismiss && (
          <button className="error-box__dismiss" onClick={onDismiss} aria-label="Dismiss error">
            ✕
          </button>
        )}
      </div>

      {isAuth && (
        <p className="error-box__hint">
          This operation requires an authenticated session. ORBIT never places API keys in the
          browser bundle; configure an approved same-origin authentication proxy or session.
        </p>
      )}
      {error.status === 403 && (
        <p className="error-box__hint">Your identity is authenticated but does not have permission for this project action.</p>
      )}

      {error.blockers.length > 0 ? (
        <ul className="error-box__blockers">
          {error.blockers.map((b, i) => (
            <li key={i}>{b}</li>
          ))}
        </ul>
      ) : (
        <p className="error-box__message">{error.message}</p>
      )}
      {error.detail !== undefined && (
        <details className="error-box__details">
          <summary>Technical details</summary>
          <pre>{JSON.stringify(error.detail, null, 2)}</pre>
        </details>
      )}
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p className="loading-state" role="status" aria-live="polite">
      <span className="loading-state__spinner" aria-hidden="true" />
      {label}
    </p>
  );
}

// ─── Empty ────────────────────────────────────────────────────────────────────

export function Empty({ children }: { children: string }) {
  return <p className="empty-state">{children}</p>;
}

export function FormField({
  label,
  htmlFor,
  hint,
  children,
}: {
  label: string;
  htmlFor: string;
  hint?: string;
  children: ReactNode;
}) {
  const hintId = hint ? `${htmlFor}-hint` : undefined;
  return (
    <div className="form-row">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && <small id={hintId} className="form-field__hint">{hint}</small>}
    </div>
  );
}

export function ConfirmationDialog({
  open,
  title,
  description,
  confirmLabel,
  busy = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
    const id = useId();
    if (!open) return null;
  return (
    <div className="dialog-backdrop">
      <section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby={`${id}-title`} aria-describedby={`${id}-description`}>
        <h2 id={`${id}-title`}>{title}</h2>
        <p id={`${id}-description`}>{description}</p>
        <div className="confirm-dialog__actions">
          <button className="btn btn--ghost" type="button" onClick={onCancel} autoFocus disabled={busy}>Cancel</button>
          <button className="btn btn--success" type="button" onClick={onConfirm} disabled={busy}>
            {busy ? "Working…" : confirmLabel}
          </button>
        </div>
      </section>
    </div>
  );
}

// ─── StatusBadge ──────────────────────────────────────────────────────────────

const STATUS_CLASS: Record<string, string> = {
  approved: "badge--green",
  completed: "badge--green",
  answered: "badge--green",
  in_review: "badge--blue",
  submitted_for_review: "badge--blue",
  waiting_for_approval: "badge--blue",
  running: "badge--blue",
  draft: "badge--gray",
  updated_draft: "badge--gray",
  created: "badge--gray",
  identified: "badge--gray",
  planned: "badge--gray",
  rejected: "badge--red",
  failed: "badge--red",
  cancelled: "badge--red",
  superseded: "badge--red",
};

export function StatusBadge({ status }: { status: string }) {
  const cls = STATUS_CLASS[status] ?? "badge--gray";
  return (
    <span className={`badge ${cls}`}>{status.replace(/_/g, " ")}</span>
  );
}

// ─── Json ─────────────────────────────────────────────────────────────────────

export function Json({ value }: { value: unknown }) {
  return <pre className="json">{JSON.stringify(value, null, 2)}</pre>;
}

// ─── List ─────────────────────────────────────────────────────────────────────

type ListProps<T> = { items: T[]; render: (item: T, index: number) => React.ReactNode };

export function List<T>({ items, render }: ListProps<T>) {
  if (items.length === 0) return <Empty>Nothing to show yet.</Empty>;
  return (
    <div className="list">
      {items.map((item, i) => (
        <div key={i}>{render(item, i)}</div>
      ))}
    </div>
  );
}
