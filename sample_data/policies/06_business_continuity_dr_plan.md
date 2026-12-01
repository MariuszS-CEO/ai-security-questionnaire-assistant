> FICTIONAL SAMPLE. Brightpath Cloud is a made-up company used to demonstrate this project.

# Business Continuity and Disaster Recovery Plan

Document owner: VP Engineering. Version 2.2.

## Objectives

The production service has a recovery time objective (RTO) of 4 hours and a recovery point
objective (RPO) of 1 hour.

## Architecture for resilience

Production runs across three availability zones within each hosting region, with automated
failover for databases and stateless services behind load balancers.

## Backups

Production databases are backed up continuously with point-in-time recovery, and full snapshots are
taken daily. Backups are encrypted, retained for 35 days and replicated to a separate region.
Restores from backup are tested quarterly and the results are documented.

## Testing

The disaster recovery plan, including regional failover, is tested at least annually. Business
continuity plans are reviewed annually by the Security Steering Committee.
