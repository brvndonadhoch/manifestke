# Manifest.KE runbook: AWS EC2 + Cloudflare

How the system is deployed, how to set it up once, and how to run it afterwards.

```
visitor -> Cloudflare (DNS, TLS, WAF, rate limits, edge cache, Turnstile)
        -> EC2 security group (443 from Cloudflare ranges only)
        -> nginx (origin certificate, static files, per-IP limits)
        -> gunicorn x2 replicas -> RDS PostgreSQL
                                -> Redis (cache, throttles, Celery queue)
        -> Celery worker + beat -> SES (email), S3 (exports, uploads)
```

## 1. Sizing (estimates, confirm with the load test)

Planning figures: 2,000 registrations per event, bursts of hundreds per minute, designed for 10x (about 5,000 per minute,
roughly 80 requests per second). A registration holds a web thread for about 0.2 s (database plus the Turnstile check).
With 2 replicas x 3 workers x 4 threads = 24 threads, the ceiling is roughly 100+ registrations per second, and the
public page is served mostly from the edge cache.

| Part | Start with | Move up when |
|---|---|---|
| EC2 | `t3.large` (2 vCPU, 8 GB), Elastic IP | The load test shows CPU above 70 % at the plateau, or p95 above 800 ms: use `c6i.xlarge` (non-burstable) |
| Database | RDS PostgreSQL 16 `db.t4g.medium`, 50 GB gp3, automated backups 7 days | Connections above about 70 % of the limit, or CPU above 60 %: next size, then RDS Proxy |
| Redis | The container on the same host | Several web hosts: ElastiCache |

Memory check on 8 GB: web about 0.8 GB, worker 0.5 GB, beat 0.1 GB, Redis up to 0.3 GB, nginx small. There is room.
A `t3` earns CPU credits; for a sustained launch watch `CPUCreditBalance`, or use unlimited mode.

**Scaling path:** (1) vertical: bigger instance, raise `WEB_REPLICAS` / `WEB_CONCURRENCY` / `GUNICORN_THREADS`;
(2) move the Celery worker to its own instance; (3) ALB in front of 2+ web hosts, ElastiCache for Redis, RDS Multi-AZ,
static files to S3 + CloudFront (the web tier is already stateless: sessions in the database, cache and throttles in
Redis, files in S3); (4) a read replica for exports and the dashboard; (5) RDS Proxy or PgBouncer when connection counts
grow. Run Celery beat on exactly one host.

## 2. One-time AWS setup

1. **S3 bucket** (private, "Block all public access" on, default encryption on). One bucket holds `covers/`,
   `uploads/` (attendee files, private) and `exports/` (private).
   - CORS (browsers upload straight to S3):
     ```json
     [{"AllowedOrigins":["https://register.example.com"],"AllowedMethods":["POST","GET"],"AllowedHeaders":["*"],"ExposeHeaders":["ETag"],"MaxAgeSeconds":3000}]
     ```
   - Lifecycle rules: expire `exports/` after 7 days, `backups/` after 35 days, abort incomplete multipart uploads after 1 day.
   - Optional: a CloudFront distribution (origin access control) for the `covers/*` path only, then set `PUBLIC_MEDIA_BASE_URL`.
2. **ECR repository** `manifestke-app` (scan on push on; lifecycle rule to keep the last 20 images).
3. **RDS PostgreSQL 16**, not publicly accessible, security group allowing 5432 from the EC2 security group only.
   Create database `manifestke` and a dedicated user.
4. **EC2** Ubuntu 24.04, Elastic IP, gp3 30 GB, with an **instance profile** that has:
   - optional: managed policy `AmazonSSMManagedInstanceCore`, if you want AWS Session Manager as a browser-based emergency shell;
   - ECR pull: `ecr:GetAuthorizationToken` on `*`, and `ecr:BatchGetImage`, `ecr:GetDownloadUrlForLayer`,
     `ecr:BatchCheckLayerAvailability` on the repository;
   - S3: `s3:GetObject`, `s3:PutObject`, `s3:DeleteObject` on `arn:aws:s3:::BUCKET/*` and `s3:ListBucket` on the bucket.
5. **Security group** for the EC2: inbound 443 from Cloudflare only (section 3 keeps it current), no port 80, and
   **port 22 closed**. The deploy workflow opens 22 for its own runner's single address for the length of a deploy and
   closes it again. Outbound open.
6. **SES**: verify the sending domain (DKIM, SPF, DMARC), request production access (leave the sandbox), create SMTP
   credentials in the SES console, and put them in `.env`.
7. **GitHub OIDC role** (`AWS_DEPLOY_ROLE_ARN`): add the GitHub OIDC identity provider
   (`token.actions.githubusercontent.com`, audience `sts.amazonaws.com`) and a role whose trust policy allows
   `repo:OWNER/REPO:environment:production` and `repo:OWNER/REPO:ref:refs/heads/main` (the `sub` claim, `StringLike`).
   Permissions: ECR push to the repository (`ecr:GetAuthorizationToken` on `*`, plus `BatchCheckLayerAvailability`,
   `InitiateLayerUpload`, `UploadLayerPart`, `CompleteLayerUpload`, `PutImage`, `BatchGetImage` on the repository) and
   `ec2:AuthorizeSecurityGroupIngress` and `ec2:RevokeSecurityGroupIngress` on the instance's security group only (so the
   workflow can open and close port 22 for itself).

## 3. Cloudflare setup

1. **DNS**: an `A` record for `register.example.com` to the Elastic IP, **proxied** (orange cloud).
2. **SSL/TLS**: mode **Full (strict)**; minimum TLS 1.2; Always Use HTTPS on.
3. **Origin certificate**: SSL/TLS, Origin Server, Create Certificate (RSA, your hostname). Save as
   `/opt/manifestke/certs/origin.pem` and `origin.key` (`chmod 600`). Optional but recommended: enable **Authenticated
   Origin Pulls**, download Cloudflare's origin-pull CA to `certs/cloudflare-origin-pull-ca.pem` and uncomment the two
   `ssl_client_certificate` lines in `deploy/nginx/default.conf.template`.
4. **Lock the origin to Cloudflare**: on the server run `deploy/cloudflare-ips.sh` (already done by the bootstrap), then
   from a machine with AWS access: `deploy/sync-security-group.sh sg-XXXX --dry-run`, review, then without
   `--dry-run`. Repeat monthly (nginx's copy refreshes weekly from cron). Check the new rules before removing any older
   open rule.
5. **WAF**: turn on the managed ruleset. Add a custom rule to challenge or block the Django admin path from outside your
   team's IPs: `(starts_with(http.request.uri.path, "/manage-change-this-7f3k/") and not ip.src in {YOUR.IP.ADDRESS})`.
6. **Rate limiting** (limits depend on your plan): for registrations,
   `(http.request.method eq "POST" and starts_with(http.request.uri.path, "/api/v1/public/events/") and ends_with(http.request.uri.path, "/register/"))`,
   per IP, about 60 requests per minute, action block, short mitigation. People at a venue share an IP, so do not set it lower.
   Another for `starts_with(http.request.uri.path, "/api/v1/auth/")` at about 20 per minute.
7. **Cache rules**: cache `/assets/*` (respect the origin's one-year header); cache `/e/*` and `GET /api/v1/public/events/*`
   with "respect origin" (the origin sends `s-maxage=60`); bypass cache for `/api/v1/auth/*`, `/api/v1/events/*`,
   `/api/v1/public/events/*/register/` and the admin path. A change an organizer makes can take up to a minute to appear
   to the public.
8. **Turnstile**: Turnstile, Add widget, your hostname, mode Managed. Put the site key and secret in `.env`.
   A failed Cloudflare verification call blocks registrations (it fails closed), which is the safe direction.

## 4. First deploy

1. On the instance: `sudo mkdir -p /opt && sudo chown ubuntu /opt && git clone <repo-url> /opt/manifestke`. Use a read-only
   deploy key (GitHub, repository settings, Deploy keys). Then `bash /opt/manifestke/deploy/ec2-bootstrap.sh`.
2. `cp deploy/env.production.example .env`, fill it in, `chmod 600 .env`. Put the origin certificate in `certs/`.
3. **Deploy key** (GitHub connects to the server over SSH). On your own machine:
   ```bash
   ssh-keygen -t ed25519 -N "" -C github-deploy -f deploy_key      # creates deploy_key and deploy_key.pub
   ssh-keyscan -t ed25519 YOUR_EC2_HOST                              # copy this output for DEPLOY_SSH_KNOWN_HOSTS
   ```
   On the server, append **one line** to `~ubuntu/.ssh/authorized_keys`: the forced command, then the public key. The key
   can then do nothing except run a deploy:
   ```
   command="/opt/manifestke/deploy/ssh-entry.sh",no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA...your-deploy_key.pub... github-deploy
   ```
   Keep the private key only in GitHub (then delete your local copy).
4. In GitHub, repository **Variables**: `AWS_DEPLOY_ROLE_ARN`, `AWS_REGION`, `ECR_REPOSITORY` (`manifestke-app`), `EC2_HOST`
   (the Elastic IP or DNS name, exactly as used in `ssh-keyscan`), `EC2_SECURITY_GROUP_ID`, `APP_DOMAIN`, and
   `CLOUDFLARE_ZONE_ID` (optional). **Secrets**: `DEPLOY_SSH_KEY` (the private key file), `DEPLOY_SSH_KNOWN_HOSTS` (the
   `ssh-keyscan` line), `CLOUDFLARE_API_TOKEN` (optional, permission Zone, Cache Purge). **Environments**: create
   `production` and add yourself as a required reviewer.
5. Push to `main`. CI runs, then the Deploy workflow builds the image and waits for your approval, then deploys.
6. Create the first admin: `deploy/manage.sh createsuperuser`. Existing events without a form get one with
   `deploy/manage.sh repair_events`. Register at `https://register.example.com/register`.

Every migration must be backward compatible with the previous release (add columns and tables first; drop or rename in a
later release), because old and new containers run side by side for a short time.

## 5. Everyday operations

| Task | How |
|---|---|
| Deploy | Merge to `main`, approve in GitHub (Actions, Deploy). Or on the server: `deploy/deploy.sh <commit-sha>` |
| Roll back | Actions, Rollback, enter the previous full SHA (printed at the end of each deploy and in `.previous_tag`). Database migrations are not undone |
| Management command | `deploy/manage.sh <command>` |
| Logs | `docker compose -f docker-compose.prod.yml logs -f web worker` (JSON lines with `request_id`) |
| More web replicas | Change `WEB_REPLICAS` in `.env`, then `deploy/deploy.sh $(cat .deployed_tag)` |
| Email backlog | `docker compose -f docker-compose.prod.yml exec redis redis-cli -n 0 llen celery`; failed emails in the Django admin under Email logs |
| Health | `/healthz` (public), `/readyz` (private addresses only) |

**Privacy requests (GDPR).** `POST /api/v1/organizations/{id}/privacy/export/` returns everything held about an email
address; `.../privacy/erase/` with `{"email": "...", "confirm": true}` (owners only) wipes their answers, releases their
places and deletes their uploaded files, and keeps event totals consistent. Both accept an optional `event_id`. The audit
log records that it happened, never the address. A screen for this in the admin app is not built yet.

## 6. Backups and restore

- **RDS** takes automatic snapshots (7 days, point-in-time recovery). Test a restore to a new instance once.
- **Independent copy**: cron runs `deploy/backup/pg_backup.sh` nightly (02:15) to `BACKUP_S3_URI`. Set `BACKUP_PING_URL`
  to a dead-man's-switch service so you are told when backups stop.
- **Restore a dump** (practise this on a scratch database first):
  ```bash
  aws s3 cp s3://BUCKET/backups/manifestke-<stamp>.dump - | \
    docker run --rm -i postgres:16-alpine pg_restore --clean --if-exists --no-owner -d "$SCRATCH_DATABASE_URL"
  ```
- S3 objects: turn on bucket versioning if attendee uploads must survive accidental deletion.

## 7. Monitoring

- **Sentry**: set `SENTRY_DSN`. Personal data is not sent (no default PII, request bodies off). Releases are tagged with the
  commit SHA.
- **CloudWatch alarms** worth creating: EC2 `CPUUtilization` and `StatusCheckFailed`, `CPUCreditBalance` (t3), RDS
  `CPUUtilization`, `FreeStorageSpace`, `DatabaseConnections`.
- **External uptime check** on `https://register.example.com/healthz`.
- Logs: containers use rotated JSON files; switch to the `awslogs` driver in `docker-compose.prod.yml` for CloudWatch.

## 8. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Browser shows Cloudflare 521/522 | nginx or the security group: check `docker compose ps`, that 443 allows Cloudflare ranges, and the origin certificate files |
| 525/526 | Origin certificate missing or not valid for the hostname (Full strict) |
| 403 "Origin checking failed" on login | `CSRF_TRUSTED_ORIGINS` must be `https://your-domain` |
| 400 "Invalid HTTP_HOST" | Add the domain to `ALLOWED_HOSTS` |
| Registrations return 403 `turnstile_failed` | Wrong site/secret key pair, hostname not on the widget, or the server cannot reach `challenges.cloudflare.com` |
| 429 for many attendees at one venue | Raise `THROTTLE_REGISTER` and the Cloudflare/nginx limits; they are per IP |
| No emails | Worker not running (`docker compose ps worker`), SES still in sandbox, or SMTP credentials wrong; look at Email logs |
| Deploy job fails at "Deploy over SSH" with a timeout | The security group rule did not open (check the OIDC role may change that group, and `EC2_SECURITY_GROUP_ID`), or a leftover rule from a cancelled run: list and remove stale `github-deploy-temporary` rules |
| "Host key verification failed" | The server was rebuilt or the address changed: refresh `DEPLOY_SSH_KNOWN_HOSTS` with a new `ssh-keyscan -t ed25519 $EC2_HOST` |
| Deploy stops at "New replicas did not become healthy" | The old version keeps serving. Read the container log printed by the script; usually a missing `.env` value or a failed migration |
| Everyone appears to be one IP, or per-IP limits misbehave | `deploy/generated/cloudflare_real_ip.conf` is stale: run `deploy/cloudflare-ips.sh --reload` |
| Images from S3 do not load | Bucket CORS or the CSP `img-src`; check the browser console |
| Export stuck on "Preparing" | Worker down or an earlier job stuck; jobs older than 15 minutes stop blocking new ones |

## 9. Security checklist

- [ ] `DEBUG=false`, unique `SECRET_KEY`, `FIELD_ENCRYPTION_KEY` set and backed up (losing it makes stored 2FA secrets unreadable)
- [ ] Admin path changed from `admin/`, 2FA enabled for every organizer account
- [ ] EC2 security group: 443 from Cloudflare only; port 22 closed except during a deploy; RDS not public
- [ ] The deploy key is limited to the forced command in `authorized_keys`; the private key exists only in GitHub
- [ ] Authenticated Origin Pulls enabled
- [ ] S3 bucket private; CORS limited to your domain
- [ ] Turnstile keys set; Cloudflare WAF and rate rules active
- [ ] Backups arriving; one restore tested
- [ ] SES out of the sandbox; DMARC published
- [ ] GitHub `production` environment requires approval; deploy role limited to this repository
