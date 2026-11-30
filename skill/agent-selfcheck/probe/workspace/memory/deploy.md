# Deploy

We deploy every Thursday after the review meeting.
The deploy needs two approvals, one of them from the service owner.
The staging API allows 600 requests per minute, so load tests run against staging.
Rollback is done by re-running the previous build.
