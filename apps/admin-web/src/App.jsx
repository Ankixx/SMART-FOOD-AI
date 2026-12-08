import { useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "./authContext.js";

const ROLE_LABELS = {
  super_admin: "Super administrator",
  product_manager: "Product manager",
  complaint_reviewer: "Complaint reviewer",
  analyst: "Analyst",
};

const ICONS = {
  dashboard: "M3 3h7v7H3z M14 3h7v5h-7z M14 12h7v9h-7z M3 14h7v7H3z",
  users: "M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M20 8v6 M23 11h-6",
  box: "m21 8-9-5-9 5 9 5 9-5z M3 8v9l9 5 9-5V8 M12 13v9",
  flask: "M9 3h6 M10 3v7l-5 8a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-8V3 M8 15h8",
  shield: "M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z M9 12l2 2 4-4",
  chart: "M3 3v18h18 M8 15l4-4 4 3 5-7",
  file: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M8 13h8 M8 17h8",
  bell: "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4",
  settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 2.9-.2-.1a1.7 1.7 0 0 0-1.9.3l-.1.1h-3.4l-.1-.2a1.7 1.7 0 0 0-1.6-1.1 1.7 1.7 0 0 0-1.6 1.1l-.1.2H5.7l-.1-.1a1.7 1.7 0 0 0-1.9-.3l-.2.1-1.7-2.9.1-.1a1.7 1.7 0 0 0 .3-1.9l-.1-.2v-3.4l.2-.1a1.7 1.7 0 0 0 1.1-1.6 1.7 1.7 0 0 0-1.1-1.6l-.2-.1V4.7l.2-.1a1.7 1.7 0 0 0 .3-1.9l-.1-.2 2.9-1.7.1.1a1.7 1.7 0 0 0 1.9.3l.2-.1h3.4l.1.2a1.7 1.7 0 0 0 1.6 1.1 1.7 1.7 0 0 0 1.6-1.1l.1-.2h3.4l.1.2a1.7 1.7 0 0 0 1.9.3l.2-.1 1.7 2.9-.1.1a1.7 1.7 0 0 0-.3 1.9l.1.2v3.4l-.2.1a1.7 1.7 0 0 0-1.1 1.6 1.7 1.7 0 0 0 1.1 1.6l.2.1v3.4z",
  clock: "M12 8v5l3 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0z",
  moon: "M20.9 13A9 9 0 0 1 11 3.1 9 9 0 1 0 20.9 13z",
  sun: "M12 3v2 M12 19v2 M3 12h2 M19 12h2 M5.6 5.6 7 7 M17 17l1.4 1.4 M18.4 5.6 17 7 M7 17l-1.4 1.4 M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0z",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  close: "M18 6 6 18 M6 6l12 12",
  logout: "M10 17l5-5-5-5 M15 12H3 M21 19V5a2 2 0 0 0-2-2h-6",
  arrow: "M5 12h14 M13 6l6 6-6 6",
  search: "m21 21-4.3-4.3 M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 0 1 17 0z",
  refresh: "M20 7v5h-5 M4 17v-5h5 M5.6 9A7 7 0 0 1 18 6l2 2 M4 16l2 2a7 7 0 0 0 12.4-3",
};

function Icon({ name, size = 18, className = "" }) {
  return (
    <svg aria-hidden="true" className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={ICONS[name] || ICONS.box} />
    </svg>
  );
}

function Brand({ compact = false }) {
  return (
    <div className="brand-lockup">
      <span className="brand-mark"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M25.8 5.2C14.5 5 6.3 9.7 6.1 18.3c-.1 4.6 3.3 8.2 7.8 8.3 8.7.1 12.6-10.4 11.9-21.4ZM8 25c2.6-6.2 7.2-10.3 13.6-13.1" /></svg></span>
      {!compact && <span className="brand-copy"><strong>smartfood<span>ai</span></strong><small>ADMIN CONSOLE</small></span>}
    </div>
  );
}

function LoadingScreen({ label = "Checking administrator session" }) {
  return <div className="screen-loader"><span className="spinner" /><p>{label}</p></div>;
}

function ProtectedRoute() {
  const { status } = useAuth();
  const location = useLocation();
  if (status === "checking") return <LoadingScreen />;
  if (status !== "authenticated") return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}

function LoginPage() {
  const { status, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (status === "authenticated") navigate(location.state?.from || "/dashboard", { replace: true });
  }, [status, navigate, location.state]);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password);
      navigate(location.state?.from || "/dashboard", { replace: true });
    } catch (err) {
      setError(err.message || "Sign-in failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  if (status === "checking") return <LoadingScreen />;

  return (
    <main className="login-screen">
      <section className="login-story" aria-label="SmartFood AI overview">
        <div className="story-top"><Brand /><span className="story-badge"><span className="status-dot" /> PRIVATE ADMIN WORKSPACE</span></div>
        <div className="story-content">
          <span className="eyebrow">FOOD INTELLIGENCE, WITH OVERSIGHT</span>
          <h1>Better food decisions begin with <em>clearer evidence.</em></h1>
          <p>One trusted workspace to monitor product intelligence, analysis quality, and the people who keep SmartFood AI running.</p>
          <div className="story-stats">
            <div><strong>34</strong><span>project requirements</span></div>
            <div><strong>4</strong><span>screening verdicts</span></div>
            <div><strong>3</strong><span>supported languages</span></div>
          </div>
        </div>
        <div className="story-footer"><span>KNOW WHAT YOU EAT.</span><span>CHOOSE WHAT YOU BUY.</span><small>© 2026 SmartFood AI</small></div>
        <div className="story-orb story-orb-one" /><div className="story-orb story-orb-two" />
      </section>

      <section className="login-panel">
        <div className="login-mobile-brand"><Brand /></div>
        <div className="login-card">
          <div className="login-icon"><Icon name="shield" size={22} /></div>
          <p className="eyebrow">ADMINISTRATOR ACCESS</p>
          <h2>Welcome back</h2>
          <p className="login-subtitle">Sign in with your provisioned administrator account.</p>
          <form onSubmit={handleSubmit} className="login-form">
            <label htmlFor="admin-email">Email address</label>
            <div className="input-wrap"><Icon name="users" size={17} /><input id="admin-email" autoComplete="username" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name@company.com" required maxLength={255} /></div>
            <div className="password-label"><label htmlFor="admin-password">Password</label></div>
            <div className="input-wrap"><Icon name="shield" size={17} /><input id="admin-password" autoComplete="current-password" type={visible ? "text" : "password"} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" required maxLength={128} /><button className="show-password" type="button" onClick={() => setVisible((value) => !value)} aria-label={visible ? "Hide password" : "Show password"}>{visible ? "Hide" : "Show"}</button></div>
            {error && <div className="form-error" role="alert"><span>!</span>{error}</div>}
            <button className="button button-primary login-submit" type="submit" disabled={submitting || !email.trim() || !password}>
              {submitting ? <><span className="spinner spinner-small" />Signing in…</> : <>Sign in securely <Icon name="arrow" size={17} /></>}
            </button>
          </form>
          <div className="login-security"><Icon name="shield" size={15} /><span>Protected by role-based access and a revocable session.</span></div>
        </div>
        <footer className="login-footer"><span>Need access? Contact your SmartFood AI system administrator.</span><a href="https://github.com/Ankixx/SMART-FOOD-AI" target="_blank" rel="noreferrer">Project repository <Icon name="arrow" size={13} /></a></footer>
      </section>
    </main>
  );
}

const NAVIGATION = [
  { label: "Dashboard", icon: "dashboard", path: "/dashboard" },
  { label: "Customers", icon: "users", pending: "6B" },
  { label: "Products", icon: "box", pending: "6B" },
  { label: "Ingredients", icon: "flask", pending: "6B" },
  { label: "Additives", icon: "flask", pending: "6B" },
  { label: "Allergens", icon: "shield", pending: "6B" },
  { label: "Recommendation rules", icon: "settings", pending: "6C" },
  { label: "ML models", icon: "chart", pending: "6C" },
  { label: "Complaints", icon: "file", pending: "6D" },
  { label: "Reports", icon: "file", pending: "6D" },
  { label: "Notifications", icon: "bell", pending: "6D" },
  { label: "APK releases", icon: "box", pending: "6E" },
  { label: "Website content", icon: "file", pending: "6E" },
  { label: "Administrators", icon: "users", path: "/administrators", permission: "administrators:read" },
  { label: "Audit logs", icon: "shield", path: "/audit-logs", permission: "audit:read" },
  { label: "Settings", icon: "settings", pending: "6F" },
];

function Sidebar({ collapsed, onToggle, mobileOpen, onClose, currentPath, permissions }) {
  return (
    <>
      {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={onClose} />}
      <aside className={`sidebar ${collapsed ? "sidebar-collapsed" : ""} ${mobileOpen ? "sidebar-mobile-open" : ""}`}>
        <div className="sidebar-brand"><Brand compact={collapsed} /><button className="sidebar-collapse" onClick={onToggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}><Icon name="menu" size={17} /></button></div>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Administrator navigation">
          {NAVIGATION.map((item) => {
            const allowed = !item.permission || permissions.includes(item.permission);
            const active = item.path && (currentPath === item.path || (item.path === "/dashboard" && currentPath === "/"));
            return item.path && allowed ? (
              <NavLink key={item.label} to={item.path} onClick={onClose} className={`nav-item ${active ? "nav-item-active" : ""}`} title={collapsed ? item.label : undefined}>
                <Icon name={item.icon} size={18} /><span className="nav-label">{item.label}</span>{item.label === "Dashboard" && <span className="nav-active-mark" />}
              </NavLink>
            ) : (
              <div key={item.label} className={`nav-item nav-item-disabled ${item.permission && !allowed ? "nav-item-locked" : ""}`} title={collapsed ? `${item.label}${item.pending ? ` · Phase ${item.pending}` : " · Restricted"}` : undefined} aria-disabled="true">
                <Icon name={item.icon} size={18} /><span className="nav-label">{item.label}</span><span className="nav-badge">{item.pending ? `6${item.pending.slice(-1)}` : "LOCKED"}</span>
              </div>
            );
          })}
        </nav>
        <div className="sidebar-bottom">
          <div className="phase-card"><span className="phase-icon"><Icon name="chart" size={16} /></span><div><strong>Phase 6A</strong><small>Admin foundation</small></div><span className="phase-live-dot" /></div>
          <div className="sidebar-version">SMARTFOOD AI <span>·</span> ADMIN 0.1</div>
        </div>
      </aside>
    </>
  );
}

function AdminShell() {
  const { administrator, permissions, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [theme, setTheme] = useState(() => {
    try { return window.localStorage?.getItem("smartfood-admin-theme") || "light"; }
    catch { return "light"; }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { window.localStorage?.setItem("smartfood-admin-theme", theme); }
    catch { /* The visual theme still works when browser storage is disabled. */ }
  }, [theme]);
  useEffect(() => { setMobileOpen(false); setProfileOpen(false); }, [location.pathname]);

  async function handleLogout() {
    try { await logout(); } finally { navigate("/login", { replace: true }); }
  }

  const title = location.pathname === "/administrators" ? "Administrators" : location.pathname === "/audit-logs" ? "Audit logs" : location.pathname === "/sessions" ? "Sessions" : "Dashboard";

  return (
    <div className={`admin-app ${collapsed ? "shell-collapsed" : ""}`}>
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((value) => !value)} mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} currentPath={location.pathname} permissions={permissions} />
      <div className="app-main">
        <header className="topbar">
          <div className="topbar-left"><button className="mobile-menu" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Icon name="menu" /></button><div className="breadcrumbs"><span>SmartFood AI</span><Icon name="arrow" size={13} /><strong>{title}</strong></div></div>
          <div className="topbar-right">
            <div className="system-online"><span className="status-dot" /> API workspace</div>
            <button className="icon-button theme-toggle" onClick={() => setTheme((value) => value === "light" ? "dark" : "light")} aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"} title="Switch theme"><Icon name={theme === "light" ? "moon" : "sun"} size={18} /></button>
            <div className="profile-area">
              <button className={`profile-trigger ${profileOpen ? "profile-trigger-open" : ""}`} onClick={() => setProfileOpen((value) => !value)} aria-expanded={profileOpen} aria-label="Open administrator menu">
                <span className="avatar">{administrator?.name?.slice(0, 1)?.toUpperCase() || "A"}</span><span className="profile-text"><strong>{administrator?.name}</strong><small>{ROLE_LABELS[administrator?.role] || administrator?.role}</small></span><span className="chevron">⌄</span>
              </button>
              {profileOpen && <div className="profile-menu"><div className="profile-menu-head"><strong>{administrator?.name}</strong><span>{administrator?.email}</span><small>{ROLE_LABELS[administrator?.role]}</small></div><button onClick={() => { navigate("/sessions"); setProfileOpen(false); }}><Icon name="clock" size={16} />Manage sessions</button><button className="profile-logout" onClick={handleLogout}><Icon name="logout" size={16} />Sign out</button></div>}
            </div>
          </div>
        </header>
        <main className="page-content"><Outlet /></main>
        <footer className="app-footer"><span>SmartFood AI Administrator Console</span><span>Know What You Eat. Choose What You Buy.</span></footer>
      </div>
    </div>
  );
}

function MetricCard({ metric, index = 0 }) {
  const iconMap = ["users", "chart", "box", "file", "search", "flask", "shield", "file", "file", "file"];
  return (
    <article className={`metric-card metric-card-${index % 4}`} title={metric.definition}>
      <div className="metric-top"><span className="metric-icon"><Icon name={iconMap[index % iconMap.length]} size={17} /></span><span className="metric-period">ALL TIME</span></div>
      <div className="metric-value">{metric.status === "available" ? Number(metric.value).toLocaleString() : "—"}</div>
      <div className="metric-label">{metric.label}</div>
      <div className="metric-definition">{metric.definition}</div>
    </article>
  );
}

function EmptyInline({ children }) {
  return <div className="chart-empty"><span className="empty-icon"><Icon name="chart" size={17} /></span><p>{children}</p></div>;
}

function ActivityChart({ items }) {
  const width = 640;
  const height = 190;
  const max = Math.max(...items.map((item) => item.total), 1);
  const points = items.map((item, index) => {
    const x = 10 + (index * (width - 20)) / Math.max(items.length - 1, 1);
    const y = height - 15 - (item.total / max) * (height - 34);
    return `${x},${y}`;
  }).join(" ");
  const hasActivity = items.some((item) => item.total > 0);
  return (
    <div className="activity-chart-wrap">
      {!hasActivity ? <EmptyInline>No persisted scan activity in the last 14 days.</EmptyInline> : <svg className="activity-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Persisted food analyses over the last 14 days">
        {[0, 1, 2, 3].map((line) => <line key={line} x1="8" x2={width - 8} y1={20 + line * 48} y2={20 + line * 48} className="chart-grid" />)}
        <polyline points={points} className="chart-line" />
        {items.map((item, index) => {
          const x = 10 + (index * (width - 20)) / Math.max(items.length - 1, 1);
          const y = height - 15 - (item.total / max) * (height - 34);
          return <circle key={item.date} cx={x} cy={y} r="3.2" className="chart-point"><title>{item.date}: {item.total} stored analyses</title></circle>;
        })}
      </svg>}
      {hasActivity && <div className="chart-axis-labels">{items.filter((_, index) => index % 3 === 0 || index === items.length - 1).map((item) => <span key={item.date}>{new Date(`${item.date}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</span>)}</div>}
      <div className="chart-legend"><span><i className="legend-dot legend-total" />Persisted scans</span><span>Barcode and OCR counts use stored API telemetry only</span></div>
    </div>
  );
}

function RecommendationChart({ items }) {
  const total = items.reduce((sum, item) => sum + item.count, 0);
  const styles = ["verdict-green", "verdict-yellow", "verdict-red", "verdict-gray"];
  return (
    <div className="recommendation-chart">
      {total === 0 ? <EmptyInline>No recommendation records are available yet.</EmptyInline> : <div className="verdict-bar" aria-label={`${total} recommendations grouped by verdict`}>
        {items.map((item, index) => <span key={item.verdict} className={styles[index]} style={{ width: `${(item.count / total) * 100}%` }} title={`${item.verdict}: ${item.count}`} />)}
      </div>}
      <div className="verdict-list">{items.map((item, index) => <div className="verdict-row" key={item.verdict}><span className={`verdict-swatch ${styles[index]}`} /><span className="verdict-name">{item.verdict}</span><strong>{item.count.toLocaleString()}</strong></div>)}</div>
    </div>
  );
}

function StatusPill({ status }) {
  const normalized = (status || "unavailable").toLowerCase();
  return <span className={`status-pill status-${normalized}`}><i />{status || "unavailable"}</span>;
}

function ModelCard({ model }) {
  const title = model.model_name === "nova_tfidf_logreg" ? "NOVA classification" : model.model_name === "nutrition_rf" ? "Nutrition grade" : model.model_name.replaceAll("_", " ");
  const accuracy = model.metrics?.accuracy;
  const macroF1 = model.metrics?.macro_f1;
  return (
    <article className="model-card">
      <div className="model-heading"><span className="model-icon"><Icon name="chart" size={17} /></span><StatusPill status={model.available ? "Available" : "Unavailable"} /></div>
      <h3>{title}</h3><p className="model-method">{model.model_name === "nova_tfidf_logreg" ? "TF-IDF · Logistic Regression" : "Random Forest"}</p>
      <div className="model-version-row"><span>Active version</span><strong>{model.version || "Unavailable"}</strong></div>
      <div className="model-stat-row"><div><small>Held-out accuracy</small><strong>{typeof accuracy === "number" ? `${(accuracy * 100).toFixed(2)}%` : "—"}</strong></div><div><small>Macro F1</small><strong>{typeof macroF1 === "number" ? `${(macroF1 * 100).toFixed(2)}%` : "—"}</strong></div></div>
      <p className="model-limitation">{model.limitation}</p>
    </article>
  );
}

function DashboardPage() {
  const { request, permissions, administrator } = useAuth();
  const [dashboard, setDashboard] = useState(null);
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    const [dashboardResult, healthResult] = await Promise.allSettled([
      request("/admin/dashboard/metrics"),
      permissions.includes("system:health") ? request("/admin/dashboard/health") : Promise.resolve(null),
    ]);
    if (dashboardResult.status === "fulfilled") setDashboard(dashboardResult.value);
    else setError(dashboardResult.reason.message || "Dashboard data could not be loaded.");
    if (healthResult.status === "fulfilled") setHealth(healthResult.value);
    setLoading(false);
  }, [permissions, request]);

  useEffect(() => { load(); }, [load]);
  const greeting = useMemo(() => {
    const hour = new Date().getHours();
    return hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  }, []);

  if (loading) return <DashboardSkeleton />;
  if (error) return <div className="state-panel error-panel"><span className="state-mark">!</span><h2>Dashboard unavailable</h2><p>{error}</p><button className="button button-secondary" onClick={load}><Icon name="refresh" size={16} />Try again</button></div>;
  if (!dashboard) return null;
  const metricCards = dashboard.metrics;
  return (
    <div className="dashboard-page">
      <section className="welcome-row"><div><p className="eyebrow">OVERVIEW <span className="eyebrow-divider">/</span> SYSTEM PULSE</p><h1>{greeting}, {administrator?.name?.split(" ")[0] || "Administrator"}<span className="welcome-period">.</span></h1><p className="welcome-caption">Here is what is happening across SmartFood AI today.</p></div><div className="welcome-actions"><span className="last-updated"><i /> Live database view · refreshed {new Date(dashboard.generated_at).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}</span><button className="button button-secondary refresh-button" onClick={load}><Icon name="refresh" size={15} />Refresh</button></div></section>

      <section className="metric-grid" aria-label="Platform metrics">{metricCards.map((metric, index) => <MetricCard key={metric.key} metric={metric} index={index} />)}</section>

      <div className="dashboard-grid dashboard-grid-main">
        <section className="panel chart-panel"><div className="panel-heading"><div><p className="eyebrow">PLATFORM ACTIVITY</p><h2>Food analysis activity</h2><span className="panel-subtitle">Stored scan records · last 14 days</span></div><span className="panel-period">14 DAYS <span>⌄</span></span></div><ActivityChart items={dashboard.analysis_activity} /></section>
        <section className="panel chart-panel"><div className="panel-heading"><div><p className="eyebrow">PURCHASE GUIDANCE</p><h2>Recommendation distribution</h2><span className="panel-subtitle">Counts from saved recommendation records</span></div><span className="panel-icon"><Icon name="chart" size={17} /></span></div><RecommendationChart items={dashboard.recommendation_distribution} /></section>
      </div>

      <div className="dashboard-grid dashboard-grid-secondary">
        <section className="panel complaint-panel"><div className="panel-heading"><div><p className="eyebrow">CUSTOMER SUPPORT</p><h2>Complaint status</h2><span className="panel-subtitle">Submitted complaints only</span></div><span className="panel-icon panel-icon-amber"><Icon name="file" size={17} /></span></div><div className="complaint-summary">{dashboard.complaint_status.map((item) => <div className="complaint-row" key={item.status}><span><i className={`complaint-dot ${item.status === "Resolved" ? "complaint-resolved" : item.status === "Rejected" ? "complaint-rejected" : ""}`} />{item.status}</span><strong>{item.count.toLocaleString()}</strong></div>)}</div></section>
        <section className="panel health-panel"><div className="panel-heading"><div><p className="eyebrow">OPERATIONS</p><h2>System health</h2><span className="panel-subtitle">Authorized service checks</span></div><span className="panel-icon panel-icon-green"><Icon name="shield" size={17} /></span></div>
          <div className="health-list">
            <div className="health-row"><span>FastAPI backend</span><StatusPill status={health?.backend?.status || "restricted"} /></div>
            <div className="health-row"><span>PostgreSQL connectivity</span><StatusPill status={health?.database?.status || "restricted"} /></div>
            <div className="health-row"><span>OCR engine check</span><StatusPill status={health?.ocr_engines?.status || "restricted"} /></div>
            <div className="health-row"><span>Active ML artifacts</span><StatusPill status={health?.active_models?.length && health.active_models.every((item) => item.available) ? "ok" : health ? "degraded" : "restricted"} /></div>
          </div>
          <p className="health-note">{health ? "No secrets or customer health fields are included in this view." : "System health access is restricted for your administrator role."}</p>
        </section>
      </div>

      <section className="panel activity-table-panel"><div className="panel-heading"><div><p className="eyebrow">GOVERNANCE</p><h2>Recent system activity</h2><span className="panel-subtitle">Latest recorded audit events</span></div><NavLink className="panel-link" to={permissions.includes("audit:read") ? "/audit-logs" : "/dashboard"} aria-disabled={!permissions.includes("audit:read")}>{permissions.includes("audit:read") ? "View audit log" : "Role limited"}<Icon name="arrow" size={15} /></NavLink></div><ActivityTable items={dashboard.recent_activities} /></section>

      <section className="model-section"><div className="section-heading"><div><p className="eyebrow">MODEL REGISTRY</p><h2>Active ML models</h2><p>Versions and evaluation values are read from the stored registry.</p></div><span className="registry-source"><span className="status-dot" />REGISTRY DATA</span></div><div className="model-grid">{dashboard.active_models.map((model) => <ModelCard key={model.model_name} model={model} />)}</div></section>
      <p className="dashboard-footnote"><Icon name="shield" size={14} /> Screening estimates help organize label information. They are not medical advice or official food-safety certifications.</p>
    </div>
  );
}

function DashboardSkeleton() {
  return <div className="dashboard-page" role="status" aria-label="Loading dashboard"><div className="skeleton-heading"><span className="skeleton skeleton-line" /><span className="skeleton skeleton-line skeleton-line-short" /></div><div className="metric-grid">{Array.from({ length: 10 }).map((_, i) => <div className="metric-card skeleton-card" key={i}><span className="skeleton skeleton-icon" /><span className="skeleton skeleton-line" /><span className="skeleton skeleton-line skeleton-line-short" /></div>)}</div><div className="dashboard-grid dashboard-grid-main"><div className="panel skeleton-panel" /><div className="panel skeleton-panel" /></div></div>;
}

function ActivityTable({ items }) {
  if (!items.length) return <EmptyInline>No system activity has been recorded yet.</EmptyInline>;
  return <div className="table-scroll"><table className="data-table"><thead><tr><th>Event</th><th>Actor</th><th>Target</th><th>Outcome</th><th>Time</th></tr></thead><tbody>{items.map((item) => <tr key={item.id}><td><span className="event-glyph"><Icon name={item.action.includes("login") ? "shield" : "chart"} size={15} /></span><strong>{item.action.replaceAll(".", " ")}</strong></td><td><span className="actor-cell">{item.actor_role}</span>{item.actor_id && <small>{String(item.actor_id).slice(0, 8)}…</small>}</td><td>{item.target_type}{item.target_id && <small>#{String(item.target_id).slice(0, 8)}</small>}</td><td><StatusPill status={item.outcome} /></td><td className="time-cell">{new Date(item.occurred_at).toLocaleString()}</td></tr>)}</tbody></table></div>;
}

function SessionsPage() {
  const { request, logout } = useAuth();
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  const [currentId, setCurrentId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(null);
  const [toast, setToast] = useState("");

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { const data = await request("/admin/auth/sessions"); setItems(data.items); setCurrentId(data.current_session_id); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, [request]);
  useEffect(() => { load(); }, [load]);

  async function revoke() {
    if (!pending) return;
    try {
      await request(`/admin/auth/sessions/${pending.id}`, { method: "DELETE" });
      if (pending.id === currentId) { await logout(); navigate("/login", { replace: true }); return; }
      setToast("Session revoked successfully."); setPending(null); await load();
    } catch (err) { setToast(err.message); setPending(null); }
  }

  return <section className="content-page"><div className="page-intro"><p className="eyebrow">ACCOUNT SECURITY</p><h1>Active sessions</h1><p>Review browser sessions for your administrator account. Revocation takes effect immediately.</p></div>
    {toast && <Toast message={toast} onClose={() => setToast("")} />}
    <section className="panel sessions-panel"><div className="panel-heading"><div><h2>Your sessions</h2><span className="panel-subtitle">Refresh tokens are stored in HttpOnly cookies and are never displayed.</span></div><button className="button button-secondary" onClick={load}><Icon name="refresh" size={15} />Refresh</button></div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading sessions…</div> : error ? <div className="inline-error">{error}</div> : !items.length ? <EmptyInline>No sessions found.</EmptyInline> : <div className="session-list">{items.map((item) => <article className="session-row" key={item.id}><span className={`session-device ${item.current ? "session-current" : ""}`}><Icon name="clock" size={20} /></span><div className="session-info"><div><strong>{item.device_info || "Administrator browser"}</strong>{item.current && <span className="current-badge">CURRENT</span>}</div><span>{item.ip_address || "IP unavailable"} · Started {new Date(item.created_at).toLocaleString()}</span><small>{item.revoked_at ? `Revoked ${new Date(item.revoked_at).toLocaleString()}` : `Expires ${new Date(item.expires_at).toLocaleString()}`}</small></div>{!item.revoked_at && <button className="button button-danger-quiet" onClick={() => setPending(item)}>{item.current ? "End this session" : "Revoke"}</button>}</article>)}</div>}
    </section>
    {pending && <ConfirmDialog title={pending.id === currentId ? "End this session?" : "Revoke this session?"} body="The session will stop working immediately. You may need to sign in again on that browser." confirmLabel="Revoke session" onCancel={() => setPending(null)} onConfirm={revoke} />}
  </section>;
}

function AuditLogsPage() {
  const { request } = useAuth();
  const [page, setPage] = useState({ items: [], total: 0, offset: 0, limit: 25 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [action, setAction] = useState("");
  const [outcome, setOutcome] = useState("");

  const load = useCallback(async (offset = 0) => {
    setLoading(true); setError("");
    const params = new URLSearchParams({ offset: String(offset), limit: "25" });
    if (action.trim()) params.set("action", action.trim());
    if (outcome) params.set("outcome", outcome);
    try { setPage(await request(`/admin/audit-logs?${params.toString()}`)); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, [action, outcome, request]);
  useEffect(() => { load(0); }, [load]);

  return <section className="content-page"><div className="page-intro"><p className="eyebrow">GOVERNANCE & SECURITY</p><h1>Audit log</h1><p>Immutable administrator and security events. Sensitive metadata, credentials, and health data are not exposed here.</p></div>
    <section className="panel audit-panel"><div className="audit-filters"><label>Action<input value={action} onChange={(event) => setAction(event.target.value)} placeholder="Exact event name" maxLength={80} /></label><label>Outcome<select value={outcome} onChange={(event) => setOutcome(event.target.value)}><option value="">All outcomes</option><option value="success">Success</option><option value="failed">Failed</option><option value="denied">Denied</option><option value="recorded">Recorded</option></select></label><button className="button button-primary" onClick={() => load(0)}><Icon name="search" size={15} />Apply filters</button></div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading audit events…</div> : error ? <div className="inline-error">{error}</div> : <><ActivityTable items={page.items} /><div className="pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.limit, page.total)} of ${page.total}` : "No audit events"}</span><div><button className="button button-secondary" disabled={page.offset === 0} onClick={() => load(Math.max(0, page.offset - page.limit))}>Previous</button><button className="button button-secondary" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Next</button></div></div></>}
    </section>
  </section>;
}

const ADMIN_ROLES = ["super_admin", "product_manager", "complaint_reviewer", "analyst"];

function AdministratorsPage() {
  const { request, administrator } = useAuth();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [roleEdits, setRoleEdits] = useState({});
  const [pending, setPending] = useState(null);
  const [toast, setToast] = useState("");

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { const data = await request("/admin/administrators?limit=100"); setItems(data.items); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, [request]);
  useEffect(() => { load(); }, [load]);

  async function saveChange() {
    if (!pending) return;
    try {
      const data = await request(`/admin/administrators/${pending.id}`, { method: "PATCH", body: pending.changes });
      setItems((rows) => rows.map((row) => row.id === data.id ? data : row));
      setToast("Administrator access updated and affected sessions revoked.");
    } catch (err) { setToast(err.message); }
    setPending(null);
  }

  return <section className="content-page"><div className="page-intro page-intro-row"><div><p className="eyebrow">ACCESS CONTROL</p><h1>Administrators</h1><p>Manage roles and activation. Account passwords are provisioned through the secure local terminal command.</p></div><span className="access-tag"><Icon name="shield" size={15} />SUPER ADMIN ONLY</span></div>
    {toast && <Toast message={toast} onClose={() => setToast("")} />}
    <section className="panel admin-table-panel"><div className="panel-heading"><div><h2>Provisioned accounts</h2><span className="panel-subtitle">Role changes and deactivation are audited.</span></div><button className="button button-secondary" onClick={load}><Icon name="refresh" size={15} />Refresh</button></div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading administrators…</div> : error ? <div className="inline-error">{error}</div> : !items.length ? <EmptyInline>No administrator accounts are provisioned.</EmptyInline> : <div className="table-scroll"><table className="data-table admin-table"><thead><tr><th>Administrator</th><th>Role</th><th>State</th><th>Actions</th></tr></thead><tbody>{items.map((item) => {
        const selectedRole = roleEdits[item.id] ?? item.role;
        const own = item.id === administrator?.id;
        return <tr key={item.id}><td><div className="admin-person"><span className="avatar avatar-table">{item.name.slice(0, 1).toUpperCase()}</span><span><strong>{item.name}{own && <small className="self-label">YOU</small>}</strong><small>{item.email}</small></span></div></td><td><select className="role-select" aria-label={`Role for ${item.name}`} value={selectedRole} disabled={own} onChange={(event) => setRoleEdits((prev) => ({ ...prev, [item.id]: event.target.value }))}>{ADMIN_ROLES.map((role) => <option key={role} value={role}>{ROLE_LABELS[role]}</option>)}</select></td><td><StatusPill status={item.is_active ? "active" : "inactive"} /></td><td><div className="row-actions">{selectedRole !== item.role && <button className="text-button" disabled={own} onClick={() => setPending({ id: item.id, name: item.name, changes: { role: selectedRole }, description: `Change ${item.name}'s role to ${ROLE_LABELS[selectedRole]}. Existing sessions will be revoked.` })}>Save role</button>}<button className={`text-button ${item.is_active ? "text-danger" : ""}`} disabled={own} onClick={() => setPending({ id: item.id, name: item.name, changes: { is_active: !item.is_active }, description: `${item.is_active ? "Deactivate" : "Activate"} ${item.name}'s administrator account. ${item.is_active ? "Their sessions will be revoked immediately." : "They will be able to sign in again."}` })}>{item.is_active ? "Deactivate" : "Activate"}</button></div></td></tr>;
      })}</tbody></table></div>}
    </section>
    <div className="info-callout"><span className="info-callout-icon"><Icon name="shield" size={18} /></span><div><strong>Secure local provisioning</strong><p>New administrator accounts are created from a terminal with hidden password entry. The browser never handles an administrator's initial password.</p><code>cd backend · python -m app.cli.create_admin</code></div></div>
    {pending && <ConfirmDialog title="Confirm administrator change" body={pending.description} confirmLabel="Confirm change" onCancel={() => setPending(null)} onConfirm={saveChange} />}
  </section>;
}

function AccessDeniedPage() {
  return <div className="state-panel"><span className="state-mark state-mark-muted"><Icon name="shield" size={20} /></span><h2>Access restricted</h2><p>Your administrator role does not have permission to view this section.</p><NavLink className="button button-secondary" to="/dashboard">Back to dashboard</NavLink></div>;
}

function NotFoundPage() {
  return <div className="state-panel"><span className="state-mark">?</span><h2>Page not found</h2><p>This administrator workspace route is not available.</p><NavLink className="button button-secondary" to="/dashboard">Return to dashboard</NavLink></div>;
}

function ConfirmDialog({ title, body, confirmLabel, onCancel, onConfirm }) {
  const [busy, setBusy] = useState(false);
  async function confirm() { setBusy(true); try { await onConfirm(); } finally { setBusy(false); } }
  return <div className="dialog-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onCancel(); }}><section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="dialog-title"><span className="dialog-icon"><Icon name="shield" size={20} /></span><h2 id="dialog-title">{title}</h2><p>{body}</p><div className="dialog-actions"><button className="button button-secondary" onClick={onCancel} disabled={busy}>Cancel</button><button className="button button-danger" onClick={confirm} disabled={busy}>{busy ? "Working…" : confirmLabel}</button></div></section></div>;
}

function Toast({ message, onClose }) {
  useEffect(() => { const timer = window.setTimeout(onClose, 5000); return () => window.clearTimeout(timer); }, [onClose]);
  return <div className="toast" role="status"><span className="toast-check">✓</span>{message}<button onClick={onClose} aria-label="Dismiss notification"><Icon name="close" size={15} /></button></div>;
}

export default function AppRoutes() {
  const { status, permissions } = useAuth();
  return <Routes>
    <Route path="/login" element={status === "authenticated" ? <Navigate to="/dashboard" replace /> : <LoginPage />} />
    <Route element={<ProtectedRoute />}>
      <Route element={<AdminShell />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="sessions" element={<SessionsPage />} />
        <Route path="audit-logs" element={permissions.includes("audit:read") ? <AuditLogsPage /> : <AccessDeniedPage />} />
        <Route path="administrators" element={permissions.includes("administrators:read") ? <AdministratorsPage /> : <AccessDeniedPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Route>
  </Routes>;
}
