import { useCallback, useEffect, useMemo, useState } from "react";
import { Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "./authContext.js";

import GovernancePage from "./Governance.jsx";
import { SupportList, SupportDetail } from "./Support.jsx";
import { PublishingList, CreatePublishing, ReleaseDetail, ContentDetail, PublishingAnalytics } from "./Publishing.jsx";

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
  { label: "Customers", icon: "users", path: "/customers", permission: "administrators:read" },
  { label: "Products", icon: "box", path: "/products", permission: "products:read" },
  { label: "Ingredients", icon: "flask", path: "/ingredients", permission: "ingredients:read" },
  { label: "Additives", icon: "flask", path: "/additives", permission: "additives:read" },
  { label: "Allergens", icon: "shield", path: "/allergens", permission: "allergens:read" },
  { label: "Nutrition corrections", icon: "flask", path: "/nutrition-corrections", permission: "products:read" },
  { label: "Recommendation rules", icon: "settings", path: "/rules", permission: "recommendations:read" },
  { label: "ML models", icon: "chart", path: "/models", permission: "ml_models:read" },
  { label: "Complaints", icon: "chart", path: "/complaints", permission: "complaints:read" },
  { label: "Reports", icon: "chart", path: "/reports", permission: "support_reports:read" },
  { label: "Notifications", icon: "chart", path: "/notifications", permission: "notifications:oversight" },
  { label: "Complaint analytics", icon: "chart", path: "/analytics", permission: "support_analytics:read" },
  { label: "Evaluation results", icon: "chart", path: "/results", permission: "ml_models:read" },
  { label: "APK releases", icon: "box", path: "/releases", permission: "releases:read" },
  { label: "Website content", icon: "file", path: "/website", permission: "content:read" },
  { label: "FAQ management", icon: "file", path: "/faqs", permission: "content:read" },
  { label: "Privacy policy", icon: "shield", path: "/privacy-policy", permission: "content:read" },
  { label: "Terms and conditions", icon: "file", path: "/terms", permission: "content:read" },
  { label: "Release analytics", icon: "chart", path: "/publishing-analytics", permission: "publishing:analytics" },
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

  const title = location.pathname === "/administrators" ? "Administrators"
    : location.pathname === "/audit-logs" ? "Audit logs"
    : location.pathname === "/sessions" ? "Sessions"
    : location.pathname === "/customers" ? "Customers"
    : location.pathname === "/products" ? "Products"
    : location.pathname === "/ingredients" ? "Ingredients"
    : location.pathname === "/additives" ? "Additives"
    : location.pathname === "/allergens" ? "Allergens"
    : location.pathname === "/nutrition-corrections" ? "Nutrition corrections"
    : "Dashboard";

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

function CustomersPage() {
  const { request, permissions } = useAuth();
  const [page, setPage] = useState({ items: [], total: 0, offset: 0, limit: 25 });
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [pending, setPending] = useState(null);
  const [detail, setDetail] = useState(null);

  const load = useCallback(async (offset = 0) => {
    setLoading(true); setError("");
    const params = new URLSearchParams({ offset: String(offset), limit: "25" });
    if (q.trim()) params.set("q", q.trim());
    if (statusFilter !== "all") params.set("status", statusFilter);
    try { setPage(await request(`/admin/customers?${params}`)); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, [q, statusFilter, request]);
  useEffect(() => { load(0); }, [load]);

  async function applyStatus() {
    if (!pending) return;
    try {
      await request(`/admin/customers/${pending.id}/status`, { method: "PATCH", body: { is_active: pending.is_active } });
      setToast(pending.is_active ? "Customer account activated." : "Customer account deactivated and sessions revoked.");
      await load(page.offset);
    } catch (err) { setToast(err.message); }
    setPending(null);
  }

  async function revokeSessions(row) {
    try {
      const result = await request(`/admin/customers/${row.id}/revoke-sessions`, { method: "POST" });
      setToast(`${result.revoked_count} customer session(s) revoked.`);
    } catch (err) { setToast(err.message); }
  }

  return <section className="content-page">
    <div className="page-intro"><p className="eyebrow">CUSTOMER ADMINISTRATION</p><h1>Customers</h1><p>Account status and session controls. Health and family profiles are not exposed.</p></div>
    {toast && <Toast message={toast} onClose={() => setToast("")} />}
    <section className="panel"><div className="audit-filters">
      <label>Search<input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Name or email" maxLength={120} /></label>
      <label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All accounts</option><option value="active">Active</option><option value="inactive">Inactive</option><option value="deleted">Deleted</option></select></label>
      <button className="button button-primary" onClick={() => load(0)}><Icon name="search" size={15} />Search</button>
    </div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading customers…</div> : error ? <div className="inline-error">{error}</div> : <><div className="table-scroll"><table className="data-table"><thead><tr><th>Customer</th><th>Phone</th><th>Registered</th><th>Verification</th><th>Status</th><th>Last activity</th><th>Actions</th></tr></thead><tbody>{page.items.map((row) => <tr key={row.id}>
        <td><strong>{row.name}</strong><small>{row.email}</small></td><td>{row.phone_masked}</td><td>{new Date(row.created_at).toLocaleDateString()}</td>
        <td><StatusPill status={row.is_email_verified ? "verified" : "unverified"} /></td><td><StatusPill status={row.is_active ? "active" : "inactive"} /></td>
        <td>{row.last_activity_at ? new Date(row.last_activity_at).toLocaleString() : "No recorded activity"}</td>
        <td><div className="row-actions"><button className="text-button" onClick={() => setDetail(row)}>Details</button>{permissions.includes("administrators:write") && <><button className="text-button" onClick={() => revokeSessions(row)}>Revoke sessions</button><button className={`text-button ${row.is_active ? "text-danger" : ""}`} onClick={() => setPending({ id: row.id, name: row.name, is_active: !row.is_active })}>{row.is_active ? "Deactivate" : "Activate"}</button></>}</div></td>
      </tr>)}</tbody></table></div>{!page.items.length && <EmptyInline>No customer accounts match this view.</EmptyInline>}
      <div className="pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.limit, page.total)} of ${page.total}` : "No customers"}</span><div><button className="button button-secondary" disabled={page.offset === 0} onClick={() => load(Math.max(0, page.offset - page.limit))}>Previous</button><button className="button button-secondary" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Next</button></div></div></>}
    </section>
    {pending && <ConfirmDialog title={pending.is_active ? "Activate customer?" : "Deactivate customer?"} body={`${pending.name}'s account ${pending.is_active ? "will be activated" : "will be deactivated and existing sessions revoked"}.`} confirmLabel="Confirm" onCancel={() => setPending(null)} onConfirm={applyStatus} />}
    {detail && <ConfirmDialog title={detail.name} body={`Email: ${detail.email}\nPhone: ${detail.phone_masked}\nRegistered: ${new Date(detail.created_at).toLocaleString()}\nEmail verified: ${detail.is_email_verified ? "Yes" : "No"}\nAccount: ${detail.is_active ? "Active" : "Inactive"}`} confirmLabel="Close" onCancel={() => setDetail(null)} onConfirm={() => setDetail(null)} />}
  </section>;
}

function ProductForm({ initial, onCancel, onSave }) {
  const [form, setForm] = useState(initial || { name: "", brand: "", barcode: "", category: "", quantity_text: "", serving_size_g: "", ingredients_raw: "", verification_status: "provisional", nutrition_basis: "per_100g", allergens: [], additives: [], data_sources: [], nutrition_facts: [] });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  function set(key, value) { setForm((old) => ({ ...old, [key]: value })); }
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError("");
    const body = { ...form, serving_size_g: form.serving_size_g ? Number(form.serving_size_g) : null,
      allergens: typeof form.allergens === "string" ? form.allergens.split(",").map((value) => value.trim()).filter(Boolean) : form.allergens,
      additives: typeof form.additives === "string" ? form.additives.split(",").map((value) => value.trim()).filter(Boolean) : form.additives,
      data_sources: typeof form.data_sources === "string" ? form.data_sources.split(",").map((value) => value.trim()).filter(Boolean) : form.data_sources,
    };
    try { await onSave(body); } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  return <div className="dialog-backdrop"><section className="management-dialog" role="dialog" aria-modal="true"><div className="panel-heading"><div><p className="eyebrow">PRODUCT CATALOG</p><h2>{initial ? "Edit product" : "Create product"}</h2></div></div>
    <form className="management-form" onSubmit={submit}>
      <label>Name *<input value={form.name} onChange={(event) => set("name", event.target.value)} required maxLength={255} /></label>
      <label>Brand<input value={form.brand || ""} onChange={(event) => set("brand", event.target.value)} maxLength={160} /></label>
      <label>Barcode<input value={form.barcode || ""} onChange={(event) => set("barcode", event.target.value)} maxLength={64} placeholder="EAN-13 / UPC-A" /></label>
      <label>Category<input value={form.category || ""} onChange={(event) => set("category", event.target.value)} maxLength={120} /></label>
      <label>Quantity<input value={form.quantity_text || ""} onChange={(event) => set("quantity_text", event.target.value)} maxLength={64} /></label>
      <label>Serving size (g)<input type="number" min="0" step="0.1" value={form.serving_size_g || ""} onChange={(event) => set("serving_size_g", event.target.value)} /></label>
      <label>Nutrition basis<select value={form.nutrition_basis || "per_100g"} onChange={(event) => set("nutrition_basis", event.target.value)}><option value="per_100g">Per 100 g</option><option value="per_100ml">Per 100 ml</option><option value="per_serving">Per serving</option></select></label>
      <label>Verification<select value={form.verification_status || "provisional"} onChange={(event) => set("verification_status", event.target.value)}><option value="provisional">Provisional OCR</option><option value="unverified">Unverified</option><option value="verified">Verified</option></select></label>
      <label className="form-span">Ingredients<textarea value={form.ingredients_raw || ""} onChange={(event) => set("ingredients_raw", event.target.value)} /></label>
      <label>Allergens (comma separated)<input value={typeof form.allergens === "string" ? form.allergens : (form.allergens || []).join(", ")} onChange={(event) => set("allergens", event.target.value)} /></label>
      <label>Additives (comma separated)<input value={typeof form.additives === "string" ? form.additives : (form.additives || []).join(", ")} onChange={(event) => set("additives", event.target.value)} /></label>
      <label className="form-span">Data sources (comma separated)<input value={typeof form.data_sources === "string" ? form.data_sources : (form.data_sources || []).join(", ")} onChange={(event) => set("data_sources", event.target.value)} /></label>
      {error && <div className="form-error form-span" role="alert"><span>!</span>{error}</div>}
      <div className="dialog-actions form-span"><button type="button" className="button button-secondary" onClick={onCancel} disabled={busy}>Cancel</button><button className="button button-primary" type="submit" disabled={busy || !form.name.trim()}>{busy ? "Saving…" : "Save product"}</button></div>
    </form>
  </section></div>;
}

function ProductsPage() {
  const { request, permissions } = useAuth();
  const [page, setPage] = useState({ items: [], total: 0, offset: 0, limit: 25 });
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [form, setForm] = useState(null);
  const [archive, setArchive] = useState(null);

  const load = useCallback(async (offset = 0) => {
    setLoading(true); setError("");
    const params = new URLSearchParams({ offset: String(offset), limit: "25" });
    if (q.trim()) params.set("q", q.trim());
    try { setPage(await request(`/admin/products?${params}`)); } catch (err) { setError(err.message); } finally { setLoading(false); }
  }, [q, request]);
  useEffect(() => { load(0); }, [load]);

  async function save(body) {
    if (form?.id) await request(`/admin/products/${form.id}`, { method: "PUT", body });
    else await request("/admin/products", { method: "POST", body });
    setToast(form?.id ? "Product updated." : "Product created."); setForm(null); await load(page.offset);
  }
  async function confirmArchive() {
    try { await request(`/admin/products/${archive.id}/archive`, { method: "POST" }); setToast("Product archived safely."); await load(page.offset); }
    catch (err) { setToast(err.message); }
    setArchive(null);
  }

  return <section className="content-page"><div className="page-intro page-intro-row"><div><p className="eyebrow">CATALOG GOVERNANCE</p><h1>Products</h1><p>Search, create, edit and safely archive product variants.</p></div>{permissions.includes("products:write") && <button className="button button-primary" onClick={() => setForm({})}>Create product</button>}</div>
    {toast && <Toast message={toast} onClose={() => setToast("")} />}
    <section className="panel"><div className="audit-filters"><label>Search<input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Name, brand or barcode" maxLength={120} /></label><button className="button button-primary" onClick={() => load(0)}><Icon name="search" size={15} />Search</button></div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading products…</div> : error ? <div className="inline-error">{error}</div> : <><div className="table-scroll"><table className="data-table"><thead><tr><th>Product</th><th>Barcode</th><th>Category</th><th>Basis</th><th>Verification</th><th>Updated</th><th>Actions</th></tr></thead><tbody>{page.items.map((row) => <tr key={row.id}><td><strong>{row.name}</strong><small>{row.brand || "Brand unavailable"} · {row.quantity_text || "Quantity unavailable"}</small></td><td>{row.barcode || "—"}</td><td>{row.category || "—"}</td><td>{row.nutrition_basis}</td><td><StatusPill status={row.verification_status} /></td><td>{new Date(row.updated_at).toLocaleDateString()}</td><td><div className="row-actions">{permissions.includes("products:write") && <><button className="text-button" onClick={() => setForm(row)}>Edit</button><button className="text-button text-danger" disabled={row.is_archived} onClick={() => setArchive(row)}>{row.is_archived ? "Archived" : "Archive"}</button></>}</div></td></tr>)}</tbody></table></div>{!page.items.length && <EmptyInline>No products match this view.</EmptyInline>}<div className="pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.limit, page.total)} of ${page.total}` : "No products"}</span><div><button className="button button-secondary" disabled={page.offset === 0} onClick={() => load(page.offset - page.limit)}>Previous</button><button className="button button-secondary" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Next</button></div></div></>}
    </section>{form && <ProductForm initial={form.id ? form : null} onCancel={() => setForm(null)} onSave={save} />}{archive && <ConfirmDialog title="Archive product?" body={`Archive ${archive.name}? It will remain in audit history and no longer appear as an active catalog record.`} confirmLabel="Archive" onCancel={() => setArchive(null)} onConfirm={confirmArchive} />}
  </section>;
}

function ReferenceForm({ type, initial, onCancel, onSave }) {
  const defaults = type === "ingredients"
    ? { canonical_name: "", aliases: "", category: "", is_vegan: "", is_vegetarian: "", description: "", allergen_associations: "", evidence_references: "", verification_status: "provisional" }
    : type === "additives"
    ? { code: "", e_code: "", name: "", alternative_names: "", functional_class: "", purpose_explanation: "", dietary_considerations: "", regulatory_notes: "", evidence_references: "", verification_status: "provisional" }
    : { code: "", name: "", synonyms: "", category: "", associated_ingredients: "", explicit_declarations: "", precautionary_declarations: "", severity_notes: "", evidence_references: "", verification_status: "provisional" };
  const [form, setForm] = useState(initial ? { ...initial,
    aliases: (initial.aliases || []).join(", "),
    allergen_associations: (initial.allergen_associations || []).join(", "),
    evidence_references: (initial.evidence_references || []).join(", "),
    alternative_names: (initial.alternative_names || []).join(", "),
    dietary_considerations: (initial.dietary_considerations || []).join(", "),
    synonyms: (initial.synonyms || []).join(", "),
    associated_ingredients: (initial.associated_ingredients || []).join(", "),
    explicit_declarations: (initial.explicit_declarations || []).join(", "),
    precautionary_declarations: (initial.precautionary_declarations || []).join(", "),
  } : defaults);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  function set(key, value) { setForm((old) => ({ ...old, [key]: value })); }
  async function save(event) {
    event.preventDefault(); setBusy(true); setError("");
    const listFields = ["aliases", "allergen_associations", "evidence_references", "alternative_names", "dietary_considerations", "synonyms", "associated_ingredients", "explicit_declarations", "precautionary_declarations"];
    const body = { ...form };
    listFields.forEach((field) => { if (field in body) body[field] = typeof body[field] === "string" ? body[field].split(",").map((value) => value.trim()).filter(Boolean) : body[field]; });
    if (type === "ingredients") {
      body.is_vegan = form.is_vegan === "" ? null : form.is_vegan === "true";
      body.is_vegetarian = form.is_vegetarian === "" ? null : form.is_vegetarian === "true";
    }
    try { await onSave(body); } catch (err) { setError(err.message); } finally { setBusy(false); }
  }
  const title = type === "ingredients" ? "ingredient" : type === "additives" ? "additive" : "allergen";
  return <div className="dialog-backdrop"><section className="management-dialog" role="dialog" aria-modal="true"><div className="panel-heading"><div><p className="eyebrow">KNOWLEDGE BASE</p><h2>{initial ? `Edit ${title}` : `Create ${title}`}</h2></div></div>
    <form className="management-form" onSubmit={save}>
      {type === "ingredients" && <>
        <label>Canonical name *<input value={form.canonical_name} onChange={(event) => set("canonical_name", event.target.value)} required maxLength={180} /></label>
        <label>Category<input value={form.category || ""} onChange={(event) => set("category", event.target.value)} /></label>
        <label>Aliases (comma separated)<input value={form.aliases || ""} onChange={(event) => set("aliases", event.target.value)} /></label>
        <label>Allergen associations<input value={form.allergen_associations || ""} onChange={(event) => set("allergen_associations", event.target.value)} /></label>
        <label>Vegan<select value={form.is_vegan ?? ""} onChange={(event) => set("is_vegan", event.target.value)}><option value="">Unknown</option><option value="true">Yes</option><option value="false">No</option></select></label>
        <label>Vegetarian<select value={form.is_vegetarian ?? ""} onChange={(event) => set("is_vegetarian", event.target.value)}><option value="">Unknown</option><option value="true">Yes</option><option value="false">No</option></select></label>
        <label className="form-span">Plain-language explanation<textarea value={form.description || ""} onChange={(event) => set("description", event.target.value)} /></label>
        <label className="form-span">Evidence references (comma separated)<input value={form.evidence_references || ""} onChange={(event) => set("evidence_references", event.target.value)} /></label>
      </>}
      {type === "additives" && <>
        <label>INS/E code *<input value={form.code || ""} onChange={(event) => set("code", event.target.value)} required maxLength={32} /></label>
        <label>E number<input value={form.e_code || ""} onChange={(event) => set("e_code", event.target.value)} maxLength={32} /></label>
        <label>Name *<input value={form.name || ""} onChange={(event) => set("name", event.target.value)} required maxLength={180} /></label>
        <label>Alternative names<input value={form.alternative_names || ""} onChange={(event) => set("alternative_names", event.target.value)} /></label>
        <label>Functional class *<input value={form.functional_class || ""} onChange={(event) => set("functional_class", event.target.value)} required /></label>
        <label>Dietary considerations<input value={form.dietary_considerations || ""} onChange={(event) => set("dietary_considerations", event.target.value)} /></label>
        <label className="form-span">Processing purpose *<textarea value={form.purpose_explanation || ""} onChange={(event) => set("purpose_explanation", event.target.value)} required /></label>
        <label className="form-span">Evidence references (comma separated)<input value={form.evidence_references || ""} onChange={(event) => set("evidence_references", event.target.value)} /></label>
      </>}
      {type === "allergens" && <>
        <label>Code *<input value={form.code || ""} onChange={(event) => set("code", event.target.value)} required maxLength={64} /></label>
        <label>Name *<input value={form.name || ""} onChange={(event) => set("name", event.target.value)} required maxLength={120} /></label>
        <label>Category<input value={form.category || ""} onChange={(event) => set("category", event.target.value)} /></label>
        <label>Aliases<input value={form.synonyms || ""} onChange={(event) => set("synonyms", event.target.value)} /></label>
        <label>Associated ingredients<input value={form.associated_ingredients || ""} onChange={(event) => set("associated_ingredients", event.target.value)} /></label>
        <label>Explicit declarations<input value={form.explicit_declarations || ""} onChange={(event) => set("explicit_declarations", event.target.value)} /></label>
        <label className="form-span">Precautionary declarations<input value={form.precautionary_declarations || ""} onChange={(event) => set("precautionary_declarations", event.target.value)} /></label>
        <label className="form-span">Evidence references (comma separated)<input value={form.evidence_references || ""} onChange={(event) => set("evidence_references", event.target.value)} /></label>
      </>}
      <label>Verification status<select value={form.verification_status || "provisional"} onChange={(event) => set("verification_status", event.target.value)}><option value="provisional">Provisional</option><option value="verified">Verified</option><option value="unverified">Unverified</option></select></label>
      {error && <div className="form-error form-span" role="alert"><span>!</span>{error}</div>}
      <div className="dialog-actions form-span"><button type="button" className="button button-secondary" onClick={onCancel} disabled={busy}>Cancel</button><button className="button button-primary" type="submit" disabled={busy}>Save {title}</button></div>
    </form>
  </section></div>;
}

function KnowledgePage({ type }) {
  const { request, permissions } = useAuth();
  const [page, setPage] = useState({ items: [], total: 0, offset: 0, limit: 25 });
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [form, setForm] = useState(null);
  const [archive, setArchive] = useState(null);
  const writePermission = type === "ingredients" ? "ingredients:write" : type === "additives" ? "additives:write" : "allergens:write";

  const load = useCallback(async (offset = 0) => {
    setLoading(true); setError("");
    const params = new URLSearchParams({ offset: String(offset), limit: "25" });
    if (q.trim()) params.set("q", q.trim());
    try { setPage(await request(`/admin/${type}?${params}`)); } catch (err) { setError(err.message); } finally { setLoading(false); }
  }, [q, request, type]);
  useEffect(() => { load(0); }, [load]);

  async function save(body) {
    if (form?.id) await request(`/admin/${type}/${form.id}`, { method: "PUT", body });
    else await request(`/admin/${type}`, { method: "POST", body });
    setToast(`${type.slice(0, -1)} saved and synchronized.`); setForm(null); await load(page.offset);
  }
  async function confirmArchive() {
    try { await request(`/admin/${type}/${archive.id}/archive`, { method: "POST" }); setToast(`${type.slice(0, -1)} archived safely.`); await load(page.offset); }
    catch (err) { setToast(err.message); } setArchive(null);
  }
  const title = type === "ingredients" ? "Ingredients" : type === "additives" ? "Food additives" : "Allergens";
  return <section className="content-page"><div className="page-intro page-intro-row"><div><p className="eyebrow">KNOWLEDGE BASE</p><h1>{title}</h1><p>Approved administrator entries are synchronized into active food analysis screening.</p></div>{permissions.includes(writePermission) && <button className="button button-primary" onClick={() => setForm({})}>Create {type === "ingredients" ? "ingredient" : type === "additives" ? "additive" : "allergen"}</button>}</div>
    {toast && <Toast message={toast} onClose={() => setToast("")} />}
    <section className="panel"><div className="audit-filters"><label>Search<input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Name or code" /></label><button className="button button-primary" onClick={() => load(0)}><Icon name="search" size={15} />Search</button></div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading {title.toLowerCase()}…</div> : error ? <div className="inline-error">{error}</div> : <><div className="table-scroll"><table className="data-table"><thead><tr><th>{type === "additives" ? "Code" : "Name"}</th><th>Details</th><th>Verification</th><th>Updated</th><th>Actions</th></tr></thead><tbody>{page.items.map((row) => <tr key={row.id}><td><strong>{type === "ingredients" ? row.canonical_name : type === "additives" ? row.code : row.code}</strong><small>{type === "ingredients" ? row.category : type === "additives" ? row.name : row.name}</small></td><td>{type === "ingredients" ? row.description || "No description" : type === "additives" ? row.functional_class : row.category || "No category"}</td><td><StatusPill status={row.verification_status} /></td><td>{new Date(row.updated_at).toLocaleDateString()}</td><td><div className="row-actions">{permissions.includes(writePermission) && <><button className="text-button" onClick={() => setForm(row)}>Edit</button><button className="text-button text-danger" disabled={row.is_archived} onClick={() => setArchive(row)}>{row.is_archived ? "Archived" : "Archive"}</button></>}</div></td></tr>)}</tbody></table></div>{!page.items.length && <EmptyInline>No records match this view.</EmptyInline>}<div className="pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.limit, page.total)} of ${page.total}` : "No records"}</span><div><button className="button button-secondary" disabled={page.offset === 0} onClick={() => load(page.offset - page.limit)}>Previous</button><button className="button button-secondary" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Next</button></div></div></>}
    </section>{form && <ReferenceForm type={type} initial={form.id ? form : null} onCancel={() => setForm(null)} onSave={save} />}{archive && <ConfirmDialog title={`Archive ${archive.canonical_name || archive.code}?`} body="Archived knowledge entries are excluded from active analysis matching while retaining database history." confirmLabel="Archive" onCancel={() => setArchive(null)} onConfirm={confirmArchive} />}
  </section>;
}

function NutritionCorrectionsPage() {
  const { request, permissions } = useAuth();
  const [page, setPage] = useState({ items: [], total: 0, offset: 0, limit: 25 });
  const [statusFilter, setStatusFilter] = useState("pending");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [pending, setPending] = useState(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async (offset = 0) => {
    setLoading(true); setError("");
    const params = new URLSearchParams({ offset: String(offset), limit: "25", status: statusFilter });
    try { setPage(await request(`/admin/nutrition-corrections?${params}`)); } catch (err) { setError(err.message); } finally { setLoading(false); }
  }, [statusFilter, request]);
  useEffect(() => { load(0); }, [load]);
  async function review(decision) {
    if (!pending) return;
    try {
      await request(`/admin/nutrition-corrections/${pending.id}/${decision}`, { method: "POST", body: { review_reason: reason } });
      setToast(`Nutrition correction ${decision === "approve" ? "approved" : "rejected"}.`);
      await load(page.offset);
    } catch (err) { setToast(err.message); }
    setPending(null); setReason("");
  }

  return <section className="content-page"><div className="page-intro"><p className="eyebrow">DATA QUALITY REVIEW</p><h1>Nutrition corrections</h1><p>Review original and proposed values, evidence, units and bases before changing product records.</p></div>{toast && <Toast message={toast} onClose={() => setToast("")} />}
    <section className="panel"><div className="audit-filters"><label>Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="pending">Pending</option><option value="approved">Approved</option><option value="rejected">Rejected</option><option value="all">All</option></select></label></div>
      {loading ? <div className="inline-loading"><span className="spinner" />Loading corrections…</div> : error ? <div className="inline-error">{error}</div> : <><div className="table-scroll"><table className="data-table"><thead><tr><th>Field</th><th>Original</th><th>Proposed</th><th>Unit / basis</th><th>Evidence</th><th>Status</th><th>Submitted</th><th>Actions</th></tr></thead><tbody>{page.items.map((row) => <tr key={row.id}><td><strong>{row.field_name}</strong><small>Product {String(row.product_id).slice(0, 8)}</small></td><td>{row.old_value ?? "Unavailable"}</td><td>{row.new_value}</td><td>{row.unit || "—"} / {row.basis || "—"}</td><td>{row.evidence_paths?.length ? row.evidence_paths.join(", ") : "No evidence attached"}</td><td><StatusPill status={row.status} /></td><td>{new Date(row.created_at).toLocaleDateString()}</td><td>{row.status === "pending" && permissions.includes("products:write") ? <div className="row-actions"><button className="text-button" onClick={() => { setPending(row); setReason(""); }}>Approve</button><button className="text-button text-danger" onClick={() => { setPending({ ...row, decision: "reject" }); setReason(""); }}>Reject</button></div> : <small>{row.review_reason || "Reviewed"}</small>}</td></tr>)}</tbody></table></div>{!page.items.length && <EmptyInline>No nutrition corrections match this view.</EmptyInline>}<div className="pagination"><span>{page.total ? `${page.offset + 1}–${Math.min(page.offset + page.limit, page.total)} of ${page.total}` : "No corrections"}</span><div><button className="button button-secondary" disabled={page.offset === 0} onClick={() => load(page.offset - page.limit)}>Previous</button><button className="button button-secondary" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Next</button></div></div></>}
    </section>
    {pending && <div className="dialog-backdrop"><section className="confirm-dialog" role="alertdialog"><h2>{pending.decision === "reject" ? "Reject correction?" : "Approve correction?"}</h2><p>{pending.decision === "reject" ? "The proposed value will remain unapplied." : "The approved value will update the product record and preserve source provenance."}</p><label className="management-label">Review reason<textarea value={reason} onChange={(event) => setReason(event.target.value)} minLength={3} maxLength={2000} required /></label><div className="dialog-actions"><button className="button button-secondary" onClick={() => setPending(null)}>Cancel</button><button className={`button ${pending.decision === "reject" ? "button-danger" : "button-primary"}`} disabled={reason.trim().length < 3} onClick={() => review(pending.decision === "reject" ? "reject" : "approve")}>{pending.decision === "reject" ? "Reject" : "Approve"}</button></div></section></div>}
  </section>;
}

export default function AppRoutes() {
  const { status, permissions } = useAuth();
  return <Routes>
    <Route path="/login" element={status === "authenticated" ? <Navigate to="/dashboard" replace /> : <LoginPage />} />
    <Route element={<ProtectedRoute />}>
      <Route element={<AdminShell />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="complaints" element={permissions.includes("complaints:read") ? <SupportList key="complaints" mode="complaints" /> : <AccessDeniedPage />} />
        <Route path="reports" element={permissions.includes("support_reports:read") ? <SupportList key="reports" mode="reports" /> : <AccessDeniedPage />} />
        <Route path="notifications" element={permissions.includes("notifications:oversight") ? <SupportList key="notifications" mode="notifications" /> : <AccessDeniedPage />} />
        <Route path="analytics" element={permissions.includes("support_analytics:read") ? <SupportList key="analytics" mode="analytics" /> : <AccessDeniedPage />} />
        <Route path="complaints/:id" element={permissions.includes("complaints:read") ? <SupportDetail mode="complaints" /> : <AccessDeniedPage />} />
        <Route path="reports/:id" element={permissions.includes("support_reports:read") ? <SupportDetail mode="reports" /> : <AccessDeniedPage />} />
        <Route path="sessions" element={<SessionsPage />} />
        <Route path="releases" element={permissions.includes("releases:read") ? <PublishingList /> : <AccessDeniedPage />} />
        <Route path="releases/new" element={permissions.includes("releases:write") ? <CreatePublishing mode="releases" /> : <AccessDeniedPage />} />
        <Route path="releases/:id" element={permissions.includes("releases:read") ? <ReleaseDetail /> : <AccessDeniedPage />} />
        <Route path="website" element={permissions.includes("content:read") ? <PublishingList key="website" mode="content" /> : <AccessDeniedPage />} />
        <Route path="faqs" element={permissions.includes("content:read") ? <PublishingList key="faqs" mode="content" kind="faq" /> : <AccessDeniedPage />} />
        <Route path="privacy-policy" element={permissions.includes("content:read") ? <PublishingList key="privacy" mode="content" kind="privacy" /> : <AccessDeniedPage />} />
        <Route path="terms" element={permissions.includes("content:read") ? <PublishingList key="terms" mode="content" kind="terms" /> : <AccessDeniedPage />} />
        <Route path="website/new" element={permissions.includes("content:write") ? <CreatePublishing mode="content" /> : <AccessDeniedPage />} />
        <Route path="website/:slug" element={permissions.includes("content:read") ? <ContentDetail /> : <AccessDeniedPage />} />
        <Route path="publishing-analytics" element={permissions.includes("publishing:analytics") ? <PublishingAnalytics /> : <AccessDeniedPage />} />
        <Route path="rules" element={permissions.includes("recommendations:read") ? <GovernancePage mode="rules" /> : <AccessDeniedPage />} />
        <Route path="models" element={permissions.includes("ml_models:read") ? <GovernancePage mode="models" /> : <AccessDeniedPage />} />
        <Route path="results" element={permissions.includes("ml_models:read") ? <GovernancePage mode="results" /> : <AccessDeniedPage />} />
        <Route path="audit-logs" element={permissions.includes("audit:read") ? <AuditLogsPage /> : <AccessDeniedPage />} />
        <Route path="administrators" element={permissions.includes("administrators:read") ? <AdministratorsPage /> : <AccessDeniedPage />} />
        <Route path="customers" element={permissions.includes("administrators:read") ? <CustomersPage /> : <AccessDeniedPage />} />
        <Route path="products" element={permissions.includes("products:read") ? <ProductsPage /> : <AccessDeniedPage />} />
        <Route path="ingredients" element={permissions.includes("ingredients:read") ? <KnowledgePage type="ingredients" /> : <AccessDeniedPage />} />
        <Route path="additives" element={permissions.includes("additives:read") ? <KnowledgePage type="additives" /> : <AccessDeniedPage />} />
        <Route path="allergens" element={permissions.includes("allergens:read") ? <KnowledgePage type="allergens" /> : <AccessDeniedPage />} />
        <Route path="nutrition-corrections" element={permissions.includes("products:read") ? <NutritionCorrectionsPage /> : <AccessDeniedPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Route>
  </Routes>;
}
