.PHONY: start-florences2-inference start-inferences start-workers stop-workers start-ui

inference-florences2-start:
	mkdir -p logs
	cd inferences/florence2 && \
		PYTHONUNBUFFERED=1 uv run inf.florence2.py > ../../logs/inferences.florence2.log 2>&1 &

inferences-start: inference-florences2-start

inferences-stop:
	lsof -ti :21301 | xargs kill -9 || true
	pkill -9 -f "inf.florence2.py" || true
	
workers-start:
	mkdir -p logs
	PYTHONUNBUFFERED=1 uv run -m workers.worker_manager --activities all > logs/workers.log 2>&1 &

workers-stop:
	pkill -f "workers\." || true
	pkill -f "uv run -m workers" || true

all-stop: inferences-stop workers-stop
	pkill -9 -f "ui.py" || true

ui:
	DLP_EDIT_CONFIG=$(DLP_EDIT_CONFIG) uv run python ui.py

