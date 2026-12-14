.PHONY: build doctor bootstrap test demo verify rehearse

ifeq ($(shell uname -s),Darwin)
ifeq ($(shell /usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null),1)
export PATH := /opt/homebrew/bin:$(PATH)
PRESET := apple-silicon
endif
endif
PRESET ?= native

build: bootstrap
	cmake --build build --parallel 2

bootstrap:
	cmake --preset $(PRESET) $(CMAKE_ARGS)

doctor:
	@bin/videoshell doctor

test: build
	python3 -I -B -m unittest discover -s tests -v

demo: build
	sh examples/demo.sh

verify: test
	bin/videoshell doctor --strict

rehearse:
	python3 -I -B scripts/rehearse.py
