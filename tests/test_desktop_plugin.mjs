function assert(cond, msg) {
  if (!cond) throw new Error("Assertion failed: " + msg);
}

function assertEqual(actual, expected, msg) {
  const a = JSON.stringify(actual);
  const b = JSON.stringify(expected);
  if (a !== b) throw new Error(`${msg}: expected ${b}, got ${a}`);
}

function createAtom(initial) {
  const listeners = new Set();
  const atom = {
    value: initial,
    get() {
      return atom.value;
    },
    set(next) {
      atom.value = next;
      for (const fn of [...listeners]) fn(atom.value);
    },
    listen(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
    subscribe(fn) {
      fn(atom.value);
      return atom.listen(fn);
    },
  };
  return atom;
}

function createReactRuntime() {
  let activeInst = null;
  let hookIdx = 0;
  let rootComponent = null;
  let rootProps = null;
  let rootInst = null;
  let tree = null;

  function makeInst(type, key) {
    return { type, key, hooks: [], effects: [], childInst: null };
  }

  function unmount(inst) {
    if (!inst) return;
    unmount(inst.childInst);
    for (const eff of inst.effects) {
      if (eff && typeof eff.cleanup === "function") eff.cleanup();
    }
    inst.effects = [];
  }

  function depsChanged(prev, next) {
    if (!prev || !next || prev.length !== next.length) return true;
    for (let i = 0; i < next.length; i += 1) {
      if (!Object.is(prev[i], next[i])) return true;
    }
    return false;
  }

  function renderInst(inst, props) {
    const prevActive = activeInst;
    const prevIdx = hookIdx;
    activeInst = inst;
    hookIdx = 0;
    const pendingEffects = [];
    inst._pending = pendingEffects;
    let out;
    try {
      out = inst.type(props);
    } finally {
      activeInst = prevActive;
      hookIdx = prevIdx;
    }

    let resolved = out;
    if (out && typeof out === "object" && typeof out.type === "function") {
      const nextKey = out.props && out.props.key !== undefined ? out.props.key : null;
      if (!inst.childInst || inst.childInst.type !== out.type || inst.childInst.key !== nextKey) {
        unmount(inst.childInst);
        inst.childInst = makeInst(out.type, nextKey);
      }
      resolved = renderInst(inst.childInst, out.props || {});
    } else if (inst.childInst) {
      unmount(inst.childInst);
      inst.childInst = null;
    }

    for (const eff of pendingEffects) {
      const old = inst.effects[eff.idx];
      if (!old || depsChanged(old.deps, eff.deps)) {
        if (old && typeof old.cleanup === "function") old.cleanup();
        const cleanup = eff.fn();
        inst.effects[eff.idx] = { deps: eff.deps, cleanup: typeof cleanup === "function" ? cleanup : null };
      }
    }
    return resolved;
  }

  function rerender() {
    if (!rootComponent) return;
    if (!rootInst) rootInst = makeInst(rootComponent, null);
    tree = renderInst(rootInst, rootProps || {});
  }

  const react = {
    createElement(type, props, ...children) {
      const flat = [];
      for (const c of children) {
        if (Array.isArray(c)) flat.push(...c);
        else if (c !== null && c !== undefined && c !== false && c !== true) flat.push(c);
      }
      return { type, props: props || {}, children: flat };
    },
    useState(initial) {
      const inst = activeInst;
      const idx = hookIdx++;
      if (!(idx in inst.hooks)) {
        inst.hooks[idx] = typeof initial === "function" ? initial() : initial;
      }
      const setState = (val) => {
        const next = typeof val === "function" ? val(inst.hooks[idx]) : val;
        if (!Object.is(inst.hooks[idx], next)) {
          inst.hooks[idx] = next;
          rerender();
        }
      };
      return [inst.hooks[idx], setState];
    },
    useRef(initial) {
      const inst = activeInst;
      const idx = hookIdx++;
      if (!(idx in inst.hooks)) inst.hooks[idx] = { current: initial };
      return inst.hooks[idx];
    },
    useEffect(fn, deps) {
      const inst = activeInst;
      const idx = hookIdx++;
      inst._pending.push({ idx, fn, deps });
    },
  };

  function useValue(store) {
    if (!store || typeof store.get !== "function" || typeof store.listen !== "function") {
      throw new TypeError("store.listen is not a function");
    }
    if (!("value" in store)) {
      throw new TypeError("store.value is required");
    }
    const [val, setVal] = react.useState(() => store.get());
    react.useEffect(() => {
      setVal(store.get());
      const unsub = store.listen((next) => setVal(next));
      if (typeof unsub !== "function") {
        throw new TypeError("store.listen must return an unsubscribe function");
      }
      return unsub;
    }, [store]);
    return val;
  }

  return {
    react,
    useValue,
    mount(comp, props) {
      unmount(rootInst);
      rootComponent = comp;
      rootProps = props;
      rootInst = makeInst(comp, null);
      tree = renderInst(rootInst, props || {});
    },
    unmount() {
      unmount(rootInst);
      rootInst = null;
      rootComponent = null;
      tree = null;
    },
    getTree: () => tree,
  };
}

function visibleText(node) {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(visibleText).join(" ");
  if (node.type === "style") return "";
  return (node.children || []).map(visibleText).join(" ").replace(/\s+/g, " ").trim();
}

function findNodes(node, pred, out = []) {
  if (!node || typeof node !== "object") return out;
  if (Array.isArray(node)) {
    for (const item of node) findNodes(item, pred, out);
    return out;
  }
  if (pred(node)) out.push(node);
  for (const child of node.children || []) findNodes(child, pred, out);
  return out;
}

function findButton(tree, label) {
  const btns = findNodes(tree, (n) => n.type === "button" && visibleText(n) === label);
  return btns[0] || null;
}

function pillTexts(tree) {
  return findNodes(
    tree,
    (n) => n.type === "span" && typeof n.props.className === "string" && n.props.className.includes("g2b-pill")
  ).map(visibleText);
}

async function flush() {
  for (let i = 0; i < 8; i += 1) {
    if (typeof drainMicrotasks === "function") drainMicrotasks();
    await Promise.resolve();
  }
}

async function readPluginSource() {
  if (typeof readFile === "function") {
    return readFile("desktop/plugin.js");
  }
  const fs = await import("node:fs");
  return fs.readFileSync(new URL("../desktop/plugin.js", import.meta.url), "utf8");
}

function loadPlugin(source, sdk, react) {
  const body = source
    .replace(/import\s*\{([^}]+)\}\s*from\s*["']@hermes\/plugin-sdk["'];?/, (_, imports) =>
      `const {${imports.replace(/\bas\b/g, ":")}} = __sdk;`
    )
    .replace(/import\s*\{([^}]+)\}\s*from\s*["']react["'];?/, (_, imports) =>
      `const {${imports.replace(/\bas\b/g, ":")}} = __react;`
    )
    .replace(/export\s+default\s+/, "return ");
  return new Function("__sdk", "__react", body)(sdk, react);
}

function setupHarness(
  source,
  {
    profile = "default",
    focusedOwner = null,
    connectionId = "conn-1",
    focusedStoredSessionId,
    omitOptionalAtoms = false,
    rest,
    hostOverrides = {},
  }
) {
  const rt = createReactRuntime();
  const profileAtom = createAtom(profile);
  const ownerAtom = omitOptionalAtoms ? undefined : createAtom(focusedOwner);
  const connAtom = omitOptionalAtoms ? undefined : createAtom(connectionId);
  const storedSidAtom = focusedStoredSessionId !== undefined ? createAtom(focusedStoredSessionId) : undefined;
  const calls = { profileRoutes: [], requestProfile: [], openSession: [], navigate: [] };

  const state = { profile: profileAtom };
  if (ownerAtom !== undefined) state.focusedSessionOwner = ownerAtom;
  if (connAtom !== undefined) state.connectionId = connAtom;
  if (storedSidAtom !== undefined) state.focusedStoredSessionId = storedSidAtom;

  const host = {
    state,
    async profileRoutes(cid) {
      calls.profileRoutes.push(cid);
      return hostOverrides.profileRoutes ? hostOverrides.profileRoutes(cid) : [];
    },
    async requestProfile(route, method, params) {
      calls.requestProfile.push({ route, method, params });
      return hostOverrides.requestProfile ? hostOverrides.requestProfile(route, method, params) : {};
    },
    async openSession(sid, opts) {
      calls.openSession.push({ sid, opts });
      if (hostOverrides.openSession) return hostOverrides.openSession(sid, opts);
    },
    async navigate(path) {
      calls.navigate.push(path);
      if (hostOverrides.navigate) return hostOverrides.navigate(path);
    },
  };

  const sdk = {
    ROUTES_AREA: "routes",
    SIDEBAR_NAV_AREA: "sidebar-nav",
    host,
    useValue: rt.useValue,
  };

  const plugin = loadPlugin(source, sdk, rt.react);
  let pageRender = null;
  const ctx = {
    registerMany(items) {
      const pageItem = items.find((i) => i.id === "page");
      pageRender = pageItem.render;
    },
    rest,
    os: { writeClipboard: async () => true },
  };
  plugin.register(ctx);
  const pageEl = pageRender();
  rt.mount(pageEl.type, pageEl.props);

  return { rt, profileAtom, ownerAtom, connAtom, storedSidAtom, calls };
}

async function runTests() {
  const source = await readPluginSource();
  const tests = [];
  const test = (name, fn) => tests.push([name, fn]);

  test("404 Plugin not found shows Connection Error, no false OFF/token missing, and offers one-click default button", async () => {
    const h = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
    });
    await flush();
    const text = visibleText(h.rt.getTree());
    const pills = pillTexts(h.rt.getTree());
    assertEqual(pills, ["Connection Error"], "only Connection Error pill should show on 404");
    assert(!text.includes("G2_BRIDGE_TOKEN missing"), "must not show false token missing on 404");
    assert(!text.includes("No Hermes profiles discovered"), "must not show fake empty profiles on 404");
    assert(!text.includes('{"detail":"Plugin not found"}'), "must not render raw error JSON");
    assert(!text.includes("127.0.0.1"), "must not show fake default host on 404");
    assert(text.toLowerCase().includes("default"), "expected default agent guidance");
    assert(text.toLowerCase().includes("focus"), "expected English chat focus change notice");

    const onBtn = findButton(h.rt.getTree(), "Turn ON");
    const offBtn = findButton(h.rt.getTree(), "Turn OFF");
    const refreshBtn = findButton(h.rt.getTree(), "Refresh");
    const openBtn = findButton(h.rt.getTree(), "Open G2 Bridge as default");
    assert(onBtn && onBtn.props.disabled === true, "Turn ON must be disabled on 404");
    assert(offBtn && offBtn.props.disabled === true, "Turn OFF must be disabled on 404");
    assert(refreshBtn && !refreshBtn.props.disabled, "Refresh must remain enabled on 404");
    assert(openBtn && !openBtn.props.disabled, "Open G2 Bridge as default button must be available on 404");
    assertEqual(h.calls.profileRoutes, [], "must never auto-switch without user click");
    h.rt.unmount();
  });

  test("profile switch remounts, clears previous URLs, and ignores late responses", async () => {
    let resolveLate = null;
    let callNum = 0;
    const h = setupHarness(source, {
      profile: "default",
      focusedOwner: { connectionId: "conn-1", profile: "default" },
      rest: async () => {
        callNum += 1;
        if (callNum === 1) {
          return {
            running: true,
            host: "127.0.0.1",
            port: 18790,
            profiles: ["default", "research"],
            routes: { main: "default" },
            configured: true,
          };
        }
        if (callNum === 2) {
          return new Promise((resolve) => {
            resolveLate = resolve;
          });
        }
        const err = new Error("Not Found");
        err.status = 404;
        throw err;
      },
    });
    await flush();
    assert(
      visibleText(h.rt.getTree()).includes("http://127.0.0.1:18790/main/v1/chat/completions"),
      "initial default URL should render"
    );

    h.profileAtom.set("research");
    h.ownerAtom.set({ connectionId: "conn-1", profile: "research" });
    await flush();
    const loadingText = visibleText(h.rt.getTree());
    assert(!loadingText.includes("18790/main"), "previous profile URL must clear on profile switch");
    assert(findButton(h.rt.getTree(), "Turn ON").props.disabled === true, "Turn ON disabled while loading");

    h.profileAtom.set("writing");
    h.ownerAtom.set({ connectionId: "conn-1", profile: "writing" });
    await flush();
    assert(visibleText(h.rt.getTree()).includes("Connection Error"), "writing 404 should show Connection Error");

    resolveLate({
      running: true,
      host: "127.0.0.1",
      port: 19999,
      profiles: ["research"],
      routes: { stale: "research" },
      configured: true,
    });
    await flush();
    const afterLate = visibleText(h.rt.getTree());
    assert(afterLate.includes("Connection Error"), "late response must be ignored");
    assert(!afterLate.includes("19999"), "late response port must not appear");
    h.rt.unmount();
  });

  test("one-click Open G2 Bridge as default verifies route, Bot Chat session, live owner, then navigates back", async () => {
    const validRoute = { connectionId: "conn-1", mode: "local", profile: "default", targetProfile: "default" };
    let h;
    h = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      rest: async () => {
        if (h && h.ownerAtom.get().profile === "default") {
          return {
            running: true,
            host: "127.0.0.1",
            port: 18790,
            profiles: ["default", "research"],
            routes: { main: "default" },
            configured: true,
          };
        }
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: async () => [
          { connectionId: "conn-2", mode: "local", profile: "default", targetProfile: "default" },
          { connectionId: "conn-1", mode: "remote", profile: "default", targetProfile: "default" },
          { connectionId: "conn-1", mode: "local", profile: "research", targetProfile: "research" },
          validRoute,
        ],
        requestProfile: async () => ({
          sessions: [
            {
              id: "root-1",
              session_id: "leaf-1",
              resolved_id: "leaf-1",
              root_title: "Bot Chat",
              source: "gui",
            },
          ],
        }),
        openSession: async () => {
          h.profileAtom.set("default");
          h.ownerAtom.set({ connectionId: "conn-1", profile: "default" });
        },
      },
    });
    await flush();

    const openBtn = findButton(h.rt.getTree(), "Open G2 Bridge as default");
    assert(openBtn, "Open G2 Bridge as default button missing");
    await openBtn.props.onClick();
    await flush();

    assertEqual(h.calls.profileRoutes, ["conn-1"], "must query current connectionId");
    assertEqual(h.calls.requestProfile.length, 1, "must call requestProfile once");
    assertEqual(h.calls.requestProfile[0], {
      route: validRoute,
      method: "session.list",
      params: { profile: "default", title: "Bot Chat", include_hidden: true, limit: 2 },
    }, "requestProfile args");
    assertEqual(h.calls.openSession.length, 1, "must open verified existing Bot Chat once");
    assertEqual(h.calls.openSession[0], {
      sid: "leaf-1",
      opts: {
        route: validRoute,
        profile: "default",
        intent: "tab",
        workspaceMode: "bots",
        workspaceOwnerKey: "bot:conn-1::default",
        keepAllProfilesScope: true,
        awaitHydration: true,
      },
    }, "openSession args");
    assertEqual(h.calls.navigate, ["/g2-bridge"], "must navigate back to /g2-bridge");
    assert(visibleText(h.rt.getTree()).includes("ON · 127.0.0.1:18790"), "default management view should load");
    h.rt.unmount();
  });

  test("one-click blocks other machine, remote, ambiguous/invalid session, and mid-switch user change", async () => {
    // 1. Other machine + remote only -> blocked before requestProfile
    const h1 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      rest: async () => {
        throw new Error('403: {"detail":"Use the local default owner profile."}');
      },
      hostOverrides: {
        profileRoutes: async () => [
          { connectionId: "conn-2", mode: "local", profile: "default", targetProfile: "default" },
          { connectionId: "conn-1", mode: "remote", profile: "default", targetProfile: "default" },
        ],
      },
    });
    await flush();
    await findButton(h1.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    await flush();
    assertEqual(h1.calls.requestProfile, [], "must block other machine / remote routes");
    assertEqual(h1.calls.openSession, [], "must not open session for other machine / remote");
    assertEqual(h1.calls.navigate, [], "must not navigate when blocked");
    h1.rt.unmount();

    // 2. Invalid/missing Bot Chat session -> blocked before openSession
    const validRoute = { connectionId: "conn-1", mode: "local", profile: "default", targetProfile: "default" };
    for (const sessions of [
      [],
      [
        { id: "r1", session_id: "s1", resolved_id: "s1", root_title: "Bot Chat", source: "gui" },
        { id: "r2", session_id: "s2", resolved_id: "s2", root_title: "Bot Chat", source: "gui" },
      ],
      [{ id: "r1", session_id: "s1", resolved_id: "other", root_title: "Bot Chat", source: "gui" }],
      [{ id: "r1", session_id: "s1", resolved_id: "s1", root_title: "General", source: "gui" }],
      [{ id: "r1", session_id: "s1", resolved_id: "s1", root_title: "Bot Chat", source: "api" }],
    ]) {
      const h2 = setupHarness(source, {
        profile: "research",
        focusedOwner: { connectionId: "conn-1", profile: "research" },
        rest: async () => {
          throw new Error('404: {"detail":"Plugin not found"}');
        },
        hostOverrides: {
          profileRoutes: async () => [validRoute],
          requestProfile: async () => ({ sessions }),
        },
      });
      await flush();
      await findButton(h2.rt.getTree(), "Open G2 Bridge as default").props.onClick();
      await flush();
      assertEqual(h2.calls.openSession, [], "must refuse invalid/ambiguous Bot Chat session");
      assertEqual(h2.calls.navigate, [], "must not navigate on invalid session");
      h2.rt.unmount();
    }

    // 3. User switches to another machine during openSession -> must NOT navigate
    let h3;
    h3 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: async () => [validRoute],
        requestProfile: async () => ({
          sessions: [{ id: "r1", session_id: "s1", resolved_id: "s1", root_title: "Bot Chat", source: "local" }],
        }),
        openSession: async () => {
          h3.ownerAtom.set({ connectionId: "conn-2", profile: "default" });
        },
      },
    });
    await flush();
    await findButton(h3.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    await flush();
    assertEqual(h3.calls.navigate, [], "must not navigate when live owner moved to another machine");
    h3.rt.unmount();
  });

  test("normal unconfigured, OFF, and ON flows remain intact", async () => {
    let state = {
      running: false,
      host: "127.0.0.1",
      port: 18790,
      profiles: ["default"],
      routes: {},
      configured: false,
    };
    const h = setupHarness(source, {
      profile: "default",
      focusedOwner: { connectionId: "conn-1", profile: "default" },
      rest: async (path, opts) => {
        if (path === "/start") {
          state = { ...state, running: true, host: opts.body.host, port: opts.body.port, routes: opts.body.routes };
          return state;
        }
        if (path === "/stop") {
          state = { ...state, running: false };
          return state;
        }
        return state;
      },
    });
    await flush();
    assertEqual(pillTexts(h.rt.getTree()), ["OFF", "G2_BRIDGE_TOKEN missing"], "unconfigured loaded pills");
    assert(findButton(h.rt.getTree(), "Turn ON").props.disabled === true, "Turn ON disabled when unconfigured");

    state = { ...state, configured: true };
    await findButton(h.rt.getTree(), "Refresh").props.onClick();
    await flush();
    assertEqual(pillTexts(h.rt.getTree()), ["OFF", "G2_BRIDGE_TOKEN ready"], "configured OFF pills");
    assert(!findButton(h.rt.getTree(), "Turn ON").props.disabled, "Turn ON enabled when configured & OFF");

    const checkbox = findNodes(h.rt.getTree(), (n) => n.type === "input" && n.props.type === "checkbox")[0];
    checkbox.props.onChange({ target: { checked: true } });
    await findButton(h.rt.getTree(), "Turn ON").props.onClick();
    await flush();
    assertEqual(pillTexts(h.rt.getTree()), ["ON · 127.0.0.1:18790", "G2_BRIDGE_TOKEN ready"], "running ON pills");
    assert(!findButton(h.rt.getTree(), "Turn OFF").props.disabled, "Turn OFF enabled when running");

    await findButton(h.rt.getTree(), "Turn OFF").props.onClick();
    await flush();
    assertEqual(pillTexts(h.rt.getTree()), ["OFF", "G2_BRIDGE_TOKEN ready"], "stopped OFF pills");
    h.rt.unmount();
  });

  test("invalid status lacking boolean running or configured shows Connection Error, not OFF/missing", async () => {
    for (const badPayload of [{}, { running: "false", configured: true }, { running: false }]) {
      const h = setupHarness(source, {
        profile: "default",
        focusedOwner: { connectionId: "conn-1", profile: "default" },
        rest: async () => badPayload,
      });
      await flush();
      const pills = pillTexts(h.rt.getTree());
      assertEqual(pills, ["Connection Error"], "malformed status must show Connection Error");
      assert(!visibleText(h.rt.getTree()).includes("G2_BRIDGE_TOKEN missing"), "must not show false token missing");
      assert(findButton(h.rt.getTree(), "Turn ON").props.disabled === true, "Turn ON disabled on bad status");
      assert(findButton(h.rt.getTree(), "Turn OFF").props.disabled === true, "Turn OFF disabled on bad status");
      h.rt.unmount();
    }
  });

  test("ambiguous POST failures incl 409 clear stale status, require Refresh, and do not retry", async () => {
    for (const failErr of [
      Object.assign(new Error("409: Already running"), { status: 409 }),
      Object.assign(new Error("500: Internal error"), { status: 500 }),
    ]) {
      let restCalls = 0;
      const h = setupHarness(source, {
        profile: "default",
        focusedOwner: { connectionId: "conn-1", profile: "default" },
        rest: async (path) => {
          restCalls += 1;
          if (path === "/status") {
            return {
              running: false,
              host: "127.0.0.1",
              port: 18790,
              profiles: ["default"],
              routes: { main: "default" },
              configured: true,
            };
          }
          throw failErr;
        },
      });
      await flush();
      assertEqual(restCalls, 1, "initial /status once");
      await findButton(h.rt.getTree(), "Turn ON").props.onClick();
      await flush();
      assertEqual(restCalls, 2, "must not auto-retry failed POST");
      assertEqual(pillTexts(h.rt.getTree()), ["Connection Error"], "must clear stale status on ambiguous POST");
      assert(!visibleText(h.rt.getTree()).includes("18790/main"), "must clear stale URLs");
      assert(findButton(h.rt.getTree(), "Turn ON").props.disabled === true, "Turn ON disabled until Refresh");
      assert(findButton(h.rt.getTree(), "Turn OFF").props.disabled === true, "Turn OFF disabled until Refresh");
      assert(!findButton(h.rt.getTree(), "Refresh").props.disabled, "Refresh enabled after ambiguous POST");
      h.rt.unmount();
    }
  });

  test("guards start, stop, and owner-switch clicks against live scope mismatch", async () => {
    const restCalls = [];
    const h = setupHarness(source, {
      profile: "default",
      focusedOwner: { connectionId: "conn-1", profile: "default" },
      rest: async (path) => {
        restCalls.push(path);
        return {
          running: false,
          host: "127.0.0.1",
          port: 18790,
          profiles: ["default"],
          routes: { main: "default" },
          configured: true,
        };
      },
    });
    await flush();
    const startBtn = findButton(h.rt.getTree(), "Turn ON");
    // Simulate live connection changing before click runs against stale rendered handler.
    h.ownerAtom.get = () => ({ connectionId: "conn-2", profile: "default" });
    await startBtn.props.onClick();
    await flush();
    assertEqual(restCalls, ["/status"], "Turn ON must not POST on connection mismatch");
    assertEqual(pillTexts(h.rt.getTree()), ["Connection Error"], "mismatch clears stale status");
    h.rt.unmount();

    // Stop click mismatch
    const stopCalls = [];
    const hStop = setupHarness(source, {
      profile: "default",
      focusedOwner: { connectionId: "conn-1", profile: "default" },
      rest: async (path) => {
        stopCalls.push(path);
        return {
          running: true,
          host: "127.0.0.1",
          port: 18790,
          profiles: ["default"],
          routes: { main: "default" },
          configured: true,
        };
      },
    });
    await flush();
    const stopBtn = findButton(hStop.rt.getTree(), "Turn OFF");
    hStop.ownerAtom.get = () => ({ connectionId: "conn-2", profile: "default" });
    await stopBtn.props.onClick();
    await flush();
    assertEqual(stopCalls, ["/status"], "Turn OFF must not POST on connection mismatch");
    hStop.rt.unmount();

    // Owner-switch click mismatch
    const hSw = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
    });
    await flush();
    const openBtn = findButton(hSw.rt.getTree(), "Open G2 Bridge as default");
    hSw.ownerAtom.get = () => ({ connectionId: "conn-2", profile: "research" });
    await openBtn.props.onClick();
    await flush();
    assertEqual(hSw.calls.profileRoutes, [], "owner-switch must abort on live connection mismatch");
    hSw.rt.unmount();
  });

  test("unmount before openSession cancels lookup/open, and focusedStoredSessionId is verified after openSession", async () => {
    const validRoute = { connectionId: "conn-1", mode: "local", profile: "default", targetProfile: "default" };
    let resolveRoutes;
    const h1 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: () =>
          new Promise((resolve) => {
            resolveRoutes = resolve;
          }),
      },
    });
    await flush();
    const pendingClick = findButton(h1.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    h1.rt.unmount();
    resolveRoutes([validRoute]);
    await pendingClick;
    await flush();
    assertEqual(h1.calls.requestProfile, [], "unmount before requestProfile must cancel lookup");
    assertEqual(h1.calls.openSession, [], "unmount before openSession must cancel open");

    // focusedStoredSessionId mismatch blocks navigate; match allows navigate even after unmount
    let h2;
    h2 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      focusedStoredSessionId: "old-sid",
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: async () => [validRoute],
        requestProfile: async () => ({
          sessions: [{ id: "r1", session_id: "leaf-1", resolved_id: "leaf-1", root_title: "Bot Chat", source: "gui" }],
        }),
        openSession: async () => {
          h2.ownerAtom.set({ connectionId: "conn-1", profile: "default" });
          h2.storedSidAtom.set("different-sid");
        },
      },
    });
    await flush();
    await findButton(h2.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    await flush();
    assertEqual(h2.calls.navigate, [], "must not navigate when focusedStoredSessionId does not match sid");
    h2.rt.unmount();

    let h3;
    h3 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      focusedStoredSessionId: "old-sid",
      rest: async () => {
        if (h3 && h3.ownerAtom.get().profile === "default") {
          return {
            running: false,
            host: "127.0.0.1",
            port: 18790,
            profiles: ["default"],
            routes: {},
            configured: true,
          };
        }
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: async () => [validRoute],
        requestProfile: async () => ({
          sessions: [{ id: "r1", session_id: "leaf-1", resolved_id: "leaf-1", root_title: "Bot Chat", source: "gui" }],
        }),
        openSession: async () => {
          h3.ownerAtom.set({ connectionId: "conn-1", profile: "default" });
          h3.storedSidAtom.set("leaf-1");
        },
      },
    });
    await flush();
    await findButton(h3.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    await flush();
    assertEqual(h3.calls.navigate, ["/g2-bridge"], "must navigate when live owner and focusedStoredSessionId match");
    h3.rt.unmount();
  });

  test("handles SDK versions missing optional focusedSessionOwner and connectionId atoms without useValue(undefined)", async () => {
    const h = setupHarness(source, {
      profile: "default",
      omitOptionalAtoms: true,
      rest: async () => ({
        running: false,
        host: "127.0.0.1",
        port: 18790,
        profiles: ["default"],
        routes: {},
        configured: true,
      }),
    });
    await flush();
    assertEqual(pillTexts(h.rt.getTree()), ["OFF", "G2_BRIDGE_TOKEN ready"], "renders cleanly without optional atoms");
    h.rt.unmount();
  });

  test("incidental 400 in start timeout error is treated as ambiguous, clearing stale OFF without retry", async () => {
    const restCalls = [];
    const h = setupHarness(source, {
      profile: "default",
      focusedOwner: { connectionId: "conn-1", profile: "default" },
      rest: async (path) => {
        restCalls.push(path);
        if (path === "/status") {
          return {
            running: false,
            host: "127.0.0.1",
            port: 18790,
            profiles: ["default"],
            routes: { main: "default" },
            configured: true,
          };
        }
        throw new Error("Request timeout after 400 ms");
      },
    });
    await flush();
    await findButton(h.rt.getTree(), "Turn ON").props.onClick();
    await flush();
    assertEqual(restCalls, ["/status", "/start"], "must not retry ambiguous start timeout");
    assertEqual(pillTexts(h.rt.getTree()), ["Connection Error"], "must clear stale OFF on timeout mentioning 400");
    assert(findButton(h.rt.getTree(), "Turn ON").props.disabled === true, "Turn ON disabled until Refresh");
    assert(findButton(h.rt.getTree(), "Turn OFF").props.disabled === true, "Turn OFF disabled until Refresh");
    assert(!findButton(h.rt.getTree(), "Refresh").props.disabled, "Refresh enabled after timeout");
    h.rt.unmount();
  });

  test("same-owner focusedStoredSessionId change during profileRoutes or requestProfile aborts before openSession and navigate", async () => {
    const validRoute = { connectionId: "conn-1", mode: "local", profile: "default", targetProfile: "default" };
    // Change during profileRoutes
    let h1;
    h1 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      focusedStoredSessionId: "chat-a",
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: async () => {
          h1.storedSidAtom.set("chat-b");
          return [validRoute];
        },
        requestProfile: async () => ({
          sessions: [{ id: "r1", session_id: "leaf-1", resolved_id: "leaf-1", root_title: "Bot Chat", source: "gui" }],
        }),
      },
    });
    await flush();
    await findButton(h1.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    await flush();
    assertEqual(h1.calls.requestProfile, [], "session change during profileRoutes must abort before requestProfile");
    assertEqual(h1.calls.openSession, [], "session change during profileRoutes must not openSession");
    assertEqual(h1.calls.navigate, [], "session change during profileRoutes must not navigate");
    h1.rt.unmount();

    // Change during requestProfile
    let h2;
    h2 = setupHarness(source, {
      profile: "research",
      focusedOwner: { connectionId: "conn-1", profile: "research" },
      focusedStoredSessionId: "chat-a",
      rest: async () => {
        throw new Error('404: {"detail":"Plugin not found"}');
      },
      hostOverrides: {
        profileRoutes: async () => [validRoute],
        requestProfile: async () => {
          h2.storedSidAtom.set("chat-b");
          return {
            sessions: [{ id: "r1", session_id: "leaf-1", resolved_id: "leaf-1", root_title: "Bot Chat", source: "gui" }],
          };
        },
      },
    });
    await flush();
    await findButton(h2.rt.getTree(), "Open G2 Bridge as default").props.onClick();
    await flush();
    assertEqual(h2.calls.openSession, [], "session change during requestProfile must not openSession");
    assertEqual(h2.calls.navigate, [], "session change during requestProfile must not navigate");
    h2.rt.unmount();
  });

  let passed = 0;
  let failed = 0;
  for (const [name, fn] of tests) {
    try {
      await fn();
      passed += 1;
      (typeof print === "function" ? print : console.log)(`PASS: ${name}`);
    } catch (err) {
      failed += 1;
      const detail = err && err.message ? `${err.message}\n  ${err.stack || ""}` : String(err);
      (typeof print === "function" ? print : console.error)(`FAIL: ${name}\n  ${detail}`);
    }
  }
  (typeof print === "function" ? print : console.log)(`\nSummary: ${passed} passed, ${failed} failed`);
  if (failed > 0) {
    if (typeof process !== "undefined") process.exit(1);
    if (typeof quit === "function") quit(1);
    throw new Error(`${failed} test(s) failed`);
  }
}

runTests().catch((err) => {
  (typeof print === "function" ? print : console.error)(err && err.stack ? err.stack : String(err));
  if (typeof process !== "undefined") process.exit(1);
  if (typeof quit === "function") quit(1);
});
