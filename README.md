# DecisioWorks Commercial Edition v1.4.0

[English](README.md) | [简体中文](README.zh-CN.md)

DecisioWorks is a runnable toolkit for manufacturing production decisions. It covers standardized data integration, business modeling, capability orchestration, objective governance, controlled solving, result analysis, and planning linkage. The commercial edition is delivered as a directory package. DecisioCore and the Web Cockpit are provided as source code, while the protected computational kernel is supplied as an independent runtime component.

Product homepage: [https://qiaoyx-or.github.io/production-decision-sandbox/](https://qiaoyx-or.github.io/production-decision-sandbox/)

## Quick Start

1. Prepare a Linux x86_64 environment with Python 3.11 or 3.12, then install `requirements.txt`.
2. Place a valid `license.rkey` in the release root, or mount it there as described in the deployment guide.
3. Run `python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765`.
4. Open `http://127.0.0.1:8765/` in a browser.

## Release Contents

- DecisioCore source code for data integration, orchestration, objectives, analysis, and planning linkage.
- `web_cockpit` for capability presentation and local execution.
- The protected computational kernel and its licensed runtime components.
- Data policy: `solver_ready`; the package contains 147 complete SolverReady datasets. See the Web scenario catalog and release manifest for details.

See [Quick Start](en/QUICK_START.md) for setup, [Commercial License](en/COMMERCIAL-LICENSE.md) for licensing terms, and [Development Documentation](en/docs/README.md) for extension guidance. The complete English documentation set is available under [`en/`](en/README.md).
