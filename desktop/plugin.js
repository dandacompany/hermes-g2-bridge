import { ROUTES_AREA, SIDEBAR_NAV_AREA, host as sdkHost, useValue } from "@hermes/plugin-sdk";
import { createElement as h, useState, useEffect, useRef } from "react";

const ALIAS_RE = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const MANUAL_SWITCH_GUIDE =
  "Open the default agent's Bot Chat on this same machine, then return to G2 Bridge and click Refresh.";
const EMPTY_ATOM = {
  value: null,
  get: () => null,
  listen: () => () => {},
  subscribe: () => () => {},
};

function readAtom(atom) {
  return atom && typeof atom.get === "function" && typeof atom.listen === "function"
    ? atom
    : EMPTY_ATOM;
}

function readLiveScope() {
  const state = sdkHost && sdkHost.state ? sdkHost.state : null;
  const owner =
    state && state.focusedSessionOwner && typeof state.focusedSessionOwner.get === "function"
      ? state.focusedSessionOwner.get()
      : null;
  const conn =
    state && state.connectionId && typeof state.connectionId.get === "function"
      ? state.connectionId.get()
      : null;
  const prof =
    state && state.profile && typeof state.profile.get === "function"
      ? state.profile.get()
      : null;
  const liveProfile =
    owner && typeof owner.profile === "string" && owner.profile
      ? owner.profile
      : typeof prof === "string"
      ? prof
      : "";
  const liveConnectionId =
    owner && typeof owner.connectionId === "string" && owner.connectionId
      ? owner.connectionId
      : typeof conn === "string"
      ? conn
      : "";
  return { owner, liveConnectionId, liveProfile };
}

function isScopeCurrent(expectedConnectionId, expectedProfile) {
  const { liveConnectionId, liveProfile } = readLiveScope();
  return liveConnectionId === expectedConnectionId && liveProfile === expectedProfile;
}

const CSS = `
.g2b-root {
  max-width: 780px;
  margin: 0 auto;
  padding: 24px 28px 36px;
  color: var(--ui-text-primary, CanvasText);
  background: var(--ui-bg-primary, transparent);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  font-size: 13px;
  line-height: 1.45;
  box-sizing: border-box;
}
.g2b-root *, .g2b-root *::before, .g2b-root *::after { box-sizing: border-box; }
.g2b-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
  flex-wrap: wrap;
}
.g2b-title-group { display: flex; flex-direction: column; gap: 3px; }
.g2b-title {
  margin: 0;
  font-size: 19px;
  font-weight: 650;
  letter-spacing: -0.015em;
  display: flex;
  align-items: center;
  gap: 10px;
}
.g2b-sub {
  margin: 0;
  font-size: 12px;
  color: var(--ui-text-secondary, rgba(127, 127, 127, 0.9));
}
.g2b-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.02em;
  border: 1px solid rgba(127, 127, 127, 0.24);
  background: var(--ui-bg-secondary, rgba(127, 127, 127, 0.08));
}
.g2b-pill-on {
  color: #0d9488;
  border-color: rgba(13, 148, 136, 0.42);
  background: rgba(13, 148, 136, 0.12);
}
.g2b-pill-warn {
  color: #d97706;
  border-color: rgba(217, 119, 6, 0.4);
  background: rgba(217, 119, 6, 0.11);
}
.g2b-pill-error {
  color: #dc2626;
  border-color: rgba(220, 38, 38, 0.4);
  background: rgba(220, 38, 38, 0.1);
}
.g2b-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}
.g2b-actions { display: flex; align-items: center; gap: 8px; }
.g2b-btn {
  appearance: none;
  border: 1px solid rgba(127, 127, 127, 0.28);
  background: var(--ui-bg-secondary, rgba(127, 127, 127, 0.09));
  color: var(--ui-text-primary, CanvasText);
  border-radius: 7px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.14s ease, border-color 0.14s ease, opacity 0.14s ease;
}
.g2b-btn:hover:not(:disabled) {
  border-color: rgba(13, 148, 136, 0.55);
  background: rgba(13, 148, 136, 0.1);
}
.g2b-btn:focus-visible {
  outline: 2px solid #0d9488;
  outline-offset: 1px;
}
.g2b-btn:disabled { opacity: 0.45; cursor: not-allowed; }
.g2b-btn-primary {
  background: #0d9488;
  border-color: #0d9488;
  color: #ffffff;
}
.g2b-btn-primary:hover:not(:disabled) {
  background: #0f766e;
  border-color: #0f766e;
}
.g2b-btn-stop {
  color: #dc2626;
  border-color: rgba(220, 38, 38, 0.36);
  background: rgba(220, 38, 38, 0.08);
}
.g2b-btn-stop:hover:not(:disabled) {
  border-color: rgba(220, 38, 38, 0.65);
  background: rgba(220, 38, 38, 0.15);
}
.g2b-btn-sm { padding: 4px 9px; font-size: 11px; }
.g2b-card {
  background: var(--ui-bg-secondary, rgba(127, 127, 127, 0.05));
  border: 1px solid rgba(127, 127, 127, 0.2);
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 14px;
}
.g2b-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}
.g2b-card-title {
  margin: 0;
  font-size: 13px;
  font-weight: 650;
}
.g2b-grid {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(110px, 1fr);
  gap: 12px;
}
.g2b-field { display: flex; flex-direction: column; gap: 5px; }
.g2b-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--ui-text-secondary, rgba(127, 127, 127, 0.92));
}
.g2b-input {
  width: 100%;
  padding: 7px 10px;
  border-radius: 7px;
  border: 1px solid rgba(127, 127, 127, 0.28);
  background: var(--ui-bg-primary, Canvas);
  color: var(--ui-text-primary, CanvasText);
  font-size: 12.5px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.g2b-input:focus {
  outline: none;
  border-color: #0d9488;
  box-shadow: 0 0 0 2px rgba(13, 148, 136, 0.18);
}
.g2b-input:disabled { opacity: 0.55; cursor: not-allowed; }
.g2b-hint {
  font-size: 11.5px;
  color: var(--ui-text-secondary, rgba(127, 127, 127, 0.88));
  margin: 0;
}
.g2b-list { display: flex; flex-direction: column; gap: 8px; }
.g2b-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid rgba(127, 127, 127, 0.16);
  background: var(--ui-bg-primary, rgba(127, 127, 127, 0.03));
}
.g2b-check {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  font-weight: 550;
  min-width: 0;
}
.g2b-check input { accent-color: #0d9488; cursor: pointer; }
.g2b-alias-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 190px;
}
.g2b-alias-wrap .g2b-input { padding: 5px 8px; font-size: 12px; }
.g2b-url-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 10px;
  border-radius: 7px;
  border: 1px solid rgba(127, 127, 127, 0.16);
  background: var(--ui-bg-primary, rgba(127, 127, 127, 0.03));
}
.g2b-code {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11.5px;
  word-break: break-all;
}
.g2b-error {
  padding: 10px 12px;
  margin-bottom: 14px;
  border-radius: 8px;
  border: 1px solid rgba(220, 38, 38, 0.4);
  background: rgba(220, 38, 38, 0.1);
  color: #dc2626;
  font-size: 12px;
  font-weight: 500;
}
.g2b-switch-box {
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: flex-start;
}
.g2b-notice {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 12px;
  color: var(--ui-text-secondary, rgba(127, 127, 127, 0.92));
}
.g2b-notice strong { color: var(--ui-text-primary, CanvasText); }
`;

function defaultAlias(profile) {
  const cleaned = String(profile || "")
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || "bot";
}

function isValidHost(value) {
  const host = String(value || "").trim();
  if (host === "127.0.0.1") return true;
  const parts = host.split(".");
  if (parts.length !== 4) return false;
  const nums = [];
  for (const part of parts) {
    if (!/^(0|[1-9]\d{0,2})$/.test(part)) return false;
    const n = Number(part);
    if (n < 0 || n > 255) return false;
    nums.push(n);
  }
  return nums[0] === 100 && nums[1] >= 64 && nums[1] <= 127;
}

function parsePort(value) {
  const raw = String(value ?? "").trim();
  if (!/^\d+$/.test(raw)) return null;
  const n = Number(raw);
  return Number.isInteger(n) && (n === 0 || n >= 1024) && n <= 65535 ? n : null;
}

function extractHttpStatus(err) {
  const direct = Number(err && (err.status ?? err.statusCode));
  if (Number.isInteger(direct) && direct >= 100 && direct <= 599) return direct;
  const raw = typeof err === "string" ? err : err && typeof err.message === "string" ? err.message : "";
  const match = raw.match(/^\s*([45]\d{2})\s*:/) || raw.match(/\bHTTP(?:\/\d(?:\.\d)?)?\s+(?:error\s+)?([45]\d{2})\b/i);
  return match ? Number(match[1]) : null;
}

function classifyStatusError(err, activeProfile) {
  const code = extractHttpStatus(err);
  if (code === 404 || code === 403) {
    const canSwitch = activeProfile !== "default";
    return {
      kind: code === 404 ? "not-found" : "forbidden",
      canSwitch,
      message: canSwitch
        ? `G2 Bridge is managed from the local default profile, not the currently focused agent. ${MANUAL_SWITCH_GUIDE}`
        : "G2 Bridge is unavailable on the default profile. Confirm G2 Bridge is enabled on the local default owner profile, then click Refresh.",
    };
  }
  return {
    kind: "connection",
    canSwitch: false,
    message: "Could not reach the G2 Bridge backend. Confirm Hermes Desktop is running on this machine, then click Refresh.",
  };
}

function classifyActionError(err, action) {
  const code = extractHttpStatus(err);
  if (action === "start") {
    if (code === 409) return "G2 Bridge is already running.";
    if (code === 403) return "Enable G2 Bridge on the local default owner profile first.";
    if (code === 404) return `G2 Bridge is unavailable for the currently focused agent. ${MANUAL_SWITCH_GUIDE}`;
    if (code === 400) return "Could not start G2 Bridge. Check token, profiles, host address, and port availability.";
    return "Failed to start G2 Bridge.";
  }
  if (code === 403) return "Use the local default owner profile to stop G2 Bridge.";
  if (code === 404) return `G2 Bridge is unavailable for the currently focused agent. ${MANUAL_SWITCH_GUIDE}`;
  return "Failed to stop G2 Bridge.";
}

function sameOwner(a, b) {
  return Boolean(a && b && a.connectionId === b.connectionId && a.profile === b.profile);
}

function normalizeStatus(data) {
  if (
    !data ||
    typeof data !== "object" ||
    typeof data.running !== "boolean" ||
    typeof data.configured !== "boolean"
  ) {
    throw new Error("Invalid status payload");
  }
  const profiles = Array.isArray(data.profiles)
    ? data.profiles.filter((p) => typeof p === "string" && p.length > 0)
    : [];
  const routes = {};
  if (data.routes && typeof data.routes === "object") {
    for (const [alias, profile] of Object.entries(data.routes)) {
      if (typeof alias === "string" && typeof profile === "string") {
        routes[alias] = profile;
      }
    }
  }
  return {
    running: data.running,
    host: typeof data.host === "string" && data.host ? data.host : "127.0.0.1",
    port: typeof data.port === "number" && Number.isInteger(data.port) ? data.port : 0,
    profiles,
    routes,
    configured: data.configured,
  };
}

function buildSelection(profiles, routes) {
  const byProfile = Object.create(null);
  for (const [alias, profile] of Object.entries(routes)) {
    byProfile[profile] = alias;
  }
  const allProfiles = [...new Set([...profiles, ...Object.values(routes)])];
  const next = {};
  for (const profile of allProfiles) {
    const activeAlias = byProfile[profile];
    next[profile] = {
      selected: Boolean(activeAlias),
      alias: activeAlias || defaultAlias(profile),
    };
  }
  return next;
}

function BridgePage({ ctx, activeProfile, activeConnectionId }) {
  const [status, setStatus] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [host, setHost] = useState("");
  const [port, setPort] = useState("");
  const [selection, setSelection] = useState({});
  const [busy, setBusy] = useState(true);
  const [switching, setSwitching] = useState(false);
  const [error, setError] = useState("");
  const [copiedAlias, setCopiedAlias] = useState("");
  const mountedRef = useRef(true);
  const reqIdRef = useRef(0);

  function applyStatus(raw) {
    const next = normalizeStatus(raw);
    setStatus(next);
    setLoadError(null);
    setHost(next.host);
    setPort(String(next.port));
    setSelection(buildSelection(next.profiles, next.routes));
  }

  function applyStatusFailure(err, customMessage) {
    setStatus(null);
    setSelection({});
    setHost("");
    setPort("");
    setLoadError(
      customMessage
        ? { kind: "connection", canSwitch: false, message: customMessage }
        : classifyStatusError(err, activeProfile)
    );
  }

  async function loadStatus() {
    const reqId = ++reqIdRef.current;
    setBusy(true);
    setError("");
    try {
      const data = await ctx.rest("/status");
      if (!mountedRef.current || reqId !== reqIdRef.current) return;
      applyStatus(data);
    } catch (err) {
      if (!mountedRef.current || reqId !== reqIdRef.current) return;
      applyStatusFailure(err);
    } finally {
      if (mountedRef.current && reqId === reqIdRef.current) {
        setBusy(false);
      }
    }
  }

  useEffect(() => {
    mountedRef.current = true;
    loadStatus();
    return () => {
      mountedRef.current = false;
      reqIdRef.current += 1;
    };
  }, []);

  const profileNames = status ? [...new Set([...status.profiles, ...Object.keys(selection)])] : [];
  const locked = !status || status.running || busy || switching;

  function collectRoutes() {
    const routes = {};
    for (const profile of profileNames) {
      const entry = selection[profile];
      if (!entry || !entry.selected) continue;
      const alias = String(entry.alias || "").trim().toLowerCase();
      if (!ALIAS_RE.test(alias)) {
        return { error: `Invalid alias for "${profile}". Use lowercase letters, digits, "-" or "_".` };
      }
      if (Object.prototype.hasOwnProperty.call(routes, alias)) {
        return { error: `Duplicate alias "${alias}". Each selected profile needs a unique alias.` };
      }
      routes[alias] = profile;
    }
    if (Object.keys(routes).length === 0) {
      return { error: "Select at least one profile before starting the bridge." };
    }
    return { routes };
  }

  async function handleStart() {
    if (!status) return;
    setError("");
    if (!isScopeCurrent(activeConnectionId, activeProfile)) {
      applyStatusFailure(null, "Focused agent changed. Click Refresh to reload.");
      return;
    }
    if (!status.configured) {
      setError("Set G2_BRIDGE_TOKEN in Hermes Secrets before starting.");
      return;
    }
    const cleanHost = host.trim();
    if (!isValidHost(cleanHost)) {
      setError("Host must be loopback (127.0.0.1) or a private Tailscale IPv4 address (100.64.0.0/10).");
      return;
    }
    const parsedPort = parsePort(port);
    if (parsedPort === null) {
      setError("Use 1024–65535 or 0 for an available port.");
      return;
    }
    const collected = collectRoutes();
    if (collected.error) {
      setError(collected.error);
      return;
    }

    const reqId = ++reqIdRef.current;
    setBusy(true);
    try {
      const data = await ctx.rest("/start", {
        method: "POST",
        body: { host: cleanHost, port: Number(parsedPort), routes: collected.routes },
      });
      if (!mountedRef.current || reqId !== reqIdRef.current) return;
      applyStatus(data);
    } catch (err) {
      if (!mountedRef.current || reqId !== reqIdRef.current) return;
      const code = extractHttpStatus(err);
      if (code === 400) {
        setError(classifyActionError(err, "start"));
      } else if (code === 404 || code === 403) {
        applyStatusFailure(err);
      } else if (code === 409) {
        applyStatusFailure(err, "G2 Bridge is already running. Click Refresh to reload the current state.");
      } else {
        applyStatusFailure(err, "Could not confirm G2 Bridge state after starting. Click Refresh before trying again.");
      }
    } finally {
      if (mountedRef.current && reqId === reqIdRef.current) {
        setBusy(false);
      }
    }
  }

  async function handleStop() {
    if (!status || !status.running) return;
    setError("");
    if (!isScopeCurrent(activeConnectionId, activeProfile)) {
      applyStatusFailure(null, "Focused agent changed. Click Refresh to reload.");
      return;
    }
    const reqId = ++reqIdRef.current;
    setBusy(true);
    try {
      const data = await ctx.rest("/stop", { method: "POST" });
      if (!mountedRef.current || reqId !== reqIdRef.current) return;
      applyStatus(data);
    } catch (err) {
      if (!mountedRef.current || reqId !== reqIdRef.current) return;
      const code = extractHttpStatus(err);
      if (code === 404 || code === 403) {
        applyStatusFailure(err);
      } else {
        applyStatusFailure(err, "Could not confirm G2 Bridge state after stopping. Click Refresh before trying again.");
      }
    } finally {
      if (mountedRef.current && reqId === reqIdRef.current) {
        setBusy(false);
      }
    }
  }

  async function handleOpenAsDefault() {
    if (busy || switching) return;
    setError("");
    const ownerAtom = sdkHost && sdkHost.state && sdkHost.state.focusedSessionOwner;
    if (
      !ownerAtom ||
      typeof ownerAtom.get !== "function" ||
      typeof sdkHost.profileRoutes !== "function" ||
      typeof sdkHost.requestProfile !== "function" ||
      typeof sdkHost.openSession !== "function" ||
      typeof sdkHost.navigate !== "function"
    ) {
      setError(`Automatic switching is not supported in this Desktop version. ${MANUAL_SWITCH_GUIDE}`);
      return;
    }
    if (!isScopeCurrent(activeConnectionId, activeProfile)) {
      applyStatusFailure(null, `Focused agent changed. ${MANUAL_SWITCH_GUIDE}`);
      return;
    }

    const startOwner = ownerAtom.get();
    const storedSessionAtom = sdkHost.state && sdkHost.state.focusedStoredSessionId;
    const hasStoredSession = Boolean(storedSessionAtom && typeof storedSessionAtom.get === "function");
    const startStoredSessionId = hasStoredSession ? storedSessionAtom.get() : undefined;
    const targetConnectionId =
      startOwner && typeof startOwner.connectionId === "string" && startOwner.connectionId
        ? startOwner.connectionId
        : null;
    if (!targetConnectionId || (activeConnectionId && targetConnectionId !== activeConnectionId)) {
      setError(`Could not determine the active local machine. ${MANUAL_SWITCH_GUIDE}`);
      return;
    }

    function preOpenContextIntact() {
      return (
        sameOwner(ownerAtom.get(), startOwner) &&
        isScopeCurrent(activeConnectionId, activeProfile) &&
        (!hasStoredSession || storedSessionAtom.get() === startStoredSessionId)
      );
    }

    setSwitching(true);
    try {
      const routes = await sdkHost.profileRoutes(targetConnectionId);
      if (!mountedRef.current) return;
      if (!preOpenContextIntact()) {
        setError(`Focused session changed. ${MANUAL_SWITCH_GUIDE}`);
        return;
      }
      const matching = Array.isArray(routes)
        ? routes.filter(
            (r) =>
              r &&
              typeof r === "object" &&
              r.connectionId === targetConnectionId &&
              r.mode === "local" &&
              r.profile === "default" &&
              r.targetProfile === "default"
          )
        : [];
      if (matching.length !== 1) {
        setError(`Could not find a unique local default profile on this machine. ${MANUAL_SWITCH_GUIDE}`);
        return;
      }
      const route = matching[0];
      const listed = await sdkHost.requestProfile(route, "session.list", {
        profile: "default",
        title: "Bot Chat",
        include_hidden: true,
        limit: 2,
      });
      if (!mountedRef.current) return;
      if (!preOpenContextIntact()) {
        setError(`Focused session changed. ${MANUAL_SWITCH_GUIDE}`);
        return;
      }
      const sessions = listed && Array.isArray(listed.sessions) ? listed.sessions : null;
      if (!sessions || sessions.length !== 1) {
        setError(`Could not find an existing default Bot Chat on this machine. ${MANUAL_SWITCH_GUIDE}`);
        return;
      }
      const row = sessions[0];
      const sid = row && typeof row.session_id === "string" ? row.session_id : "";
      const validRow =
        Boolean(row && typeof row === "object") &&
        typeof row.id === "string" &&
        row.id.length > 0 &&
        sid.length > 0 &&
        row.resolved_id === sid &&
        row.root_title === "Bot Chat" &&
        (row.source === "gui" || row.source === "local");
      if (!validRow) {
        setError(`Could not verify the default Bot Chat session. ${MANUAL_SWITCH_GUIDE}`);
        return;
      }

      await sdkHost.openSession(sid, {
        route,
        profile: "default",
        intent: "tab",
        workspaceMode: "bots",
        workspaceOwnerKey: `bot:${route.connectionId}::default`,
        keepAllProfilesScope: true,
        awaitHydration: true,
      });

      const afterOwner = ownerAtom.get();
      if (!afterOwner || afterOwner.connectionId !== route.connectionId || afterOwner.profile !== "default") {
        if (mountedRef.current) {
          setError(`Focused agent changed before switching completed. ${MANUAL_SWITCH_GUIDE}`);
        }
        return;
      }
      if (hasStoredSession && storedSessionAtom.get() !== sid) {
        if (mountedRef.current) {
          setError(`Focused session changed before switching completed. ${MANUAL_SWITCH_GUIDE}`);
        }
        return;
      }
      await sdkHost.navigate("/g2-bridge");
    } catch {
      if (mountedRef.current) {
        setError(`Could not switch to the local default profile automatically. ${MANUAL_SWITCH_GUIDE}`);
      }
    } finally {
      if (mountedRef.current) {
        setSwitching(false);
      }
    }
  }

  async function handleCopy(alias, url) {
    setError("");
    try {
      const ok = Boolean(await ctx.os.writeClipboard(url));
      if (ok) {
        setCopiedAlias(alias);
        setTimeout(() => {
          if (mountedRef.current) setCopiedAlias((cur) => (cur === alias ? "" : cur));
        }, 1800);
      } else {
        setError("Failed to copy URL to clipboard.");
      }
    } catch {
      setError("Failed to copy URL to clipboard.");
    }
  }

  function toggleProfile(profile, checked) {
    setSelection((prev) => ({
      ...prev,
      [profile]: {
        selected: checked,
        alias: prev[profile]?.alias || defaultAlias(profile),
      },
    }));
  }

  function updateAlias(profile, value) {
    setSelection((prev) => ({
      ...prev,
      [profile]: {
        selected: Boolean(prev[profile]?.selected),
        alias: value,
      },
    }));
  }

  const headerPillClass = status
    ? `g2b-pill ${status.running ? "g2b-pill-on" : ""}`
    : loadError
    ? "g2b-pill g2b-pill-error"
    : "g2b-pill";
  const headerPillLabel = status
    ? status.running
      ? `ON · ${status.host}:${status.port}`
      : "OFF"
    : loadError
    ? "Connection Error"
    : "Loading...";

  const previewHost = status ? (status.running ? status.host : host.trim() || "127.0.0.1") : "";
  const previewPort = status ? (status.running ? status.port : parsePort(port)) : null;
  const previewEntries = !status
    ? []
    : status.running
    ? Object.entries(status.routes)
    : profileNames
        .filter((p) => selection[p]?.selected && selection[p]?.alias?.trim())
        .map((p) => [selection[p].alias.trim().toLowerCase(), p]);

  return h(
    "div",
    { className: "g2b-root" },
    h("style", null, CSS),
    h(
      "div",
      { className: "g2b-header" },
      h(
        "div",
        { className: "g2b-title-group" },
        h(
          "h1",
          { className: "g2b-title" },
          "G2 Bridge",
          h("span", { className: headerPillClass }, h("span", { className: "g2b-dot" }), headerPillLabel)
        ),
        h("p", { className: "g2b-sub" }, "Local listener bridging selected Hermes main Bot Chats.")
      ),
      h(
        "div",
        { className: "g2b-actions" },
        h(
          "button",
          {
            type: "button",
            className: "g2b-btn g2b-btn-primary",
            disabled: !status || busy || switching || status.running || !status.configured,
            onClick: handleStart,
          },
          "Turn ON"
        ),
        h(
          "button",
          {
            type: "button",
            className: "g2b-btn g2b-btn-stop",
            disabled: !status || busy || switching || !status.running,
            onClick: handleStop,
          },
          "Turn OFF"
        ),
        h(
          "button",
          {
            type: "button",
            className: "g2b-btn",
            disabled: busy || switching,
            onClick: loadStatus,
          },
          "Refresh"
        )
      )
    ),
    error ? h("div", { className: "g2b-error", role: "alert" }, error) : null,
    !status
      ? h(
          "section",
          { className: "g2b-card g2b-switch-box" },
          loadError
            ? h("div", { className: "g2b-error", role: "alert", style: { marginBottom: 0, width: "100%" } }, loadError.message)
            : h("p", { className: "g2b-hint" }, "Checking G2 Bridge status..."),
          loadError && loadError.canSwitch
            ? h(
                "div",
                { className: "g2b-switch-box" },
                h(
                  "button",
                  {
                    type: "button",
                    className: "g2b-btn g2b-btn-primary",
                    disabled: busy || switching,
                    onClick: handleOpenAsDefault,
                  },
                  switching ? "Switching..." : "Open G2 Bridge as default"
                ),
                h(
                  "p",
                  { className: "g2b-hint" },
                  "Changes your active chat focus to the default agent's Bot Chat on this same machine, then returns to G2 Bridge."
                )
              )
            : null
        )
      : [
          h(
            "section",
            { className: "g2b-card", key: "listener" },
            h(
              "div",
              { className: "g2b-card-head" },
              h("h2", { className: "g2b-card-title" }, "Listener & Auth"),
              h(
                "span",
                { className: `g2b-pill ${status.configured ? "g2b-pill-on" : "g2b-pill-warn"}` },
                h("span", { className: "g2b-dot" }),
                status.configured ? "G2_BRIDGE_TOKEN ready" : "G2_BRIDGE_TOKEN missing"
              )
            ),
            h(
              "div",
              { className: "g2b-grid" },
              h(
                "label",
                { className: "g2b-field" },
                h("span", { className: "g2b-label" }, "Bind Host"),
                h("input", {
                  type: "text",
                  className: "g2b-input",
                  value: host,
                  disabled: locked,
                  placeholder: "127.0.0.1",
                  onChange: (e) => setHost(e.target.value),
                }),
                h("span", { className: "g2b-hint" }, "Loopback (127.0.0.1) or private Tailscale IPv4 (100.64.0.0/10) only.")
              ),
              h(
                "label",
                { className: "g2b-field" },
                h("span", { className: "g2b-label" }, "Port"),
                h("input", {
                  type: "number",
                  min: 0,
                  max: 65535,
                  className: "g2b-input",
                  value: port,
                  disabled: locked,
                  onChange: (e) => setPort(e.target.value),
                }),
                h("span", { className: "g2b-hint" }, "Use 0 for an ephemeral port.")
              )
            ),
            !status.configured
              ? h(
                  "p",
                  { className: "g2b-hint", style: { marginTop: "10px" } },
                  "Configure ",
                  h("code", { className: "g2b-code" }, "G2_BRIDGE_TOKEN"),
                  " in Hermes Secrets to enable the bridge."
                )
              : null
          ),
          h(
            "section",
            { className: "g2b-card", key: "profiles" },
            h(
              "div",
              { className: "g2b-card-head" },
              h("h2", { className: "g2b-card-title" }, "Profiles & Route Aliases"),
              h(
                "span",
                { className: "g2b-hint" },
                status.running ? "Stop bridge to edit selection." : "Explicitly choose profiles to expose."
              )
            ),
            profileNames.length === 0
              ? h("p", { className: "g2b-hint" }, "No Hermes profiles discovered. Click Refresh to rescan.")
              : h(
                  "div",
                  { className: "g2b-list" },
                  profileNames.map((profile) => {
                    const entry = selection[profile] || { selected: false, alias: defaultAlias(profile) };
                    return h(
                      "div",
                      { className: "g2b-row", key: profile },
                      h(
                        "label",
                        { className: "g2b-check" },
                        h("input", {
                          type: "checkbox",
                          checked: Boolean(entry.selected),
                          disabled: locked,
                          onChange: (e) => toggleProfile(profile, e.target.checked),
                        }),
                        h("span", { className: "g2b-code" }, profile)
                      ),
                      h(
                        "div",
                        { className: "g2b-alias-wrap" },
                        h("span", { className: "g2b-label" }, "/"),
                        h("input", {
                          type: "text",
                          className: "g2b-input",
                          value: entry.alias,
                          disabled: locked || !entry.selected,
                          placeholder: "alias",
                          "aria-label": `Alias for ${profile}`,
                          onChange: (e) => updateAlias(profile, e.target.value),
                        })
                      )
                    );
                  })
                )
          ),
          h(
            "section",
            { className: "g2b-card", key: "urls" },
            h(
              "div",
              { className: "g2b-card-head" },
              h("h2", { className: "g2b-card-title" }, "Endpoint URLs"),
              h("span", { className: "g2b-hint" }, "Use with G2_BRIDGE_TOKEN as Bearer auth.")
            ),
            previewEntries.length === 0 || !previewPort || !isValidHost(previewHost) || collectRoutes().error
              ? h("p", { className: "g2b-hint" }, "Select at least one profile and valid port to preview URLs.")
              : h(
                  "div",
                  { className: "g2b-list" },
                  previewEntries.map(([alias, profile]) => {
                    const url = `http://${previewHost}:${previewPort}/${alias}/v1/chat/completions`;
                    return h(
                      "div",
                      { className: "g2b-url-row", key: `${alias}:${profile}` },
                      h("span", { className: "g2b-code" }, url),
                      h(
                        "button",
                        {
                          type: "button",
                          className: "g2b-btn g2b-btn-sm",
                          disabled: busy || switching,
                          onClick: () => handleCopy(alias, url),
                        },
                        copiedAlias === alias ? "Copied" : "Copy"
                      )
                    );
                  })
                )
          ),
        ],
    h(
      "section",
      { className: "g2b-card g2b-notice" },
      h(
        "div",
        null,
        h("strong", null, "Security: "),
        "The shared ",
        h("code", { className: "g2b-code" }, "G2_BRIDGE_TOKEN"),
        " in Hermes Secrets grants access to all selected main Bot Chats, including their configured tools. This page never reads or displays the token."
      ),
      h(
        "div",
        null,
        h("strong", null, "Plugin lifecycle: "),
        "When left ON, restarting the Hermes backend restores the listener on the saved host, port and routes; OFF stays off. Turn OFF (stop) the bridge listener before disabling this plugin."
      )
    )
  );
}

function Page({ ctx }) {
  const state = sdkHost && sdkHost.state ? sdkHost.state : null;
  const profile = useValue(readAtom(state && state.profile));
  const focusedOwner = useValue(readAtom(state && state.focusedSessionOwner));
  const connectionId = useValue(readAtom(state && state.connectionId));
  const activeProfile =
    focusedOwner && typeof focusedOwner.profile === "string" && focusedOwner.profile
      ? focusedOwner.profile
      : typeof profile === "string"
      ? profile
      : "";
  const activeConnectionId =
    focusedOwner && typeof focusedOwner.connectionId === "string" && focusedOwner.connectionId
      ? focusedOwner.connectionId
      : typeof connectionId === "string"
      ? connectionId
      : "";
  const scopeKey = `${activeConnectionId}\0${activeProfile}`;
  return h(BridgePage, { key: scopeKey, ctx, activeProfile, activeConnectionId });
}

export default {
  id: "hermes-g2-bridge",
  name: "G2 Bridge",
  register(ctx) {
    ctx.registerMany([
      {
        id: "page",
        area: ROUTES_AREA,
        data: { path: "/g2-bridge" },
        render: () => h(Page, { ctx }),
      },
      {
        id: "nav",
        area: SIDEBAR_NAV_AREA,
        data: { path: "/g2-bridge", label: "G2 Bridge", codicon: "radio-tower" },
      },
    ]);
  },
};
