import { ReactNode, useCallback, useEffect, useState } from "react";

const apiBase = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/+$/, "") ?? "";

export const apiUrl = (path: string) => `${apiBase}/api${path}`;

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(apiUrl(path), {
    method, credentials: apiBase ? "include" : "same-origin",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/auth") && path !== "/me") location.assign("/login");
    throw new Error(data.detail || "Something went wrong. Please try again.");
  }
  return data as T;
}

export function useData<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    api<T>(path).then((d) => { setData(d); setError(""); }).catch((e) => setError(e.message));
  }, [path]);
  useEffect(reload, [reload]);
  return { data, error, reload };
}

export const money = (paise: number, compact = false) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR",
    notation: compact ? "compact" : "standard", maximumFractionDigits: compact ? 1 : paise % 100 ? 2 : 0,
    minimumFractionDigits: !compact && paise % 100 ? 2 : 0 }).format(paise / 100);
export const toPaise = (rupees: string) => Math.round(Number(rupees) * 100);
export const day = (iso: string) =>
  new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
export const month = (ym: string) =>
  new Date(ym + "-01T00:00:00").toLocaleDateString("en-IN", { month: "short" });

export function Page({ title, sub, actions, children }: { title: string; sub?: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="rise space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-3xl font-semibold">{title}</h1>{sub && <p className="mt-1 text-sm text-mute">{sub}</p>}</div>
        <div className="no-print flex flex-wrap gap-2">{actions}</div>
      </header>
      {children}
    </div>
  );
}

export const Card = ({ title, aside, children, className = "" }: { title?: string; aside?: ReactNode; children: ReactNode; className?: string }) => (
  <section className={"card min-w-0 " + className}>
    {title && <div className="mb-3 flex items-center justify-between gap-2"><h3 className="font-bold">{title}</h3><div className="text-xs text-mute">{aside}</div></div>}
    {children}
  </section>
);

export const Stat = ({ label, value, hint, tone = "" }: { label: string; value: string; hint?: string; tone?: string }) => (
  <div className="card min-w-0 !p-4">
    <p className="text-xs font-semibold text-mute">{label}</p>
    <p className={"num mt-1 truncate text-xl font-bold sm:text-2xl " + tone}>{value}</p>
    {hint && <p className="mt-1 text-xs text-mute">{hint}</p>}
  </div>
);

export const Loading = ({ error }: { error?: string }) =>
  error ? <Notice tone="bad">{error}</Notice> : <div className="card animate-pulse text-sm text-mute">Loading…</div>;
export const Empty = ({ children }: { children: ReactNode }) =>
  <div className="rounded-2xl border border-dashed border-line p-8 text-center text-sm text-mute">{children}</div>;
export const Notice = ({ tone = "info", children }: { tone?: "info" | "bad" | "good" | "warn"; children: ReactNode }) => (
  <div role={tone === "bad" ? "alert" : "status"} className={"rounded-2xl border px-4 py-3 text-sm " + {
    info: "border-line bg-lav", bad: "border-rose-200 bg-rose-50 text-rose-800",
    good: "border-emerald-200 bg-emerald-50 text-emerald-800", warn: "border-amber-200 bg-amber-50 text-amber-900" }[tone]}>{children}</div>
);

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 grid place-items-end bg-ink/40 backdrop-blur-sm sm:place-items-center" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className="rise max-h-[92vh] w-full overflow-auto rounded-t-3xl bg-white p-6 sm:max-w-lg sm:rounded-3xl">
        <div className="mb-4 flex justify-between"><h2 className="text-xl font-semibold">{title}</h2><button className="link" onClick={onClose}>Close</button></div>
        {children}
      </div>
    </div>
  );
}

export type Field = { name: string; label: string; type?: string; options?: [string, string][]; optional?: boolean; suggestions?: string[]; min?: string };

export function Form({ fields, initial, submit, onSubmit }: { fields: Field[]; initial: Record<string, string>; submit: string; onSubmit: (v: Record<string, string>) => Promise<unknown> }) {
  const [v, setV] = useState(initial);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault(); setBusy(true); setError("");
      try { await onSubmit(v); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
    }}>
      {fields.map((f) => (
        <label key={f.name} className="block text-xs font-bold text-mute">
          {f.label}
          {f.options ? (
            <select className="input mt-1 font-normal text-ink" value={v[f.name] ?? ""} required={!f.optional} onChange={(e) => setV({ ...v, [f.name]: e.target.value })}>
              <option value="" disabled>Choose…</option>
              {f.options.map(([val, label]) => <option key={val} value={val}>{label}</option>)}
            </select>
          ) : (
            <input className="input mt-1 font-normal text-ink" type={f.type ?? "text"} step={f.type === "number" ? "0.01" : undefined} min={f.min}
              list={f.suggestions ? f.name + "-list" : undefined} required={!f.optional} value={v[f.name] ?? ""}
              onChange={(e) => setV({ ...v, [f.name]: e.target.value })} />
          )}
          {f.suggestions && <datalist id={f.name + "-list"}>{f.suggestions.map((s) => <option key={s} value={s} />)}</datalist>}
        </label>
      ))}
      {error && <Notice tone="bad">{error}</Notice>}
      <button className="btn btn-primary w-full" disabled={busy}>{busy ? "Saving…" : submit}</button>
    </form>
  );
}

export const CATEGORIES = ["Sales", "Services", "Inventory", "Rent", "Salaries", "Utilities", "Transport", "Marketing", "Taxes", "Repairs", "Other"];
export const confirmDelete = (what: string) => window.confirm(`Delete ${what}? This cannot be undone.`);
