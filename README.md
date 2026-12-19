# DecisioWorks Commercial Edition v1.4.0

[English](README.md) | [简体中文](README.zh-CN.md)

**DecisioWorks is not an APS project; it is a production-decision capability toolkit for manufacturing.** It provides existing capabilities for production planning, operation scheduling, material kitting, and multi-objective optimization. It brings standardized production data, business modeling, objective and rule governance, capability orchestration, controlled solving, result analysis, and planning feedback together in a runnable, reusable, and integrable toolkit.

DecisioWorks delivers **existing production-decision capabilities with a defined scope, together with the tools to run them**. It is not a software project that must first go through requirements discovery, custom development, and implementation before the promised capabilities exist. The toolkit can run independently or be embedded into existing business systems through standardized data interfaces and independent runtime components. The supported scope is defined by the current release package, scenario catalog, standardized data interface, and license. It is neither an ERP/MES replacement nor a custom-development service priced around engineering hours, on-site staffing, or project construction.

### Core production-decision capabilities

- **Production planning:** Generate and analyze production plans against order demand, delivery requirements, production resources, capacity, and material conditions.
- **Operation scheduling:** Schedule operations and allocate resources across multiple operations, work centers, and resource constraints.
- **Material kitting:** Assess material availability and kitting readiness for production tasks using multi-level BOMs, inventory, and material-supply relationships.
- **Multi-objective optimization:** Configure and balance objectives such as delivery, resource load, inventory, waiting, changeovers, plan stability, and risk according to the scenario.

These capabilities are provided within the current release package, runnable scenarios, standardized data interface, and license scope. Scenario-specific inputs, constraints, and outputs are defined in the scenario catalog and release materials.

Product homepage: [DecisioWorks Production Decision Sandbox](https://qiaoyx-or.github.io/production-decision-sandbox/)

> **Product nature:** DecisioWorks is not an AI-agent product. Its core decision mechanism is based on mathematical modeling, explicit business-constraint representation, and constraint solving / mathematical optimization. Production decisions are computed from structured business data, constraints, rules, and objectives. AI or Agents may optionally support interaction, orchestration, or result explanation, but they do not replace the mathematical models and solver-based computation at the core of DecisioWorks.

**Immediate delivery. Out-of-the-box use. Minimize project duration and cost.**

## Functions

### 1. Standardized production data interface

Organizes orders, products, materials, BOMs, routings, operations, work centers, resource calendars, capacity, inventory, and kitting relationships as computable business data. Standard structures and relationship validation reduce semantic differences across ERP, MES, and other business systems.

### 2. Production-decision scenarios and datasets

Provides reusable production-decision scenarios, datasets, and run configurations for production planning, operation scheduling, material readiness, resource allocation, plan linkage, and disturbance response. The current commercial release package contains **147 complete SolverReady datasets**. Refer to the release package, Web scenario catalog, and release manifest for the exact contents.

### 3. Objective and business-rule governance

Separates management objectives, structural constraints, and shop-floor rules. Objective direction, weights, scope, and rule parameters can be configured and audited. Delivery, resource load, inventory, waiting, changeovers, plan stability, and risk can be considered according to the scenario.

### 4. Standard actions and capability orchestration

Composes data acquisition, validation, constraint parsing, objective construction, model generation, solving, solution selection, result evaluation, and output into reusable standard actions. Scenario recipes and execution flows reuse existing capabilities instead of rewriting invocation logic for every scenario.

### 5. Controlled modeling and optimization

Builds production-decision models from business data, constraints, objectives, and rules, then invokes computational capabilities within the licensed scope to generate plans or decision results. The computational kernel runs independently and connects to upper-level business logic through adapters.

### 6. Result analysis and planning feedback

Provides more than a plan output: aggregate metrics, object-level details, constraint and objective checks, scenario comparisons, and deviation signals support human review, plan release, and the next rolling decision cycle.

### 7. Web Cockpit and local execution

The Web Cockpit lets users inspect data, configuration, run status, results, and analysis evidence. It provides a local entry point for running included scenarios. Available operations depend on the release and license level.

## Product characteristics

- **Existing capabilities with a defined scope:** The release delivers capabilities that already exist and are described in the release materials. Undeveloped functions are not presented as ready-to-use deliverables.
- **Immediate delivery:** The Commercial Edition is delivered as a prepared directory package. Once licensing and runtime prerequisites are in place, users can start the toolkit and run included SolverReady scenarios without waiting for a custom software project to be developed.
- **Out-of-the-box use:** The package includes runnable scenarios, SolverReady datasets, run configurations, the Web Cockpit, and usage documentation. After license and runtime prerequisites are met, users can run included scenarios and inspect their inputs, execution, and results. Customer business data still requires the necessary mapping and validation through the standard interface.
- **Composable embedding:** The toolkit can run independently or be embedded into ERP, MES, APS, industrial internet platforms, and other business applications through standardized data interfaces, adapters, and independent runtime components, adding production-decision capabilities to existing systems.
- **Runnable and inspectable:** Users can examine input data, business relationships, objective and rule configuration, run status, and outputs—not just algorithm descriptions or static proposal documents.
- **Reusable and composable:** Standard data interfaces, standard actions, scenario configurations, and computational capabilities can be reused across production-decision scenarios.
- **Separation of core and surrounding components:** Data interfaces, business rules, orchestration, model adapters, the computational kernel, and presentation entry points have separate responsibilities, supporting integration and extension.
- **Independent deployment and integration:** The toolkit can run in a supported local environment and can integrate with ERP, MES, industrial software platforms, and other business applications through standard interfaces.
- **Traceable execution:** Data, configuration, run status, results, and analysis information can be retained for inspection and review.

## Who should use DecisioWorks

### Manufacturers and production-operations teams

For manufacturers with production data who need stronger production planning, operation scheduling, material readiness, resource allocation, or dynamic replanning. Typical users include production planning, operations management, industrial engineering, supply-chain, and digitalization teams.

### Manufacturing diagnostics, consulting, and specialist service providers

For diagnostic organizations, industrial-engineering service providers, operations-research teams, and manufacturing consultants that need to reuse production-decision tools across multiple manufacturers or scenarios. The toolkit is an existing technical instrument for their professional work; it does not require turning each capability need into a new software development project.

### ERP, MES, APS, and industrial software vendors

For software vendors, system integrators, and industry solution providers that want to add production-decision capabilities to existing products. DecisioWorks can be embedded through standardized data interfaces, an independent runtime component, or an agreed invocation method.

### Industrial internet platforms and application ecosystems

For platform operators, industrial application marketplaces, and developer ecosystems that need independently runnable, callable, and composable industrial capabilities. DecisioWorks can serve as a deterministic production-decision tool invoked by platform applications, business workflows, or authorized Agents.

### Universities, research institutes, and training teams

For teaching, research, and scenario validation in production planning, operations research, manufacturing systems, and production decisions. Select the Research Edition or Commercial Edition according to the intended use and applicable license.

## Seeking cooperation

DecisioWorks is available for product adoption and ecosystem cooperation. We are interested in working with manufacturers, group digital-technology subsidiaries, manufacturing diagnostics and consulting organizations, ERP/MES/APS vendors, industrial software developers, system integrators, and industrial internet platform operators.

### Why cooperate

- **Obtain existing capabilities instead of rebuilding them:** Production planning, operation scheduling, material readiness, and optimization capabilities are already packaged within the documented release scope.
- **Reduce project duration and cost to the minimum necessary level:** Start from an existing toolkit rather than initiating a new core software development project. This can reduce requirements-analysis, development, and implementation work. Customer data mapping, data-quality checks, permissions, and interface connection may still be required.
- **Preserve existing systems:** DecisioWorks can run independently or be embedded into existing ERP, MES, APS, and industrial software environments.
- **Reuse across scenarios and customers:** Standardized data interfaces, reusable scenarios, and composable capabilities support repeated use instead of rebuilding similar functions for every engagement.

### Cooperation models

1. **Toolkit adoption and licensing:** Manufacturers or group technology organizations acquire the existing toolkit for independent use within the agreed license scope.
2. **Embedded capability cooperation:** ERP, MES, APS, industrial software vendors, and platform operators integrate DecisioWorks capabilities into existing products or workflows through agreed interfaces and runtime arrangements.
3. **Diagnostics and consulting partnerships:** Manufacturing diagnostics, industrial engineering, and consulting providers use DecisioWorks as a ready-made technical tool for follow-up improvement work across multiple manufacturers.
4. **Joint solution packaging:** Service providers and software partners combine DecisioWorks with complementary data, integration, deployment, or industry applications to offer a standardized, reusable service package.
5. **Scenario and ecosystem cooperation:** Partners collaborate on scenario validation, industry application demonstrations, and reusable integration patterns within clearly agreed responsibilities and IP boundaries.

### Cooperation scope and delivery boundaries

The base toolkit includes only the capabilities, scenarios, interfaces, runtime components, and license scope documented in the applicable release. Customer-specific functions, new business models, dedicated connectors, system modifications, and on-site implementation are separate optional services and must be agreed independently. Immediate delivery does not mean that customer data requires no preparation; it means that the existing DecisioWorks core capabilities do not need to be redeveloped as a prerequisite.

### Start a conversation

To discuss toolkit adoption, embedded integration, diagnostic-service cooperation, or joint solution packaging, visit the [DecisioWorks Product Homepage](https://qiaoyx-or.github.io/production-decision-sandbox/) and use the contact route published there. Please include your organization type, the production-decision scenario of interest, and the cooperation model you would like to explore.

## Immediate delivery model

DecisioWorks uses **delivery of an existing capability toolkit under license**, rather than traditional software-project delivery that depends on custom development and implementation work.

### What is delivered

The current Commercial Edition is delivered as a directory package containing:

- `DecisioCore` source code for data integration, capability orchestration, objective and rule governance, result analysis, and planning linkage.
- `Web Cockpit` for capability presentation, scenario operation, and local execution.
- The protected computational kernel and its independent runtime components, supplied within the commercial license scope.
- Included datasets, scenario configurations, dependency files, and release documentation.

The exact files, capability scope, license level, and runtime resource limits are defined by the applicable release package, manifest, and commercial license.

### Delivery and activation

1. **Confirm the toolkit and license scope:** Select the version and usage mode based on the existing capability catalog, scenarios, and license scope.
2. **Provide the release package and license:** Supply the commercial directory package and the applicable license file or license-request procedure.
3. **Prepare the runtime environment:** Follow the release instructions for the supported operating system, Python version, and dependencies; use Docker where supported by the release instructions.
4. **Start and inspect:** Start the Web Cockpit and check license status, runtime environment, and available resources.
5. **Run included scenarios:** Use the complete SolverReady datasets to run existing scenarios and inspect inputs, execution, outputs, and analysis.
6. **Connect business data when needed:** Map fields, validate data relationships, and check readiness through the standardized data interface before running scenarios against customer ERP, MES, or other data sources.

### What immediate delivery means—and its boundaries

- **Immediate delivery means that the existing toolkit and its available capabilities can be supplied under the applicable license without first completing requirements discovery, custom development, or a software implementation project.**
- Included SolverReady datasets and scenarios can be run for validation once environment and license prerequisites are met.
- Customer-owned ERP, MES, or other source data may still require field mapping, data cleaning, relationship validation, permission setup, and interface connection. This is preparation for customer data usage, not redevelopment of the DecisioWorks core capabilities.
- The toolkit provides the capabilities documented in the release and license scope. It does not imply that arbitrary undefined business problems, data formats, or constraints can be solved without preparation.
- Customer-specific new functions, business models not included in the release, dedicated connectors, system modifications, or on-site implementation are not part of the base immediate-delivery package. When needed, they should be agreed as separate optional services.
- Toolkit delivery does not depend on completion of project construction, project acceptance, or an on-site implementation team. Product delivery boundaries are defined by supplied functions, license scope, runtime environment, and data-interface conditions—not by project-construction qualifications, on-site headcount, or implementation duration. Any procurement-compliance requirements applicable to the buyer remain separate. Delivery checks focus on package integrity, license status, environment startup, and execution of included scenarios.

## Quick start

1. Prepare a Linux x86_64 environment with Python 3.11 or 3.12, then install `requirements.txt`.
2. From the release root, run:

   ```bash
   python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
   ```

3. Open `http://127.0.0.1:8765/` in a browser.
4. Follow the Quick Start guide to request and configure `license.rkey`. Restart the service, check license status, and run an included scenario. See the guide for Docker deployment and license mounting.

## Documentation and release materials

- [DecisioWorks Wiki](https://github.com/qiaoyx-or/DecisioWorks/wiki): product positioning, production-decision scenarios, standardized data interface, capability orchestration, integration guidance, and learning materials.
- [Quick Start](QUICK_START.md): installation, license request, startup, and first run.
- [Commercial License](COMMERCIAL-LICENSE.md): commercial license scope and conditions.
- [Development Documentation](docs/README.md): extension and interface guidance.
- [Release Notes](COMMERCIAL_RELEASE.md): current commercial release contents and version information.
- [Product Homepage](https://qiaoyx-or.github.io/production-decision-sandbox/): product introduction and demonstration entry point.

## Release contents at a glance

- `DecisioCore`: source code for data integration, orchestration, objectives, analysis, and planning linkage.
- `web_cockpit`: capability presentation and local execution entry point.
- Protected computational kernel and licensed runtime components.
- Data policy: `solver_ready`; the current release package contains 147 complete SolverReady datasets. Refer to the Web scenario catalog and release manifest for exact contents.
