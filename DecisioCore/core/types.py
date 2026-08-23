# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Standard action type enumeration for the DecisioCore orchestration chain."""

from enum import Enum


# ==============================================================================
# Standard Action Enumerations (Core Definition of the Action Layer)
# ==============================================================================
# Contractual interface bridging the Orchestration (Business) and Action layers,
# mapping directly to standardized execution units such as scheduling, reasoning,
# and dispatching.
#
# The Business Layer utilizes this enumeration to orchestrate execution flows;
# it serves as the formal semantic carrier for "WHAT" to execute.
# ==============================================================================
class StandardActionType(str, Enum):
    # Input Actions
    DATA_ACQUISITION = "data_acquisition"
    CONSTRAINT_PARSING = "constraint_parsing"

    # Objective Actions
    OBJECTIVE_CONSTRUCTION = "objective_construction"

    # Decision Actions
    SOLUTION_GENERATION = "solution_generation"
    SOLUTION_EVALUATION = "solution_evaluation"
    SOLUTION_SELECTION = "solution_selection"
    DECISION_EXPLANATION = "decision_explanation"
    EXECUTION_DISPATCH = "execution_dispatch"

    # Response Actions
    DISTURBANCE_DETECTION = "disturbance_detection"
    IMPACT_ANALYSIS = "impact_analysis"
    LOCAL_ADJUSTMENT = "local_adjustment"
    COLLABORATIVE_RECONSTRUCTION = "collaborative_reconstruction"
