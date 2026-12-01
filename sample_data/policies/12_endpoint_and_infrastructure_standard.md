> FICTIONAL SAMPLE. Brightpath Cloud is a made-up company used to demonstrate this project.

# Endpoint and Infrastructure Security Standard

Document owner: IT and Security Engineering. Version 1.8.

## Endpoint security

Company laptops are centrally managed through mobile device management. Full disk encryption is
enforced, an endpoint detection and response (EDR) agent is installed on every laptop, screens lock
after 10 minutes of inactivity and operating system updates are enforced within 14 days.

## Network security

Production workloads run in private networks. Only load balancers are exposed to the internet,
protected by a web application firewall (WAF) and DDoS mitigation. Security groups deny all inbound
traffic by default and network segmentation separates production from corporate networks.

## Hosting and physical security

Brightpath does not operate its own data centers. The platform is hosted with a major public cloud
infrastructure provider whose data centers maintain SOC 2 and ISO 27001 attestations covering
physical security, including controlled entry, 24x7 security staff, video surveillance and
environmental protections. Brightpath reviews the provider's attestation reports annually.

## Asset inventory

Cloud resources are tracked through an automated asset inventory and tagged with an owner. Laptops
are tracked in the device management system.
