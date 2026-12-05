#include "app.h"

#include "driver/gpio.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_crt_bundle.h"
#include "esp_err.h"
#include "esp_https_ota.h"
#include "esp_log.h"
#include "esp_wifi.h"

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"

#include "ws2812b.h"

typedef enum {
    APP_CMD_PLAY,
    APP_CMD_TEST,
    APP_CMD_STOP,
    APP_CMD_UPDATE,
} app_cmd_type_t;

typedef struct {
    app_cmd_type_t type;

    union {
        struct {
            uint8_t r;
            uint8_t g;
            uint8_t b;
        } test;
        struct {
            char* url;
        } update;
    } data;
} app_cmd_t;

static QueueHandle_t s_queue = NULL;
static TaskHandle_t s_task_handle = NULL;

static ws2812b_dev_t strip[8];
static const gpio_num_t strip_gpio[8] = {
    GPIO_NUM_32, GPIO_NUM_25, GPIO_NUM_26, GPIO_NUM_27,
    GPIO_NUM_19, GPIO_NUM_18, GPIO_NUM_5,  GPIO_NUM_17,
};
static grb8_t data[100];

static adc_oneshot_unit_handle_t s_adc_handle = NULL;
static adc_cali_handle_t s_cali_handle = NULL;
static adc_unit_t ADC_UNIT = ADC_UNIT_1;
static adc_channel_t ADC_CHANNEL = ADC_CHANNEL_5;
static adc_atten_t ADC_ATTENUATION = ADC_ATTEN_DB_6;
static uint32_t ADC_DEFAULT_VREF_MV = 1100U;
static uint32_t DIVIDER_TOP_OHMS = 910000U;
static uint32_t DIVIDER_BOTTOM_OHMS = 100000U;

static const char* TAG = "app";

static void app_task(void*) {
    app_cmd_t cmd;
    while (true) {
        xQueueReceive(s_queue, &cmd, portMAX_DELAY);
        switch (cmd.type) {
            case APP_CMD_PLAY:
                ESP_LOGI(TAG, "Received play");
                for (int i = 0; i < 100; i++) {
                    data[i].r = 31;
                    data[i].g = 0;
                    data[i].b = 0;
                }
                for (int i = 0; i < 8; i++) {
                    ws2812b_set_grb_n(&strip[i], data, 100);
                    ws2812b_wait_done(&strip[i]);
                }
                break;
            case APP_CMD_TEST:
                ESP_LOGI(TAG, "Received test");
                for (int i = 0; i < 100; i++) {
                    data[i].r = cmd.data.test.r;
                    data[i].g = cmd.data.test.g;
                    data[i].b = cmd.data.test.b;
                }
                for (int i = 0; i < 8; i++) {
                    ws2812b_set_grb_n(&strip[i], data, 100);
                    ws2812b_wait_done(&strip[i]);
                }
                break;
            case APP_CMD_STOP:
                ESP_LOGI(TAG, "Received stop");
                for (int i = 0; i < 100; i++) {
                    data[i].r = 0;
                    data[i].g = 0;
                    data[i].b = 0;
                }
                for (int i = 0; i < 8; i++) {
                    ws2812b_set_grb_n(&strip[i], data, 100);
                    ws2812b_wait_done(&strip[i]);
                }
                break;
            case APP_CMD_UPDATE:
                esp_http_client_config_t http_config = {
                    .url = cmd.data.update.url,
                    .timeout_ms = 10000,
                    .crt_bundle_attach = esp_crt_bundle_attach,
                };

                esp_https_ota_config_t ota_config = {
                    .http_config = &http_config,
                };

                ESP_LOGI(TAG, "Starting OTA: %s", cmd.data.update.url);

                esp_err_t ret = esp_https_ota(&ota_config);

                ESP_LOGI(TAG, "OTA returned: %s", esp_err_to_name(ret));

                if (ret == ESP_OK) {
                    ESP_LOGI(TAG, "Update OK");
                    esp_restart();
                }

                break;
            default:
                break;
        }
    }
}

static esp_err_t voltage_sensor_init() {
    adc_oneshot_unit_init_cfg_t unitConfig = {
        .unit_id = ADC_UNIT,
        .ulp_mode = ADC_ULP_MODE_DISABLE,
    };

    adc_oneshot_chan_cfg_t channelConfig = {
        .atten = ADC_ATTENUATION,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };

    adc_cali_line_fitting_config_t calibrationConfig = {
        .unit_id = ADC_UNIT,
        .atten = ADC_ATTENUATION,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
        .default_vref = ADC_DEFAULT_VREF_MV,
    };

    adc_oneshot_new_unit(&unitConfig, &s_adc_handle);
    adc_oneshot_config_channel(s_adc_handle, ADC_CHANNEL, &channelConfig);
    adc_cali_create_scheme_line_fitting(&calibrationConfig, &s_cali_handle);

    return ESP_OK;
}

esp_err_t app_init() {
    s_queue = xQueueCreate(50, sizeof(app_cmd_t));
    xTaskCreatePinnedToCore(app_task, "app_task", 8192, NULL, 5, &s_task_handle, 1);

    for (int i = 0; i < 8; i++) {
        ws2812b_init(&strip[i], strip_gpio[i]);
    }
    voltage_sensor_init();

    return ESP_OK;
}

esp_err_t app_send_play() {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_PLAY;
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

esp_err_t app_send_test_rainbow() {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_TEST;
    xQueueSend(s_queue, &_cmd, 0);
    return ESP_OK;
}

esp_err_t app_send_stop() {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_STOP;
    xQueueSend(s_queue, &_cmd, 0);
    return ESP_OK;
}

esp_err_t app_send_update(char* url) {
    app_cmd_t _cmd;
    _cmd.type = APP_CMD_UPDATE;
    _cmd.data.update.url = strdup(url);
    xQueueSend(s_queue, &_cmd, 0);
    return ESP_OK;
}

static esp_err_t read_battery_mV(uint32_t* battery_mV) {

    const size_t sample_count = 8;
    uint32_t adc_mV_sum = 0;

    for (size_t i = 0; i < sample_count; i++) {
        int adc_mV = 0;

        adc_oneshot_get_calibrated_result(s_adc_handle, s_cali_handle, ADC_CHANNEL, &adc_mV);

        adc_mV_sum += (uint32_t)adc_mV;
    }

    uint32_t adc_mV_avg = adc_mV_sum / sample_count;

    *battery_mV = ((uint64_t)adc_mV_avg * (DIVIDER_TOP_OHMS + DIVIDER_BOTTOM_OHMS) +
                   DIVIDER_BOTTOM_OHMS / 2U) /
                  DIVIDER_BOTTOM_OHMS;

    return ESP_OK;
}

esp_err_t app_get_status(app_status_t* status) {
    read_battery_mV(&status->battery_mV);

    return ESP_OK;
}
