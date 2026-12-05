#include "loop_player.h"

#include <ESP8266WiFi.h>
#include <LittleFS.h>

#include "display.h"
#include "frame_client.h"

namespace {
constexpr size_t kChunk = 1024;
constexpr uint32_t kFetchCapMs = 20000;  // whole download: connect, head and body
constexpr uint8_t kLog = 6;              // loops kept in the /status statistics
constexpr char kDir[] = "/l";            // the player never touches anything outside it
constexpr char kTmp[] = "/l/tmp";
constexpr size_t kPathCap = 24;          // "/l/" + 16 hex characters + NUL

bool fsReady = false;
gb::LoopCache cache;
gb::LoopSpec active = {};   // count 0: nothing plays
gb::LoopSpec pending = {};  // count 0: nothing to fetch
gb::LoopFetchPolicy fetchPolicy;  // flash writes per hour, wait after failed downloads
bool refetchFrame = false;  // a blob went bad while playing: its holes hold stale pixels
bool shown = true;          // the last tick was visible

// Playback state and buffers: static, off the 4 kB stack.
File blob;
uint32_t base[gb::kLoopMaxRegions];  // offset of the region's first frame row
uint16_t pal[gb::kLoopMaxRegions][256];
uint8_t frame[gb::kLoopMaxRegions];
uint32_t dueMs[gb::kLoopMaxRegions];
uint8_t in[kChunk];  // file and network reads; rows are at most 240 bytes
uint16_t line[gb::kLoopScreen];
char victimHash[17];
char doomed[48];  // a file name in /l (LittleFS names are at most 31 characters)
char statBuf[320];  // one /status entry with every number at its widest

struct Stat {
  char hash[9];
  uint16_t w, h;  // region 0
  uint8_t regions, bpp, scale;
  uint16_t ms;
  uint32_t bytes, frames, drawUs, drawMaxUs, late, runMs, fetchMs;
};
Stat stats[kLog] = {};
uint8_t statPos = 0;  // stats[statPos] is the running or latest one
uint32_t startedMs = 0;
uint32_t fetchFails = 0;
uint32_t lastFetchMs = 0;

void blobPath(const char* hash, char* out) { snprintf(out, kPathCap, "/l/%s", hash); }

uint32_t fsFree() {
  FSInfo info;
  if (!fsReady || !LittleFS.info(info)) return 0;
  return info.usedBytes < info.totalBytes ? info.totalBytes - info.usedBytes : 0;
}

// Deletes a cached blob (file and index entry). Never the open one: callers stop it first.
void forget(const char* hash) {
  char p[kPathCap];
  blobPath(hash, p);
  LittleFS.remove(p);
  cache.remove(hash);
}

void closeRun(uint32_t now) {
  if (active.count != 0) stats[statPos].runMs = now - startedMs;
}

// Opens the cached blob of s and reads its palettes. Frame 0 is drawn at the next tick: a
// cached loop starts before the decode that leaves its regions out.
bool start(const gb::LoopSpec& s, uint32_t now, uint32_t fetchMs) {
  char p[kPathCap];
  blobPath(s.hash, p);
  blob = LittleFS.open(p, "r");
  if (!blob) return false;
  if (blob.size() != s.bytes) {
    blob.close();
    return false;
  }
  uint32_t off = 0;
  for (uint8_t i = 0; i < s.count; ++i) {
    const gb::LoopRegion& r = s.regions[i];
    const size_t palBytes = 2u << r.bpp;
    if (!blob.seek(off) ||
        blob.read(reinterpret_cast<uint8_t*>(pal[i]), palBytes) != static_cast<int>(palBytes)) {
      blob.close();
      return false;
    }
    base[i] = off + palBytes;
    off += gb::loopRegionBytes(r);
    frame[i] = static_cast<uint8_t>(r.frames - 1);  // the first tick advances to frame 0
    dueMs[i] = now;
  }
  active = s;
  cache.touch(s.hash);
  statPos = (statPos + 1) % kLog;
  Stat& st = stats[statPos];
  st = {};
  memcpy(st.hash, s.hash, 8);
  st.w = s.regions[0].w;
  st.h = s.regions[0].h;
  st.regions = s.count;
  st.bpp = s.regions[0].bpp;
  st.scale = s.regions[0].scale;
  st.ms = s.regions[0].ms;
  st.bytes = s.bytes;
  st.fetchMs = fetchMs;
  startedMs = now;
  return true;
}

// Draws the current frame of region i from the file; false on a short read.
bool draw(TFT_eSPI& tft, uint8_t i) {
  const gb::LoopRegion& r = active.regions[i];
  const uint32_t row = gb::loopRowBytes(r);
  const uint32_t rows = static_cast<uint32_t>(r.h / r.scale);
  const uint32_t rowsPerChunk = kChunk / row;
  if (!blob.seek(base[i] + static_cast<uint32_t>(frame[i]) * rows * row)) return false;
  bool ok = true;
  tft.startWrite();
  tft.setAddrWindow(r.x, r.y, r.w, r.h);
  for (uint32_t y = 0; y < rows && ok;) {
    uint32_t n = rows - y;
    if (n > rowsPerChunk) n = rowsPerChunk;
    if (blob.read(in, n * row) != static_cast<int>(n * row)) {
      ok = false;
      break;
    }
    for (uint32_t k = 0; k < n; ++k) {
      gb::loopExpandRow(in + k * row, r, pal[i], line);
      // pushPixels honours setSwapBytes like the JPEG blocks; the palette is little-endian.
      for (uint8_t s = 0; s < r.scale; ++s) tft.pushPixels(line, r.w);
    }
    y += n;
  }
  tft.endWrite();
  return ok;
}

// Deletes least recently used blobs until need more bytes fit; false if they still do not.
bool makeRoom(uint32_t need) {
  const char* keep = active.count != 0 ? active.hash : nullptr;
  for (uint8_t k = 0; k <= gb::kLoopMaxFiles; ++k) {
    const uint32_t freeBytes = fsFree();
    if (!cache.victim(need, freeBytes, keep, victimHash)) {
      return need <= freeBytes && freeBytes - need >= gb::kLoopFsReserve;
    }
    forget(victimHash);
    yield();
  }
  return false;
}

// Streams the pending blob to the temp file, checks length and CRC, then renames it.
// Cached blobs make room only once the server has answered with the expected blob, so a
// failed request (404, no connection) never costs a cached loop or a flash write.
bool download(const char* serverUrl, uint32_t t0) {
  LittleFS.remove(kTmp);
  WiFiClient client;
  long len = -1;
  bool ok = openLoopBlob(client, serverUrl, pending.hash, &len) == 200 &&
            len == static_cast<long>(pending.bytes) && makeRoom(pending.bytes);
  if (ok) {
    fetchPolicy.onStart(millis());  // from here on the download writes to flash
    File f = LittleFS.open(kTmp, "w");
    ok = static_cast<bool>(f);
    uint32_t left = pending.bytes;
    uint32_t crc = 0;
    while (ok && left > 0) {
      if (millis() - t0 >= kFetchCapMs) {
        ok = false;
        break;
      }
      const int avail = client.available();
      if (avail <= 0) {
        if (!client.connected()) {
          ok = false;
          break;
        }
        displayAnimTick();  // arrows keep moving; nothing of a loop plays now
        delay(1);           // yield: watchdog, TCP stack
        continue;
      }
      size_t want = left < kChunk ? left : kChunk;
      if (want > static_cast<size_t>(avail)) want = static_cast<size_t>(avail);
      const int got = client.read(in, want);
      if (got <= 0 || f.write(in, static_cast<size_t>(got)) != static_cast<size_t>(got)) {
        ok = false;
        break;
      }
      crc = gb::loopCrc(crc, in, static_cast<size_t>(got));
      left -= static_cast<uint32_t>(got);
      yield();
    }
    if (f) f.close();
    ok = ok && left == 0 && crc == pending.crc;
  }
  client.stop();
  if (ok) {
    char p[kPathCap];
    blobPath(pending.hash, p);
    ok = LittleFS.rename(kTmp, p);  // replaces a stale file of the same name
    if (ok && !cache.add(pending.hash, pending.bytes)) {
      LittleFS.remove(p);
      ok = false;
    }
  }
  if (!ok) LittleFS.remove(kTmp);
  return ok;
}
}  // namespace

void loopsBegin() {
  cache.clear();
  FSInfo info;
  fsReady = LittleFS.info(info);
  if (!fsReady) return;
  if (!LittleFS.exists(kDir)) LittleFS.mkdir(kDir);
  LittleFS.remove(kTmp);
  // Index the blobs, delete everything else in /l. A removal restarts the scan, so no file is
  // deleted while a directory listing is open. Directories are left alone.
  // At most 32 removals per boot bound the boot time; any rest goes on the next boot.
  for (uint8_t pass = 0; pass < 4 * gb::kLoopMaxFiles; ++pass) {
    doomed[0] = '\0';
    Dir d = LittleFS.openDir(kDir);
    while (d.next()) {
      if (d.isDirectory()) continue;
      const String name = d.fileName();
      const uint32_t size = static_cast<uint32_t>(d.fileSize());
      if (cache.has(name.c_str(), size)) continue;  // indexed in an earlier pass
      if (size > 0 && size <= gb::kLoopMaxBytes && cache.add(name.c_str(), size)) continue;
      snprintf(doomed, sizeof(doomed), "%s/%s", kDir, name.c_str());
      break;
    }
    if (doomed[0] == '\0') break;
    LittleFS.remove(doomed);
    yield();
  }
}

void loopsStop() {
  closeRun(millis());
  active.count = 0;
  pending.count = 0;
  if (blob) blob.close();
}

void loopsOnHead200(const gb::LoopSpec& spec) {
  // Same blob at the same place: keeps playing. The same blob moved (same hash, other regions):
  // stops and starts again below from the cache, without a download.
  if (spec.count != 0 && active.count != 0 && gb::loopSpecEqual(spec, active)) return;
  loopsStop();
  if (spec.count == 0 || !fsReady) return;
  if (cache.has(spec.hash, spec.bytes)) {
    if (start(spec, millis(), 0)) return;
    forget(spec.hash);  // unreadable or wrong size: fetch it again
  }
  pending = spec;
}

void loopsFetchPending(const char* serverUrl) {
  const uint32_t t0 = millis();
  fetchPolicy.expire(t0);
  if (pending.count == 0) return;
  // Waits after failures and spends at most 12 flash writes per hour; until then the still stays.
  if (!fetchPolicy.allow(t0)) return;
  const bool ok = download(serverUrl, t0);
  const uint32_t now = millis();
  lastFetchMs = now - t0;
  if (!ok) {
    ++fetchFails;
    fetchPolicy.onFailure(now);
    return;  // the spec stays pending: the next 200 or 304 tries again after the wait
  }
  if (start(pending, now, lastFetchMs)) {
    fetchPolicy.onSuccess();
  } else {  // stored but unreadable: drop it, wait as above
    ++fetchFails;
    fetchPolicy.onFailure(now);
    forget(pending.hash);
  }
  pending.count = 0;
}

bool loopsTakeRefetch() {
  const bool r = refetchFrame;
  refetchFrame = false;
  return r;
}

uint8_t loopsHoles(gb::AnimRect* out, uint8_t cap) {
  uint8_t n = 0;
  for (; n < active.count && n < cap; ++n) {
    const gb::LoopRegion& r = active.regions[n];
    out[n] = gb::AnimRect{r.x, r.y, r.w, r.h};
  }
  return n;
}

// Draws region i with statistics. On a read error the loop stops, its file is deleted and the
// next poll fetches the whole frame again (the holes hold stale pixels); false then.
static bool drawCounted(TFT_eSPI& tft, uint8_t i) {
  const uint32_t t0 = micros();
  if (!draw(tft, i)) {
    char hash[17];
    memcpy(hash, active.hash, sizeof(hash));
    loopsStop();
    forget(hash);
    refetchFrame = true;
    return false;
  }
  const uint32_t us = micros() - t0;
  Stat& st = stats[statPos];
  ++st.frames;
  st.drawUs += us;
  if (us > st.drawMaxUs) st.drawMaxUs = us;
  return true;
}

void loopsTick(TFT_eSPI& tft, uint32_t now, bool visible) {
  // Switched on again: frames decoded while dark left the holes undrawn.
  const bool woke = visible && !shown;
  shown = visible;
  for (uint8_t i = 0; i < active.count; ++i) {
    const uint32_t n = gb::loopFramesDue(now, &dueMs[i], active.regions[i].ms);
    if (n == 0 && !woke) continue;
    if (n > 1) ++stats[statPos].late;  // skipped frames instead of slowing down
    frame[i] = static_cast<uint8_t>((frame[i] + n) % active.regions[i].frames);
    if (visible && !drawCounted(tft, i)) return;
  }
}

String loopsStatusJson() {
  closeRun(millis());
  String s = F(",\"loop_active\":");
  s += active.count;
  s += F(",\"loop_fetch_fails\":");
  s += fetchFails;
  s += F(",\"loop_writes_hour\":");
  fetchPolicy.expire(millis());
  s += fetchPolicy.startsInWindow();
  s += F(",\"loop_last_fetch_ms\":");
  s += lastFetchMs;
  s += F(",\"fs_free\":");
  s += fsFree();
  s += F(",\"loop_cache_files\":");
  s += cache.count();
  s += F(",\"loops\":[");
  bool first = true;
  for (uint8_t k = 0; k < kLog; ++k) {
    const Stat& st = stats[(statPos + kLog - k) % kLog];
    if (st.hash[0] == '\0') continue;
    snprintf_P(statBuf, sizeof(statBuf),
               PSTR("%s{\"hash\":\"%s\",\"regions\":%u,\"w\":%u,\"h\":%u,\"bpp\":%u,\"scale\":%u,"
                    "\"ms\":%u,\"bytes\":%lu,\"frames\":%lu,\"draw_avg_us\":%lu,"
                    "\"draw_max_us\":%lu,\"late\":%lu,\"run_ms\":%lu,\"fetch_ms\":%lu}"),
               first ? "" : ",", st.hash, st.regions, st.w, st.h, st.bpp, st.scale, st.ms,
               static_cast<unsigned long>(st.bytes), static_cast<unsigned long>(st.frames),
               static_cast<unsigned long>(st.frames ? st.drawUs / st.frames : 0),
               static_cast<unsigned long>(st.drawMaxUs), static_cast<unsigned long>(st.late),
               static_cast<unsigned long>(st.runMs), static_cast<unsigned long>(st.fetchMs));
    s += statBuf;
    first = false;
  }
  s += ']';
  return s;
}
