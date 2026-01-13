import os
import mlx_whisper
import mlx.core as mx
from temporalio import activity


def format_timestamp(seconds: float) -> str:
    """Converts seconds to HH:MM:SS.mmm format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds_rem = seconds % 60
    # Match user's requested format: [00:04.240 --> 00:15.240]
    return f"{minutes:02d}:{seconds_rem:06.3f}"


@activity.defn
async def transcribe_audio(path: str) -> str:
    """
    Transcribes audio file to text using MLX Whisper with sentence-level timestamps.
    Returns the path to the text file containing the timestamped transcript.
    """
    model_name = "mlx-community/whisper-large-v3-turbo"
    activity.logger.info(f"Transcribing audio file: {path} using {model_name}")
    try:
        # Transcribe using mlx_whisper
        # path_or_hf_repo is passed as string; mlx_whisper uses its internal cache
        result = mlx_whisper.transcribe(path, path_or_hf_repo=model_name, verbose=False)

        segments = result.get("segments", [])
        timestamped_lines = []

        for segment in segments:
            text = segment["text"].strip()
            if text == "":
                continue
            start = format_timestamp(segment["start"])
            end = format_timestamp(segment["end"])
            timestamped_lines.append(f"[{start} --> {end}]  {text}")

        full_transcript = "\n".join(timestamped_lines)

        # Save to file
        output_path = f"{path}.txt"
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(full_transcript)

        activity.logger.info(f"Transcription complete. Saved to {output_path}")
        return output_path

    except Exception as e:
        activity.logger.error(f"Transcription failed: {str(e)}")
        raise e
