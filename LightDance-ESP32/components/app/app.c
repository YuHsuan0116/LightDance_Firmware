#include "app.h"

#include <stdio.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

typedef enum {
    APP_CMD_PLAY,
    APP_CMD_TEST,
    APP_CMD_STOP,
} app_cmd_type_t;

typedef struct {
    app_cmd_type_t type;

    union {
        struct {
            uint8_t r;
            uint8_t g;
            uint8_t b;
        } test;
    } data;
} app_cmd_t;

static QueueHandle_t s_queue = NULL;
static TaskHandle_t s_task_handle = NULL;

static void app_task(void*) {
    app_cmd_t cmd;

    while (true) {
        xQueueReceive(s_queue, &cmd, portMAX_DELAY);
        switch (cmd.type) {
            case APP_CMD_PLAY:
                // TODO
                break;
            case APP_CMD_TEST:
                // TODO
                break;
            case APP_CMD_STOP:
                // TODO
                break;
            default:
                break;
        }
    }
}

esp_err_t app_init(void) {
    s_queue = xQueueCreate(50, sizeof(app_cmd_t));
    xTaskCreatePinnedToCore(app_task, "app_task", 8192, NULL, 5, &s_task_handle, 1);

    return ESP_OK;
}

esp_err_t app_send_play(void) {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_PLAY;
    xQueueSend(s_queue, &_cmd, 0);
    return ESP_OK;
}

esp_err_t app_send_stop(void) {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_STOP;
    xQueueSend(s_queue, &_cmd, 0);
    return ESP_OK;
}

esp_err_t app_send_test_solid(uint8_t r, uint8_t g, uint8_t b) {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_TEST;
    _cmd.data.test.r = r;
    _cmd.data.test.g = g;
    _cmd.data.test.b = b;
    xQueueSend(s_queue, &_cmd, 0);
    return ESP_OK;
}
