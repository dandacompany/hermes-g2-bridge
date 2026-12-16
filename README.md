# G2 Bridge for Hermes Desktop

Use **Even Realities G2 → Even AI → Custom Agent** with existing Hermes Bot Chats. Choose local profiles, give each a URL, and turn a private HTTP listener on or off without restarting the gateway. Community project, not affiliated with Even Realities or Nous Research.

![G2 Bridge running on loopback with two example profiles](docs/desktop.png)

*Actual plugin page in an isolated React harness with the Hermes-mounted backend, not the Desktop shell.*

[한국어: Windows, macOS 및 iPhone 설정](docs/setup-ko.md)

## Install on the Windows PC or Mac that runs Hermes

Requires a single-owner local Hermes Desktop installation with Bot Mode, the default profile, and an already running gateway for each selected chat. Use native Windows or macOS, not a mix of WSL paths and Windows processes. The macOS host check uses a Hermes 1.0.3 development build. Windows CI exercises the listener and controls with temporary profiles and simulated chat RPCs, not a physical G2 or a live Desktop gateway. This is not a hosted or multi-tenant service. Install only if you trust all selected bots and the devices on your private network.

1. Install the unified plugin from the repository. For reproducible installs append `--ref` followed by the full commit SHA from the release.

   ```sh
   hermes -p default plugins install https://github.com/dandacompany/hermes-g2-bridge --enable
   ```

2. Set **G2_BRIDGE_TOKEN** through [Hermes Secrets](https://hermes-agent.nousresearch.com/docs/user-guide/secrets) in the default profile. Use a unique random URL-safe key per installation, not a Hermes access token. Prefer a password manager with a random 64-character alphanumeric key. If you use the clipboard commands, turn off clipboard history and sync first. On Windows, generate it in PowerShell with `py -3 -c "import secrets; print(secrets.token_urlsafe(32))" | Set-Clipboard` if the Python launcher is installed. On macOS run `python3 -c 'import secrets,sys;sys.stdout.write(secrets.token_urlsafe(32))' | pbcopy` in your own terminal. Paste only into the secret manager and Even. Clear the clipboard afterwards. Never paste it into a chat. Refresh the host's secret environment as needed.
3. In Desktop's **Capabilities → Plugins**, enable **G2 Bridge** on the default profile. Open the sidebar page on that same host. It starts **OFF**. If a bot has no Bot Chat yet, open it once in Desktop.
4. Choose the computer's actual Tailscale IPv4 address for phone access, with Tailscale running on both devices. `127.0.0.1` is only for local checks. Choose an unused port (default `18790`, or `0` for automatic assignment), select profiles, edit aliases if desired and click **Turn ON**.
5. Copy each URL into a separate [Even Custom Agent](https://support.evenrealities.com/hc/en-us/articles/18505639031055-Custom-Agent-Setup-Guide) entry. Use the same dedicated key in each entry. Use `main` as the agent ID and `openclaw` as the model where requested. The URL ends in `/<alias>/v1/chat/completions`. An authenticated `GET /<alias>/v1/models` checks the listener only, not the model or glasses.
6. Click **Turn OFF** before changing profiles, rotating the key, disabling, updating or uninstalling. Stop closes the listener; it does not revoke already submitted work. If left **ON**, restarting the Hermes backend restores the listener on the saved host, actual port and routes automatically (when enabled on the default owner profile with a valid key); if **OFF**, restarting leaves it off while retaining the previous selection. First-time, pre-0.1.1 or unreadable settings stay off. Stopping the backend closes the listener socket. No separate login item or daemon is installed. Never run two listeners on the same port.

## Connect the phone

1. Run `tailscale ip -4` on the host or copy its IPv4 address from Tailscale. On Windows, allow inbound TCP only if necessary, scoped to the host’s Tailscale address, the actual listener port and the phone’s Tailscale IP. Do not disable Defender Firewall or open a router port. Keep the PC awake and the Hermes backend running.
2. In the Even app, open **Even AI** from Home. Tap the sliders at the top right, then **Agent settings**. Scroll down to **Custom Agent +**. The labels may differ by app language.
3. Enter a name, paste the full URL copied from G2 Bridge, then paste the bridge key into **Token** without a `Bearer ` prefix. Save and select the entry. Repeat for each additional bot, changing the name and URL, not the key.
4. Ask a short question on G2. Check the question in the selected Bot Chat and the reply on the glasses. Desktop history does not sync back to the Even app. If the address or port changes, update saved URLs.

## Security, behavior and compatibility

- The bearer key grants access to **all selected main conversations**, including their existing context and configured tools. It is not read-only. Normal Hermes approvals apply. Resolve approval or clarification in Desktop. Do not grant the key to untrusted clients. Prefer a dedicated limited-access profile for sensitive environments.
- HTTP has no built-in TLS. Only IPv4 loopback or a local address in `100.64.0.0/10` is accepted. The range alone does not establish a Tailscale identity. Confirm the interface and restrict access to the phone via tailnet policy. Do not use public forwarding, Funnel, proxies or shared CGNAT interfaces.
- Uses the authenticated plugin API for control. Reads the default Hermes root and local profile directory names/config file presence, plugin enablement and scoped key via `agent.secret_scope.get_secret`. Only non-secret bind settings, selected aliases/profiles and desired ON/OFF state are saved in `data/hermes-g2-bridge/settings.json` under the default Hermes home. No token, prompts or replies in plugin logs or settings. Hermes itself stores turns in Bot Chat and can contact the configured providers and tools. No analytics, third-party requests from the plugin, shell commands, self-updates or credential file reads.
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
