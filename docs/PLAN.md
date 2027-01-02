# RangeCheck: project plan

**Goal:** a public portfolio project for the Canadian aerospace and defence market that detects ADS-B spoofing by cross-checking each aircraft's claimed position against an independent range measurement.

**Rule for every phase:** it ends with working, tested code on `main`, an updated README, a Medium article (what was built, what was learned, what the next phase is) and a LinkedIn post linking to it.

## Phases at a glance

| Phase | Name | Main output | Estimate (part-time) |
|---|---|---|---|
| 0 (done) | Foundation | Repo, plan, README, architecture | 2-3 days |
| 1 (done) | Core detection | Black Picket (Java detector) + replay + attacks + scoring (CLI) | 2-3 weeks |
| 2 | Dashboard | Web map with live alerts and scenario buttons | 1-2 weeks |
| 3 | Production-ready | Docker, CI, AWS with OpenTofu + Ansible, monitoring, outage tests | 3-4 weeks |
| 4 | AI + multiple Range Stations | ML detector, second Range Station, comparison | 3-4 weeks |
| 5 | Showcase | Demo video, final article, resume and LinkedIn update | 1 week |

---

## Phase 0: Foundation

**What:** create the repo, write this plan, the README skeleton, the architecture diagram and the data/licence notes.

**How:** GitHub repo `rangecheck-adsb`, `main` branch, short-lived feature branches merged by pull request (even solo, it shows process). GitHub Issues or a Projects board for the tasks of each phase.

**Done when:** repo is public, README explains the problem in plain words, plan is committed.

**Medium:** "Why I'm building an ADS-B spoofing detector: aircraft broadcast their position with no authentication". Next: Phase 1.
**LinkedIn:** short announcement: the problem, the independent range measurement idea, link to the repo and the article.

## Phase 1: Core detection (local)

**What:**
- Recorder: real ADS-B traffic around Toronto Pearson from the OpenSky Network (non-commercial licence).
- Synthetic sample recording so anyone can run it without an account.
- Black Picket, the Java detector (core Java, no frameworks): tracks per aircraft, three checks:
  1. kinematics (impossible speed),
  2. range reply (ghosts don't answer range interrogations),
  3. range match (claimed position vs measured slant range).
- Replay tool with attacks: ghost aircraft, position jump, slow drift.
- Scoring report: caught, missed, time to detect, false alarms.
- Python CLI (`rc.py`) for build, run, replay, report.
- JUnit tests for the Java checks, pytest for the Python tools.

**How:** stdlib-only Python, plain Java 17. Detection runs on recording time, not wall-clock time, so results are reproducible.

**Done when:** `rc.py demo` shows ghosts and jumps caught with zero false alarms on normal traffic across several random seeds; the drift attack is documented as a known miss.

**Medium:** "Catching fake aircraft with one Range Station: what worked, and the attack it can't see". Next: Phase 2.
**LinkedIn:** a results table (caught / missed / false alarms) and one lesson learned.

## Phase 2: Dashboard

**What:** FastAPI backend + HTML/JavaScript + Leaflet map. Aircraft coloured by status (verified, unverified, suspect), Range Station with range rings, live alert list, scenario buttons, report view.

**How:** the dashboard calls the same functions as the CLI; Black Picket stays the single source of truth.

**Done when:** one click runs a scenario and the spoofed aircraft stands out on the map: orange for a ghost (`UNVERIFIED`), red for a position that contradicts the evidence (`SUSPECT`); screenshots and a short GIF are in the README.

**Medium:** "Turning a detector into something people can see". Next: Phase 3.
**LinkedIn:** a 20-30 second screen recording of a ghost aircraft being flagged.

## Phase 3: Production-ready

**What:**
- Docker images + `docker compose` (Black Picket, dashboard, database, monitoring): one-command start.
- GitHub Actions: build, tests, lint, `tofu validate`, `ansible-playbook --syntax-check` on every push.
- PostgreSQL + PostGIS for tracks and alerts; Prometheus + Grafana for metrics.
- AWS deployment: OpenTofu creates the network and a Linux EC2 instance; Ansible installs and configures everything; Nginx + Let's Encrypt for HTTPS.
- Outage scenarios: traffic surge, Black Picket crash and auto-restart, slow database.

**How:** AWS only for the basics (EC2, VPC, security groups, optionally S3). Everything else is open source and portable:

| Need | AWS managed | What we use |
|---|---|---|
| IaC | CloudFormation | OpenTofu |
| Config | Systems Manager | Ansible |
| Database | RDS | PostgreSQL + PostGIS |
| Metrics/logs | CloudWatch | Prometheus + Grafana (+ Loki) |
| Object storage | S3 | MinIO (or S3) |
| HTTPS | ALB + ACM | Nginx + Let's Encrypt |

**Done when:** `tofu apply` + `ansible-playbook` brings up a working public demo; `tofu destroy` removes it; CI is green.

**Medium:** "From laptop to cloud with open-source tools: OpenTofu, Ansible and Docker". Next: Phase 4.
**LinkedIn:** architecture diagram + the live demo link.

## Phase 4: AI + multiple Range Stations

**What:**
- Second (and third) simulated Range Station: with two ranges the drift attack becomes visible.
- ML anomaly detector (scikit-learn, e.g. Isolation Forest) trained on normal traffic features.
- Side-by-side scoring: rules vs ML vs combined, on the same scenarios and seeds.
- More attacks: slow drift, flooding, replayed tracks.

**Done when:** the drift attack is caught, and a table compares detection rate, false alarms and time to detect for each method.

**Medium:** "Rules vs machine learning for ADS-B spoofing detection: an honest comparison". Next: Phase 5.
**LinkedIn:** the comparison chart and the main takeaway.

## Phase 5: Showcase

**What:** 2-3 minute demo video, polished README, a final Medium summary of the whole journey, resume bullet points and the LinkedIn "Featured" section.

**Medium:** "What building RangeCheck taught me about avionics security, cloud and AI".
**LinkedIn:** final project post with the video.

---

## Ground rules

- Only public principles and public data. No employer documents, ICDs, timing values or internal content.
- OpenSky data is for non-commercial use; the repo ships only a synthetic sample plus the recorder script.
- It's a research prototype, not a certified aviation system: say so in the README and the posts.
