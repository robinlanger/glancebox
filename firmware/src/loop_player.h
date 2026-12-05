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
// 200, before the JPEG is decoded. Same loop at the same place as the playing one: keeps
// playing. Cached (also the playing blob at a new place): starts, and its regions are holes of
// this decode. Otherwise nothing plays (the JPEG draws the full still) and the spec waits for
// loopsFetchPending().
void loopsOnHead200(const gb::LoopSpec& spec);
// Stops playback and drops a waiting download.
void loopsStop();
// Downloads the waiting blob (blocking, at most about 20 s) and starts it. After consecutive
// failures the next attempt waits 30 s, doubling up to 30 min; at most 12 downloads per hour
// write to flash (gb::LoopFetchPolicy), beyond that the still stays. Never a frame error.
void loopsFetchPending(const char* serverUrl);
// True once after a playing blob could not be read: the loop stopped, its file is gone and its
// regions hold stale pixels, so the caller fetches the whole frame again.
bool loopsTakeRefetch();
// Rectangles of the playing regions (at most cap); the JPEG decode leaves them out.
uint8_t loopsHoles(gb::AnimRect* out, uint8_t cap);
// Draws the frames that are due; when not visible only advances them. Skips frames when it
// falls behind instead of slowing down. Becoming visible draws every region once.
void loopsTick(TFT_eSPI& tft, uint32_t nowMs, bool visible);
// ",\"loop_active\":...,\"loops\":[...]" fields to append to the /status object.
String loopsStatusJson();
