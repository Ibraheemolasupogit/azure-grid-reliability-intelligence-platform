.PHONY: quality-core verify-forecasting-install inspect-integrity-ci inspect-integrity-local energy-data-ci energy-data-benchmark clean-energy-data verify-default-profile test-reverse verify-test-isolation verify-test-independence run-ci-profile run-local-profile verify-integrity-ci verify-integrity-local clean-run-state install format lint type-check test test-cov quality generate-data generate-data-ci ingest-data ingest-data-ci validate-data demo-ingestion-ci forecast-data forecast-data-ci forecast-demo assess-asset-health assess-asset-health-ci asset-health-demo predict-outages predict-outages-ci outage-prediction-demo calculate-reliability calculate-reliability-ci reliability-demo monitor-platform monitor-platform-ci monitoring-demo build-assistant-index run-assistant run-assistant-ci evaluate-assistant assistant-demo build-reporting-model build-reporting-model-ci validate-reporting-model reporting-demo validate-iac lint-bicep build-bicep verify-azure-blueprint portfolio-check azure-what-if clean-data clean-interim clean-quarantine clean-ingestion-reports clean-forecasting clean-model-artifacts clean-forecast-reports clean-asset-health clean-asset-health-reports clean-outage-prediction clean-outage-models clean-outage-reports clean-reliability clean-reliability-reports clean-monitoring clean-monitoring-reports clean-assistant clean-assistant-reports clean-reporting clean-reporting-reports clean

install:
	python3 -m pip install --upgrade pip
	python3 -m pip install -c constraints.txt -e ".[dev,forecasting]"

format:
	python3 -m ruff format .
	python3 -m ruff check . --fix

lint:
	python3 -m ruff check .
	python3 -m ruff format --check .

type-check:
	python3 -m mypy src

test:
	python3 -m pytest

# Coverage is a full-suite measure: it needs the forecasting extra, and no forecasting test
# may skip. The 80% threshold is set in pyproject.toml and covers all of the package.
test-cov: verify-forecasting-install
	GRID_REQUIRE_FORECASTING=1 python3 -m pytest --cov --cov-report=term-missing

# The quality gate. Install with: python3 -m pip install -c constraints.txt -e ".[dev,forecasting]"
quality: verify-forecasting-install lint type-check test-cov

# For a development-extra-only install. NOT the quality gate: no type check and no coverage
# threshold, because both need the forecasting libraries. Forecasting model tests skip.
quality-core: lint test
	@echo "quality-core passed. This is NOT the quality gate: types and coverage were not checked."
	@echo "Run make quality with the forecasting extra before relying on a change."

test-reverse:
	python3 -m pytest --reverse-order

verify-test-isolation:
	python3 scripts/verify_test_isolation.py

verify-test-independence:
	python3 scripts/verify_test_independence.py

run-ci-profile: generate-data-ci ingest-data-ci forecast-data-ci assess-asset-health-ci predict-outages-ci calculate-reliability-ci monitor-platform-ci run-assistant-ci build-reporting-model-ci

run-local-profile: generate-data ingest-data forecast-data assess-asset-health predict-outages calculate-reliability monitor-platform run-assistant build-reporting-model

# Verification builds and checks a profile in a disposable copy; this tree is not written.
verify-integrity-ci:
	python3 scripts/verify_pipeline_integrity.py --profile ci

verify-integrity-local:
	python3 scripts/verify_pipeline_integrity.py --profile local

# Read-only inspection of a run you made in this tree (used by CI after run-ci-profile).
inspect-integrity-ci:
	python3 scripts/verify_pipeline_integrity.py --profile ci --current-tree

inspect-integrity-local:
	python3 scripts/verify_pipeline_integrity.py --profile local --current-tree

# Runs the default profile in a disposable copy and succeeds only if it blocks exactly where documented.
# Success here does not mean the default profile completed.
verify-default-profile:
	python3 scripts/verify_default_profile.py

clean-run-state:
	rm -rf outputs/run_state

# The optional extra needed by grid_reliability.energy.forecasting.
verify-forecasting-install:
	python3 scripts/verify_forecasting_install.py

# Synthetic 30-minute energy datasets. The CI fixture is not analytical data.
energy-data-ci:
	python3 -m grid_reliability.energy.pipeline --config configs/energy_data_ci.yaml

energy-data-benchmark:
	python3 -m grid_reliability.energy.pipeline --config configs/energy_data_benchmark.yaml

clean-energy-data:
	rm -rf data/processed/energy

generate-data:
	python3 -m grid_reliability.data_generation.pipeline --config configs/synthetic_data.yaml

generate-data-ci:
	python3 -m grid_reliability.data_generation.pipeline --config configs/synthetic_data_ci.yaml

ingest-data:
	python3 -m grid_reliability.ingestion.pipeline --config configs/ingestion.yaml

ingest-data-ci:
	python3 -m grid_reliability.ingestion.pipeline --config configs/ingestion_ci.yaml

validate-data: ingest-data

demo-ingestion-ci: generate-data-ci ingest-data-ci
	@echo "Ingestion reports written under reports/ingestion/local-ci"

forecast-data:
	python3 -m grid_reliability.forecasting.pipeline --config configs/forecasting.yaml

forecast-data-ci:
	python3 -m grid_reliability.forecasting.pipeline --config configs/forecasting_ci.yaml

forecast-demo: generate-data-ci ingest-data-ci forecast-data-ci
	@echo "Forecast outputs written under outputs/forecasting/forecast-ci"
	@echo "Forecast reports written under reports/forecasting/forecast-ci"

assess-asset-health:
	python3 -m grid_reliability.asset_health.pipeline --config configs/asset_health.yaml

assess-asset-health-ci:
	python3 -m grid_reliability.asset_health.pipeline --config configs/asset_health_ci.yaml

asset-health-demo: generate-data-ci ingest-data-ci assess-asset-health-ci
	@echo "Asset-health outputs written under outputs/asset_health/asset-health-ci"
	@echo "Asset-health reports written under reports/asset_health/asset-health-ci"

predict-outages:
	python3 -m grid_reliability.outage_prediction.pipeline --config configs/outage_prediction.yaml

predict-outages-ci:
	python3 -m grid_reliability.outage_prediction.pipeline --config configs/outage_prediction_ci.yaml

outage-prediction-demo: generate-data-ci ingest-data-ci predict-outages-ci
	@echo "Outage prediction outputs written under outputs/outage_prediction/outage-prediction-ci"
	@echo "Outage prediction models written under outputs/models/outage_prediction/outage-prediction-ci"
	@echo "Outage prediction reports written under reports/outage_prediction/outage-prediction-ci"

calculate-reliability:
	python3 -m grid_reliability.reliability.pipeline --config configs/reliability.yaml

calculate-reliability-ci:
	python3 -m grid_reliability.reliability.pipeline --config configs/reliability_ci.yaml

reliability-demo: generate-data-ci ingest-data-ci calculate-reliability-ci
	@echo "Reliability outputs written under outputs/reliability/reliability-ci"
	@echo "Reliability reports written under reports/reliability/reliability-ci"

monitor-platform:
	python3 -m grid_reliability.monitoring.pipeline --config configs/monitoring.yaml

monitor-platform-ci:
	python3 -m grid_reliability.monitoring.pipeline --config configs/monitoring_ci.yaml

monitoring-demo: generate-data-ci ingest-data-ci forecast-data-ci assess-asset-health-ci predict-outages-ci calculate-reliability-ci monitor-platform-ci
	@echo "Monitoring outputs written under outputs/monitoring"
	@echo "Monitoring reports written under reports/monitoring/monitoring-ci"

build-assistant-index:
	python3 -m grid_reliability.genai.pipeline --config configs/genai_assistant.yaml

run-assistant:
	python3 -m grid_reliability.genai.pipeline --config configs/genai_assistant.yaml

run-assistant-ci:
	python3 -m grid_reliability.genai.pipeline --config configs/genai_assistant_ci.yaml

evaluate-assistant: run-assistant-ci
	@echo "Assistant evaluation written under outputs/genai/assistant-ci"

assistant-demo: monitoring-demo run-assistant-ci
	@echo "Assistant outputs written under outputs/genai"
	@echo "Assistant reports written under reports/genai/assistant-ci"

build-reporting-model:
	python3 -m grid_reliability.reporting.pipeline --config configs/reporting.yaml

build-reporting-model-ci:
	python3 -m grid_reliability.reporting.pipeline --config configs/reporting_ci.yaml

validate-reporting-model: build-reporting-model-ci
	@echo "Reporting validation written under outputs/reporting/reporting-ci"

reporting-demo: assistant-demo build-reporting-model-ci
	@echo "Reporting datasets written under outputs/reporting/reporting-ci"
	@echo "Reporting reports written under reports/reporting/reporting-ci"
	@echo "Dashboard specifications written under dashboard/"

validate-iac:
	bash scripts/azure/validate_bicep.sh

lint-bicep: validate-iac

build-bicep: validate-iac

verify-azure-blueprint:
	bash scripts/azure/verify_blueprint.sh

portfolio-check: quality verify-azure-blueprint
	python3 scripts/verify_repository_polish.py

azure-what-if:
	@if [ -z "$(RESOURCE_GROUP)" ] || [ -z "$(PARAMETERS)" ]; then echo "Set RESOURCE_GROUP and PARAMETERS"; exit 2; fi
	bash scripts/azure/what_if.sh --resource-group "$(RESOURCE_GROUP)" --parameters "$(PARAMETERS)"

clean-data:
	rm -f data/raw/customer_populations.csv data/raw/smart_meter_events.jsonl data/raw/substation_events.jsonl data/raw/weather_data.csv data/raw/asset_inventory.csv data/raw/maintenance_logs.csv data/raw/outage_history.csv data/raw/_manifest.json

clean-interim:
	rm -f data/interim/*.jsonl

clean-quarantine:
	rm -rf data/quarantine

clean-ingestion-reports:
	rm -rf reports/ingestion

clean-forecasting:
	rm -rf outputs/forecasting

clean-model-artifacts:
	rm -rf outputs/models/forecasting

clean-forecast-reports:
	rm -rf reports/forecasting

clean-asset-health:
	rm -rf outputs/asset_health

clean-asset-health-reports:
	rm -rf reports/asset_health

clean-outage-prediction:
	rm -rf outputs/outage_prediction

clean-outage-models:
	rm -rf outputs/models/outage_prediction

clean-outage-reports:
	rm -rf reports/outage_prediction

clean-reliability:
	rm -rf outputs/reliability

clean-reliability-reports:
	rm -rf reports/reliability

clean-monitoring:
	rm -rf outputs/monitoring

clean-monitoring-reports:
	rm -rf reports/monitoring

clean-assistant:
	rm -rf outputs/genai

clean-assistant-reports:
	rm -rf reports/genai

clean-reporting:
	rm -rf outputs/reporting

clean-reporting-reports:
	rm -rf reports/reporting

clean: clean-run-state
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage coverage.xml build dist *.egg-info
