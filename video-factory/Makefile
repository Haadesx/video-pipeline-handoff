PY ?= python3
# The ambient PYTHONPATH carries a python3.14 Hermes venv that breaks pytest plugin
# imports under python3.12; every python invocation here runs with it cleared.
RUN := env -u PYTHONPATH $(PY)

.PHONY: test gates doctor clean

# Canonical verification entry point. Gate smoke always runs; the unit suite
# runs when tests exist (the pipeline package is being built by workers).
test: gates
	@if [ -d tests ] && compgen -G "tests/test_*.py" > /dev/null; then \
		$(RUN) -m pytest tests/ -q; \
	else \
		echo "tests/ — no unit tests yet"; \
	fi

gates:
	@$(RUN) verification/verify_gates.py

doctor:
	@test -x ./vf && ./vf doctor || echo "vf not installed yet"

clean:
	rm -rf verification/g1/*.mp4 verification/g1-candidate-0919/*.mp4
