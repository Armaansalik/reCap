PY := $(HOME)/recap-env/bin/python
.PHONY: setup test demo eval matrix selfheal clean
setup:
	scripts/setup.sh
test:
	$(PY) -m pytest -q tests
demo:
	python3 dashboard/app.py
eval:
	scripts/run_eval.sh 10
matrix:
	scripts/run_matrix.sh
selfheal:
	scripts/run_selfheal.sh
clean:
	sudo mn -c
