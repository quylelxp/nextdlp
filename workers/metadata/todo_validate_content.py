import os
from temporalio import activity
from ..types import (
    FileContent,
    DLPResponse,
    ValidationStatus,
)

@activity.defn
async def toto_validate_content(content: FileContent) -> DLPResponse:
    # Generic content validation (for Text/Video/Audio)
    if content.raw_text and "forbidden" in content.raw_text.lower():
        return DLPResponse(
            status=ValidationStatus.BLOCKED,
            reason="Content contains forbidden keywords",
        )
    
    if content.image_analysis:
        decision = content.image_analysis.juror_decision
        if decision and not decision.get("allowed"):
            return DLPResponse(
                status=ValidationStatus.BLOCKED,
                reason=decision.get("reason", "Violated juror rules"),
            )

    return DLPResponse(
        status=ValidationStatus.ALLOWED,
        reason="Content is clean",
    )
