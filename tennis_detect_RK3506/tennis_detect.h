#ifndef TENNIS_DETECT_H
#define TENNIS_DETECT_H

#include <stdint.h>
#include <stdbool.h>
#include <math.h>

/* ---- Hardware Configuration ---- */
#define UART_CI1302    "/dev/ttyS1"   /* CI1302 voice chip UART */
#define UART_RK3588    "/dev/ttyS3"   /* RK3588 data relay UART */
#define UART_BAUD      115200

/* Dual MPU6050: wrist=0x68, elbow=0x69 (AD0=HIGH) */
#define MPU_WRIST_DEV  "/dev/i2c-1"
#define MPU_ELBOW_DEV  "/dev/i2c-2"
#define MPU_WRIST_ADDR 0x68
#define MPU_ELBOW_ADDR 0x69

/* ---- Thresholds ---- */
#define TEMP_LIMIT       36.0f    /* Celsius: trigger rest warning */
#define ACC_IMPACT_LIMIT 4.0f     /* g: impact detection */
#define ACC_ALERT_LIMIT  3.0f     /* g: general swing alert */
#define MSG_INTERVAL      3000    /* ms: minimum interval between voice alerts */

/* ---- Voice Commands (sent to CI1302: byte3=0xFF) ---- */
#define VOICE_REST     0x01       /* "早点休息吧不要过度疲劳" */
#define VOICE_ACTION   0x03       /* "网球挥拍动作有问题" */
#define VOICE_SHOULDER 0x8C       /* "肩关节过度外展" */
#define VOICE_DONE     0x05       /* session end notification */

/* ---- Voice Commands (received from CI1302: byte3=0x00) ---- */
#define CMD_START      0x1D       /* "开始记录" -> start recording */
#define CMD_STOP       0x02       /* "停止" -> stop recording */

/* ---- Data Relay Protocol (to RK3588 via UART_RK3588) ---- */
/* Frame: AA 55 <sensor_id> <ax_h><ax_l> <ay_h><ay_l> <az_h><az_l>
 *              <gx_h><gx_l> <gy_h><gy_l> <gz_h><gz_l> <temp_h><temp_l> <chk>
 * Total: 18 bytes per frame, 100Hz = 1800 bytes/s per sensor
 */

/* ---- Filter Configuration ---- */
#define FILTER_WINDOW   5         /* Moving average window size */

/* ---- Logging ---- */
#define LOG_DIR         "/run/media/mmcblk0p1"
#define LOG_FILE        LOG_DIR "/tennis_log.txt"

/* ---- State Machine ---- */
typedef enum { STATE_IDLE, STATE_RECORDING } state_t;

/* ---- IMU Data Structure ---- */
typedef struct {
    float acc_x, acc_y, acc_z;    /* acceleration in g */
    float gyro_x, gyro_y, gyro_z; /* angular velocity in deg/s */
    float temp;                    /* temperature in Celsius */
} imu_data_t;

/* ---- Filter State ---- */
typedef struct {
    float acc_buf[3][FILTER_WINDOW];
    float gyro_buf[3][FILTER_WINDOW];
    int   buf_idx;
    bool  buf_full;
} filter_state_t;

/* ---- Function Declarations ---- */

/* UART: CI1302 voice chip */
int  uart_open(void);
void send_voice(uint8_t id);
int  uart_poll(state_t *state);

/* UART: RK3588 data relay */
int  uart_rk3588_open(void);
int  uart_rk3588_send(uint8_t sensor_id, const imu_data_t *data);
void uart_rk3588_close(void);

/* MPU6050 dual IMU */
int  mpu_wrist_init(void);
int  mpu_elbow_init(void);
int  read_mpu_wrist(imu_data_t *data);
int  read_mpu_elbow(imu_data_t *data);

/* Moving average filter */
void filter_init(filter_state_t *fs);
void filter_update(filter_state_t *fs, imu_data_t *raw, imu_data_t *filtered);

/* Logging */
void log_alert(const char *type, const imu_data_t *wrist, const imu_data_t *elbow);

#endif /* TENNIS_DETECT_H */
