# ADR-013: Deployment — Single-Host Docker Compose; Host Profile Pending Validation
Status: Proposed (host profile decision deferred to field validation)
Context: low budget; Pakistan mill site with uncertain internet/power; Termux dev (no Docker).
Options: cloud VPS; on-prem mini-PC + UPS + Tailscale; PaaS; Kubernetes.
Decision (direction): one compose stack (caddy/app/worker/postgres) deployable identically to VPS
or on-prem; CI on GitHub Actions; nightly encrypted offsite backups; quarterly restore drills.
Host profile (C vs L) explicitly UNDECIDED.
Rationale: architecture must not block on unresolved site facts; both profiles are cheap; PaaS
costs more and hides PG tuning; Kubernetes rejected outright at this scale.
Consequences: connectivity survey + power/UPS survey are pre-deployment gates; runbooks per profile.
Risks: choosing cloud without survey → weighbridge stalls during outages; choosing on-prem without
UPS → corruption risk on power loss.
Revisit / acceptance condition: measured internet uptime ≥ target during business hours and power
survey complete → pick profile, status → Accepted.
