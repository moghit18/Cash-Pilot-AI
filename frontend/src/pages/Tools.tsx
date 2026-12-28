import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CategoryBars, CompareChart } from "../charts";
import { api, apiUrl, Card, day, Empty, Form, Loading, money, Notice, Page, Stat, toPaise, useData } from "../lib";

const PROMPTS = ["Explain my cash flow for the next 30 days", "Will I run short of cash, and why?", "Any unusual expenses?", "Summarise this month"];

export function Advisor({ configured }: { configured: boolean }) {
  const [chat, setChat] = useState<any[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const send = async (question: string) => {
    if (!question.trim() || busy) return;
    const history = chat.map((m) => ({ role: m.role, text: m.text.slice(0, 3000) })).slice(-6);
    setChat((c) => [...c, { role: "user", text: question }]); setText(""); setBusy(true); setError("");
    try {
      const r = await api("/advisor", "POST", { question, history });
      setChat((c) => [...c, { role: "model", text: r.answer, ...r }]);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Page title="AI financial advisor" sub="Answers are based on figures CashPilot calculated from your records.">
      {!configured && <Notice tone="warn"><b>Gemini is not connected.</b> You will get a calculated summary. Set GEMINI_API_KEY on the server to enable questions.</Notice>}
      {configured && <Notice>Your question and a summary of your figures, including customer and supplier names, are sent to Google Gemini.</Notice>}
      <Card>
        <div className="min-h-64 space-y-3" aria-live="polite">
          {!chat.length && <Empty><p className="mb-3">Ask about your money.</p><div className="flex flex-wrap justify-center gap-2">{PROMPTS.map((p) => <button key={p} className="btn btn-ghost" onClick={() => send(p)}>{p}</button>)}</div></Empty>}
          {chat.map((m, i) => m.role === "user"
            ? <div key={i} className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-brand px-4 py-2.5 text-sm text-white">{m.text}</div>
            : <div key={i} className="rise max-w-[92%] rounded-2xl rounded-bl-sm bg-canvas p-4 text-sm">
                <p className="mb-2 text-xs font-bold text-brand">{m.source === "gemini" ? "✦ Gemini" : "Calculated summary"}</p>
                {m.notice && <p className="mb-2 text-xs text-amber-800">{m.notice}</p>}
                <p className="whitespace-pre-wrap">{m.text}</p>
                {m.unverified?.length > 0 && <div className="mt-2"><Notice tone="warn">Check these figures, which were not found in your data: {m.unverified.join(", ")}</Notice></div>}
              </div>)}
          {busy && <p className="animate-pulse text-sm text-mute">Looking at your numbers…</p>}
          {error && <Notice tone="bad">{error}</Notice>}
        </div>
        <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(text); }}>
          <input className="input" aria-label="Question" placeholder="e.g. Can I afford new stock next week?" maxLength={600} value={text} onChange={(e) => setText(e.target.value)} />
          <button className="btn btn-primary" disabled={busy || !text.trim()}>Ask</button>
        </form>
        <p className="mt-2 text-xs text-mute">Guidance only. Forecasts are estimates and outcomes are not guaranteed.</p>
      </Card>
    </Page>
  );
}

const START = { sales: 0, expense: 0, supplier: 0, customer: 0, dates: {} as Record<number, string>, purchase: "", purchaseDate: "" };

export function Simulator() {
  const invoices = useData<any[]>("/invoices");
  const [s, setS] = useState(START);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    const timer = setTimeout(() => {
      api("/simulate", "POST", {
        sales_change_pct: s.sales, expense_change_pct: s.expense, supplier_delay_days: s.supplier, customer_delay_days: s.customer,
        invoice_dates: Object.fromEntries(Object.entries(s.dates).filter(([, v]) => v)),
        purchases: Number(s.purchase) > 0 && s.purchaseDate ? [{ amount: toPaise(s.purchase), date: s.purchaseDate }] : [],
      }).then((r) => { if (current) { setResult(r); setError(""); } }).catch((e) => current && setError(e.message));
    }, 250);
    return () => { current = false; clearTimeout(timer); };
  }, [s]);
  if (!result) return <Loading error={error} />;
  const { baseline, simulated } = result;
  const slider = (key: "sales" | "expense" | "supplier" | "customer", label: string, min: number, max: number, unit: string) => (
    <label className="block text-sm font-semibold">{label}<span className="float-right font-bold text-brand">{s[key] > 0 ? "+" : ""}{s[key]}{unit}</span>
      <input type="range" className="mt-1 w-full accent-brand" min={min} max={max} value={s[key]} onChange={(e) => setS({ ...s, [key]: Number(e.target.value) })} /></label>
  );
  const open = (invoices.data ?? []).filter((i) => i.outstanding > 0);
  return (
    <Page title="What-if simulator" sub="Test a decision before you make it. Nothing here changes your records." actions={<button className="btn btn-ghost" onClick={() => setS(START)}>Reset</button>}>
      {error && <Notice tone="bad">{error}</Notice>}
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <Card title="Change the plan" className="space-y-4">
          <div className="space-y-4">
            {slider("sales", "Daily sales", -50, 50, "%")}
            {slider("expense", "Operating expenses", -50, 50, "%")}
            {slider("supplier", "Pay suppliers later", -10, 30, " days")}
            {slider("customer", "Customers pay later", -10, 30, " days")}
            <div><p className="text-sm font-semibold">Upcoming purchase</p>
              <div className="mt-1 grid grid-cols-2 gap-2">
                <input className="input" type="number" min="0" placeholder="₹ amount" aria-label="Purchase amount" value={s.purchase} onChange={(e) => setS({ ...s, purchase: e.target.value })} />
                <input className="input" type="date" aria-label="Purchase date" value={s.purchaseDate} min={baseline.daily[0].date} max={baseline.daily[29].date} onChange={(e) => setS({ ...s, purchaseDate: e.target.value })} /></div></div>
            {open.length > 0 && <details><summary className="link">Set a date for one invoice</summary>{open.map((i) => (
              <label key={i.id} className="mt-2 block text-xs font-semibold text-mute">{i.kind === "payable" ? "Pay" : "Collect from"} {i.party_name} · {money(i.outstanding)} (due {day(i.due_date)})
                <input className="input mt-1" type="date" min={baseline.daily[0].date} value={s.dates[i.id] ?? ""} onChange={(e) => setS({ ...s, dates: { ...s.dates, [i.id]: e.target.value } })} /></label>))}</details>}
          </div>
        </Card>
        <div className="min-w-0 space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Stat label="Balance in 30 days" value={money(simulated.closing_balance, true)} hint={`was ${money(baseline.closing_balance, true)}`} />
            <Stat label="Change" value={(result.difference > 0 ? "+" : "") + money(result.difference, true)} tone={result.difference < 0 ? "text-rose-700" : "text-emerald-700"} />
            <Stat label="Lowest point" value={money(simulated.min_balance, true)} hint={`${day(simulated.min_balance_date)} · was ${money(baseline.min_balance, true)}`} tone={simulated.min_balance < 0 ? "text-rose-700" : ""} />
          </div>
          {result.shortage_dates.length
            ? <Notice tone="bad"><b>Short on {result.shortage_dates.length} day(s):</b> {result.shortage_dates.slice(0, 8).map(day).join(", ")}{result.shortage_dates.length > 8 && "…"}</Notice>
            : <Notice tone="good">No shortage in this scenario.{baseline.shortage_date && ` The original plan runs short on ${day(baseline.shortage_date)}.`}</Notice>}
          <Card title="Original vs simulated"><CompareChart base={baseline.daily} sim={simulated.daily} /></Card>
          <p className="text-xs text-mute">A payment moved past day 30 leaves this window but is still owed.</p>
        </div>
      </div>
    </Page>
  );
}

export function Reports() {
  const now = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
  const [range, setRange] = useState({ start: now.slice(0, 8) + "01", end: now });
  const { data: r, error } = useData(`/report?start=${range.start}&end=${range.end}`);
  return (
    <Page title="Financial reports" sub="Cash received and paid in a period. This is not an audited or tax statement." actions={<>
      <a className="btn btn-ghost" href={apiUrl(`/transactions/export?start=${range.start}&end=${range.end}`)}>Download CSV</a>
      <button className="btn btn-primary" onClick={() => print()}>Print / Save PDF</button></>}>
      <div className="flex flex-wrap gap-2">{(["start", "end"] as const).map((k) => <label key={k} className="text-xs font-bold capitalize text-mute">{k}<input className="input mt-1" type="date" value={range[k]} onChange={(e) => e.target.value && setRange({ ...range, [k]: e.target.value })} /></label>)}</div>
      {error ? <Notice tone="bad">{error}</Notice> : !r ? <Loading /> : <>
        <p className="text-sm font-semibold">{day(range.start)} {range.start.slice(0, 4)} to {day(range.end)} {range.end.slice(0, 4)} · {r.count} transactions</p>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Stat label="Opening cash" value={r.opening === null ? "—" : money(r.opening)} />
          <Stat label="Money in" value={money(r.total_income)} />
          <Stat label="Money out" value={money(r.total_expense)} />
          <Stat label="Net cash flow" value={money(r.net)} tone={r.net < 0 ? "text-rose-700" : "text-emerald-700"} />
          <Stat label="Closing cash" value={r.closing === null ? "—" : money(r.closing)} />
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <Card title="Income by category">{r.income.length ? <CategoryBars items={r.income} /> : <Empty>No income.</Empty>}</Card>
          <Card title="Expenses by category">{r.expense.length ? <CategoryBars items={r.expense} /> : <Empty>No expenses.</Empty>}</Card>
        </div></>}
    </Page>
  );
}

export function SettingsPage() {
  const { data: me, error, reload } = useData("/me");
  const [msg, setMsg] = useState("");
  const nav = useNavigate();
  if (!me) return <Loading error={error} />;
  const rupees = (v: number | null) => (v === null ? "" : String(v / 100));
  return (
    <Page title="Settings" sub="Your business details and forecast inputs.">
      {msg && <Notice tone="good">{msg}</Notice>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Business and forecast">
          <Form key={JSON.stringify(me)} submit="Save settings"
            initial={{ name: me.name, business_name: me.business_name, opening_balance: rupees(me.opening_balance), opening_date: me.opening_date, alert_threshold: rupees(me.alert_threshold), daily_sales_override: rupees(me.daily_sales_override) }}
            fields={[{ name: "name", label: "Your name" }, { name: "business_name", label: "Business name", optional: true },
              { name: "opening_balance", label: "Opening cash balance (₹), before that day's transactions", type: "number" }, { name: "opening_date", label: "Opening balance date", type: "date" },
              { name: "alert_threshold", label: "Warn me when cash falls below (₹)", type: "number", min: "0" },
              { name: "daily_sales_override", label: "Expected daily sales (₹). Leave blank to use your history", type: "number", min: "0", optional: true }]}
            onSubmit={async (v) => {
              await api("/settings", "PUT", { ...v, opening_balance: toPaise(v.opening_balance), alert_threshold: toPaise(v.alert_threshold), daily_sales_override: v.daily_sales_override === "" ? null : toPaise(v.daily_sales_override) });
              setMsg("Settings saved."); reload();
            }} />
        </Card>
        <div className="space-y-4">
          <Card title="Demo data">
            <p className="mb-3 text-sm text-mute">Synthetic records for trying features. Loading works only on an empty account. Removing also resets the opening balance and safety level.</p>
            {me.has_demo_data
              ? <button className="btn btn-danger" onClick={() => confirm("Remove all demo data and reset the opening balance?") && api("/demo", "DELETE").then(() => nav("/dashboard"))}>Remove demo data</button>
              : <button className="btn btn-ghost" onClick={() => api("/demo/load", "POST").then(() => nav("/dashboard")).catch((e) => setMsg(e.message))}>Load demo data</button>}
          </Card>
          <Card title="AI and currency">
            <p className="text-sm">Gemini advisor: <b>{me.ai_configured ? "connected" : "not configured"}</b></p>
            <p className="mt-1 text-sm">Currency: <b>INR (₹)</b></p>
            <p className="mt-2 text-xs text-mute">The API key is set on the server and is never sent to your browser.</p>
          </Card>
        </div>
      </div>
    </Page>
  );
}
