# Runtime Environment and Example Results

[中文](compatibility.zh-CN.md) | [Starter](../README.md)

Starter configuration version: **1**. Application output schema: **DecisioWorks.starter.v1**. Integration target: **DecisioWorks / DecisioCore 1.4.0**.

## Prepare the runtime environment

| Component | Setup requirement |
|---|---|
| Product release | Use a complete DecisioWorks release and select its root with `--product-root` |
| Runtime components | Match the operating system, processor architecture and Python version |
| Python dependencies | Install the selected release's `requirements.txt` in the environment used to launch the starter |
| Runtime authorization | Place your issued `license.rkey` in the product root and use solver settings within its limits |

Start with the `check` command in the [quick start](../README.md), then validate your input and run a supplied scenario. Environment details are recorded in `environment.json`; outputs and configuration are saved separately for each run.

## Read observed results

The supplied [observed result excerpt](../examples/observed-results.json) comes from actual runs on 2026-09-20. It contains selected metrics and statuses, not customer data or a complete runtime log. Input database hashes were unchanged across runs.

| Result | Baseline | Adjusted |
|---|---:|---:|
| Planning restored rows | 66 | 66 |
| Planning final fulfilment ratio | 1.0 | 1.0 |
| Planning cross-period shortage indicator | 2104 | 2104 |
| Scheduling restored grid rows | 120 | 120 |
| Sequence-direction changes, including empty transitions | 43 | 38 |
| Circular-direction changes, including empty transitions | 8 | 35 |

The two planning runs demonstrate that a changed weight can leave business results unchanged. The scheduling runs illustrate a trade-off between changeover directions. Restored scheduling rows include positions that may be empty. These values describe particular runs; bounded parallel solving can return different feasible results on repetition.

Use the examples to compare input data, configuration and business results. For your own scenario, define acceptance criteria such as due-date fulfilment, resource load and acceptable changeovers, then review the corresponding result fields.
