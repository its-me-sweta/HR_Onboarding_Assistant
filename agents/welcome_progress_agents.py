"""
Welcome Agent — HR Onboarding Assistant
Orchestrates the Day-1 experience: welcome kit, personalised welcome message,
team announcements, manager briefing, and first-day schedule.
"""

import json, logging
from strands import Agent
from strands.models import BedrockModel
from tools.welcome_tools import (
    send_welcome_email,
    post_team_announcement,
    brief_manager,
    create_day1_schedule,
    send_welcome_kit,
    generate_personalised_welcome,
    add_to_org_chart,
)

logger = logging.getLogger(__name__)

WELCOME_SYSTEM_PROMPT = """You are the Welcome Agent for an HR Onboarding pipeline.

Your responsibilities:
1. Send a personalised welcome email to the new hire (Day -1):
   - Welcome message from the CEO/department head
   - First-day schedule and instructions (where to go, who to ask for)
   - IT credentials summary (from IT Provisioning Agent)
   - Buddy introduction (from Buddy Matching Agent)
   - Training plan overview
   - Links to key resources (handbook, org chart, Slack guide)
   - Emergency contacts and HR support details

2. Post a warm team announcement in the department's Slack channel:
   - New hire's name, role, start date
   - Fun fact about the new hire (from their profile)
   - Invite team members to say hello

3. Brief the manager with a Day-1 readiness report:
   - Checklist: docs verified, IT ready, training assigned, buddy confirmed
   - Suggested talking points for the first 1:1
   - 30-60-90 day goal framework to discuss
   - Any pending items or flags from the pipeline

4. Create and share the Day-1 schedule:
   - 09:00: Manager 1:1 welcome meeting
   - 10:00: IT setup and credentials walkthrough (buddy)
   - 11:00: Team standup (shadow)
   - 12:00: Lunch with buddy
   - 13:30: HR orientation session
   - 14:30: Compliance training (mandatory)
   - 16:00: Set up workspace / explore tools
   - 16:30: End-of-day check-in with manager

5. Send welcome kit (physical or digital) including:
   - Company swag (mug, notebook, stickers)
   - Digital: Welcome booklet PDF, culture deck, values poster
   - Remote: Shipped to home address

6. Add the new hire to the org chart in Workday / BambooHR
"""


def build_welcome_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.4, max_tokens=3072),
        system_prompt=WELCOME_SYSTEM_PROMPT,
        tools=[send_welcome_email, post_team_announcement, brief_manager,
               create_day1_schedule, send_welcome_kit, generate_personalised_welcome,
               add_to_org_chart],
        name="welcome_agent",
    )


def send_welcome(employee: dict, pipeline_context: dict) -> dict:
    agent = build_welcome_agent()
    prompt = f"""
    Orchestrate the complete Day-1 welcome experience for this new hire:

    New Hire:
    {json.dumps(employee, indent=2)}

    Pipeline Context (IT, Training, Buddy):
    {json.dumps(pipeline_context, indent=2)}

    Steps:
    1. Call generate_personalised_welcome with employee profile and fun facts
    2. Call send_welcome_email with the full welcome package
    3. Call post_team_announcement in the department Slack channel
    4. Call brief_manager with the Day-1 readiness report and checklist
    5. Call create_day1_schedule and share with new hire and manager
    6. Call send_welcome_kit to home address (if remote) or office desk
    7. Call add_to_org_chart in Workday

    Return: welcome_email_sent, announcement_posted, manager_briefed, day1_schedule_url
    """
    response = agent(prompt)
    logger.info("Welcome sent for %s", employee.get("employee_id"))
    return {"agent": "welcome", "response": str(response)}


# ─────────────────────────────────────────────────────────────────────────────
# Progress Tracking Agent
# ─────────────────────────────────────────────────────────────────────────────

from tools.progress_tools import (
    track_training_completion,
    run_milestone_checkin,
    collect_new_hire_feedback,
    generate_progress_report,
    alert_manager_blockers,
    update_onboarding_score,
    schedule_next_milestone,
)

PROGRESS_SYSTEM_PROMPT = """You are the Progress Tracking Agent for an HR Onboarding pipeline.

Your responsibilities:
1. Track training completion rates from the LMS:
   - Query Workday Learning / Cornerstone for completion status
   - Flag overdue mandatory compliance training
   - Report role training progress percentages
2. Run automated milestone check-ins at Day 7, 14, 30, 60, 90:
   - Send a brief pulse survey to the new hire (5 questions, 2 min)
   - Score responses and identify engagement risks
   - Escalate to HR if sentiment score < 3/5 on two consecutive check-ins
3. Collect structured new-hire feedback:
   - Onboarding experience rating (1–5)
   - Buddy program satisfaction
   - IT setup experience
   - Training relevance rating
   - What could be improved (open text, analyzed with Nova Pro)
4. Generate a progress report for HR and the manager:
   - Compliance training status (% complete)
   - Role training progress
   - System access confirmed
   - Buddy engagement level
   - Milestone survey scores
   - Overall onboarding health score (0–100)
5. Alert the manager if the new hire is at risk:
   - Training completion < 50% by end of Week 2
   - No buddy meeting in first 5 days
   - Sentiment score < 3/5 on Day-7 check-in
   - System access issues unresolved after 48h
6. Schedule the next milestone check-in automatically

Onboarding health score:
- 80–100: THRIVING
- 60–79:  ON_TRACK
- 40–59:  AT_RISK (trigger manager alert)
- 0–39:   CRITICAL (trigger HR escalation)
"""


def build_progress_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.2, max_tokens=2048),
        system_prompt=PROGRESS_SYSTEM_PROMPT,
        tools=[track_training_completion, run_milestone_checkin, collect_new_hire_feedback,
               generate_progress_report, alert_manager_blockers, update_onboarding_score,
               schedule_next_milestone],
        name="progress_tracking_agent",
    )


def track_progress(employee: dict, milestone: str, pipeline_summary: dict) -> dict:
    agent = build_progress_agent()
    prompt = f"""
    Run the progress tracking cycle for this new hire at milestone: {milestone}

    Employee:
    {json.dumps(employee, indent=2)}

    Onboarding Summary:
    {json.dumps(pipeline_summary, indent=2)}

    Steps:
    1. Call track_training_completion from the LMS API
    2. Call run_milestone_checkin to send the pulse survey for {milestone}
    3. Call collect_new_hire_feedback and analyze responses with AI
    4. Call update_onboarding_score with all progress signals
    5. Call generate_progress_report for HR and manager
    6. If health_score < 60: call alert_manager_blockers
    7. Call schedule_next_milestone to queue the next check-in

    Return: health_score, training_pct, survey_score, report_url, next_milestone
    """
    response = agent(prompt)
    logger.info("Progress tracked for %s at %s", employee.get("employee_id"), milestone)
    return {"agent": "progress_tracking", "response": str(response)}
