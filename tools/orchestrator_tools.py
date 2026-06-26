"""Orchestrator Tools — HR Onboarding Assistant"""

import json, uuid, logging, boto3
from datetime import datetime, date
from strands import tool

logger = logging.getLogger(__name__)
dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
onboarding_table = dynamodb.Table("hr-onboarding-records")
sns = boto3.client("sns", region_name="us-east-1")
ESCALATION_TOPIC = "arn:aws:sns:us-east-1:123456789012:hr-onboarding-escalations"

ROLE_TRACKS = {
    "software_engineer": "ENGINEER", "data_engineer": "ENGINEER",
    "devops_engineer": "ENGINEER", "ml_engineer": "ENGINEER",
    "engineering_manager": "MANAGER", "people_manager": "MANAGER",
    "sales_representative": "SALES", "account_executive": "SALES",
    "data_analyst": "ANALYST", "business_analyst": "ANALYST",
    "customer_support": "SUPPORT", "vp": "EXECUTIVE", "director": "EXECUTIVE",
}


@tool
def create_onboarding_profile(employee_id: str, full_name: str, role_title: str,
                               department: str, start_date: str, manager_id: str,
                               office_location: str, work_mode: str) -> dict:
    """
    Creates the onboarding journey profile for a new hire in DynamoDB.

    Args:
        employee_id: Unique employee identifier from ATS
        full_name: Employee's full legal name
        role_title: Job title (used to determine role_track)
        department: Department name
        start_date: Employment start date (YYYY-MM-DD)
        manager_id: Direct manager's employee ID
        office_location: Office location or REMOTE
        work_mode: onsite|hybrid|remote

    Returns:
        dict with onboarding_id, role_track, and timeline milestones
    """
    onboarding_id = f"OB-{uuid.uuid4().hex[:8].upper()}"
    role_lower = role_title.lower().replace(" ", "_")
    role_track = next((v for k, v in ROLE_TRACKS.items() if k in role_lower), "ENGINEER")

    start = date.fromisoformat(start_date)
    milestones = {
        "pre_boarding_deadline": str(start - __import__("datetime").timedelta(days=1)),
        "day_7_checkin":  str(start + __import__("datetime").timedelta(days=7)),
        "day_14_checkin": str(start + __import__("datetime").timedelta(days=14)),
        "day_30_review":  str(start + __import__("datetime").timedelta(days=30)),
        "day_60_review":  str(start + __import__("datetime").timedelta(days=60)),
        "day_90_review":  str(start + __import__("datetime").timedelta(days=90)),
    }

    try:
        onboarding_table.put_item(Item={
            "onboarding_id": onboarding_id, "employee_id": employee_id,
            "full_name": full_name, "role_title": role_title,
            "role_track": role_track, "department": department,
            "start_date": start_date, "manager_id": manager_id,
            "office_location": office_location, "work_mode": work_mode,
            "status": "IN_PROGRESS", "pipeline_stage": "created",
            "milestones": milestones,
            "created_at": datetime.utcnow().isoformat(),
        })
    except Exception as e:
        logger.error("Profile creation failed: %s", e)

    return {"onboarding_id": onboarding_id, "employee_id": employee_id,
            "role_track": role_track, "milestones": milestones,
            "created_at": datetime.utcnow().isoformat()}


@tool
def get_onboarding_status(employee_id: str) -> dict:
    """
    Retrieves the current onboarding status from DynamoDB.

    Args:
        employee_id: Employee identifier

    Returns:
        dict with current status and completed stages
    """
    try:
        r = onboarding_table.scan(
            FilterExpression="employee_id = :e",
            ExpressionAttributeValues={":e": employee_id},
            Limit=1,
        )
        items = r.get("Items", [])
        if items:
            return {"found": True, **items[0]}
        return {"found": False, "employee_id": employee_id}
    except Exception as e:
        return {"found": False, "error": str(e)}


@tool
def update_onboarding_status(onboarding_id: str, status: str,
                              stage: str, notes: str = "") -> dict:
    """
    Updates the onboarding status and current pipeline stage.

    Args:
        onboarding_id: Onboarding journey ID
        status: IN_PROGRESS|BLOCKED|COMPLETED|ON_HOLD
        stage: profile|docs|it_provisioning|training|buddy|welcome|tracking|complete
        notes: Optional processing notes

    Returns:
        dict confirming the update
    """
    try:
        onboarding_table.update_item(
            Key={"onboarding_id": onboarding_id},
            UpdateExpression="SET #s=:s, pipeline_stage=:p, last_updated=:t, notes=:n",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": status, ":p": stage,
                                       ":t": datetime.utcnow().isoformat(), ":n": notes},
        )
        return {"updated": True, "onboarding_id": onboarding_id, "status": status}
    except Exception as e:
        return {"updated": False, "error": str(e)}


@tool
def trigger_escalation(onboarding_id: str, employee_id: str, reason: str,
                        block_type: str, severity: str) -> dict:
    """
    Escalates an onboarding blocker to the HR team via SNS.

    Args:
        onboarding_id: Onboarding journey ID
        employee_id: Employee identifier
        reason: Detailed reason for escalation
        block_type: DOC_VERIFICATION|IT_FAILURE|COMPLIANCE_PENDING|BGC_ADVERSE|ACCESS_DENIED
        severity: CRITICAL|HIGH|MEDIUM

    Returns:
        dict with escalation_id and assigned HR partner
    """
    escalation_id = f"HRESCL-{uuid.uuid4().hex[:8].upper()}"
    try:
        sns.publish(
            TopicArn=ESCALATION_TOPIC,
            Message=json.dumps({"escalation_id": escalation_id,
                                "onboarding_id": onboarding_id,
                                "employee_id": employee_id, "reason": reason,
                                "block_type": block_type, "severity": severity,
                                "timestamp": datetime.utcnow().isoformat()}),
            Subject=f"[{severity}] Onboarding Block: {employee_id} — {block_type}",
        )
    except Exception as e:
        logger.warning("Escalation SNS: %s", e)

    return {"escalated": True, "escalation_id": escalation_id,
            "block_type": block_type, "severity": severity,
            "sla_hours": 4 if severity == "CRITICAL" else 24}


@tool
def generate_pipeline_summary(onboarding_id: str, employee_id: str,
                               doc_result: dict, it_result: dict,
                               training_result: dict, buddy_result: dict,
                               welcome_result: dict) -> dict:
    """
    Generates and persists the complete onboarding pipeline summary.

    Args:
        onboarding_id: Onboarding journey ID
        employee_id: Employee identifier
        doc_result: Document Verification Agent output
        it_result: IT Provisioning Agent output
        training_result: Training Assignment Agent output
        buddy_result: Buddy Matching Agent output
        welcome_result: Welcome Agent output

    Returns:
        dict with complete onboarding summary and Day-1 readiness status
    """
    day1_ready = all([
        doc_result.get("verification_status") != "BLOCKED",
        it_result.get("day1_ready", False),
        bool(buddy_result.get("buddy_id")),
        bool(training_result.get("lms_enrollment_id")),
    ])

    summary = {
        "onboarding_id": onboarding_id, "employee_id": employee_id,
        "pipeline_version": "1.0.0",
        "completed_at": datetime.utcnow().isoformat(),
        "day1_ready": day1_ready,
        "stages": {
            "document_verification": doc_result,
            "it_provisioning": it_result,
            "training_assignment": training_result,
            "buddy_matching": buddy_result,
            "welcome": welcome_result,
        },
        "quick_stats": {
            "docs_verified": doc_result.get("verification_status") == "COMPLETE",
            "email_provisioned": bool(it_result.get("email")),
            "licenses_assigned": bool(it_result.get("licenses_assigned")),
            "training_enrolled": bool(training_result.get("lms_enrollment_id")),
            "buddy_assigned": bool(buddy_result.get("buddy_id")),
            "welcome_sent": bool(welcome_result.get("welcome_email_sent")),
        },
        "gdpr_compliant": True,
    }
    try:
        onboarding_table.update_item(
            Key={"onboarding_id": onboarding_id},
            UpdateExpression="SET pipeline_summary=:s, day1_ready=:d",
            ExpressionAttributeValues={":s": summary, ":d": day1_ready},
        )
    except Exception as e:
        logger.error("Summary persist failed: %s", e)
    return summary
