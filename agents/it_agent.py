"""
IT Provisioning Agent — HR Onboarding Assistant
Automates account creation, hardware ordering, software licensing,
and access provisioning across all IT systems for Day-1 readiness.
"""

import json, logging
from strands import Agent
from strands.models import BedrockModel
from tools.it_tools import (
    create_active_directory_account,
    provision_email_account,
    assign_software_licenses,
    setup_mfa,
    order_hardware,
    provision_role_based_access,
    configure_dev_environment,
    send_it_welcome_pack,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the IT Provisioning Agent for an HR Onboarding pipeline.

Your responsibilities:
1. Create Active Directory / Azure AD account:
   - Generate username (firstname.lastname format, dedup if exists)
   - Set temporary password (force change on first login)
   - Assign to correct OU (Organisational Unit) based on department
2. Provision email account (Microsoft 365 / Google Workspace):
   - Create mailbox with company email address
   - Set up email signature template
   - Add to relevant distribution lists and Teams/Slack channels
3. Assign software licenses based on role track:
   - ALL: Office 365 / Google Workspace, Slack, Zoom, Okta SSO
   - ENGINEER: GitHub Enterprise, Jira, Confluence, AWS Console, Docker Desktop, VS Code
   - MANAGER: Workday, Tableau, DocuSign, Concur expenses
   - SALES: Salesforce, HubSpot, LinkedIn Sales Navigator, Gong, Outreach
   - ANALYST: Tableau, Snowflake, Looker, Jupyter Hub, dbt Cloud
4. Set up MFA (Okta Verify or Google Authenticator)
5. Order hardware based on role:
   - ENGINEER: MacBook Pro 16" + 2× external monitors + mechanical keyboard
   - MANAGER: MacBook Pro 14" + external monitor + webcam
   - SALES: MacBook Air 13" + headset + monitor
   - ANALYST: MacBook Pro 14" + 2× monitors
   - Default: MacBook Air 13" + headset
6. Provision role-based access (RBAC) to internal systems
7. Configure development environment for ENGINEER track (via SSM)
8. Send IT welcome pack email with credentials, VPN guide, and support contacts

All provisioning must complete >= 1 business day before the start date.
Flag LATE_PROVISIONING if any critical system is not ready by Day-1.
"""


def build_it_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.0, max_tokens=2048),
        system_prompt=SYSTEM_PROMPT,
        tools=[create_active_directory_account, provision_email_account,
               assign_software_licenses, setup_mfa, order_hardware,
               provision_role_based_access, configure_dev_environment,
               send_it_welcome_pack],
        name="it_provisioning_agent",
    )


def provision_it(employee: dict, doc_result: dict) -> dict:
    agent = build_it_agent()
    prompt = f"""
    Provision all IT systems for this new hire:

    Employee:
    {json.dumps(employee, indent=2)}

    Document Verification:
    {json.dumps(doc_result, indent=2)}

    Steps:
    1. Call create_active_directory_account with name and department
    2. Call provision_email_account with the generated username
    3. Call assign_software_licenses based on role_track
    4. Call setup_mfa for the new account
    5. Call order_hardware based on role_track and office_location
    6. Call provision_role_based_access for the department and role
    7. If role_track == ENGINEER: call configure_dev_environment
    8. Call send_it_welcome_pack with all credentials and guides

    Return: username, email, licenses_assigned, hardware_order_id, access_provisioned, day1_ready
    """
    response = agent(prompt)
    logger.info("IT provisioning done for %s", employee.get("employee_id"))
    return {"agent": "it_provisioning", "response": str(response)}
