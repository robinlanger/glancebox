#include "loops.h"

#include <cstring>

namespace gb {

namespace {

struct Cursor {
  const char* p;
  size_t n;
  size_t i;

  bool atEnd() const { return i >= n; }
  bool take(char c) {
    if (i < n && p[i] == c) {
      ++i;
      return true;
    }
    return false;
  }
};

int lowerHexVal(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  return -1;
}

// 1 to 6 decimal digits (enough for kLoopMaxBytes), no sign, no leading zero except "0".
bool number(Cursor* c, uint32_t* out) {
  size_t digits = 0;
  uint32_t v = 0;
  while (c->i < c->n && c->p[c->i] >= '0' && c->p[c->i] <= '9') {
    if (digits == 6) return false;
    if (digits == 1 && v == 0) return false;  // leading zero
    v = v * 10 + static_cast<uint32_t>(c->p[c->i] - '0');
    ++digits;
    ++c->i;
  }
  if (digits == 0) return false;
  *out = v;
  return true;
}

// Exactly `digits` lowercase hex digits (at most 8); optionally copied to text.
bool hex(Cursor* c, size_t digits, uint32_t* value, char* text) {
  if (c->n - c->i < digits) return false;
  uint32_t v = 0;
  for (size_t k = 0; k < digits; ++k) {
    const int d = lowerHexVal(c->p[c->i + k]);
    if (d < 0) return false;
    v = (v << 4) | static_cast<uint32_t>(d);
    if (text != nullptr) text[k] = c->p[c->i + k];
  }
  c->i += digits;
  if (value != nullptr) *value = v;
  return true;
}

bool region(Cursor* c, LoopRegion* r) {
  uint32_t f[8];
  for (size_t k = 0; k < 8; ++k) {
    if (k > 0 && !c->take(',')) return false;
    if (!number(c, &f[k])) return false;
  }
  const uint32_t x = f[0], y = f[1], w = f[2], h = f[3];
  const uint32_t frames = f[4], ms = f[5], bpp = f[6], scale = f[7];
  if (w < kLoopMinSide || h < kLoopMinSide) return false;
  if (x + w > kLoopScreen || y + h > kLoopScreen) return false;
  if (frames < kLoopMinFrames || frames > kLoopMaxFrames) return false;
  if (ms < kLoopMinMs || ms > kLoopMaxMs) return false;
  if (bpp != 4 && bpp != 8) return false;
  if (scale < 1 || scale > kLoopMaxScale || w % scale != 0 || h % scale != 0) return false;
  r->x = static_cast<int16_t>(x);
  r->y = static_cast<int16_t>(y);
  r->w = static_cast<int16_t>(w);
  r->h = static_cast<int16_t>(h);
  r->frames = static_cast<uint8_t>(frames);
  r->ms = static_cast<uint16_t>(ms);
  r->bpp = static_cast<uint8_t>(bpp);
  r->scale = static_cast<uint8_t>(scale);
  return true;
}

bool parseInto(const char* v, size_t len, LoopSpec* s) {
  Cursor c{v, len, 0};
  if (!c.take('1') || !c.take(';')) return false;
  if (!hex(&c, 16, nullptr, s->hash) || !c.take(';')) return false;
  s->hash[16] = '\0';
  if (!number(&c, &s->bytes) || s->bytes > kLoopMaxBytes || !c.take(';')) return false;
  if (!hex(&c, 8, &s->crc, nullptr) || !c.take(';')) return false;
  uint32_t total = 0;  // at most 4 * 3 million: no overflow
  for (;;) {
    if (s->count >= kLoopMaxRegions) return false;
    LoopRegion& r = s->regions[s->count];
    if (!region(&c, &r)) return false;
    total += loopRegionBytes(r);
    ++s->count;
    if (c.atEnd()) break;
    if (!c.take(';')) return false;
  }
  return total == s->bytes;
}

// CRC-32 (reflected polynomial 0xEDB88320), four bits per step: 64 bytes of table.
const uint32_t kCrcNibble[16] = {
    0x00000000, 0x1DB71064, 0x3B6E20C8, 0x26D930AC, 0x76DC4190, 0x6B6B51F4,
    0x4DB26158, 0x5005713C, 0xEDB88320, 0xF00F9344, 0xD6D6A3E8, 0xCB61B38C,
    0x9B64C2B0, 0x86D3D2D4, 0xA00AE278, 0xBDBDF21C,
};

bool validHash(const char* hash) {
  if (hash == nullptr) return false;
  for (size_t k = 0; k < 16; ++k) {
    if (lowerHexVal(hash[k]) < 0) return false;  // also stops at the NUL
  }
  return hash[16] == '\0';
}

}  // namespace

bool parseLoop(const char* v, size_t len, LoopSpec* out) {
  if (out == nullptr) return false;
  out->count = 0;
  if (v == nullptr || len == 0) return false;
  LoopSpec s{};
  if (!parseInto(v, len, &s)) return false;
  *out = s;
  return true;
}

uint32_t loopRowBytes(const LoopRegion& r) {
  const uint32_t scale = r.scale > 0 ? r.scale : 1;
  const uint32_t w = r.w > 0 ? static_cast<uint32_t>(r.w) / scale : 0;
  return (w * r.bpp + 7) / 8;
}

uint32_t loopRegionBytes(const LoopRegion& r) {
  const uint32_t scale = r.scale > 0 ? r.scale : 1;
  const uint32_t rows = r.h > 0 ? static_cast<uint32_t>(r.h) / scale * r.frames : 0;
  const uint32_t palette = r.bpp <= 8 ? 2u << r.bpp : 0;
  return palette + rows * loopRowBytes(r);
}

uint32_t loopCrc(uint32_t crc, const uint8_t* data, size_t n) {
  crc = ~crc;
  for (size_t i = 0; i < n; ++i) {
    crc ^= data[i];
    crc = (crc >> 4) ^ kCrcNibble[crc & 15u];
    crc = (crc >> 4) ^ kCrcNibble[crc & 15u];
  }
  return ~crc;
}

void loopExpandRow(const uint8_t* src, const LoopRegion& r, const uint16_t* pal, uint16_t* out) {
  const int scale = r.scale > 0 ? r.scale : 1;
  const int stored = r.w > 0 ? r.w / scale : 0;
  for (int i = 0; i < stored; ++i) {
    uint8_t idx;
    if (r.bpp == 8) {
      idx = src[i];
    } else {
      const uint8_t b = src[i >> 1];
      idx = (i & 1) ? (b & 0x0F) : (b >> 4);
    }
    const uint16_t color = pal[idx];
    for (int k = 0; k < scale; ++k) *out++ = color;
  }
}

bool loopSpecEqual(const LoopSpec& a, const LoopSpec& b) {
  if (a.count != b.count || a.bytes != b.bytes || a.crc != b.crc) return false;
  if (strncmp(a.hash, b.hash, sizeof(a.hash)) != 0) return false;
  if (a.count > kLoopMaxRegions) return false;
  for (uint8_t i = 0; i < a.count; ++i) {
    const LoopRegion& p = a.regions[i];
    const LoopRegion& q = b.regions[i];
    if (p.x != q.x || p.y != q.y || p.w != q.w || p.h != q.h || p.frames != q.frames ||
        p.ms != q.ms || p.bpp != q.bpp || p.scale != q.scale) {
      return false;
    }
  }
  return true;
}

uint32_t loopFramesDue(uint32_t nowMs, uint32_t* dueMs, uint16_t ms) {
  const int32_t over = static_cast<int32_t>(nowMs - *dueMs);
  if (over < 0) return 0;
  const uint32_t step = ms > 0 ? ms : 1;
  const uint32_t n = 1 + static_cast<uint32_t>(over) / step;
  *dueMs += n * step;
  return n;
}

void LoopFetchPolicy::expire(uint32_t nowMs) {
  while (n_ > 0 && nowMs - starts_[first_] >= kWindowMs) {
    first_ = static_cast<uint8_t>((first_ + 1) % kStartsPerHour);
    --n_;
  }
}

uint32_t LoopFetchPolicy::waitMs() const {
  if (failures_ == 0) return 0;
  uint32_t wait = kFirstWaitMs;
  for (uint8_t k = 1; k < failures_ && wait < kMaxWaitMs; ++k) wait *= 2;
  return wait < kMaxWaitMs ? wait : kMaxWaitMs;
}

bool LoopFetchPolicy::allow(uint32_t nowMs) {
  expire(nowMs);
  if (failures_ != 0 && nowMs - failedMs_ < waitMs()) return false;
  return n_ < kStartsPerHour;
}

void LoopFetchPolicy::onStart(uint32_t nowMs) {
  expire(nowMs);
  if (n_ == kStartsPerHour) {  // callers ask allow() first; never lose the newest start
    first_ = static_cast<uint8_t>((first_ + 1) % kStartsPerHour);
    --n_;
  }
  starts_[(first_ + n_) % kStartsPerHour] = nowMs;
  ++n_;
}

void LoopFetchPolicy::onFailure(uint32_t nowMs) {
  if (failures_ < 0xFF) ++failures_;
  failedMs_ = nowMs;
}

void LoopFetchPolicy::onSuccess() { failures_ = 0; }

void LoopCache::clear() {
  count_ = 0;
  clock_ = 0;
}

int LoopCache::find(const char* hash) const {
  if (hash == nullptr) return -1;
  for (uint8_t i = 0; i < count_; ++i) {
    if (strncmp(entries_[i].hash, hash, sizeof(entries_[i].hash)) == 0) return i;
  }
  return -1;
}

bool LoopCache::add(const char* hash, uint32_t bytes) {
  if (!validHash(hash)) return false;
  int i = find(hash);
  if (i < 0) {
    if (count_ >= kLoopMaxFiles) return false;
    i = count_++;
    memcpy(entries_[i].hash, hash, sizeof(entries_[i].hash));
  }
  entries_[i].bytes = bytes;
  entries_[i].used = ++clock_;
  return true;
}

void LoopCache::remove(const char* hash) {
  const int i = find(hash);
  if (i < 0) return;
  for (uint8_t k = static_cast<uint8_t>(i); k + 1 < count_; ++k) entries_[k] = entries_[k + 1];
  --count_;
}

bool LoopCache::has(const char* hash, uint32_t bytes) const {
  const int i = find(hash);
  return i >= 0 && entries_[i].bytes == bytes;
}

void LoopCache::touch(const char* hash) {
  const int i = find(hash);
  if (i >= 0) entries_[i].used = ++clock_;
}

bool LoopCache::victim(uint32_t need, uint32_t fsFree, const char* keep, char out[17]) const {
  uint32_t sum = 0;
  for (uint8_t i = 0; i < count_; ++i) {
    const uint32_t b = entries_[i].bytes;
    sum = b > 0xFFFFFFFFu - sum ? 0xFFFFFFFFu : sum + b;
  }
  const bool tooMany = count_ >= kLoopMaxFiles;
  const bool tooLarge = sum > kLoopCacheBytes || need > kLoopCacheBytes - sum;
  const bool fsFull = need > fsFree || fsFree - need < kLoopFsReserve;
  if (!tooMany && !tooLarge && !fsFull) return false;
  const int k = find(keep);
  int oldest = -1;
  for (uint8_t i = 0; i < count_; ++i) {
    if (static_cast<int>(i) == k) continue;
    if (oldest < 0 || entries_[i].used < entries_[oldest].used) oldest = i;
  }
  if (oldest < 0 || out == nullptr) return false;
  memcpy(out, entries_[oldest].hash, sizeof(entries_[oldest].hash));
  return true;
}

}  // namespace gb
