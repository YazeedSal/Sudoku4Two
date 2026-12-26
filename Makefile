.PHONY: setup dev fill db-start db-stop test lint contract contract-check
setup:
	cd api && uv sync
	cd web && npm ci
dev:
	./scripts/dev.sh
# The full puzzle bank (about a minute on 16 CPU threads). Only adds what is missing.
fill:
	./scripts/db.sh start
	cd api && uv run alembic upgrade head && uv run python -m app.puzzles.fill --levels 100 --rooms 100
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

# Regenerate contract/*.json and web/src/contract/*.ts from api/app/contract/.
contract:
	cd api && uv run python -m app.contract.export ../contract
	cd web && node src/contract/generate.mjs ../contract src/contract

# Fails if the committed files differ from what `make contract` would write.
# The fresh copy stays in CHECK_DIR (ignored by git); every run overwrites it.
CHECK_DIR = $(CURDIR)/web/node_modules/.tmp/contract-check
contract-check:
	mkdir -p "$(CHECK_DIR)"
	cd api && uv run python -m app.contract.export "$(CHECK_DIR)"
	cd web && node src/contract/generate.mjs "$(CHECK_DIR)" "$(CHECK_DIR)"
	@for f in contract/openapi.json contract/live.schema.json web/src/contract/rest.ts web/src/contract/live.ts; do \
		diff -u "$$f" "$(CHECK_DIR)/$${f##*/}" || { echo "Contract is out of date: run make contract"; exit 1; }; \
	done && echo "Contract is up to date"
