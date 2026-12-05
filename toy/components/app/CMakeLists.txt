idf_component_register(SRCS "app.c"
                    INCLUDE_DIRS "include"
                    PRIV_REQUIRES output esp_driver_gpio esp_adc esp_https_ota mbedtls esp_wifi bootloader_support
)
