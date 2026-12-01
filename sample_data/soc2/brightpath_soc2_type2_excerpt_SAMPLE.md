> FICTIONAL SAMPLE - NOT A REAL SOC 2 REPORT. This excerpt was written to demonstrate the AI Security
> Questionnaire Assistant. It was not issued by any CPA firm or auditor, and Brightpath Cloud is a
> made-up company. Do not rely on it for any purpose.

# SOC 2 Type II Report Excerpt - Brightpath Cloud (Sample)

## Section 1 - Report overview

Report type: SOC 2 Type II covering the Security, Availability and Confidentiality Trust Services
Criteria. Review period: October 1, 2025 to September 30, 2026. Service auditor: Example Assurance
LLP (fictional). The sample opinion states that controls were suitably designed and operated
effectively throughout the review period, with no exceptions noted for the controls excerpted
below.

## Section 3 - System description

The Brightpath analytics platform is a multi-tenant SaaS application hosted with a public cloud
infrastructure provider in the United States and European Union regions. The cloud provider is a
carved-out subservice organization responsible for physical security of the data centers.

## Section 4 - Selected controls and tests of operating effectiveness

### CC6.1 Logical access

Control: Multi-factor authentication is enforced for all workforce access to production systems via
the corporate identity provider. Test performed: Inspected identity provider configuration and a
sample of production access events. No exceptions noted.

Control: Customer data is encrypted at rest using AES-256 and keys are managed in a cloud key
management service. Test performed: Inspected storage and database encryption configuration. No
exceptions noted.

### CC6.2 and CC6.3 User provisioning, access reviews and removal

Control: Quarterly user access reviews are performed for in-scope production systems. Test
performed: Inspected evidence of the four quarterly reviews during the period. No exceptions noted.

Control: Access for terminated users is revoked within 24 hours. Test performed: Inspected a sample
of 25 terminations. No exceptions noted.

### CC6.7 Data transmission

Control: Data transmitted over public networks is encrypted with TLS 1.2 or higher. Test performed:
Inspected load balancer TLS policies. No exceptions noted.

### CC7.2 and CC7.3 Monitoring and incident response

Control: Security events are logged to a centralized SIEM and alerts are triaged by the security
team. Control: A documented incident response plan is maintained and tested annually. No exceptions
noted.

### CC8.1 Change management

Control: Production changes require peer review and passing automated tests before deployment
through the CI/CD pipeline. Test performed: Inspected a sample of 40 production changes. No
exceptions noted.

### CC9.2 Vendor management

Control: Vendors that process customer data are assessed before onboarding and reassessed annually
based on risk tier. No exceptions noted.

### A1.2 Backups and recovery

Control: Production databases are backed up daily and restore tests are performed quarterly. No
exceptions noted.
