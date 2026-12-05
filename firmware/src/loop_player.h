#pragma once
// Animated regions ("living pages"): downloads the blob an X-Loop header describes into
// LittleFS (/l/<hash>, at most gb::kLoopMaxFiles files) and plays its frames row by row from
// the file, without a frame buffer. Any failure leaves the still picture of the frame.
#include <Arduino.h>
#include <TFT_eSPI.h>

#include "anim.h"
#include "loops.h"

// After LittleFS is mounted: indexes /l and deletes the temp file and anything that is not a
// blob. Without a mounted file system loops never play.
void loopsBegin();
// 200, before the JPEG is decoded. Same loop as the playing one: keeps playing. Cached: starts,
// and its regions are holes of this decode. Otherwise nothing plays (the JPEG draws the full
// still) and the spec waits for loopsFetchPending().
void loopsOnHead200(const gb::LoopSpec& spec);
// Stops playback and drops a waiting download.
void loopsStop();
// Downloads the waiting blob (blocking, at most about 20 s) and starts it. After a failure the
// next attempt waits at least 30 s. Never counts as a frame error.
void loopsFetchPending(const char* serverUrl);
// Rectangles of the playing regions (at most cap); the JPEG decode leaves them out.
uint8_t loopsHoles(gb::AnimRect* out, uint8_t cap);
// Draws the frames that are due; when not visible only advances them. Skips frames when it
// falls behind instead of slowing down.
void loopsTick(TFT_eSPI& tft, uint32_t nowMs, bool visible);
// ",\"loop_active\":...,\"loops\":[...]" fields to append to the /status object.
String loopsStatusJson();
