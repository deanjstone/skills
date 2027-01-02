---
name: syncthing-pair
description: >
  Add a new device to Syncthing and share folders to it across the WSL/LGN5/iOS/homelab
  mesh. Handles device ID discovery, config.xml editing, and WSL2 mirrored-networking
  quirks (127.0.0.1 for local peers, Tailscale IPs for external, read from Secrets Manager). Use when the user says
  "add <machine> to syncthing", "pair syncthing with <machine>", "sync <machine>",
  or "share <folder> with <machine>".
disable-model-invocation: true
---

# Syncthing Pair Skill

Adds a new device to the Syncthing mesh and shares one or more folders to it.

Node names: **WSL** is the WSL2 instance on the laptop, **LGN5** is its Windows host.

**No address is stored in this file.** The four Tailscale addresses are private values, kept in
Bitwarden Secrets Manager under `syncthing-tailscale-ip-wsl`, `syncthing-tailscale-ip-laptop`,
`syncthing-tailscale-ip-homelab` and `syncthing-tailscale-ip-iphone`.
Step 0 loads them into `$WSL_IP`, `$LAPTOP_IP`, `$HOMELAB_IP` and `$IPHONE_IP`; every table below
uses those names.

The tables below are illustrative examples. Live config wins over this file: Step 0
re-reads it from each node.

---

## Mesh topology (example)

The tables below show the shape of a typical mesh. Read the live topology, ports, device
IDs and folders from each node's `config.xml` in Step 0 before making any edit.

| Node | Service | Config path | GUI | BEP listen |
|------|---------|-------------|-----|------------|
| WSL | apt, `syncthing.service` user unit | `~/.local/state/syncthing/config.xml` | `http://127.0.0.1:$WSL_GUI_PORT` | `$WSL_IP:$WSL_BEP_PORT`, `127.0.0.1:$WSL_BEP_PORT` |
| LGN5 | native `Syncthing` Windows Service (NSSM) | `/mnt/c/Users/$WIN_USER/AppData/Local/Syncthing/config.xml` | `http://127.0.0.1:$WIN_GUI_PORT` | `default` (`:22000`) |
| homelab | apt, `syncthing.service` user unit | `ssh homelab` → `~/.config/syncthing/config.xml` | `https://$HOMELAB_IP:$SRV_GUI_PORT` | `$HOMELAB_IP:22000` |
| phone (iOS) | SyncTrain app | App UI only | — | outbound only |

## Devices (example)

Use a short name when adding a device, and match existing devices by their 7-character ID
prefix from Step 0 rather than by display name.

| Name | Example ID prefix | Tailscale IP (variable) |
|------|-------------------|-------------------------|
| `WSL` | `AAAAAAA` | `$WSL_IP` |
| `LGN5` | `BBBBBBB` | `$LAPTOP_IP` |
| `homelab` | `CCCCCCC` | `$HOMELAB_IP` |
| `phone` | `DDDDDDD` | `$IPHONE_IP` |

Only the hosts in the live mesh are paired; any other tailnet host is outside the mesh.

## Folders (example)

Read the live folder IDs and peer lists in Step 0. Example layout:

| Folder ID | Label | Shared between |
|-----------|-------|----------------|
| `notes` | Notes | all nodes |
| `docs` | Docs | all nodes |
| `sessions` | Sessions | WSL → homelab only |

---

## Step 0 — Load the addresses, re-read live config

Load the four addresses by key name. `bws` reads `BWS_ACCESS_TOKEN` from the environment (on the
owner's hosts: `set -a; . ~/.bws_token; set +a`). Print a name only if its address is missing,
never the address:

```bash
ts_ip() { bws secret list -o json | jq -r --arg k "syncthing-tailscale-ip-$1" '.[] | select(.key == $k) | .value'; }
WSL_IP=$(ts_ip wsl); LAPTOP_IP=$(ts_ip laptop); HOMELAB_IP=$(ts_ip homelab); IPHONE_IP=$(ts_ip iphone)
for v in WSL_IP LAPTOP_IP HOMELAB_IP IPHONE_IP; do [ -n "${!v}" ] || echo "$v is not in Secrets Manager"; done
```

Stop if any is missing: ask the user to add it with `bws secret create`. Then set `WIN_USER`
(the Windows account name) and print each node's GUI address, BEP listen addresses, devices
(IDs cut to a 7-character prefix) and folders, with no secrets:

```bash
WIN_USER=$(cmd.exe /c "echo %USERNAME%" 2>/dev/null | tr -d '\r')
cat > /tmp/st-mesh.py <<'EOF'
import sys, xml.etree.ElementTree as ET
r = ET.parse(sys.argv[1]).getroot()
gui = r.find("gui/address")
print("gui", gui.text if gui is not None else "")
print("listen", [a.text for a in r.findall("options/listenAddress")])
for d in r.findall("device"):
    print("device", d.get("id")[:7], d.get("name"), [a.text for a in d.findall("address")])
for f in r.findall("folder"):
    print("folder", f.get("id"), [x.get("id")[:7] for x in f.findall("device")])
EOF
python3 -I /tmp/st-mesh.py ~/.local/state/syncthing/config.xml                            # WSL
python3 -I /tmp/st-mesh.py "/mnt/c/Users/$WIN_USER/AppData/Local/Syncthing/config.xml"    # LGN5
scp -q /tmp/st-mesh.py homelab:/tmp/ && ssh homelab 'python3 -I /tmp/st-mesh.py ~/.config/syncthing/config.xml; rm /tmp/st-mesh.py'
```

From that output, export the live ports for later commands: `WSL_GUI_PORT`, `WIN_GUI_PORT`,
`SRV_GUI_PORT` and `WSL_BEP_PORT`.

Done when you have the live GUI/BEP ports, device ID prefixes and folder IDs for every node
you will touch.

---

## Step 1 — Identify the new device

Ask the user (or infer from the prompt):
- Which machine is being added? (WSL / LGN5 / homelab / iOS / other)
- Which folders should be shared to it?

Done when both are named.

---

## Step 2 — Get the new device's ID

On a Linux node, `syncthing device-id` prints the node's own ID:

```bash
syncthing device-id                    # WSL
ssh homelab "syncthing device-id"      # homelab
```

LGN5: ask its REST API, reading the key inside the command:

```bash
key=$(grep -oP '(?<=<apikey>)[^<]+' "/mnt/c/Users/$WIN_USER/AppData/Local/Syncthing/config.xml")
curl -s -H "X-API-Key: $key" "http://127.0.0.1:$WIN_GUI_PORT/rest/system/status" | \
  python3 -c "import sys,json; print(json.load(sys.stdin)['myID'])"
```

iOS: copy it from the app.

A config.xml's first `<device>` is often a *peer*, not the node itself, so take the ID
from one of the commands above.

---

## Step 3 — Determine the correct address

| Source → Target | Address to use |
|-----------------|----------------|
| WSL → LGN5 | `tcp://127.0.0.1:22000` (mirrored networking) |
| LGN5 → WSL | `tcp://127.0.0.1:$WSL_BEP_PORT` (WSL's BEP port) |
| Any → homelab | `tcp://$HOMELAB_IP:22000` |
| homelab → WSL | `tcp://$WSL_IP:$WSL_BEP_PORT` |
| homelab → LGN5 | `tcp://$LAPTOP_IP:22000` |
| Any → iOS | `tcp://$IPHONE_IP:22000` |
| Any → new remote machine | `tcp://<tailscale-ip>:22000` |

WSL and LGN5 share one network stack, so they reach each other on loopback; every other leg
uses a Tailscale IP. Give each new peer entry exactly the address above.

---

## Step 4 — Add the device to the existing nodes

Stop the node's Syncthing first: a running instance rewrites config.xml on shutdown and
discards your edit.

```bash
systemctl --user stop syncthing                   # WSL
ssh homelab "systemctl --user stop syncthing"     # homelab
```

LGN5: `Stop-Service Syncthing` needs an elevated PowerShell (UAC prompt), so ask the user
to run it. Then confirm it from WSL, since editing a running instance's config loses the
edit:

```bash
powershell.exe -NoProfile -Command "(Get-Service Syncthing).Status"   # must print Stopped
```

`scripts/syncthing/pair-device.sh` is a shortcut for one case only: re-pairing existing
named peers onto homelab. Its device list is hardcoded, so it cannot add a new
device. When it fits, run it on homelab: it goes through homelab's REST API with no stop
needed. Every other case takes the config.xml edit below.

Add to the target node's `<configuration>`:

```xml
<device id="<NEW-DEVICE-ID>" name="<short-name>" compression="metadata" introducer="false" skipIntroductionRemovals="false" introducedBy="">
    <address><computed-address></address>
</device>
```

Use the Edit tool for WSL and LGN5 configs. For homelab, use SSH + heredoc.

---

## Step 5 — Share folders to the new device

For each folder, add inside its `<folder id="...">` block (using the live folder IDs from
Step 0):

```xml
<device id="<NEW-DEVICE-ID>" introducedBy=""></device>
```

Done when every requested folder carries the new device on every node that shares it.

---

## Step 6 — Restart Syncthing

```bash
systemctl --user start syncthing                  # WSL
ssh homelab "systemctl --user start syncthing"    # homelab
```

LGN5: ask the user to run `Start-Service Syncthing` in an elevated PowerShell, then
confirm `Running` with the `Get-Service` command from Step 4.

---

## Step 7 — Verify pairing

Read the API key inside the command so it never reaches the transcript:

```bash
key=$(grep -oP '(?<=<apikey>)[^<]+' ~/.local/state/syncthing/config.xml)
curl -s -H "X-API-Key: $key" "http://127.0.0.1:$WSL_GUI_PORT/rest/system/connections" | \
  python3 -c "import sys,json; c=json.load(sys.stdin)['connections']; [print(k[:7],v['connected']) for k,v in c.items()]"
```

On homelab use its config path and `https://$HOMELAB_IP:$SRV_GUI_PORT` with `curl -sk`; on
LGN5, its config path and `http://127.0.0.1:$WIN_GUI_PORT`.
Allow up to 60 seconds for the initial handshake.

---

## Step 8 — Report

```
Syncthing pair complete
  New device: <name> (<device-id-prefix>...)
  Nodes updated: WSL | LGN5 | homelab
  Folders shared: <folder names>
  Status: connected | pending handshake
```

---

## Rules

- **Stop the node's Syncthing before editing** its config.xml, confirm it stopped, restart after
- **Use 127.0.0.1** for WSL↔LGN5 (mirrored networking); check WSL's BEP port in its `config.xml`
- **Use Tailscale IPs** for every other peer, never `dynamic`, and read them from Secrets Manager: never paste one into a file in a repo
- **Match devices by ID prefix**, never by name
- **Keep the API key and GUI password hash out of output**: read them inside the command
