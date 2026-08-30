# Release Validation

This release has passed checks for directory structure, Python compilation, Web static assets and APIs, documentation links, dataset structure and engine readiness, release hygiene, and sensitive-information boundaries.

Real-solve evidence has two forms. First, the release provider runs representative scenarios in an isolated environment with a valid commercial license to verify authorization, modeling, solving, and result analysis. Second, all other included scenarios are checked through validation reports for data relationships, recipe binding, engine entry points, and delivery completeness. If no validation license is available for a build, sample execution status is explicitly marked `skipped` in the release manifest and is not represented as a completed solve.

At deployment, the customer must configure a valid license on the target machine, run the included samples, and complete a pre-production review with a limited scope of business data.
