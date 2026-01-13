import os
import subprocess
from temporalio import activity
from ..types import ExtractedContent


@activity.defn
async def extract_text_content(path: str) -> ExtractedContent:
    """
    Extract text content from various file formats.
    - Office formats (pdf, docx, pptx, xls, xlsx): Use markitdown CLI
    - Plaintext (txt, md, csv): Use original file
    """
    ext = os.path.splitext(path)[1].lower().removeprefix(".")

    # Office formats that need conversion
    office_formats = ["pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx"]

    if ext in office_formats:
        # Use markitdown to extract text
        output_path = f"{path}.extracted.txt"
        try:
            # Run markitdown and save to file
            result = subprocess.run(
                ["uv", "run", "markitdown", path],
                capture_output=True,
                text=True,
                check=True,
                timeout=60,  # 1 minute timeout
            )

            # Write extracted content to file
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(result.stdout)

            activity.logger.info(f"Extracted {ext} to {output_path}")

            return ExtractedContent(
                content_path=output_path, original_path=path, format=ext
            )
        except subprocess.CalledProcessError as e:
            activity.logger.error(f"Markitdown extraction failed: {e.stderr}")
            # Fallback to empty extraction
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(f"[Extraction failed for {ext} file]")
            return ExtractedContent(
                content_path=output_path, original_path=path, format=ext
            )
        except Exception as e:
            activity.logger.error(f"Unexpected error during extraction: {str(e)}")
            raise
    else:
        # Plaintext files - use original
        return ExtractedContent(content_path=path, original_path=path, format=ext)
