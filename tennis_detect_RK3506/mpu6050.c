#include "tennis_detect.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <string.h>
#include <sys/ioctl.h>
#include <linux/i2c-dev.h>

/* ---- Wrist MPU6050 (0x68, /dev/i2c-1) ---- */
static int fd_wrist = -1;

int mpu_wrist_init(void)
{
    fd_wrist = open(MPU_WRIST_DEV, O_RDWR);
    if (fd_wrist < 0) {
        perror("open wrist i2c fail");
        return -1;
    }
    if (ioctl(fd_wrist, I2C_SLAVE, MPU_WRIST_ADDR) < 0) {
        perror("ioctl wrist I2C_SLAVE fail");
        close(fd_wrist);
        return -1;
    }

    /* Wake up MPU6050: write 0 to PWR_MGMT_1 (0x6B) */
    uint8_t wake[2] = {0x6B, 0x00};
    if (write(fd_wrist, wake, 2) != 2) {
        perror("wake wrist MPU6050 fail");
        return -1;
    }

    /* Set accelerometer config: +/- 4g range (0x1C = 0x08) */
    uint8_t accel_cfg[2] = {0x1C, 0x08};
    write(fd_wrist, accel_cfg, 2);

    /* Set gyroscope config: +/- 500 deg/s range (0x1B = 0x08) */
    uint8_t gyro_cfg[2] = {0x1B, 0x08};
    write(fd_wrist, gyro_cfg, 2);

    /* Set DLPF: 98Hz bandwidth, 1kHz sample rate (0x1A = 0x02) */
    uint8_t dlpf_cfg[2] = {0x1A, 0x02};
    write(fd_wrist, dlpf_cfg, 2);

    printf("[IMU] Wrist MPU6050 initialized (I2C-1, 0x68)\n");
    return 0;
}

int read_mpu_wrist(imu_data_t *data)
{
    if (fd_wrist < 0) return -1;

    /* Read 14 bytes starting from ACCEL_XOUT_H (0x3B) */
    uint8_t reg = 0x3B;
    if (write(fd_wrist, &reg, 1) != 1) return -1;

    uint8_t buf[14];
    if (read(fd_wrist, buf, 14) != 14) return -1;

    int16_t raw_ax = (int16_t)((buf[0] << 8) | buf[1]);
    int16_t raw_ay = (int16_t)((buf[2] << 8) | buf[3]);
    int16_t raw_az = (int16_t)((buf[4] << 8) | buf[5]);
    int16_t raw_temp = (int16_t)((buf[6] << 8) | buf[7]);
    int16_t raw_gx = (int16_t)((buf[8] << 8) | buf[9]);
    int16_t raw_gy = (int16_t)((buf[10] << 8) | buf[11]);
    int16_t raw_gz = (int16_t)((buf[12] << 8) | buf[13]);

    /* Convert: +/-4g range -> 8192 LSB/g */
    data->acc_x  = (float)raw_ax / 8192.0f;
    data->acc_y  = (float)raw_ay / 8192.0f;
    data->acc_z  = (float)raw_az / 8192.0f;

    /* Convert: +/-500 deg/s -> 65.5 LSB/(deg/s) */
    data->gyro_x = (float)raw_gx / 65.5f;
    data->gyro_y = (float)raw_gy / 65.5f;
    data->gyro_z = (float)raw_gz / 65.5f;

    /* Temperature: (raw/340) + 36.53 */
    data->temp   = ((float)raw_temp / 340.0f) + 36.53f;

    return 0;
}

/* ---- Elbow MPU6050 (0x69, /dev/i2c-2) ---- */
static int fd_elbow = -1;

int mpu_elbow_init(void)
{
    fd_elbow = open(MPU_ELBOW_DEV, O_RDWR);
    if (fd_elbow < 0) {
        perror("open elbow i2c fail");
        return -1;
    }
    if (ioctl(fd_elbow, I2C_SLAVE, MPU_ELBOW_ADDR) < 0) {
        perror("ioctl elbow I2C_SLAVE fail");
        close(fd_elbow);
        return -1;
    }

    uint8_t wake[2] = {0x6B, 0x00};
    if (write(fd_elbow, wake, 2) != 2) {
        perror("wake elbow MPU6050 fail");
        return -1;
    }

    uint8_t accel_cfg[2] = {0x1C, 0x08};
    write(fd_elbow, accel_cfg, 2);

    uint8_t gyro_cfg[2] = {0x1B, 0x08};
    write(fd_elbow, gyro_cfg, 2);

    uint8_t dlpf_cfg[2] = {0x1A, 0x02};
    write(fd_elbow, dlpf_cfg, 2);

    printf("[IMU] Elbow MPU6050 initialized (I2C-2, 0x69)\n");
    return 0;
}

int read_mpu_elbow(imu_data_t *data)
{
    if (fd_elbow < 0) return -1;

    uint8_t reg = 0x3B;
    if (write(fd_elbow, &reg, 1) != 1) return -1;

    uint8_t buf[14];
    if (read(fd_elbow, buf, 14) != 14) return -1;

    int16_t raw_ax = (int16_t)((buf[0] << 8) | buf[1]);
    int16_t raw_ay = (int16_t)((buf[2] << 8) | buf[3]);
    int16_t raw_az = (int16_t)((buf[4] << 8) | buf[5]);
    int16_t raw_temp = (int16_t)((buf[6] << 8) | buf[7]);
    int16_t raw_gx = (int16_t)((buf[8] << 8) | buf[9]);
    int16_t raw_gy = (int16_t)((buf[10] << 8) | buf[11]);
    int16_t raw_gz = (int16_t)((buf[12] << 8) | buf[13]);

    data->acc_x  = (float)raw_ax / 8192.0f;
    data->acc_y  = (float)raw_ay / 8192.0f;
    data->acc_z  = (float)raw_az / 8192.0f;
    data->gyro_x = (float)raw_gx / 65.5f;
    data->gyro_y = (float)raw_gy / 65.5f;
    data->gyro_z = (float)raw_gz / 65.5f;
    data->temp   = ((float)raw_temp / 340.0f) + 36.53f;

    return 0;
}

/* ---- Alert logging ---- */
void log_alert(const char *type, const imu_data_t *wrist, const imu_data_t *elbow)
{
    FILE *f = fopen(LOG_FILE, "a");
    if (!f) return;

    time_t now = time(NULL);
    struct tm *t = localtime(&now);
    fprintf(f, "[%04d-%02d-%02d %02d:%02d:%02d] %s | "
               "Wrist acc=(%.2f,%.2f,%.2f)g gyro=(%.1f,%.1f,%.1f)dps temp=%.1fC | "
               "Elbow acc=(%.2f,%.2f,%.2f)g gyro=(%.1f,%.1f,%.1f)dps temp=%.1fC\n",
            t->tm_year+1900, t->tm_mon+1, t->tm_mday,
            t->tm_hour, t->tm_min, t->tm_sec, type,
            wrist->acc_x, wrist->acc_y, wrist->acc_z,
            wrist->gyro_x, wrist->gyro_y, wrist->gyro_z, wrist->temp,
            elbow->acc_x, elbow->acc_y, elbow->acc_z,
            elbow->gyro_x, elbow->gyro_y, elbow->gyro_z, elbow->temp);
    fclose(f);
}
