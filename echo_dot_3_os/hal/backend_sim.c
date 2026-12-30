/*
 * EchoOS Dot 3 - Desktop Simulator HAL Backend (C99)
 *
 * Safe, zero-hardware in-memory implementation of hal/board.h.
 * Emulates 12 RGB LEDs (gamma 2.2), 4 buttons, privacy latch, TSL2572 lux
 * hysteresis (<15 enter / >30 exit), mtktscpu thermistor, and TAS2770 gain cap.
 *
 * Origin / attribution:
 *   - Concept adapted from echo-dot-assist (MIT): src/hassmic/ringlive.c,
 *     src/hassmic/buttons.c, devices/donut/board.c.
 */
#include "board.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

typedef struct echoos_sim_state {
    int initialized;
    echoos_board_caps_t caps;
    echoos_ring_frame_t last_frame;
    echoos_sensors_t sensors;
    int volume_step;
    int speaker_gain_extra_db;
} echoos_sim_state_t;

static float clampf(float v, float lo, float hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static uint8_t apply_gamma_u8(uint8_t value, float brightness, float gamma) {
    float norm = clampf((float)value / 255.0f, 0.0f, 1.0f);
    float b = clampf(brightness, 0.0f, 1.0f);
    float g = (gamma > 0.1f) ? gamma : 2.2f;
    float mapped = powf(norm, g) * b * 255.0f;
    if (mapped < 0.0f) return 0;
    if (mapped > 255.0f) return 255;
    return (uint8_t)(mapped + 0.5f);
}

int echoos_hal_validate_profile(echoos_profile_id_t profile, const echoos_board_caps_t *caps) {
    if (!caps) return -1;
    if (caps->flash_allowed != 0 || caps->unlock_allowed != 0) {
        return -2; /* hard policy guard: never allow flash or unlock */
    }
    if (profile == ECHOOS_PROFILE_CRUMPET_C78MP8) {
        /* C78MP8 (crumpet) is unsupported; only read-only/sim inspection allowed */
        return -3;
    }
    return 0;
}

static int sim_init(void *ctx, const echoos_board_caps_t *caps) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st || !caps) return -1;
    if (caps->flash_allowed || caps->unlock_allowed) return -2;

    memset(st, 0, sizeof(*st));
    st->caps = *caps;
    st->last_frame.count = ECHOOS_RING_LEDS_MAX;
    st->last_frame.brightness = 0.8f;
    st->last_frame.gamma = 2.2f;
    st->sensors.lux = 120.0f;
    st->sensors.cpu_temp_c = 44.5f;
    st->sensors.privacy_latched = 0;
    st->sensors.night_mode = 0;
    st->volume_step = 15;
    st->speaker_gain_extra_db = 0;
    st->initialized = 1;
    return 0;
}

static void sim_shutdown(void *ctx) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st) return;
    memset(&st->last_frame, 0, sizeof(st->last_frame));
    st->initialized = 0;
}

static int sim_ring_write_frame(void *ctx, const echoos_ring_frame_t *frame) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    size_t i;
    if (!st || !st->initialized || !frame) return -1;
    if (frame->count > ECHOOS_RING_LEDS_MAX) return -2;

    st->last_frame.count = frame->count;
    st->last_frame.brightness = clampf(frame->brightness, 0.0f, 1.0f);
    st->last_frame.gamma = (frame->gamma > 0.1f) ? frame->gamma : 2.2f;
    for (i = 0; i < frame->count; ++i) {
        st->last_frame.leds[i].r = apply_gamma_u8(frame->leds[i].r, st->last_frame.brightness, st->last_frame.gamma);
        st->last_frame.leds[i].g = apply_gamma_u8(frame->leds[i].g, st->last_frame.brightness, st->last_frame.gamma);
        st->last_frame.leds[i].b = apply_gamma_u8(frame->leds[i].b, st->last_frame.brightness, st->last_frame.gamma);
    }
    return 0;
}

static int sim_read_sensors(void *ctx, echoos_sensors_t *out) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st || !st->initialized || !out) return -1;

    /* TSL2572 hysteresis: enter night mode < 15 lux, exit > 30 lux */
    if (!st->sensors.night_mode && st->sensors.lux < 15.0f) {
        st->sensors.night_mode = 1;
    } else if (st->sensors.night_mode && st->sensors.lux > 30.0f) {
        st->sensors.night_mode = 0;
    }
    *out = st->sensors;
    return 0;
}

static int sim_read_privacy_latch(void *ctx, int *muted_out) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st || !st->initialized || !muted_out) return -1;
    *muted_out = st->sensors.privacy_latched ? 1 : 0;
    return 0;
}

static int sim_set_volume(void *ctx, int step_0_to_30) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st || !st->initialized) return -1;
    if (step_0_to_30 < 0) step_0_to_30 = 0;
    if (step_0_to_30 > ECHOOS_VOLUME_STEPS) step_0_to_30 = ECHOOS_VOLUME_STEPS;
    st->volume_step = step_0_to_30;
    return 0;
}

static int sim_set_speaker_gain_extra_db(void *ctx, int extra_db) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st || !st->initialized) return -1;
    if (extra_db < 0) extra_db = 0;
    if (extra_db > ECHOOS_TAS2770_MAX_EXT) extra_db = ECHOOS_TAS2770_MAX_EXT;
    st->speaker_gain_extra_db = extra_db;
    return 0;
}

static int sim_inject_button(void *ctx, echoos_button_id_t btn, echoos_button_action_t act) {
    echoos_sim_state_t *st = (echoos_sim_state_t *)ctx;
    if (!st || !st->initialized) return -1;
    if (btn == ECHOOS_BTN_MUTE && (act == ECHOOS_BTN_ACT_TOGGLE || act == ECHOOS_BTN_ACT_PRESS)) {
        st->sensors.privacy_latched = !st->sensors.privacy_latched;
    } else if (btn == ECHOOS_BTN_VOLUME_UP && act == ECHOOS_BTN_ACT_PRESS) {
        return sim_set_volume(ctx, st->volume_step + 1);
    } else if (btn == ECHOOS_BTN_VOLUME_DOWN && act == ECHOOS_BTN_ACT_PRESS) {
        return sim_set_volume(ctx, st->volume_step - 1);
    }
    return 0;
}

const echoos_hal_ops_t echoos_hal_sim_ops = {
    sim_init,
    sim_shutdown,
    sim_ring_write_frame,
    sim_read_sensors,
    sim_read_privacy_latch,
    sim_set_volume,
    sim_set_speaker_gain_extra_db,
    sim_inject_button
};
