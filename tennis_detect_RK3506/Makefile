# Tennis Motion Detection - Dual IMU (RK3506)
# Target: ARM Linux (RK3506 Buildroot)

CC      = arm-linux-gnueabihf-gcc
CFLAGS  = -Wall -O2 -std=c11
LDFLAGS = -lm

TARGET  = tennis_detect
OBJS    = main.o mpu6050.o uart.o

all: $(TARGET)

$(TARGET): $(OBJS)
	$(CC) $(CFLAGS) -o $@ $^ $(LDFLAGS)

main.o: main.c tennis_detect.h
	$(CC) $(CFLAGS) -c main.c

mpu6050.o: mpu6050.c tennis_detect.h
	$(CC) $(CFLAGS) -c mpu6050.c

uart.o: uart.c tennis_detect.h
	$(CC) $(CFLAGS) -c uart.c

clean:
	rm -f $(OBJS) $(TARGET)

install: $(TARGET)
	cp $(TARGET) /usr/local/bin/
	cp S99tennis /etc/init.d/

.PHONY: all clean install
