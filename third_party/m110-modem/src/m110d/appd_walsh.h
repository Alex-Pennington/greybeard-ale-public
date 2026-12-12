// MIL-STD-188-110D Appendix D, 3 kHz: Waveform ID 0 (75 bps, Walsh orthogonal modulation).
//
// Sections implemented:
//   D.5.1.2.3.1  di-bit -> 4-element Walsh sequence repeated 8 times; the last di-bit of every
//                interleaver block uses the alternate 8-element set repeated 4 times
//   D.5.1.4      trinomial (159, 31) 8PSK scrambling sequence, 2048 values, 16 iterations per
//                value, 32 values per channel symbol, wrapped at 2048, reset at each
//                interleaver boundary
//   Tables D-XI, D-XII: WID 0 has no data frames and no mini-probes (N/A at every bandwidth)
//   D.5.2.2      mini-probes are not sent for WID 0
//   Table D-XXXVII / D-LI (via interleaver_params), D.5.3.2 rate 1/2 K=7 tail-biting (via
//                viterbi_tb), D.5.4.3 EOM
//
// Included from appd_rx.h after RxResult and viterbi_tb are defined; not a standalone header.
#ifndef M110D_APPD_WALSH_H
#define M110D_APPD_WALSH_H

#include <array>
#include <functional>

namespace m110d {

// D.5.1.4: initial state of the 159-cell shift register, bitshift[0..158].
constexpr int kTriInit[159] = {
    0, 0, 0, 1, 0, 0, 1, 1, 0, 1, 1, 0, 0, 1, 0, 1,
    1, 1, 1, 1, 0, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0,
    1, 0, 1, 1, 0, 0, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0,
    1, 1, 1, 0, 0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 0, 0,
    1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 1, 0, 1,
    0, 1, 1, 1, 1, 0, 1, 0, 1, 0, 0, 0, 1, 1, 1, 1,
    1, 1, 0, 0, 1, 1, 0, 1, 0, 1, 1, 1, 1, 1, 0, 1,
    1, 1, 1, 0, 0, 0, 1, 1, 0, 0, 0, 1, 1, 0, 1, 0,
    1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 0, 1, 1, 0, 0, 0,
    1, 0, 0, 1, 0, 0, 0, 1, 1, 0, 1, 0, 0, 1, 1};

constexpr int kWalshScrLen = 2048;

// D.5.1.4 tri(): 16 iterations, then the value of cells 2,1,0 (cell 2 the MSB).
inline const std::array<int, kWalshScrLen>& walsh_scrambler() {
    static const std::array<int, kWalshScrLen> tab = [] {
        std::array<int, kWalshScrLen> t{};
        int bs[159];
        for (int i = 0; i < 159; i++) bs[i] = kTriInit[i];
        for (int k = 0; k < kWalshScrLen; k++) {
            for (int j = 0; j < 16; j++) {
                int bitout = bs[158], bittap = bs[31];
                for (int i = 158; i >= 1; i--) bs[i] = bs[i - 1];
                bs[0] = bitout ^ bittap;
            }
            t[k] = (bs[2] << 2) + (bs[1] << 1) + bs[0];
        }
        return t;
    }();
    return tab;
}

// D.5.1.2.3.1: normal set (4 elements, repeated 8x) and alternate set (8 elements, repeated
// 4x, last di-bit of each interleaver block). Index = di-bit, first bit the MSB.
constexpr int kWalshData4[4][4] = {{0, 0, 0, 0}, {0, 4, 0, 4}, {0, 0, 4, 4}, {0, 4, 4, 0}};
constexpr int kWalshAlt8[4][8] = {{0, 0, 0, 0, 4, 4, 4, 4},
                                  {0, 4, 0, 4, 4, 0, 4, 0},
                                  {0, 0, 4, 4, 4, 4, 0, 0},
                                  {0, 4, 4, 0, 4, 0, 0, 4}};

inline int walsh_chip(int dibit, bool alt, int j) {
    return alt ? kWalshAlt8[dibit][j % 8] : kWalshData4[dibit][j % 4];
}

// Checks the generator against the D.5.1.4 example: the first 32 scramble values, and the
// 32 channel chips for di-bit 01. Returns the number of mismatches.
inline int walsh_selftest() {
    const int first32[32] = {5, 6, 2, 1, 7, 3, 1, 1, 6, 0, 5, 4, 0, 7, 7, 0,
                             5, 3, 1, 3, 3, 2, 2, 5, 5, 4, 7, 3, 5, 4, 3, 0};
    const int chips01[32] = {5, 2, 2, 5, 7, 7, 1, 5, 6, 4, 5, 0, 0, 3, 7, 4,
                             5, 7, 1, 7, 3, 6, 2, 1, 5, 0, 7, 7, 5, 0, 3, 4};
    const auto& s = walsh_scrambler();
    int bad = 0;
    for (int j = 0; j < 32; j++) {
        bad += s[j] != first32[j];
        bad += (s[j] + walsh_chip(1, false, j)) % 8 != chips01[j];
    }
    return bad;
}

struct WalshInput {
    std::function<cplx(double, double)> sample;  // (symbol index from t0, timing offset in samples)
    long start_sym;                    // first data channel symbol
    cplx h0;                           // channel gain from the preamble fixed subsection
    long max_sym;                      // symbols available after t0
    int sps;                           // samples per symbol
    bool verbose;
    std::function<int()> path_delay;
    double clock_ratio;
};

// D.5.4.5.1: scan the decoded bits for the 32-bit EOM.
inline bool walsh_find_eom(const std::vector<int>& bits, RxResult& r) {
    uint32_t sh = 0;
    for (size_t i = 0; i < bits.size(); i++) {
        sh = (sh << 1) | (uint32_t)bits[i];
        if (i >= 31 && sh == kEOM) {
            r.eom = true;
            r.eom_bit = (long)(i - 31);
            return true;
        }
    }
    return false;
}

// Coherent correlation of one 32-chip channel symbol against the 4 di-bit hypotheses. w is the
// residual frequency in radians per chip, removed about the symbol centre; tau the timing
// offset in samples.
inline void walsh_corr(const WalshInput& in, long pos, int scr_off, bool alt, cplx acc[4], double* energy,
                       double w = 0, double tau = 0) {
    const auto& scr = walsh_scrambler();
    double e = 0;
    cplx v[kWalshLen];
    for (int j = 0; j < kWalshLen; j++) {
        v[j] = in.sample((double)(pos + j), tau);
        e += std::norm(v[j]);
        if (w != 0) v[j] *= std::polar(1.0, -w * (j - 0.5 * (kWalshLen - 1)));
    }
    for (int d = 0; d < 4; d++) {
        cplx a = 0;
        for (int j = 0; j < kWalshLen; j++)
            a += v[j] * std::conj(psk8(scr[(scr_off + j) % kWalshScrLen] + walsh_chip(d, alt, j)));
        acc[d] = a;
    }
    if (energy) *energy = e;
}

// RAKE fingers for WID 0: the 32-chip correlations of one channel symbol at chip delays
// o = -kWalshRake .. +kWalshRake about the tracked timing, acc[(o + kWalshRake) * 4 + d]. Each
// sample is derotated by w about the symbol centre, as walsh_corr does.
#ifndef M110D_WALSH_FING_A
#define M110D_WALSH_FING_A 0.25
#endif
#ifndef M110D_WALSH_FING_THR
#define M110D_WALSH_FING_THR 2.0
#endif
constexpr int kWalshRake = 7;  // +-2.9 ms: ITU Poor's 2 ms and Table D-LXV's 3 ms second path
inline void walsh_corr_rake(const WalshInput& in, long pos, int scr_off, bool alt, cplx* acc, double w, double tau) {
    const auto& scr = walsh_scrambler();
    constexpr int R = kWalshRake, N = kWalshLen + 2 * R;
    cplx v[N];
    for (int j = 0; j < N; j++) {
        v[j] = in.sample((double)(pos + j - R), tau);
        if (w != 0) v[j] *= std::polar(1.0, -w * ((j - R) - 0.5 * (kWalshLen - 1)));
    }
    cplx ref[4][kWalshLen];
    for (int d = 0; d < 4; d++)
        for (int j = 0; j < kWalshLen; j++) ref[d][j] = std::conj(psk8(scr[(scr_off + j) % kWalshScrLen] + walsh_chip(d, alt, j)));
    for (int o = -R; o <= R; o++)
        for (int d = 0; d < 4; d++) {
            cplx a = 0;
            for (int j = 0; j < kWalshLen; j++) a += v[j + o + R] * ref[d][j];
            acc[(o + R) * 4 + d] = a;
        }
}

// The short interleaver is small enough to compare all initial trellis states.
inline std::vector<int> walsh_closed_path(const std::vector<double>& s1,
                                          const std::vector<double>& s2, const ConvCode& code) {
    constexpr int states = 64;
    const int n = static_cast<int>(s1.size());
    std::vector<std::array<uint8_t, states>> prev(n);
    std::array<std::array<int, 2>, states> symbols;
    for (int q = 0; q < states; ++q)
        for (int bit = 0; bit < 2; ++bit) symbols[q][bit] = code.out(q, bit);
    std::vector<int> best(n);
    double best_metric = -1e300;
    for (int start = 0; start < states; ++start) {
        std::array<double, states> metric, next;
        metric.fill(-1e300);
        metric[start] = 0;
        for (int j = 0; j < n; ++j) {
            for (int q = 0; q < states; ++q) {
                const int bit = q & 1;
                const int low = q >> 1;
                const int high = low + states / 2;
                auto branch = [&](int from) {
                    const int pair = symbols[from][bit];
                    return metric[from] + ((pair & 1) ? -s1[j] : s1[j]) + ((pair & 2) ? -s2[j] : s2[j]);
                };
                const double low_score = branch(low), high_score = branch(high);
                next[q] = std::max(low_score, high_score);
                prev[j][q] = low_score >= high_score ? low : high;
            }
            metric = next;
        }
        if (metric[start] <= best_metric) continue;
        best_metric = metric[start];
        int q = start;
        for (int j = n - 1; j >= 0; --j) {
            best[j] = q & 1;
            q = prev[j][q];
        }
    }
    return best;
}

// Visit the best closed K=7 paths for each possible initial state, preserving
// trellis diversity for the waveform scorer.
template<class Visit>
inline void walsh_visit_paths(const std::vector<double>& s1, const std::vector<double>& s2,
                                        const ConvCode& code, Visit visit) {
    constexpr int states = 64, width = 24;
    const int n = static_cast<int>(s1.size());
    using Row = std::array<double, width>;
    using Back = std::array<std::array<uint8_t, width>, states>;
    std::vector<Back> prev(n);
    int symbols[states][2];
    for (int q = 0; q < states; ++q)
        for (int b = 0; b < 2; ++b) symbols[q][b] = code.out(q, b);
    std::vector<int> bits(n);
    for (int start = 0; start < states; ++start) {
        std::array<Row, states> metric, next;
        for (auto& row : metric) row.fill(-1e300);
        metric[start][0] = 0;
        for (int j = 0; j < n; ++j) {
            for (int q = 0; q < states; ++q) {
                int bit = q & 1, low = q >> 1, high = low + states / 2;
                auto branch = [&](int from) {
                    int p = symbols[from][bit];
                    return ((p & 1) ? -s1[j] : s1[j]) + ((p & 2) ? -s2[j] : s2[j]);
                };
                double a = branch(low), b = branch(high);
                int lo = 0, hi = 0;
                for (int rank = 0; rank < width; ++rank) {
                    if (metric[low][lo] + a >= metric[high][hi] + b) {
                        next[q][rank] = metric[low][lo] + a;
                        prev[j][q][rank] = lo++;
                    } else {
                        next[q][rank] = metric[high][hi] + b;
                        prev[j][q][rank] = width + hi++;
                    }
                }
            }
            metric = next;
        }
        for (int rank = 0; rank < width; ++rank) {
            if (metric[start][rank] < -1e290) break;
            int q = start, k = rank;
            for (int j = n - 1; j >= 0; --j) {
                bits[j] = q & 1;
                int choice = prev[j][q][k];
                q = (q >> 1) + (choice >= width ? states / 2 : 0);
                k = choice % width;
            }
            visit(bits);
        }
    }
}

inline std::vector<int> walsh_recover(const WalshInput& in, long block, double timing, int delay,
        const std::vector<double>& s1, const std::vector<double>& s2,
        const ConvCode& code, const std::vector<int>& original, int increment) {
    constexpr int channels = 40;
    const int timing_radius = std::max(1, in.sps / 20);
    const int pad = 16 * in.sps, length = channels * kWalshLen * in.sps;
    const int stride = std::max(1, in.sps / 2);
    const int guard = 8 * in.sps + std::abs(delay) + timing_radius;
    const int step = std::max(1, static_cast<int>(0.02 * kSymbolRate * in.sps / stride));
    const int first = ((guard + stride - 1) / stride) * stride;
    const int count = (length - guard - first) / (step * stride) * step;
    if (count < step) return original;

    const auto pulse = srrc_taps(in.sps, 8, kRolloff);
    std::vector<double> shaped(2 * pulse.size() - 1);
    for (size_t i = 0; i < pulse.size(); ++i)
        for (size_t j = 0; j < pulse.size(); ++j) shaped[i + j] += pulse[i] * pulse[j];

    struct ChipGroup { int start; std::vector<cplx> samples; };
    std::array<std::array<std::array<ChipGroup, 2>, 4>, channels> bank;
    const auto& scr = walsh_scrambler();
    for (int i = 0; i < channels; ++i) {
        const int base = i * kWalshLen * in.sps;
        for (int d = 0; d < 4; ++d) {
            for (int path = 0; path < 2; ++path) {
                auto& group = bank[i][d][path];
                const int offset = base + path * delay - first;
                group.start = std::max(0, (offset - pad) / stride);
                const int end = std::min(count, 1 + (offset + (kWalshLen - 1) * in.sps + pad) / stride);
                group.samples.resize(std::max(0, end - group.start));
                for (int j = 0; j < kWalshLen; ++j) {
                    const auto chip = psk8(scr[(i * kWalshLen + j) % kWalshScrLen] +
                                          walsh_chip(d, i == channels - 1, j));
                    const int center = offset + j * in.sps - pad;
                    for (int k = group.start; k < end; ++k) {
                        const int index = k * stride - center;
                        if (index >= 0 && index < static_cast<int>(shaped.size()))
                            group.samples[k - group.start] += chip * shaped[index];
                    }
                }
            }
        }
    }

    const int alignments = timing_radius * 2 + 1;
    std::vector<std::vector<cplx>> received(alignments);
    std::vector<double> energy(alignments);
    for (int j = 0; j < alignments; ++j) {
        received[j].resize(count);
        for (int k = 0; k < count; ++k) {
            received[j][k] = in.sample(block + (first + stride * k) / (in.sps * in.clock_ratio),
                                       timing + j - timing_radius);
            energy[j] += std::norm(received[j][k]);
        }
    }

    // Compare normalized residuals after fitting independent complex path gains
    // over 20 ms intervals. This allows the two paths to fade independently.
    std::vector<cplx> a(count), b(count), ay(alignments), by(alignments);
    std::vector<double> explained(alignments);
    auto score = [&](uint64_t word) {
        std::array<int, channels * 2> interleaved{};
        for (int j = 0; j < channels; ++j) {
            int state = 0;
            for (int n = 1; n <= 6; ++n)
                state |= ((word >> ((j - n + channels) % channels)) & 1) << (n - 1);
            const int pair = code.out(state, (word >> j) & 1);
            interleaved[(2 * j * increment) % interleaved.size()] = pair & 1;
            interleaved[((2 * j + 1) * increment) % interleaved.size()] = pair >> 1;
        }
        std::fill(a.begin(), a.end(), 0.0);
        std::fill(b.begin(), b.end(), 0.0);
        for (int i = 0; i < channels; ++i) {
            const int d = 2 * interleaved[2 * i] + interleaved[2 * i + 1];
            const auto& direct = bank[i][d][0];
            const auto& delayed = bank[i][d][1];
            for (size_t k = 0; k < direct.samples.size(); ++k) a[direct.start + k] += direct.samples[k];
            for (size_t k = 0; k < delayed.samples.size(); ++k) b[delayed.start + k] += delayed.samples[k];
        }
        std::fill(explained.begin(), explained.end(), 0.0);
        for (int start = 0; start < count; start += step) {
            double aa = 0, bb = 0;
            cplx ab{};
            std::fill(ay.begin(), ay.end(), 0.0);
            std::fill(by.begin(), by.end(), 0.0);
            for (int k = start; k < start + step; ++k) {
                aa += std::norm(a[k]);
                bb += std::norm(b[k]);
                ab += std::conj(a[k]) * b[k];
                for (int j = 0; j < alignments; ++j) {
                    ay[j] += std::conj(a[k]) * received[j][k];
                    by[j] += std::conj(b[k]) * received[j][k];
                }
            }
            const double det = aa * bb - std::norm(ab);
            if (det <= 0) continue;
            for (int j = 0; j < alignments; ++j)
                explained[j] += (bb * std::norm(ay[j]) + aa * std::norm(by[j]) -
                                 2 * std::real(std::conj(ay[j]) * ab * by[j])) / det;
        }
        double best = 0;
        for (int j = 0; j < alignments; ++j)
            if (energy[j] > 0) best = std::max(best, explained[j] / energy[j]);
        return best;
    };

    auto pack = [](const std::vector<int>& v) {
        uint64_t word = 0;
        for (int i = 0; i < channels; ++i) word |= static_cast<uint64_t>(v[i]) << i;
        return word;
    };
    std::vector<std::pair<double, uint64_t>> ranked;
    walsh_visit_paths(s1, s2, code, [&](const auto& bits) {
        const uint64_t word = pack(bits);
        const double quality = score(word);
        ranked.emplace_back(quality, word);
    });
    const uint64_t initial = pack(original);
    ranked.emplace_back(score(initial), initial);
    std::sort(ranked.rbegin(), ranked.rend());
    constexpr int shortlist = 8;
    auto best = ranked.front();
    for (int i = 0; i < std::min(shortlist, static_cast<int>(ranked.size())); ++i) {
        const uint64_t parent = ranked[i].second;
        for (int bit = 0; bit < channels; ++bit) {
            const uint64_t one = parent ^ (uint64_t{1} << bit);
            best = std::max(best, std::make_pair(score(one), one));
            for (int other = 0; other < bit; ++other) {
                const uint64_t two = one ^ (uint64_t{1} << other);
                best = std::max(best, std::make_pair(score(two), two));
            }
        }
    }
    std::vector<int> result(channels);
    for (int i = 0; i < channels; ++i) result[i] = (best.second >> i) & 1;
    if (in.verbose)
        std::fprintf(stderr, "walsh recovery at %ld delay %d score %.6f -> %.6f changed %d\n",
                     block, delay, score(initial), best.first, initial != best.second);
    return result;
}

inline void decode_walsh(const WalshInput& in, RxResult& r) {
    const WidField& w = r.wid;
    if (!w.checksum_ok) { r.payload_skip_reason = "WID checksum failed"; return; }
    if (w.constraint != 7) { r.payload_skip_reason = "K=9 not decoded"; return; }
    const WaveformParams* wp = waveform_params(0);
    const InterleaverParams* ip = interleaver_params(0, w.interleaver);
    if (!wp || !ip) { r.payload_skip_reason = "waveform/interleaver not defined at 3 kHz"; return; }
    r.payload_attempted = true;

    const int nbits = ip->bits;
    const int nsym = nbits / 2;  // one di-bit per channel symbol
    const ConvCode code = ConvCode::make(false);
    std::vector<int> outbits;
    long pos = in.start_sym;
    cplx h = in.h0;
    // Decision-directed carrier tracking, second order: h is the gain at the symbol centre,
    // wr the residual frequency in radians per chip. The phase error is taken from the
    // hypothesis with the largest |correlation|, so it does not depend on the phase of h.
    double wr = 0;
    const double kPllA = 0.21, kPllB = 0.0225;  // per channel symbol: wn 0.15, zeta 0.707
    // The preamble fits the clock rate. Track the residual phase without integrating
    // advances across fades. Fit the decided symbol's correlation at tau +/- sps/4.
    double tau = 0;
    constexpr double kTimA = 0.1;
    const double dl = std::max(1.0, in.sps / 4.0);
    // RAKE: the fingers other than the tracked one (o != 0) keep a gain g, smoothed on the
    // decided hypothesis, and a smoothed power pw. A finger joins the decision (maximal-ratio,
    // with the tracked path's h) while its power is above kFingThr x the median finger power,
    // which on a single path is the noise and self-noise floor.
    constexpr int R = kWalshRake, NF = 2 * R + 1;
    std::vector<cplx> g(NF, 0.0);
    std::vector<double> pw(NF, 0.0);
    const double kFingA = M110D_WALSH_FING_A, kFingP = 0.1, kFingThr = M110D_WALSH_FING_THR;
    std::vector<cplx> A((size_t)NF * 4);
    std::vector<double> srt;
    double agree_sum = 0, qsum = 0;
    long qn = 0;
    r.walsh_alt_blocks = 0;
    r.end_by_input = false;
    std::vector<int> pending;
    double pending_agreement = 0;
    int pending_alt = 0;
    double pending_quality = 0;
    long accepted_end = pos;
    int recovery_delay = 0;
    bool recovery_delay_measured = false;
    for (;;) {
        if (pos + (long)nsym * kWalshLen > in.max_sym) { r.end_by_input = true; break; }
        const double recovery_timing = tau;
        std::vector<double> blk(nbits), evidence(nbits);
        std::vector<std::array<cplx, NF * 4>> corr(nsym);
        std::vector<std::array<bool, NF>> used(nsym);
        double bq = 0;
        int alt_wins = 0;
        double carrier_phase = 0;
        for (int i = 0; i < nsym; i++) {
            bool alt = i == nsym - 1;
            int off = (int)(((long)i * kWalshLen) % kWalshScrLen);
            cplx acc[4];
            double e;
            walsh_corr(in, pos + (long)i * kWalshLen, off, alt, acc, &e, wr, tau);
            walsh_corr_rake(in, pos + (long)i * kWalshLen, off, alt, A.data(), wr, tau);
            srt.clear();
            for (int o = 0; o < NF; o++)
                if (o != R) srt.push_back(pw[o]);
            std::nth_element(srt.begin(), srt.begin() + (long)(srt.size() / 2), srt.end());
            const double fing_min = kFingThr * srt[srt.size() / 2];
            cplx cm[4];
            double m[4];
            double gn = std::norm(h);
            for (int d = 0; d < 4; d++) cm[d] = acc[d] * std::conj(h);
            for (int o = 0; o < NF; o++) {
                if (o == R || !(pw[o] > fing_min)) continue;
                gn += std::norm(g[o]);
                for (int d = 0; d < 4; d++) cm[d] += A[(size_t)o * 4 + d] * std::conj(g[o]);
            }
            // Neighbouring correlations train the second pass. Refer them to
            // one carrier phase before averaging across the training window.
            const cplx compensate = std::polar(1.0, -carrier_phase);
            for (size_t k = 0; k < A.size(); ++k) corr[i][k] = A[k] * compensate;
            for (int o = 0; o < NF; ++o)
                used[i][o] = o == R || pw[o] > fing_min;
            const double gs = std::sqrt(gn) + 1e-12;
            for (int d = 0; d < 4; d++) m[d] = std::real(cm[d]) / gs;
            int dh = (int)(std::max_element(m, m + 4) - m);
            int dn = 0;
            for (int d = 1; d < 4; d++) if (std::abs(acc[d]) > std::abs(acc[dn])) dn = d;
            // Presence: the combined correlation of the decided hypothesis. With no other finger
            // active it is |acc[dh]|, as before; the weights do not depend on this symbol's
            // noise, so on noise it keeps the one-finger distribution.
            bq += e > 0 ? std::abs(cm[dh]) / gs / std::sqrt(e * kWalshLen) : 0;
            // carrier loop update, then predict the gain at the next symbol centre
            cplx meas = acc[dn] / (double)kWalshLen;
            double pe = std::arg(meas * std::conj(h));
            double mag = 0.8 * std::abs(h) + 0.2 * std::abs(meas);
            wr += kPllB * pe / kWalshLen;
            carrier_phase = std::remainder(carrier_phase + wr * kWalshLen, 2 * M_PI);
            h = std::polar(mag, std::arg(h) + kPllA * pe + wr * kWalshLen);
            {
                // other fingers: smoothed on the decided hypothesis, advanced by the residual
                // frequency to the next symbol centre
                const cplx adv = std::polar(1.0, wr * kWalshLen);
                for (int o = 0; o < NF; o++) {
                    if (o == R) continue;
                    const cplx fm = A[(size_t)o * 4 + dh] / (double)kWalshLen;
                    g[o] = adv * ((1 - kFingA) * g[o] + kFingA * fm);
                    pw[o] = (1 - kFingP) * pw[o] + kFingP * std::norm(fm);
                }
            }
            {
                cplx al[4], ar[4];
                walsh_corr(in, pos + (long)i * kWalshLen, off, alt, al, nullptr, wr, tau - dl);
                walsh_corr(in, pos + (long)i * kWalshLen, off, alt, ar, nullptr, wr, tau + dl);
                double vl = std::abs(al[dn]), vc = std::abs(acc[dn]), vr = std::abs(ar[dn]);
                double den = vl - 2 * vc + vr, x = 0;
                if (den < 0) x = std::max(-1.0, std::min(1.0, 0.5 * (vl - vr) / den)) * dl;
                tau += kTimA * x;
            }
            const double a0 = std::real(cm[0]), a1 = std::real(cm[1]);
            const double a2 = std::real(cm[2]), a3 = std::real(cm[3]);
            evidence[2 * i] = std::max(a0, a1) - std::max(a2, a3);
            evidence[2 * i + 1] = std::max(a0, a2) - std::max(a1, a3);
            // soft bits, positive = bit 0; first bit (MSB) is fetched first (D.5.1.2.3.1).
            // The first pass uses correlation energy because path phase can change in a fade.
            // Keep the coherent correlations separately to evaluate re-encoding agreement.
            double mw[4];
            for (int d = 0; d < 4; d++) {
                mw[d] = std::norm(acc[d]);
                for (int o = 0; o < NF; o++) {
                    if (o == R || !(pw[o] > fing_min)) continue;
                    mw[d] += std::norm(A[(size_t)o * 4 + d]);
                }
            }
            double b1_0 = std::max(mw[0], mw[1]), b1_1 = std::max(mw[2], mw[3]);
            double b0_0 = std::max(mw[0], mw[2]), b0_1 = std::max(mw[1], mw[3]);
            blk[2 * i] = (b1_0 - b1_1) / kWalshLen;
            blk[2 * i + 1] = (b0_0 - b0_1) / kWalshLen;
            if (alt) {
                // block-boundary check: does the alternate set beat the normal set here?
                cplx accn[4];
                walsh_corr(in, pos + (long)i * kWalshLen, off, false, accn, nullptr, wr, tau);
                double an = 0, aa = 0;
                for (int d = 0; d < 4; d++) { an = std::max(an, std::abs(accn[d])); aa = std::max(aa, std::abs(acc[d])); }
                alt_wins = aa > an;
            }
        }
        bq /= nsym;
        if (in.verbose)
            std::fprintf(stderr, "walsh block %d at sym %ld: corr %.3f alt_last %d\n", r.blocks_decoded, pos, bq,
                         alt_wins);
        // No Walsh signal where a block is due. On noise the block mean is 0.183 +- 0.003; a
        // signal at a 3 kHz SNR of -6 dB gives 0.50 and at -12 dB 0.31 (Monte Carlo, 640 symbols).
        const bool weak_block = bq < 0.25;
        if (weak_block && (r.blocks_decoded == 0 || !pending.empty())) break;
        pos += (long)nsym * kWalshLen;
        // D.5.3.3.2 load / D.5.3.3.3 fetch: coded bit n sits at (n*inc) mod size
        std::vector<double> coded(nbits);
        for (int n = 0; n < nbits; n++) coded[n] = blk[(size_t)(((long)n * ip->increment) % nbits)];
        std::vector<double> s1, s2;
        if (!depuncture(coded, ip->input_bits, *wp, s1, s2)) { r.payload_skip_reason = "puncture length mismatch"; return; }
        std::vector<int> v = viterbi_tb(s1, s2, code);
        // Use the first codeword as training for the second pass. Estimate gain from
        // neighbouring symbols while excluding the symbol being scored.
        std::vector<int> interleaved(nbits);
        for (int j = 0; j < ip->input_bits; ++j) {
            int state = 0;
            for (int d = 1; d <= 6; ++d)
                state |= v[(j - d + ip->input_bits) % ip->input_bits] << (d - 1);
            const int pair = code.out(state, v[j]);
            interleaved[(2L * j * ip->increment) % nbits] = pair & 1;
            interleaved[((2L * j + 1) * ip->increment) % nbits] = (pair >> 1) & 1;
        }
        std::vector<double> rescored(nbits);
        for (int i = 0; i < nsym; ++i) {
            double m[4]{};
            for (int o = 0; o < NF; ++o) {
                if (!used[i][o]) continue;
                cplx gain = 0;
                double observations = 0;
                for (int j = std::max(0, i - 8); j <= std::min(nsym - 1, i + 8); ++j) {
                    if (j == i) continue;
                    const int d = 2 * interleaved[2 * j] + interleaved[2 * j + 1];
                    const double weight = 9 - std::abs(j - i);
                    gain += weight * corr[j][o * 4 + d];
                    observations += weight;
                }
                if (!observations) continue;
                for (int d = 0; d < 4; ++d)
                    m[d] += std::real(corr[i][o * 4 + d] * std::conj(gain)) / observations;
            }
            rescored[2 * i] = std::max(m[0], m[1]) - std::max(m[2], m[3]);
            rescored[2 * i + 1] = std::max(m[0], m[2]) - std::max(m[1], m[3]);
        }
        for (int n = 0; n < nbits; ++n)
            coded[n] = rescored[(static_cast<long>(n) * ip->increment) % nbits];
        if (!depuncture(coded, ip->input_bits, *wp, s1, s2)) return;
        auto refined = ip->input_bits == 40 ? walsh_closed_path(s1, s2, code)
                                            : viterbi_tb(s1, s2, code);
        // Deep fades can leave a valid Short block boundary while corrupting
        // enough code bits for the single best trellis path to be unreliable.
        if (!weak_block && bq < 0.32 && ip->input_bits == 40 && alt_wins) {
            // A corrupt first codeword can bias the decision-directed rescore.
            // Seed the candidate list with the original observations.
            for (int n = 0; n < nbits; ++n)
                coded[n] = blk[(static_cast<long>(n) * ip->increment) % nbits];
            if (!depuncture(coded, ip->input_bits, *wp, s1, s2)) return;
            if (!recovery_delay_measured) {
                recovery_delay = in.path_delay();
                recovery_delay_measured = true;
            }
            if (recovery_delay)
                refined = walsh_recover(in, pos - nsym * kWalshLen, recovery_timing, recovery_delay,
                                        s1, s2, code, refined, ip->increment);
        }
        if (weak_block && v != refined) break;
        v = std::move(refined);
        for (int n = 0; n < nbits; ++n)
            coded[n] = evidence[(static_cast<long>(n) * ip->increment) % nbits];
        if (!depuncture(coded, ip->input_bits, *wp, s1, s2)) return;
        int observed = 0, agreeing = 0;
        for (int j = 0; j < ip->input_bits; ++j) {
            int state = 0;
            for (int d = 1; d <= 6; ++d)
                state |= v[(j - d + ip->input_bits) % ip->input_bits] << (d - 1);
            const int out = code.out(state, v[j]);
            if (s1[j] != 0) { ++observed; agreeing += ((out & 1) ? -s1[j] : s1[j]) > 0; }
            if (s2[j] != 0) { ++observed; agreeing += ((out & 2) ? -s2[j] : s2[j]) > 0; }
        }
        const double ag = observed ? static_cast<double>(agreeing) / observed : 0;
        int Nin = ip->input_bits;
        if (weak_block) {
            for (int i = 0; i < Nin; ++i) pending.push_back(v[((i - 6) % Nin + Nin) % Nin]);
            pending_agreement = ag;
            pending_alt = alt_wins;
            pending_quality = bq;
            continue;
        }
        if (!pending.empty()) {
            outbits.insert(outbits.end(), pending.begin(), pending.end());
            pending.clear();
            agree_sum += pending_agreement;
            r.walsh_alt_blocks += pending_alt;
            qsum += pending_quality;
            ++qn;
            ++r.blocks_decoded;
        }
        agree_sum += ag;
        r.walsh_alt_blocks += alt_wins;
        qsum += bq;
        ++qn;
        for (int i = 0; i < Nin; i++) outbits.push_back(v[((i - 6) % Nin + Nin) % Nin]);
        r.blocks_decoded++;
        accepted_end = pos;
        if (walsh_find_eom(outbits, r)) break;
    }
    r.end_sym = accepted_end;  // end of the last block decoded (appd_stream.h)
    r.code_reversed = 0;
    r.reencode_agree = r.blocks_decoded ? agree_sum / r.blocks_decoded : 0;
    r.probe_quality = qn ? qsum / qn : 0;  // WID 0 has no probes: mean Walsh correlation
    long nb = r.eom ? r.eom_bit : (long)outbits.size();
    for (long i = 0; i + 8 <= nb; i += 8) {
        int b = 0;
        for (int k = 0; k < 8; k++) b = (b << 1) | outbits[i + k];  // MSB first
        r.bytes.push_back((uint8_t)b);
    }
    if (r.blocks_decoded == 0) r.payload_skip_reason = "no complete interleaver block";
}

}  // namespace m110d

#endif
