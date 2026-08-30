# Capability Chain and Standard Actions

## Standard Actions

A typical production-decision chain performs data acquisition, rule parsing, objective construction, candidate generation, candidate selection, result evaluation, and execution output. Each action has defined inputs, outputs, states, and error information, allowing pages, scripts, and AI Agents to reuse the same capabilities.

## Capability-Orchestration Recipes

A capability-orchestration recipe describes which actions a scenario invokes, which dataset it binds, which model capabilities it enables, and which controlled parameters it uses. Process changes should first be implemented by adjusting recipes and capability combinations, reducing direct changes to the underlying kernel.

## Extension Principles

Register stable business semantics before adding a capability to an action chain. A new process must define dependencies, state transitions, and failure handling. Customer-specific rules should use public extension points and retain audit information. See the developer guides for interfaces.
