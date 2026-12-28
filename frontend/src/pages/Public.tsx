import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, Form, Notice } from "../lib";
import { Logo } from "../App";

function useDemo() {
  const nav = useNavigate();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const start = async () => {
    setBusy(true); setError("");
    try { await api("/auth/demo", "POST"); nav("/dashboard"); }
    catch (e) { setError((e as Error).message); setBusy(false); }
  };
  return { start, busy, error };
}

const FEATURES = [
  ["30-day forecast", "Day-by-day balance from your sales, bills, rent and salaries. Every number can be traced."],
  ["Shortage warnings", "See the date cash is projected to run short, while there is still time to act."],
  ["What-if simulator", "Delay a supplier, chase a customer or buy stock, and compare before you decide."],
  ["AI advisor", "Plain-language answers from Gemini, grounded in figures the app calculated."],
  ["Invoices and dues", "Know who owes you, whom you owe, and what is overdue."],
  ["CSV import", "Bring in statements with column mapping, preview and duplicate checks."],
];

export function Landing() {
  const demo = useDemo();
  return (
    <div className="soft-grad min-h-screen">
      <header className="mx-auto flex max-w-6xl items-center justify-between p-5">
        <Logo />
        <div className="flex gap-2"><Link className="btn btn-ghost" to="/login">Sign in</Link><Link className="btn btn-primary hidden sm:inline-flex" to="/register">Create account</Link></div>
      </header>
      <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-10 lg:grid-cols-2 lg:py-20">
        <div className="rise">
          <p className="mb-4 inline-block rounded-full bg-white px-3 py-1 text-xs font-bold text-brand shadow-sm">For shop owners and small businesses</p>
          <h1 className="text-5xl font-semibold leading-[1.05] sm:text-6xl">Know your cash <em className="bg-gradient-to-r from-brand to-sky-500 bg-clip-text text-transparent">before</em> it runs out.</h1>
          <p className="mt-5 max-w-md text-lg text-mute">CashPilot turns your sales, expenses and invoices into a clear view of the next 30 days.</p>
          <div className="mt-7 flex flex-wrap gap-3">
            <button className="btn btn-primary !px-6 !py-3" onClick={demo.start} disabled={demo.busy}>{demo.busy ? "Preparing demo…" : "Try the live demo"}</button>
            <Link className="btn btn-ghost !px-6 !py-3" to="/register">Use my own numbers</Link>
          </div>
          <p className="mt-3 text-xs text-mute">The demo uses clearly labelled synthetic data. CashPilot never moves money.</p>
          {demo.error && <div className="mt-3"><Notice tone="bad">{demo.error}</Notice></div>}
        </div>
        <div className="rise relative" style={{ animationDelay: ".15s" }} aria-label="Illustration of a cash forecast">
          <div className="hero-grad rotate-1 rounded-[32px] p-6 text-white shadow-2xl shadow-brand/30">
            <p className="text-xs font-semibold opacity-75">Illustration · projected balance</p>
            <p className="mt-1 font-display text-4xl">30 days ahead</p>
            <svg viewBox="0 0 400 160" className="mt-6 w-full">
              <path d="M0 50 C50 30 80 70 130 62 S210 40 250 118 S330 130 400 70 V160 H0Z" fill="white" opacity=".14" />
              <path d="M0 50 C50 30 80 70 130 62 S210 40 250 118 S330 130 400 70" fill="none" stroke="white" strokeWidth="4" strokeLinecap="round" />
              <line x1="0" x2="400" y1="108" y2="108" stroke="#ffd6e0" strokeDasharray="6 6" />
              <circle cx="262" cy="124" r="7" fill="#ffd6e0" />
            </svg>
          </div>
          <div className="card absolute -bottom-8 left-2 -rotate-2 !p-4 sm:-left-6">
            <p className="text-xs font-bold text-rose-600">⚠ Shortage ahead</p>
            <p className="text-sm font-semibold">Supplier bill lands before customer payment</p>
          </div>
        </div>
      </section>
      <section className="mx-auto grid max-w-6xl gap-4 px-5 py-16 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(([title, text]) => <div key={title} className="card transition hover:-translate-y-1"><h3 className="font-bold">{title}</h3><p className="mt-2 text-sm text-mute">{text}</p></div>)}
      </section>
      <footer className="pb-8 text-center text-xs text-mute">CashPilot AI gives planning estimates, not financial, tax or credit advice.</footer>
    </div>
  );
}

export function Auth({ mode }: { mode: "login" | "register" }) {
  const nav = useNavigate();
  const demo = useDemo();
  const register = mode === "register";
  return (
    <div className="soft-grad grid min-h-screen place-items-center p-4">
      <div className="card rise w-full max-w-md !p-8" key={mode}>
        <Link to="/"><Logo /></Link>
        <h1 className="mb-5 mt-6 text-2xl font-semibold">{register ? "Create your account" : "Welcome back"}</h1>
        <Form submit={register ? "Create account" : "Sign in"} initial={{}}
          fields={[...(register ? [{ name: "name", label: "Your name" }, { name: "business_name", label: "Business name", optional: true }] : []),
            { name: "email", label: "Email", type: "email" }, { name: "password", label: "Password (8+ characters)", type: "password" }]}
          onSubmit={async (v) => { await api(`/auth/${mode}`, "POST", v); nav(register ? "/settings" : "/dashboard"); }} />
        <p className="mt-4 text-center text-sm text-mute">
          {register ? "Have an account? " : "New here? "}<Link className="link" to={register ? "/login" : "/register"}>{register ? "Sign in" : "Create one"}</Link>
          {" · "}<button className="link" onClick={demo.start} disabled={demo.busy}>Try the demo</button>
        </p>
        {demo.error && <Notice tone="bad">{demo.error}</Notice>}
      </div>
    </div>
  );
}
