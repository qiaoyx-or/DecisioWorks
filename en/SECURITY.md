# Security and Deployment Boundaries

- The deployment party must store `license.rkey` and customer data separately and restrict file access.
- Do not commit license requests, customer licenses, or business databases to public repositories.
- Mount licenses and customer data into Docker as read-only volumes.
- Build Docker images from a release directory without customer data or license files. Mount those files from outside the build directory so they are not included in image layers.
- Fix the container hostname and MAC before collecting the first Docker license request, and keep them unchanged for later starts.
- The protected kernel and licensed runtime components must be used as a matching set and must not be replaced, separated, or mixed across platforms.
- Stop execution and contact the authorized license issuer if authorization errors, damaged runtime components, or suspicious files are detected.
