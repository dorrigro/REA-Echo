/*
 * EchoOS Dot 3 - Echo Dot 3 (2018, D9N29T / donut) Reference HAL Adapter (C99)
 *
 * IMPORTANT:
 *   - REFERENCE ONLY: Not compiled for or executed on physical D9N29T hardware
 *     in this workspace. All hardware I/O paths are guarded stubs unless
 *     compiled on Linux with ECHOOS_TARGET_DONUT_LINUX explicitly defined.
 *   - C78MP8 (crumpet) is EXPLICITLY REJECTED at init time.
 *   - Contains NO exploit, unlock, bootloader, or flash logic.
 *
 * Hardware facts attributed to echo-dot-assist (MIT):
 *   - devices/donut/board.c, devices/donut/device.conf
 *   - LED Ring: ISSI IS31FL3236 at /sys/bus/i2c/devices/0-003f/frame (12 x RRGGBB)
 *   - Keypad: /dev/input/event3 (action, volume up/down)
 *   - Privacy latch: /sys/devices/platform/gpio-privacy/state + /dev/input/event1
 *   - Light sensor: TSL2572 /sys/bus/i2c/devices/0-0039/iio:device0/calibrated_lux
 *   - Amplifier: TI TAS2770 (i2c 2-0044), stock=16, max extra=+2 dB
 *   - Thermal zone: mtktscpu
 */
#include "board.h"

#include <stdio.h>
#include <string.h>

#define DONUT_LED_FRAME_PATH    "/sys/bus/i2c/devices/0-003f/frame"
#define DONUT_KEYPAD_DEV        "/dev/input/event3"
#define DONUT_PRIVACY_STATE     "/sys/devices/platform/gpio-privacy/state"
#define DONUT_PRIVACY_INPUT     "/dev/input/event1"
#define DONUT_LIGHT_SENSOR_PATH "/sys/bus/i2c/devices/0-0039/iio:device0/calibrated_lux"
#define DONUT_THERMAL_TYPE      "mtktscpu"

typedef struct echoos_donut_ctx {
    int initialized;
    echoos_board_caps_t caps;
    int last_volume;
    int last_extra_db;
} echoos_donut_ctx_t;

static int format_ring_frame_hex(const echoos_ring_frame_t *frame, char *out, size_t cap) {
    size_t i;
    size_t needed = ECHOOS_RING_LEDS_MAX * 6 + 2;
    if (!frame || !out || cap < needed) return -1;
    if (frame->count != ECHOOS_RING_LEDS_MAX) return -2;

    for (i = 0; i < ECHOOS_RING_LEDS_MAX; ++i) {
        snprintf(out + (i * 6), cap - (i * 6), "%02X%02X%02X",
                 (unsigned)frame->leds[i].r,
                 (unsigned)frame->leds[i].g,
                 (unsigned)frame->leds[i].b);
    }
    out[ECHOOS_RING_LEDS_MAX * 6] = '\n';
    out[ECHOOS_RING_LEDS_MAX * 6 + 1] = '\0';
    return 0;
}

static int donut_init(void *ctx, const echoos_board_caps_t *caps) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    int valid;
    if (!d || !caps) return -1;

    /* Explicit guard: reject C78MP8/crumpet and reject any flash/unlock flag */
    valid = echoos_hal_validate_profile(caps->profile, caps);
    if (valid != 0) return valid;
    if (caps->profile != ECHOOS_PROFILE_DONUT_D9N29T) {
        return -4; /* strict model identity match required */
    }
    if (!caps->model_number || strcmp(caps->model_number, "D9N29T") != 0) {
        return -5;
    }

    memset(d, 0, sizeof(*d));
    d->caps = *caps;
    d->last_volume = ECHOOS_VOLUME_STEPS / 2;
    d->last_extra_db = 0;
    d->initialized = 1;
    return 0;
}

static void donut_shutdown(void *ctx) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    if (!d) return;
    d->initialized = 0;
}

static int donut_ring_write_frame(void *ctx, const echoos_ring_frame_t *frame) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    char text[ECHOOS_RING_LEDS_MAX * 6 + 4];
    int rc;
    if (!d || !d->initialized || !frame) return -1;

    rc = format_ring_frame_hex(frame, text, sizeof(text));
    if (rc != 0) return rc;

#ifdef ECHOOS_TARGET_DONUT_LINUX
    /* Safe stub: physical write to DONUT_LED_FRAME_PATH intentionally disabled
     * until operator verifies unit permissions and calibration outside this repo. */
    (void)text;
    return -10;
#else
    (void)text;
    return 0; /* reference-only dry run */
#endif
}

static int donut_read_sensors(void *ctx, echoos_sensors_t *out) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    if (!d || !d->initialized || !out) return -1;
    memset(out, 0, sizeof(*out));
    out->lux = -1.0f;         /* unavailable in reference stub */
    out->cpu_temp_c = -1.0f;  /* unavailable in reference stub */
    out->privacy_latched = 0;
    out->night_mode = 0;
    return -10; /* ENOTSUP equivalent: hardware not attached */
}

static int donut_read_privacy_latch(void *ctx, int *muted_out) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    if (!d || !d->initialized || !muted_out) return -1;
    *muted_out = 0;
    return -10;
}

static int donut_set_volume(void *ctx, int step_0_to_30) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    if (!d || !d->initialized) return -1;
    if (step_0_to_30 < 0) step_0_to_30 = 0;
    if (step_0_to_30 > ECHOOS_VOLUME_STEPS) step_0_to_30 = ECHOOS_VOLUME_STEPS;
    d->last_volume = step_0_to_30;
    return 0;
}

static int donut_set_speaker_gain_extra_db(void *ctx, int extra_db) {
    echoos_donut_ctx_t *d = (echoos_donut_ctx_t *)ctx;
    if (!d || !d->initialized) return -1;
    /* Hardware safety cap from echo-dot-assist: TAS2770 allows +2 dB max over stock 16 */
    if (extra_db < 0) extra_db = 0;
    if (extra_db > ECHOOS_TAS2770_MAX_EXT) extra_db = ECHOOS_TAS2770_MAX_EXT;
    d->last_extra_db = extra_db;
    return 0;
}

static int donut_inject_button(void *ctx, echoos_button_id_t btn, echoos_button_action_t act) {
    (void)ctx;
    (void)btn;
    (void)act;
    return -10; /* read-only adapter; real buttons arrive via /dev/input/event3 & event1 */
}

const echoos_hal_ops_t echoos_hal_donut_ops = {
    donut_init,
    donut_shutdown,
    donut_ring_write_frame,
    donut_read_sensors,
    donut_read_privacy_latch,
    donut_set_volume,
    donut_set_speaker_gain_extra_db,
    donut_inject_button
};
