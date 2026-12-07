# SlothSentry Pager

*Trust Nothing. Verify Everything.*

**Author:** CyberSloth  
**Version:** 1.0.7  
**Target:** WiFi Pineapple Pager  
**Category:** Incident Response (`incident_response`)

## Overview

SlothSentry Pager is the self-contained community edition. It is a local security and system health assessment for the WiFi Pineapple Pager. It displays results in the native payload console and saves a report on the device. Use it only on equipment you own or are authorized to assess.

## Features

- Displays system information and checks saved Dropbear SSH authentication settings and authorized-key file permissions.
- Checks firewall configuration syntax and the presence of an nftables firewall table.
- Checks memory usage, storage usage and temperature against configurable warning thresholds.
- Checks the local IPv4 default route and inventories IPv6 interface status, link-local/unique-local/global-unicast addresses and main-table routes.
- Reviews IPv6-capable fw4 input and forward base-chain hooks and their default policies, and records local IPv6 TCP listening and UDP unconnected bound sockets.
- Optionally checks whether Tailscale IPv4 and IPv6 addresses are available.
- Audits runtime IPv4/IPv6 TCP listeners and unconnected bound UDP sockets using kernel socket tables, associates socket inodes with observed process owners, classifies local bindings and checks recognized Dropbear launch options.
- Optionally evaluates observed sockets against a locally configured approved-service list; records a conventional TCP service snapshot and up to 20 recent Dropbear log entries when supported.
- Displays pass, fail and warning totals and saves a local health report.

## Requirements and usage

- WiFi Pineapple Pager with its native Bash payload environment and `LOG` command.
- Mounted, writable `/mmc` storage and standard Linux utilities (including `awk`, `cat`, `cut`, `date`, `df`, `find`, `free`, `grep`, `ls`, `mkdir`, `chmod`, `mktemp`, `rm`, `uname` and `uptime`).
- Individual assessments depend on the availability of UCI, `fw4`, `nft`, `ip`, `netstat`, `logread` and a readable temperature sensor. Tailscale is optional. The runtime listener audit needs readable `/proc/net` and process file descriptors under `/proc`, plus `ls`, `cat`, `awk` and Bash 4 or newer. Native byte order is obtained from the Bash executable ELF header via `/proc/self/exe`; no `od` utility is required.

Place `payload.sh` in a dedicated payload directory, such as `library/user/incident_response/slothsentry-pager/` in the community repository. For manual installation on the Pager, copy that directory into its user payloads under `/mmc/root/payloads/user/incident_response/`. Select **SlothSentry Pager** in the native Payloads menu and run it. Review the displayed summary. Do not launch it in an ordinary shell without the native Pager environment.

No remote server, credentials, external download or additional payload resource is required. The standalone `hostname` and `stat` utilities are not required.

## Configuration

No configuration is required if the supplied defaults are appropriate for the device. Optional settings are defined near the beginning of `payload.sh`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `REPORT_DIR` | `/mmc/root/slothsentry-pager/reports` | Local report directory |
| `SENSOR` | `/sys/class/hwmon/hwmon0/temp1_input` | Temperature sensor input; verify for your device |
| `TEMP_LIMIT` | `75` | Temperature warning threshold (degrees Celsius) |
| `STORAGE_LIMIT` | `85` | Storage warning threshold (percent) |
| `MEMORY_LIMIT` | `90` | Memory warning threshold (percent) |
| `RETENTION_DAYS` | `30` | Report retention age in days |
| `APPROVED_LISTENERS` | Empty Bash array | Local service policy; no services are approved by default |

Warnings are raised when measured utilization or temperature meets or exceeds the configured threshold. The temperature threshold is a configurable project default, not a manufacturer-certified limit.

## IPv6 assessment

IPv6 checks use local Linux interface settings, `ip -6`, nftables and kernel socket tables. No packets are sent to test remote connectivity. IPv6 disabled on all assessed non-loopback interfaces is informational, not a failure. Addresses, socket counts and route availability are observations rather than security verdicts. No IPv6 default route may be intentional. Incomplete readings or an unverified/accept default firewall policy may produce a warning. A default drop policy alone does not establish effective filtering: review rules, interface zones and other applicable policies. IPv6 socket entries in the report contain kernel-format hexadecimal local address/port values; they do not prove external reachability. Tailscale is optional. IPv6 functionality depends on firmware and installed utilities.

## Runtime listener security

The payload reads local IPv4 and IPv6 kernel socket tables and identifies TCP sockets in LISTEN state and unconnected bound UDP sockets. It associates socket inodes with observed process file descriptors, records process names and PIDs, and classifies bindings as `loopback`, `specific` or `wildcard`. IPv4-mapped IPv6 addresses are treated conservatively as specific bindings. If byte order, socket tables or ownership cannot be established, the corresponding assessment warns instead of assuming a pass. The owner inventory captures process paths before launching `ls`, avoids the collector's `/proc/self/fd` alias, and retries incomplete inventories up to two additional times. Persistent errors are reported, and partial inventories are not certified as complete. The inventory is a snapshot of the payload's network namespace; sockets and processes may change during collection. Byte-order detection assumes Bash is a native ELF executable running on the local Linux kernel; unknown byte order limits binding classification. It does not cover every socket type or connected UDP socket.

The optional `APPROVED_LISTENERS` array accepts entries in the form `protocol:port:process:scope`, where protocol is `tcp4`, `tcp6`, `udp4` or `udp6`; port is a decimal number from 1 to 65535; process is the observed kernel process name; and scope is one of `loopback`, `specific` or `wildcard`. Review the local inventory and verify each service independently before adding your own entries. The list is intentionally empty by default, so the payload warns that unexpected services have not been assessed. It never learns or approves services automatically. Unexpected or unresolved sockets trigger warnings. This policy checks observed names, ports and binding scopes, not binary integrity, exact interface authorization, or reachability. Keep any populated policy private if it reveals your configuration.

For observed Dropbear TCP listener processes, the payload separately examines recognized launch options for password-disable and root-login/password blocking flags. It does not save raw command-line arguments. Missing or unsupported flags produce warnings; this is not a live authentication test or a full comparison of every runtime setting with saved configuration. Some firmware builds may behave differently. No connection attempts, password attempts, external scanning, or service changes are performed.

## Reports and privacy

Reports are stored locally in `REPORT_DIR`. The payload creates the directory with restricted permissions and uses unique report filenames. It automatically removes matching regular health-report files directly inside that directory using `find -mtime +RETENTION_DAYS` (with the default, normally after 31 full days). Back up any reports you wish to retain longer.

Reports may contain sensitive hostnames, network addresses, firewall rules, listening services and authentication logs. Keep them private and redact them before sharing. The payload does not upload reports, install packages, restart services, change SSH or firewall configuration, or scan other devices. Its filesystem changes are limited to local report creation, directory permissions and report retention.

## Interpreting results

- **ALL CHECKS PASSED:** No failures or warnings were recorded by the implemented checks.
- **WARNINGS DETECTED:** Review limited, unavailable or out-of-threshold checks.
- **ATTENTION REQUIRED:** Review failed assessments.

The assessment is informational, not a comprehensive security audit. It does not implement automatic baseline-drift tracking or cryptographic configuration-integrity verification. SSH checks inspect saved configuration and recognized launch flags on observed Dropbear listener processes, not live authentication. The authorized-key check is limited to file presence and mode, not ownership or key contents. Firewall syntax and table presence do not establish effective filtering. Route and VPN address checks do not establish end-to-end connectivity; policy-routing tables are not evaluated. IPv4/IPv6 addressing, binding scopes and socket ownership do not establish internet exposure, and process names do not verify executable integrity. The recorded service and log entries require manual review.

## References

- [Hak5 WiFi Pineapple Pager payload library](https://github.com/hak5/wifipineapplepager-payloads)
- [Hak5 Pager payload development documentation](https://documentation.hak5.org/wifi-pineapple-pager/payloads-1/speedrunning-payload-dev)
- [Dropbear upstream server option definitions](https://github.com/mkj/dropbear/blob/master/src/svr-runopts.c)
