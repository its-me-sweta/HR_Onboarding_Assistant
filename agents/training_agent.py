"""
Training Assignment Agent — HR Onboarding Assistant
Builds a personalised learning path using RAG over the training catalogue,
assigns mandatory compliance courses, and schedules training in the LMS.
"""

import json, logging
from strands import Agent
from strands.models import BedrockModel
from tools.training_tools import (
    assign_mandatory_compliance,
    build_learning_path,
    schedule_live_sessions,
    enroll_in_lms,
    set_training_deadlines,
    generate_training_plan,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Training Assignment Agent for an HR Onboarding pipeline.

Your responsibilities:
1. Assign mandatory compliance training (ALL employees, must complete in Week 1):
   - Information Security Awareness (60 min)
   - Data Privacy & GDPR/CCPA (45 min)
   - Code of Conduct & Anti-Bribery (30 min)
   - Workplace Safety & Emergency Procedures (20 min)
   - Anti-Harassment & Inclusion (45 min)
   - SOC2 Security Controls (30 min — for employees with system access)

2. Build a personalised role-based learning path using RAG over the training catalogue:
   ENGINEER track (Weeks 1–4):
   - Company Architecture Overview (Week 1)
   - Engineering Practices & Code Review Standards (Week 1)
   - AWS Infrastructure & Internal Tooling (Week 2)
   - System Design Patterns (Week 2)
   - Security Engineering (Week 3)
   - Product Deep-dive: Assigned squad's service (Week 4)

   MANAGER track (Weeks 1–4):
   - Leadership & Company Culture (Week 1)
   - People Management Fundamentals (Week 1)
   - Performance Review Process (Week 2)
   - Budget Planning & Finance Basics (Week 2)
   - OKR Setting & Goal Alignment (Week 3)
   - Talent Acquisition & Interviewing (Week 4)

   SALES track (Weeks 1–4):
   - Product Certification (Week 1–2)
   - Sales Methodology (MEDDIC/SPIN) (Week 1)
   - CRM & Sales Tools Training (Week 2)
   - Territory & Quota Management (Week 3)
   - Competitive Intelligence (Week 4)

   ANALYST track (Weeks 1–4):
   - Data Platform & Infrastructure Overview (Week 1)
   - Analytics Standards & Data Dictionary (Week 2)
   - BI Tool Deep-dive (Week 3)
   - Data Quality & Governance (Week 4)

3. Schedule live virtual sessions: manager 1:1, team standup shadow, lunch & learn
4. Enroll in the LMS (Workday Learning / Cornerstone) with all assigned courses
5. Set training deadlines and send calendar invites
6. Generate a personalised 30-day training plan document

Compliance training is MANDATORY before granting access to production systems.
Flag COMPLIANCE_PENDING if not completed within 5 business days.
"""


def build_training_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.2, max_tokens=3072),
        system_prompt=SYSTEM_PROMPT,
        tools=[assign_mandatory_compliance, build_learning_path, schedule_live_sessions,
               enroll_in_lms, set_training_deadlines, generate_training_plan],
        name="training_assignment_agent",
    )


def assign_training(employee: dict, it_result: dict) -> dict:
    agent = build_training_agent()
    prompt = f"""
    Build and assign the complete training plan for this new hire:

    Employee:
    {json.dumps(employee, indent=2)}

    IT Provisioning:
    {json.dumps(it_result, indent=2)}

    Steps:
    1. Call assign_mandatory_compliance with employee_id and start_date
    2. Call build_learning_path based on role_track and department
    3. Call schedule_live_sessions for week-1 introductions and 1:1s
    4. Call enroll_in_lms with all assigned course IDs
    5. Call set_training_deadlines with compliance and role training windows
    6. Call generate_training_plan to produce the 30-day PDF plan

    Return: mandatory_courses, role_courses, live_sessions, lms_enrollment_id, plan_pdf_url
    """
    response = agent(prompt)
    logger.info("Training assigned for %s", employee.get("employee_id"))
    return {"agent": "training_assignment", "response": str(response)}
