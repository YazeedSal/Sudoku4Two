.PHONY: setup dev db-start db-stop test lint
setup:
	cd api && uv sync
	cd web && npm ci
dev:
	./scripts/dev.sh
db-start:
	./scripts/db.sh start
db-stop:
	./scripts/db.sh stop
test:
	./scripts/db.sh start
	cd api && uv run pytest
	cd web && npm test
lint:
	cd api && uv run ruff check . && uv run ruff format --check .
	cd web && npm run lint && npx tsc -b
