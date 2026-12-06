// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <array>
#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <vector>

namespace id1 {
using Word = std::optional<std::uint32_t>;
constexpr std::array<int, 7> offsets{-0x20, -0x10, -8, 0x30, 0x40, 0x48, 0x50};
constexpr std::array<const char*, 13> component_names{
    "base_score", "pointer_reward", "strong_structure_bonus", "sparse_anchor_tail_penalty",
    "anchored_fragmented_split_penalty", "one_sided_anchorless_split_penalty",
    "anchorless_partial_split_penalty", "isolated_split_penalty", "code_blob_penalty",
    "scalar_block_penalty", "text_block_penalty", "clone_penalty", "mirrored_penalty"};
struct Candidate {
    std::uint64_t address = 0;
    std::array<Word, 7> words{};
    Word value;
};
struct Score {
    Candidate candidate;
    bool hard_pass = false;
    std::array<int, 13> components{};
    int anchored_one_sided_penalty = 0, scattered_penalty = 0;
    int baseline_score = 0, negative_count = 0;
    std::size_t family_size = 1, baseline_rank = 0;
    std::string clone_family, layout;
    double model_score = 0;
    double context_score = 0;
};
struct Ranking {
    std::vector<Score> rows; // model order, baseline order breaks display ties only
    std::vector<std::uint64_t> leaders;
    std::string baseline_recommendation = "REJECT";
    std::size_t context_candidates = 0;
};
using Context = std::array<Word, 65>; // -128..+128 bytes, including the value word
using ContextReader = std::function<Context(std::uint64_t)>;
using Checkpoint = std::function<void()>;
std::array<double, 86> features(const Candidate&, const std::array<int, 13>&);
double predict(int baseline, const std::array<double, 86>&);
Ranking rank(const std::vector<Candidate>&, std::uint32_t target_bits,
             const Checkpoint& checkpoint = [] {});
double context_adjustment(const Context&);
void refine(Ranking&, const ContextReader&, const Checkpoint& checkpoint = [] {});
}
