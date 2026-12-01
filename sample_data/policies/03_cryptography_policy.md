> FICTIONAL SAMPLE. Brightpath Cloud is a made-up company used to demonstrate this project.

# Cryptography and Key Management Policy

Document owner: Head of Security. Version 2.4.

## Encryption at rest

All customer data is encrypted at rest using AES-256. This includes production databases, object
storage, search indexes, backups and snapshots. Encryption at rest is enforced by infrastructure
policy and continuously checked by the cloud security posture management tool.

## Encryption in transit

Customer data is encrypted in transit over public networks using TLS 1.2 or TLS 1.3. TLS 1.0 and
TLS 1.1 are disabled on all public endpoints, HTTP Strict Transport Security (HSTS) is enabled and
internal service-to-service traffic uses mutual TLS.

## Key management

Encryption keys are generated and stored in the cloud provider's managed key management service
(KMS), backed by FIPS 140-2 validated hardware security modules. Keys are never stored in source
code. Data encryption keys are rotated automatically every 365 days, and keys are rotated
immediately if compromise is suspected. Access to key administration is restricted to the
security engineering team and every use of a key is logged.

## Prohibited algorithms

MD5, SHA-1, DES and RC4 must not be used for any security purpose.
