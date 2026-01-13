import os
from temporalio import activity
from ..types import (
    FileMetadata,
    FileGroupType,
)

@activity.defn
async def extract_metadata(path: str) -> FileMetadata:
    import subprocess
    import json

    stat = os.stat(path)
    
    # default values
    mime = "application/octet-stream"
    f_type = FileGroupType.UNKNOWN
    extensions = []
    detection_score = 0.0
    detection_description = ""
    
    try:
        # Use magika to detect file type
        result = subprocess.run(
            ["magika", "--json", path], 
            capture_output=True, 
            text=True, 
            check=True
        )
        magika_data = json.loads(result.stdout)
        target_info = None
        if isinstance(magika_data, list) and len(magika_data) > 0:
             target_info = magika_data[0]
        elif isinstance(magika_data, dict):
             target_info = magika_data

        if target_info:
            # Handling different potential structures safely
            res_val = target_info.get("result", {}).get("value", {})
            output_info = res_val.get("output", {})
            
            if output_info:
                mime = output_info.get("mime_type", mime)
                group = output_info.get("group", "unknown")
                extensions = output_info.get("extensions", [])
                detection_score = float(output_info.get("score", 0.0))
                detection_description = output_info.get("description", "")
                
                # Map Magika Group to FileGroupType
                # Magika groups: text, code, document, image, video, audio, archive, executable, unknown, etc.
                if group in ["image"]:
                    f_type = FileGroupType.IMAGE
                elif group in ["text", "code", "document"]:
                    f_type = FileGroupType.TEXT
                elif group in ["video"]:
                    f_type = FileGroupType.VIDEO
                elif group in ["audio"]:
                    f_type = FileGroupType.AUDIO
                elif group in ["archive"]:
                    f_type = FileGroupType.ARCHIVE
                else:
                    f_type = FileGroupType.UNKNOWN

    except Exception as e:
        activity.logger.error(f"Magika detection failed: {e}")

    return FileMetadata(
        file_path=path,
        name=os.path.basename(path),
        size=stat.st_size,
        group=f_type,
        extensions=extensions,
        mime_type=mime,
        detection_score=detection_score,
        detection_description=detection_description,
        analysis=[{"source": "magika", "raw": output_info}] if 'output_info' in locals() and output_info else []
    )
