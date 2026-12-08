import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { adminApi, readCsrfCookie } from "./api.js";
import { AuthContext } from "./authContext.js";

export function AuthProvider({ children }) {
  const [status, setStatus] = useState("checking");
  const [administrator, setAdministrator] = useState(null);
  const [permissions, setPermissions] = useState([]);
  const tokenRef = useRef(null);
  const renewRef = useRef(null);

  const acceptSession = useCallback((data) => {
    tokenRef.current = data.access_token;
    setAdministrator(data.administrator);
    setPermissions(data.permissions || []);
    setStatus("authenticated");
  }, []);

  const renewSession = useCallback(() => {
    if (renewRef.current) return renewRef.current;
    const pending = adminApi("/admin/auth/renew", {
      method: "POST",
      headers: { "X-CSRF-Token": readCsrfCookie() },
    }).then((data) => {
      acceptSession(data);
      return data;
    });
    renewRef.current = pending;
    pending.finally(() => {
      if (renewRef.current === pending) renewRef.current = null;
    }).catch(() => {});
    return pending;
  }, [acceptSession]);

  useEffect(() => {
    let active = true;
    renewSession().catch(() => {
      if (active) {
        tokenRef.current = null;
        setAdministrator(null);
        setPermissions([]);
        setStatus("anonymous");
      }
    });
    return () => { active = false; };
  }, [renewSession]);

  const login = useCallback(async (email, password) => {
    const data = await adminApi("/admin/auth/login", {
      method: "POST",
      body: { email: email.trim(), password, device_info: "SmartFood AI Admin Web" },
    });
    acceptSession(data);
    return data;
  }, [acceptSession]);

  const logout = useCallback(async () => {
    try {
      await adminApi("/admin/auth/logout", {
        method: "POST",
        headers: { "X-CSRF-Token": readCsrfCookie() },
      });
    } finally {
      tokenRef.current = null;
      setAdministrator(null);
      setPermissions([]);
      setStatus("anonymous");
    }
  }, []);

  const request = useCallback(async (path, options = {}) => {
    try {
      return await adminApi(path, { ...options, token: tokenRef.current });
    } catch (error) {
      if (error.status !== 401 || path.startsWith("/admin/auth/")) throw error;
      try {
        const renewed = await renewSession();
        return await adminApi(path, { ...options, token: renewed.access_token });
      } catch (renewError) {
        tokenRef.current = null;
        setAdministrator(null);
        setPermissions([]);
        setStatus("anonymous");
        throw renewError;
      }
    }
  }, [renewSession]);

  const value = useMemo(() => ({ status, administrator, permissions, login, logout, request }), [status, administrator, permissions, login, logout, request]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
