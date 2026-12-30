PY := $(HOME)/recap-env/bin/python
.PHONY: setup test demo eval clean
setup:
	scripts/setup.sh
test:
	$(PY) -m pytest -q tests
demo:
	python3 dashboard/app.py
eval:
	scripts/run_eval.sh 10
clean:
	sudo mn -c
