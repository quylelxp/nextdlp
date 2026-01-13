from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Optional, Any


QWEN_MODEL = "qwen3-vl:4b-dlp"
# QWEN_MODEL = "qwen3-vl:2b-instruct"
OLLAMA_SEED_NUMBER = 20260101
VERSION = "20260112-hackathon"
TEMPORAL_EXTERNAL_ADDRESS = "http://172.16.19.10:8080"


class FileGroupType(str, Enum):
    UNKNOWN = "UNKNOWN"
    TEXT = "TEXT"
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"
    AUDIO = "AUDIO"
    ARCHIVE = "ARCHIVE"


class ValidationStatus(str, Enum):
    VALIDATING = "VALIDATING"
    ALLOWED = "ALLOWED"
    BLOCKED = "BLOCKED"


@dataclass
class FileMetadata:
    file_path: str = ""
    name: str = ""
    size: int = 0
    group: str = FileGroupType.UNKNOWN.value
    extensions: list[str] = field(default_factory=list)
    mime_type: str = ""
    detection_score: float = 0.0
    detection_description: str = ""
    analysis: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class MetadataValidationInput:
    meta: FileMetadata
    allowed_extensions: list[str]


@dataclass
class ImageAnalysis:
    objects: Optional[list[str]] = None
    caption: Optional[str] = None
    juror_decision: Optional[dict[str, Any]] = None


@dataclass
class FileContent:
    raw_text: Optional[str] = None
    image_analysis: Optional[ImageAnalysis] = None


@dataclass
class JurorDecisionInput:
    path: str
    filename: str
    objects: list[str]
    caption: str
    organization_context: str
    blocked_rules: dict[str, list[str]]


@dataclass
class AudioJurorInput:
    transcript_path: str
    filename: str
    organization_context: str
    blocked_rules: dict[str, list[str]]


@dataclass
class TextJurorInput:
    content: str
    filename: str
    organization_context: str
    blocked_rules: dict[str, list[str]]


@dataclass
class ExtractedContent:
    content_path: str  # Path to extracted/original text file
    original_path: str  # Original uploaded file path
    format: str  # File format: "txt", "md", "pdf", "docx", etc.


@dataclass
class HotspotFilterInput:
    content_path: str
    blocked_rules: dict[str, list[str]]
    threshold: float = 0.65


@dataclass
class RegexFilterInput:
    content_path: str


@dataclass
class SimilarityCheckInput:
    labels: list[str]
    blocked_rules: list[str]
    threshold: float = 0.5


@dataclass
class DLPRequest:
    file_path: str
    organization_context: Optional[str] = None
    blocked_rules: Optional[dict[str, list[str]]] = None


@dataclass
class DLPResponse:
    status: str = ValidationStatus.BLOCKED.value
    score: float = 0.0
    reason: str = ""
    violations: list[str] = field(default_factory=list)
    file_metadata: Optional[FileMetadata] = None
    analysis: list[dict[str, Any]] = field(default_factory=list)
