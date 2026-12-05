#pragma once
#include <cstddef>
#include <cstdint>

namespace gb {

// Animated regions ("living pages"): the X-Loop header describes one blob of frames the device
// downloads once, keeps in flash and plays. Format and blob layout: server/glancebox/loops.py.
// kLoopMaxRegions and kLoopMaxBytes must equal loops.py (server/tests/test_loop_parity.py).
constexpr size_t kLoopMaxRegions = 4;
constexpr uint32_t kLoopMaxBytes = 160000;
constexpr uint8_t kLoopMaxFiles = 8;
constexpr uint32_t kLoopCacheBytes = 600000;  // sum of cached files
constexpr uint32_t kLoopFsReserve = 32768;    // must stay free after a download
constexpr int kLoopScreen = 240;
constexpr int kLoopMinSide = 4;
constexpr uint8_t kLoopMinFrames = 2;
constexpr uint8_t kLoopMaxFrames = 48;
constexpr uint16_t kLoopMinMs = 40;
constexpr uint16_t kLoopMaxMs = 2000;
constexpr uint8_t kLoopMaxScale = 8;

struct LoopRegion {
  int16_t x, y, w, h;  // screen pixels, fully inside 240x240, w and h divisible by scale
  uint8_t frames;      // 2..48
  uint16_t ms;         // per frame, 40..2000
  uint8_t bpp;         // 4 or 8
  uint8_t scale;       // 1..8: one stored pixel is scale x scale on the screen
};

struct LoopSpec {
  uint8_t count;  // 0: no (valid) description
  char hash[17];  // 16 lowercase hex characters
  uint32_t bytes;
  uint32_t crc;   // zlib crc32 of the blob
  LoopRegion regions[kLoopMaxRegions];
};

// Parses "1;<hash16>;<bytes>;<crc8>;x,y,w,h,frames,ms,bpp,scale[;...]" (len bytes, no NUL
// needed; never reads beyond len). Any broken limit, or bytes not equal to the sum of
// loopRegionBytes, rejects the whole value: false and out->count == 0. No dynamic allocation.
bool parseLoop(const char* v, size_t len, LoopSpec* out);

// Bytes of one stored row: ceil((w / scale) * bpp / 8).
uint32_t loopRowBytes(const LoopRegion& r);
// Bytes of one region in the blob: palette (2**bpp RGB565 entries) + frames * (h / scale) rows.
uint32_t loopRegionBytes(const LoopRegion& r);

// zlib-compatible CRC-32. Start with crc = 0; chain chunks by passing the previous result.
uint32_t loopCrc(uint32_t crc, const uint8_t* data, size_t n);

// One stored row (loopRowBytes(r) bytes of palette indices, 4 bpp high nibble first) to
// exactly r.w screen pixels, each stored pixel repeated r.scale times.
void loopExpandRow(const uint8_t* src, const LoopRegion& r, const uint16_t* pal, uint16_t* out);

// RAM index of the cached blob files (no flash access): hash, size and use order.
class LoopCache {
 public:
  void clear();
  // false: full or hash not 16 lowercase hex chars. An existing hash takes the new size and
  // counts as used.
  bool add(const char* hash, uint32_t bytes);
  void remove(const char* hash);
  bool has(const char* hash, uint32_t bytes) const;
  void touch(const char* hash);  // most recently used
  // The file to delete next so that `need` more bytes fit, given the free bytes of the file
  // system; never `keep` (may be nullptr). false: nothing (more) to delete.
  bool victim(uint32_t need, uint32_t fsFree, const char* keep, char out[17]) const;
  uint8_t count() const { return count_; }

 private:
  struct Entry {
    char hash[17];
    uint32_t bytes;
    uint32_t used;  // larger: used more recently
  };
  int find(const char* hash) const;

  Entry entries_[kLoopMaxFiles] = {};
  uint8_t count_ = 0;
  uint32_t clock_ = 0;
};

}  // namespace gb
