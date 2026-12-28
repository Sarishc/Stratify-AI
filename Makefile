.PHONY: launch pilot setup up down logs seed test e2e lint types backup secrets hooks
setup: ; @scripts/setup.sh
up: setup ## Build and start everything at http://localhost:3000 (emails at http://localhost:8025)
	docker compose --profile dev up -d --build --wait
	@echo "Stratify: http://localhost:$${WEB_PORT:-3000}   Emails: http://localhost:$${MAIL_PORT:-8025}"
down: ## Stop, keeping the data
	docker compose --profile dev down
logs: ; docker compose logs -f api worker scheduler
seed: ## Add a demo organization with invented documents
	docker compose run --rm -T --no-deps -v ./backend/evals:/srv/evals:ro -v ./backend/requirements-dev.txt:/tmp/dev.txt:ro --entrypoint sh worker -c \
	  'grep -E "^reportlab==" /tmp/dev.txt > /tmp/r.txt; pip install -q --no-cache-dir --no-deps --target /tmp/dev -r /tmp/r.txt && PYTHONPATH=/srv:/tmp/dev python -m evals.seed'
test: ## Backend tests need PostgreSQL and Redis; see backend/tests/conftest.py
	cd backend && .venv/bin/pytest -n 4
	cd frontend && npm test
e2e: ## Browser tests against the running installation
	cd frontend && npx playwright test
lint: ; cd backend && .venv/bin/ruff check . ; cd ../frontend && npm run lint && npm run types
types: ## Refresh the API contract and the types made from it
	cd backend && .venv/bin/python -m app.openapi ../docs/api/openapi.json && cd ../frontend && npm run api-types
secrets: ## Look for credentials in the files and in the commits not yet on main
	gitleaks dir . --config .gitleaks.local.toml --redact --no-banner --max-target-megabytes 5
	gitleaks git --redact --no-banner --log-opts="$${BASE:-origin/main}..HEAD"
hooks: ## Check every commit for credentials on this computer
	git config core.hooksPath .githooks
backup: ; @scripts/backup.sh
launch: ; @scripts/launch.sh
pilot: ## Week 0 of the pilot, without any network: DO=start, freeze, read, report or errors. See docs/launch/PILOT_PLAN.md
	@mkdir -p backend/data/pilot
	@docker image inspect stratify-backend:local >/dev/null 2>&1 || { scripts/setup.sh; docker compose build -q worker; }
	@docker run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL --memory 2500m --user "$$(id -u):$$(id -g)" \
	  -e DATABASE_URL=postgresql+psycopg://none -e REDIS_URL=redis://none -e ENCRYPTION_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA= -e AI_ENABLED=false \
	  -v "$(CURDIR)/backend/evals:/srv/evals:ro" -v "$(CURDIR)/backend/data/pilot:/srv/data/pilot" --entrypoint python stratify-backend:local -m evals.pilot "$(DO)" $(if $(PERMISSION),--permission "$(PERMISSION)") $(if $(DELETE_BY),--delete-by "$(DELETE_BY)") \
	  $(if $(MONTH),--month "$(MONTH)") $(if $(HOURLY),--hourly "$(HOURLY)") $(if $(PRICE),--price "$(PRICE)") $(if $(MONTHLY_COST),--monthly-cost "$(MONTHLY_COST)")
