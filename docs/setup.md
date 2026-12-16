# Connect an Even G2 to Hermes Desktop

Set up one bot first. When you ask a question on your glasses, the question should appear in that bot's existing **Bot Chat** on your computer. The reply should appear on your G2. You do not need an Even Hub developer account.

[Prepare your computer](#prepare-your-computer) · [Start G2 Bridge](#start-g2-bridge) · [Set up the iPhone](#set-up-the-iphone) · [Test on your glasses](#test-on-your-glasses)

## Prepare your computer

Use the local default owner profile in Hermes Desktop. In Bot Mode, open the bot's **Bot Chat** and check that it can reply. Leave its gateway running.

Connect your computer and iPhone to the same Tailscale network. Keep the VPN on for the phone. Restrict access to the bridge port to your iPhone in your tailnet policy. This bridge requires Tailscale for phone access, even on the same Wi-Fi. It does not accept a regular LAN address.

| Computer | Where to start | Address to use |
| --- | --- | --- |
| Windows | Open PowerShell on the PC running native Hermes Desktop. Do not mix a WSL installation with the Windows app. | Copy the PC's IPv4 address in Tailscale or run `tailscale ip -4`. |
| macOS | Open Terminal on the Mac running Hermes Desktop. | Copy the Mac's IPv4 address from the Tailscale menu or run `tailscale ip -4`. |

Install the plugin from the repository on that computer:

```sh
hermes -p default plugins install https://github.com/dandacompany/hermes-g2-bridge --enable
```

In the default profile, add a secret named `G2_BRIDGE_TOKEN` in [Hermes Secrets](https://hermes-agent.nousresearch.com/docs/user-guide/secrets). Use a password manager to generate 64 random letters and digits. Keep the value available on your phone through your password manager. Do not use a provider API key or the Hermes gateway token.

> **One token gives access to every bot you select**, including its conversation context and tools. Never send the key in chat or put it in a URL. Do not expose the bridge to the public internet.

## Start G2 Bridge

1. In Hermes Desktop, open **Capabilities → Plugins**. Enable **G2 Bridge** for the default profile, then open it in the sidebar. The server starts **OFF**.
2. Look for **G2_BRIDGE_TOKEN ready**. If it says **missing**, check the secret name and profile. Reload the backend if needed, then click **Refresh**.
3. Enter the computer's Tailscale IPv4 address in **Bind Host**. Choose an unused **Port**, such as `18790`. With `0`, the bridge picks a free port when it starts.
4. Under **Profiles & Route Aliases**, select a bot. Give it a short, unique alias such as `work`. Use lowercase letters, digits, hyphens or underscores. Start with a letter or digit.
5. Click **Turn ON**. Check the address next to **ON**, then click **Copy** beside your bot. Keep the entire URL, including the alias and `/v1/chat/completions`.

![G2 Bridge with example profiles and local test addresses](desktop.png)

The example above uses `127.0.0.1` for a local test. On an iPhone, that address points to the phone itself. Use the URL copied after you set **Bind Host** to the computer's Tailscale address.

## Set up the iPhone

### 1. Open Even AI

On the Even app's Home screen, tap the **Even AI** tile with the waveform icon. You do not need the EvenHub tab.

![Even AI tile on the left of Translate on the Even home screen](iphone/01-home.png)

### 2. Open settings

In the top-right corner of the conversation, tap the **sliders** icon.

![Settings icon with two horizontal sliders](iphone/02-settings.png)

### 3. Find Agent configuration

Scroll down in **Even AI settings** and tap **Agent configuration**.

![Agent configuration row in Even AI settings](iphone/03-configuration.png)

### 4. Add a Custom agent

Scroll past any saved agents. Tap the **+** beside **Custom agent**. Tapping an existing entry may switch the active agent instead.

![Custom agent row with a plus button on the right](iphone/04-custom-agent.png)

### 5. Enter the connection details

| Field | What to enter |
| --- | --- |
| **Agent name** | A unique display name, such as `Work assistant`. |
| **URL** | The full address from **Copy**. For example, `http://<computer-tailscale-ip>:18790/work/v1/chat/completions`. Use your actual address and port, with no trailing slash. |
| **Token** | The value of `G2_BRIDGE_TOKEN`, not its name. Do not add quotes or the word `Bearer`. |

![Blank Custom agent form with Agent name, URL, Token and Save](iphone/05-form.png)

Tap **Save**. Back in **Agent configuration**, select the entry you just saved. Saving checks the connection and token without sending a chat message. It does not test the bot.

## Test on your glasses

Open Even AI on your G2 and ask, “What is the capital of France?” Check that the question appears in the selected **Bot Chat** on Desktop and that the glasses show the reply. Ask “What country did I just ask about?” to check that the conversation continues.

To add another bot, turn the bridge off, keep the first profile selected, add the next profile with a different alias, and turn it back on. Create another **Custom agent** using the new name and URL but the same bridge token. Select the bot you want to use in **Agent configuration**.

## Troubleshooting

| What you see | What to check |
| --- | --- |
| Save fails | Keep the computer awake. Check Tailscale on both devices, **ON**, the exact port, alias and token. On Windows, if Defender Firewall blocks access, scope an inbound TCP rule to the PC's Tailscale address, the bridge port and the phone's Tailscale address as the remote IP. Do not disable the firewall or forward a router port. |
| Save works, but no reply appears | Check the bot's gateway, current task and pending approvals in Desktop. Look for the question before retrying so you do not submit it twice. |
| Desktop messages do not appear on the phone | The bot keeps its conversation context. The Even app sends the current question and displays its reply. It does not import Desktop history. |
| The server is off after a restart | The backend restores a saved **ON** state if the plugin, token, interface and port are available. Check them, then click **Turn ON** if necessary. A saved **OFF** state stays off. |
| The address or token changed | Update each affected entry in Even. If you rotate the key, update all entries for that bridge. |

[Even's Custom Agent Setup Guide](https://support.evenrealities.com/hc/en-us/articles/18505639031055-Custom-Agent-Setup-Guide) · [Bridge permissions and compatibility](../README.md#security-behavior-and-compatibility)
