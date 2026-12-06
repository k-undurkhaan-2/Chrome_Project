// Native translation of mvp0_candidate_report.lua and mvp0_frozen_choice.lua.
// Defaults and arithmetic are deliberately fixed to the shipped Single profile.
// SPDX-License-Identifier: GPL-3.0-only
#include "scoring.hpp"
#include "context_model.hpp"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <map>
#include <numeric>
#include <set>
#include <stdexcept>
#include <tuple>

namespace id1 {
namespace {
bool suspicious(Word w) {
    if (!w) return false;
    switch (*w) {
    case 0: case 0x3F800000: case 0xBF800000: case 0x42C80000:
    case 0x43300000: case 0x43320000: case 0x43800000: return true;
    default: return false;
    }
}
bool nonzero(Word w) { return w && *w != 0; }
bool zero(Word w) { return w && *w == 0; }
bool small(Word w) { return nonzero(w) && *w < 0x1000; }
std::uint64_t delta(std::uint32_t a, std::uint32_t b) { return a > b ? a - b : b - a; }
double as_float(std::uint32_t bits) { float f; std::memcpy(&f, &bits, 4); return f; }
bool reasonable(std::uint32_t w) {
    const auto f = std::abs(as_float(w));
    return std::isfinite(f) && f >= 1e-6 && f <= 1e6;
}
bool scalar(std::uint32_t w) {
    const auto h = w >> 24;
    return (h >= 0x3B && h <= 0x42) || (h >= 0xBB && h <= 0xC2) || reasonable(w);
}
std::array<unsigned, 4> bytes(std::uint32_t w) { return {w & 255, (w >> 8) & 255, (w >> 16) & 255, w >> 24}; }
bool printable(unsigned c) { return c >= 32 && c <= 126; }
bool ascii(std::uint32_t w) {
    int count = 0, run = 0, best = 0;
    for (auto b : bytes(w)) { if (printable(b)) { ++count; best = std::max(best, ++run); } else run = 0; }
    return count == 4 || (count >= 3 && best >= 2);
}
bool utf16(std::uint32_t w) {
    const auto b = bytes(w);
    return !b[1] && !b[3] && printable(b[0]) && printable(b[2]);
}
std::set<std::string> chunks(std::uint32_t w) {
    const auto b = bytes(w);
    std::set<std::string> out;
    for (std::size_t n = 2; n <= 3; ++n) for (std::size_t i = 0; i + n <= 4; ++i) {
        std::string s;
        for (std::size_t j = i; j < i + n && printable(b[j]); ++j) s += static_cast<char>(b[j]);
        if (s.size() == n) out.insert(s);
    }
    return out;
}
template<class K> int repeats(const std::map<K, int>& counts) {
    int n = 0; for (const auto& p : counts) n += std::max(0, p.second - 1); return n;
}
int mirrored(const Candidate& c) {
    int a = 0, b = 0;
    for (std::size_t i = 0; i < 3; ++i) {
        a += nonzero(c.words[i]) && c.words[i] == c.words[i + 4];
        b += nonzero(c.words[i]) && c.words[i] == c.words[6 - i];
    }
    return std::max(a, b);
}
enum class Relation { Eq, Page, Region, Near, Far };
Relation relation(std::uint32_t a, std::uint32_t b) {
    if (a == b) return Relation::Eq;
    if ((a >> 12) == (b >> 12)) return Relation::Page;
    if ((a >> 16) == (b >> 16)) return Relation::Region;
    return delta(a, b) <= 0x400 ? Relation::Near : Relation::Far;
}
bool majority(int size, int count) { return count > 0 && size >= std::max(4, static_cast<int>(std::ceil(count * .7))); }
struct Field {
    std::uint32_t value = 0;
    int zone = 0, cluster = -1, page_peers = 0, region_peers = 0, near_peers = 0;
    bool readable = false, address = false, pre_scalar = false, pre_text = false, pointer = false;
};
struct Cluster {
    std::vector<int> members;
    int front = 0, tail = 0;
    std::uint32_t page = 0, region = 0;
    int size() const { return static_cast<int>(members.size()); }
};
struct Layout {
    std::array<Field, 7> fields{};
    int count = 0, align = 0, regions = 0, front = 0, tail = 0;
    int front_clusters = 0, tail_clusters = 0, fns = 0, tns = 0, dominant = 0;
    int anchor = -1, blob = 0, scalar_score = 0, text_score = 0, mirrors = 0;
    int packed = 0, monotonic = 0, cross_page = 0;
    bool dominant_majority = false, dense_status = false, balanced = false, weak = false, strong = false;
    std::string kind = "scattered";
};
Layout analyze(const Candidate& c) {
    Layout a;
    std::vector<int> entries;
    std::map<std::uint32_t, int> pages, regions;
    for (int i = 0; i < 7; ++i) {
        auto& f = a.fields[i];
        f.zone = i < 3 ? 1 : i > 3 ? 2 : 0;
        f.readable = c.words[i].has_value(); f.value = c.words[i].value_or(0);
        f.address = f.readable && f.value >= 0x10000 && !(f.value % 4) && !suspicious(f.value);
        if (!f.address) continue;
        f.pre_scalar = scalar(f.value); f.pre_text = ascii(f.value) || utf16(f.value);
        entries.push_back(i); ++pages[f.value >> 12]; ++regions[f.value >> 16];
    }
    a.count = static_cast<int>(entries.size()); a.mirrors = mirrored(c);
    bool primary[7][7]{}, bridges[7][7]{};
    int same_page = 0, same_region = 0, near = 0, cross_region = 0;
    for (std::size_t x = 0; x < entries.size(); ++x) for (std::size_t y = x + 1; y < entries.size(); ++y) {
        const auto i = entries[x], j = entries[y]; auto& l = a.fields[i]; auto& r = a.fields[j];
        const auto rel = relation(l.value, r.value);
        if (rel == Relation::Page) { ++same_page; ++l.page_peers; ++r.page_peers; primary[i][j] = primary[j][i] = true; }
        if (rel == Relation::Region) { ++same_region; ++l.region_peers; ++r.region_peers; bridges[i][j] = bridges[j][i] = true; }
        if (rel == Relation::Near) { ++near; ++l.near_peers; ++r.near_peers; primary[i][j] = primary[j][i] = true; }
        const bool cross = !(l.zone == 1 && r.zone == 1) && !(l.zone == 2 && r.zone == 2);
        if (cross && (l.value >> 12) == (r.value >> 12)) ++a.cross_page;
        if (cross && (l.value >> 16) == (r.value >> 16)) ++cross_region;
    }
    const auto make_cluster = [&](std::vector<int> members) {
        Cluster k; k.members = std::move(members);
        std::map<std::uint32_t, int> ps, rs;
        for (auto i : k.members) { const auto& f = a.fields[i]; k.front += f.zone == 1; k.tail += f.zone == 2; ++ps[f.value >> 12]; ++rs[f.value >> 16]; }
        int best = 0; for (auto p : ps) if (p.second > best) { best = p.second; k.page = p.first; }
        best = 0; for (auto p : rs) if (p.second > best) { best = p.second; k.region = p.first; }
        return k;
    };
    bool visited[7]{};
    std::vector<Cluster> clusters;
    for (auto i : entries) {
        if (visited[i]) continue;
        std::vector<int> stack{i}, members; visited[i] = true;
        while (!stack.empty()) {
            const auto n = stack.back(); stack.pop_back(); members.push_back(n);
            for (auto j : entries) if (primary[n][j] && !visited[j]) { visited[j] = true; stack.push_back(j); }
        }
        clusters.push_back(make_cluster(members));
    }
    bool merged = true;
    while (merged) {
        merged = false;
        for (std::size_t i = 0; i < clusters.size() && !merged; ++i) for (std::size_t j = i + 1; j < clusters.size(); ++j) {
            auto& l = clusters[i]; const auto& r = clusters[j]; bool bridge = false;
            for (auto x : l.members) for (auto y : r.members) bridge |= bridges[x][y];
            const bool blob = majority(l.size() + r.size(), a.count) && l.front + r.front >= 2 && l.tail + r.tail >= 2;
            if (bridge && !blob) {
                auto members = l.members; members.insert(members.end(), r.members.begin(), r.members.end());
                l = make_cluster(members); clusters.erase(clusters.begin() + static_cast<std::ptrdiff_t>(j)); merged = true; break;
            }
        }
    }
    int dom = -1, front = -1, tail = -1;
    for (int i = 0; i < static_cast<int>(clusters.size()); ++i) {
        const auto& k = clusters[i]; for (auto j : k.members) a.fields[j].cluster = i;
        if (dom < 0 || k.size() > clusters[dom].size() || (k.size() == clusters[dom].size() && k.front + k.tail > clusters[dom].front + clusters[dom].tail)) dom = i;
        if (front < 0 || k.front > clusters[front].front || (k.front == clusters[front].front && k.size() > clusters[front].size())) front = i;
        if (tail < 0 || k.tail > clusters[tail].tail || (k.tail == clusters[tail].tail && k.size() > clusters[tail].size())) tail = i;
        a.front_clusters += k.front > 0; a.tail_clusters += k.tail > 0;
        a.fns += k.front > 0 && k.size() >= 2; a.tns += k.tail > 0 && k.size() >= 2;
    }
    if (front >= 0 && !clusters[front].front) front = -1;
    if (tail >= 0 && !clusters[tail].tail) tail = -1;
    if (dom >= 0) { a.dominant = clusters[dom].size(); a.dominant_majority = majority(a.dominant, a.count); }
    const bool merged_blob = dom >= 0 && clusters[dom].front >= 2 && clusters[dom].tail >= 2 && a.dominant_majority;
    if (merged_blob) a.kind = "single_blob";
    else if (front >= 0 && tail >= 0 && front != tail && (clusters[front].page != clusters[tail].page || clusters[front].region != clusters[tail].region)) a.kind = "front_tail_split";
    for (int i : {3, 0, 1, 2, 4, 5, 6}) {
        const auto& f = a.fields[i]; if (!f.address) continue;
        if ((dom < 0 || a.dominant < 2 || f.cluster != dom) &&
            (tail < 0 || (f.value >> 12) != clusters[tail].page || (f.value >> 16) != clusters[tail].region) &&
            (tail < 0 || f.cluster != tail || clusters[f.cluster].size() == 1) && !f.pre_scalar && !f.pre_text) { a.anchor = i; break; }
    }
    bool front_outside = false;
    for (auto i : entries) front_outside |= tail >= 0 && a.fields[i].zone == 1 && a.fields[i].cluster != tail;
    if (a.kind == "scattered" && tail >= 0 && front_outside && a.anchor >= 0) a.kind = "anchor_plus_tail_cluster";
    a.dense_status = a.fields[3].address && dom >= 0 && a.fields[3].cluster == dom && a.dominant >= 2;
    std::set<int> coherent;
    if (a.kind == "front_tail_split" || a.kind == "anchor_plus_tail_cluster") { if (front >= 0) coherent.insert(front); if (tail >= 0) coherent.insert(tail); }
    else if (a.kind == "scattered") for (int i = 0; i < static_cast<int>(clusters.size()); ++i) if (clusters[i].size() >= 2) coherent.insert(i);
    std::set<std::uint32_t> pointer_regions;
    for (auto i : entries) {
        auto& f = a.fields[i];
        f.pointer = i == a.anchor || (coherent.count(f.cluster) && (a.kind != "scattered" || (!f.pre_scalar && !f.pre_text)));
        if (f.pointer) { ++a.align; a.front += f.zone == 1; a.tail += f.zone == 2; pointer_regions.insert(f.value >> 16); }
    }
    a.regions = static_cast<int>(pointer_regions.size());
    a.balanced = a.front >= 2 && a.tail >= 2 && std::abs(a.front - a.tail) <= 2;
    a.weak = a.kind == "front_tail_split" && a.dominant == 1 && a.align <= 3 && !(a.fns && a.tns);
    a.strong = a.kind == "front_tail_split" && (a.dominant >= 2 || a.align >= 4 || a.regions >= 3 || (a.fns && a.tns));
    std::vector<std::uint32_t> values; for (auto i : entries) values.push_back(a.fields[i].value);
    if (!values.empty()) {
        a.monotonic = 1; int run = 1, last = 0;
        for (std::size_t i = 1; i < values.size(); ++i) {
            const int sign = values[i] > values[i - 1] ? 1 : values[i] < values[i - 1] ? -1 : 0;
            if (sign && delta(values[i], values[i - 1]) <= 0x400) { run = !last || last == sign ? run + 1 : 2; last = sign; } else { run = 1; last = 0; }
            a.monotonic = std::max(a.monotonic, run);
        }
        std::sort(values.begin(), values.end()); a.packed = 1; run = 1;
        for (std::size_t i = 1; i < values.size(); ++i) { run = delta(values[i], values[i - 1]) <= 0x400 ? run + 1 : 1; a.packed = std::max(a.packed, run); }
    }
    int clustered = 0, max_page = 0, max_region = 0;
    for (auto p : pages) { if (p.second >= 2) clustered += p.second; max_page = std::max(max_page, p.second); }
    for (auto p : regions) max_region = std::max(max_region, p.second);
    a.blob = same_page * 4 + same_region * 2 + near * 2 + a.cross_page * 4 + cross_region * 2 +
        std::max(0, a.packed - 1) * 3 + std::max(0, a.monotonic - 1) * 3 + std::max(0, clustered - 1) * 2 +
        std::max(0, max_page - 1) * 2 + std::max(0, max_region - 2) + (merged_blob ? 10 : 0) +
        (a.dense_status ? 2 : 0) + (a.packed >= 3 ? 2 : 0) + (a.monotonic >= 3 ? 2 : 0);
    int scalar_count = 0, text_count = 0, utf_count = 0;
    std::vector<double> floats;
    std::map<std::uint32_t, int> high_bytes;
    std::map<std::string, int> float_buckets, text_chunks;
    for (int i = 0; i < 7; ++i) {
        const auto& f = a.fields[i]; if (!f.readable || !f.value) continue;
        const bool strong_pointer = f.pointer && ((f.cluster >= 0 && clusters[f.cluster].size() >= 2) || i == a.anchor);
        if (!strong_pointer && (suspicious(f.value) || f.pre_scalar)) {
            ++scalar_count; ++high_bytes[f.value >> 24];
            if (reasonable(f.value)) { const auto v = as_float(f.value); floats.push_back(v); char buf[64]; std::snprintf(buf, sizeof(buf), "%.3f", v); ++float_buckets[buf]; }
        }
        if (!strong_pointer && (ascii(f.value) || utf16(f.value))) {
            text_count += ascii(f.value); utf_count += utf16(f.value);
            for (const auto& s : chunks(f.value)) ++text_chunks[s];
        }
    }
    int opposed = 0, smooth = 0;
    for (std::size_t i = 0; i < floats.size(); ++i) for (std::size_t j = i + 1; j < floats.size(); ++j) {
        const auto l = floats[i], r = floats[j], tolerance = std::max(.05, .1 * std::max(std::abs(l), std::abs(r)));
        opposed += l * r < 0 && std::abs(l + r) <= tolerance; smooth += std::abs(l - r) <= tolerance;
    }
    a.scalar_score = 2 * scalar_count + 3 * opposed + 2 * smooth + 2 * (repeats(high_bytes) + repeats(float_buckets)) + (a.align <= 1 ? 3 : 0);
    a.text_score = 3 * text_count + 2 * utf_count + 2 * repeats(text_chunks) + (a.align == 0 ? 3 : 0);
    if (text_count < 2 && !repeats(text_chunks) && !utf_count) a.text_score = 0;
    return a;
}
// Six object fields need at most six counters. Fixed storage avoids per-field
// tree allocations; only counts (not map iteration order) are consumed below.
struct ObjectCounts {
    std::array<std::pair<std::uint32_t, int>, 6> entries{};
    std::size_t used = 0;
    int add(std::uint32_t key) {
        for (std::size_t i = 0; i < used; ++i) if (entries[i].first == key) return ++entries[i].second;
        entries[used++] = {key, 1};
        return 1;
    }
    int repeated(bool groups) const {
        int total = 0;
        for (std::size_t i = 0; i < used; ++i)
            total += groups ? entries[i].second > 1 : entries[i].second - 1;
        return total;
    }
};
int base_score(const Candidate& c, std::uint32_t target, int& negatives) {
    int score = c.value && *c.value == target ? 10 : 0;
    negatives = c.value && *c.value == target ? 0 : 1;
    for (int i : {0, 1, 2, 4, 5, 6}) {
        score += nonzero(c.words[i]) ? 2 : 0;
        score += c.words[i] && !suspicious(c.words[i]) ? 2 : 0;
    }
    score += nonzero(c.words[3]) ? 3 : 0;
    score += small(c.words[3]) ? 1 : 0;
    score += c.words[3] && !suspicious(c.words[3]) ? 2 : 0;
    const auto subtract = [&](bool condition, int penalty, bool reason = true) {
        if (condition) { score -= penalty; negatives += reason; }
    };
    subtract(zero(c.words[0]) && zero(c.words[1]) && zero(c.words[2]), 8);
    subtract(zero(c.words[4]) && zero(c.words[5]) && zero(c.words[6]), 8);
    // The original Lua ipairs list stops at its first missing observation.
    int floatlike = 0;
    for (int i = 1; i < 7 && c.words[i]; ++i) floatlike += suspicious(c.words[i]);
    subtract(floatlike >= 3, 10); subtract(floatlike >= 5, 15);
    subtract(c.words[2] == Word(target) && c.value == Word(target), 6);
    int front = 0, tail = 0, dense = 0, near = 0;
    std::array<std::uint32_t, 6> pointers{};
    std::size_t pointer_count = 0;
    ObjectCounts counts, buckets;
    for (int i : {0, 1, 2, 4, 5, 6}) {
        const auto w = c.words[i].value_or(0); if (w) counts.add(w);
        if (w >= 0x10000 && !suspicious(w)) { if (i < 3) ++front; else ++tail; pointers[pointer_count++] = w; dense = std::max(dense, buckets.add(w >> 12)); }
    }
    std::sort(pointers.begin(), pointers.begin() + pointer_count);
    for (std::size_t i = 1; i < pointer_count; ++i) near += delta(pointers[i], pointers[i - 1]) <= 0x400;
    const auto count = front + tail;
    const bool balanced = front > 0 && tail > 0 && std::abs(front - tail) <= 1;
    const int groups = counts.repeated(true), duplicates = counts.repeated(false), mirrors = mirrored(c);
    const bool clone = groups >= 1 && duplicates >= 2;
    const bool mirror = mirrors >= 2;
    const bool blob = count >= 4 && buckets.used <= 2 && (near >= 2 || dense >= 3);
    score += balanced ? 1 : 0;
    subtract(count >= 4 && (!front || !tail || std::abs(front - tail) >= 2), 1);
    subtract(clone, 1, false); subtract(groups >= 2 || duplicates >= 3, 2, false);
    subtract(mirror, 1, false); subtract(mirrors >= 3, 2, false);
    subtract(blob, 1, false); subtract(count >= 5 && buckets.used <= 2 && (near >= 3 || dense >= 4), 2, false);
    subtract(small(c.words[3]) && !balanced && (count < 4 || clone || mirror || blob), 1, false);
    return score;
}
std::string count_bucket(int n) { return n < 3 ? std::to_string(n) : "3+"; }
std::string score_bucket(int n, int mid = 10, int high = 14) { return n < 6 ? "0" : n < mid ? "low" : n < high ? "medium" : "high"; }
std::string family(const Layout& a) {
    return "layout:" + a.kind + "|fptr:" + count_bucket(a.front) + "|tptr:" + count_bucket(a.tail) +
        "|align:" + count_bucket(a.align) + "|preg:" + count_bucket(a.regions) + "|dom:" +
        (a.dominant <= 1 ? "1" : a.dominant < 4 ? std::to_string(a.dominant) : "4+") +
        "|fns:" + count_bucket(a.fns) + "|tns:" + count_bucket(a.tns) + "|scalar:" + score_bucket(a.scalar_score) +
        "|text:" + score_bucket(a.text_score) + "|blob:" + score_bucket(a.blob, 12, 18) + "|mirror:" + count_bucket(a.mirrors);
}
int penalty(int n) { return n < 6 ? 0 : n < 10 ? 3 : n < 14 ? 6 : 10; }
void adjust(Score& s, const Layout& a) {
    const bool split = a.kind == "front_tail_split", anchor_tail = a.kind == "anchor_plus_tail_cluster";
    const bool anchored = a.anchor >= 0, two = a.fns > 0 && a.tns > 0, one = (a.fns > 0) != (a.tns > 0);
    int reward = 0;
    if (a.align >= 3) {
        if (a.weak) reward = 0;
        else if (a.strong && a.front >= 2 && a.tail >= 2) reward = 3 + (a.regions >= 3) + (a.dominant >= 2 || two);
        else if (anchor_tail && a.tail_clusters >= 1 && a.tail >= 2 && (a.front >= 1 || anchored)) reward = 3;
        else if (a.balanced) reward = 2;
        else if (a.regions >= 2) reward = 1;
        if (reward && a.regions >= 2 && a.regions <= 5 && !a.strong) ++reward;
        if (reward && anchored) ++reward;
        if (a.kind == "scattered" || (split && !two && a.dominant <= 2 && a.align <= 3)) reward = std::min(reward, 1);
        else if (anchor_tail && a.align <= 3 && a.regions <= 2 && a.dominant <= 2) reward = std::min(reward, 2);
        if (a.kind == "single_blob" && a.blob >= 18) reward = 0;
        reward = std::min(reward, 5);
    }
    auto& v = s.components;
    v[1] = reward;
    v[2] = (split || anchor_tail) && anchored && two && a.align >= 5 && a.regions >= 3 ? 1 : 0;
    if (anchor_tail && anchored && a.align <= 3 && a.regions <= 2 && a.dominant <= 2)
        v[3] = two && reward <= 2 && !v[2] ? 4 : a.align == 3 && a.regions == 2 ? 3 : 2;
    if (split && anchored && !a.fns && !a.tns && a.dominant <= 1 && a.align <= 3)
        v[4] = a.regions <= 2 && a.align <= 2 && !reward && !v[2] ? 5 : a.regions <= 3 ? 3 : 2;
    if (split && !anchored && one && a.dominant <= 2 && a.align <= 3 && a.regions <= 2 && reward <= 1 && !v[2]) v[5] = 3;
    if (split && anchored && one && a.dominant <= 2 && a.align <= 4 && a.regions <= 3 && reward <= 2 && !v[2])
        s.anchored_one_sided_penalty = a.align <= 3 && a.regions <= 2 && reward <= 1 ? 3 : 2;
    if (a.kind == "scattered" && a.align <= 1 && a.regions <= 1 && a.dominant <= 1 && !a.fns && !a.tns && !reward) s.scattered_penalty = 2;
    if ((split || anchor_tail) && !anchored && !two && (a.align <= 3 || a.regions <= 2)) {
        v[6] = split && a.dominant <= 2 && reward <= 1 && a.align <= 3 && a.regions <= 2 ? 2 : 1;
    }
    v[7] = split && !a.fns && !a.tns && !anchored && (a.align <= 2 || a.regions <= 2) ? 2 : 0;
    if (split || anchor_tail) v[8] = a.blob >= 6 ? 3 : 0;
    else v[8] = a.blob >= 18 ? 10 : a.blob >= 12 || a.packed >= 3 || a.monotonic >= 3 ? 6 : a.blob >= 6 ? 3 : 0;
    v[9] = penalty(a.scalar_score); v[10] = penalty(a.text_score);
    if ((split && a.front_clusters && a.tail_clusters) || (anchor_tail && a.tail_clusters && anchored)) {
        v[9] = std::min(v[9], 3); v[10] = std::min(v[10], 3);
    }
    v[11] = s.family_size >= 6 ? 10 : s.family_size >= 4 ? 6 : s.family_size >= 2 ? 3 : 0;
    if (v[11] && (a.kind == "single_blob" || a.scalar_score >= 10 || a.text_score >= 10)) v[11] += 2;
    if (v[11] && a.kind == "scattered" && a.align <= 2 && (s.family_size >= 4 || a.scalar_score >= 6 || a.text_score >= 6)) v[11] += 2;
    v[12] = s.family_size >= 2 && a.mirrors >= 2 ? 4 : 0;
    s.baseline_score = v[0] + v[1] + v[2] - s.anchored_one_sided_penalty - s.scattered_penalty;
    for (std::size_t i = 3; i < v.size(); ++i) s.baseline_score -= v[i];
}
bool baseline_less(const Score& a, const Score& b) {
    return std::make_tuple(-a.baseline_score, a.family_size, -a.components[1], a.components[7], a.components[8], a.components[9], a.components[10], a.components[11], a.components[12], a.negative_count, a.candidate.address) <
           std::make_tuple(-b.baseline_score, b.family_size, -b.components[1], b.components[7], b.components[8], b.components[9], b.components[10], b.components[11], b.components[12], b.negative_count, b.candidate.address);
}
} // namespace

std::array<double, 86> features(const Candidate& c, const std::array<int, 13>& components) {
    std::array<double, 86> f{}; std::size_t n = 0;
    for (auto v : components) f[n++] = v / 64.;
    for (int kind = 0; kind < 4; ++kind) for (auto w : c.words)
        f[n++] = kind == 0 ? !w : kind == 1 ? zero(w) : nonzero(w) && *w % (kind == 2 ? 4 : 8) == 0;
    std::uint32_t low = UINT32_MAX, high = 0;
    for (auto w : c.words) if (w) { low = std::min(low, *w); high = std::max(high, *w); }
    const double span = high >= low ? static_cast<double>(high) - low : 0;
    for (int kind = 0; kind < 2; ++kind) for (int i = 0; i < 6; ++i) for (int j = i + 1; j < 7; ++j) {
        double v = 0;
        if (c.words[i] && c.words[j]) { const double d = static_cast<double>(delta(*c.words[i], *c.words[j])); v = kind == 0 ? (span ? d / span : 0) : (d ? std::log2(1 + d) / 32 : 0); }
        f[n++] = v;
    }
    if (c.words[0] && c.words[1] && c.words[2] && c.words[4] && c.words[5] && c.words[6]) {
        const double fs = std::max({*c.words[0], *c.words[1], *c.words[2]}) - std::min({*c.words[0], *c.words[1], *c.words[2]});
        const double ts = std::max({*c.words[4], *c.words[5], *c.words[6]}) - std::min({*c.words[4], *c.words[5], *c.words[6]});
        double cross = 0; for (int i = 0; i < 3; ++i) for (int j = 4; j < 7; ++j) cross += static_cast<double>(delta(*c.words[i], *c.words[j]));
        f[n++] = span ? fs / span : 0; f[n++] = span ? ts / span : 0; f[n] = cross ? cross / (cross + 3 * (fs + ts)) : 0;
    }
    return f;
}

double predict(int baseline, const std::array<double, 86>& row) {
    // conditional_choice_linear_ridge_0.1, frozen model SHA-256:
    // b8ff942bca7aaac2160d54b69c5999b259ba7b974aebbf057f792ceadb25ed50
    static constexpr std::array<double, 86> linear{
        0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
        -0.04185142378035598,-0.06771922802089048,-0.00622352891859302,
        0.5936235605996362,-0.006652864232876807,-0.0174992913533556,-0.004730253282979716,
        0.25507185985768654,0.2007230796201299,0.1494841270469366,-0.2647846663971785,
        0.24774728515570832,0.2553876151893862,0.2521325483974782,
        0.33796579499960666,0.28000856423667614,0.25158245480022123,-0.2232097853558555,
        0.27053789626150115,0.30687980687150856,0.2866850587724443,
        -0.10246351527698003,-0.12998237080131989,0.43895383717851355,-0.13690432679890066,
        -0.12160376233114913,-0.3258254547191962,-0.2556864793331882,0.07280079193682956,
        -0.1647449505897651,-0.13057200151681797,-0.32962447966291447,0.07181435672703122,
        -0.22810623121838572,-0.2172269940170922,-0.3968732806501386,0.045104078635558,
        0.025667409782162812,0.2863329654200692,-0.1448701327311621,-0.4303849686893388,
        -0.43014441175294876,0.0067934578936346,0.0055779691786561,0.04354872802473873,
        0.010807698746894799,-0.017956126731847256,-0.01361096201914694,-0.33823417805078154,
        -0.025735276688472766,0.07081006706304578,0.0842340545181087,0.06667390951150501,
        -0.025336592662750075,0.059488545349060534,0.09130654954671819,0.05790062048367999,
        0.018638917038562224,0.0026263764087268754,0.03223596965883441,-0.5588445007623472,
        -0.8364179236442725,-0.8865476622864843,-0.24406618270574393,-0.5026997565867246,
        0.14617275893414625};
    double sum = 0, correction = 0;
    for (std::size_t i = 0; i < row.size(); ++i) {
        const double term = row[i] * linear[i], next = sum + term;
        correction += std::abs(sum) >= std::abs(term) ? (sum - next) + term : (term - next) + sum; sum = next;
    }
    const double result = baseline / 8. + (sum + correction);
    if (!std::isfinite(result)) throw std::runtime_error("NONFINITE_MODEL_SCORE");
    return result;
}
Ranking rank(const std::vector<Candidate>& candidates, std::uint32_t target_bits, const Checkpoint& checkpoint) {
    Ranking result;
    std::vector<Layout> layouts; layouts.reserve(candidates.size()); result.rows.reserve(candidates.size());
    std::map<std::string, std::size_t> counts;
    for (const auto& c : candidates) {
        checkpoint(); const auto a = analyze(c); Score s; s.candidate = c;
        s.hard_pass = c.value && *c.value == target_bits; s.components[0] = base_score(c, target_bits, s.negative_count);
        s.clone_family = family(a); s.layout = a.kind; ++counts[s.clone_family];
        layouts.push_back(a); result.rows.push_back(std::move(s));
    }
    for (std::size_t i = 0; i < result.rows.size(); ++i) {
        checkpoint(); auto& s = result.rows[i]; s.family_size = counts.at(s.clone_family); adjust(s, layouts[i]);
        s.model_score = predict(s.baseline_score, features(s.candidate, s.components));
    }
    checkpoint();
    // Rank lightweight indices instead of moving every large Score twice.
    std::vector<std::size_t> order(result.rows.size());
    std::iota(order.begin(), order.end(), 0);
    std::sort(order.begin(), order.end(), [&](auto a, auto b) { checkpoint(); return baseline_less(result.rows[a], result.rows[b]); });
    for (std::size_t i = 0; i < order.size(); ++i) { checkpoint(); result.rows[order[i]].baseline_rank = i + 1; }
    // Recommendation is informational; execution uses only the model leader's hard filter.
    if (!result.rows.empty()) {
        const auto& best = result.rows[order.front()]; const int gap = best.baseline_score - (order.size() > 1 ? result.rows[order[1]].baseline_score : 0);
        bool object = true; for (int i : {0, 1, 2, 4, 5, 6}) object &= nonzero(best.candidate.words[i]);
        const auto& v = best.components;
        result.baseline_recommendation = best.baseline_score >= 30 && gap >= 10 && object && v[1] > 0 && !v[8] && !v[9] && !v[10] && !v[11] && !v[12] ? "ACCEPT" : best.baseline_score >= 20 ? "REVIEW" : "REJECT";
    }
    std::sort(result.rows.begin(), result.rows.end(), [&](const auto& a, const auto& b) { checkpoint(); return a.model_score != b.model_score ? a.model_score > b.model_score : a.baseline_rank < b.baseline_rank; });
    if (!result.rows.empty()) for (const auto& row : result.rows) { checkpoint(); if (result.rows.front().model_score - row.model_score <= 1e-10) result.leaders.push_back(row.candidate.address); }
    return result;
}

double context_adjustment(const Context& context) {
    double sum = 0, correction = 0;
    for (const auto& term : context_model::weights) {
        const auto w = context[term.index];
        const double f = w ? as_float(*w) : 0;
        const std::array<bool, 7> values{!w, zero(w), w && *w == 1,
            w && *w > 0 && *w <= 65535, w && *w > 65535 && *w % 4 == 0,
            w && std::isfinite(f) && f > 0 && f <= 1,
            w && std::isfinite(f) && std::abs(f) > 1 && std::abs(f) <= 10000};
        for (std::size_t j = 0; j < values.size(); ++j) if (values[j]) {
            const double value = term.coefficients[j], next = sum + value;
            correction += std::abs(sum) >= std::abs(value) ? (sum - next) + value : (value - next) + sum;
            sum = next;
        }
    }
    const auto result = sum + correction;
    if (!std::isfinite(result)) throw std::runtime_error("NONFINITE_CONTEXT_SCORE");
    return result;
}

void refine(Ranking& result, const ContextReader& read_context, const Checkpoint& checkpoint) {
    checkpoint();
    if (result.rows.empty()) return;
    const double maximum = result.rows.front().model_score;
    std::size_t count = 0;
    for (const auto& row : result.rows) {
        checkpoint();
        if (maximum - row.model_score > context_model::band + 1e-10) break;
        ++count;
    }
    if (count < 2) return; // A single band member cannot change its rank.
    for (std::size_t i = 0; i < count; ++i) {
        checkpoint();
        auto& row = result.rows[i];
        const auto context = read_context(row.candidate.address);
        checkpoint();
        for (auto word : context) if (!word) throw std::runtime_error("INCOMPLETE_CONTEXT");
        if (context[32] != row.candidate.value) throw std::runtime_error("CONTEXT_VALUE_CHANGED");
        row.context_score = row.model_score + context_adjustment(context);
    }
    std::sort(result.rows.begin(), result.rows.begin() + count, [&](const auto& a, const auto& b) {
        checkpoint();
        return a.context_score != b.context_score ? a.context_score > b.context_score : a.baseline_rank < b.baseline_rank;
    });
    result.leaders.clear();
    for (std::size_t i = 0; i < count; ++i) {
        checkpoint();
        if (result.rows.front().context_score - result.rows[i].context_score <= 1e-10)
            result.leaders.push_back(result.rows[i].candidate.address);
    }
    result.context_candidates = count;
}
} // namespace id1
