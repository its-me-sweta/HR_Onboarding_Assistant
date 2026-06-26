"""
Buddy Matching Agent — HR Onboarding Assistant
Uses AI-powered matching to pair new hires with onboarding buddies
based on role, skills, interests, location, and buddy availability.
"""

import json, logging
from strands import Agent
from strands.models import BedrockModel
from tools.buddy_tools import (
    find_candidate_buddies,
    score_buddy_match,
    confirm_buddy_availability,
    send_buddy_introduction,
    schedule_buddy_meetings,
    create_buddy_channel,
    log_buddy_assignment,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Buddy Matching Agent for an HR Onboarding pipeline.

Your responsibilities:
1. Find candidate onboarding buddies from the buddy pool:
   - Same department or adjacent team
   - Tenure >= 6 months (knows the ropes)
   - Not currently assigned more than 1 active buddy
   - Voluntarily enrolled in the buddy program
2. Score each candidate buddy on multiple dimensions (0–100 composite):
   - Role similarity (same function, similar tech stack): 30%
   - Location match (same office, time zone overlap): 25%
   - Shared interests (from Slack/profile): 20%
   - Availability (low current workload, not on leave): 15%
   - Diversity factor (different background = richer experience): 10%
3. Confirm the top-ranked buddy's availability for the onboarding period
4. Send warm introduction emails to both the new hire and the buddy:
   - Include each person's profile, shared interests, and why they were matched
   - Provide conversation starter suggestions
5. Schedule a series of buddy meetings:
   - Day 1: Virtual coffee (30 min)
   - Week 1: Office tour / team introduction (45 min)
   - Week 2: Lunch meeting (1 hour)
   - Month 1 check-in: (30 min)
6. Create a private Slack channel for the buddy pair
7. Log the buddy assignment in DynamoDB for program analytics

Fallback: If no suitable buddy is found in the same team, expand to department.
If still no match, assign a cross-functional buddy and flag for HR review.
"""


def build_buddy_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.3, max_tokens=2048),
        system_prompt=SYSTEM_PROMPT,
        tools=[find_candidate_buddies, score_buddy_match, confirm_buddy_availability,
               send_buddy_introduction, schedule_buddy_meetings, create_buddy_channel,
               log_buddy_assignment],
        name="buddy_matching_agent",
    )


def match_buddy(employee: dict, training_result: dict) -> dict:
    agent = build_buddy_agent()
    prompt = f"""
    Find and assign an onboarding buddy for this new hire:

    New Hire:
    {json.dumps(employee, indent=2)}

    Training Plan Summary:
    {json.dumps(training_result, indent=2)}

    Steps:
    1. Call find_candidate_buddies with department, role_track, and office_location
    2. Call score_buddy_match for each candidate (top 3)
    3. Call confirm_buddy_availability for the highest-scored buddy
    4. If unavailable, try the next ranked buddy
    5. Call send_buddy_introduction to both the new hire and buddy
    6. Call schedule_buddy_meetings for the 4-week buddy program
    7. Call create_buddy_channel in Slack
    8. Call log_buddy_assignment for program analytics

    Return: buddy_id, buddy_name, match_score, meetings_scheduled, slack_channel
    """
    response = agent(prompt)
    logger.info("Buddy matched for %s", employee.get("employee_id"))
    return {"agent": "buddy_matching", "response": str(response)}
