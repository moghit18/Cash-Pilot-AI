import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { api, Loading, useData } from "./lib";
import { Landing, Auth } from "./pages/Public";
import { Dashboard, Forecast, Analytics } from "./pages/Insights";
import { Transactions, Invoices } from "./pages/Records";
import { Advisor, Simulator, Reports, SettingsPage } from "./pages/Tools";

const NAV = [["/dashboard", "Dashboard", "◧"], ["/forecast", "Forecast", "↗"], ["/transactions", "Transactions", "⇄"],
  ["/analytics", "Expenses", "◔"], ["/invoices", "Invoices", "▤"], ["/advisor", "AI Advisor", "✦"],
  ["/simulator", "What-if", "⌁"], ["/reports", "Reports", "≡"], ["/settings", "Settings", "⚙"]];

export const Logo = () => (
  <span className="flex items-center gap-2 font-display text-xl font-semibold">
    <span className="hero-grad grid h-8 w-8 place-items-center rounded-xl text-sm text-white">₹</span>CashPilot
  </span>
);

function Shell() {
  const { data: me, error, reload } = useData("/me");
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => { setOpen(false); scrollTo(0, 0); reload(); }, [pathname, reload]);
  if (error) return <Navigate to="/login" replace />;
  if (!me) return <div className="p-8"><Loading /></div>;
  return (
    <div className="min-h-screen lg:flex">
      <div className="no-print sticky top-0 z-40 flex items-center justify-between border-b border-line bg-white px-4 py-3 lg:hidden">
        <Logo /><button className="btn btn-ghost" aria-expanded={open} onClick={() => setOpen(!open)}>Menu</button>
      </div>
      <aside className={(open ? "block" : "hidden") + " no-print z-30 w-full border-r border-line bg-white p-4 lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-60 lg:flex-col"}>
        <div className="mb-6 hidden px-2 lg:block"><Logo /></div>
        <nav className="space-y-1">
          {NAV.map(([to, label, icon]) => (
            <NavLink key={to} to={to} className={({ isActive }) => "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition " + (isActive ? "bg-lav text-brand-deep" : "text-mute hover:bg-canvas")}>
              <span aria-hidden className="w-4 text-center">{icon}</span>{label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-6 rounded-2xl bg-canvas p-3 text-sm lg:mt-auto">
          <p className="truncate font-bold">{me.business_name || me.name}</p>
          <button className="link" onClick={async () => { await api("/auth/logout", "POST"); nav("/"); }}>Sign out</button>
        </div>
      </aside>
      <main className="mx-auto w-full min-w-0 max-w-6xl p-4 sm:p-8">
        {me.has_demo_data && <div className="mb-4 rounded-xl bg-amber-100 px-3 py-2 text-xs font-bold text-amber-900">SYNTHETIC DEMO DATA · These figures are invented for demonstration, not from a real business.</div>}
        <Routes>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/forecast" element={<Forecast />} />
          <Route path="/transactions" element={<Transactions />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/invoices" element={<Invoices />} />
          <Route path="/advisor" element={<Advisor configured={me.ai_configured} />} />
          <Route path="/simulator" element={<Simulator />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Auth mode="login" />} />
      <Route path="/register" element={<Auth mode="register" />} />
      <Route path="*" element={<Shell />} />
    </Routes>
  );
}
