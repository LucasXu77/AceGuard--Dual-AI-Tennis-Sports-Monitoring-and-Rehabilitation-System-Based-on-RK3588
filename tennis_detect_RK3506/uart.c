#include "tennis_detect.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <termios.h>
#include <string.h>
#include <errno.h>

/* ---- CI1302 Voice Chip UART ---- */
static int fd_voice = -1;

int uart_open(void)
{
    fd_voice = open(UART_CI1302, O_RDWR | O_NOCTTY);
    if (fd_voice < 0) {
        perror("open voice UART fail");
        return -1;
    }

    struct termios options;
    tcgetattr(fd_voice, &options);

    cfsetispeed(&options, B115200);
    cfsetospeed(&options, B115200);
    options.c_cflag |= (CLOCAL | CREAD);
    options.c_cflag &= ~PARENB;
    options.c_cflag &= ~CSTOPB;
    options.c_cflag &= ~CSIZE;
    options.c_cflag |= CS8;
    options.c_lflag &= ~(ICANON | ECHO | ECHOE | ISIG);
    options.c_iflag &= ~(IXON | IXOFF | IXANY);
    options.c_oflag &= ~OPOST;
    options.c_cc[VMIN]  = 1;
    options.c_cc[VTIME] = 1;

    tcsetattr(fd_voice, TCSANOW, &options);
    tcflush(fd_voice, TCIOFLUSH);

    printf("[UART] Voice chip initialized (%s, %d baud)\n", UART_CI1302, UART_BAUD);
    return 0;
}

void send_voice(uint8_t id)
{
    if (fd_voice < 0) return;

    /* CI1302 protocol: AA 55 <byte2> <byte3> FB */
    /* byte2=0xFF for sending commands to CI1302 */
    /* byte3=command ID */
    uint8_t buf[6] = {0xAA, 0x55, 0xFF, id, 0xFB, 0x00};
    buf[5] = (buf[0] + buf[1] + buf[2] + buf[3] + buf[4]) & 0xFF;

    write(fd_voice, buf, 6);
    printf("[VOICE] Sent command 0x%02X\n", id);
}

int uart_poll(state_t *state)
{
    if (fd_voice < 0) return -1;

    uint8_t buf[8];
    int n = read(fd_voice, buf, sizeof(buf));
    if (n < 6) return 0;

    for (int i = 0; i <= n - 6; i++) {
        if (buf[i] == 0xAA && buf[i+1] == 0x55 &&
            buf[i+2] == 0x00 && buf[i+4] == 0xFB) {

            uint8_t cmd = buf[i+3];
            /* Verify checksum */
            uint8_t sum = buf[i] + buf[i+1] + buf[i+2] + buf[i+3] + buf[i+4];
            if (sum != buf[i+5]) continue;

            if (cmd == CMD_START) {
                printf("[VOICE] Received: START RECORDING\n");
                *state = STATE_RECORDING;
            } else if (cmd == CMD_STOP) {
                printf("[VOICE] Received: STOP\n");
                *state = STATE_IDLE;
            }
        }
    }
    return 0;
}

/* ---- RK3588 Data Relay UART ---- */
static int fd_rk3588 = -1;

int uart_rk3588_open(void)
{
    fd_rk3588 = open(UART_RK3588, O_RDWR | O_NOCTTY);
    if (fd_rk3588 < 0) {
        /* Not fatal - system works without relay */
        return -1;
    }

    struct termios options;
    tcgetattr(fd_rk3588, &options);

    cfsetispeed(&options, B115200);
    cfsetospeed(&options, B115200);
    options.c_cflag |= (CLOCAL | CREAD);
    options.c_cflag &= ~PARENB;
    options.c_cflag &= ~CSTOPB;
    options.c_cflag &= ~CSIZE;
    options.c_cflag |= CS8;
    options.c_lflag &= ~(ICANON | ECHO | ECHOE | ISIG);
    options.c_iflag &= ~(IXON | IXOFF | IXANY);
    options.c_oflag &= ~OPOST;
    options.c_cc[VMIN]  = 0;
    options.c_cc[VTIME] = 0;

    tcsetattr(fd_rk3588, TCSANOW, &options);
    tcflush(fd_rk3588, TCIOFLUSH);

    printf("[UART] RK3588 relay initialized (%s, %d baud)\n", UART_RK3588, UART_BAUD);
    return 0;
}

int uart_rk3588_send(uint8_t sensor_id, const imu_data_t *data)
{
    if (fd_rk3588 < 0) return -1;

    /* Frame: AA 55 <sensor_id> <acc_x_h><acc_x_l> ... <chk> */
    /* Each float encoded as int16_t scaled: acc*(1000), gyro*(10) */
    int16_t ax = (int16_t)(data->acc_x  * 1000.0f);
    int16_t ay = (int16_t)(data->acc_y  * 1000.0f);
    int16_t az = (int16_t)(data->acc_z  * 1000.0f);
    int16_t gx = (int16_t)(data->gyro_x * 10.0f);
    int16_t gy = (int16_t)(data->gyro_y * 10.0f);
    int16_t gz = (int16_t)(data->gyro_z * 10.0f);
    int16_t tp = (int16_t)(data->temp   * 100.0f);

    uint8_t buf[18];
    buf[0]  = 0xAA;
    buf[1]  = 0x55;
    buf[2]  = sensor_id;
    buf[3]  = (ax >> 8) & 0xFF;
    buf[4]  = ax & 0xFF;
    buf[5]  = (ay >> 8) & 0xFF;
    buf[6]  = ay & 0xFF;
    buf[7]  = (az >> 8) & 0xFF;
    buf[8]  = az & 0xFF;
    buf[9]  = (gx >> 8) & 0xFF;
    buf[10] = gx & 0xFF;
    buf[11] = (gy >> 8) & 0xFF;
    buf[12] = gy & 0xFF;
    buf[13] = (gz >> 8) & 0xFF;
    buf[14] = gz & 0xFF;
    buf[15] = (tp >> 8) & 0xFF;
    buf[16] = tp & 0xFF;

    /* Simple checksum */
    buf[17] = 0;
    for (int i = 0; i < 17; i++) buf[17] += buf[i];

    return write(fd_rk3588, buf, 18);
}

void uart_rk3588_close(void)
{
    if (fd_rk3588 >= 0) {
        close(fd_rk3588);
        fd_rk3588 = -1;
    }
}
