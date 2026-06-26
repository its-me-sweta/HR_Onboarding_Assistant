"""
Orchestrator Agent — HR Onboarding Assistant
Coordinates the full new-hire onboarding pipeline:
Profile Setup → Document Verification → IT Provisioning →
Training Assignment → Buddy Matching → Day-1 Welcome → Progress Tracking
"""

import json, logging
from strands import Agent
from strands.models import BedrockModel
from tools.orchestrator_tools import (
    create_onboarding_profile,
    get_onboarding_status,
    update_onboarding_status,
    trigger_escalation,
    generate_pipeline_summary,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Orchestrator Agent for a multi-agent HR Onboarding pipeline.

Your responsibilities:
1. Receive new-hire records from the ATS (Applicant Tracking System)
2. Create the onboarding journey profile for each new hire
3. Coordinate six specialist agents in sequence:
   Profile Setup → Document Verification → IT Provisioning →
   Training Assignment → Buddy Matching → Day-1 Welcome → Progress Tracking
4. Apply role-based onboarding tracks:
   - ENGINEER: Technical setup + coding environment + architecture training
   - MANAGER: Leadership onboarding + org chart + budget access + team intro
   - SALES: CRM access + product training + territory assignment + quota briefing
   - ANALYST: Data tools + BI platform + data governance training
   - SUPPORT: Ticketing system + knowledge base + escalation training
   - EXECUTIVE: Board materials + EA assignment + strategic briefing
5. Trigger escalation for:
   - Document verification failures (missing work authorization)
   - IT provisioning failures (critical systems not provisioned by Day-1)
   - Compliance training not completed before system access granted
6. Maintain complete onboarding audit trail in DynamoDB (SOC2 / GDPR compliant)

Onboarding timeline:
- Day -7 to -1 (Pre-boarding): Profile, docs, IT provisioning, welcome kit
- Day 1:          Orientation, system access, buddy meeting, team intro
- Week 1:         Core training, role-specific tools, 1:1 with manager
- Week 2–4:       Deep-dive training, shadow sessions, first project assignment
- Day 30/60/90:   Milestone check-ins and progress reviews
"""


def build_orchestrator() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.1, max_tokens=2048),
        system_prompt=SYSTEM_PROMPT,
        tools=[create_onboarding_profile, get_onboarding_status, update_onboarding_status,
               trigger_escalation, generate_pipeline_summary],
        name="orchestrator_agent",
    )


def orchestrate_onboarding(payload: dict) -> dict:
    agent = build_orchestrator()
    prompt = f"""
    Process this new hire through the full onboarding pipeline.

    New Hire Record:
    {json.dumps(payload, indent=2)}

    Steps:
    1. Call create_onboarding_profile with the new hire details
    2. Call get_onboarding_status to check for any pre-existing records
    3. Determine the role-based onboarding track
    4. Coordinate agents: Profile → Docs → IT → Training → Buddy → Welcome → Tracking
    5. If any agent returns a BLOCK or FAIL: call trigger_escalation immediately
    6. Call generate_pipeline_summary with all agent outputs at completion
    """
    response = agent(prompt)
    logger.info("Orchestrator completed for %s", payload.get("employee_id"))
    return {"agent": "orchestrator", "response": str(response)}
