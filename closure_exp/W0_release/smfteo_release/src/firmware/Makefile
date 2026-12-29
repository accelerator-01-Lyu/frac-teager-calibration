# Makefile -- cross-compile the Q15 fixed-point detection path for Cortex-M4.
# T4-1 (G5). No footprint numbers are recorded here; .text/.data/.bss are
# read from `arm-none-eabi-size -A` after the toolchain is available.

CROSS   ?= arm-none-eabi-
CC      := $(CROSS)gcc
AR      := $(CROSS)ar
SIZE    := $(CROSS)size
CFLAGS  := -mcpu=cortex-m4 -mthumb -Os -std=c99 -Wall -Wextra -ffreestanding \
           -fno-strict-aliasing -D FTQ_CORTEX_M4
OBJS    := ftq_detector.o ftq_tables.o
TARGET  := libftq_detector.a

.PHONY: all size clean host-test

all: $(TARGET) size

$(TARGET): $(OBJS)
	$(AR) rcs $@ $(OBJS)

%.o: %.c ftq_fixed.h
	$(CC) $(CFLAGS) -c $< -o $@

size: $(TARGET)
	$(SIZE) -A $(TARGET)

# Host smoke harness (optional): builds with the system host compiler only to
# exercise the logic; this target is NOT the cross-compiled deployment build.
host-test: ftq_detector.c ftq_tables.c
	$(CC) -D FTQ_HOST_TEST $(CFLAGS) $^ -o ftq_host_test

clean:
	rm -f $(OBJS) $(TARGET) ftq_host_test
