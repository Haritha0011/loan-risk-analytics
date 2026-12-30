PY ?= python

all: data models finance figures

data:
	$(PY) src/prepare.py
	$(PY) src/warehouse.py

models:
	OMP_NUM_THREADS=1 $(PY) src/forecast.py
	$(PY) src/default_model.py

finance:
	$(PY) src/finance.py

figures:
	$(PY) src/figures.py

test:
	$(PY) -m pytest -q tests

.PHONY: all data models finance figures test
