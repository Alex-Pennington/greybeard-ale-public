// SPDX-License-Identifier: GPL-3.0-or-later
//
// The SDRplay receivers the SDRplay source drives (src/sdrplay_source.cpp), one table per model,
// apart from the API so the tests run off-air (tests/rsp2_record_test.cpp). Every number here is
// SDRplay's, from the SDRplay API 3.15:
//
//   hwVer   sdrplay_api.h: SDRPLAY_RSP2_ID 2, SDRPLAY_RSPdx_ID 4, SDRPLAY_RSPdxR2_ID 7.
//           The API guide (3.15, section 2) says: "for the RSPdxR2, use RSPdx update and
//           structure parameters".
//   inputs  sdrplay_api_rsp2.h: ANTENNA_A, ANTENNA_B, and AMPORT_1 (the Hi-Z port);
//           sdrplay_api_rspDx.h: ANTENNA_A, ANTENNA_B, ANTENNA_C.
//   LNA     the API guide (3.15), section 5, "Gain Reduction Tables": the LNA states by frequency
//           range. Their counts match RSPII_NUM_LNA_STATES* and RSPDX_NUM_LNA_STATES* in the
//           headers. The RSPdx's "0-2 MHz (HDR mode)" row is left out: HDR mode is never enabled.
//   IF bw   sdrplay_api_tuner.h sdrplay_api_Bw_MHzT, one list for every model.

#pragma once

namespace gale {
namespace sdr {

enum class Model { None, Rsp2, RspDx, RspDxR2 };

inline Model model_of_hw(int hw_ver) {
    switch (hw_ver) {
    case 2: return Model::Rsp2;     // SDRPLAY_RSP2_ID
    case 4: return Model::RspDx;    // SDRPLAY_RSPdx_ID
    case 7: return Model::RspDxR2;  // SDRPLAY_RSPdxR2_ID
    default: return Model::None;
    }
}

inline bool is_dx(Model m) { return m == Model::RspDx || m == Model::RspDxR2; }

inline const char* model_name(Model m) {
    switch (m) {
    case Model::Rsp2: return "RSP2";
    case Model::RspDx: return "RSPdx";
    case Model::RspDxR2: return "RSPdxR2";
    default: return "none";
    }
}

// The word the source's name() and log lines carry ("rsp2 SERIAL").
inline const char* model_word(Model m) {
    switch (m) {
    case Model::Rsp2: return "rsp2";
    case Model::RspDx: return "rspdx";
    case Model::RspDxR2: return "rspdxr2";
    default: return "sdrplay";
    }
}

// The inputs, one letter each: the RSP2's H (Hi-Z, AM port 1), A and B; the RSPdx's A, B and C.
inline const char* antennas(Model m) { return m == Model::Rsp2 ? "HAB" : is_dx(m) ? "ABC" : ""; }

inline bool antenna_ok(Model m, char a) {
    if (!a) return false;
    for (const char* p = antennas(m); *p; ++p)
        if (*p == a) return true;
    return false;
}

// The input used when none is given: the RSP2's Hi-Z port (as before the RSPdx), the API's own
// default on the RSPdx (sdrplay_api_RspDxParamsT: "default: sdrplay_api_RspDx_ANTENNA_A").
inline char default_antenna(Model m) { return m == Model::Rsp2 ? 'H' : is_dx(m) ? 'A' : 0; }

// The LNA gain reduction tables, dB by LNA state (the API guide 3.15, section 5, pp. 38-39, "LNA GR (dB) by
// Frequency Range and LNAstate"). The footnote marks printed after some values (37², 64², 41², 15³, 34²) are
// not part of the number. Each row's length is the API's state count (the static_asserts in sdrplay_source.cpp).
struct GrRow { double upto_hz; int n; int gr[28]; };

// RSP2: the Hi-Z port (0-60 MHz) and ports A or B (0-420, 420-1000, 1000-2000 MHz).
inline const GrRow& rsp2_hiz_gr() {
    static const GrRow r = {60e6, 5, {0, 6, 12, 18, 37}};
    return r;
}
inline const GrRow* rsp2_ab_gr(int& n) {
    static const GrRow rows[] = {
        {420e6, 9, {0, 10, 15, 21, 24, 34, 39, 45, 64}},
        {1000e6, 6, {0, 7, 10, 17, 22, 41}},
        {2000e6, 6, {0, 5, 21, 15, 15, 34}},
    };
    n = sizeof rows / sizeof rows[0];
    return rows;
}

// RSPdx and RSPdxR2, by frequency only (HDR mode's 0-2 MHz row left out: HDR is never enabled).
inline const GrRow* rspdx_gr(int& n) {
    static const GrRow rows[] = {
        {12e6, 19, {0, 3, 6, 9, 12, 15, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60}},
        {50e6, 20, {0, 3, 6, 9, 12, 15, 18, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60}},
        {60e6, 25, {0, 3, 6, 9, 12, 20, 23, 26, 29, 32, 35, 38, 44, 47, 50, 53, 56, 59, 62, 65, 68, 71, 74, 77, 80}},
        {250e6, 27, {0, 3, 6, 9, 12, 15, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60, 63, 66, 69, 72, 75, 78,
                     81, 84}},
        {420e6, 28, {0, 3, 6, 9, 12, 15, 18, 24, 27, 30, 33, 36, 39, 42, 45, 48, 51, 54, 57, 60, 63, 66, 69, 72, 75,
                     78, 81, 84}},
        {1000e6, 21, {0, 7, 10, 13, 16, 19, 22, 25, 31, 34, 37, 40, 43, 46, 49, 52, 55, 58, 61, 64, 67}},
        {2000e6, 19, {0, 5, 8, 11, 14, 17, 20, 32, 35, 38, 41, 44, 47, 50, 53, 56, 59, 62, 65}},
    };
    n = sizeof rows / sizeof rows[0];
    return rows;
}

// The row in force at rf_hz: the range it falls in, and at a range's edge the one with fewer states, so every
// state it allows is a state of both ranges.
inline const GrRow& gr_row_at(const GrRow* rows, int n, double rf_hz) {
    int i = 0;
    while (i < n - 1 && rf_hz >= rows[i].upto_hz) ++i;
    if (i > 0 && rf_hz == rows[i - 1].upto_hz && rows[i - 1].n < rows[i].n) --i;
    return rows[i];
}

// The RSPdx row at rf_hz.
inline const GrRow& rspdx_row_at(double rf_hz) {
    int n = 0;
    const GrRow* rows = rspdx_gr(n);
    return gr_row_at(rows, n, rf_hz);
}

// The LNA gain reduction, dB, of a state at rf_hz on that input, or -1 when the model has no such state there.
// The RSP2's A/B rows above 420 MHz have 6 states, though lna_max keeps 8 there as it always has.
inline int lna_gr_db(Model m, char antenna, double rf_hz, int state) {
    if (state < 0) return -1;
    if (m == Model::Rsp2) {
        if (antenna == 'H') return state < rsp2_hiz_gr().n ? rsp2_hiz_gr().gr[state] : -1;
        int n = 0;
        const GrRow* rows = rsp2_ab_gr(n);
        const GrRow& r = gr_row_at(rows, n, rf_hz);
        return state < r.n ? r.gr[state] : -1;
    }
    if (!is_dx(m)) return -1;
    const GrRow& r = rspdx_row_at(rf_hz);
    return state < r.n ? r.gr[state] : -1;
}

// The RSPdx state at rf_hz whose gain reduction is closest to gr_db; of two as close, the one with more
// reduction.
inline int rspdx_state_nearest(double rf_hz, int gr_db) {
    const GrRow& r = rspdx_row_at(rf_hz);
    int best = 0;
    for (int s = 1; s < r.n; ++s) {
        const int d = r.gr[s] - gr_db, b = r.gr[best] - gr_db;
        if ((d < 0 ? -d : d) <= (b < 0 ? -b : b)) best = s;
    }
    return best;
}

// The highest LNA state (most attenuation) at rf_hz on that input.
//   RSP2: 4 on the Hi-Z port (5 states, 0-60 MHz), 8 on A or B (9 states, 0-420 MHz); as before
//   the RSPdx, the same at any frequency.
//   RSPdx and RSPdxR2: by frequency only. At a range's edge the smaller of the two ranges' counts.
inline int lna_max(Model m, char antenna, double rf_hz) {
    if (m == Model::Rsp2) return antenna == 'H' ? 4 : 8;
    if (!is_dx(m)) return 0;
    return rspdx_row_at(rf_hz).n - 1;
}

// rsp2-record's fixed LNA state when no --lna is given. RSP2: its most attenuation, as before the RSPdx (4 on
// the Hi-Z port, 37 dB; 8 on A or B). RSPdx and RSPdxR2: the state whose gain reduction is closest to the
// RSP2's at the same frequency on its own default input, so a recording on either receiver sits at the same
// LNA reduction. That is the Hi-Z port's 37 dB up to 60 MHz, where the Hi-Z port ends, and above it the RSP2's
// most attenuation on A or B (64, 41 and 34 dB in its three rows). The RSPdx's most attenuation (60 dB on HF)
// left an RSPdx recording 23 dB deafer than the RSP2's, below a leak the RSP2 heard.
inline int rsp2_record_ref_gr_db(double rf_hz) {
    if (rf_hz <= rsp2_hiz_gr().upto_hz) return rsp2_hiz_gr().gr[4];
    int n = 0;
    const GrRow* rows = rsp2_ab_gr(n);
    const GrRow& r = gr_row_at(rows, n, rf_hz);
    return r.gr[r.n - 1];
}
inline int fixed_lna(Model m, char antenna, double rf_hz) {
    if (m == Model::Rsp2) return lna_max(m, antenna, rf_hz);
    if (!is_dx(m)) return 0;
    return rspdx_state_nearest(rf_hz, rsp2_record_ref_gr_db(rf_hz));
}

// ale-scan's LNA states when none is given: below low_band_hz, between, and at and above
// high_band_hz (iq_source.h Rsp2Options). The RSP2's are the phoenix-wwv table on the Hi-Z dipole
// (12, 6 and 37 dB of LNA gain reduction on the Hi-Z port, API guide section 5). The RSPdx's are
// the states whose gain reduction is closest to those, by the rule of fixed_lna, in the rows the
// three bands fall in on HF: 12 dB is state 4 in its 0-12 and 12-50 MHz rows, 6 dB state 2, and
// below 9 MHz (its 0-12 MHz row) 36 dB, state 10, is the closest to 37 (39 dB, state 11, is 2 dB off).
struct LnaDefaults { int mid, high, low; };
inline LnaDefaults lna_defaults(Model m) {
    if (is_dx(m)) return {4, 2, 10};
    return {2, 1, 4};
}

}  // namespace sdr
}  // namespace gale
