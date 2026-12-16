# Connect an Even G2 to Hermes Desktop

Set up one bot first. When you ask a question on your glasses, the question should appear in that bot's existing **Bot Chat** on your computer. The reply should appear on your G2. You do not need an Even Hub developer account.

[Prepare your computer](#prepare-your-computer) · [Install the plugin](#install-the-plugin) · [Set the token](#set-the-bridge-token) · [Start G2 Bridge](#start-g2-bridge) · [Set up the iPhone](#set-up-the-iphone) · [Test on your glasses](#test-on-your-glasses)

## Prepare your computer

Use the local default owner profile in Hermes Desktop. In Bot Mode, open the bot's **Bot Chat** and check that it can reply. Leave its gateway running.

Connect your computer and iPhone to the same Tailscale network. Keep the VPN on for the phone. Restrict access to the bridge port to your iPhone in your tailnet policy. This bridge requires Tailscale for phone access, even on the same Wi-Fi. It does not accept a regular LAN address.

| Computer | Where to start | Address to use |
| --- | --- | --- |
| Windows | Open PowerShell on the PC running native Hermes Desktop. Do not mix a WSL installation with the Windows app. | Copy the PC's IPv4 address in Tailscale or run `tailscale ip -4`. |
| macOS | Open Terminal on the Mac running Hermes Desktop. | Copy the Mac's IPv4 address from the Tailscale menu or run `tailscale ip -4`. |

## Install the plugin

These screenshots show Hermes Desktop 1.0.3 on macOS with example profiles. On native Windows, use the same repository and settings. The window layout may differ.

### 1. Open Hermes Market

Select **Hermes Market → Plugins**. Check that the agent in the upper-right corner is **Hermes (default)**. Click the **+** button marked below (**Install from Git**).

![Hermes Market with the Install from Git button outlined in orange](desktop/01-market.png)

### 2. Review the repository

Paste this URL into **Repository**, then click **Review repository**:

```text
https://github.com/dandacompany/hermes-g2-bridge
```

![Install plugin dialog with the GitHub repository and Review repository button](desktop/02-repository.png)

### 3. Check the source and install

A direct Git installation can show **Unverified**. Check the owner and repository before installing. Open **Advanced** to review the source and the target agent. To install a specific revision, paste its full 40-character commit SHA into **Pin to commit**. Leave **Force reinstall** off for a first install.

Check that **Install for agent** shows the default agent, then click **Install** only if you trust the code.

![Review dialog with source code, optional commit pin, target agent and Install button](desktop/03-review.png)

### 4. Find the installed plugin

Choose **Installed** and search for `hermes-g2-bridge`. The **G2 Bridge** card should show **On**, and **G2 Bridge** should appear in the sidebar. **On in the Market enables the plugin. It does not start the server.**

![G2 Bridge enabled under Installed and visible in the sidebar](desktop/04-installed.png)

If you prefer the CLI, run this **instead of** installing from the Market:

```sh
hermes -p default plugins install https://github.com/dandacompany/hermes-g2-bridge --enable
```

## Set the bridge token

Generate a random 64-character password using letters and digits in your password manager. Keep it available on your iPhone. Do not reuse a model API key or a Hermes gateway token.

In the **default** profile, map `G2_BRIDGE_TOKEN` to that value in [Hermes Secrets](https://hermes-agent.nousresearch.com/docs/user-guide/secrets). If you use a local `.env` file instead, edit the existing file in the default Hermes home. The usual paths are `~/.hermes/.env` on macOS and `%USERPROFILE%\.hermes\.env` on Windows. Add one line with `G2_BRIDGE_TOKEN=` followed immediately by the generated value. Keep the file private. Do not overwrite other entries or add a second line for the same key.

Reload the Hermes backend when it is idle if it has not picked up the new value. Open **G2 Bridge** in the sidebar and click **Refresh**. Look for **G2_BRIDGE_TOKEN ready**. The plugin shows the status, never the value.

> **One token gives access to every bot you select**, including its conversation context and tools. Never send the key in chat or put it in a URL. Do not expose the bridge to the public internet.

## Start G2 Bridge

### 1. Choose the address and bots

Keep the server **OFF** while you edit the settings.

- **Bind Host:** Enter the computer's Tailscale IPv4 address. **Do not copy `127.0.0.1` from the screenshots.** It works for testing on the computer only. On your iPhone it points back to the phone.
- **Port:** Choose an unused port, such as `18790`. Enter `0` if you want the bridge to choose one. Use the actual port shown after startup.
- **Profiles & Route Aliases:** Check only the bots you want to reach. Give each a unique alias using lowercase letters, digits, hyphens or underscores. Start with a letter or digit. In this example, `research` uses the alias `work`, `writing` keeps its name, and `default` is not shared.

![G2 Bridge OFF with a ready token, local test address, port and two selected profiles](desktop/05-profiles.png)

### 2. Turn the server on and copy the URL

Click **Turn ON**. Check that **ON** shows the computer's Tailscale address and the port. Under **Endpoint URLs**, click **Copy** next to the bot you want. Keep the full path, including the alias and `/v1/chat/completions`.

![G2 Bridge ON in a local-only test with a separate Copy button for each bot](desktop/06-running.png)

The **Copy** button copies the URL only. Your iPhone will need the token separately. To change settings or stop accepting requests, click **Turn OFF** before disabling the plugin.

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
| Connection Error when opening G2 Bridge from another agent | G2 Bridge is managed from the local **default** profile. Click **Open G2 Bridge as default** (this switches your active chat focus to the default agent's **Bot Chat** on the same machine and returns to G2 Bridge), or open the default agent's **Bot Chat** manually, return to **G2 Bridge**, and click **Refresh**. |
| Save fails | Keep the computer awake. Check Tailscale on both devices, **ON**, the exact port, alias and token. On Windows, if Defender Firewall blocks access, scope an inbound TCP rule to the PC's Tailscale address, the bridge port and the phone's Tailscale address as the remote IP. Do not disable the firewall or forward a router port. |
| Save works, but no reply appears | Check the bot's gateway, current task and pending approvals in Desktop. Look for the question before retrying so you do not submit it twice. |
| Desktop messages do not appear on the phone | The bot keeps its conversation context. The Even app sends the current question and displays its reply. It does not import Desktop history. |
| The server is off after a restart | The backend restores a saved **ON** state if the plugin, token, interface and port are available. Check them, then click **Turn ON** if necessary. A saved **OFF** state stays off. |
| The address or token changed | Update each affected entry in Even. If you rotate the key, update all entries for that bridge. |

[Even's Custom Agent Setup Guide](https://support.evenrealities.com/hc/en-us/articles/18505639031055-Custom-Agent-Setup-Guide) · [Bridge permissions and compatibility](../README.md#security-behavior-and-compatibility)
