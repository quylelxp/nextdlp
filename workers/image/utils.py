import os
from PIL import Image
from temporalio import activity
import uuid


@activity.defn
async def resize_image(path: str, max_dim: int = 1024) -> str:
    """
    Resizes the image so that its longest dimension does not exceed max_dim.
    Returns the path to the resized image (or original if no resize needed).
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")

    try:
        with Image.open(path) as img:
            width, height = img.size
            if max(width, height) <= max_dim:
                return path

            # Calculate new size
            if width > height:
                new_width = max_dim
                new_height = int(height * (max_dim / width))
            else:
                new_height = max_dim
                new_width = int(width * (max_dim / height))

            # Resize
            resized_img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

            # Save to a new temporary path to avoid overwriting original
            # We assume a 'processed' directory exists or we use the directory of the original file
            dir_name = os.path.dirname(path)
            file_name_parts = os.path.basename(path).rsplit(".", 1)
            ext = file_name_parts[1] if len(file_name_parts) > 1 else "jpg"

            # Use a deterministic but unique-ish name based on resize param to avoid collision
            # if run multiple times, or just unique.
            # actually for temporal workflow, unique per run is better.
            new_filename = f"resized_{uuid.uuid4().hex[:8]}.{ext}"
            new_path = os.path.join(dir_name, new_filename)

            # Preserve format if possible, otherwise map to common ones
            # If the original file does not have an extension, default to JPEG
            if img.format:
                format_to_save = img.format
            else:
                format_to_save = "JPEG"

            resized_img.save(new_path, format=format_to_save)
            print(
                f"Resized image from {width}x{height} to {new_width}x{new_height}. Saved to {new_path}"
            )
            return new_path

    except Exception as e:
        print(f"Failed to resize image {path}: {e}")
        # Fallback to original path if resize fails
        return path
