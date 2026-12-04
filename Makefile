.PHONY: run test download

run:
	python3 run.py

test:
	python3 -m pytest

download:
	python3 download_data.py
