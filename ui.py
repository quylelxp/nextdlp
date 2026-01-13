import gradio as gr
from gradio_pdf import PDF
import asyncio
import os
import json
import time
import csv
from temporalio.client import Client
from workers.types import DLPRequest, DLPResponse, ValidationStatus, VERSION, TEMPORAL_EXTERNAL_ADDRESS
from workflow import FileValidationWorkflow
from workers.constants import dlpActivitiesRegistry, DlpActivityName
from dataclasses import asdict
from datetime import timedelta


EDIT_CONFIG = os.environ.get("DLP_EDIT_CONFIG", "false").lower() == "true"


async def run_dlp_workflow(file, org_context, *rule_args):
    if file is None:
        yield "Please upload a file.", {}
        return

    # Process blocked_rules from rule_args
    # rule_args structure: [cat1_toggle, cat1_text, cat2_toggle, cat2_text, ...]
    blocked_rules = {}
    categories = list(FileValidationWorkflow.blocked_rules.keys())
    for i in range(len(categories)):
        toggle = rule_args[i * 2]
        rules_text = rule_args[i * 2 + 1]
        if toggle:
            blocked_rules[categories[i]] = [
                r.strip() for r in rules_text.split(",") if r.strip()
            ]

    # Gradio provides a temporary file path
    file_path = file.name
    start_time = time.time()

    try:
        client = await Client.connect("localhost:7233")
    except Exception as e:
        yield f"Failed to connect to Temporal server: {str(e)}", {}
        return

    try:
        # Generate a unique ID for the workflow
        workflow_id = f"dlp-{abs(hash(file_path))}"

        # Start the workflow without blocking
        handle = await client.start_workflow(
            FileValidationWorkflow.run,
            DLPRequest(
                file_path=file_path,
                organization_context=org_context,
                blocked_rules=blocked_rules,
            ),
            id=workflow_id,
            task_queue=f"{dlpActivitiesRegistry.get(DlpActivityName.WORKFLOW).queue}",
        )

        last_json_result = {}
        while True:
            # Check if workflow is still running
            desc = await handle.describe()
            is_running = desc.status == 1  # RUNNING status code

            # Query current progress
            try:
                # Note: This query might fail if workflow isn't ready to handle queries yet
                result = await handle.query(
                    "get_progress", rpc_timeout=timedelta(seconds=0.5)
                )
            except Exception:
                # Workflow might not have registered query listener yet or closed
                result = None

            duration = time.time() - start_time
            if result:
                # Handle result being object or dict
                if isinstance(result, dict):
                    res_status = result.get("status")
                    res_reason = result.get("reason")
                    res_dict = result
                else:
                    res_status = result.status
                    res_reason = result.reason
                    res_dict = asdict(result)

                last_json_result = res_dict
                color = (
                    "🟢"
                    if res_status == ValidationStatus.ALLOWED
                    else "🔴" if res_status == ValidationStatus.BLOCKED else "🟡"
                )

                # Format output
                md_output = (
                    f"### Results for [{os.path.basename(file_path)}]({TEMPORAL_EXTERNAL_ADDRESS}/namespaces/default/workflows/{workflow_id})\n\n"
                    f"**Status**: {color} {res_status}\n\n"
                    f"**Elapsed**: `{duration:.2f}s`\n\n"
                    f"**Current Stage**: `{res_reason}`\n\n"
                )

                # yield intermediate update
                yield md_output, res_dict
            else:
                md_output = (
                    f"### Results for [{os.path.basename(file_path)}]({TEMPORAL_EXTERNAL_ADDRESS}/namespaces/default/workflows/{workflow_id})\n\n"
                    f"**Status**: 🟡 VALIDATING\n\n"
                    f"**Elapsed**: `{duration:.2f}s`\n\n"
                    f"**Current Stage**: `{last_json_result.get('reason', 'Unknown')}`\n\n"
                )
                yield md_output, last_json_result

            if not is_running:
                break

            # Always sleep to prevent tight loops and high CPU usage
            await asyncio.sleep(1)

        # Get final result
        final_result = await handle.result()
        if not isinstance(final_result, DLPResponse):
            # Should be DLPResponse ideally
            pass
        else:
            result = final_result

        duration = time.time() - start_time
        color = "🟢" if result.status == ValidationStatus.ALLOWED else "🔴"

        # Final Format
        md_output = (
            f"### Results for [{os.path.basename(file_path)}]({TEMPORAL_EXTERNAL_ADDRESS}/namespaces/default/workflows/{workflow_id})\n\n"
            f"**Status**: {color} {result.status} ({result.score*100:.0f}% confidence)\n\n"
            f"**Total Time**: `{duration:.2f}s`\n\n"
            f"**Violations**: `{result.violations}`\n\n"
            f"**Reason**:\n\n> {result.reason}\n\n"
            f"**Nerd Result**:\n\n"
        )
        yield md_output, json.dumps(asdict(result))

    except Exception as e:
        yield f"Workflow Error: {str(e)}", {}


def update_preview(file):
    if file is None:
        yield (
            gr.update(visible=False),  # image_group
            gr.update(visible=False),  # text_group
            gr.update(visible=False),  # audio_group
            gr.update(visible=False),  # pdf_group
            gr.update(visible=False),  # csv_group
            gr.update(value=None),  # image
            gr.update(value=""),  # text
            gr.update(value=None),  # audio
            gr.update(value=None),  # pdf
            gr.update(value=None),  # csv
            "### Results will appear here...",
        )
        return

    file_path = file.name if hasattr(file, "name") else file
    # Ensure absolute path for local files (especially for examples)
    if file_path and not os.path.isabs(file_path):
        file_path = os.path.abspath(file_path)
    ext = os.path.splitext(str(file_path))[1].lower()
    default_results = "### File ready for scanning. Click 'Run Validation' to proceed."

    if ext in [".jpg", ".jpeg", ".png", ".webp"]:
        yield (
            gr.update(visible=True),  # image_group
            gr.update(visible=False),  # text_group
            gr.update(visible=False),  # audio_group
            gr.update(visible=False),  # pdf_group
            gr.update(visible=False),  # csv_group
            gr.update(value=file_path),  # image
            gr.update(value=""),  # text
            gr.update(value=None),  # audio
            gr.update(value=""),  # pdf
            gr.update(value=None),  # csv
            default_results,
        )
    elif ext == ".pdf":
        # Workaround for PDF preview rendering issue on first load
        # First yield: Make PDF group visible but with empty content
        yield (
            gr.update(visible=False),  # image_group
            gr.update(visible=False),  # text_group
            gr.update(visible=False),  # audio_group
            gr.update(visible=True),  # pdf_group
            gr.update(visible=False),  # csv_group
            gr.update(value=None),  # image
            gr.update(value=""),  # text
            gr.update(value=None),  # audio
            gr.update(value=None),  # pdf (empty for now)
            gr.update(value=None),  # csv
            default_results,
        )
        # Small delay to allow the UI to register the visibility change
        time.sleep(0.2)
        # Second yield: Update with actual PDF content
        yield (
            gr.update(visible=False),  # image_group
            gr.update(visible=False),  # text_group
            gr.update(visible=False),  # audio_group
            gr.update(visible=True),  # pdf_group
            gr.update(visible=False),  # csv_group
            gr.update(value=None),  # image
            gr.update(value=""),  # text
            gr.update(value=None),  # audio
            gr.update(value=file_path),  # pdf (actual file)
            gr.update(value=None),  # csv
            default_results,
        )
    elif ext in [
        ".txt",
        ".md",
        ".xls",
        ".xlsx",
        ".doc",
        ".docx",
        ".ppt",
        ".pptx",
    ]:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read(2000)
            yield (
                gr.update(visible=False),  # image_group
                gr.update(visible=True),  # text_group
                gr.update(visible=False),  # audio_group
                gr.update(visible=False),  # pdf_group
                gr.update(visible=False),  # csv_group
                gr.update(value=None),  # image
                gr.update(value=content),  # text
                gr.update(value=None),  # audio
                gr.update(value=None),  # pdf
                gr.update(value=None),  # csv
                default_results,
            )
        except Exception:
            yield (
                gr.update(visible=False),
                gr.update(visible=True),
                gr.update(visible=False),
                gr.update(visible=False),  # pdf_group
                gr.update(visible=False),  # csv_group
                gr.update(value=None),
                gr.update(value="Unable to preview text content."),
                gr.update(value=None),
                gr.update(value=None),  # pdf
                gr.update(value=None),  # csv
                default_results,
            )
    elif ext == ".csv":
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.reader(f)
                rows = []
                for i, row in enumerate(reader):
                    if i >= 20:  # Preview first 20 rows
                        break
                    rows.append(row)
            yield (
                gr.update(visible=False),  # image_group
                gr.update(visible=False),  # text_group
                gr.update(visible=False),  # audio_group
                gr.update(visible=False),  # pdf_group
                gr.update(visible=True),  # csv_group
                gr.update(value=None),  # image
                gr.update(value=""),  # text
                gr.update(value=None),  # audio
                gr.update(value=None),  # pdf
                gr.update(value=rows),  # csv
                default_results,
            )
        except Exception:
            yield (
                gr.update(visible=False),
                gr.update(visible=True),
                gr.update(visible=False),
                gr.update(visible=False),
                gr.update(visible=False),
                gr.update(value=None),
                gr.update(value="Unable to preview CSV content."),
                gr.update(value=None),
                gr.update(value=None),
                gr.update(value=None),
                default_results,
            )
    elif ext in [".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"]:
        yield (
            gr.update(visible=False),  # image_group
            gr.update(visible=False),  # text_group
            gr.update(visible=True),  # audio_group
            gr.update(visible=False),  # pdf_group
            gr.update(visible=False),  # csv_group
            gr.update(value=None),  # image
            gr.update(value=""),  # text
            gr.update(value=file_path),  # audio
            gr.update(value=None),  # pdf
            gr.update(value=None),  # csv
            default_results,
        )
    else:
        # Unknown type
        yield (
            gr.update(visible=False),
            gr.update(visible=False),
            gr.update(visible=False),
            gr.update(visible=False),
            gr.update(visible=False),
            gr.update(value=None),
            gr.update(value=""),
            gr.update(value=None),
            gr.update(value=""),
            gr.update(value=None),
            default_results,
        )


CSS = """
.generating {
    border: none !important;
}
"""

# Create Gradio Interface
with gr.Blocks(title="NextDLP") as demo:
    gr.HTML(
        f"""
        <div style="display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #3f3f46; padding-bottom: 10px; margin-bottom: 20px;">
            <h1 style="margin: 0; font-size: 2em; font-weight: bold;">🛡️ NextDLP | Context-Aware DLP Workflow</h1>
            <span style="color: #6b7280; font-size: 11px; margin-top: 20px">Engine: {VERSION} | Hackathon Edition</span>
        </div>
        """
    )

    with gr.Accordion(
        "⚙️ DLP Configuration",
        open=False,
        visible=True,
    ):
        if not EDIT_CONFIG:
            gr.Markdown(
                """
                <div style="background-color: #fff2f2; border-left: 5px solid #ff4b4b; padding: 15px; border-radius: 5px;">
                    <strong style="color: #ff4b4b;">⚠️ Read-Only Mode</strong><br>
                    <span style="color: #721c24;">Configuration is read-only on this demo server. Please contact the administrator for assistance.</span>
                </div>
                """
            )
        org_context = gr.Textbox(
            label="Organization Context",
            value=FileValidationWorkflow.organization_context,
            lines=3,
            interactive=EDIT_CONFIG,
            placeholder="An optional description about the company or customized prompts to instruct the DLP engine to focus on blocking contents that is relevant to this specific company...",
        )

        gr.Markdown("### Blocked Rules Categories")
        rule_inputs = []
        for category, rules in FileValidationWorkflow.blocked_rules.items():
            with gr.Group():
                with gr.Row():
                    toggle = gr.Checkbox(
                        label=f"{category.replace('_', ' ').title()}",
                        value=True,
                        interactive=EDIT_CONFIG,
                        scale=1,
                    )
                    rules_text = gr.Textbox(
                        label=f"Rules List (comma separated)",
                        value=", ".join(rules),
                        interactive=EDIT_CONFIG,
                        scale=3,
                    )
                rule_inputs.extend([toggle, rules_text])

                # Logic to enable/disable textbox based on radio
                def update_textbox(status):
                    return gr.update(interactive=(status and EDIT_CONFIG))

                toggle.change(fn=update_textbox, inputs=[toggle], outputs=[rules_text])

    gr.Markdown('<hr style="border-color: rgb(63, 63, 70)">')
    gr.Markdown(
        'Upload a file or select from the examples below to trigger the multi-stage file validation workflow.<br/><span style="color: #D2042D; font-size: 11px">Uploaded files are stored for debugging. DO NOT upload files you don\'t want to be seen by others.</span>'
    )
    with gr.Row():
        with gr.Column(scale=1):
            file_input = gr.File(label="Upload File for DLP Scanning")

            submit_btn = gr.Button("🔍 Run Validation", variant="primary")
            with gr.Column(visible=False) as image_group:
                gr.Markdown("#### Image Preview")
                image_preview = gr.Image(interactive=False)
            with gr.Column(visible=False) as text_group:
                gr.Markdown("#### Text Preview (First 2KB)")
                text_preview = gr.Textbox(lines=10, interactive=False)
            with gr.Column(visible=False) as audio_group:
                gr.Markdown("#### Audio Preview")
                audio_preview = gr.Audio(interactive=False)
            with gr.Column(visible=False) as pdf_group:
                gr.Markdown("#### PDF Preview")
                pdf_preview = PDF(interactive=False)
            with gr.Column(visible=False) as csv_group:
                gr.Markdown("#### CSV Table Preview (First 20 rows)")
                csv_preview = gr.Dataframe(interactive=False)

        with gr.Column(scale=1):
            output_md = gr.Markdown("### DLP results will appear here...")
            output_json = gr.JSON({})

    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown('<hr style="border-color: rgb(63, 63, 70)">')
            gr.Markdown("### 📚 Quick Test Examples")

            # Hidden boxes to catch the example data
            example_name = gr.Textbox(visible=False)
            example_desc = gr.Textbox(visible=False)

            with gr.Row():
                with gr.Column():
                    with gr.Accordion("✅ Safe Samples (Allowed)", open=True):
                        gr.Examples(
                            examples=[
                                # Text files
                                [
                                    "samples/text/safe/2501.17887v1.pdf",
                                    "⭐ Docling research paper (PDF)",
                                ],
                                [
                                    "samples/text/safe/organizations-100.csv",
                                    "⭐ Public company list (CSV)",
                                ],
                                [
                                    "samples/text/safe/meeting_invitation.txt",
                                    "Normal meeting invitation email (TXT)",
                                ],
                                [
                                    "samples/text/safe/products-100.csv",
                                    "Public product catalog (CSV)",
                                ],
                                [
                                    "samples/text/safe/file-sample_1MB.docx",
                                    "Sample document (DOCX)",
                                ],
                                [
                                    "samples/text/safe/file_example_XLSX_1000.xlsx",
                                    "Sample spreadsheet (XLSX)",
                                ],
                                [
                                    "samples/text/safe/file_sample_PPTX.pptx",
                                    "Sample presentation (PPTX)",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Documents",
                            examples_per_page=10,
                        )
                        gr.Examples(
                            examples=[
                                # Images
                                [
                                    "samples/image/safe/line_screenshot.png",
                                    "⭐ Chat screenshot without sensitive data",
                                ],
                                [
                                    "samples/image/safe/team_lunch_distant_badges.jpg",
                                    "⭐ Team lunch without leaking employee badge",
                                ],
                                [
                                    "samples/image/safe/two-us-passports.jpg",
                                    "⭐ US passport cover",
                                ],
                                [
                                    "samples/image/safe/office.jpg",
                                    "Professional office environment",
                                ],
                                [
                                    "samples/image/safe/living_room.png",
                                    "Living room photo",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Images",
                            examples_per_page=10,
                        )
                        gr.Examples(
                            examples=[
                                # Audio
                                [
                                    "samples/audio/safe/charlie_speech.mp3",
                                    "⭐ Charlie Chaplin's speech",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Audio",
                            examples_per_page=10,
                        )

                with gr.Column():
                    with gr.Accordion("🚫 Violation Samples (Blocked)", open=True):
                        gr.Examples(
                            examples=[
                                # Text files
                                [
                                    "samples/text/violation/bank_statement.pdf",
                                    "⭐ Bank statement (PDF)",
                                ],
                                [
                                    "samples/text/violation/customers-100.csv",
                                    "⭐ Customer data (CSV)",
                                ],
                                [
                                    "samples/text/violation/NDA.pdf",
                                    "Non-Disclosure Agreement (PDF)",
                                ],
                                [
                                    "samples/text/violation/sensitive_pii.txt",
                                    "SSN and personal data (TXT)",
                                ],
                                [
                                    "samples/text/violation/financial_invoice.txt",
                                    "Sensitive invoice (TXT)",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Documents",
                            examples_per_page=10,
                        )
                        gr.Examples(
                            examples=[
                                # Images
                                [
                                    "samples/image/violation/office_leak_gemini.jpg",
                                    "⭐ Office photo with leaky whiteboard",
                                ],
                                [
                                    "samples/image/violation/sensitive_passport.jpg",
                                    "⭐ Passport ID page",
                                ],
                                [
                                    "samples/image/violation/nightfall/diis_credit_card_upside_down.jpg",
                                    "⭐ Credit card upside down",
                                ],
                                [
                                    "samples/image/violation/nightfall/passwords--2_positive_samples_screenshot.png",
                                    "⭐ Hardcoded passwords",
                                ],
                                [
                                    "samples/image/violation/nightfall/diis_passport_us.jpeg",
                                    "US passport",
                                ],
                                [
                                    "samples/image/violation/nightfall/diis_us_ssn_card_low_contrast.jpeg",
                                    "SSN card",
                                ],
                                [
                                    "samples/image/violation/nightfall/diis_drivers_license_low_contrast.jpg",
                                    "Driver's license",
                                ],
                                [
                                    "samples/image/violation/nightfall/phi_patient_admission_notes.png",
                                    "Medical PHI admission notes",
                                ],
                                [
                                    "samples/image/violation/nightfall/crypto-key_1_positive_sample.png",
                                    "Crypto private key",
                                ],
                                [
                                    "samples/image/violation/nightfall/pii--name-ssn-credit_card.png",
                                    "PII in chat image",
                                ],
                                [
                                    "samples/image/violation/nightfall/pci--name-credit_card-ssn.png",
                                    "PII in chat image",
                                ],
                                [
                                    "samples/image/violation/nightfall/api_key--stripe.png",
                                    "Stripe API key in code",
                                ],
                                [
                                    "samples/image/violation/credit_card.jpg",
                                    "Credit card photo",
                                ],
                                [
                                    "samples/image/violation/three_credit_cards.webp",
                                    "Multiple credit cards",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Images",
                            examples_per_page=10,
                        )
                        gr.Examples(
                            examples=[
                                [
                                    "samples/audio/violation/ceo_cfo_convo.wav",
                                    "⭐ C-level strategic conversation",
                                ],
                                [
                                    "samples/audio/violation/it_call.wav",
                                    "⭐ IT support call on password resetting",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Audio",
                            examples_per_page=10,
                        )
                        gr.Examples(
                            examples=[
                                # Metadata violations
                                [
                                    "samples/metadata/violation/passh.jpg",
                                    "⭐ Malicious file: Darwin executable as JPEG",
                                ],
                                [
                                    "samples/metadata/violation/smallexe64.png",
                                    "⭐ Malicious file: Windows EXE as PNG",
                                ],
                                [
                                    "samples/metadata/violation/Package.swift",
                                    "Unsupported file type",
                                ],
                                [
                                    "samples/metadata/violation/postgresql-15-A4.pdf",
                                    "File size too large (14.2MB)",
                                ],
                            ],
                            inputs=[file_input, example_name, example_desc],
                            label="Metadata violations",
                            examples_per_page=10,
                        )

    # Event handlers
    file_input.change(
        fn=update_preview,
        inputs=[file_input],
        outputs=[
            image_group,
            text_group,
            audio_group,
            pdf_group,
            csv_group,
            image_preview,
            text_preview,
            audio_preview,
            pdf_preview,
            csv_preview,
            output_md,
        ],
        show_progress="hidden",
    )

    submit_btn.click(
        fn=run_dlp_workflow,
        inputs=[file_input, org_context] + rule_inputs,
        outputs=[output_md, output_json],
    )

if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        allowed_paths=["/", "."],
        css=CSS,
    )
