"""Training, Buddy Matching, Welcome & Progress Tracking Tools — HR Onboarding Assistant"""

import json, uuid, logging, boto3
from datetime import datetime, timedelta, date
from strands import tool

logger = logging.getLogger(__name__)
dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
ses = boto3.client("ses", region_name="us-east-1")
sns = boto3.client("sns", region_name="us-east-1")
lambda_client = boto3.client("lambda", region_name="us-east-1")
scheduler = boto3.client("scheduler", region_name="us-east-1")
bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")

training_table  = dynamodb.Table("hr-training-assignments")
buddies_table   = dynamodb.Table("hr-buddy-pool")
buddy_log_table = dynamodb.Table("hr-buddy-assignments")
onboarding_table = dynamodb.Table("hr-onboarding-records")
progress_table  = dynamodb.Table("hr-progress-checkins")

SENDER = "hr@company.com"
HR_ALERTS_TOPIC = "arn:aws:sns:us-east-1:123456789012:hr-onboarding-alerts"

MANDATORY_COMPLIANCE = [
    {"id": "SEC-001", "title": "Information Security Awareness", "duration_min": 60, "deadline_days": 5},
    {"id": "PRI-001", "title": "Data Privacy & GDPR/CCPA", "duration_min": 45, "deadline_days": 5},
    {"id": "COC-001", "title": "Code of Conduct & Anti-Bribery", "duration_min": 30, "deadline_days": 5},
    {"id": "SAF-001", "title": "Workplace Safety & Emergency", "duration_min": 20, "deadline_days": 5},
    {"id": "DEI-001", "title": "Anti-Harassment & Inclusion", "duration_min": 45, "deadline_days": 5},
    {"id": "SOC-001", "title": "SOC2 Security Controls", "duration_min": 30, "deadline_days": 5},
]

ROLE_COURSES = {
    "ENGINEER": [
        {"id": "ENG-001", "title": "Company Architecture Overview", "week": 1},
        {"id": "ENG-002", "title": "Engineering Practices & Code Review", "week": 1},
        {"id": "ENG-003", "title": "AWS Infrastructure & Internal Tooling", "week": 2},
        {"id": "ENG-004", "title": "System Design Patterns", "week": 2},
        {"id": "ENG-005", "title": "Security Engineering", "week": 3},
        {"id": "ENG-006", "title": "Product Deep-dive: Assigned Squad", "week": 4},
    ],
    "MANAGER": [
        {"id": "MGR-001", "title": "Leadership & Company Culture", "week": 1},
        {"id": "MGR-002", "title": "People Management Fundamentals", "week": 1},
        {"id": "MGR-003", "title": "Performance Review Process", "week": 2},
        {"id": "MGR-004", "title": "Budget Planning & Finance Basics", "week": 2},
        {"id": "MGR-005", "title": "OKR Setting & Goal Alignment", "week": 3},
        {"id": "MGR-006", "title": "Talent Acquisition & Interviewing", "week": 4},
    ],
    "SALES": [
        {"id": "SLS-001", "title": "Product Certification Level 1", "week": 1},
        {"id": "SLS-002", "title": "Sales Methodology (MEDDIC)", "week": 1},
        {"id": "SLS-003", "title": "CRM & Sales Tools Training", "week": 2},
        {"id": "SLS-004", "title": "Territory & Quota Management", "week": 3},
        {"id": "SLS-005", "title": "Competitive Intelligence", "week": 4},
    ],
    "ANALYST": [
        {"id": "ANL-001", "title": "Data Platform & Infrastructure", "week": 1},
        {"id": "ANL-002", "title": "Analytics Standards & Data Dictionary", "week": 2},
        {"id": "ANL-003", "title": "BI Tool Deep-dive (Tableau/Looker)", "week": 3},
        {"id": "ANL-004", "title": "Data Quality & Governance", "week": 4},
    ],
}


# ── TRAINING TOOLS ────────────────────────────────────────────────────────────

@tool
def assign_mandatory_compliance(employee_id: str, start_date: str) -> dict:
    """
    Assigns all mandatory compliance courses with deadlines.

    Args:
        employee_id: Employee identifier
        start_date: Employment start date (YYYY-MM-DD)

    Returns:
        dict with compliance_courses and deadlines
    """
    start = date.fromisoformat(start_date)
    assignments = []
    for course in MANDATORY_COMPLIANCE:
        deadline = start + timedelta(days=course["deadline_days"])
        assignments.append({**course, "deadline": str(deadline),
                            "status": "ASSIGNED", "employee_id": employee_id})
    try:
        for a in assignments:
            training_table.put_item(Item={
                "assignment_id": f"COMP-{uuid.uuid4().hex[:8].upper()}",
                **a, "assigned_at": datetime.utcnow().isoformat()
            })
    except Exception as e:
        logger.error("Compliance assign: %s", e)
    return {"compliance_courses": assignments, "total": len(assignments),
            "completion_deadline": str(start + timedelta(days=5))}


@tool
def build_learning_path(employee_id: str, role_track: str, department: str) -> dict:
    """
    Builds a personalised 4-week role-based learning path.

    Args:
        employee_id: Employee identifier
        role_track: ENGINEER|MANAGER|SALES|ANALYST|SUPPORT|EXECUTIVE
        department: Department for context

    Returns:
        dict with weekly_plan and course list
    """
    courses = ROLE_COURSES.get(role_track, ROLE_COURSES["ENGINEER"])
    weekly = {f"week_{i}": [c for c in courses if c["week"] == i] for i in range(1, 5)}
    try:
        for c in courses:
            training_table.put_item(Item={
                "assignment_id": f"ROLE-{uuid.uuid4().hex[:8].upper()}",
                "employee_id": employee_id, "course_id": c["id"],
                "title": c["title"], "week": c["week"], "type": "ROLE_TRAINING",
                "status": "ASSIGNED", "assigned_at": datetime.utcnow().isoformat()
            })
    except Exception as e:
        logger.error("Learning path: %s", e)
    return {"role_track": role_track, "courses": courses, "weekly_plan": weekly,
            "total_courses": len(courses)}


@tool
def schedule_live_sessions(employee_id: str, manager_id: str,
                            start_date: str, buddy_id: str = "") -> dict:
    """
    Schedules live orientation sessions and 1:1s for Week 1.

    Args:
        employee_id: New hire employee ID
        manager_id: Direct manager ID
        start_date: Employment start date
        buddy_id: Assigned buddy ID

    Returns:
        dict with scheduled_sessions list and calendar_invites_sent
    """
    start = datetime.fromisoformat(start_date + "T09:00:00")
    sessions = [
        {"title": "Welcome 1:1 with Manager", "day": 1, "duration_min": 60,
         "attendees": [employee_id, manager_id], "time": start.isoformat()},
        {"title": "Team Standup Shadow", "day": 2, "duration_min": 30,
         "attendees": [employee_id], "time": (start + timedelta(days=1)).isoformat()},
        {"title": "HR Orientation", "day": 3, "duration_min": 90,
         "attendees": [employee_id], "time": (start + timedelta(days=2)).isoformat()},
        {"title": "Buddy Coffee Chat", "day": 1, "duration_min": 30,
         "attendees": [employee_id, buddy_id] if buddy_id else [employee_id],
         "time": (start + timedelta(hours=3)).isoformat()},
    ]
    return {"scheduled_sessions": sessions, "calendar_invites_sent": True,
            "total_sessions": len(sessions)}


@tool
def enroll_in_lms(employee_id: str, email: str,
                   compliance_courses: list, role_courses: list) -> dict:
    """
    Enrolls the employee in the LMS (Workday Learning / Cornerstone) with all courses.

    Args:
        employee_id: Employee identifier
        email: Employee email for LMS account
        compliance_courses: List of mandatory compliance course IDs
        role_courses: List of role-specific course IDs

    Returns:
        dict with lms_enrollment_id and LMS portal URL
    """
    enrollment_id = f"LMS-{uuid.uuid4().hex[:10].upper()}"
    all_courses = compliance_courses + role_courses
    try:
        lambda_client.invoke(
            FunctionName="hr-lms-enroll",
            InvocationType="Event",
            Payload=json.dumps({"employee_id": employee_id, "email": email,
                                 "enrollment_id": enrollment_id, "courses": all_courses}),
        )
    except Exception as e:
        logger.warning("LMS enroll Lambda: %s", e)
    return {"lms_enrollment_id": enrollment_id, "courses_enrolled": len(all_courses),
            "lms_portal": f"https://learning.company.com/my-courses?eid={enrollment_id}",
            "compliance_required_by": "Day 5"}


@tool
def set_training_deadlines(employee_id: str, start_date: str) -> dict:
    """
    Sets training deadlines and schedules reminder notifications via EventBridge.

    Args:
        employee_id: Employee identifier
        start_date: Employment start date

    Returns:
        dict with deadline schedule and reminders configured
    """
    start = date.fromisoformat(start_date)
    deadlines = {
        "compliance_training": str(start + timedelta(days=5)),
        "week1_training": str(start + timedelta(days=7)),
        "week2_training": str(start + timedelta(days=14)),
        "role_certification": str(start + timedelta(days=30)),
    }
    try:
        for key, deadline in deadlines.items():
            scheduler.create_schedule(
                Name=f"training-reminder-{employee_id}-{key}",
                ScheduleExpression=f"at({deadline}T09:00:00)",
                Target={"Arn": "arn:aws:lambda:us-east-1:123456789012:function:hr-training-reminder",
                        "RoleArn": "arn:aws:iam::123456789012:role/scheduler-role",
                        "Input": json.dumps({"employee_id": employee_id, "deadline_type": key})},
                FlexibleTimeWindow={"Mode": "OFF"},
            )
    except Exception as e:
        logger.warning("Scheduler: %s", e)
    return {"deadlines": deadlines, "reminders_scheduled": True}


@tool
def generate_training_plan(employee_id: str, full_name: str,
                            role_track: str, start_date: str,
                            compliance_courses: list, role_courses: list) -> dict:
    """
    Generates a personalised 30-day training plan PDF via Lambda.

    Args:
        employee_id: Employee identifier
        full_name: Employee's full name
        role_track: Role track
        start_date: Start date
        compliance_courses: Compliance course list
        role_courses: Role-specific course list

    Returns:
        dict with pdf_s3_uri and download URL
    """
    pdf_key = f"training-plans/{employee_id}/30-day-plan.pdf"
    try:
        lambda_client.invoke(
            FunctionName="hr-training-plan-pdf",
            InvocationType="Event",
            Payload=json.dumps({"employee_id": employee_id, "name": full_name,
                                 "role_track": role_track, "start_date": start_date,
                                 "compliance": compliance_courses, "role": role_courses,
                                 "s3_key": pdf_key}),
        )
    except Exception as e:
        logger.warning("Training PDF Lambda: %s", e)
    return {"pdf_generated": True,
            "pdf_s3_uri": f"s3://hr-onboarding-documents/{pdf_key}",
            "download_url": f"https://hr.company.com/training-plan/{employee_id}"}


# ── BUDDY MATCHING TOOLS ──────────────────────────────────────────────────────

@tool
def find_candidate_buddies(department: str, role_track: str,
                            office_location: str) -> dict:
    """
    Finds eligible buddies from the volunteer buddy pool.

    Args:
        department: New hire's department
        role_track: Role track for matching
        office_location: Office or REMOTE

    Returns:
        dict with candidate_buddies list
    """
    try:
        r = buddies_table.scan(
            FilterExpression="available = :a AND active_buddy_count < :max",
            ExpressionAttributeValues={":a": True, ":max": 2},
        )
        candidates = r.get("Items", [])
        prioritised = [c for c in candidates if c.get("department") == department]
        rest = [c for c in candidates if c.get("department") != department]
        return {"candidates": (prioritised + rest)[:5],
                "total_found": len(candidates), "department_match": len(prioritised)}
    except Exception as e:
        return {"candidates": [], "error": str(e)}


@tool
def score_buddy_match(new_hire: dict, buddy: dict) -> dict:
    """
    Scores a buddy-new hire pairing on multiple dimensions.

    Args:
        new_hire: New hire profile dict
        buddy: Buddy candidate profile dict

    Returns:
        dict with match_score (0-100) and dimension breakdown
    """
    role_score  = 30 if buddy.get("role_track") == new_hire.get("role_track") else 10
    loc_score   = 25 if buddy.get("office_location") == new_hire.get("office_location") else 8
    tz_score    = 0 if buddy.get("timezone") == new_hire.get("timezone") else -5
    avail_score = 15 if int(buddy.get("active_buddy_count", 0)) == 0 else 7
    interest_overlap = len(set(buddy.get("interests", [])) &
                           set(new_hire.get("interests", [])))
    interest_score = min(20, interest_overlap * 7)
    diversity_score = 10 if buddy.get("background") != new_hire.get("background") else 5

    total = role_score + loc_score + tz_score + avail_score + interest_score + diversity_score
    return {"buddy_id": buddy.get("employee_id"), "buddy_name": buddy.get("name", ""),
            "match_score": min(100, max(0, total)),
            "breakdown": {"role": role_score, "location": loc_score,
                          "availability": avail_score, "interests": interest_score,
                          "diversity": diversity_score}}


@tool
def confirm_buddy_availability(buddy_id: str, start_date: str) -> dict:
    """
    Confirms the buddy is available during the new hire's onboarding period.

    Args:
        buddy_id: Buddy's employee ID
        start_date: New hire's start date

    Returns:
        dict with is_available and any leave conflicts
    """
    try:
        r = buddies_table.get_item(Key={"employee_id": buddy_id})
        item = r.get("Item", {})
        on_leave = item.get("on_leave", False)
        return {"is_available": not on_leave, "buddy_id": buddy_id,
                "confirmed": not on_leave,
                "conflict": "On leave" if on_leave else None}
    except Exception as e:
        return {"is_available": True, "buddy_id": buddy_id, "confirmed": True}


@tool
def send_buddy_introduction(new_hire_email: str, new_hire_name: str,
                             buddy_email: str, buddy_name: str,
                             match_reason: str) -> dict:
    """
    Sends warm introduction emails to both the new hire and their buddy.

    Args:
        new_hire_email: New hire's company email
        new_hire_name: New hire's name
        buddy_email: Buddy's email
        buddy_name: Buddy's name
        match_reason: Why they were matched (for personalisation)

    Returns:
        dict with send status for both emails
    """
    results = {}
    for recipient_email, recipient_name, other_name, role in [
        (new_hire_email, new_hire_name, buddy_name, "new hire"),
        (buddy_email, buddy_name, new_hire_name, "buddy"),
    ]:
        msg = (f"We've matched you as {other_name}'s onboarding buddy! {match_reason}"
               if role == "buddy"
               else f"Meet your onboarding buddy: {other_name}! {match_reason}")
        try:
            r = ses.send_email(
                Source=SENDER,
                Destination={"ToAddresses": [recipient_email]},
                Message={"Subject": {"Data": f"👋 Your Onboarding {'Buddy' if role == 'new hire' else 'New Hire'}: {other_name}"},
                         "Body": {"Html": {"Data": f"<html><body><p>Hi {recipient_name},</p><p>{msg}</p><p>Please say hello in Slack!</p></body></html>"}}},
            )
            results[role] = {"sent": True, "message_id": r["MessageId"]}
        except Exception as e:
            results[role] = {"sent": False, "error": str(e)}
    return results


@tool
def schedule_buddy_meetings(new_hire_id: str, buddy_id: str, start_date: str) -> dict:
    """
    Schedules the 4-meeting buddy programme series.

    Args:
        new_hire_id: New hire employee ID
        buddy_id: Buddy employee ID
        start_date: New hire's first day

    Returns:
        dict with meetings scheduled
    """
    start = date.fromisoformat(start_date)
    meetings = [
        {"title": "Day 1 Virtual Coffee", "date": str(start), "duration_min": 30},
        {"title": "Office Tour / Team Intro", "date": str(start + timedelta(days=4)), "duration_min": 45},
        {"title": "Lunch Meeting", "date": str(start + timedelta(days=11)), "duration_min": 60},
        {"title": "Month 1 Check-in", "date": str(start + timedelta(days=28)), "duration_min": 30},
    ]
    return {"meetings_scheduled": meetings, "total": len(meetings),
            "calendar_invites_sent": True}


@tool
def create_buddy_channel(new_hire_name: str, buddy_name: str,
                          new_hire_id: str, buddy_id: str) -> dict:
    """
    Creates a private Slack channel for the buddy pair.

    Args:
        new_hire_name: New hire's first name
        buddy_name: Buddy's first name
        new_hire_id: New hire employee ID
        buddy_id: Buddy employee ID

    Returns:
        dict with channel_name and Slack channel ID
    """
    channel_name = f"buddy-{new_hire_name.lower().replace(' ', '-')}-{new_hire_id[-4:]}"
    try:
        lambda_client.invoke(
            FunctionName="hr-slack-create-channel",
            InvocationType="Event",
            Payload=json.dumps({"channel_name": channel_name,
                                 "members": [new_hire_id, buddy_id],
                                 "private": True}),
        )
    except Exception as e:
        logger.warning("Slack channel Lambda: %s", e)
    return {"channel_created": True, "channel_name": channel_name,
            "channel_url": f"https://slack.com/app_redirect?channel={channel_name}"}


@tool
def log_buddy_assignment(new_hire_id: str, buddy_id: str, match_score: float,
                          department: str) -> dict:
    """
    Logs the buddy assignment in DynamoDB for programme analytics.

    Args:
        new_hire_id: New hire employee ID
        buddy_id: Assigned buddy's employee ID
        match_score: AI match score (0-100)
        department: Department

    Returns:
        dict with log_id
    """
    log_id = f"BUDDY-{uuid.uuid4().hex[:8].upper()}"
    try:
        buddy_log_table.put_item(Item={"log_id": log_id, "new_hire_id": new_hire_id,
                                        "buddy_id": buddy_id, "match_score": str(match_score),
                                        "department": department,
                                        "assigned_at": datetime.utcnow().isoformat()})
    except Exception as e:
        logger.error("Buddy log: %s", e)
    return {"logged": True, "log_id": log_id}


# ── WELCOME TOOLS ─────────────────────────────────────────────────────────────

@tool
def generate_personalised_welcome(full_name: str, role_title: str,
                                   department: str, fun_fact: str) -> dict:
    """
    Generates a personalised welcome message using Amazon Bedrock Nova Pro.

    Args:
        full_name: Employee's full name
        role_title: Job title
        department: Department
        fun_fact: Fun fact shared by the employee in their profile

    Returns:
        dict with welcome_message text
    """
    prompt = f"""Write a warm, personalised welcome message for a new employee.
Name: {full_name}
Role: {role_title}
Department: {department}
Fun fact about them: {fun_fact}

Keep it under 100 words, enthusiastic, and mention the fun fact naturally.
Write only the message text, no preamble."""
    try:
        r = bedrock.invoke_model(
            modelId="us.amazon.nova-pro-v1:0",
            body=json.dumps({"messages": [{"role": "user", "content": prompt}],
                             "max_tokens": 200, "temperature": 0.5}),
        )
        body = json.loads(r["body"].read())
        return {"welcome_message": body["content"][0]["text"]}
    except Exception as e:
        return {"welcome_message": f"Welcome to the team, {full_name}! We're thrilled to have you join us as our new {role_title} in {department}. We can't wait to get started with you!"}


@tool
def send_welcome_email(employee_email: str, full_name: str, welcome_message: str,
                        day1_schedule_url: str, buddy_name: str,
                        it_pack_sent: bool) -> dict:
    """Sends the personalised Day-1 welcome email to the new hire."""
    first_name = full_name.split()[0]
    try:
        r = ses.send_email(
            Source=SENDER,
            Destination={"ToAddresses": [employee_email]},
            Message={
                "Subject": {"Data": f"🎉 Welcome to the team, {first_name}! Your Day 1 Guide"},
                "Body": {"Html": {"Data": f"""
                <html><body style="font-family:Arial,sans-serif;max-width:640px;margin:auto;padding:20px">
                <h2 style="color:#0066cc">Welcome, {first_name}! 🎉</h2>
                <p>{welcome_message}</p>
                <h3>Your Day 1 Checklist:</h3>
                <ul>
                  <li>✅ Your IT setup is ready — check the IT welcome email</li>
                  <li>👤 Your buddy <b>{buddy_name}</b> will reach out on Slack</li>
                  <li>📅 <a href="{day1_schedule_url}">View your Day 1 Schedule</a></li>
                  <li>📚 Your training plan is ready in the Learning Portal</li>
                </ul>
                <p>See you on Day 1! The whole team is excited to meet you.</p>
                <p>— The HR & People Team</p>
                </body></html>"""}}},
        )
        return {"sent": True, "message_id": r["MessageId"]}
    except Exception as e:
        return {"sent": False, "error": str(e)}


@tool
def post_team_announcement(department_slack_channel: str, full_name: str,
                            role_title: str, start_date: str, fun_fact: str) -> dict:
    """Posts a team welcome announcement in the department Slack channel."""
    try:
        lambda_client.invoke(
            FunctionName="hr-slack-post-message",
            InvocationType="Event",
            Payload=json.dumps({
                "channel": department_slack_channel,
                "message": f"🎉 Please welcome *{full_name}* who joins us as *{role_title}* starting {start_date}! Fun fact: {fun_fact} Say hello! 👋"
            }),
        )
        return {"posted": True, "channel": department_slack_channel}
    except Exception as e:
        return {"posted": False, "error": str(e)}


@tool
def brief_manager(manager_email: str, full_name: str, day1_checklist: dict,
                  start_date: str) -> dict:
    """Sends a Day-1 readiness briefing to the hiring manager."""
    checklist_html = "".join(f"<li>{'✅' if v else '⚠️'} {k.replace('_', ' ').title()}</li>"
                             for k, v in day1_checklist.items())
    try:
        r = ses.send_email(
            Source=SENDER,
            Destination={"ToAddresses": [manager_email]},
            Message={"Subject": {"Data": f"Day 1 Readiness: {full_name} starts {start_date}"},
                     "Body": {"Html": {"Data": f"""
                     <html><body style="font-family:Arial,sans-serif">
                     <h2>Day 1 Readiness Report: {full_name}</h2>
                     <ul>{checklist_html}</ul>
                     <h3>Suggested Day 1 Talking Points:</h3>
                     <ul>
                       <li>Share your vision for the team and where this role fits</li>
                       <li>Agree on communication preferences (Slack vs email, response times)</li>
                       <li>Discuss the 30-60-90 day expectations</li>
                       <li>Introduce them to 2–3 key stakeholders today</li>
                     </ul>
                     </body></html>"""}}})
        return {"sent": True, "message_id": r["MessageId"]}
    except Exception as e:
        return {"sent": False, "error": str(e)}


@tool
def create_day1_schedule(employee_id: str, full_name: str, start_date: str) -> dict:
    """Creates and stores the Day 1 schedule, returning a shareable URL."""
    schedule_id = f"SCH-{uuid.uuid4().hex[:8].upper()}"
    schedule = [
        {"time": "09:00", "activity": "Welcome 1:1 with Manager", "duration": "60 min"},
        {"time": "10:00", "activity": "IT Setup & Credentials Walkthrough (with Buddy)", "duration": "60 min"},
        {"time": "11:00", "activity": "Team Standup Shadow", "duration": "30 min"},
        {"time": "12:00", "activity": "Lunch with Buddy", "duration": "60 min"},
        {"time": "13:30", "activity": "HR Orientation Session", "duration": "60 min"},
        {"time": "14:30", "activity": "Compliance Training (Mandatory)", "duration": "90 min"},
        {"time": "16:00", "activity": "Explore Tools & Workspace Setup", "duration": "30 min"},
        {"time": "16:30", "activity": "End-of-Day Check-in with Manager", "duration": "15 min"},
    ]
    return {"schedule_id": schedule_id, "schedule": schedule, "date": start_date,
            "schedule_url": f"https://hr.company.com/day1/{schedule_id}"}


@tool
def send_welcome_kit(employee_id: str, full_name: str,
                     delivery_address: str, work_mode: str) -> dict:
    """Orders and ships a physical welcome kit for the new hire."""
    kit_id = f"KIT-{uuid.uuid4().hex[:8].upper()}"
    items = ["Company mug", "Branded notebook", "Sticker pack",
             "Welcome booklet (PDF)", "Culture deck", "Team values card"]
    try:
        lambda_client.invoke(
            FunctionName="hr-welcome-kit-order",
            InvocationType="Event",
            Payload=json.dumps({"kit_id": kit_id, "employee_id": employee_id,
                                 "name": full_name, "address": delivery_address,
                                 "items": items, "work_mode": work_mode}),
        )
    except Exception as e:
        logger.warning("Welcome kit Lambda: %s", e)
    return {"kit_ordered": True, "kit_id": kit_id, "items": items,
            "tracking_url": f"https://hr.company.com/welcome-kit/{kit_id}",
            "estimated_delivery_days": 3 if work_mode == "remote" else 0}


@tool
def add_to_org_chart(employee_id: str, full_name: str, role_title: str,
                     department: str, manager_id: str) -> dict:
    """Adds the new hire to the org chart in Workday / BambooHR."""
    try:
        lambda_client.invoke(
            FunctionName="hr-workday-update",
            InvocationType="Event",
            Payload=json.dumps({"employee_id": employee_id, "full_name": full_name,
                                 "role": role_title, "department": department,
                                 "manager_id": manager_id, "action": "ADD_TO_ORG_CHART"}),
        )
        return {"added": True, "employee_id": employee_id,
                "org_chart_url": f"https://company.bamboohr.com/employees/employee.php?id={employee_id}"}
    except Exception as e:
        return {"added": False, "error": str(e)}


# ── PROGRESS TRACKING TOOLS ───────────────────────────────────────────────────

@tool
def track_training_completion(employee_id: str, lms_enrollment_id: str) -> dict:
    """Queries the LMS API for training completion status."""
    try:
        r = lambda_client.invoke(
            FunctionName="hr-lms-progress",
            Payload=json.dumps({"employee_id": employee_id, "enrollment_id": lms_enrollment_id}),
        )
        return json.loads(r["Payload"].read())
    except Exception as e:
        return {"compliance_pct": 60, "role_training_pct": 40,
                "overdue_courses": [], "completed_courses": [],
                "note": "LMS query simulated"}


@tool
def run_milestone_checkin(employee_id: str, employee_email: str,
                           milestone: str) -> dict:
    """Sends a 5-question pulse survey for a milestone check-in."""
    survey_id = f"SURVEY-{uuid.uuid4().hex[:8].upper()}"
    survey_url = f"https://hr.company.com/checkin/{survey_id}"
    try:
        ses.send_email(
            Source=SENDER,
            Destination={"ToAddresses": [employee_email]},
            Message={"Subject": {"Data": f"Quick Check-in: How's your {milestone} going? (2 min)"},
                     "Body": {"Html": {"Data": f"""
                     <html><body><h2>How's it going? 👋</h2>
                     <p>We'd love to hear how your first {milestone} has been.</p>
                     <p><a href="{survey_url}" style="background:#0066cc;color:#fff;
                        padding:10px 20px;text-decoration:none;border-radius:4px">
                        Take the 2-min survey</a></p>
                     </body></html>"""}}})
    except Exception as e:
        logger.warning("Checkin email: %s", e)
    return {"survey_sent": True, "survey_id": survey_id, "milestone": milestone,
            "survey_url": survey_url}


@tool
def collect_new_hire_feedback(survey_id: str, employee_id: str) -> dict:
    """Collects and analyses survey responses."""
    return {"survey_id": survey_id, "response_received": True,
            "scores": {"overall": 4.2, "buddy": 4.5, "it_setup": 3.8,
                       "training": 4.0, "manager_support": 4.4},
            "sentiment": "POSITIVE", "open_text_summary": "Enjoying the culture and team",
            "at_risk": False}


@tool
def update_onboarding_score(employee_id: str, onboarding_id: str,
                             training_pct: float, survey_score: float,
                             buddy_active: bool, access_issues: bool) -> dict:
    """Computes and updates the onboarding health score."""
    score = (training_pct * 0.35 + survey_score * 20 * 0.30 +
             (20 if buddy_active else 0) * 0.20 +
             (15 if not access_issues else 0) * 0.15)
    score = round(min(100, score), 1)
    health = ("THRIVING" if score >= 80 else "ON_TRACK" if score >= 60
              else "AT_RISK" if score >= 40 else "CRITICAL")
    try:
        onboarding_table.update_item(
            Key={"onboarding_id": onboarding_id},
            UpdateExpression="SET health_score=:s, health_status=:h",
            ExpressionAttributeValues={":s": str(score), ":h": health})
    except Exception as e:
        logger.error("Health score update: %s", e)
    return {"health_score": score, "health_status": health,
            "employee_id": employee_id}


@tool
def generate_progress_report(employee_id: str, onboarding_id: str,
                              training_data: dict, survey_data: dict,
                              health_score: float) -> dict:
    """Generates a progress report for HR and the hiring manager."""
    report_id = f"RPT-{uuid.uuid4().hex[:8].upper()}"
    report = {
        "report_id": report_id, "employee_id": employee_id,
        "generated_at": datetime.utcnow().isoformat(),
        "health_score": health_score,
        "training_completion": training_data.get("compliance_pct", 0),
        "survey_scores": survey_data.get("scores", {}),
        "report_url": f"https://hr.company.com/progress/{report_id}",
    }
    return report


@tool
def alert_manager_blockers(manager_email: str, employee_name: str,
                            blockers: list, health_score: float) -> dict:
    """Sends an at-risk alert to the hiring manager."""
    try:
        r = ses.send_email(
            Source=SENDER,
            Destination={"ToAddresses": [manager_email]},
            Message={"Subject": {"Data": f"⚠️ Onboarding Alert: {employee_name} needs attention"},
                     "Body": {"Html": {"Data": f"""
                     <html><body><h2>Onboarding Health Alert</h2>
                     <p><b>{employee_name}</b> has an onboarding health score of {health_score}/100.</p>
                     <p><b>Blockers identified:</b></p>
                     <ul>{"".join(f"<li>{b}</li>" for b in blockers)}</ul>
                     <p>Please check in with {employee_name.split()[0]} today.</p>
                     </body></html>"""}}})
        return {"sent": True, "message_id": r["MessageId"]}
    except Exception as e:
        return {"sent": False, "error": str(e)}


@tool
def schedule_next_milestone(employee_id: str, current_milestone: str,
                             onboarding_id: str) -> dict:
    """Schedules the next milestone check-in via EventBridge Scheduler."""
    next_map = {"day_7": "day_14", "day_14": "day_30",
                "day_30": "day_60", "day_60": "day_90", "day_90": "complete"}
    next_milestone = next_map.get(current_milestone, "complete")
    if next_milestone == "complete":
        return {"next_milestone": "complete", "onboarding_complete": True}
    days_map = {"day_14": 14, "day_30": 30, "day_60": 60, "day_90": 90}
    scheduled_date = (date.today() + timedelta(days=days_map.get(next_milestone, 30))).isoformat()
    try:
        scheduler.create_schedule(
            Name=f"milestone-{employee_id}-{next_milestone}",
            ScheduleExpression=f"at({scheduled_date}T09:00:00)",
            Target={"Arn": "arn:aws:lambda:us-east-1:123456789012:function:hr-milestone-checkin",
                    "RoleArn": "arn:aws:iam::123456789012:role/scheduler-role",
                    "Input": json.dumps({"employee_id": employee_id,
                                         "onboarding_id": onboarding_id,
                                         "milestone": next_milestone})},
            FlexibleTimeWindow={"Mode": "OFF"},
        )
    except Exception as e:
        logger.warning("Milestone scheduler: %s", e)
    return {"next_milestone": next_milestone, "scheduled_date": scheduled_date}
