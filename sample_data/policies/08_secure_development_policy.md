> FICTIONAL SAMPLE. Brightpath Cloud is a made-up company used to demonstrate this project.

# Secure Development and Change Management Policy

Document owner: VP Engineering. Version 3.4.

## Secure software development lifecycle

Security is part of every phase of the software development lifecycle. Features that touch
authentication, authorization or customer data require a threat model reviewed by security
engineering. Engineers complete secure coding training aligned with the OWASP Top 10 annually.

## Code review and security testing

All code changes require peer review and approval by at least one engineer other than the author
before merge. The CI pipeline runs unit tests, static application security testing (SAST),
dependency scanning and secret scanning on every pull request, and builds fail on critical
findings.

## Change management

Changes to production are deployed only through the automated CI/CD pipeline from the protected main
branch. Branch protection enforces approved code review and passing checks. Emergency changes
require approval from the on-call engineering manager and a retrospective review within two
business days. Direct changes to production infrastructure are prohibited; infrastructure is
managed as code and goes through the same review process.

## Environment separation

Development, staging and production environments are logically separated, and production customer
data is never used in non-production environments.
