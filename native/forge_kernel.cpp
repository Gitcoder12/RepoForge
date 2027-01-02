// RepoForge Native C++20 Blast-Radius & Entropy Security Kernel (v4.0.0 Ability)
// Zero external dependencies; compiled with: g++ -O3 -std=c++20 -Wall -Wextra -Werror
//
// Subcommands:
//   blast-radius <changed_files> <total_files> <dependency_edges> <test_coverage_ratio>
//   entropy-scan <file_path>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>

namespace {

double shannon_entropy(const std::string& s) {
  if (s.empty()) return 0.0;
  std::array<uint64_t, 256> freq{};
  for (unsigned char c : s) {
    ++freq[c];
  }
  double inv_len = 1.0 / static_cast<double>(s.size());
  double h = 0.0;
  for (uint64_t count : freq) {
    if (count > 0) {
      double p = static_cast<double>(count) * inv_len;
      h -= p * std::log2(p);
    }
  }
  return h;
}

int cmd_blast_radius(int argc, char** argv) {
  if (argc != 6) {
    std::cerr << "usage: forge_kernel blast-radius <changed> <total> <edges> <test_ratio>\n";
    return 2;
  }
  long long changed = std::strtoll(argv[2], nullptr, 10);
  long long total = std::strtoll(argv[3], nullptr, 10);
  long long edges = std::strtoll(argv[4], nullptr, 10);
  double test_ratio = std::strtod(argv[5], nullptr);

  if (changed < 0 || total <= 0 || edges < 0 || !std::isfinite(test_ratio)) {
    std::cerr << "invalid blast-radius parameters\n";
    return 2;
  }

  double file_frac = std::clamp(static_cast<double>(changed) / static_cast<double>(total), 0.0, 1.0);
  double edge_factor = std::clamp(std::log10(1.0 + static_cast<double>(edges)) / 3.0, 0.0, 1.0);
  double cov = std::clamp(test_ratio, 0.0, 1.0);
  double score = std::clamp(100.0 * (0.50 * file_frac + 0.30 * edge_factor + 0.20 * (1.0 - cov)), 0.0, 100.0);

  std::string risk = "LOW";
  std::string depth = "partial";
  if (score >= 70.0) {
    risk = "CRITICAL";
    depth = "full";
  } else if (score >= 45.0) {
    risk = "HIGH";
    depth = "full";
  } else if (score >= 20.0) {
    risk = "MEDIUM";
    depth = "half";
  }

  std::cout << std::fixed << std::setprecision(4)
            << "{\"engine\":\"cpp20-forge-kernel\",\"changed_files\":" << changed
            << ",\"total_files\":" << total
            << ",\"dependency_edges\":" << edges
            << ",\"test_coverage_ratio\":" << cov
            << ",\"blast_radius_score\":" << score
            << ",\"risk_tier\":\"" << risk << "\""
            << ",\"recommended_depth\":\"" << depth << "\"}\n";
  return 0;
}

int cmd_entropy_scan(int argc, char** argv) {
  if (argc != 3) {
    std::cerr << "usage: forge_kernel entropy-scan <file_path>\n";
    return 2;
  }
  std::ifstream in(argv[2], std::ios::binary);
  if (!in.is_open()) {
    std::cerr << "failed to open file\n";
    return 1;
  }

  std::string line;
  uint64_t lines = 0;
  uint64_t high_entropy_lines = 0;
  double max_entropy = 0.0;
  uint64_t bytes = 0;
  constexpr uint64_t kMaxBytes = 2 * 1024 * 1024;

  while (std::getline(in, line)) {
    bytes += line.size() + 1;
    if (bytes > kMaxBytes) break;
    ++lines;
    if (line.size() >= 24) {
      double h = shannon_entropy(line);
      if (h > max_entropy) max_entropy = h;
      if (h >= 4.75) ++high_entropy_lines;
    }
  }

  bool safe = (high_entropy_lines == 0);
  std::cout << std::fixed << std::setprecision(4)
            << "{\"engine\":\"cpp20-forge-kernel\",\"lines_scanned\":" << lines
            << ",\"bytes_scanned\":" << bytes
            << ",\"max_line_entropy\":" << max_entropy
            << ",\"high_entropy_lines\":" << high_entropy_lines
            << ",\"safe\":" << (safe ? "true" : "false") << "}\n";
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc < 2) {
    std::cerr << "usage: forge_kernel <blast-radius|entropy-scan> ...\n";
    return 2;
  }
  std::string cmd = argv[1];
  if (cmd == "blast-radius") return cmd_blast_radius(argc, argv);
  if (cmd == "entropy-scan") return cmd_entropy_scan(argc, argv);
  std::cerr << "unknown subcommand: " << cmd << "\n";
  return 2;
}
