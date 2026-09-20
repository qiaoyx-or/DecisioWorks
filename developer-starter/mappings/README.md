# Map Business Data

[中文](README.zh-CN.md) | [Starter](../README.md)

Start with the schema and business relationships of the selected release's `DataSets/StampingWorkshop/data.db` or `DataSets/InjectionMoldingWorkshop/data.db`. Keep original sample databases unchanged. Build your own mapped database as a separate file using the standardized data-interface documentation supplied with the product.

## Choose by data properties

| Scenario | Required interpretation | First checks |
|---|---|---|
| Workshop planning | Demand by product and time; process output; available resource capacity; applicable material availability | Product/process references, delivery-time mapping, batch/productivity relationships, capacity and kitting |
| Circular-sequence scheduling | Tasks arranged in repeated capacity cycles and positions; configured properties explain sequence and circular changes | Eligible resource, positions/cycles, property mappings, upstream-confirmed material availability |

The starter runs the two established model paths. A different factory can use one when its data and constraints match that path. An arbitrary Jobshop dataset does not become circular-sequence input merely by changing `source`.

## Record the mapping before importing

| Record | Example | Check |
|---|---|---|
| Source object and key | ERP order line / order-line ID | Stable identifier and handling of duplicates |
| Target object/field | `order_item.product` | Refers to the correct product record |
| Time mapping | Due timestamp to `time_unit` | Time origin, interval, and out-of-horizon behavior |
| Quantity interpretation | Pieces, batches, or cycles | Consistent with process productivity and batch settings |
| Capacity occupation | `capacity.used = 0.25` | Proportion, not 25 or 120 minutes; avoid double deduction |
| Property mapping | `color -> property_1` | Same business meaning in the data and changeover configuration |
| Units | Processing/setup times and calendar scales | Consistent base time unit; the starter does not guess conversions |
| Ownership | Source system, data owner, revision | Trace changes and missing business assumptions |

For maintenance in a 480-minute capacity window, 120 minutes of occupation corresponds to a 0.25 proportion only when 480 minutes is the applicable base capacity for that resource/window. Account for shifts and existing occupation without counting the same loss twice.

## Read the validation report correctly

`data-report.json` counts complete source tables before demand filtering. The loaded business objects can have a different shape because of filtering and joins. Restored plan rows use another granularity again; compare them using business keys, not just record counts.

The starter checks SQLite integrity, selected required tables, the `capacity.used` range, and the existing data-acquisition `engine_ready` mode. That mode checks required business collections; it is not a complete semantic certification or feasibility proof. Check field relationships, model prerequisites, and results against the data-interface guide.

The `--validate-only` path needs the same runtime environment as data loading. To use Excel or CSV, first implement and verify a mapping into the supported standard input, or follow the appropriate data-layer adapter documentation. This starter does not silently guess headers or convert free-form spreadsheets.
