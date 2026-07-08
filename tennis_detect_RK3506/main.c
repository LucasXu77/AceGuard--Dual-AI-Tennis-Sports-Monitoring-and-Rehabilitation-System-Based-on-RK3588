#include "tennis_detect.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/time.h>
#include <time.h>

/* ---- Moving Average Filter Implementation ---- */
void filter_init(filter_state_t *fs)
{
    int i, j;
    for (i = 0; i < 3; i++) {
        for (j = 0; j < FILTER_WINDOW; j++) {
            fs->acc_buf[i][j]  = 0.0f;
            fs->gyro_buf[i][j] = 0.0f;
        }
    }
    fs->buf_idx  = 0;
    fs->buf_full = false;
}

void filter_update(filter_state_t *fs, imu_data_t *raw, imu_data_t *filtered)
{
    float raw_acc[3]  = {raw->acc_x, raw->acc_y, raw->acc_z};
    float raw_gyro[3] = {raw->gyro_x, raw->gyro_y, raw->gyro_z};
    float sum_acc[3]  = {0, 0, 0};
    float sum_gyro[3] = {0, 0, 0};
    int   i, n;

    for (i = 0; i < 3; i++) {
        fs->acc_buf[i][fs->buf_idx]  = raw_acc[i];
        fs->gyro_buf[i][fs->buf_idx] = raw_gyro[i];
    }

    fs->buf_idx++;
    if (fs->buf_idx >= FILTER_WINDOW) {
        fs->buf_idx  = 0;
        fs->buf_full = true;
    }

    n = fs->buf_full ? FILTER_WINDOW : fs->buf_idx;
    if (n == 0) n = 1;

    for (i = 0; i < 3; i++) {
        int j;
        for (j = 0; j < FILTER_WINDOW; j++) {
            sum_acc[i]  += fs->acc_buf[i][j];
            sum_gyro[i] += fs->gyro_buf[i][j];
        }
    }

    filtered->acc_x  = sum_acc[0]  / (float)n;
    filtered->acc_y  = sum_acc[1]  / (float)n;
    filtered->acc_z  = sum_acc[2]  / (float)n;
    filtered->gyro_x = sum_gyro[0] / (float)n;
    filtered->gyro_y = sum_gyro[1] / (float)n;
    filtered->gyro_z = sum_gyro[2] / (float)n;
    filtered->temp   = raw->temp;
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);

    /* Open voice chip UART */
    if (uart_open() < 0) {
        fprintf(stderr, "FATAL: Failed to open voice UART\n");
        return -1;
    }

    /* Open data relay UART to RK3588 */
    if (uart_rk3588_open() < 0) {
        fprintf(stderr, "WARN: Failed to open RK3588 relay UART, continuing without relay\n");
    }

    /* Initialize dual MPU6050 */
    if (mpu_wrist_init() < 0) {
        fprintf(stderr, "FATAL: Failed to init wrist MPU6050\n");
        return -1;
    }
    if (mpu_elbow_init() < 0) {
        fprintf(stderr, "FATAL: Failed to init elbow MPU6050\n");
        return -1;
    }

    /* Initialize filters */
    filter_state_t filt_wrist, filt_elbow;
    filter_init(&filt_wrist);
    filter_init(&filt_elbow);

    printf("==== Tennis Motion Detection (Dual IMU) ====\n");
    printf("Say 'start record' to begin, 'stop' to end\n");
    printf("Wrist:   I2C-1 @ 0x68 | Elbow: I2C-2 @ 0x69\n");
    printf("Relay:   %s | BAUD: %d\n",
           (uart_rk3588_open() >= 0) ? "ENABLED" : "DISABLED", UART_BAUD);

    state_t g_state    = STATE_IDLE;
    state_t prev_state = STATE_IDLE;
    bool    had_alerts = false;
    struct timeval last_rest, last_action;
    int     loop_cnt = 0;

    while (1) {
        /* Poll voice commands */
        uart_poll(&g_state);

        /* Detect RECORDING -> IDLE transition */
        if (prev_state == STATE_RECORDING && g_state == STATE_IDLE) {
            printf("=== Session ended, alerts logged: %s ===\n",
                   had_alerts ? "YES" : "NO");
            send_voice(VOICE_DONE);
            had_alerts = false;
        }
        prev_state = g_state;

        if (g_state == STATE_RECORDING) {
            imu_data_t raw_wrist, raw_elbow;
            imu_data_t filt_w, filt_e;
            int ret_w, ret_e;

            /* Read both sensors */
            ret_w = read_mpu_wrist(&raw_wrist);
            ret_e = read_mpu_elbow(&raw_elbow);

            if (ret_w == 0 && ret_e == 0) {
                loop_cnt++;

                /* Apply moving average filter to both sensors */
                filter_update(&filt_wrist, &raw_wrist, &filt_w);
                filter_update(&filt_elbow, &raw_elbow, &filt_e);

                /* Relay filtered data to RK3588 at 100Hz */
                uart_rk3588_send(2, &filt_w);  /* sensor_id=2: wrist */
                uart_rk3588_send(1, &filt_e);  /* sensor_id=1: elbow */

                /* Debug output every 10 frames */
                if (loop_cnt % 10 == 0) {
                    printf("[REC] Wrist acc=(%.2f,%.2f,%.2f)g gyro=(%.1f,%.1f,%.1f)dps\n",
                           filt_w.acc_x, filt_w.acc_y, filt_w.acc_z,
                           filt_w.gyro_x, filt_w.gyro_y, filt_w.gyro_z);
                    printf("      Elbow acc=(%.2f,%.2f,%.2f)g gyro=(%.1f,%.1f,%.1f)dps\n",
                           filt_e.acc_x, filt_e.acc_y, filt_e.acc_z,
                           filt_e.gyro_x, filt_e.gyro_y, filt_e.gyro_z);
                }

                /* Check thresholds for alerts */
                struct timeval now;
                gettimeofday(&now, NULL);
                long time_diff;

                float acc_w = sqrtf(filt_w.acc_x*filt_w.acc_x +
                                    filt_w.acc_y*filt_w.acc_y +
                                    filt_w.acc_z*filt_w.acc_z);
                float acc_e = sqrtf(filt_e.acc_x*filt_e.acc_x +
                                    filt_e.acc_y*filt_e.acc_y +
                                    filt_e.acc_z*filt_e.acc_z);
                float acc_max = (acc_w > acc_e) ? acc_w : acc_e;

                /* Temperature check */
                if (filt_w.temp > TEMP_LIMIT || filt_e.temp > TEMP_LIMIT) {
                    time_diff = (now.tv_sec - last_rest.tv_sec) * 1000
                              + (now.tv_usec - last_rest.tv_usec) / 1000;
                    if (time_diff >= MSG_INTERVAL) {
                        printf("[WARN] High temp! Wrist=%.1fC Elbow=%.1fC\n",
                               filt_w.temp, filt_e.temp);
                        send_voice(VOICE_REST);
                        log_alert("TEMP_HIGH", &filt_w, &filt_e);
                        had_alerts = true;
                        last_rest = now;
                    }
                }

                /* Impact / swing alert */
                if (acc_max > ACC_ALERT_LIMIT) {
                    time_diff = (now.tv_sec - last_action.tv_sec) * 1000
                              + (now.tv_usec - last_action.tv_usec) / 1000;
                    if (time_diff >= MSG_INTERVAL) {
                        printf("[WARN] High impact! Acc=%.2fg\n", acc_max);
                        /* Choose voice based on which sensor triggered */
                        if (acc_max > ACC_IMPACT_LIMIT) {
                            send_voice(VOICE_SHOULDER);
                            log_alert("IMPACT_HIGH", &filt_w, &filt_e);
                        } else {
                            send_voice(VOICE_ACTION);
                            log_alert("SWING_ALERT", &filt_w, &filt_e);
                        }
                        had_alerts = true;
                        last_action = now;
                    }
                }
            } else {
                if (ret_w < 0) printf("[ERR] Wrist IMU read failed\n");
                if (ret_e < 0) printf("[ERR] Elbow IMU read failed\n");
            }
        } else {
            loop_cnt = 0;
        }
        /* 10ms sleep -> ~100Hz sampling rate */
        usleep(10000);
    }
    return 0;
}
