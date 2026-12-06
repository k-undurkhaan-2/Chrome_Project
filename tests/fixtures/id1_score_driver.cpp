// Offline diagnostic executable; not linked into the product DLL.
#include "id1/scoring.hpp"
#include "vendor/nlohmann/json.hpp"
#include <chrono>
#include <iostream>
#include <map>
using Json = nlohmann::json;
int main() {
    try {
        std::string line;
        while (std::getline(std::cin, line)) {
            const auto request = Json::parse(line); std::vector<id1::Candidate> candidates;
            for (const auto& row : request.at("candidates")) {
                id1::Candidate c; c.address = row.at("address").get<std::uint64_t>();
                for (std::size_t i = 0; i < 7; ++i) if (!row.at("words").at(i).is_null()) c.words[i] = row.at("words").at(i).get<std::uint32_t>();
                if (!row.at("value").is_null()) c.value = row.at("value").get<std::uint32_t>();
                candidates.push_back(c);
            }
#ifndef ID1_BASELINE_DRIVER
            std::map<std::uint64_t, id1::Context> contexts;
            if (request.contains("contexts")) for (const auto& row : request.at("contexts")) {
                id1::Context context;
                if (row.at("words").size() != context.size()) throw std::runtime_error("CONTEXT_WIDTH");
                for (std::size_t i = 0; i < context.size(); ++i)
                    if (!row.at("words").at(i).is_null()) context[i] = row.at("words").at(i).get<std::uint32_t>();
                contexts.emplace(row.at("address").get<std::uint64_t>(), context);
            }
#endif
            const int repeats = request.value("repeats", 1), warmup = request.value("warmup", 0);
            if (repeats < 1 || repeats > 31 || warmup < 0 || warmup > 5) throw std::runtime_error("REPETITIONS");
            id1::Ranking result;
            Json times = Json::array();
            for (int i = -warmup; i < repeats; ++i) {
                const auto start = std::chrono::steady_clock::now();
                auto ranked = id1::rank(candidates, request.value("target_bits", 0x42C80000u));
#ifndef ID1_BASELINE_DRIVER
                if (request.value("refine", false)) id1::refine(ranked, [&](auto address) { return contexts.at(address); });
#endif
                const auto end = std::chrono::steady_clock::now();
                if (i >= 0) times.push_back(std::chrono::duration<double, std::milli>(end - start).count());
                result = std::move(ranked);
            }
            Json out{{"rows", Json::array()}, {"leaders", result.leaders}, {"recommendation", result.baseline_recommendation}, {"rank_ms", times}};
#ifndef ID1_BASELINE_DRIVER
            out["context_candidates"] = result.context_candidates;
            out["context_adjustments"] = Json::array();
            for (const auto& entry : contexts) out["context_adjustments"].push_back({
                {"address", entry.first}, {"adjustment", id1::context_adjustment(entry.second)}});
#endif
            if (request.value("details", true)) for (const auto& s : result.rows) out["rows"].push_back({
                {"address", s.candidate.address}, {"components", s.components}, {"score", s.baseline_score},
                {"model", s.model_score}, {"hard_pass", s.hard_pass}, {"family", s.clone_family},
                {"family_size", s.family_size}, {"baseline_rank", s.baseline_rank}, {"negative_count", s.negative_count},
                {"features", id1::features(s.candidate, s.components)}});
            std::cout << out.dump() << '\n';
        }
        return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
