import { useState } from "react";
import { Link } from "react-router-dom";
import { CategoryBars, ForecastChart, HistoryChart, TrendChart } from "../charts";
import { api, Card, CATEGORIES, confirmDelete, day, Empty, Form, Loading, Modal, money, Notice, Page, Stat, toPaise, useData } from "../lib";

function ShortageAlert({ f }: { f: any }) {
  if (f.shortage_date) return <Notice tone="bad"><b>Cash shortage predicted on {day(f.shortage_date)}.</b> Lowest point {money(f.min_balance)} on {day(f.min_balance_date)}. <Link className="link" to="/simulator">Try fixes in What-if →</Link></Notice>;
  if (f.below_threshold_date) return <Notice tone="warn"><b>Cash drops below your safety level on {day(f.below_threshold_date)}.</b> Lowest point {money(f.min_balance)}.</Notice>;
  if (f.low_case_shortage_date) return <Notice tone="warn">No shortage expected, but with 15% lower sales cash would run out on {day(f.low_case_shortage_date)}.</Notice>;
  return <Notice tone="good">No shortage projected in the next 30 days, based on the assumptions below the forecast.</Notice>;
}

export function Dashboard() {
  const { data: o, error, reload } = useData("/overview");
  const [failed, setFailed] = useState("");
  if (!o) return <Loading error={error} />;
  if (!o.has_data) return (
    <Page title="Welcome to CashPilot" sub="Add your opening balance and a few records to see your forecast.">
      {failed && <Notice tone="bad">{failed}</Notice>}
      <Card><div className="flex flex-wrap gap-2">
        <Link className="btn btn-primary" to="/settings">1. Set opening balance</Link>
        <Link className="btn btn-ghost" to="/transactions">2. Add or import transactions</Link>
        <button className="btn btn-ghost" onClick={() => api("/demo/load", "POST").then(() => location.reload()).catch((e) => setFailed(e.message))}>Load synthetic demo data</button>
      </div></Card>
    </Page>
  );
  const f = o.forecast, h = o.health;
  return (
    <Page title="Your cash, at a glance" sub="Calculated from your records, in Indian rupees." actions={<button className="btn btn-ghost" onClick={reload}>Refresh</button>}>
      <ShortageAlert f={f} />
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="hero-grad rounded-3xl p-6 text-white shadow-xl shadow-brand/25 lg:col-span-2">
          <p className="text-sm font-semibold opacity-80">Current cash balance</p>
          <p className="num mt-1 font-display text-5xl">{money(o.balance)}</p>
          <div className="mt-6 grid grid-cols-3 gap-3 text-sm">
            {[["In 30 days", money(f.closing_balance, true)], ["Expected in", money(f.total_inflow, true)], ["Expected out", money(f.total_outflow, true)]].map(([l, v]) =>
              <div key={l} className="rounded-2xl bg-white/15 p-3"><p className="text-xs opacity-80">{l}</p><p className="num text-lg font-bold">{v}</p></div>)}
          </div>
        </div>
        <Card title="Financial health" aside="Not a credit rating">
          {h.score === null ? <Empty>{h.label}</Empty> : <>
            <p className="font-display text-5xl text-brand">{h.score}<span className="text-lg text-mute">/100 · {h.label}</span></p>
            <ul className="mt-3 space-y-2">{h.factors.map((x: any) => (
              <li key={x.key}><details>
                <summary className="cursor-pointer text-xs font-semibold">{x.label} <span className="float-right text-mute">{x.points}/{x.max}</span>
                  <span className="mt-1 block h-1.5 rounded-full bg-lav"><span className="block h-1.5 rounded-full bg-brand" style={{ width: `${(100 * x.points) / x.max}%` }} /></span></summary>
                <p className="mt-1 text-xs text-mute">{x.detail}</p>
              </details></li>))}</ul>
          </>}
        </Card>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Total income" value={money(o.total_income, true)} hint="All records" />
        <Stat label="Total expenses" value={money(o.total_expenses, true)} hint="All records" />
        <Stat label="Revenue this month" value={money(o.monthly_revenue, true)} />
        <Stat label="Receivables" value={money(o.receivables, true)} hint="Owed to you" tone="text-emerald-700" />
        <Stat label="Payables" value={money(o.payables, true)} hint="You owe" tone="text-rose-700" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="30-day forecast" aside={<Link className="link" to="/forecast">Details</Link>}><ForecastChart data={f.daily} height={250} /></Card>
        <Card title="Income and expenses" aside="Last 6 months"><TrendChart data={o.monthly} /></Card>
        <Card title="Cash balance" aside="Recent history"><HistoryChart data={o.history} /></Card>
        <Card title="Due within 14 days" aside={<Link className="link" to="/invoices">Invoices</Link>}>
          {o.reminders.length === 0 ? <Empty>Nothing due soon.</Empty> : <ul className="divide-y divide-line">{o.reminders.map((i: any) => (
            <li key={i.id} className="flex justify-between gap-3 py-2.5 text-sm">
              <span><b>{i.party_name}</b><br /><span className={i.status === "overdue" ? "text-rose-600" : "text-mute"}>{i.kind === "payable" ? "You pay" : "You receive"} · {i.status === "overdue" ? "overdue since" : "due"} {day(i.due_date)}</span></span>
              <span className="num font-bold">{money(i.outstanding)}</span></li>))}</ul>}
        </Card>
      </div>
    </Page>
  );
}

export function Forecast() {
  const overview = useData("/overview");
  const items = useData<any[]>("/scheduled");
  const [edit, setEdit] = useState<any>(null);
  const [failed, setFailed] = useState("");
  if (!overview.data) return <Loading error={overview.error} />;
  const f = overview.data.forecast;
  const refresh = () => { setEdit(null); setFailed(""); overview.reload(); items.reload(); };
  const act = (p: Promise<unknown>) => p.then(refresh).catch((e) => setFailed(e.message));
  return (
    <Page title="Cash flow forecast" sub={`Next 30 days · ${f.confidence} confidence`} actions={<button className="btn btn-primary" onClick={() => setEdit({})}>+ Scheduled item</button>}>
      <ShortageAlert f={f} />
      {failed && <Notice tone="bad">{failed}</Notice>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Opening balance" value={money(f.opening_balance)} />
        <Stat label="Lowest projected" value={money(f.min_balance)} hint={day(f.min_balance_date)} tone={f.min_balance < 0 ? "text-rose-700" : ""} />
        <Stat label="Shortfall to cover" value={money(f.shortage_amount)} />
        <Stat label="Closing balance" value={money(f.closing_balance)} />
      </div>
      <Card title="Daily projected balance" aside="Red line marks zero"><ForecastChart data={f.daily} height={320} /></Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Weekly cash flow"><div className="overflow-x-auto"><table className="table num"><thead><tr><th>Week</th><th>In</th><th>Out</th><th>Closing</th></tr></thead><tbody>
          {f.weekly.map((w: any) => <tr key={w.start}><td>{day(w.start)} – {day(w.end)}</td><td>{money(w.inflow, true)}</td><td>{money(w.outflow, true)}</td><td className={w.closing < 0 ? "font-bold text-rose-700" : "font-bold"}>{money(w.closing, true)}</td></tr>)}
        </tbody></table></div></Card>
        <Card title="Assumptions and uncertainty">
          <ul className="list-disc space-y-1.5 pl-4 text-sm text-mute">{f.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul>
          <p className="mt-3 text-sm font-semibold">Daily sales {money(f.rates.daily_sales)} · typical daily expenses {money(f.rates.daily_expense)}</p>
        </Card>
      </div>
      <Card title="Recurring and expected money" aside="Rent, salaries, subscriptions, one-off expectations">
        {!items.data?.length ? <Empty>Nothing scheduled yet. Add rent and salaries so the forecast includes them.</Empty> :
          <div className="overflow-x-auto"><table className="table"><tbody>{items.data.map((s) => (
            <tr key={s.id}><td><b>{s.name}</b><br /><span className="text-xs text-mute">{s.frequency} · next {day(s.next_date)}</span></td>
              <td className={"num text-right font-bold " + (s.type === "income" ? "text-emerald-700" : "")}>{s.type === "income" ? "+" : "−"}{money(s.amount)}</td>
              <td className="whitespace-nowrap text-right">
                <button className="link mr-3" onClick={() => confirm(`Record "${s.name}" as ${s.type === "income" ? "received" : "paid"}? This adds a transaction.`) && act(api(`/scheduled/${s.id}/record`, "POST"))}>Record</button>
                <button className="link mr-3" onClick={() => setEdit(s)}>Edit</button>
                <button className="link !text-rose-600" onClick={() => confirmDelete(s.name) && act(api(`/scheduled/${s.id}`, "DELETE"))}>Delete</button></td></tr>))}</tbody></table></div>}
      </Card>
      <Card title="Day-by-day calculation">
        <details><summary className="link">Show all 30 days and what makes up each</summary>
          <div className="mt-2 overflow-x-auto"><table className="table num"><thead><tr><th>Date</th><th>Items</th><th>In</th><th>Out</th><th>Balance</th></tr></thead><tbody>
            {f.daily.map((r: any) => <tr key={r.date}><td>{day(r.date)}</td><td className="text-xs text-mute">{r.items.map((i: any) => `${i.label} ${money(i.amount)}`).join(" · ")}</td><td>{money(r.inflow)}</td><td>{money(r.outflow)}</td><td className="font-bold">{money(r.balance)}</td></tr>)}
          </tbody></table></div></details>
      </Card>
      {edit && <Modal title={edit.id ? "Edit scheduled item" : "New scheduled item"} onClose={() => setEdit(null)}>
        <Form submit="Save" initial={edit.id ? { name: edit.name, type: edit.type, amount: String(edit.amount / 100), category: edit.category, frequency: edit.frequency, next_date: edit.next_date } : { type: "expense", frequency: "monthly" }}
          fields={[{ name: "name", label: "Name" }, { name: "type", label: "Type", options: [["expense", "Money out"], ["income", "Money in"]] },
            { name: "amount", label: "Amount (₹)", type: "number", min: "0.01" }, { name: "category", label: "Category", suggestions: CATEGORIES },
            { name: "frequency", label: "Repeats", options: [["monthly", "Monthly"], ["weekly", "Weekly"], ["once", "Once"]] }, { name: "next_date", label: "Next date", type: "date" }]}
          onSubmit={async (v) => { await api(edit.id ? `/scheduled/${edit.id}` : "/scheduled", edit.id ? "PUT" : "POST", { ...v, amount: toPaise(v.amount) }); refresh(); }} />
      </Modal>}
    </Page>
  );
}

export function Analytics() {
  const { data: o, error } = useData("/overview");
  if (!o) return <Loading error={error} />;
  const spent = o.categories.reduce((s: number, c: any) => s + c.amount, 0);
  return (
    <Page title="Expense analytics" sub="Where the money went over the last 30 days.">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Stat label="Spent in 30 days" value={money(spent)} />
        <Stat label="Largest category" value={o.categories[0]?.category ?? "—"} hint={o.categories[0] ? money(o.categories[0].amount) : ""} />
        <Stat label="Unusual expenses" value={String(o.unusual.length)} hint="Far above the usual for their category" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="By category">{o.categories.length ? <CategoryBars items={o.categories} /> : <Empty>No expenses yet.</Empty>}</Card>
        <Card title="Monthly trend"><TrendChart data={o.monthly} /></Card>
      </div>
      <Card title="Unusual expenses" aside="More than 2× the median and well outside the normal spread">
        {!o.unusual.length ? <Empty>Nothing unusual found. A category needs at least 5 earlier entries to be checked.</Empty> :
          <ul className="divide-y divide-line">{o.unusual.map((u: any) => <li key={u.id} className="flex justify-between gap-3 py-3 text-sm">
            <span><b>{u.description || u.category}</b><br /><span className="text-mute">{day(u.date)} · {u.category} · usually about {money(u.typical)}</span></span>
            <span className="num text-right font-bold">{money(u.amount)}<br /><span className="text-xs text-rose-600">{u.multiple}× usual</span></span></li>)}</ul>}
      </Card>
    </Page>
  );
}
