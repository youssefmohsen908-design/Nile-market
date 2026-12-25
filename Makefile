.PHONY: dev seed smoke tests config

dev:
	docker compose up --build
seed:
	docker compose exec web python backend/manage.py seed_reference
smoke:
	curl --fail http://localhost:8000/healthz/
tests:
	docker compose exec web python backend/manage.py test tests --noinput
config:
	docker compose config --quiet
