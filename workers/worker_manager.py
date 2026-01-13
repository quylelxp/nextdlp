import asyncio
import argparse
import logging
from temporalio.client import Client
from temporalio.worker import Worker
from concurrent.futures import ThreadPoolExecutor

from .constants import dlpActivitiesRegistry, DlpActivityName, DlpActivity

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

from workflow import FileValidationWorkflow


async def run_worker(
    client: Client,
    activity: DlpActivity | None = None,
    workflow_class: type | None = None,
):
    """Starts a single worker for a specific activity or workflow."""
    if activity:
        task_queue = activity.queue
        activities = [activity.activity]
        workflows = []
        name = activity.name
    else:
        task_queue = f"dlp-{DlpActivityName.WORKFLOW.value}-queue"
        activities = []
        workflows = [workflow_class]
        name = DlpActivityName.WORKFLOW

    worker = Worker(
        client,
        task_queue=task_queue,
        activities=activities,
        workflows=workflows,
    )
    logger.info(f"Starting worker: {name} on queue: {task_queue}")
    await worker.run()


async def main():
    parser = argparse.ArgumentParser(description="Start DLP Temporal Workers")
    parser.add_argument(
        "--activities",
        type=str,
        help="Comma-separated list of activity names to start (e.g., metadata-extraction,image-classification). If 'all', starts all known activities.",
    )

    args = parser.parse_args()

    if not args.activities:
        logger.error("Please provide --activities argument.")
        return

    requested_activities = []
    if args.activities.lower() == "all":
        requested_activities = list(DlpActivityName)
    else:
        # Validate and filter requested activities
        for name in args.activities.split(","):
            name = name.strip()
            # Try to match enum values
            try:
                # Checking against enum values directly
                matched_enum = next(
                    (w for w in DlpActivityName if w.value == name), None
                )
                if matched_enum:
                    requested_activities.append(matched_enum)
                else:
                    logger.warning(f"Unknown activity name: {name}. Skipping.")
            except Exception as e:
                logger.warning(f"Error parsing activity name {name}: {e}")

    if not requested_activities:
        logger.error("No valid activities selected to run.")
        return

    logger.info(f"Activities to start: {', '.join(requested_activities)}")
    logger.info(f"Connecting to Temporal server at: localhost:7233")
    # Connect to Temporal server
    try:
        client = await Client.connect("localhost:7233")
    except Exception as e:
        logger.error(f"Failed to connect to Temporal server: {e}")
        return

    logger.info(
        f"Connected to Temporal server. Starting {len(requested_activities)} workers..."
    )

    # Create worker tasks
    tasks = []
    for worker_enum in requested_activities:
        if worker_enum == DlpActivityName.WORKFLOW:
            tasks.append(run_worker(client, workflow_class=FileValidationWorkflow))
            continue

        activity = dlpActivitiesRegistry.get(worker_enum)
        if activity:
            tasks.append(run_worker(client, activity=activity))
        else:
            logger.error(f"No activity function found for {worker_enum}")

    # Run all workers concurrently
    # Handle signals for graceful shutdown
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def signal_handler():
        logger.info("Received shutdown signal. Stopping workers...")
        stop_event.set()

    import signal

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, signal_handler)

    worker_gather_task = asyncio.gather(*tasks)

    try:
        # Wait until a signal is received
        await stop_event.wait()
    except asyncio.CancelledError:
        pass
    finally:
        # Cancel the gathering task and wait for it to finish
        worker_gather_task.cancel()
        try:
            await worker_gather_task
        except asyncio.CancelledError:
            pass
        logger.info("All workers stopped.")


if __name__ == "__main__":
    asyncio.run(main())
