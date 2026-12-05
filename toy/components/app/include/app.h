void func(void);
#pragma once

#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint32_t battery_mV;
} app_status_t;

esp_err_t app_init();
esp_err_t app_send_play();
esp_err_t app_send_test_solid(uint8_t r, uint8_t g, uint8_t b);
esp_err_t app_send_test_rainbow();
esp_err_t app_send_stop();

esp_err_t app_send_update(char* url);

esp_err_t app_get_status(app_status_t* status);

#ifdef __cplusplus
}
#endif
