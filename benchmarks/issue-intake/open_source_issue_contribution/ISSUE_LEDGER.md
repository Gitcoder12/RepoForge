# RepoForge External Issue Intake — Run Log

> Snapshot only. RepoForge collected the issue backlog; it has not yet repaired, closed, assigned, or commented on any issue.

## Target
- Repository: https://github.com/codepiyusss/open_source_issue_contribution
- Default branch: `main`
- Collection mode: all states, paginated, 100 API records per page
- Snapshot date: 2026-12-18
- Report owner: RepoForge benchmark record

## Collection result
- Issues collected: **145**
- Open issues: **27**
- Closed issues: **118**
- Pull requests excluded: **159**
- API pages read: **5 populated/terminal pages** (the last page is short; a subsequent empty page confirmed completion where available)
- Upstream mutations: **0**
- Files changed in target repository: **0**
- Fixes applied: **0**
- Tests executed against target: **0**

## Status meanings
- `not_started`: collected but not yet triaged or worked.
- Future statuses should include `triaged`, `in_progress`, `fixed_unverified`, `fixed_verified`, `blocked`, `duplicate`, `wont_fix`, or `needs_maintainer`.

## Work completed
- Read the repository contribution guide.
- Retrieved all issue API pages and filtered pull requests from the mixed Issues endpoint.
- Captured issue number, title, state, URL, labels, assignees, timestamps, and milestone.
- Preserved the upstream repository unchanged.

## Remaining work
1. Create/use an authorized fork and dedicated `repoforge` branch.
2. Recheck live issue state before triage; this snapshot can become stale.
3. Respect the repository's contributor-claim and maintainer-assignment rules.
4. Triage each issue, detect duplicates and already-fixed work, then select one permitted issue at a time.
5. Reproduce, patch, and test each selected issue in isolation.
6. Record per-issue changed files, patch/commit, test commands, results, and blockers.
7. Update this ledger as work progresses; never mark an issue fixed without reproducible evidence.

## Complete issue ledger
| # | State | Labels | Title | Current RepoForge status |
|---:|---|---|---|---|
| 1 | closed | bug, good first issue, easy | [Bug: count_words counts extra spaces as words](https://github.com/codepiyusss/open_source_issue_contribution/issues/1) | not_started |
| 2 | closed | bug, good first issue, easy | [Bug: count_words returns 1 for an empty string](https://github.com/codepiyusss/open_source_issue_contribution/issues/2) | not_started |
| 3 | closed | bug, good first issue, easy | [Bug: count_lines counts a phantom line after a trailing newline](https://github.com/codepiyusss/open_source_issue_contribution/issues/3) | not_started |
| 4 | closed | bug, good first issue, easy | [Bug: miles_to_km divides instead of multiplies](https://github.com/codepiyusss/open_source_issue_contribution/issues/4) | not_started |
| 5 | closed | bug, good first issue, easy | [Bug: generated password is one character too short](https://github.com/codepiyusss/open_source_issue_contribution/issues/5) | not_started |
| 6 | closed | bug, good first issue, easy | [Bug: password generator does not validate length](https://github.com/codepiyusss/open_source_issue_contribution/issues/6) | not_started |
| 7 | closed | bug, good first issue, easy | [Bug: invalid JSON shows a raw traceback](https://github.com/codepiyusss/open_source_issue_contribution/issues/7) | not_started |
| 8 | closed | bug, good first issue, easy | [Bug: JSON formatter escapes non-ASCII characters](https://github.com/codepiyusss/open_source_issue_contribution/issues/8) | not_started |
| 9 | closed | bug, good first issue, easy | [Bug: is_palindrome is case-sensitive](https://github.com/codepiyusss/open_source_issue_contribution/issues/9) | not_started |
| 10 | closed | bug, good first issue, medium | [Bug: is_palindrome does not ignore spaces and punctuation](https://github.com/codepiyusss/open_source_issue_contribution/issues/10) | not_started |
| 11 | closed | bug, good first issue, easy | [Bug: reverse_words creates empty words for extra spaces](https://github.com/codepiyusss/open_source_issue_contribution/issues/11) | not_started |
| 12 | closed | bug, good first issue, medium | [Security: password generator should use the secrets module](https://github.com/codepiyusss/open_source_issue_contribution/issues/12) | not_started |
| 13 | closed | good first issue, easy, feature | [Feature: add kg_to_lbs and lbs_to_kg](https://github.com/codepiyusss/open_source_issue_contribution/issues/13) | not_started |
| 14 | closed | good first issue, easy, feature | [Feature: add meters to feet and feet to meters](https://github.com/codepiyusss/open_source_issue_contribution/issues/14) | not_started |
| 15 | closed | good first issue, easy, feature | [Feature: add liters to gallons conversion](https://github.com/codepiyusss/open_source_issue_contribution/issues/15) | not_started |
| 16 | closed | good first issue, easy, feature | [Feature: add --sort-keys flag to the json command](https://github.com/codepiyusss/open_source_issue_contribution/issues/16) | not_started |
| 17 | closed | good first issue, easy, feature | [Feature: add --indent option to the json command](https://github.com/codepiyusss/open_source_issue_contribution/issues/17) | not_started |
| 18 | closed | good first issue, medium, feature | [Feature: read JSON from a file or stdin](https://github.com/codepiyusss/open_source_issue_contribution/issues/18) | not_started |
| 19 | closed | good first issue, medium, feature | [Feature: add --file option to the wc command](https://github.com/codepiyusss/open_source_issue_contribution/issues/19) | not_started |
| 20 | closed | good first issue, easy, feature | [Feature: expose --no-digits in the password command](https://github.com/codepiyusss/open_source_issue_contribution/issues/20) | not_started |
| 21 | closed | good first issue, easy, feature | [Feature: add --count to the password command](https://github.com/codepiyusss/open_source_issue_contribution/issues/21) | not_started |
| 22 | closed | good first issue, medium, feature | [Feature: add a timer command](https://github.com/codepiyusss/open_source_issue_contribution/issues/22) | not_started |
| 23 | closed | good first issue, medium, feature | [Feature: add a slugify command](https://github.com/codepiyusss/open_source_issue_contribution/issues/23) | not_started |
| 24 | closed | good first issue, easy, feature | [Feature: add a base64 encode/decode command](https://github.com/codepiyusss/open_source_issue_contribution/issues/24) | not_started |
| 25 | closed | good first issue, easy, feature | [Feature: add a UUID generator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/25) | not_started |
| 26 | closed | medium, feature | [Feature: add a caesar cipher command](https://github.com/codepiyusss/open_source_issue_contribution/issues/26) | not_started |
| 27 | closed | medium, feature | [Feature: add a top-words command](https://github.com/codepiyusss/open_source_issue_contribution/issues/27) | not_started |
| 28 | closed | good first issue, easy, tests | [Tests: add CLI tests for wc, convert, password and json](https://github.com/codepiyusss/open_source_issue_contribution/issues/28) | not_started |
| 29 | closed | good first issue, easy, tests | [Tests: add edge cases for temperature conversion](https://github.com/codepiyusss/open_source_issue_contribution/issues/29) | not_started |
| 30 | closed | good first issue, easy, tests | [Tests: add unicode tests for count_chars and count_words](https://github.com/codepiyusss/open_source_issue_contribution/issues/30) | not_started |
| 31 | closed | good first issue, easy, tests | [Tests: test the password symbols option](https://github.com/codepiyusss/open_source_issue_contribution/issues/31) | not_started |
| 32 | closed | medium, tests, refactor | [Tests: parametrize existing tests with pytest.mark.parametrize](https://github.com/codepiyusss/open_source_issue_contribution/issues/32) | not_started |
| 33 | closed | documentation, good first issue, easy | [Docs: add a Windows troubleshooting section to the README](https://github.com/codepiyusss/open_source_issue_contribution/issues/33) | not_started |
| 34 | closed | documentation, good first issue, easy | [Docs: create docs/USAGE.md with examples for every command](https://github.com/codepiyusss/open_source_issue_contribution/issues/34) | not_started |
| 35 | closed | documentation, good first issue, easy | [Docs: translate the README to Hindi](https://github.com/codepiyusss/open_source_issue_contribution/issues/35) | not_started |
| 36 | closed | documentation, good first issue, easy | [Docs: add a docstring with examples to every public function](https://github.com/codepiyusss/open_source_issue_contribution/issues/36) | not_started |
| 37 | closed | medium, refactor | [Refactor: replace if/elif chain in cli.main with a dispatch table](https://github.com/codepiyusss/open_source_issue_contribution/issues/37) | not_started |
| 38 | closed | medium, feature | [Improve: friendly error messages for invalid CLI input](https://github.com/codepiyusss/open_source_issue_contribution/issues/38) | not_started |
| 39 | closed | medium, tooling | [Tooling: add type hints and run mypy in CI](https://github.com/codepiyusss/open_source_issue_contribution/issues/39) | not_started |
| 40 | closed | medium, tooling | [Tooling: add ruff linting to CI](https://github.com/codepiyusss/open_source_issue_contribution/issues/40) | not_started |
| 41 | closed | medium, tooling | [Tooling: add a pre-commit configuration](https://github.com/codepiyusss/open_source_issue_contribution/issues/41) | not_started |
| 42 | closed | hard, tooling | [Tooling: report test coverage in CI](https://github.com/codepiyusss/open_source_issue_contribution/issues/42) | not_started |
| 43 | closed | hard, tooling | [Tooling: prepare the package for PyPI publishing](https://github.com/codepiyusss/open_source_issue_contribution/issues/43) | not_started |
| 77 | closed | good first issue, easy, feature | [Improve: add --decimals option to the convert command](https://github.com/codepiyusss/open_source_issue_contribution/issues/77) | not_started |
| 78 | closed | bug, good first issue, easy | [Bug: convert accepts nan and inf as values](https://github.com/codepiyusss/open_source_issue_contribution/issues/78) | not_started |
| 79 | closed | bug, good first issue, easy | [Improve: reject temperatures below absolute zero](https://github.com/codepiyusss/open_source_issue_contribution/issues/79) | not_started |
| 80 | closed | good first issue, easy, feature | [Feature: add Kelvin conversions c2k and k2c](https://github.com/codepiyusss/open_source_issue_contribution/issues/80) | not_started |
| 81 | open | good first issue, medium, feature | [Improve: password should contain every selected character type](https://github.com/codepiyusss/open_source_issue_contribution/issues/81) | not_started |
| 82 | open | good first issue, medium, feature | [Feature: add --exclude-ambiguous to the password command](https://github.com/codepiyusss/open_source_issue_contribution/issues/82) | not_started |
| 83 | open | good first issue, easy, feature | [Feature: add --minify flag to the json command](https://github.com/codepiyusss/open_source_issue_contribution/issues/83) | not_started |
| 84 | closed | good first issue, medium, feature | [Feature: add --words, --lines and --chars flags to the wc command](https://github.com/codepiyusss/open_source_issue_contribution/issues/84) | not_started |
| 85 | closed | good first issue, easy, feature | [Feature: add --json output to the wc command](https://github.com/codepiyusss/open_source_issue_contribution/issues/85) | not_started |
| 86 | closed | good first issue, easy, feature | [Feature: add a lorem ipsum command](https://github.com/codepiyusss/open_source_issue_contribution/issues/86) | not_started |
| 87 | closed | good first issue, medium, feature | [Feature: add a dice roller command](https://github.com/codepiyusss/open_source_issue_contribution/issues/87) | not_started |
| 88 | closed | good first issue, easy, feature | [Feature: add a coin flip command](https://github.com/codepiyusss/open_source_issue_contribution/issues/88) | not_started |
| 89 | closed | good first issue, medium, feature | [Feature: add an age calculator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/89) | not_started |
| 90 | closed | good first issue, easy, feature | [Feature: add a days-until command](https://github.com/codepiyusss/open_source_issue_contribution/issues/90) | not_started |
| 91 | open | good first issue, medium, feature | [Feature: add a roman numeral command](https://github.com/codepiyusss/open_source_issue_contribution/issues/91) | not_started |
| 92 | closed | good first issue, easy, feature | [Feature: add a number base conversion command](https://github.com/codepiyusss/open_source_issue_contribution/issues/92) | not_started |
| 93 | closed | good first issue, easy, feature | [Feature: add a fizzbuzz command](https://github.com/codepiyusss/open_source_issue_contribution/issues/93) | not_started |
| 94 | closed | good first issue, easy, feature | [Feature: add a hash command](https://github.com/codepiyusss/open_source_issue_contribution/issues/94) | not_started |
| 95 | closed | good first issue, medium, feature | [Feature: add a morse code command](https://github.com/codepiyusss/open_source_issue_contribution/issues/95) | not_started |
| 96 | closed | good first issue, easy, feature | [Feature: add an anagram checker command](https://github.com/codepiyusss/open_source_issue_contribution/issues/96) | not_started |
| 97 | closed | good first issue, easy, feature | [Feature: add a BMI calculator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/97) | not_started |
| 98 | open | good first issue, medium, feature | [Feature: add a loan EMI calculator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/98) | not_started |
| 99 | open | good first issue, easy, feature | [Feature: add a leap year command](https://github.com/codepiyusss/open_source_issue_contribution/issues/99) | not_started |
| 100 | closed | good first issue, easy, feature | [Feature: add a prime number checker command](https://github.com/codepiyusss/open_source_issue_contribution/issues/100) | not_started |
| 101 | closed | good first issue, medium, feature | [Feature: add a text case converter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/101) | not_started |
| 102 | closed | good first issue, easy, tests | [Tests: cover is_palindrome edge cases](https://github.com/codepiyusss/open_source_issue_contribution/issues/102) | not_started |
| 103 | closed | good first issue, easy, tests | [Tests: cover format_json indentation and nested data](https://github.com/codepiyusss/open_source_issue_contribution/issues/103) | not_started |
| 104 | open | good first issue, easy, tests | [Tests: check that running fixit with no command shows an error](https://github.com/codepiyusss/open_source_issue_contribution/issues/104) | not_started |
| 105 | closed | good first issue, medium, tests | [Tests: test the python -m fixit entry point](https://github.com/codepiyusss/open_source_issue_contribution/issues/105) | not_started |
| 106 | closed | medium, tests | [Tests: add round-trip property tests with hypothesis](https://github.com/codepiyusss/open_source_issue_contribution/issues/106) | not_started |
| 107 | closed | documentation, good first issue, easy | [Docs: add a CI status badge to the README](https://github.com/codepiyusss/open_source_issue_contribution/issues/107) | not_started |
| 108 | closed | documentation, good first issue, easy | [Docs: add a frequently asked questions section to CONTRIBUTING.md](https://github.com/codepiyusss/open_source_issue_contribution/issues/108) | not_started |
| 109 | closed | documentation, good first issue, easy | [Docs: create a Git cheat sheet](https://github.com/codepiyusss/open_source_issue_contribution/issues/109) | not_started |
| 110 | closed | documentation, good first issue, easy | [Docs: add a SECURITY.md file](https://github.com/codepiyusss/open_source_issue_contribution/issues/110) | not_started |
| 111 | open | documentation, good first issue, easy | [Docs: write a guide on how to review a pull request](https://github.com/codepiyusss/open_source_issue_contribution/issues/111) | not_started |
| 112 | closed | documentation, good first issue, easy | [Docs: add a CHANGELOG.md](https://github.com/codepiyusss/open_source_issue_contribution/issues/112) | not_started |
| 113 | open | documentation, good first issue, easy | [Docs: translate the README to another language](https://github.com/codepiyusss/open_source_issue_contribution/issues/113) | not_started |
| 114 | closed | documentation, good first issue, easy | [Docs: add a contributors section to the README](https://github.com/codepiyusss/open_source_issue_contribution/issues/114) | not_started |
| 115 | closed | good first issue, easy, tooling | [Tooling: add Python 3.13 to the CI test matrix](https://github.com/codepiyusss/open_source_issue_contribution/issues/115) | not_started |
| 116 | closed | good first issue, easy, tooling | [Tooling: add an .editorconfig file](https://github.com/codepiyusss/open_source_issue_contribution/issues/116) | not_started |
| 117 | closed | good first issue, easy, tooling | [Tooling: add a question issue template](https://github.com/codepiyusss/open_source_issue_contribution/issues/117) | not_started |
| 118 | closed | good first issue, easy, tooling | [Tooling: add a CODEOWNERS file](https://github.com/codepiyusss/open_source_issue_contribution/issues/118) | not_started |
| 119 | open | easy, tooling | [Tooling: add a Dependabot configuration](https://github.com/codepiyusss/open_source_issue_contribution/issues/119) | not_started |
| 120 | closed | medium, tooling | [Tooling: add a welcome workflow for first-time contributors](https://github.com/codepiyusss/open_source_issue_contribution/issues/120) | not_started |
| 121 | open | good first issue, easy, feature | [Improve: add usage examples to the fixit --help output](https://github.com/codepiyusss/open_source_issue_contribution/issues/121) | not_started |
| 122 | open | medium, tooling | [Tooling: add a Dockerfile](https://github.com/codepiyusss/open_source_issue_contribution/issues/122) | not_started |
| 123 | open | medium, feature | [Feature: add a --verbose flag with logging](https://github.com/codepiyusss/open_source_issue_contribution/issues/123) | not_started |
| 124 | open | hard, feature | [Feature: support a config file for default values](https://github.com/codepiyusss/open_source_issue_contribution/issues/124) | not_started |
| 125 | closed | hard, feature | [Feature: add an interactive shell mode](https://github.com/codepiyusss/open_source_issue_contribution/issues/125) | not_started |
| 173 | closed | bug | [Bug: Running fixit -v / --verbose without a subcommand crashes with KeyError: None](https://github.com/codepiyusss/open_source_issue_contribution/issues/173) | not_started |
| 177 | open | feature | [Feature: Native Text-Based Colour Converter](https://github.com/codepiyusss/open_source_issue_contribution/issues/177) | not_started |
| 203 | open | good first issue, easy, feature | [Feature: add a vowel counter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/203) | not_started |
| 204 | closed | good first issue, easy, feature | [Feature: add a percentage calculator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/204) | not_started |
| 205 | open | good first issue, easy, feature | [Feature: add a discount calculator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/205) | not_started |
| 206 | closed | good first issue, medium, feature | [Feature: add a GST calculator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/206) | not_started |
| 207 | closed | good first issue, medium, feature | [Feature: add a simple and compound interest command](https://github.com/codepiyusss/open_source_issue_contribution/issues/207) | not_started |
| 208 | closed | good first issue, medium, feature | [Feature: add a data size converter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/208) | not_started |
| 209 | open | good first issue, easy, feature | [Feature: add a duration formatter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/209) | not_started |
| 210 | closed | good first issue, medium, feature | [Feature: add a unix timestamp converter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/210) | not_started |
| 211 | closed | good first issue, easy, feature | [Feature: add a gcd and lcm command](https://github.com/codepiyusss/open_source_issue_contribution/issues/211) | not_started |
| 212 | open | good first issue, easy, feature | [Feature: add a factorial command](https://github.com/codepiyusss/open_source_issue_contribution/issues/212) | not_started |
| 213 | open | good first issue, easy, feature | [Feature: add a fibonacci command](https://github.com/codepiyusss/open_source_issue_contribution/issues/213) | not_started |
| 214 | closed | good first issue, easy, feature | [Feature: add a sort-words command](https://github.com/codepiyusss/open_source_issue_contribution/issues/214) | not_started |
| 215 | closed | good first issue, easy, feature | [Feature: add a remove-duplicate-words command](https://github.com/codepiyusss/open_source_issue_contribution/issues/215) | not_started |
| 216 | closed | good first issue, easy, feature | [Feature: add a rot13 command](https://github.com/codepiyusss/open_source_issue_contribution/issues/216) | not_started |
| 217 | closed | good first issue, medium, feature | [Feature: add a password strength checker command](https://github.com/codepiyusss/open_source_issue_contribution/issues/217) | not_started |
| 218 | closed | good first issue, medium, feature | [Feature: add a color converter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/218) | not_started |
| 219 | open | good first issue, medium, feature | [Feature: add a statistics command](https://github.com/codepiyusss/open_source_issue_contribution/issues/219) | not_started |
| 220 | closed | good first issue, easy, feature | [Feature: add a tip and bill splitter command](https://github.com/codepiyusss/open_source_issue_contribution/issues/220) | not_started |
| 221 | closed | good first issue, easy, feature | [Feature: add a calendar command](https://github.com/codepiyusss/open_source_issue_contribution/issues/221) | not_started |
| 222 | closed | good first issue, easy, feature | [Feature: add an armstrong number checker command](https://github.com/codepiyusss/open_source_issue_contribution/issues/222) | not_started |
| 223 | closed | good first issue, easy, feature | [Feature: add an acronym generator command](https://github.com/codepiyusss/open_source_issue_contribution/issues/223) | not_started |
| 224 | closed | good first issue, medium, feature | [Feature: add a character frequency command](https://github.com/codepiyusss/open_source_issue_contribution/issues/224) | not_started |
| 225 | closed | good first issue, easy, feature | [Feature: add speed conversions kmh2ms, ms2kmh and kmh2mph](https://github.com/codepiyusss/open_source_issue_contribution/issues/225) | not_started |
| 226 | closed | good first issue, easy, feature | [Feature: add a collatz sequence command](https://github.com/codepiyusss/open_source_issue_contribution/issues/226) | not_started |
| 227 | closed | good first issue, easy, feature | [Feature: add an about command](https://github.com/codepiyusss/open_source_issue_contribution/issues/227) | not_started |
| 228 | closed | medium, feature | [Feature: add a doctor command that checks the installation](https://github.com/codepiyusss/open_source_issue_contribution/issues/228) | not_started |
| 229 | closed | good first issue, medium, feature | [Feature: add a list command that shows all commands](https://github.com/codepiyusss/open_source_issue_contribution/issues/229) | not_started |
| 230 | closed | medium, feature | [Feature: show True and False results in color](https://github.com/codepiyusss/open_source_issue_contribution/issues/230) | not_started |
| 231 | closed | good first issue, medium, feature | [Feature: read text from stdin for the reverse and palindrome commands](https://github.com/codepiyusss/open_source_issue_contribution/issues/231) | not_started |
| 232 | closed | hard, feature | [Feature: add a shell completion script command](https://github.com/codepiyusss/open_source_issue_contribution/issues/232) | not_started |
| 233 | open | good first issue, easy, tests | [Tests: cover reverse_words with punctuation and non-English text](https://github.com/codepiyusss/open_source_issue_contribution/issues/233) | not_started |
| 234 | open | good first issue, easy, tests | [Tests: check count_lines with Windows line endings](https://github.com/codepiyusss/open_source_issue_contribution/issues/234) | not_started |
| 235 | closed | good first issue, easy, tests | [Tests: check that an unknown convert type is rejected](https://github.com/codepiyusss/open_source_issue_contribution/issues/235) | not_started |
| 236 | closed | good first issue, easy, tests | [Tests: check that password characters come only from the allowed pool](https://github.com/codepiyusss/open_source_issue_contribution/issues/236) | not_started |
| 237 | closed | good first issue, easy, tests | [Tests: check that format_json keeps the key order](https://github.com/codepiyusss/open_source_issue_contribution/issues/237) | not_started |
| 238 | open | good first issue, easy, tests | [Tests: check that --help and --version work](https://github.com/codepiyusss/open_source_issue_contribution/issues/238) | not_started |
| 239 | closed | documentation, good first issue, easy | [Docs: add a project structure section to the README](https://github.com/codepiyusss/open_source_issue_contribution/issues/239) | not_started |
| 240 | closed | documentation, good first issue, medium | [Docs: write docs/HOW_IT_WORKS.md](https://github.com/codepiyusss/open_source_issue_contribution/issues/240) | not_started |
| 241 | closed | documentation, good first issue, easy | [Docs: write docs/CHOOSING_AN_ISSUE.md](https://github.com/codepiyusss/open_source_issue_contribution/issues/241) | not_started |
| 242 | closed | documentation, good first issue, easy | [Docs: create docs/GLOSSARY.md of GitHub terms](https://github.com/codepiyusss/open_source_issue_contribution/issues/242) | not_started |
| 243 | closed | documentation, good first issue, medium | [Docs: write docs/WHEN_CI_FAILS.md](https://github.com/codepiyusss/open_source_issue_contribution/issues/243) | not_started |
| 244 | closed | documentation, good first issue, medium | [Docs: write docs/TESTING.md for people new to pytest](https://github.com/codepiyusss/open_source_issue_contribution/issues/244) | not_started |
| 245 | open | documentation, good first issue, medium | [Docs: write a first pull request walkthrough with screenshots](https://github.com/codepiyusss/open_source_issue_contribution/issues/245) | not_started |
| 246 | closed | documentation, good first issue, easy | [Docs: translate CONTRIBUTING.md to Hindi](https://github.com/codepiyusss/open_source_issue_contribution/issues/246) | not_started |
| 247 | closed | documentation, good first issue, easy | [Docs: create docs/LABELS.md explaining every label](https://github.com/codepiyusss/open_source_issue_contribution/issues/247) | not_started |
| 248 | closed | documentation, good first issue, easy | [Docs: find and fix real typos in README.md and CONTRIBUTING.md](https://github.com/codepiyusss/open_source_issue_contribution/issues/248) | not_started |
| 249 | open | documentation, medium | [Docs: add a terminal demo GIF to the README](https://github.com/codepiyusss/open_source_issue_contribution/issues/249) | not_started |
| 250 | closed | medium, tooling | [Tooling: add setup scripts for Windows and Mac/Linux](https://github.com/codepiyusss/open_source_issue_contribution/issues/250) | not_started |
| 251 | closed | medium, tooling | [Tooling: read the version number from one place only](https://github.com/codepiyusss/open_source_issue_contribution/issues/251) | not_started |
| 252 | closed | hard, tooling | [Tooling: build a documentation website with MkDocs](https://github.com/codepiyusss/open_source_issue_contribution/issues/252) | not_started |
| 303 | open | — | [Tooling: enable Greptile AI code review on pull requests](https://github.com/codepiyusss/open_source_issue_contribution/issues/303) | not_started |

## Machine-readable source
- `issue-ledger.json` in this directory contains the same issue inventory with assignees and timestamps.
- This is an intake snapshot, not proof that any issue has been fixed.