"""FastAPI REST Layer + AgentCore Handler — HR Onboarding Assistant"""

import time, uuid, json, logging
from datetime import datetime
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional, List
from agents.orchestrator_agent import orchestrate_onboarding

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="HR Onboarding Assistant",
              description="Multi-Agent AI HR Onboarding Pipeline on AWS",
              version="1.0.0")


class NewHireRecord(BaseModel):
    employee_id: str
    full_name: str
    personal_email: str
    role_title: str
    department: str
    start_date: str                        # YYYY-MM-DD
    manager_id: str
    manager_email: str
    office_location: str                   # City or REMOTE
    work_mode: str                         # onsite|hybrid|remote
    country: str                           # ISO code e.g. US, GB, IN
    document_s3_uri: Optional[str] = ""
    work_auth_ref: Optional[str] = ""
    bgc_provider_ref: Optional[str] = ""
    docusign_envelope_id: Optional[str] = ""
    fun_fact: Optional[str] = ""
    interests: Optional[List[str]] = []
    department_slack_channel: Optional[str] = ""
    delivery_address: Optional[str] = ""


@app.post("/hr/onboard")
async def onboard_new_hire(hire: NewHireRecord):
    onboarding_id = f"OB-{uuid.uuid4().hex[:8].upper()}"
    payload = hire.dict()
    payload["onboarding_id"] = onboarding_id
    payload["initiated_at"] = datetime.utcnow().isoformat()

    start = time.time()
    result = orchestrate_onboarding(payload)
    elapsed = round((time.time() - start) * 1000)

    return {"onboarding_id": onboarding_id, "employee_id": hire.employee_id,
            "status": "processing", "processing_time_ms": elapsed, "result": result}


@app.post("/hr/milestone/{employee_id}/{milestone}")
async def run_milestone(employee_id: str, milestone: str):
    """Trigger a specific milestone check-in (day_7|day_14|day_30|day_60|day_90)."""
    from agents.welcome_progress_agents import track_progress
    from tools.orchestrator_tools import get_onboarding_status
    status = get_onboarding_status(employee_id)
    result = track_progress({"employee_id": employee_id}, milestone, status)
    return {"employee_id": employee_id, "milestone": milestone, "result": result}


@app.get("/hr/onboard/{employee_id}")
async def get_onboarding(employee_id: str):
    from tools.orchestrator_tools import get_onboarding_status
    return get_onboarding_status(employee_id)


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "hr-onboarding-assistant"}


def handler(event: dict, context) -> dict:
    try:
        payload = event.get("new_hire", event)
        result = orchestrate_onboarding(payload)
        return {"statusCode": 200, "body": json.dumps(result)}
    except Exception as e:
        return {"statusCode": 500, "body": json.dumps({"error": str(e)})}
