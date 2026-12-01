> FICTIONAL SAMPLE. Brightpath Cloud is a made-up company used to demonstrate this project.

# Access Control Policy

Document owner: Head of Security. Version 3.1.

## Principles

Access is granted on the principle of least privilege and need to know. Role-based access control
(RBAC) groups are defined for each job function and access to production is limited to the
Site Reliability Engineering and on-call engineering roles.

## Authentication

Single sign-on through the corporate identity provider is required for all workforce applications.
Multi-factor authentication is enforced for all workforce access to corporate applications, the
cloud provider console and production systems. Phishing-resistant authenticators (FIDO2 security
keys) are required for administrators. Passwords must be at least 14 characters and are checked
against known breached password lists.

## Provisioning

Access requests are submitted through the ticketing system and approved by the requester's manager
and the system owner before provisioning.

## Access reviews

User access reviews for production systems and systems in scope for SOC 2 are performed quarterly
by system owners. Privileged access is reviewed monthly. Inappropriate access identified during a
review is removed within five business days.

## Deprovisioning

When an employee or contractor leaves, HR triggers an automated offboarding workflow. Access to the
identity provider, and therefore to all SSO-connected systems, is revoked within 24 hours of
termination, and immediately for involuntary terminations. Remaining non-SSO accounts are removed
within three business days.

## Privileged access

Production access is granted just in time through an access broker, is time bound to a maximum of
eight hours and every session is logged.
