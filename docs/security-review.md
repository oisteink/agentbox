# Security review of Agentbox

Independent review of the current security model, performed against the
installed code and documentation in this repository. It lists every known
weakness — including the ones explicitly accepted in
[specification.md](specification.md) and [architecture.md](architecture.md) —
what is already done about each, what could or should be done further, and a
score for probability of exploitation and criticality if exploited.

## Method and scope

Reviewed: `src/agentbox/` (CLI, control helper, runtime, config, mounts/ACL,
policy, images, state, sessions, watch, uninstall), `proxy/` (Go proxy and its
goproxy v1.9.2 dependency, including the CONNECT/MITM code paths in the
library), `scripts/install.sh`, `security/vendor/` (seccomp baseline),
`environments/`, templates, and the test evidence in [test status](test-results.md)
and [test strategy](testing.md). Container flags were checked in
`control.py` (`start`, `create_proxy`, `prepare_pki`), the sudo rule in
`install.sh`, and the daemon verification in `runtime.py`.

Threat model used for scoring: the agent and everything it executes are
untrusted, including content it reads (prompt injection). The operator, the
control side, Docker, the proxy, chosen images and host administration are
trusted, as stated in the specification. "Exploitation" is scored against a
hostile agent inside a running environment, and against a compromised agent
image; host-level adversaries are out of scope.

## Scoring scale

| Score | Probability of exploitation (P) | | Criticality if exploited (C) |
| --- | --- | --- | --- |
| 5 | Trivial; an agent can do it by accident | | Severe: all mounts, all environments, all API keys |
| 4 | Likely with ordinary prompt injection | | Major: data or keys from multiple environments |
| 3 | Possible with targeted effort | | Moderate: data from one environment, or availability |
| 2 | Low; requires a kernel bug, compromised dependency or specific host state | | Minor: limited, recoverable impact |
| 1 | Negligible under the stated trust model | | Negligible |

Overall = P x C. Bands: 1-3 low, 4-9 moderate, 10-15 high, 16+ critical.

## Summary

| # | Weakness | P | C | Overall | Status |
| --- | --- | --- | --- | --- | --- |
| W1 | Kernel/rootless escape to the service user | 2 | 5 | 10 High | Accepted, documented |
| W2 | Cross-environment: shared service user | 2 | 4 | 8 Moderate | Accepted, documented |
| W3 | Exfiltration through allowed destinations | 4 | 3 | 12 High | Accepted (design boundary) |
| W4 | Allowed upstream reflects the real API key | 2 | 3 | 6 Moderate | Accepted, documented |
| W5 | Secrets inside mounted projects | 3 | 3 | 9 Moderate | Accepted, documented |
| W6 | Real tokens stored in Docker metadata | 2 | 5 | 10 High | Accepted, documented |
| W7 | One-shot DNS pinning + asynchronous address guard | 1 | 3 | 3 Low | Accepted, documented |
| W8 | Proxy policy bypass bug (proxy or goproxy) | 1 | 5 | 5 Moderate | Mitigated; fuzz gap (new) |
| W9 | Seccomp keeps the broad Moby baseline | 2 | 3 | 6 Moderate | Accepted trade-off |
| W10 | Proxy self-DoS; H1 headers parsed before the limit | 5 | 1 | 5 Moderate | Partially addressed, documented |
| W11 | No automatic recovery when the proxy dies | 3 | 1 | 3 Low | Availability gap (new) |
| W12 | Base images referenced by mutable tags | 1 | 3 | 3 Low | Minor gap (new) |
| W13 | Control-side bug is a trust anchor | 1 | 4 | 4 Moderate | Inherent to the design |
| W14 | Go dependency supply chain | 2 | 2 | 4 Moderate | Addressed (govulncheck) |
| W15 | Host, root, operator account | - | - | - | Out of scope (trusted) |

## What is already done (mitigations in place)

The review verified, not just read, the following controls in code:

- **Default-deny network, two networks per environment.** The agent is only on
  a closed `--internal` bridge in isolated gateway mode; the proxy is the only
  container on the separate external network. No published ports, IPv6
  disabled by container sysctls, `ip_forward=0` in the proxy, `--dns 127.0.0.1`
  so the agent has no DNS channel (`control.py:start`, `create_proxy`).
- **Pinned destinations, no proxy-side resolution.** The control side resolves
  each allowed name at startup, rejects any answer that is non-public,
  host-local or mixed, and pins one public IPv4 (`policy.py:resolve`). The
  proxy dials only the pinned IP for both blind tunnels and MITM destinations;
  it performs no DNS itself (verified in goproxy's `connectDial` ->
  `Tr.DialContext` path in `proxy/proxy.go`). IP literals and non-public
  addresses are rejected at config, policy and dial time.
- **Token hygiene.** Real keys are read from named operator variables, pass
  operator process -> sudo stdin -> helper -> docker CLI environment -> daemon,
  never in arguments, YAML, policy, state or logs. Docker error output is
  withheld when token environment is involved (`runtime.py:run`). The agent
  gets random 256-bit placeholders; injection happens only on an exact
  placeholder (or `Bearer <placeholder>`) match in an authorized header for an
  authorized host/port. A placeholder intended for another destination or
  header is rejected (403), not forwarded. TRACE/TRACK/unknown methods,
  trailers and `Upgrade` are rejected on intercepted traffic; hop-by-hop and
  `Proxy-*` headers are stripped. Regression tests cover TRACE reflection,
  alias ambiguity and duplicate headers over HTTP/1 and HTTP/2
  (`proxy/security_test.go`).
- **Fail-closed lifecycle.** Proxy is dropped before re-validation on apply;
  a failed apply leaves no old credentials and no proxy. `proxy stop` is the
  explicit revocation. Launch outcomes are confirmed via raw exec-inspect with
  ID checks; unknown outcomes quarantine the container. The address guard must
  be running for start/apply (`check_guard`).
- **Container hardening.** Agent: `--cap-drop=ALL`, `no-new-privileges`,
  checksummed seccomp profile (Moby baseline minus Unix sockets/io_uring/
  socketcall, plus connected stream socketpairs), pids/CPU/memory limits,
  `--init`, no extra devices. Proxy: `--cap-drop=ALL`, `no-new-privileges`,
  read-only rootfs, 0.5 CPU/256 MiB/128 pids, no mounts except the read-only
  policy and CA snapshots, no Docker socket.
- **Rootless containment.** Container root maps to the `agentbox` host user,
  so the worst case of a kernel escape is that user, never host root.
- **Bounded control plane.** A single fixed sudo rule, operator-only,
  no-argument locked (`agentbox-control ""`), runs one helper that re-verifies
  its caller (`SUDO_UID`, `getuid`), the Docker socket owner/mode/type,
  rootless mode, daemon ID, cgroup v2/systemd, version >= 28 and data-root
  location on every operation (`runtime.py:verify`). All subprocesses use
  cleaned environments and argv lists; no shell evaluation anywhere.
- **Strict configuration.** Unknown YAML fields and duplicate keys rejected;
  no Docker flags, no secret values, no arbitrary env; exact FQDN hostnames
  only; mount targets validated against reserved container paths and overlap;
  names restricted to a safe character set.
- **Mount handling.** Identity-pinned (device/inode/uid) scans that never
  follow symlinks, reject hard links and special files, skip nested mounts;
  parent directories get traversal-only (`--x`) ACLs journaled for exact
  cleanup; revocation is a named deny ACL on the root; every ACL write
  re-checks node identity through O_NOFOLLOW path descent.
- **Build context safety.** Recipes are packed as tar without following links,
  special files rejected, extracted with Python's `data` filter into a private
  temp directory; builds run on the trusted control side, and the agent has no
  channel to order builds.
- **State and logging.** 0700 service-owned state with atomic writes and an
  installation-wide lock; the operator journal is separate and operator-owned.
  Control logs never contain token values or request bodies; the proxy log
  carries only destination hostname and status.
- **Uninstall.** Root-only, journal-driven, re-validates identities before
  deletion, refuses symlinks/hard links that would change files outside the
  mount, and does not use the normal sudo helper.
- **Dependency hygiene.** `govulncheck` in CI and in the proxy image build;
  Go race tests; PyYAML pinned; install refuses source trees containing
  symlinks.

## Findings

### W1 - Kernel/rootless escape to the service user (P2 C5, accepted)

**Weakness.** Containers share the host kernel. The agent runs with dropped
capabilities, but `unshare(CLONE_NEWUSER)` remains allowed (Moby baseline,
kept by the seccomp delta) and the kernel still permits unprivileged user
namespaces on a rootless host, so a kernel bug reachable from the container's
syscall set can land the attacker as `agentbox` on the host. That user can
read every registered mount (the ACLs are the collaboration mechanism), all
state, and the Docker socket — i.e. the entire agentbox installation.

**Done.** Rootless mapping bounds the escape to `agentbox`, not root.
`cap-drop=ALL`, no-new-privileges, seccomp delta, and the resource limits
reduce the practical attack surface. This is the core accepted risk in
`architecture.md`.

**Further.** A stricter default seccomp profile (see W9) would cut part of the
reachable surface. Per-environment users or a stronger runtime (gVisor/Kata)
would break the "escape = everything" consequence; the specification lists
both as out of scope, so this should stay a documented acceptance until the
threat model changes. Keep the kernel updated; the escape probability is
dominated by kernel bugs in the allowed syscall set.

### W2 - Cross-environment isolation is container-level only (P2 C4, accepted)

**Weakness.** All environments share the `agentbox` user and the dedicated
Docker instance. Two environments do not give two trust domains: any agent
that escapes (W1) immediately sees every other environment's mounts, home
layers, and — via `docker inspect` of proxy containers — every other
environment's real API keys.

**Done.** Explicitly documented ("Felles daemonbruker gir ikke separat
vertsisolering mellom miljøene"). Networks, container layers and policy files
are per-environment, which limits *passive* confusion; the shared user is what
remains.

**Further.** Until per-environment users exist, treat all environments as one
trust domain: do not rely on environment separation for secret protection,
use distinct API keys per environment, and consider a per-environment service
user (or at least scoping: per-environment Docker data roots are not
supported by Moby, so this is a real design change) as the next isolation
step.

### W3 - Exfiltration through allowed destinations (P4 C3, accepted by design)

**Weakness.** The network policy controls *where*, never *what*. An allowed
host on port 80/443 can carry arbitrary data in request bodies and paths, and
an allowed CDN-style domain can be used to receive data through responses.
Prompt injection is the easy trigger: an agent that reads a secret file in a
mounted project and "helpfully" includes it in a request to an allowed API
does not need any vulnerability. The specification states this boundary
explicitly.

**Done.** Default-deny exact host/port allowlist, no subdomains, pinned IPs,
no content scanning, and the token mechanism ensures the *real* API key value
itself is not what gets exfiltrated (the agent only holds placeholders, and a
placeholder sent anywhere outside the proxy is worthless).

**Further.** The realistic risk is mounted data (W5) leaving through an
allowed API. Options in increasing order of cost: operational guidance to
keep allowlists minimal and per-task (documented in `usage.md`); per-request
egress size/count logging from the proxy to make large or unusual transfers
visible (cheap, new); egress content scanning/DLP (large, out of scope).
Also note the proxy does not rate-limit: an agent can stream unlimited
volume to an allowed destination within its resource limits.

### W4 - An allowed upstream can reflect the real key (P2 C3, accepted)

**Weakness.** For credential destinations the proxy terminates TLS and
injects the real key into the header. A malicious, compromised or
debug-enabled allowed service can echo the header back in a response body.
Responses are not scanned for secrets. Once the agent sees the real key it
can use it directly (bypassing the placeholder mechanism) or exfiltrate it
through another allowed destination.

**Done.** Documented in the specification ("En godkjent upstream kan reflektere
en ekte nøkkel i responsen"). TLS interception is opt-in per explicit
credential rule, and the upstream certificate is validated against the pinned
connection.

**Further.** Use scoped, revocable API keys with minimal permissions per
environment; keep a runbook for upstream key revocation. Per-environment keys
limit the blast radius. Scanning responses for the injected value is possible
on the proxy side (it knows the value) and cheap for credential destinations;
it would not cover key material the agent already holds from files, so weigh
it against the added coupling.

### W5 - Secrets inside mounted projects (P3 C3, accepted by design)

**Weakness.** Whatever is in a registered mount is readable by the agent:
`.env` files, git remote URLs with embedded credentials, OAuth data in an
explicitly mounted tool HOME, SSH keys, and so on. Combined with W3 this is
the main data-loss path. The specification acknowledges it ("Kataloginnhold
som `.env` blir tilgjengelig...").

**Done.** Mounts are explicit per environment, `ro` mode is available,
revocation exists, and tool secrets that live outside mounts (e.g. the real
API keys) are not exposed by this mechanism.

**Further.** Prefer `ro` mounts for read-only inputs; mount a dedicated
tool-HOME volume instead of a directory that also contains secrets; keep
secrets outside registered trees. This is operational policy more than code.

### W6 - Real tokens in Docker metadata (P2 C5, accepted)

**Weakness.** The real key is passed to the proxy container as environment,
which Docker stores in container configuration: readable on disk in the
agentbox-owned data root and via `docker inspect` by any process with the
Docker socket. A W1 escape therefore exposes *all* environments' keys at
once, even if the proxy containers are stopped.

**Done.** Documented explicitly; the value is never in argv, config files,
state, or logs; error output is withheld; the placeholder map stored in state
is token-free.

**Further.** The only complete fix is not storing the value in the daemon's
metadata at all — e.g. a per-environment secret channel the proxy reads at
start (socket/fd passing or a file in a private mount created per start)
instead of container env. Docker has no native mechanism, so this is a
sidecar-style design change; weigh it against the accepted risk. Cheaper
mitigations: per-environment keys and rotation discipline (see W4).

### W7 - One-shot DNS pinning and the asynchronous address guard (P1 C3, accepted)

**Weakness.** Names are pinned once at startup/apply. If the host's own
addresses change, the systemd user guard notices about a second later and
stops the environment; the window is not atomic. During it, the pinned IP
could match a new host address and the proxy would dial the host (MITM
destinations still require a valid upstream certificate; blind tunnels depend
on the agent's own TLS validation). Conversely, a legitimate server move
requires an explicit `proxy apply`.

**Done.** Documented ("Vakten er asynkron... nettverksadministrasjon på
verten er betrodd"). Start and apply refuse to run unless the guard is
active, and stopped-on-address-change environments cannot be resumed without
explicit recreation.

**Further.** A dial-time re-check would need the proxy to see a fresh host
address list (e.g. a file the guard refreshes), which adds a shared-file
mechanism to the proxy; given the trusted-host premise, the current design is
a reasonable stop. Keep the guard's ~1s cadence and document that host
network changes are a trusted operation.

### W8 - Proxy policy bypass bug (P1 C5, mitigated; fuzz gap)

**Weakness.** The proxy is the *actual* network boundary and it runs a
third-party HTTP/TLS parser (goproxy) in front of the policy. A parsing bug,
smuggling technique, or Go dependency vulnerability that defeats the
destination or header checks would let an agent reach arbitrary destinations
(including the host and LAN via the proxy's external network) and possibly
forge credential injection. The code paths are small and carefully written —
exact authority checks, SNI binding, method whitelist, placeholder matching —
but they are not fuzz-tested and have not had a dedicated security audit.

**Done.** Security regression tests (TRACE reflection, alias ambiguity,
duplicate headers, H1/H2), race detector, `govulncheck`, fail-closed error
handling (any panic or parse failure returns 403/503 and dials nothing),
bounded headers/slots/memory, and the pinned-IP dialer which means even a
logic bug that "allows" a name cannot redirect it to a non-pinned IP.

**Further.** This is the highest-value hardening step available:
fuzz the proxy's request handling (h1 raw parser input, CONNECT lines,
header/placeholder edge cases, H2 extended CONNECT) with a harness that
asserts "no upstream connection for denied input". A second, independent
review of `proxy.go`'s policy functions is worth doing once. Re-evaluate
goproxy at upgrade time; the dependency is small but not maintained for
security assurance.

### W9 - Seccomp keeps the broad Moby baseline (P2 C3, accepted trade-off)

**Weakness.** The agent profile is the Moby default baseline (checksummed,
pinned revision) with a delta that only removes Unix-socket creation,
datagram socketpairs, `socketcall` and io_uring. The baseline still allows
`ptrace`, `mount`, `unshare`, `setns`, `bpf`, `process_vm_readv/writev`,
`kcmp`, `iopl`/`ioperm`, `init_module` etc. Most are neutered by
`cap-drop=ALL` and the user namespace, but they remain part of the kernel
attack surface (W1) — for example `unshare` + a fresh user namespace.

**Done.** The baseline is revision-locked by SHA-256, the delta is generated
at install time, and the compatibility rationale (tools that need sockets) is
documented in `decisions.md`.

**Further.** Evaluate a stricter profile: block `ptrace`, `mount`, `umount*`,
`setns`, `bpf`, `process_vm_*`, `kcmp`, `iopl`, `ioperm`, `init_module` and
similar by default, with a compatibility note for tools that break (Node and
Python generally do not need them). This directly shrinks W1. The repository
policy says the isolation profile is not widened automatically for
compatibility; tightening needs the same lab pass as widening
(`testing.md` item 3).

### W10 - Proxy self-DoS, including H1 parsing before the header limit (P5 C1, partially addressed)

**Weakness.** An agent can exhaust the proxy's 128 connection slots or 256 MiB
memory trivially. Specifically for intercepted HTTP/1 traffic, header size is
counted *after* goproxy has parsed the head, so a large head is buffered
before the 32 KiB check rejects it. A crashed or saturated proxy blocks the
agent's egress (fail-closed) but provides no service until the operator acts.

**Done.** Resource limits, `MaxHeaderBytes` on the server side, the post-parse
check, idle deadlines on every connection (including hijacked tunnels),
bounded certificate cache, and the documented acceptance that the container
memory limit is the residual backstop.

**Further.** Accept as self-only availability risk, or add an early bounded
peek on the MITM h1 path. The missing piece is recovery, see W11.

### W11 - No automatic recovery when the proxy dies (P3 C1, new gap)

**Weakness.** Nothing supervises the proxy container at runtime. If it exits
(crash, OOM, bug), the environment degrades: egress is blocked and `status`
shows degraded, but nothing restarts the proxy. The agent (or a prompt-injected
agent, which has no business interest in this — but a buggy client loop does)
can therefore take the environment's network down until the operator notices.

**Done.** Failure is fail-closed; readiness is checked at creation; `status`
reports the discrepancy; apply/start recreate a missing proxy.

**Further.** Extend the existing `agentbox-watch` service (which already polls
with the shared lock every second) to detect a running environment whose
proxy is not running, and either restart the proxy container or stop the
environment, consistently with the "no old credentials" rule. This reuses an
existing component; no new daemon is needed.

### W12 - Base images referenced by mutable tags (P1 C3, new minor gap)

**Weakness.** Templates pin exact versions of the agent tools, but base images
are mutable tags (`ubuntu:24.04`, `node:22-bookworm-slim`,
`golang:1.27.3-bookworm`). A registry compromise or silent tag change is
picked up at the next `image build`, which runs on the trusted side with
network. The impact is bounded by W1 (a malicious base is untrusted code at
worst, plus whatever kernel surface it touches at build time), but it is an
unpinned input.

**Done.** Recipes are local and operator-controlled; `govulncheck` covers Go
dependencies; the image is rebuilt only from the local context.

**Further.** Pin base images by digest in the bundled templates (keep the tag
as a label) or document that tag drift is accepted. Low cost, real supply-chain
value.

### W13 - The control side is a trust anchor (P1 C4, inherent)

**Weakness.** Everything sensitive flows through one Python helper running as
`agentbox`: Docker mutations, ACL writes, PKI creation, token hand-off. A bug
there is a bug in the security model, and the helper is large (config, images,
mounts, lifecycle, policy all in one dispatch surface).

**Done.** Only the operator can invoke it (sudo rule, no arguments); it
re-verifies its own caller and the daemon on every call; strict request
schema; cleaned subprocess environments; atomic state; extensive local and lab
tests; the uninstall path deliberately does not extend its privileges.

**Further.** Keep the surface small; the planned doctor/diagnostics work should
reuse existing operations rather than adding new RPC verbs. Fault-injection
coverage for the lifecycle (partially planned in `testing.md`) is the main
residual risk.

### W14 - Go dependency supply chain (P2 C2, addressed)

**Weakness.** goproxy v1.9.2 and x/net are third-party code in the boundary
component; vulnerabilities appear over time.

**Done.** Version-pinned `go.mod`/`go.sum`, `govulncheck` in `scripts/check.sh`
and inside the proxy image build, race and vet in CI.

**Further.** Keep the govulncheck cadence on every proxy rebuild; re-run the
proxy lab scenario on any dependency bump.

### W15 - Host, root and the operator account (out of scope)

By the stated trust model the host, root, and the developer account can see
everything (mounts, state, keys in the operator's own environment). Agentbox
deliberately does not defend against these; the report scores nothing here,
only records the boundary. The practical consequence: on a shared or
multi-admin host, "the developer" is the unit of trust, and the agentbox
install must not be placed on a host where other users matter.

## Verification gaps that affect this assessment

From [testing.md](testing.md#åpne-verifikasjonshull), the ones that matter for
the scores above:

- Controlled UDP/DNS and host/LAN receiver tests (A7/A8): the "no direct
  channel" claims rest partly on older evidence; the scores for W3/W7 assume
  the network claims hold.
- Alternative socket/io_uring syscall attempts against the installed seccomp
  profile (A10): supports the W9 scoping.
- Fault injection of backend launch and concurrent emergency stop (lifecycle
  correctness): supports W13.
- Address guard behavior under real address changes: supports W7.
- Concurrent manual ACL changes: supports the mount findings.

## Prioritized recommendations

1. **Fuzz the proxy** (W8). Smallest effort with the largest effect on the
   actual network boundary.
2. **Proxy recovery in `agentbox-watch`** (W11, W10). Reuses an existing
   component; turns the self-DoS from "operator must notice" into bounded
   degradation.
3. **Pin base images by digest in the bundled templates** (W12).
4. **Evaluate a stricter default seccomp profile** (W9), with the lab pass
   required by `testing.md` item 3.
5. **Operational policy** (W3, W4, W5): minimal per-task allowlists, scoped
   revocable per-environment API keys, `ro` mounts and secrets-outside-mounts
   guidance. Most of the realistic data-loss risk is operational, not
   technical.
6. **Document the trust domain explicitly** (W2): environments on one host
   share a trust domain; do not place secrets in one environment expecting
   another to be safe from a kernel escape.
7. **Larger, revisit only if the threat model changes** (W1, W6): per-environment
   service users, secret delivery that bypasses Docker metadata, or a stronger
   runtime (gVisor/Kata). All are currently out of scope by the specification.

## Status of the report

This review is an assessment of the current source state; it is not a test
result. Where a claim rests on code reading rather than an executed test, it is
marked accordingly. Accepted weaknesses are quoted from the specification and
architecture documents; new items (W8 fuzz gap, W11, W12) are recommendations,
not findings of broken behavior — no bypass of the current policy was found
in this review.
