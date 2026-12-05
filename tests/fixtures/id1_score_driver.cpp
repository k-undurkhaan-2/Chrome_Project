// Offline diagnostic executable; not linked into the product DLL.
#include "id1/scoring.hpp"
#include "vendor/nlohmann/json.hpp"
#include <iostream>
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
            const auto result = id1::rank(candidates, request.value("target_bits", 0x42C80000u));
            Json out{{"rows", Json::array()}, {"leaders", result.leaders}, {"recommendation", result.baseline_recommendation}};
            for (const auto& s : result.rows) out["rows"].push_back({
                {"address", s.candidate.address}, {"components", s.components}, {"score", s.baseline_score},
                {"model", s.model_score}, {"hard_pass", s.hard_pass}, {"family", s.clone_family},
                {"family_size", s.family_size}, {"baseline_rank", s.baseline_rank}, {"negative_count", s.negative_count},
                {"features", id1::features(s.candidate, s.components)}});
            std::cout << out.dump() << '\n';
        }
        return 0;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
