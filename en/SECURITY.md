# Security and Deployment Boundaries

- The deployment party must store `license.rkey` and customer data separately and restrict file access.
- License-signing private keys and issuer-side signing materials are not part of the commercial package and must never enter customer deployment directories, container images, or delivery media.
- Do not commit license requests, customer licenses, or business databases to public repositories.
- Mount licenses and customer data into Docker as read-only volumes.
- Fix the container hostname and MAC before collecting the first Docker license request, and keep them unchanged for later starts.
- The protected kernel and licensed runtime components must be used as a matching set and must not be replaced, separated, or mixed across platforms.
- Stop execution and contact the authorized license issuer if authorization errors, damaged runtime components, or suspicious files are detected.
