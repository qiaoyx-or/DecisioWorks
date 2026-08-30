# Data Interface and Integration

## Integration Goal

The standardized data interface organizes orders, products, processes, work centers, capacities, materials, inventory, kitting, calendars, and shifts into computable structures. Integration is not complete merely because fields exist: time, product, process-capacity, and material-kitting relationships must also be closed and consistent.

## Staged Readiness

- MappingReady: source fields are mapped, but business meaning and relationships still require review.
- ContractReady: standardized interface structure, types, and basic relationships meet integration requirements.
- SolverReady: data relationships, recipe binding, and engine entry points are complete and can enter the modeling and solving chain.

## Customer Data

Store customer data separately and do not overwrite included scenarios. Start with a limited dataset to validate field meaning, units, relationships, and results, then expand the scope. A readiness status confirms only that its corresponding threshold has been met; it does not replace pre-production business approval.
