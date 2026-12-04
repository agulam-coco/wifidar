/*
 * scanner.h: starts the Wi-Fi driver and runs scans.
 */
#pragma once

#include <stdint.h>
#include <stdbool.h>

#include "esp_wifi_types.h"

/** Start NVS and the Wi-Fi driver in station mode. Call once at boot. */
void scanner_init(void);

/**
 * Scan every channel and copy the results into records.
 * Blocks until the scan finishes (a couple of seconds).
 * Returns how many networks were stored (at most max), or 0 on failure.
 */
uint16_t scanner_scan_all(wifi_ap_record_t *records, uint16_t max);

/*
 * Scan for one access point.
 * channel 0 scans every channel (about 1.5 s); any other value scans just that one.
 * Returns true if found, and fills in its RSSI and the channel it was seen on.
 */
bool scanner_scan_one(const uint8_t bssid[6], uint8_t channel, int *rssi_out, uint8_t *channel_out);