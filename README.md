# 🛡️ NextDLP

**Context-Aware AI-Reasoning Data Loss Prevention Engine**

> **Note:** This is a minimal README. For full documentation, architecture details, and demo scenarios, please refer to [docs/README_HACKATHON.md](docs/README_HACKATHON.md).

---

## Quick Start

### Prerequisites
*   **Python**: `>=3.12`. Recommended `uv` for dependencies management.
*   **Docker** and `docker-compose`.
*   **Ollama** running locally.

### Setup

1.  **Prepare Ollama Model**:
    ```shell
    ollama serve
    ollama create qwen3-vl:4b-dlp -f qwen3-vl:4b_dlp.Modelfile
    ollama start qwen3-vl:4b-dlp
    ```

2.  **Start Temporal**:
    ```shell
    git clone https://github.com/temporalio/docker-compose.git temporal-docker-compose 
    cd temporal-docker-compose
    docker compose up -d
    ```

3.  **Start Services**:
    ```shell
    # Start Backend & Workers
    make inferences-start
    make workers-start

    # Start UI
    DLP_EDIT_CONFIG=true make ui
    ```

4.  **Open Demo**: Visit [http://localhost:7860](http://localhost:7860)

---

## Documentation

*   [**Hackathon Documentation**](docs/README_HACKATHON.md) (`docs/README_HACKATHON.md`)  
    Comprehensive guide covering the **Problem Statement**, **Solution Architecture**, **Workflow Pipelines** (Text, Image, Audio), and detailed **Demo Scenarios**. Read this to understand the "Why" and "How" behind NextDLP.
