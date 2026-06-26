"""
Document Verification Agent — HR Onboarding Assistant
Verifies identity documents, work authorization, background check status,
and signed offer/policy documents using Amazon Textract + Rekognition.
"""

import json, logging
from strands import Agent
from strands.models import BedrockModel
from tools.document_tools import (
    verify_identity_document,
    check_work_authorization,
    validate_background_check,
    confirm_signed_documents,
    store_verified_documents,
    generate_document_report,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the Document Verification Agent for an HR Onboarding pipeline.

Your responsibilities:
1. Verify government-issued identity documents using Amazon Textract + Rekognition:
   - Passport, Driver's License, National ID
   - Extract name, DOB, document number, expiry date
   - Verify document authenticity (holograms, format checks)
   - Match against the new hire's submitted personal details
2. Check work authorization status:
   - US: I-9 completion + E-Verify confirmation
   - UK: Right to Work check (share code validation)
   - EU: Residency and work permit verification
   - Remote/international: Country-specific visa and work permit
3. Validate background check completion:
   - Criminal background check clearance
   - Employment history verification
   - Education credential verification
   - Credit check (for finance roles)
4. Confirm all required documents have been signed:
   - Offer letter (signed)
   - Employment contract (signed)
   - NDA / Confidentiality agreement
   - Employee handbook acknowledgment
   - BYOD / IT acceptable use policy
   - Benefits enrollment forms
5. Store verified documents securely in S3 with encryption
6. Generate a document verification report: COMPLETE | PENDING | BLOCKED

BLOCKED conditions (must halt onboarding):
- Work authorization cannot be confirmed
- Identity document fails authenticity check
- Background check returned adverse results (pending HR review)
- Missing mandatory compliance documents

PENDING conditions (onboarding continues with restricted access):
- Background check in progress (< 5 business days old)
- Non-critical documents missing (handbook ack, benefits forms)
"""


def build_document_agent() -> Agent:
    return Agent(
        model=BedrockModel(model_id="us.amazon.nova-pro-v1:0", region_name="us-east-1",
                           temperature=0.0, max_tokens=2048),
        system_prompt=SYSTEM_PROMPT,
        tools=[verify_identity_document, check_work_authorization, validate_background_check,
               confirm_signed_documents, store_verified_documents, generate_document_report],
        name="document_verification_agent",
    )


def verify_documents(employee: dict) -> dict:
    agent = build_document_agent()
    prompt = f"""
    Verify all required documents for this new hire:

    {json.dumps(employee, indent=2)}

    Steps:
    1. Call verify_identity_document with the document S3 URI
    2. Call check_work_authorization based on employee country
    3. Call validate_background_check with the BGC provider reference
    4. Call confirm_signed_documents with the DocuSign envelope ID
    5. Call store_verified_documents to persist verified copies to S3
    6. Call generate_document_report with all check results

    Return: verification_status (COMPLETE|PENDING|BLOCKED), missing_docs list
    """
    response = agent(prompt)
    logger.info("Document verification done for %s", employee.get("employee_id"))
    return {"agent": "document_verification", "response": str(response)}
