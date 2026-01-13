import typing
from enum import Enum
from temporalio import activity

from .metadata.extract_metadata import extract_metadata
from .metadata.validate_metadata import validate_metadata
from .metadata.todo_validate_content import toto_validate_content as validate_content

from .image.classification import classify_image_type
from .image.object_detection import detect_objects
from .image.captioning import detailed_caption
from .image.juror_decision import image_juror_decision
from .image.utils import resize_image

from .audio.transcription import transcribe_audio
from .audio.juror_decision import audio_juror_decision

from .text.extract_content import extract_text_content
from .text.similarity import check_similarity
from .text.juror_decision import text_juror_decision
from .text.filter_hotspot import filter_hotspot
from .text.filter_regex import filter_regex

from .video.extract_content import extract_video_content


class DlpActivityName(str, Enum):
    # Workflow
    WORKFLOW = "workflow"

    # Generic
    METADATA_EXTRACTION = "metadata-extraction"
    METADATA_VALIDATION = "metadata-validation"
    TODO_VALIDATE_CONTENT = "todo-validate-content"

    # Image
    IMAGE_CLASSIFICATION = "image-classification"
    IMAGE_OBJECT_DETECTION = "image-object-detection"
    IMAGE_CAPTIONING = "image-captioning"
    IMAGE_JUROR_DECISION = "image-juror-decision"
    IMAGE_RESIZING = "image-resizing"

    # Audio
    AUDIO_TRANSCRIPTION = "audio-transcription"
    AUDIO_JUROR_DECISION = "audio-juror-decision"

    # Text
    TEXT_CONTENT_EXTRACTION = "text-content-extraction"
    TEXT_SIMILARITY = "text-similarity"
    TEXT_JUROR_DECISION = "text-juror-decision"
    TEXT_HOTSPOT_FILTER = "text-hotspot-filter"
    TEXT_REGEX_FILTER = "text-regex-filter"

    # Video
    VIDEO_CONTENT_EXTRACTION = "video-content-extraction"


class DlpActivity:
    def __init__(
        self, name: DlpActivityName, activity: typing.Optional[activity.defn] = None
    ):
        self.name = name
        self.activity = activity
        self.queue = f"dlp-{name.value}-queue"


dlpActivitiesRegistry: dict[DlpActivityName, DlpActivity] = {
    DlpActivityName.WORKFLOW: DlpActivity(DlpActivityName.WORKFLOW, None),
    DlpActivityName.METADATA_EXTRACTION: DlpActivity(
        DlpActivityName.METADATA_EXTRACTION, extract_metadata
    ),
    DlpActivityName.METADATA_VALIDATION: DlpActivity(
        DlpActivityName.METADATA_VALIDATION, validate_metadata
    ),
    DlpActivityName.TODO_VALIDATE_CONTENT: DlpActivity(
        DlpActivityName.TODO_VALIDATE_CONTENT, validate_content
    ),
    DlpActivityName.IMAGE_CLASSIFICATION: DlpActivity(
        DlpActivityName.IMAGE_CLASSIFICATION, classify_image_type
    ),
    DlpActivityName.IMAGE_OBJECT_DETECTION: DlpActivity(
        DlpActivityName.IMAGE_OBJECT_DETECTION, detect_objects
    ),
    DlpActivityName.IMAGE_CAPTIONING: DlpActivity(
        DlpActivityName.IMAGE_CAPTIONING, detailed_caption
    ),
    DlpActivityName.IMAGE_JUROR_DECISION: DlpActivity(
        DlpActivityName.IMAGE_JUROR_DECISION, image_juror_decision
    ),
    DlpActivityName.IMAGE_RESIZING: DlpActivity(
        DlpActivityName.IMAGE_RESIZING, resize_image
    ),
    DlpActivityName.AUDIO_TRANSCRIPTION: DlpActivity(
        DlpActivityName.AUDIO_TRANSCRIPTION, transcribe_audio
    ),
    DlpActivityName.AUDIO_JUROR_DECISION: DlpActivity(
        DlpActivityName.AUDIO_JUROR_DECISION, audio_juror_decision
    ),
    DlpActivityName.TEXT_CONTENT_EXTRACTION: DlpActivity(
        DlpActivityName.TEXT_CONTENT_EXTRACTION, extract_text_content
    ),
    DlpActivityName.TEXT_SIMILARITY: DlpActivity(
        DlpActivityName.TEXT_SIMILARITY, check_similarity
    ),
    DlpActivityName.TEXT_JUROR_DECISION: DlpActivity(
        DlpActivityName.TEXT_JUROR_DECISION, text_juror_decision
    ),
    DlpActivityName.TEXT_HOTSPOT_FILTER: DlpActivity(
        DlpActivityName.TEXT_HOTSPOT_FILTER, filter_hotspot
    ),
    DlpActivityName.TEXT_REGEX_FILTER: DlpActivity(
        DlpActivityName.TEXT_REGEX_FILTER, filter_regex
    ),
    DlpActivityName.VIDEO_CONTENT_EXTRACTION: DlpActivity(
        DlpActivityName.VIDEO_CONTENT_EXTRACTION, extract_video_content
    ),
}
