import asyncio
import sys
from temporalio.client import Client
from workers.types import DLPRequest, DLPResponse

async def main():
    if len(sys.argv) < 2:
        print("""
        Usage: 
            make run-dlp-workflow FILE='<file_path>'
            uv run -m dlp.start_workflow <file_path>        
        """)
        sys.exit(1)

    file_path = sys.argv[1]
    client = await Client.connect("localhost:7233")

    print(f"Starting workflow for file: {file_path}")
    from workflow import FileValidationWorkflow
    result = await client.execute_workflow(
        FileValidationWorkflow.run,
        DLPRequest(file_path=file_path),
        id=f"dlp-{abs(hash(file_path))}",
        task_queue="dlp-metadata-queue",
    )

    # In Python SDK, it might return a dict if not using a typed handle or specific converter
    if isinstance(result, dict):
        print(f"Result Status: {result.get('status')}")
        print(f"Result Reason: {result.get('reason')}")
    else:
        print(f"Result Status: {result.status}")
        print(f"Result Reason: {result.reason}")

if __name__ == "__main__":
    asyncio.run(main())
