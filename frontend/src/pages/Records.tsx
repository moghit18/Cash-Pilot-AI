import { useState } from "react";
import { api, apiUrl, Card, CATEGORIES, confirmDelete, day, Empty, Form, Loading, Modal, money, Notice, Page, Stat, toPaise, useData } from "../lib";

const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

function ImportDialog({ onClose, onDone }: { onClose: () => void; onDone: (msg: string) => void }) {
  const [content, setContent] = useState("");
  const [preview, setPreview] = useState<any>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [dayFirst, setDayFirst] = useState(true);
  const [dupes, setDupes] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (text: string, map: Record<string, string | null>, first: boolean) => {
    setError(""); setContent(text); setDayFirst(first);
    try {
      const p = await api("/import/preview", "POST", { content: text, mapping: map, day_first: first });
      setPreview(p); setMapping(p.mapping);
    } catch (e) { setError((e as Error).message); setMapping(map); }
  };
  const fresh = preview?.rows.filter((r: any) => dupes || !r.duplicate).length ?? 0;
  return (
    <Modal title="Import CSV" onClose={onClose}>
      <p className="mb-3 text-sm text-mute">Up to 1 MB and 5,000 rows. You will see a preview before anything is saved.</p>
      <input type="file" accept=".csv,text/csv" className="input" onChange={async (e) => {
        const file = e.target.files?.[0]; if (!file) return;
        setPreview(null);
        if (!file.name.toLowerCase().endsWith(".csv") || file.size > 1_000_000) return setError("Choose a .csv file smaller than 1 MB.");
        run(await file.text(), {}, dayFirst);
      }} />
      {error && <div className="mt-3"><Notice tone="bad">{error}</Notice></div>}
      {preview && <div className="mt-4 space-y-3">
        <div className="grid grid-cols-2 gap-2">
          {["date", "description", "amount", "type", "category", "debit", "credit"].map((field) => (
            <label key={field} className="text-xs font-bold capitalize text-mute">{field}
              <select className="input mt-1" value={mapping[field] ?? ""} onChange={(e) => run(content, { ...mapping, [field]: e.target.value || null }, dayFirst)}>
                <option value="">Not in file</option>{preview.headers.map((h: string) => <option key={h}>{h}</option>)}
              </select></label>))}
          <label className="text-xs font-bold text-mute">Date order
            <select className="input mt-1" value={dayFirst ? "d" : "m"} onChange={(e) => run(content, mapping, e.target.value === "d")}><option value="d">Day first (31/01)</option><option value="m">Month first (01/31)</option></select></label>
        </div>
        <Notice>{preview.total} rows · {preview.rows.length} valid · {preview.rows.filter((r: any) => r.duplicate).length} possible duplicates · {preview.errors.length} errors</Notice>
        {preview.errors.length > 0 && <ul className="max-h-24 overflow-auto text-xs text-rose-700">{preview.errors.slice(0, 50).map((e: any) => <li key={e.row}>Row {e.row}: {e.message}</li>)}</ul>}
        <div className="max-h-52 overflow-auto"><table className="table"><tbody>{preview.rows.slice(0, 30).map((r: any) => (
          <tr key={r.row} className={r.duplicate && !dupes ? "opacity-45" : ""}><td>{day(r.date)}</td><td>{r.description || r.category}<br /><span className="text-xs text-amber-700">{r.duplicate}</span></td><td className="num text-right">{r.type === "income" ? "+" : "−"}{money(r.amount)}</td></tr>))}</tbody></table></div>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={dupes} onChange={(e) => setDupes(e.target.checked)} />Import possible duplicates too</label>
        <button className="btn btn-primary w-full" disabled={!fresh || busy} onClick={async () => {
          setBusy(true);
          try {
            const r = await api("/import/commit", "POST", { content, mapping, day_first: dayFirst, include_duplicates: dupes });
            onDone(`Imported ${r.imported}. Skipped ${r.skipped} duplicates, ${r.failed} rows had errors.`);
          } catch (e) { setError((e as Error).message); setBusy(false); }
        }}>Import {fresh} transactions</button>
      </div>}
    </Modal>
  );
}

export function Transactions() {
  const [filter, setFilter] = useState({ q: "", type: "", category: "", start: "", end: "" });
  const query = new URLSearchParams(Object.entries(filter).filter(([, v]) => v)).toString();
  const { data, error, reload } = useData<any[]>("/transactions?" + query);
  const [edit, setEdit] = useState<any>(null);
  const [importing, setImporting] = useState(false);
  const [msg, setMsg] = useState("");
  const set = (k: string) => (e: any) => setFilter({ ...filter, [k]: e.target.value });
  const done = () => { setEdit(null); reload(); };
  return (
    <Page title="Transactions" sub="Money already received or spent. Entries dated before your opening balance date (see Settings) do not change the cash balance." actions={<>
      <a className="btn btn-ghost" href={apiUrl("/transactions/export?" + query)}>Export CSV</a>
      <button className="btn btn-ghost" onClick={() => setImporting(true)}>Import CSV</button>
      <button className="btn btn-ghost" onClick={() => setEdit({ type: "expense" })}>+ Expense</button>
      <button className="btn btn-primary" onClick={() => setEdit({ type: "income" })}>+ Income</button></>}>
      {msg && <Notice tone="good">{msg}</Notice>}
      <Card>
        <div className="mb-3 grid grid-cols-2 gap-2 lg:grid-cols-5">
          <input className="input col-span-2 lg:col-span-1" placeholder="Search" aria-label="Search" value={filter.q} onChange={set("q")} />
          <select className="input" aria-label="Type" value={filter.type} onChange={set("type")}><option value="">All types</option><option value="income">Income</option><option value="expense">Expense</option></select>
          <select className="input" aria-label="Category" value={filter.category} onChange={set("category")}><option value="">All categories</option>{[...CATEGORIES, "Invoice Receipt", "Supplier Payment"].map((c) => <option key={c}>{c}</option>)}</select>
          <input className="input" type="date" aria-label="From date" value={filter.start} onChange={set("start")} />
          <input className="input" type="date" aria-label="To date" value={filter.end} onChange={set("end")} />
        </div>
        {!data ? <Loading error={error} /> : !data.length ? <Empty>No transactions match.</Empty> : <>
          <p className="mb-2 text-xs text-mute">{data.length} records{data.length > 200 && ", showing the latest 200"}</p>
          <div className="overflow-x-auto"><table className="table"><thead><tr><th>Date</th><th>Details</th><th className="!text-right">Amount</th><th /></tr></thead><tbody>
            {data.slice(0, 200).map((t) => <tr key={t.id}>
              <td className="whitespace-nowrap">{day(t.date)}<br /><span className="text-xs text-mute">{t.date.slice(0, 4)}</span></td>
              <td><b>{t.description || t.category}</b><br /><span className="rounded-full bg-lav px-2 py-0.5 text-xs">{t.category}</span></td>
              <td className={"num text-right font-bold " + (t.type === "income" ? "text-emerald-700" : "")}>{t.type === "income" ? "+" : "−"}{money(t.amount)}</td>
              <td className="text-right">{!t.invoice_id && <button className="link mr-3" onClick={() => setEdit(t)}>Edit</button>}
                <button className="link !text-rose-600" onClick={() => confirmDelete("this transaction") && api(`/transactions/${t.id}`, "DELETE").then(reload).catch((e) => setMsg(e.message))}>Delete</button></td></tr>)}
          </tbody></table></div></>}
      </Card>
      {edit && <Modal title={(edit.id ? "Edit " : "Add ") + edit.type} onClose={() => setEdit(null)}>
        <Form submit="Save" initial={edit.id ? { date: edit.date, amount: String(edit.amount / 100), category: edit.category, description: edit.description } : { date: today(), category: edit.type === "income" ? "Sales" : "Inventory" }}
          fields={[{ name: "date", label: "Date", type: "date" }, { name: "amount", label: "Amount (₹)", type: "number", min: "0.01" }, { name: "category", label: "Category", suggestions: CATEGORIES }, { name: "description", label: "Description", optional: true }]}
          onSubmit={async (v) => { await api(edit.id ? `/transactions/${edit.id}` : "/transactions", edit.id ? "PUT" : "POST", { ...v, type: edit.type, amount: toPaise(v.amount) }); done(); }} />
      </Modal>}
      {importing && <ImportDialog onClose={() => setImporting(false)} onDone={(m) => { setImporting(false); setMsg(m); reload(); }} />}
    </Page>
  );
}

const STATUS: Record<string, string> = { paid: "bg-emerald-100 text-emerald-800", overdue: "bg-rose-100 text-rose-800", partial: "bg-amber-100 text-amber-900", open: "bg-sky text-brand-deep" };

export function Invoices() {
  const invoices = useData<any[]>("/invoices");
  const parties = useData<any[]>("/parties");
  const [tab, setTab] = useState<"receivable" | "payable" | "contacts">("receivable");
  const [dialog, setDialog] = useState<{ kind: "invoice" | "pay" | "party"; item?: any } | null>(null);
  const [failed, setFailed] = useState("");
  if (!invoices.data || !parties.data) return <Loading error={invoices.error || parties.error} />;
  const refresh = () => { setDialog(null); setFailed(""); invoices.reload(); parties.reload(); };
  const remove = (path: string, what: string) => confirmDelete(what) && api(path, "DELETE").then(refresh).catch((e) => setFailed(e.message));
  const list = invoices.data.filter((i) => i.kind === tab);
  const open = invoices.data.filter((i) => i.outstanding > 0);
  const sum = (items: any[]) => money(items.reduce((s, i) => s + i.outstanding, 0));
  const kind = tab === "payable" ? "payable" : "receivable";
  const partyKind = kind === "payable" ? "supplier" : "customer";
  const it = dialog?.item;
  return (
    <Page title="Invoices" sub="Track what you are owed and what you owe. CashPilot records payments but never makes them." actions={<>
      <button className="btn btn-ghost" onClick={() => setDialog({ kind: "party" })}>+ Contact</button>
      {tab !== "contacts" && <button className="btn btn-primary" onClick={() => setDialog({ kind: "invoice" })}>+ {kind === "payable" ? "Supplier bill" : "Customer invoice"}</button>}</>}>
      {failed && <Notice tone="bad">{failed}</Notice>}
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="To receive" value={sum(open.filter((i) => i.kind === "receivable"))} />
        <Stat label="To pay" value={sum(open.filter((i) => i.kind === "payable"))} />
        <Stat label="Overdue" value={sum(open.filter((i) => i.status === "overdue"))} tone="text-rose-700" />
      </div>
      <div className="flex gap-2">{([["receivable", "Customer invoices"], ["payable", "Supplier bills"], ["contacts", "Contacts"]] as const).map(([k, label]) =>
        <button key={k} className={"btn " + (tab === k ? "btn-primary" : "btn-ghost")} onClick={() => setTab(k)}>{label}</button>)}</div>
      <Card>
        {tab === "contacts" ? (!parties.data.length ? <Empty>No customers or suppliers yet.</Empty> : <table className="table"><tbody>{parties.data.map((p) => (
          <tr key={p.id}><td><b>{p.name}</b><br /><span className="text-xs capitalize text-mute">{p.kind} {p.phone && "· " + p.phone} {p.email && "· " + p.email}</span></td>
            <td className="text-right"><button className="link mr-3" onClick={() => setDialog({ kind: "party", item: p })}>Edit</button><button className="link !text-rose-600" onClick={() => remove(`/parties/${p.id}`, p.name)}>Delete</button></td></tr>))}</tbody></table>)
          : !list.length ? <Empty>Nothing here yet. Add a contact first, then an invoice.</Empty> :
          <div className="overflow-x-auto"><table className="table stack"><thead><tr><th>Invoice</th><th>Due</th><th className="hidden sm:table-cell">Status</th><th className="!text-right">Outstanding</th><th /></tr></thead><tbody>
            {list.map((i) => <tr key={i.id}><td><b>{i.party_name}</b><br /><span className="text-xs text-mute">{i.number} · {money(i.amount)}</span><span className={"ml-1 rounded-full px-2 text-xs font-bold capitalize sm:hidden " + STATUS[i.status]}>{i.status}</span></td>
              <td className="whitespace-nowrap">{day(i.due_date)}{i.expected_date && <><br /><span className="text-xs text-mute">expected {day(i.expected_date)}</span></>}</td>
              <td className="hidden sm:table-cell"><span className={"rounded-full px-2 py-0.5 text-xs font-bold capitalize " + STATUS[i.status]}>{i.status}</span></td>
              <td className="num text-right font-bold">{money(i.outstanding)}</td>
              <td className="text-right sm:whitespace-nowrap">{i.outstanding > 0 && <button className="link mr-3" onClick={() => setDialog({ kind: "pay", item: i })}>Record payment</button>}
                <button className="link mr-3" onClick={() => setDialog({ kind: "invoice", item: i })}>Edit</button>
                <button className="link !text-rose-600" onClick={() => remove(`/invoices/${i.id}`, `${i.number} and its recorded payments`)}>Delete</button></td></tr>)}
          </tbody></table></div>}
      </Card>
      {dialog?.kind === "party" && <Modal title={it ? "Edit contact" : "New contact"} onClose={() => setDialog(null)}>
        <Form submit="Save" initial={it ? { name: it.name, kind: it.kind, phone: it.phone, email: it.email } : { kind: partyKind }}
          fields={[{ name: "name", label: "Name" }, { name: "kind", label: "Type", options: [["customer", "Customer"], ["supplier", "Supplier"]] }, { name: "phone", label: "Phone", optional: true }, { name: "email", label: "Email", type: "email", optional: true }]}
          onSubmit={async (v) => { await api(it ? `/parties/${it.id}` : "/parties", it ? "PUT" : "POST", v); refresh(); }} /></Modal>}
      {dialog?.kind === "invoice" && <Modal title={it ? "Edit invoice" : "New invoice"} onClose={() => setDialog(null)}>
        {!parties.data.some((p) => p.kind === partyKind) ? <Notice>Add a {partyKind} contact first.</Notice> :
          <Form submit="Save" initial={it ? { party_id: String(it.party_id), number: it.number, amount: String(it.amount / 100), issue_date: it.issue_date, due_date: it.due_date, expected_date: it.expected_date ?? "", notes: it.notes } : { issue_date: today() }}
            fields={[{ name: "party_id", label: partyKind === "supplier" ? "Supplier" : "Customer", options: parties.data.filter((p) => p.kind === partyKind).map((p) => [String(p.id), p.name]) },
              { name: "number", label: "Invoice number" }, { name: "amount", label: "Amount (₹)", type: "number", min: "0.01" }, { name: "issue_date", label: "Issue date", type: "date" }, { name: "due_date", label: "Due date", type: "date" },
              { name: "expected_date", label: "Expected payment date (optional, used by forecast)", type: "date", optional: true }, { name: "notes", label: "Notes", optional: true }]}
            onSubmit={async (v) => { await api(it ? `/invoices/${it.id}` : "/invoices", it ? "PUT" : "POST", { ...v, kind, party_id: Number(v.party_id), amount: toPaise(v.amount), expected_date: v.expected_date || null }); refresh(); }} />}</Modal>}
      {dialog?.kind === "pay" && <Modal title={`Record payment · ${it.number}`} onClose={() => setDialog(null)}>
        <p className="mb-3 text-sm text-mute">Only record money already {it.kind === "payable" ? "paid" : "received"}. It is added to your transactions.</p>
        <Form submit="Record payment" initial={{ amount: String(it.outstanding / 100), date: today() }}
          fields={[{ name: "amount", label: "Amount (₹)", type: "number", min: "0.01" }, { name: "date", label: "Date", type: "date" }]}
          onSubmit={async (v) => { await api(`/invoices/${it.id}/payments`, "POST", { date: v.date, amount: toPaise(v.amount) }); refresh(); }} /></Modal>}
    </Page>
  );
}
