> FICTIONAL SAMPLE. Brightpath Cloud is a made-up company used to demonstrate this project.

# Logging and Monitoring Standard

Document owner: Security Operations. Version 2.0.

## Log collection

Security relevant logs, including identity provider sign-ins, cloud provider audit logs, production
access sessions, application audit logs and network flow logs, are centrally collected in the
security information and event management (SIEM) platform.

## Monitoring and alerting

Detection rules in the SIEM generate alerts for suspicious activity such as impossible travel,
privilege escalation and disabled logging. Alerts are triaged by the on-call security engineer
24x7, with high severity alerts acknowledged within 15 minutes.

## Log retention and protection

Security logs are retained for at least 12 months, with the most recent 90 days immediately
searchable. Logs are stored in write-once storage, and access to logs is restricted to the security
team.

## Clock synchronization

All systems synchronise time with a trusted NTP source so events can be correlated.
