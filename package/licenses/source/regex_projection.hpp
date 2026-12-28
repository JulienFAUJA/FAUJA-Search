// SPDX-License-Identifier: MPL-2.0
// Included once by regex_native.cpp. Reuses its loader, file reader and CPU detection.
// ABI v2 is additive: old clients keep calling fauja_regex_scan unchanged.
#pragma once
#include <algorithm>
#include <mutex>

namespace projection {
constexpr uint32_t version = 2;
enum Field : uint32_t {
    exists = 1, occurrences = 2, files_count = 4, lines_count = 8, files = 16,
    source = 32, line = 64, column = 128, position = 256, value = 512
};
constexpr uint32_t aggregates = exists | occurrences | files_count | lines_count | files;
constexpr uint32_t fields = aggregates | source | line | column | position | value;
constexpr uint64_t max_rows = 100000;
constexpr size_t max_bytes = 16u * 1024 * 1024;
// PCRE2_NO_UTF_CHECK is permitted only after validate_utf8 has checked the entire input.
constexpr uint32_t validated_utf = 0x40000000u;

struct Request {
    uint32_t abi, structure_size, mask, threads, folder, count;
    uint64_t row_limit;
    HMODULE pcre;
    const wchar_t* const* paths;
    const char* pattern;
    int (*cancelled)();
};
static_assert(sizeof(Request) == 64, "FAUJA projection ABI requires 64-bit pointers");

__attribute__((target("avx2"))) inline bool ascii_only(const char* p, size_t n) {
    size_t i = 0;
    for (; i + 32 <= n; i += 32) {
        if (_mm256_movemask_epi8(_mm256_loadu_si256(reinterpret_cast<const __m256i*>(p + i))))
            return false;
    }
    for (; i < n; ++i) if (static_cast<unsigned char>(p[i]) >= 128) return false;
    return true;
}

inline bool validate_utf8(const std::string& text) {
    if (ascii_only(text.data(), text.size())) return true;
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(),
                             static_cast<int>(text.size()), nullptr, 0))
        throw std::runtime_error("utf-8");
    return false;
}

// Specialise the scan at compile time. Plain line requests never count code points.
template<bool Lines, bool Chars>
__attribute__((target("avx2,popcnt"))) inline void advance(Count& c, const char* p, size_t n) {
    const auto lf = _mm256_set1_epi8('\n');
    const auto mask = _mm256_set1_epi8(static_cast<char>(0xc0));
    const auto continuation = _mm256_set1_epi8(static_cast<char>(0x80));
    size_t i = 0;
    for (; i + 32 <= n; i += 32) {
        auto x = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(p + i));
        if constexpr (Lines)
            c.lines += __builtin_popcount(_mm256_movemask_epi8(_mm256_cmpeq_epi8(x, lf)));
        if constexpr (Chars)
            c.chars += 32 - __builtin_popcount(_mm256_movemask_epi8(
                _mm256_cmpeq_epi8(_mm256_and_si256(x, mask), continuation)));
    }
    for (; i < n; ++i) {
        if constexpr (Lines) c.lines += p[i] == '\n';
        if constexpr (Chars) c.chars += (p[i] & 0xc0) != 0x80;
    }
}

struct Cursor {
    Count totals;
    size_t previous = 0, col = 1;

    void seek(const std::string& text, size_t start, uint32_t mask, bool ascii) {
        const auto* chunk = text.data() + previous;
        const size_t length = start - previous;
        const bool chars = !ascii && (mask & (position | column));
        const size_t old = totals.chars;
        if (mask & line) {
            if (chars) count(totals, chunk, length);
            else advance<true, false>(totals, chunk, length);
        } else if (chars) {
            advance<false, true>(totals, chunk, length);
        }
        if (mask & column) {
            if (!std::memchr(chunk, '\n', length)) {
                col += ascii ? length : totals.chars - old;
            } else {
                const size_t newline = text.rfind('\n', start - 1);
                if (ascii) col = start - newline;
                else {
                    Count tail;
                    advance<false, true>(tail, text.data() + newline + 1, start - newline - 1);
                    col = 1 + tail.chars;
                }
            }
        }
        previous = start;
    }
};

inline void append_row(std::string& out, const Request& req, size_t index,
                       const Cursor& cursor, const std::string& text, size_t a, size_t b, bool ascii) {
    if (!out.empty()) out += ',';
    if (req.mask == files) {
        out += std::to_string(index);
        return;
    }
    out += '[';
    auto number = [&](size_t n) {
        if (out.back() != '[') out += ',';
        out += std::to_string(n);
    };
    if (req.mask & source) number(index);
    if (req.mask & line) number(cursor.totals.lines + 1);
    if (req.mask & column) number(cursor.col);
    if (req.mask & position) number(ascii ? a : cursor.totals.chars);
    if (req.mask & value) {
        if (out.back() != '[') out += ',';
        quote(out, text.substr(a, b - a));
    }
    out += ']';
}

inline int scan(const Request& req, uint64_t& total, void*& output) {
    auto compile = get<Code*(*)(Bytes,size_t,uint32_t,int*,size_t*,void*)>(req.pcre, "pcre2_compile_8");
    auto jit = get<int(*)(Code*,uint32_t)>(req.pcre, "pcre2_jit_compile_8");
    auto free_code = get<void(*)(Code*)>(req.pcre, "pcre2_code_free_8");
    auto make = get<Data*(*)(const Code*,void*)>(req.pcre, "pcre2_match_data_create_from_pattern_8");
    auto free_data = get<void(*)(Data*)>(req.pcre, "pcre2_match_data_free_8");
    auto match = get<int(*)(const Code*,Bytes,size_t,size_t,uint32_t,Data*,void*)>(req.pcre, "pcre2_match_8");
    auto offsets = get<size_t*(*)(Data*)>(req.pcre, "pcre2_get_ovector_pointer_8");
    std::string pat = std::string("(*UTF)(*LF)") + req.pattern;
    int e = 0;
    size_t off = 0;
    std::unique_ptr<Code,decltype(free_code)> code(
        compile(reinterpret_cast<Bytes>(pat.data()), pat.size(), 0, &e, &off, nullptr), free_code);
    if (!code || jit(code.get(), 1) != 0) return 2;

    const bool rows = !(req.mask & aggregates) || req.mask == files;
    const bool bounded = rows && req.row_limit <= max_rows;
    const bool serial = req.mask == exists || bounded;
    std::vector<std::string> results(rows ? req.count : 0);
    std::atomic<size_t> next{0}, stored{0}, bytes{0};
    std::atomic<int> failure{0};
    std::atomic<uint64_t> found{0};
    std::mutex callback;
    auto stopped = [&]() {
        if (failure) return true;
        if (req.cancelled) {
            std::lock_guard<std::mutex> guard(callback);
            if (!failure && req.cancelled()) failure = 3;
        }
        return failure.load() != 0;
    };
    auto work = [&]() {
        try {
            std::unique_ptr<Data,decltype(free_data)> data(make(code.get(), nullptr), free_data);
            if (!data) { failure = 4; return; }
            while (!failure) {
                size_t i = next.fetch_add(1);
                if (i >= req.count || (i % 16 == 0 && stopped())) return;
                std::string text = read_file(req.paths[i]);
                if (req.folder && text.find('\0') != std::string::npos) continue;
                const bool ascii = validate_utf8(text);
                size_t pos = 0, prior = 0, iterations = 0;
                uint64_t count_in_file = 0;
                Cursor cursor;
                while (pos < text.size() && !failure) {
                    if (++iterations % 2048 == 0 && stopped()) return;
                    const int rc = match(code.get(), reinterpret_cast<Bytes>(text.data()), text.size(),
                                         pos, validated_utf, data.get(), nullptr);
                    if (rc == -1) break;
                    if (rc <= 0) { failure = 5; return; }
                    const auto* span = offsets(data.get());
                    const size_t a = span[0], b = span[1];
                    if (a < pos || b <= a || b > text.size()) { failure = 6; return; }
                    if (req.mask == exists) { found = 1; return; }
                    if (req.mask == files_count) { count_in_file = 1; break; }
                    if (req.mask == lines_count) {
                        if (!count_in_file || std::memchr(text.data() + prior, '\n', a - prior))
                            ++count_in_file;
                        prior = a;
                    } else if (req.mask == occurrences) {
                        ++count_in_file;
                    } else {
                        const size_t index = stored.fetch_add(1);
                        if (index >= max_rows) { failure = 7; return; }
                        if (req.mask & (line | column | position)) cursor.seek(text, a, req.mask, ascii);
                        auto& part = results[i];
                        const size_t old = part.size();
                        append_row(part, req, i, cursor, text, a, b, ascii);
                        const size_t added = part.size() - old;
                        if (bytes.fetch_add(added) + added > max_bytes) { failure = 7; return; }
                        if (bounded && index + 1 == req.row_limit) return;
                        if (req.mask == files) break;
                    }
                    pos = b;
                }
                found += count_in_file;
            }
        } catch (...) { failure = 8; }
    };
    if (serial || req.threads == 1 || req.count < 2) work();
    else {
        std::vector<std::thread> pool;
        try {
            for (size_t t = 0; t < req.threads; ++t) pool.emplace_back(work);
        } catch (...) { failure = 9; }
        for (auto& worker : pool) worker.join();
    }
    if (failure) return failure;
    total = rows ? stored.load() : found.load();
    if (!rows) return 0;
    std::string out;
    out.reserve(bytes + req.count + 2);
    out += '[';
    for (const auto& part : results) {
        if (part.empty()) continue;
        if (out.size() > 1) out += ',';
        out += part;
    }
    out += ']';
    output = std::malloc(out.size() + 1);
    if (!output) return 10;
    std::memcpy(output, out.c_str(), out.size() + 1);
    return 0;
}
}  // namespace projection

extern "C" __declspec(dllexport) uint32_t fauja_regex_projection_abi() { return projection::version; }
extern "C" __declspec(dllexport) uint32_t fauja_regex_projection_fields() { return projection::fields; }
extern "C" __declspec(dllexport) int fauja_regex_project_v2(
        const projection::Request* req, uint64_t* total, void** output) {
    if (!req || !total || !output) return 1;
    *total = 0;
    *output = nullptr;
    if (req->abi != projection::version || req->structure_size != sizeof(*req)
        || !req->mask || (req->mask & ~projection::fields) || !req->row_limit
        || ((req->mask & projection::aggregates) && (req->mask & (req->mask - 1)))
        || !req->pcre || !req->pattern || !req->paths || req->count > 256
        || req->threads < 1 || req->threads > 6 || req->folder > 1 || !avx2_available())
        return 1;
    try { return projection::scan(*req, *total, *output); }
    catch (...) { return 11; }
}
