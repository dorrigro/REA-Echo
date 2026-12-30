/*
 * EchoOS Dot 3 - Portable Hardware Abstraction Layer (HAL) Contract
 *
 * Clean C99 interface inspired by:
 *   - echo-dot-assist (MIT, Copyright (c) Gamer92000 & contributors):
 *     devices/donut/board.c, src/hassmic/ring.h, src/hassmic/buttons.c
 *
 * Hardware safety policy:
 *   - D9N29T (donut): reference adapter ONLY in this repo (not flashed/executed here).
 *   - C78MP8 (crumpet): EXPLICITLY BLOCKED / UNSUPPORTED — never reuse donut config.
 *   - sim_desktop: default safe in-memory simulator backend.
 *   - No unlock, bootloader, or flash routines are implemented here.
 */
#ifndef ECHOOS_HAL_BOARD_H
#define ECHOOS_HAL_BOARD_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ECHOOS_RING_LEDS_MAX   12
#define ECHOOS_VOLUME_STEPS    30
#define ECHOOS_TAS2770_STOCK   16
#define ECHOOS_TAS2770_MAX_EXT 2   /* +2 dB hardware cap on D9N29T TAS2770 */

typedef enum echoos_profile_id {
    ECHOOS_PROFILE_SIM_DESKTOP = 0,
    ECHOOS_PROFILE_DONUT_D9N29T = 1,
    ECHOOS_PROFILE_CRUMPET_C78MP8 = 2
} echoos_profile_id_t;

typedef enum echoos_verify_status {
    ECHOOS_VERIFY_VERIFIED = 0,
    ECHOOS_VERIFY_REFERENCE_ONLY = 1,
    ECHOOS_VERIFY_UNSUPPORTED = 2
} echoos_verify_status_t;

typedef enum echoos_button_id {
    ECHOOS_BTN_ACTION = 0,
    ECHOOS_BTN_VOLUME_UP = 1,
    ECHOOS_BTN_VOLUME_DOWN = 2,
    ECHOOS_BTN_MUTE = 3
} echoos_button_id_t;

typedef enum echoos_button_action {
    ECHOOS_BTN_ACT_PRESS = 0,
    ECHOOS_BTN_ACT_DOUBLE = 1,
    ECHOOS_BTN_ACT_TRIPLE = 2,
    ECHOOS_BTN_ACT_HOLD = 3,
    ECHOOS_BTN_ACT_TOGGLE = 4
} echoos_button_action_t;

typedef struct echoos_rgb {
    uint8_t r;
    uint8_t g;
    uint8_t b;
} echoos_rgb_t;

typedef struct echoos_ring_frame {
    echoos_rgb_t leds[ECHOOS_RING_LEDS_MAX];
    size_t count;
    float brightness; /* 0.0 .. 1.0 */
    float gamma;      /* default 2.2 */
} echoos_ring_frame_t;

typedef struct echoos_sensors {
    float lux;            /* TSL2572 calibrated_lux */
    float cpu_temp_c;     /* mtktscpu thermistor */
    int privacy_latched;  /* gpio-privacy hardware latch (0 or 1) */
    int night_mode;       /* hysteresis: <15 lux enter, >30 lux exit */
} echoos_sensors_t;

typedef struct echoos_board_caps {
    echoos_profile_id_t profile;
    echoos_verify_status_t status;
    const char *codename;
    const char *model_number;
    const char *soc;
    size_t led_count;
    int max_fps;
    int privacy_latch_hw;
    int speaker_gain_stock;
    int speaker_gain_max_extra_db;
    int music_latency_ms;
    int call_mic_supported;
    int call_echo_cap_db;
    int flash_allowed;   /* ALWAYS 0 in EchoOS Dot 3 */
    int unlock_allowed;  /* ALWAYS 0 in EchoOS Dot 3 */
} echoos_board_caps_t;

typedef struct echoos_hal_ops {
    int (*init)(void *ctx, const echoos_board_caps_t *caps);
    void (*shutdown)(void *ctx);
    int (*ring_write_frame)(void *ctx, const echoos_ring_frame_t *frame);
    int (*read_sensors)(void *ctx, echoos_sensors_t *out);
    int (*read_privacy_latch)(void *ctx, int *muted_out);
    int (*set_volume)(void *ctx, int step_0_to_30);
    int (*set_speaker_gain_extra_db)(void *ctx, int extra_db);
    int (*inject_button)(void *ctx, echoos_button_id_t btn, echoos_button_action_t act);
} echoos_hal_ops_t;

/* Built-in backends */
extern const echoos_hal_ops_t echoos_hal_sim_ops;
extern const echoos_hal_ops_t echoos_hal_donut_ops;

/* Helper: validate that profile is allowed to use a given ops table */
int echoos_hal_validate_profile(echoos_profile_id_t profile, const echoos_board_caps_t *caps);

#ifdef __cplusplus
}
#endif

#endif /* ECHOOS_HAL_BOARD_H */
