import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useNavigate } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AppRoutes from "./App.jsx";
import { AuthProvider } from "./auth.jsx";

const admin = {
  id: "5c0a9f73-0d20-4ed5-8c50-02d0bb130d43",
  name: "Asha Admin",
  email: "asha@example.com",
  role: "super_admin",
  is_active: true,
  created_at: "2026-12-01T10:00:00Z",
};
const permissions = ["dashboard:read", "system:health", "audit:read", "administrators:read", "administrators:write", "sessions:read", "sessions:revoke"];
const loginBody = { access_token: "ephemeral-access-token", expires_in_minutes: 30, administrator: admin, permissions };
const dashboardBody = {
  generated_at: "2026-12-09T10:00:00Z",
  metrics: [{ key: "customers_total", label: "Registered customers", value: 0, status: "available", definition: "Customer accounts stored." }],
  recommendation_distribution: [
    { verdict: "BUY — CONDITIONAL CHOICE", count: 0 },
    { verdict: "BUY WITH CAUTION", count: 0 },
    { verdict: "AVOID BUYING", count: 0 },
    { verdict: "VERIFY BEFORE BUYING", count: 0 },
  ],
  analysis_activity: Array.from({ length: 14 }, (_, index) => ({ date: `2026-12-${String(index + 1).padStart(2, "0")}`, total: 0, barcode: 0, ocr: 0 })),
  complaint_status: [{ status: "Submitted", count: 0 }, { status: "Under review", count: 0 }, { status: "Resolved", count: 0 }],
  recent_activities: [],
  active_models: [
    { model_name: "nova_tfidf_logreg", version: "v1.0.0", dataset_source: "registry", available: true, metrics: { accuracy: 0.86, macro_f1: 0.84 }, limitation: "Prototype estimate." },
    { model_name: "nutrition_rf", version: "v1.0.0", dataset_source: "registry", available: true, metrics: { accuracy: 0.81, macro_f1: 0.80 }, limitation: "Prototype estimate." },
  ],
};
const healthBody = {
  backend: { status: "ok", detail: "API responding." },
  database: { status: "ok", detail: "Database query succeeded." },
  ocr_engines: { status: "ok" },
  active_models: dashboardBody.active_models,
  generated_at: "2026-12-09T10:00:00Z",
};

function jsonResponse(body, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

function TestRouteDriver() {
  const navigate = useNavigate();
  return <button type="button" onClick={() => navigate("/audit-logs")}>Open audit route directly</button>;
}

function renderRoutes(initialEntry = "/login", directNavigation = false) {
  return render(<MemoryRouter initialEntries={[initialEntry]}><AuthProvider>{directNavigation && <TestRouteDriver />}<AppRoutes /></AuthProvider></MemoryRouter>);
}

async function fillLogin(email = "asha@example.com", password = "SecureAdminPass!2026") {
  await screen.findByRole("heading", { name: "Welcome back" });
  fireEvent.change(screen.getByLabelText("Email address"), { target: { value: email } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: password } });
}

function defaultFetch({ loginStatus = 200, permissions: rolePermissions = permissions } = {}) {
  globalThis.fetch.mockImplementation(async (url) => {
    if (url.endsWith("/admin/auth/renew")) return jsonResponse({ detail: "No active session." }, 401);
    if (url.endsWith("/admin/auth/login")) return jsonResponse(loginStatus === 200 ? { ...loginBody, permissions: rolePermissions } : { detail: "Invalid administrator email or password." }, loginStatus);
    if (url.endsWith("/admin/dashboard/metrics")) return jsonResponse(dashboardBody);
    if (url.endsWith("/admin/dashboard/health")) return jsonResponse(healthBody);
    if (url.includes("/admin/customers")) return jsonResponse({
      items: [{
        id: "b5d48b0a-7b9f-49f1-a9c1-cf7efc54a720",
        name: "Test Customer",
        email: "test.customer@example.com",
        phone_masked: "91••••••3210",
        created_at: "2026-12-01T10:00:00Z",
        updated_at: "2026-12-09T10:00:00Z",
        is_active: true,
        is_email_verified: true,
        last_activity_at: "2026-12-09T09:00:00Z",
      }],
      total: 1,
      offset: 0,
      limit: 25,
    });
    if (url.endsWith("/admin/auth/logout")) return jsonResponse({ message: "Administrator session ended." });
    return jsonResponse({ detail: "Not found." }, 404);
  });
}

describe("administrator console", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  it("shows backend authentication errors and keeps credentials in the form only", async () => {
    defaultFetch({ loginStatus: 401 });
    renderRoutes();
    await fillLogin();
    fireEvent.click(screen.getByRole("button", { name: /sign in securely/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid administrator email or password.");
    expect(screen.getByLabelText("Password")).toHaveValue("SecureAdminPass!2026");
    expect(screen.queryByText("Dashboard")).not.toBeInTheDocument();
  });

  it("redirects an unauthenticated administrator route to the login form", async () => {
    defaultFetch();
    renderRoutes("/audit-logs");
    expect(await screen.findByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
  });

  it("loads real dashboard responses and renders honest empty states", async () => {
    defaultFetch();
    renderRoutes();
    await fillLogin();
    fireEvent.click(screen.getByRole("button", { name: /sign in securely/i }));
    expect(await screen.findByRole("heading", { name: /Food analysis activity/i })).toBeInTheDocument();
    expect(screen.getByText("No persisted scan activity in the last 14 days.")).toBeInTheDocument();
    expect(screen.getByText("No recommendation records are available yet.")).toBeInTheDocument();
    expect(screen.getByText("Database connectivity")).toBeInTheDocument();
    expect(screen.getByText("NOVA classification")).toBeInTheDocument();
    expect(screen.getByText("86.00%")).toBeInTheDocument();
    expect(globalThis.fetch).toHaveBeenCalledWith(expect.stringContaining("/admin/dashboard/metrics"), expect.objectContaining({ credentials: "include", cache: "no-store" }));
  });

  it("opens the customer management route and renders masked customer data", async () => {
    defaultFetch();
    renderRoutes();
    await fillLogin();
    fireEvent.click(screen.getByRole("button", { name: /sign in securely/i }));
    await screen.findByRole("heading", { name: /Food analysis activity/i });
    fireEvent.click(screen.getByRole("link", { name: "Customers" }));
    expect(await screen.findByRole("heading", { name: "Customers" })).toBeInTheDocument();
    expect(await screen.findByText("Test Customer")).toBeInTheDocument();
    expect(screen.getByText("91••••••3210")).toBeInTheDocument();
  });

  it("shows the protected-route permission state for a role without audit access", async () => {
    const analystPermissions = ["dashboard:read", "analytics:read", "system:health", "reports:read", "ml_models:read", "sessions:read", "sessions:revoke"];
    defaultFetch({ permissions: analystPermissions });
    renderRoutes("/login", true);
    await fillLogin();
    fireEvent.click(screen.getByRole("button", { name: /sign in securely/i }));
    await screen.findByRole("heading", { name: /Food analysis activity/i });
    fireEvent.click(screen.getByRole("button", { name: "Open audit route directly" }));
    expect(await screen.findByRole("heading", { name: "Access restricted" })).toBeInTheDocument();
    expect(screen.getByText(/does not have permission/i)).toBeInTheDocument();
  });

  it("ends the administrator session through the backend logout route", async () => {
    defaultFetch();
    renderRoutes();
    await fillLogin();
    fireEvent.click(screen.getByRole("button", { name: /sign in securely/i }));
    await screen.findByRole("heading", { name: /Food analysis activity/i });
    fireEvent.click(screen.getByRole("button", { name: "Open administrator menu" }));
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument());
    expect(globalThis.fetch).toHaveBeenCalledWith(expect.stringContaining("/admin/auth/logout"), expect.objectContaining({ method: "POST", credentials: "include" }));
  });

  it("shows a loading skeleton while dashboard data is pending", async () => {
    let resolveDashboard;
    globalThis.fetch.mockImplementation(async (url) => {
      if (url.endsWith("/admin/auth/renew")) return jsonResponse({ detail: "No active session." }, 401);
      if (url.endsWith("/admin/auth/login")) return jsonResponse(loginBody);
      if (url.endsWith("/admin/dashboard/metrics")) return new Promise((resolve) => { resolveDashboard = resolve; });
      if (url.endsWith("/admin/dashboard/health")) return jsonResponse(healthBody);
      return jsonResponse({}, 200);
    });
    renderRoutes();
    await fillLogin();
    fireEvent.click(screen.getByRole("button", { name: /sign in securely/i }));
    expect(await screen.findByRole("status", { name: "Loading dashboard" })).toBeInTheDocument();
    resolveDashboard(jsonResponse(dashboardBody));
    expect(await screen.findByRole("heading", { name: /Food analysis activity/i })).toBeInTheDocument();
  });
});
