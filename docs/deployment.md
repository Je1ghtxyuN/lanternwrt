# Deployment guide

[English overview](../README.md) · [中文概览](../README.zh-CN.md) · [Monitoring](monitoring.md)

Pick one installation for each router. Two collectors can measure different paths, but multiple editors may compete for the same rpcd transaction. Always leave an independent way back into the router.

## Separate host

The supplied Compose project binds only to `127.0.0.1:8787`. The container runs as UID 10001 with a read-only root, a temporary `/tmp` and a named volume mounted at `/data`. That volume contains the SSH identity, pinned host key, administrator password hash, probe settings and history. Protect it like a router administrator credential.

```sh
docker compose up -d --build
docker compose ps
```

For remote setup, forward the host's port from your workstation.

```sh
ssh -N -L 8787:127.0.0.1:8787 dashboard-host
```

Open [the local dashboard](http://127.0.0.1:8787/). Enrollment accepts a loopback origin. Complete it before allowing other users on the host to reach this port. Use a unique dashboard password of 12–256 characters. The browser session expires after 12 hours or on service restart. The administrator password is hashed with scrypt.

Enter the router's address as seen from the server or container. Check the host key through an independent trusted connection. On a typical Dropbear router, use the public key fingerprint for the algorithm displayed by the wizard.

```sh
dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key | grep -i fingerprint
```

If your device uses a different key type, select the corresponding host key file. Stop if its fingerprint differs. Install the dashboard's dedicated public key using one of the options below. Do not replace the router's existing keys.

### Restricted SSH gateway

The [gateway archive](https://github.com/Je1ghtxyuN/lanternwrt/releases/latest/download/lanternwrt-gateway.tar.gz) contains a forced command, a field-filtered collector, a gateway for scoped UCI operations, a probe helper and the license. It contains no user-specific keys. The router needs Dropbear, ucode with fs, ubus and UCI modules, netifd and rpcd. Keep your administrative SSH session open.

1. Verify the archive's SHA-256 against the same release. Review the file list. Back up existing `lanternwrt-*` helpers before replacing them.
2. Install the helpers with your **existing admin alias**. The example uses `openwrt-admin`.
3. Select **Use installed restricted RPC gateway** in the wizard. Copy the complete line, starting with `command=`, into `/etc/dropbear/authorized_keys` as a new line. Check that this key does not also appear without restrictions.
4. Confirm the independently checked fingerprint and connect. **Enable configuration changes** grants the dashboard access to the supported edits.

```sh
tar -tzf lanternwrt-gateway.tar.gz
ssh openwrt-admin 'umask 077; tar -xzf - -C /etc/dropbear' < lanternwrt-gateway.tar.gz
```

The key can collect network identifiers, check gateways and resolvers reported by netifd, and invoke the defined RPC operations. It has meaningful network administration privileges. For a strictly read-only key use the [collector-only profile](read-only-ssh.md) with the preconfigured mode and omit both editing and router-side probes.

**Full root key.** If you leave the gateway option unchecked, the wizard shows a plain public key. Granting that key to root permits arbitrary administrative SSH commands. The read-only dashboard setting only governs what the dashboard allows. A restricted key is preferable.

### Run without Docker

Python 3.10 or later with SQLite and scrypt support, plus OpenSSH client tools, is sufficient. Commands run at the repository root.

```sh
# Isolated demo, no router
python3 -m lanternwrt.server

# First-run wizard, persistent state outside this checkout
python3 -m lanternwrt.server --setup "$HOME/.local/share/lanternwrt"
```

### Preconfigured SSH

Use an existing OpenSSH alias if a trusted local machine or authenticated proxy handles access. This mode skips dashboard authentication. Every client reaching the backend gains its configured privileges. Keep the backend private.

```sh
LANTERN_SSH_TARGET=openwrt-monitor python3 -m lanternwrt.server --router
```

For administration using the v2 restricted gateway, set the following variables **only** for a profile authorized to manage that router. The directory holding the database must be writable.

```sh
install -d -m 700 "$HOME/.local/share/lanternwrt"
LANTERN_SSH_TARGET=openwrt-managed \
LANTERN_RESTRICTED_RPC=1 \
LANTERN_GATEWAY_V2=1 \
LANTERN_ROUTER_PROBES=1 \
LANTERN_DATABASE="$HOME/.local/share/lanternwrt/monitor.sqlite" \
LANTERN_ENABLE_WRITES=1 \
python3 -m lanternwrt.server --router
```

| Setting | Behavior |
| --- | --- |
| `LANTERN_SSH_TARGET` | SSH alias or `user@host`. Batch mode and strict host key checking are required |
| `LANTERN_SSH_CONFIG` | Optional SSH configuration path. Mount dedicated credentials read-only in containers |
| `LANTERN_ENABLE_WRITES=1` | Enable the supported changes, custom targets and manual diagnostics in preconfigured mode |
| `LANTERN_RESTRICTED_RPC=1` | Use the gateway's fixed RPC and probe commands |
| `LANTERN_GATEWAY_V2=1` | Enable reservations with a v2 restricted gateway |
| `LANTERN_ROUTER_PROBES=1` | Collect gateway and DNS timings from the router and request optional driver statistics |
| `LANTERN_ROUTER_ADDRESS` | Numeric router address for a server-to-router ICMP check |
| `LANTERN_DATABASE` | SQLite file. A preconfigured instance without this setting holds the last hour and monitoring preferences in process memory |
| `LANTERN_PROBE_ALLOW` | Comma-separated additional private IP addresses approved for manual checks on the server |
| `LANTERN_ORIGIN` | One additional exact dashboard origin, including scheme and non-default port, without a path or trailing slash |
| `LANTERN_TRUSTED_PROXY=1` | Explicitly allows non-loopback binding of unauthenticated `--router`. This flag does not authenticate anyone |

The setup wizard configures the SSH profile and edit permissions itself. It enables router probes by default and adds a server-to-router check for a numeric address. A v1 restricted key needs updated helpers for router probes and static reservations. Update and verify the helper files before enabling these options.

### Remote access

A private SSH forward works with either mode. For the wizard mode behind an HTTPS reverse proxy, finish enrollment first. Forward the original Host, Origin and cookie headers unchanged and set `LANTERN_ORIGIN` to the HTTPS origin. Keep the backend on loopback. The dashboard expects to be served at the root path.

The optional `lanternwrt.tailnet` relay is for **preconfigured mode only**. It binds an individual Tailscale IPv4 address, checks the peer owner with the local Tailscale CLI and forwards requests to a loopback backend. It does not relay wizard cookies. Set the backend's allowed loopback origin to the forwarded port. Use your own numeric Tailscale user ID and allow only trusted devices in the tailnet policy.

```sh
python3 -m lanternwrt.tailnet --bind "$(tailscale ip -4)" --port 8787 \
  --backend 8787 --owner "$TAILSCALE_USER_ID"
```

The relay serves HTTP inside the private tailnet. Open its exact IPv4 address and port. If a browser proxy intercepts the connection, set a bypass for that host. Never expose an unauthenticated backend to the public internet.

### Upgrade and recovery

Keep the current image or checkout and a protected backup of the data directory. Close or let any pending transaction expire first. Stop the web service before copying SQLite, including its WAL files. Rebuild from the chosen release and keep the same volume. Removing the container alone preserves the named volume. Removing the volume deletes enrollment, SSH identity and history.

For a v1 Docker upgrade, explicitly choose the wizard or retain your old `--router` profile. The container entry point binds inside its network namespace. A preconfigured container now needs `LANTERN_TRUSTED_PROXY=1`, a loopback-only published port and an authenticated front end for remote use. Configure the external origin as documented above. Check `/api/session`, the device name, edit permissions and fresh history samples after upgrading. A failed upgrade can be rolled back by restoring the prior image and configuration.

## On-router installation

Use a firmware with uHTTPd serving `/www`, CGI enabled at `/cgi-bin`, rpcd, netifd, ucode and `ucode-mod-fs`, `ucode-mod-ubus`, `ucode-mod-uci`. Ensure the router already has a root password and trusted management access. The package uses the existing uHTTPd service and exposes the login endpoint everywhere that service is reachable. Restrict management access accordingly.

1. Check free space with `df -h /overlay /tmp`. Allow for the package, filesystem overhead, dependencies, and RAM history. Use a separate host on a nearly full device.
2. Follow [the package commands](../README.md#openwrt-package). The package starts `/etc/init.d/lanternwrt` and installs the frontend at `/www/lantern/`. Visit `/lantern/` with the final slash. No SSH key, Python, Docker or separate HTTP listener is needed.
3. The local root login is verified by rpcd. Use HTTPS or a trusted tunnel. The native dashboard uses a separate HttpOnly session cookie. Sign out when finished.

Wireless data requires appropriate iwinfo support, often `rpcd-mod-iwinfo` and `jsonfilter`. Additional channel and TX metrics require `iw` and driver support. Missing tools can limit diagnostics.

Native editing is enabled after an authenticated root login. To disable it, use the following commands. Set the value back to `1` to re-enable.

```sh
uci set lanternwrt.main.write='0'
uci commit lanternwrt
```

History defaults to RAM. To opt into persistent five-minute summaries, use an existing dedicated mount directly beneath `/mnt` with a name made of letters, digits, underscores or hyphens. Replace `/mnt/data` with that mount.

```sh
uci set lanternwrt.monitor.mount='/mnt/data'
uci commit lanternwrt
/etc/init.d/lanternwrt restart
```

At each sampling run, the configured path is checked against `/proc/mounts`. If it is absent the collector uses RAM. Completed five-minute intervals are saved in `/mnt/data/lanternwrt/`. The unfinished interval may be lost on restart. Removing the mount setting does not erase previously archived data.

```sh
uci -q delete lanternwrt.monitor.mount
uci commit lanternwrt
/etc/init.d/lanternwrt restart
```

To uninstall, use `opkg remove lanternwrt` or `apk del lanternwrt`. Review retained configuration, `/etc/lanternwrt/targets.json` and any external archives separately. The package does not remove LuCI or reset your router's networking.
