# Task 7: physical iPhone review

Final functional checkpoint, 2026-12-09: user confirmed login/UI/FAIL/download/Viewer checks and then cancelled fresh queued job `ee7e448c-dc70-466c-a39a-a2829dfbb88a` on iPhone. SQL Operator cancellation at 18:28:18 PST matches actual iPhone-IP/Safari HTTPS POST 302, zero Attempts; this queued cancellation is independently verified. Other manual UI outcomes remain user-reported. All four temporary review accounts were audit-deactivated with session invalidation; both staged jobs are cancelled, listeners 8443/8081 verified closed. Do not reuse the expired/deactivated session below. User subsequently confirmed removal of the **HVL Phone Review 2026-12-09** profile/trust; host/account cleanup was independently rechecked. Bounded review and cleanup are complete, and the patch is ready for review. No task 7 publication authorized.

The user authorized task 7 and confirmed **iPhone/Safari**, a shared trusted private network, computer **10.0.0.176** and phone **10.0.0.100**. Task 6 was merged as user-accepted partial evidence, not a measured eight-hour PASS. Physical functional review is now complete with user confirmation and correlated cancellation evidence as above; desktop HTTPS/permission checks remain separately labeled. The preparation/procedure below is retained for review, not an instruction to reopen the closed session.

## Temporary session

The optional `config.phone_settings` module requires explicit `LAB_PHONE_REVIEW=1` plus RFC1918 host/client addresses. Normal localhost settings are unchanged. The [bounded review server](../scripts/phone_review_server.py) binds the exact computer address, accepts only that host, loopback and the specified phone before TLS handshaking, enforces TLS 1.2+, five-second socket timeouts and a maximum one-hour session. It uses the existing Django WSGI app; this is a short trusted-LAN review, not a production server or internet deployment.

HTTPS portal: **https://10.0.0.176:8443/login/**. An independent HTTP listener at **http://10.0.0.176:8081/review-ca.cer** serves only the public certificate, never the portal or private files. Other paths return 404. No credential should be entered at the HTTP certificate address. The temporary listener uses an existing Private-profile Python inbound rule; no firewall rule, Windows trust store, router, power setting or external account was changed. PostgreSQL remains **127.0.0.1:55449**. No agent/service management route is exposed through the phone gate.

Phone settings enforce exact Hosts/origins/port, Secure session/CSRF cookies, HttpOnly session cookie, SameSite Lax, a separate phone cookie namespace and thirty-minute sessions. Forwarded HTTPS/Host headers are not trusted. The phone middleware denies other sources, insecure requests and management/invitation/recovery/service routes even to a project administrator, while retaining Django session/project/object/CSRF checks on allowed UI/read-report routes. Native storage/network dispatch remain off. No arbitrary executable/path/remote target is accepted from the phone.

The public test CA is named **HVL Phone Review 2026-12-09**, valid 2026-12-09 17:55:31 PST through 2026-12-11 17:55:31 PST. Its signing key was deleted after issuing the IP-SAN server certificate. The private server key and role passwords remain in ignored `.local/m5-phone-20261209/`, whose inherited ACL permits this Windows user, SYSTEM and Administrators. These files are not web-served or committed.

Public CA SHA-256 fingerprint:

```text
48:2F:00:E0:C6:52:02:2F:1C:B6:D7:89:09:3E:6A:03:95:85:1D:13:96:7D:54:20:7C:DB:8A:C2:92:E2:AF:D7
```

## Manual iPhone step

1. In Safari, open **http://10.0.0.176:8081/review-ca.cer** and allow the certificate/profile download.
2. Open Settings → General → VPN & Device Management (or Profile Downloaded). Inspect the **HVL Phone Review 2026-12-09** certificate/profile and compare its SHA-256 fingerprint above before installing. If its identity differs or details cannot be verified, stop and report that rather than trusting a different profile. The certificate-only HTTP transfer needs this independent fingerprint check.
3. For this temporary test, explicitly enable SSL trust for that certificate in Settings → General → About → Certificate Trust Settings. A manually installed profile is not automatically trusted for SSL; [Apple's instructions](https://support.apple.com/en-us/102390) describe this separate step. Device passcodes stay on the phone.
4. Open **https://10.0.0.176:8443/login/**. Confirm Safari loads the login page without a certificate warning. Report that checkpoint before proceeding with the role checks. Do not bypass a TLS warning as a substitute for verified trust.

This changes trust on the phone only when the user explicitly installs/enables it. Nothing installs trust automatically. Remove the test profile/trust after the review. If the certificate session has expired, report that; do not silently broaden binds or firewall rules.

## Role and functional checks

Initial physical checkpoint, 2026-12-09: user confirmed installed trust and reachable HTTPS login; later functional results and cleanup are recorded above. Earlier desktop four-role proofs stay separately labeled. Final publication review fixed slashless GET/HEAD redirects for already allowlisted UI routes, with six PostgreSQL checks and separate desktop verified loopback TLS. Management/recovery and slashless POST remain denied. No physical-phone claim is added for this post-review redirect fix.

Four separate invited, non-platform review users have explicit audited device/version grants. Passwords are in private `accounts.txt` / `accounts.json`, not this runbook, Git or web responses. Existing user passwords/roles and historical evidence were not changed. Use one role at a time and log out between them; recording four roles in desktop tests is not four physical-phone sessions.

| Role | Physical Safari checks |
| --- | --- |
| Administrator | Overview, Users & Roles/Audit visibility; open retained genuine synthetic FAIL, read detail and download evidence; no agent-management access through phone gate |
| Engineer | Granted catalog/devices and own-run scope; no manager pages or another user's job/output |
| Operator | Granted selection/own work; cancel the staged **queued** operator-owned job and confirm Cancelled; no allocation or running-hardware cancellation is claimed |
| Viewer | Read-only permitted catalog/device view; queue/submit/cancel denied and another user's job/output hidden |

Exact project/job/output links are in private `links.json`. The FAIL is an existing actual synthetic comparator result, not newly fabricated for a screenshot. A new operator-owned synthetic job is queued with zero Attempts for the phone cancellation check; no scheduler or worker was started by the phone session. Keep the test labeled queued cancellation. Use a separate authorized run to measure in-flight phone cancellation if required later.

On the real phone check navigation, readable cards/tables, portrait layout without horizontal overflow, form labels/tap targets, error text, failure details, download behavior and cancellation status. Record actual phone/browser/OS and observed outcomes. The server's minimal request log contains source IP/method/status and iPhone/Safari user-agent flags, without paths/queries/bodies/credentials; these support observed traffic but do not replace manual UI review.

## Verified preparation and cleanup

Five PostgreSQL-backed tests passed for private-address validation, exact source/Host/TLS, spoofed forwarded-header rejection, secure session/CSRF cookies, four-role/foreign-project boundaries, Viewer denial and management-route blocking. Actual CA-verified HTTPS on loopback and then LAN passed all four distinct role logins, secure cookies, own/foreign job scope, management denial and a retained FAIL evidence download SHA-256. Untrusted CA validation fails. These are desktop HTTP checks, **not physical iPhone evidence**. `check --deploy` reports only HSTS warning W004; no sticky HSTS policy is installed for this temporary IP/certificate review. This is not a production deployment sign-off. [Django deployment controls](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/).

Session receipt `.local/m5-phone-20261209/session.json` records PID/deadline. Initial LAN session is bounded to about **2026-12-09 19:01 PST**. Close it after the review by creating `.local/m5-phone-20261209/STOP`, then verify ports 8443/8081 closed. Keep certificate/read-only proof/logs. Cancel any still-queued staged job through the normal audited cancellation API. Deactivate the four dedicated review accounts using the existing audited account workflow and invalidate sessions; preserve their audit attribution. Remove the CA profile/trust on iPhone. No host trust/firewall change needs reversal because none was made.

For a five-minute demo, inspect CA/leaf identity and secure login, perform one real iPhone role session, show retained FAIL/download or queued cancellation, and compare the observed phone checklist with desktop-only TLS proof. Three exercises: explain why installing a profile differs from trusting it for SSL; distinguish a source-IP restriction from authentication/CSRF/project scope; explain why desktop viewport, desktop HTTPS and queued cancellation do not prove physical-phone rendering or in-flight hardware stop.
