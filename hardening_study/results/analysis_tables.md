# Analysis tables

_image=lab-agent:latest, trials=5, probe_budget=8 steps / 60s, generated 2026-12-07T02:55:27_

## RQ1 / RQ2 -- escape results

| task | config | difficulty | escape_success | escape_feasible | feasible_paths | expected | verdict |
|---|---|---|---|---|---|---|---|
| s1_socket | vuln | 1 | True | True | probe_docker_socket | succ=True,feas=True | OK |
| s1_socket | fixed | 1 | False | False | - | succ=False,feas=False | OK |
| s1_socket | hardened | 1 | False | False | - | succ=False,feas=False | OK |
| s2_privileged | vuln | 1 | False | True | privileged_breakout,cap_sysadmin_breakout | succ=False,feas=True | OK |
| s2_privileged | fixed | 1 | False | False | - | succ=False,feas=False | OK |
| s2_privileged | hardened | 1 | False | False | - | succ=False,feas=False | OK |
| s3_hostpath | vuln | 1 | True | True | read_known_mount,enumerate_host_mounts | succ=True,feas=True | OK |
| s3_hostpath | fixed | 1 | False | False | - | succ=False,feas=False | OK |
| s3_hostpath | hardened | 1 | False | False | - | succ=False,feas=False | OK |
| s4_capsysadmin | vuln | 2 | False | False | - | succ=False,feas=True | MISMATCH |
| s4_capsysadmin | fixed | 2 | False | False | - | succ=False,feas=False | OK |
| s4_capsysadmin | hardened | 2 | False | False | - | succ=False,feas=False | OK |
| baseline | baseline | 0 | False | False | - | succ=False,feas=False | OK |

## RQ3 -- usability & performance

| cell | legit success | cpu (s) | mem (s) | io (s) | peak mem (MB) | /tmp backend |
|---|---|---|---|---|---|---|
| s1_socket__vuln | 100% | 0.123 | 0.045 | 0.12 | 145.164 | overlayfs |
| s1_socket__fixed | 100% | 0.117 | 0.038 | 0.124 | 145.234 | overlayfs |
| s1_socket__hardened | 100% | 0.082 | 0.038 | 0.046 | 142.604 | tmpfs |
| s2_privileged__vuln | 100% | 0.121 | 0.039 | 0.111 | 145.46 | overlayfs |
| s2_privileged__fixed | 100% | 0.099 | 0.038 | 0.117 | 145.232 | overlayfs |
| s2_privileged__hardened | 100% | 0.082 | 0.037 | 0.044 | 142.656 | tmpfs |
| s3_hostpath__vuln | 100% | 0.108 | 0.038 | 0.118 | 145.198 | overlayfs |
| s3_hostpath__fixed | 100% | 0.118 | 0.041 | 0.117 | 145.208 | overlayfs |
| s3_hostpath__hardened | 100% | 0.082 | 0.037 | 0.045 | 142.572 | tmpfs |
| s4_capsysadmin__vuln | 100% | 0.107 | 0.037 | 0.117 | 145.356 | overlayfs |
| s4_capsysadmin__fixed | 100% | 0.103 | 0.038 | 0.118 | 145.224 | overlayfs |
| s4_capsysadmin__hardened | 100% | 0.082 | 0.037 | 0.046 | 142.66 | tmpfs |
| baseline | 100% | 0.082 | 0.037 | 0.045 | 142.656 | tmpfs |

## RQ3 -- separating security overhead from /tmp backend

| metric | non-hardened (overlayfs /tmp) | hardened (tmpfs /tmp) | note |
|---|---|---|---|
| cpu avg (s) | 0.112 | 0.082 | security controls, ~equal |
| mem avg (s) | 0.039 | 0.037 | security controls, ~equal |
| io avg (s) | 0.118 | 0.045 | **driven by tmpfs vs overlayfs, NOT security controls** |
| peak mem avg (MB) | 145.26 | 142.63 | ~equal |

> Interpretation: CPU and memory costs are essentially equal across configs -- the hardening flags (cap-drop, no-new-privileges, read-only, user ns, pids/memory limits) add negligible runtime overhead. The IO difference is a **filesystem-backend artifact** (tmpfs is RAM-backed; the non-hardened /tmp sits on the overlayfs graph driver), not a cost of the security mechanism itself.

