import os
from temporalio import activity
from ..types import (
    FileMetadata,
    FileGroupType,
    MetadataValidationInput,
)


@activity.defn
async def validate_metadata(input: MetadataValidationInput) -> str:
    meta = input.meta
    original_file_ext = os.path.splitext(meta.name)[1].lower().removeprefix(".")
    if original_file_ext not in meta.extensions:
        return f"Malicious file. File extension is `{original_file_ext}`, but its actual MIME type is `{meta.mime_type}`."

    if (
        meta.group == FileGroupType.UNKNOWN
        or original_file_ext not in input.allowed_extensions
    ):
        return f"Unsupported file type."

    if meta.size > 10 * 1024 * 1024:  # 10MB
        return "File too large."

    return ""
