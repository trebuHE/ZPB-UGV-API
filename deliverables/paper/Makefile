BUILD_DIR := build

.PHONY: all clean

all:
	latexmk -pdf -outdir=$(BUILD_DIR) main.tex

clean:
	rm -rf $(BUILD_DIR)