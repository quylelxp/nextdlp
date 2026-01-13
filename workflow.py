from datetime import timedelta
from temporalio import workflow
from workers.types import (
    DLPRequest,
    FileGroupType,
    DLPResponse,
    ValidationStatus,
    ImageAnalysis,
    FileMetadata,
    FileContent,
    JurorDecisionInput,
    AudioJurorInput,
    TextJurorInput,
    MetadataValidationInput,
    SimilarityCheckInput,
    ExtractedContent,
    HotspotFilterInput,
    RegexFilterInput,
    QWEN_MODEL,
    OLLAMA_SEED_NUMBER,
)

with workflow.unsafe.imports_passed_through():
    from workers.constants import DlpActivityName, dlpActivitiesRegistry
    from workers.metadata.extract_metadata import extract_metadata
    from workers.metadata.validate_metadata import validate_metadata
    from workers.metadata.todo_validate_content import (
        toto_validate_content as validate_content,
    )

    from workers.image.classification import classify_image_type
    from workers.image.object_detection import detect_objects
    from workers.image.captioning import detailed_caption
    from workers.image.juror_decision import image_juror_decision
    from workers.image.utils import resize_image

    import asyncio

    from workers.audio.transcription import transcribe_audio
    from workers.audio.juror_decision import audio_juror_decision

    from workers.text.extract_content import extract_text_content
    from workers.text.similarity import check_similarity
    from workers.text.juror_decision import text_juror_decision
    from workers.text.filter_hotspot import filter_hotspot
    from workers.text.filter_regex import filter_regex

    from workers.video.extract_content import extract_video_content


@workflow.defn
class FileValidationWorkflow:
    organization_context = "We are a global enterprise technology company providing secure communication and data management solutions. We handle confidential client information, intellectual property, and compliance records. Our primary goal is to prevent data leakage while maintaining efficient operational workflows."

    # If one of these rules is found in the input file, then we either need to continue checking it further
    # or decide to block it.
    blocked_rules = {
        # 1. PII & HR DATA
        "pii_and_hr": [
            "personally identifiable information (PII)",
            "national identity card or passport",
            "social security number (SSN) or tax ID",
            "medical record or patient file (HIPAA)",
            "employee background check or salary slip",
        ],
        # 2. FINANCIAL & PAYMENT DATA
        "financial_and_payment": [
            "credit card number (PCI-DSS)",
            "bank account routing number",
            "unreleased quarterly earnings statement",
            "merger and acquisition (M&A) deal",
            "invoice or purchase order",
            "financial transaction report",
            "bank statement",
        ],
        # 3. INTELLECTUAL PROPERTY
        "intellectual_property": [
            "proprietary source code or algorithm",
            "unreleased product roadmap",
            "confidential chemical formula or patent",
            "engineering blueprint or CAD file",
            "strategic business plan or trade secret",
        ],
        # 4. IT & CYBERSECURITY
        "it_and_cybersecurity": [
            "AWS secret key or API token",
            "private encryption key (PEM/SSH)",
            "network topology diagram",
            "database schema or SQL dump",
            "cybersecurity incident report",
            "internal system credentials",
        ],
        # 5. LEGAL & COMPLIANCE
        "legal_and_compliance": [
            "non-disclosure agreement (NDA)",
            "attorney-client privileged document",
            "executed contract or legal settlement",
            "compliance audit report",
        ],
        # 6. WORKPLACE CONDUCT & PHYSICAL SECURITY
        "conduct_and_physical": [
            "workplace harassment or discrimination",
            "explicit sexual content (NSFW)",
            "illegal drug use or distribution",
            "weapon possession or threat",
            "physical security badge or access code",
        ],
    }

    allowed_extensions = [
        "txt",
        "md",
        "pdf",
        "xlsx",
        "xls",
        "pptx",
        "ppt",
        "docx",
        "doc",
        "csv",
        "jpg",
        "jpeg",
        "png",
        "webp",
        "mp3",
        "wav",
        "flac",
        "m4a",
        "aac",
        "ogg",
    ]

    def __init__(self):
        self._current_progress: DLPResponse | None = None

    @workflow.query
    def get_progress(self) -> DLPResponse | None:
        return self._current_progress

    @workflow.run
    async def run(self, input: DLPRequest) -> DLPResponse:
        # Override configuration if provided in the request
        if input.organization_context:
            self.organization_context = input.organization_context
        if input.blocked_rules:
            self.blocked_rules = input.blocked_rules

        # Initialize progress
        self._current_progress = DLPResponse(
            status=ValidationStatus.VALIDATING.value,  # Default safe
            reason="Initializing...",
            analysis=[],
        )

        # Extract file metadata and do simple validation based on file metadata first
        self._current_progress.reason = "Extracting metadata..."
        file_metadata = await workflow.execute_activity(
            extract_metadata,
            input.file_path,
            start_to_close_timeout=timedelta(minutes=1),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.METADATA_EXTRACTION].queue}",
        )
        if isinstance(file_metadata, dict):
            # Filter keys to match FileMetadata fields only
            from dataclasses import fields

            valid_keys = {f.name for f in fields(FileMetadata)}
            filtered_meta = {k: v for k, v in file_metadata.items() if k in valid_keys}
            file_metadata = FileMetadata(**filtered_meta)

        if (
            not isinstance(file_metadata, FileMetadata)
            and type(file_metadata).__name__ != "FileMetadata"
        ):
            raise ValueError(
                f"Metadata is not a FileMetadata object, got {type(file_metadata)}"
            )

        # Update progress with metadata
        self._current_progress.file_metadata = file_metadata
        self._current_progress.reason = "Metadata extracted"
        self._current_progress = self._current_progress  # Force update

        self._current_progress.reason = "Validating file metadata..."
        validation_err: str = await workflow.execute_activity(
            validate_metadata,
            MetadataValidationInput(
                meta=file_metadata, allowed_extensions=self.allowed_extensions
            ),
            start_to_close_timeout=timedelta(minutes=1),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.METADATA_VALIDATION].queue}",
        )
        if validation_err:
            response = DLPResponse(
                status=ValidationStatus.BLOCKED,
                score=1.0,
                reason=validation_err,
                file_metadata=file_metadata,
                violations=["FILE_METADATA"],
            )
            self._current_progress = response
            return response

        # Determine specialized processing
        self._current_progress.reason = (
            f"Routing to {file_metadata.group} validation..."
        )
        self._current_progress = self._current_progress

        result_response = None
        match file_metadata.group:
            case FileGroupType.IMAGE:
                result_response = await self.validate_image(input, file_metadata)
            case FileGroupType.TEXT:
                result_response = await self.validate_text(input, file_metadata)
            case FileGroupType.VIDEO:
                result_response = await self.validate_video(input, file_metadata)
            case FileGroupType.AUDIO:
                result_response = await self.validate_audio(input, file_metadata)
            case FileGroupType.ARCHIVE:
                result_response = DLPResponse(
                    status=ValidationStatus.BLOCKED,
                    reason=f"Unsupported archive file yet",
                    file_metadata=file_metadata,
                )
            case _:
                result_response = DLPResponse(
                    status=ValidationStatus.BLOCKED,
                    reason=f"Unsupported or skeleton-only file type: {file_metadata.group}",
                    file_metadata=file_metadata,
                )

        self._current_progress = result_response
        return result_response

    async def validate_image(
        self, input: DLPRequest, file_metadata: FileMetadata
    ) -> DLPResponse:
        # Use current progress state if valid, else create new
        if self._current_progress:
            response = self._current_progress
        else:
            response = DLPResponse(
                status=ValidationStatus.BLOCKED, reason="", file_metadata=file_metadata
            )

        # Optimization: Resize source image for faster inference
        self._current_progress.reason = "Optimizing image size..."
        resized_path = await workflow.execute_activity(
            resize_image,
            input.file_path,
            start_to_close_timeout=timedelta(minutes=1),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.IMAGE_RESIZING].queue}",
        )

        # Use resized path for all subsequent image operations
        image_path_to_use = resized_path

        detected_objects = []
        detected_caption = ""

        # 1. Parallel Execution: Classify type & Detect objects
        self._current_progress.reason = "Analyzing image content (Scene + Objects)..."

        # We can run these in parallel to speed up
        clip_future = workflow.execute_activity(
            classify_image_type,
            image_path_to_use,
            start_to_close_timeout=timedelta(minutes=5),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.IMAGE_CLASSIFICATION].queue}",
        )

        florence_future = workflow.execute_activity(
            detect_objects,
            image_path_to_use,
            start_to_close_timeout=timedelta(minutes=5),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.IMAGE_OBJECT_DETECTION].queue}",
        )

        # Wait for both
        clip_result, florence_result = await asyncio.gather(
            clip_future, florence_future
        )

        # Process CLIP result
        response.analysis.append(
            {
                "source": "clip-ViT-B-32",
                "task": "image_classification",
                "result": {
                    "is_screenshot": clip_result.get("is_screenshot"),
                    "screenshot_score": clip_result.get("screenshot_score"),
                    "photo_score": clip_result.get("photo_score"),
                },
            }
        )

        # Process Florence result
        detected_labels = []
        if isinstance(florence_result, dict) and "labels" in florence_result:
            labels = florence_result["labels"]
            if isinstance(labels, list):
                detected_labels.extend(labels)
            elif isinstance(labels, str):
                detected_labels.append(labels)
        detected_labels = list(set(detected_labels))
        detected_objects = detected_labels

        response.analysis.append(
            {
                "source": "florence-2-large-ft",
                "task": "object_detection",
                "result": florence_result,
            }
        )

        # UPDATE STATE
        self._current_progress = response

        # 2. Conditional Captioning
        # If it's a screenshot OR no objects detected, we need a detailed caption
        if clip_result.get("is_screenshot") or not detected_objects:
            response.reason = "Generating detailed caption..."
            self._current_progress = response
            detected_caption = await self.get_image_caption(
                input, response, image_path_to_use
            )
        else:
            # Fast path: If it's a photo and we found objects, we might skip detailed captioning
            # But for better context for the Juror, let's keep it but maybe do it in parallel above?
            # For now, let's skip explicit captioning if we have good object detections on a photo,
            # OR run it if we really need it. The original code ran it conditionally.
            # Let's stick to original logic: if screenshot -> caption. If no objects -> caption.
            pass

        # If object labels detected and we don't have a caption, then we try quick filter by labels similarity check.
        if not detailed_caption and detected_objects:
            self._current_progress.reason = "Matching detected object labels..."
            flat_rules = [r for rules in self.blocked_rules.values() for r in rules]
            flat_rules.insert(0, "human")
            flat_rules.insert(0, "face")
            similarity_result = await workflow.execute_activity(
                check_similarity,
                SimilarityCheckInput(
                    labels=detected_objects, blocked_rules=flat_rules, threshold=0.55
                ),
                start_to_close_timeout=timedelta(minutes=2),
                task_queue=f"{dlpActivitiesRegistry[DlpActivityName.TEXT_SIMILARITY].queue}",
            )
            is_suspicious = similarity_result["is_suspicious"]
            sim_details = similarity_result
            response.analysis.append(
                {
                    "source": "all-MiniLM-L6-v2",
                    "task": "similarity_check",
                    "result": {
                        "is_suspicious": is_suspicious,
                        "matches": sim_details.get("matched_labels", []),
                        "max_score": sim_details.get("max_score", 0.0),
                    },
                }
            )

            # UPDATE STATE
            self._current_progress = response

            # Happy path, early exit on image without any detected blocked labels
            if not is_suspicious:
                response.status = ValidationStatus.ALLOWED.value
                response.reason = "No blocked labels detected"
                response.score = 1.0
                response.violated = []
                # UPDATE STATE FINAL
                self._current_progress = response
                return response

        # Otherwise, must send all contexts to the juror to decide.
        self._current_progress.reason = "Asking juror decision..."
        juror_decision = await workflow.execute_activity(
            image_juror_decision,
            JurorDecisionInput(
                path=image_path_to_use,
                filename=file_metadata.name,
                objects=detected_objects,
                caption=detected_caption,
                organization_context=self.organization_context,
                blocked_rules=self.blocked_rules,
            ),
            start_to_close_timeout=timedelta(minutes=10),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.IMAGE_JUROR_DECISION].queue}",
        )
        response.analysis.append(
            {
                "source": QWEN_MODEL,
                "task": "juror_decision",
                "result": juror_decision,
            }
        )
        response.status = (
            ValidationStatus.ALLOWED.value
            if juror_decision.get("allowed")
            else ValidationStatus.BLOCKED.value
        )
        response.score = juror_decision.get("score", 0)
        response.reason = juror_decision.get("reason", "No reason provided")
        response.violations = juror_decision.get("violations", [])

        # UPDATE STATE FINAL
        self._current_progress = response
        return response

    async def get_image_caption(
        self, input: DLPRequest, response: DLPResponse, image_path: str
    ) -> str:
        response.reason = "Generating detailed image caption..."
        self._current_progress = response

        target_caption = await workflow.execute_activity(
            detailed_caption,
            image_path,
            start_to_close_timeout=timedelta(minutes=5),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.IMAGE_CAPTIONING].queue}",
        )
        response.analysis.append(
            {
                "source": "florence-2-large-ft",
                "task": "image_captioning",
                "result": {
                    "caption": target_caption,
                },
            }
        )
        return target_caption

    async def detect_image_objects(
        self, input: DLPRequest, response: DLPResponse
    ) -> list[str]:
        response.reason = "Detecting objects in image..."
        self._current_progress = response

        florence_result = await workflow.execute_activity(
            detect_objects,
            input.file_path,
            start_to_close_timeout=timedelta(minutes=5),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.IMAGE_OBJECT_DETECTION].queue}",
        )
        detected_labels = []
        if isinstance(florence_result, dict) and "labels" in florence_result:
            labels = florence_result["labels"]
            if isinstance(labels, list):
                detected_labels.extend(labels)
            elif isinstance(labels, str):
                detected_labels.append(labels)
        detected_labels = list(set(detected_labels))
        response.analysis.append(
            {
                "source": "florence-2-large-ft",
                "task": "object_detection",
                "result": florence_result,
            }
        )
        return detected_labels

    async def validate_text(
        self, input: DLPRequest, file_metadata: FileMetadata
    ) -> DLPResponse:
        # Use current progress state if valid, else create new
        if self._current_progress:
            response = self._current_progress
        else:
            response = DLPResponse(
                status=ValidationStatus.VALIDATING,
                reason="",
                file_metadata=file_metadata,
            )

        # 1. Extract text content
        response.reason = "Extracting text content..."
        self._current_progress = response

        extracted_content = await workflow.execute_activity(
            extract_text_content,
            input.file_path,
            start_to_close_timeout=timedelta(minutes=2),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.TEXT_CONTENT_EXTRACTION].queue}",
        )

        response.analysis.append(
            {
                "source": (
                    "markitdown"
                    if extracted_content.format
                    in ["pdf", "docx", "pptx", "xls", "xlsx"]
                    else "native-io"
                ),
                "task": "text_content_extraction",
                "result": {
                    "format": extracted_content.format,
                    "content_path": extracted_content.content_path,
                },
            }
        )
        response.reason = "Text extracted. Checking for sensitive patterns..."
        self._current_progress = response

        # 2a. Run Semantic Regex Filter first (Fast Path)
        response.reason = "Running semantic regex filter..."
        self._current_progress = response

        regex_findings = await workflow.execute_activity(
            filter_regex,
            RegexFilterInput(content_path=extracted_content.content_path),
            start_to_close_timeout=timedelta(minutes=1),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.TEXT_REGEX_FILTER].queue}",
        )

        hotspot_text = ""
        hotspot_source = ""

        if regex_findings:
            response.reason = "Regex matches found. preparing analysis..."
            self._current_progress = response
            # High confidence matches found via regex
            hotspot_text = regex_findings
            hotspot_source = "regex-filter"
            response.reason = "Regex matches found, skipping semantic search..."

            response.analysis.append(
                {
                    "source": "regex-filter",
                    "task": "regex_filtering",
                    "result": {
                        "matches_found": True,
                        "snippet": regex_findings[:100] + "...",
                    },
                }
            )
        else:
            # 2b. Fallback to Semantic Hotspot Filter (Slow Path)
            response.reason = "No regex matches. Running semantic hotspot search..."
            self._current_progress = response
            hotspot_source = "nomic-embed-text"

            hotspot_text = await workflow.execute_activity(
                filter_hotspot,
                HotspotFilterInput(
                    content_path=extracted_content.content_path,
                    blocked_rules=self.blocked_rules,
                ),
                start_to_close_timeout=timedelta(minutes=3),
                task_queue=f"{dlpActivitiesRegistry[DlpActivityName.TEXT_HOTSPOT_FILTER].queue}",
            )

            response.analysis.append(
                {
                    "source": "nomic-embed-text",
                    "task": "hotspot_filtering",
                    "result": {
                        "hotspots_found": len(hotspot_text) > 0,
                        "hotspot_length": len(hotspot_text),
                    },
                }
            )

        self._current_progress = response

        # 3. Juror decision (only if hotspots found)
        if hotspot_text:
            response.reason = "Analyzing filtered content with LLM..."
            self._current_progress = response

            juror_decision = await workflow.execute_activity(
                text_juror_decision,
                TextJurorInput(
                    content=hotspot_text,
                    filename=file_metadata.name,
                    organization_context=self.organization_context,
                    blocked_rules=self.blocked_rules,
                ),
                start_to_close_timeout=timedelta(minutes=5),
                task_queue=f"{dlpActivitiesRegistry[DlpActivityName.TEXT_JUROR_DECISION].queue}",
            )

            response.analysis.append(
                {
                    "source": QWEN_MODEL,
                    "task": "juror_decision",
                    "result": juror_decision,
                }
            )
            response.status = (
                ValidationStatus.ALLOWED.value
                if juror_decision.get("allowed")
                else ValidationStatus.BLOCKED.value
            )
            response.score = juror_decision.get("score", 0)
            response.reason = juror_decision.get("reason", "No reason provided")
            response.violations = juror_decision.get("violations", [])
        else:
            # No hotspots detected = SAFE
            response.status = ValidationStatus.ALLOWED.value
            response.score = 1.0
            response.reason = "No security hotspots detected in content"
            response.violations = []

        # UPDATE STATE FINAL
        self._current_progress = response
        return response

    async def validate_video(
        self, input: DLPRequest, file_metadata: FileMetadata
    ) -> dict:
        file_content = await workflow.execute_activity(
            extract_video_content,
            input.file_path,
            start_to_close_timeout=timedelta(minutes=1),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.VIDEO_CONTENT_EXTRACTION].queue}",
        )
        result_dict = await workflow.execute_activity(
            validate_content,
            file_content,
            start_to_close_timeout=timedelta(minutes=1),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.TODO_VALIDATE_CONTENT].queue}",
        )
        if not isinstance(result_dict, dict):
            from dataclasses import asdict

            result_dict = asdict(result_dict)

        return result_dict

    async def validate_audio(
        self, input: DLPRequest, file_metadata: FileMetadata
    ) -> DLPResponse:
        # Use current progress state if valid, else create new
        if self._current_progress:
            response = self._current_progress
        else:
            response = DLPResponse(
                status=ValidationStatus.VALIDATING,
                reason="",
                file_metadata=file_metadata,
            )

        # 1. Transcribe audio
        response.reason = "Transcribing audio..."
        self._current_progress = response

        transcript_path = await workflow.execute_activity(
            transcribe_audio,
            input.file_path,
            start_to_close_timeout=timedelta(minutes=10),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.AUDIO_TRANSCRIPTION].queue}",
        )

        response.analysis.append(
            {
                "source": "mlx-whisper",
                "task": "audio_transcription",
                "result": {"transcript_path": transcript_path},
            }
        )
        response.reason = "Transcription complete. Analyzing content..."
        self._current_progress = response

        # 2. Juror Decision (Text-only)
        response.reason = "Analyzing audio content with LLM..."
        self._current_progress = response

        juror_decision = await workflow.execute_activity(
            audio_juror_decision,
            AudioJurorInput(
                transcript_path=transcript_path,
                filename=file_metadata.name,
                organization_context=self.organization_context,
                blocked_rules=self.blocked_rules,
            ),
            start_to_close_timeout=timedelta(minutes=5),
            task_queue=f"{dlpActivitiesRegistry[DlpActivityName.AUDIO_JUROR_DECISION].queue}",
        )

        response.analysis.append(
            {
                "source": QWEN_MODEL,
                "task": "juror_decision_audio",
                "result": juror_decision,
            }
        )

        response.status = (
            ValidationStatus.ALLOWED.value
            if juror_decision.get("allowed")
            else ValidationStatus.BLOCKED.value
        )
        response.score = juror_decision.get("score", 0)
        response.reason = juror_decision.get("reason", "No reason provided")
        response.violations = juror_decision.get("violations", [])

        self._current_progress = response
        return response
