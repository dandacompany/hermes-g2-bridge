# G2 Bridge for Hermes Desktop

![G2 Bridge — green hermes and agent lettering on black sunglasses](docs/hero.png)

Use **Even Realities G2 → Even AI → Custom Agent** with existing Hermes Bot Chats. Choose local profiles, give each a URL, and turn a private HTTP listener on or off without restarting the gateway. Community project, not affiliated with Even Realities or Nous Research.

[Step-by-step setup for Windows, macOS and iPhone](docs/setup.md)

## Quick start

Requires a single-owner local Hermes Desktop installation with Bot Mode, the default profile, and an already running gateway for each selected chat. Use native Windows or macOS, not a mix of WSL paths and Windows processes. The macOS host check uses a Hermes 1.0.3 development build; Windows CI exercises the listener and controls with temporary profiles and simulated chat RPCs, not a physical G2 or a live Desktop gateway. This is not a hosted or multi-tenant service. Install only if you trust all selected bots and the devices on your private network.

1. Open **Hermes Market → Plugins → + (Install from Git)** on the default agent. Paste `https://github.com/dandacompany/hermes-g2-bridge`, click **Review repository**, check the source, then click **Install**. Alternatively, use the CLI (append `--ref <full-commit-sha>` to pin a revision):

   ```sh
   hermes -p default plugins install https://github.com/dandacompany/hermes-g2-bridge --enable
   ```

2. Store a unique random URL-safe key (not a Hermes access token) as **G2_BRIDGE_TOKEN** in [Hermes Secrets](https://hermes-agent.nousresearch.com/docs/user-guide/secrets) on the default profile. Never paste it into a chat; clear your clipboard afterwards and refresh the host's secret environment if needed.
3. In **Hermes Market → Plugins → Installed**, check that **G2 Bridge** is enabled. Open it in the sidebar. The server starts **OFF** even when the plugin is enabled. Open any bot's **Bot Chat** once in Desktop if it does not exist yet.
4. Bind to the host's Tailscale IPv4 address (`tailscale ip -4`) with Tailscale running on both devices (`127.0.0.1` is for local checks only). Pick an unused port (default `18790`, or `0` for automatic assignment), select profiles, edit aliases if desired and click **Turn ON**. See the [setup guide](docs/setup.md) for scoped Windows firewall rules if needed.
5. In the Even app, open **Even AI → sliders → Agent configuration → Custom agent +** (see [Even Custom Agent](https://support.evenrealities.com/hc/en-us/articles/18505639031055-Custom-Agent-Setup-Guide)). Enter a unique **Agent name**. Paste the full address into **URL** and the bridge key alone into **Token**. Tap **Save**, then select the new entry. An authenticated `GET /<alias>/v1/models` checks the listener only, not the model or glasses.
6. Click **Turn OFF** before changing profiles, rotating the key, disabling, updating or uninstalling. Stop closes the listener without revoking submitted work. If left **ON**, restarting the Hermes backend restores the listener on the saved host, actual port and routes automatically (when enabled on the default owner profile with a valid key); if **OFF**, restarting leaves it off while retaining the previous selection. First-time, pre-0.1.1 or unreadable settings stay off. Stopping the backend closes the listener socket. No separate login item or daemon is installed. Never run two listeners on the same port.

![G2 Bridge running on loopback with two example profiles](docs/desktop/06-running.png)

*Hermes Desktop on macOS with two test profiles. For phone access, use your computer’s Tailscale IPv4 address instead of the loopback address shown.*

## Security, behavior and compatibility

- The bearer key grants access to **all selected main conversations**, including their existing context and configured tools. It is not read-only. Normal Hermes approvals apply. Resolve approval or clarification in Desktop. Do not grant the key to untrusted clients. Prefer a dedicated limited-access profile for sensitive environments.
- HTTP has no built-in TLS. Only IPv4 loopback or a local address in `100.64.0.0/10` is accepted. The range alone does not establish a Tailscale identity. Confirm the interface and restrict access to the phone via tailnet policy. Do not use public forwarding, Funnel, proxies or shared CGNAT interfaces.
- Uses the authenticated plugin API for control. Reads the default Hermes root and local profile directory names/config file presence, plugin enablement and scoped key via `agent.secret_scope.get_secret`. Only non-secret bind settings, selected aliases/profiles and desired ON/OFF state are saved in `data/hermes-g2-bridge/settings.json` under the default Hermes home. No token, prompts or replies in plugin logs or settings. Hermes itself stores turns in Bot Chat and can contact the configured providers and tools. No analytics, third-party requests from the plugin, shell commands, self-updates or credential file reads.
- The listener automatically writes local diagnostics to `data/hermes-g2-bridge/requests.jsonl` under the default Hermes home (64 KiB plus one `.1` backup). Each line contains only the UTC request time, kind (GET/POST/unknown), matched alias (`-` if unmatched), auth result, status and elapsed milliseconds. For a 400, `unchecked` means before authentication and `ok` means after. A POST logs `processing` just before calling the bot and the HTTP status under the same request time when done. Logging failures are ignored.
- While ON, background threads serve requests and check plugin enablement and the host-visible key. A changed key stops the listener once the host sees it. Stop first: an external secret rotation might not be visible until the host reloads. The UI never fetches the key.
- Accepts a single non-streaming user message (16 KiB request body). No artificial response length or turn duration cap. Newlines, tabs and indentation survive; the device may render differently. A busy route rejects another request. No new session or automatic replay on uncertain delivery. Check Desktop before retrying. A missing completion event can leave a turn waiting; stop the listener and check the chat.
- Uses the Desktop SDK, a FastAPI router and gateway session RPCs (`runtime.describe`, `session.list`, `session.resume`, `prompt.submit`, `prompt.receipt`). Only the existing exact `Bot Chat` title is eligible. No DB writes or core patches. **Compatibility warning:** the Hermes validator flags imports for profile scope (`hermes_scope.current_scope`, `agent.runtime_scope.bind_profile_scope`) and ready-gateway access (`hermes_cli.gateway_runtime.discover_gateway_endpoint`, `hermes_cli.gateway_client.connect_gateway`). These are not stable plugin SDK guarantees. Recheck compatibility after Hermes upgrades.

## Development

In a Hermes Python environment with FastAPI and its test client:

```sh
python -m unittest discover -s tests -v
hermes plugins doctor --ci .
hermes plugins validate . --install-deps
```

Tests use temporary profiles, loopback sockets, generated keys and an isolated RPC fixture. They do not send a live model request. MIT licensed.
