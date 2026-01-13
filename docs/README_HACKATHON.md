# 🛡️ NextDLP | Context-Aware AI-Reasoning Data Loss Prevention Engine
> Submitted by: Q (quy.le@leapxpert.com)

This repository is the Hackathon demonstration of NextDLP, where we've built a new Data Loss Prevention (DLP) engine that actually **understands the context and content of the data to make decisions**.  
It is powered by the advancement of AI-reasoning in local-first multimodal language models and Temporal's reliable distributed orchestration.

You can test the demo on this server: [http://172.16.19.10:7860/](http://172.16.19.10:7860/) or view the demo video at [assets/nextdlp_260113.mp4](assets/nextdlp_260113.mp4):  

<video controls width="600">
    <source src="assets/nextdlp_260113.mp4" type="video/mp4">
    Your browser does not support the video tag.
</video>
<div style="text-align: center; color: #AAA; font-size: 0.81rem">NextDLP demo video</div>

> The full demo system (Temporal, local LLM inferences, workers and UI) is running on a single MacMini M2 (2023) machine with 16GB RAM and 4 performance CPU cores.  
It's not production-ready but it's enough to demonstrate the concept.


## 1. Context

Traditional DLP has many limitations. For a long time, the only solution is to rely on rigid, regex-based engines that are blind to context and content nuances.

*   **Context Blindness**: Traditional engines flag a public support email in a footer just like a private customer email in a database dump. This leads to alert fatigue, where a valid alert is buried under mountains of false positives.  
    => Customers either disable DLP or just ignore the alerts entirely.
*   **Media Blindspots**: They completely ignore rich media. A C-level executive discussing an unreleased merger on a recorded Zoom call? Missed. A screenshot of a password or API key? Missed.
*   **Resource Hog**: Traditional JVM-based content extraction is memory-intensive and prone to resource exhaustion (100% CPU or OOM crashes) on large files or recursive regex, making them unreliable at scale.
*   **Hard to configure with good coverage**: Traditional DLP engines are often complex to configure and maintain (regex), with limited customization options. It's very hard if not impossible to cover every scenario.

**NextDLP is here to change the game.**  
By combining Temporal's robust orchestration with Local-First Multimodal (Small) Language Models, we move from simple pattern matching to **true semantic reasoning**.

| Feature | Traditional DLP | NextDLP |
| :--- | :--- | :--- |
| **Detection Method** | Regex / Keyword Matching | **Semantic Analysis + AI Reasoning** |
| **Context Awareness** | None (Blind) | **Full Intent Understanding** |
| **Rich Media** | Text Only | **Native Text, Image, Audio Supported. <br>Easy to extend for more file types like Video or Archive.** |
| **Data Privacy** | **100% Local** | **100% Local (Zero Egress)** |
| **Reliability** | Monolithic / Crash prone | **Distributed / Fault-Tolerant (Temporal)** |
| **User Experience** | Define HOW to block | **Define WHAT to block.<br> Declarative and easier to use.** |

---

## 2. The Solution: Innovation & Business Value

NextDLP is built upon a set of Temporal activities then combined into a flexible workflow suitable for validation of each file type. Technical details are in Section 3, but in summary, the validation workflow can be grouped into 4 main stages:
```mermaid
graph LR
    A[Metadata & Dynamic Routing] --> B[Intelligence Extraction];
    B --> C[Semantic Filtering];
    C -->D[AI Reasoning];
```
<div style="text-align: center; color: #AAA; font-size: 0.81rem">Figure 2.1: Temporal validation workflow main stages</div>

1. Metadata & Dynamic Routing: True file metadata is extracted and validated, then tasks are dynamically routed to specialized workers depending on the file type.
2. Intelligent Extraction: The file content is extracted and/or enriched with context.
3. Semantic Filtering: Use embeddings to quickly find the similarity between the extracted vectors and the pre-defined DLP rules. Depending on the strategy, we can either return early here or continue to the next stage.
4. Juror Decision (AI Reasoning): When the result from the previous stages is still under suspicion, a specialized prompt is constructed from all the extracted context and content from previous stages.  
   The prompt is then sent to the DLP-focused multimodal LLM for a final verdict.

This combination of Temporal workflow and AI reasoning creates a robust and reliable DLP engine, which brings many advantages over traditional DLP engines, highlighted below.

#### Context-Aware Engine
NextDLP understands the true *intent* and *exposure*:
* **Actionable Exposure**: It understands a photo of a closed passport cover is safe to share, while the ID page of a passport is a violation. A mention about the password is safe, while the actual password reveal is a violation.

  | ![Passport Safe](assets/passport_safe.png)                   | ![Passport Violation](assets/passport_violation.png)         |
  | ------------------------------------------------------------ | ------------------------------------------------------------ |
  | <span style="color: #AAA; font-size: 0.81rem">Figure 2.2: A photo of passport cover that doesn't leak any sensitive information is SAFE</span> | <span style="color: #AAA; font-size: 0.81rem">Figure 2.3: A photo of passport ID page that leaks PII is definetly a VIOLATION.</span> |

* **Public vs. Private**: It knows that `contact@company.com` in a public document is safe, but the emails in a `customers.csv` are a violation.

* **Nuanced Speech**: It distinguishes a metaphor poem about "death" is safe, while workplace harassment involving a death threat is a conduct violation.

* **Expandable Context**: It's easy to add more contexts for advanced analysis later.  
  For example: Traditional DLP will miss the standalone `quickBrownFox123` message below, but NextDLP will understand it's a violation if we also include the prior messages in the conversation (context) like this:
  ![Password Context](assets/pwd_context.png)

  <div style="text-align: center; color: #AAA; font-size: 0.81rem">Figure 2.3: Conversational context in password violation detection</div>

#### Multi-Modal Protection
We don't just read text. We also see and hear:
*   **Text**: Analyze and understand any text contents, be it plaintext, office documents or PDFs.
*   **Audio**: Transcribes and analyzes audio files to catch verbal violations.
*   **Vision**: Detects objects, reads text within images, and uses captioning to fully understand and make decisions on image context.
*   *(Roadmap)*: Video and Archive support in active development.

#### Privacy-First Architecture
NextDLP currently runs entirely locally on a modest MacMini M2 instance with 16GB of RAM.   
By leveraging optimized SLMs (like Qwen3-VL via Ollama), file data **never leaves our infrastructure**. We get the power of AI reasoning without the privacy risk of sending data to any other providers.

#### Reliability & Efficiency
Built on Temporal, NextDLP converts fragile, monolithic scanning into resilient, distributed workflows.
*   **Crash resistant**: Large file processing is broken down into small, stateless activities which are crash-resistant.  
    Each activity is free to use the best technologies available for the task, so it's not only fast and accurate but also resource-efficient. A prime example here is the use of Google's Magika; it enables super-fast file metadata extraction with predictable memory (constant) usage regardless of the input file size.
*   **Smart Retries**: Temporal automatic backoff retries and crash resilience ensure the DLP reliability.  
*   **Scalability**: Scale workers can be scaled horizontally to handle any production workload.

#### Customer-Oriented DLP

With a more reliable and smarter DLP we present these benefits to the end customers:

- **Easy to use**: Users can define WHAT they want to block, not HOW to do it, finally. 
  For example: Just define `password or harcoded credentials` to block password sharing then it's done. Any passwords, API keys, hardcoded credentials, secrets, tokens can be detected and blocked. No more complicated and unreliable regexes.
  Also, it's easier to configure these blocking rules as categorized groups.
- **Sleep better at night**: Our customer admins can be confident when a violation is alerted, it's indeed a violation. We also guarantee more coverage since we can support more file types now.
- **Privacy-first**: We don't send any data to any third party providers. 


---

## 3. Technical Architecture

> This section is technically heavy.  
> Recommended to read ONLY if you want to know how this works under the hood.

#### Core Technologies
*   **Orchestration**: [Temporal.io](https://temporal.io/) as workflow backbone.
*   **Metadata**: [Magika](https://github.com/google/magika) for deep learning file detection, fast, accurate, and constant memory usage.
*   **Text Extraction**: [Markitdown](https://github.com/microsoft/markitdown) for fast and reliable office documents parsing.
*   **Audio Intelligence**: [Whisper-MLX](https://github.com/ml-explore/mlx-examples/tree/main/whisper) for Apple Silicon optimized audio transcription.
*   **Vision Intelligence**: [Florence-2](https://huggingface.co/microsoft/Florence-2-large) for state-of-the-art object detection and captioning. 
*   **Semantic Filtering**: Embedding models like [clip-VIT](https://huggingface.co/sentence-transformers/clip-ViT-B-32) or [nomic](https://huggingface.co/nomic-ai/nomic-embed-text-v1) for fast classification or similarity check tasks.
*   **Reasoning Brain**: Custom [Qwen3-VL](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) model optimized for DLP-decision running locally via [Ollama](https://ollama.com/).

#### Workflow Pipelines

The validation workflow can be grouped into 4 main stages:

##### Step 1: Ingestion & Dynamic Routing
- The received file / content triggers the spawning of a new Temporal validation workflow. 

- The file's true metadata is determined (actual MIME type, file type group, confidence score...).

- Based on the extracted information, file metadata validation is performed such as: file size, supported extension, malicious MIME detection...

- Based on the file's *true* MIME type, tasks are dynamically routed to specialized workers.

  ![Malicious MIME](assets/malicious_mime.png)

  <div style="text-align: center; color: #AAA; font-size: 0.81rem">Figure 3.1: Executable Windows EXE file masking itself as a PNG file was detected and blocked</div>

##### Step 2: Intelligent Extraction
Instead of generic parsers, specialized extractors are used:
*   **Images**:

    *   The image is pre-processed by resizing large files to save inference costs in the later stages.
        => This does reduce the detection rate in images with a lot of details / texts.
        We have an idea regarding hotspot detection where we focus on detecting high-value regions (blocks of text, screen, people's faces, hands...) in the image first, then crop those regions from the image to process in parallel to reduce the chance of detail loss.  
        But that will be for future exploration.
    *   The image is classified as either a photo or a screenshot.
    *   If it's a screenshot, we focus more on image detailed captioning / OCR, while focusing more on object detection in the case of a photo.

    => Florence2 is chosen at this step for its fast object detection and captioning ability.

*   **Audio**:

    *   The audio file is transcribed into text using Whisper-MLX (MLX for faster inference on Apple Silicon where the activity is running).
    *   The transcribed text is also post-processed and timestamp-annotated for better context (e.g.: long pause between 2 sentences).
    *   There's no hotspot filtering in the transcribed text, considering we're mostly testing <5 mins audio right now. For longer audio (e.g.: 1 hour team meeting), we may need to apply hotspot filtering on the transcribed text just like how we are doing with the long text document below.

*   **Text**:

    *   Text file content is extracted based on its file extension:
        *   Plaintext file (txt, csv...): Keep as it is, no extraction needed.
        *   Office documents (pdf, docx, xlsx, pptx...): Use Markitdown to quickly extract plain text content.
            => We only care about plaintext content for now so Markitdown is faster. If document structure is needed then Docling is a good option to explore in the future.

    *   Hotspot filtering: A text file can contain a lot of data, which won't fit to ingest everything into the next stages, so we need to locate any related text regions that are highly related to our validation rules and extract only those data from the text document. This is done in the semantic filtering stage below.


##### Step 3: Semantic Filtering

For each company, a list of DLP blocking categories and rules can be defined and changed at anytime. The list of default DLP categories and rules can be seen in `DLP Configuration` in the demo server.

![DLP rules](assets/dlp_rules.png)

<div style="text-align: center; color: #AAA; font-size: 0.81rem">Figure 3.2: Default DLP categories and rules</div>

On startup, the related activities will pre-compute and cache the embeddings of those DLP rules.

During the semantic filtering stage, we can calculate the similarity score between the extracted labels/contents from the previous stages against these pre-computed DLP embeddings. This is similar to asking this question: 

````
How related are these 2 texts? 
```
Gunned up. We're shooting for the moon!   // Text or label we've detected
```
and 
```
weapon possession or threat   // The DLP rules we want to block
```
````

If the 2 texts are related enough (e.g.: confidence score >0.65), we can mark it as suspicious of violation.
If there are no detected labels or texts matching any DLP rules, then we can decide to return early (SAFE / ALLOWED) or further process next stages, depending on the file types and scoring.

For text hotspot filtering, we rely on both semantic filtering and simple regexes to filter out the high-value text blocks. The header of the file (first 2000 characters) must always be included in the extracted hotspot to prevent losing context on what the file actually is.

##### Step 4: The Juror Decision (AI Reasoning)

> This is the slowest and most resource intensive stage.
> Any performance optimization should begin by looking into this stage.

If all stages above still couldn't decide or are in doubt with low confidence, then we construct a specialized prompt for the multimodal LLM to decide. These contexts are currently being used to construct the prompt:

- **Organization context**: Short description about what this organization is, what they are doing or what they care most about in regard to DLP?  
  Customer admin can customize this context to overwrite the decision rules in exceptional / hard to decide cases too.
- **DLP context**: List of DLP categories and rules for this organization.
- **Extracted information**:
  - Text: Header and hotspot blocks.
  - Image: Detected labels or detailed captioning of the image.
  - Audio: Transcripted text with timestamp.
- **Related contexts**: Conversational context, guidance, important instructions...

The prompt will then be sent to the juror model, which is a custom one built from the [Qwen3-VL:4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) model. The optimizations and system prompt can be seen in the [qwen3-vl-4b_dlp.Modelfile](../qwen3-vl-4b_dlp.Modelfile) file.

The juror model will make a final verdict on whether the file is safe or a violation, with reasoning and a confidence score.
=> Confidence score at this stage is not reliable yet, working on it.

#### Detailed pipelines for file types

##### Text Validation Pipeline

```mermaid
graph LR
    A[Extract Metadata] --> B{Metadata\nValidation};
    B -->|Pass| C[Content Extraction];
    C -->|Office documents| D[Markitdown];
    D --> E[Plaintext];
    C -->|Others| E;
    E --> F[Hotspot filtering];
    E --> G[Regex matching];
    F --> H[Hotspot contents];
    G --> H;
    H -->|Prompt| I[Juror Verdict];
;
```

##### Image Validation Pipeline
```mermaid
graph LR
    A[Extract Metadata] --> B{Metadata\nValidation};
    B -->|Pass| C[Image\nClassification];
    C -->|photo| D[Object Detection];
    C -->|screenshot| E[Detailed Captioning];
    D --> H[Semantic Filtering]
    E --> H
    H -->|Prompt| I[Juror Verdict];
;
```

##### Audio Validation Pipeline
```mermaid
graph LR
    A[Extract Metadata] --> B{Metadata\nValidation};
    B -->|Pass| C[Audio\nTranscription];
    C --> D[Transcript\nNormalization];
    D -->|Prompt| I[Juror Verdict];
;
```

---

## 4. Demo Scenarios

### Scenario 1: The Context Test (Text)

| ![Email safe](assets/email_safe.png)                         | ![Email violation](assets/email_violation.png)               |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| <span style="color: #AAA; font-size: 0.81rem">Figure 4.1: Emails in a public document (whitepaper) are SAFE.</span> | <span style="color: #AAA; font-size: 0.81rem">Figure 4.2: Customer emails in a CSV file are a VIOLATION.</span> |

### Scenario 2: The Visual Test (Image)

| ![Email safe](assets/image_safe.png)                         | ![Email violation](assets/image_violation.png)               |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| <span style="color: #AAA; font-size: 0.81rem">Figure 4.3: A chat conversation screenshot that doesn't leak any sensitive information is SAFE.</span> | <span style="color: #AAA; font-size: 0.81rem">Figure 4.4: A photo leaking PII and whiteboard information is a VIOLATION.</span> |

### Scenario 3: The Audio Test (Voice)

| ![Email safe](assets/audio_safe.png)                         | ![Email violation](assets/audio_violation.png)               |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| <span style="color: #AAA; font-size: 0.81rem">Figure 4.5: A metaphorical and political audio (Charlie's Speech) is SAFE.</span> | <span style="color: #AAA; font-size: 0.81rem">Figure 4.6: A C-level discussion leaking business strategy is a VIOLATION.</span> |
| [00:00.000 --> 00:03.500]  I'm sorry, but I don't want to be an emperor.<br/>[00:03.500 --> 00:05.500]  That's not my business.<br/>[00:05.500 --> 00:08.000]  I don't want to rule or conquer anyone.<br/>[00:08.000 --> 00:10.000]  I should like to help everyone if possible.<br/>[00:10.000 --> 00:13.000]  Jew, Gentile, black man, white.<br/>[00:13.000 --> 00:15.000]  We all want to help one another.<br/>[00:15.000 --> 00:17.000]  Human beings are like that.<br/>[00:17.000 --> 00:20.000]  We want to live by each other's happiness, not by each other's misery.<br/>[00:20.000 --> 00:22.000]  We don't want to hate and despise one another.<br/>[00:22.000 --> 00:25.000]  In this world, there's room for everyone, and the good earth is rich,<br/>[00:25.000 --> 00:27.000]  and can provide for everyone... | [00:00.000 --> 00:03.680]  Linda, do you have the final valuation for the Project Phoenix buy route?<br/>[00:04.100 --> 00:08.600]  I do. We're looking at a $142 million cash offer for CyberSync.<br/>[00:09.020 --> 00:12.400]  However, our Q4 net margin is tighter than we told the street.<br/>[00:12.720 --> 00:16.100]  It's actually 18.4 percent, not 22 percent.<br/>[00:16.580 --> 00:18.420]  Ah, that's a significant gap.<br/>[00:18.860 --> 00:20.960]  We'll need to bridge that with the offshore reserves.<br/>[00:21.480 --> 00:25.760]  Use the Luxembourg Capital account, the one ending in 9105.<br/>[00:26.200 --> 00:26.640]  Understood.<br/>[00:26.640 --> 00:30.360]  I'll initiate the wire for the $10 million earnest money today.<br/>[00:30.740 --> 00:35.200]  The routing number is 021-000-208.<br/>[00:35.740 --> 00:38.280]  Okay, keep this strictly between us.<br/>[00:38.680 --> 00:39.080]  Understood. |

## 5. Deployment

The entire stack is designed to run on modest hardware (e.g., Mac Mini M2, 16GB RAM).

### Prerequisites (Local Dev)
* Python: `>=3.12`. `uv` for dependencies management.

* Docker and docker-compose.

* Ollama:
  ```shell
  $ ollama serve
  $ ollama create qwen3-vl:4b-dlp -f qwen3-vl:4b_dlp.Modelfile
  $ ollama start qwen3-vl:4b-dlp
  ```

### Quick Start
1.  **Start Temporal**:
    
    ```shell
    $ git clone https://github.com/temporalio/docker-compose.git temporal-docker-compose 
    $ cd temporal-docker-compose
    $ docker compose up -d
    ```
2.  **Start Backend Worker**:
    
    ```shell
    $ make inferences-start
    $ make workers-start
    ```
3.  **Start Gradio UI**:
    
    ```shell
    $ DLP_EDIT_CONFIG=true make ui
    ```
4. **Open Demo**: Visit `http://localhost:7860`.
   The first request can be slow because of the initial model download; double check the `logs/workers.log` for details.

---

## 6. Future Roadmap
*   **Video Support**: Frame extraction + Audio analysis for full video DLP.
*   **Archive Support**: Recursive extraction and validation for archive files.
*   **Fine-tuned SLMs**: Distilling DLP logic into a smaller 2B parameter model for edge deployment.
*   **Support Advanced Contexts**: Like conversational context or even cross channels conversation context.
