from temporalio import activity
from ..types import FileContent

@activity.defn
async def extract_video_content(path: str) -> FileContent:
    return FileContent(raw_text="Sample video transcription.")
