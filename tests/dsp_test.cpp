// dsp_test.cpp - Spirez engine tests. Built and run by tools/run_tests.py (exit code = number of failures).
//
// SPDX-License-Identifier: MIT

#include "spirez_engine.h"
#include "spirez_map.h"
#include "spirez_params.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <limits>
#include <memory>
#include <random>
#include <vector>

using namespace spp;

static int gFail = 0;
static void check(bool ok, const char* what)
{
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++gFail;
}

constexpr float FS = 48000.0f;

static std::vector<float> defaults()
{
    std::vector<float> v(kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = kDef[i];
    return v;
}

// plucked saw notes: one every 0.5 s, decaying, slightly different left and right
static void pluckIn(std::vector<float>& L, std::vector<float>& R, int n, float amp = 0.5f, int onlyFirst = -1)
{
    L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
    static const double f[] = { 220.0, 277.2, 329.6, 440.0 };
    const int step = (int)(FS * 0.5f);
    for (int i = 0; i < n; ++i)
    {
        const int note = i / step;
        if (onlyFirst >= 0 && note >= onlyFirst) continue;
        const double t = (i % step) / (double)FS;
        const double s = 2.0 * std::fmod(t * f[note % 4], 1.0) - 1.0;
        const float v = (float)(amp * s * std::exp(-t * 9.0));
        L[(size_t)i] = v;
        R[(size_t)i] = v * 0.93f;
    }
}

static void noiseIn(std::vector<float>& L, std::vector<float>& R, int n, int on, float amp = 0.3f)
{
    std::mt19937 g(7);
    std::uniform_real_distribution<float> u(-1.0f, 1.0f);
    L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
    for (int i = 0; i < on && i < n; ++i) { const float v = amp * u(g); L[(size_t)i] = v; R[(size_t)i] = v; }
}

struct Out { std::vector<float> l, r; };

static Out render(const std::vector<float>& v, const std::vector<float>& inL, const std::vector<float>& inR, int block = 128)
{
    auto e = std::make_unique<sp::Engine>();
    e->set(toSettings(v.data()));
    e->prepare(FS);
    const int n = (int)inL.size();
    Out o;
    o.l.assign((size_t)n, 0.0f); o.r.assign((size_t)n, 0.0f);
    for (int i = 0; i < n; i += block)
    {
        const int m = std::min(block, n - i);
        e->set(toSettings(v.data()));
        e->process(inL.data() + i, inR.data() + i, o.l.data() + i, o.r.data() + i, m);
    }
    return o;
}

static double rms(const std::vector<float>& x, size_t a, size_t b)
{
    double s = 0.0;
    b = std::min(b, x.size());
    for (size_t i = a; i < b; ++i) s += (double)x[i] * x[i];
    return std::sqrt(s / std::max<size_t>(1, b - a));
}
static double peak(const std::vector<float>& x)
{
    double p = 0.0;
    for (float v : x) p = std::max(p, (double)std::fabs(v));
    return p;
}
static bool finite(const std::vector<float>& x)
{
    for (float v : x) if (!std::isfinite(v)) return false;
    return true;
}
static double db(double a) { return 20.0 * std::log10(std::max(a, 1e-12)); }

// energy above ~2 kHz against the whole (a first difference is a crude high-pass)
static double brightness(const std::vector<float>& x, size_t a, size_t b)
{
    double hi = 0.0, all = 0.0;
    for (size_t i = a + 1; i < b && i < x.size(); ++i)
    {
        const double d = (double)x[i] - x[i - 1];
        hi += d * d; all += (double)x[i] * x[i];
    }
    return hi / std::max(all, 1e-20);
}

int main()
{
    const size_t S = (size_t)FS;
    std::vector<float> inL, inR;

    // ---- 1. defaults: alive, finite, stereo, near the input's level ---------------------------------------------
    {
        const int n = (int)(FS * 8);
        pluckIn(inL, inR, n);
        const Out o = render(defaults(), inL, inR);
        check(finite(o.l) && finite(o.r), "defaults: finite");
        check(peak(o.l) < 0.98 && peak(o.r) < 0.98, "defaults: below full scale");
        const double dIn = db(rms(inL, S, 8 * S)), dOut = db(rms(o.l, S, 8 * S));
        std::printf("      defaults: in %.1f dB, out %.1f dB (%+.1f)\n", dIn, dOut, dOut - dIn);
        check(dOut - dIn > -2.0 && dOut - dIn < 2.5, "defaults: within -2..+2.5 dB of the input");
        double diff = 0.0;
        for (size_t i = S; i < 8 * S; ++i) diff += std::fabs((double)o.l[i] - o.r[i]);
        check(diff / (7.0 * S) > 1e-4, "defaults: left and right differ (stereo)");
    }

    // ---- 2. bypass ------------------------------------------------------------------------------------------------
    {
        const int n = (int)(FS * 3);
        pluckIn(inL, inR, n, 0.99f);
        auto v = defaults();
        v[kEngage] = 0; v[kTails] = 0;
        const Out o = render(v, inL, inR);
        bool same = true;
        for (int i = 0; i < n; ++i) if (o.l[(size_t)i] != inL[(size_t)i] || o.r[(size_t)i] != inR[(size_t)i]) { same = false; break; }
        check(same, "Activate off, Tails off: output is the input, sample for sample");
        v[kTails] = 1;
        pluckIn(inL, inR, n, 0.5f);
        const Out t = render(v, inL, inR);
        double d = 0.0;
        for (int i = 0; i < n; ++i) d = std::max(d, (double)std::fabs(t.l[(size_t)i] - inL[(size_t)i]));
        check(d < 1e-6, "Activate off from the start, Tails on: still the input (nothing was fed in)");
    }

    // ---- 3. Mix 0 is the dry sound ---------------------------------------------------------------------------------
    {
        const int n = (int)(FS * 2);
        pluckIn(inL, inR, n);
        auto v = defaults();
        v[kMix] = 0;
        const Out o = render(v, inL, inR);
        double d = 0.0;
        for (int i = 2000; i < n; ++i) d = std::max(d, (double)std::fabs(o.l[(size_t)i] - inL[(size_t)i]));
        check(d < 1e-4, "Mix 0: dry only");
    }

    // ---- 4. Length sets the decay: RT60 measured on a noise burst, Filter 0, wet only ----------------------------
    {
        struct Case { float length; } cases[] = { { 20 }, { 64 }, { 96 } };
        double prev = 0.0;
        bool grows = true, near = true;
        for (const Case& c : cases)
        {
            const double want = sp::lengthSec(c.length);
            const int n = (int)(FS * std::min(30.0, want * 1.6 + 3.0));
            noiseIn(inL, inR, n, (int)(FS * 0.5f));
            auto v = defaults();
            v[kLength] = c.length; v[kMix] = 127; v[kFilter] = 0;
            const Out o = render(v, inL, inR);
            // level 0.2 s after the burst, then the time it takes to fall 30 dB, doubled
            const size_t t0 = (size_t)(FS * 0.7);
            const double ref = db(rms(o.l, t0, t0 + 4800));
            double t30 = -1.0;
            for (size_t t = t0; t + 4800 < o.l.size(); t += 2400)
                if (db(rms(o.l, t, t + 4800)) < ref - 30.0) { t30 = (double)(t - t0) / FS; break; }
            const double got = t30 * 2.0;
            std::printf("      Length %3.0f: RT60 wanted %.2f s, measured %.2f s\n", c.length, want, got);
            if (!(got > want * 0.5 && got < want * 1.6)) near = false;
            if (got <= prev) grows = false;
            prev = got;
        }
        check(near, "Length: measured RT60 within 0.5x..1.6x of the value on the screen");
        check(grows, "Length: more Length, longer decay");
    }

    // ---- 5. Stretch: the first reflections arrive twice as late, and the sound is duller -------------------------
    {
        const int n = (int)(FS * 2);
        auto first = [&](bool stretch, double& bright) {
            inL.assign((size_t)n, 0.0f); inR.assign((size_t)n, 0.0f);
            inL[100] = inR[100] = 0.9f;
            auto v = defaults();
            v[kMix] = 127; v[kFilter] = 0; v[kStretch] = stretch ? 1.0f : 0.0f; v[kMorph] = 0; v[kLength] = 40;
            const Out o = render(v, inL, inR);
            bright = brightness(o.l, 4800, (size_t)n);
            for (int i = 101; i < n; ++i) if (std::fabs(o.l[(size_t)i]) > 1e-4f) return i - 100;
            return -1;
        };
        double b1 = 0, b2 = 0;
        const int a = first(false, b1), b = first(true, b2);
        std::printf("      first sound after %d samples, stretched %d (x%.2f); brightness %.4f -> %.4f\n", a, b,
                    a > 0 ? (double)b / a : 0.0, b1, b2);
        check(a > 0 && b > 0 && (double)b / a > 1.8 && (double)b / a < 2.2, "Stretch: every time doubles (half clock)");
        check(b2 < b1 * 0.6, "Stretch: the response drops (darker)");
    }

    // ---- 6. Stretch with Morph: the clock glides, it does not jump -------------------------------------------------
    {
        auto e = std::make_unique<sp::Engine>();
        auto v = defaults();
        v[kMorph] = 64;                                    // about 2.5 s
        e->set(toSettings(v.data()));
        e->prepare(FS);
        std::vector<float> z(128, 0.0f), o1(128), o2(128);
        e->process(z.data(), z.data(), o1.data(), o2.data(), 128);
        v[kStretch] = 1;
        e->set(toSettings(v.data()));
        double tHalf = -1.0;
        float mid = 1.0f;
        for (int blk = 0; blk < (int)(FS * 6 / 128); ++blk)
        {
            e->process(z.data(), z.data(), o1.data(), o2.data(), 128);
            if (blk == (int)(FS * 1.0f / 128)) mid = e->clockRatio();
            if (tHalf < 0 && e->clockRatio() <= 0.5001f) tHalf = blk * 128.0 / FS;
        }
        std::printf("      Morph %.1f s: clock at 1 s = %.3f, reached half speed after %.2f s\n", (double)sp::morphSec(64), (double)mid, tHalf);
        check(mid < 0.98f && mid > 0.52f, "Morph: the clock is on its way after 1 s");
        check(tHalf > sp::morphSec(64) * 0.9 && tHalf < sp::morphSec(64) * 1.1, "Morph: half speed is reached in the time on the screen");
    }

    // ---- 7. the filter: Man mode moves left and right opposite ways; Filter 0 takes it out ------------------------
    {
        const int n = (int)(FS * 4);
        noiseIn(inL, inR, n, n, 0.2f);
        auto v = defaults();
        v[kMix] = 127; v[kFilter] = 127; v[kLength] = 40;
        v[kFrequency] = 112;
        const Out hi = render(v, inL, inR);
        v[kFrequency] = 16;
        const Out lo = render(v, inL, inR);
        const double hl = brightness(hi.l, S, 4 * S), hr = brightness(hi.r, S, 4 * S);
        const double ll = brightness(lo.l, S, 4 * S), lr = brightness(lo.r, S, 4 * S);
        std::printf("      brightness  Frequency high: L %.4f R %.4f   low: L %.4f R %.4f\n", hl, hr, ll, lr);
        check(hl > hr * 4.0, "Man, Frequency high: left open, right closed");
        check(lr > ll * 4.0, "Man, Frequency low: right open, left closed");
        v[kFilter] = 0;
        const Out off = render(v, inL, inR);
        const double ol = brightness(off.l, S, 4 * S), orr = brightness(off.r, S, 4 * S);
        check(ol > ll * 4.0 && std::fabs(ol - orr) < 0.5 * ol, "Filter 0: no low-pass, both sides alike");
    }

    // ---- 8. LFO mode pans the brightness; Env mode opens with level ------------------------------------------------
    {
        const int n = (int)(FS * 12);
        noiseIn(inL, inR, n, n, 0.2f);
        auto v = defaults();
        v[kMix] = 127; v[kFilter] = 127; v[kLength] = 30; v[kMode] = 2; v[kFrequency] = 80;     // about 0.55 Hz
        const Out o = render(v, inL, inR);
        double mn = 1e9, mx = -1e9;
        for (size_t t = 2 * S; t + 4800 < o.l.size(); t += 2400)
        {
            const double d = db(rms(o.l, t, t + 4800)) - db(rms(o.r, t, t + 4800));
            mn = std::min(mn, d); mx = std::max(mx, d);
        }
        std::printf("      LFO: left-right balance swings %.1f .. %+.1f dB\n", mn, mx);
        check(mx > 2.0 && mn < -2.0, "LFO: the sweep crosses the stereo field");
        v[kMode] = 1; v[kFrequency] = 110;
        noiseIn(inL, inR, (int)(FS * 4), (int)(FS * 4), 0.4f);
        const Out loud = render(v, inL, inR);
        noiseIn(inL, inR, (int)(FS * 4), (int)(FS * 4), 0.004f);
        const Out quiet = render(v, inL, inR);
        const double bl = brightness(loud.l, S, 4 * S), bq = brightness(quiet.l, S, 4 * S);
        std::printf("      Env: brightness loud %.4f, quiet %.4f\n", bl, bq);
        check(bl > bq * 3.0, "Env: louder playing opens the filter");
    }

    // ---- 9. Preset scenes override the panel ----------------------------------------------------------------------
    {
        const int n = (int)(FS * 3);
        pluckIn(inL, inR, n);
        auto v = defaults();
        v[kPreset] = 5;
        const Out a = render(v, inL, inR);
        v[kLength] = 3; v[kFrequency] = 120; v[kMix] = 10; v[kFilter] = 3; v[kMode] = 2;
        const Out b = render(v, inL, inR);
        bool same = true;
        for (int i = 0; i < n; ++i) if (a.l[(size_t)i] != b.l[(size_t)i]) { same = false; break; }
        check(same, "Preset 5: the scene plays whatever the five stored knobs say");
        v[kPreset] = 0;
        const Out c = render(v, inL, inR);
        double d = 0.0;
        for (int i = 0; i < n; ++i) d = std::max(d, (double)std::fabs(a.l[(size_t)i] - c.l[(size_t)i]));
        check(d > 1e-3, "Preset Live: the knobs are back");
    }

    // ---- 10. Bend Off is the stock pedal, bit for bit, in every mode ------------------------------------------------
    {
        const int n = (int)(FS * 3);
        pluckIn(inL, inR, n);
        bool same = true;
        std::mt19937 g(3);
        std::uniform_real_distribution<float> u(0.0f, 127.0f);
        for (int mode = 0; mode < 3 && same; ++mode)
            for (int st = 0; st < 2 && same; ++st)
            {
                auto v = defaults();
                v[kMode] = (float)mode; v[kStretch] = (float)st; v[kMorph] = 30;
                const Out a = render(v, inL, inR);
                for (int k = kBXtal; k <= kBStarve; ++k) v[(size_t)k] = u(g);
                v[kBMatrix] = (float)(1 + mode % 2);
                v[kBend] = 0;
                const Out b = render(v, inL, inR);
                for (int i = 0; i < n; ++i)
                    if (a.l[(size_t)i] != b.l[(size_t)i] || a.r[(size_t)i] != b.r[(size_t)i]) { same = false; break; }
            }
        check(same, "Bend Off with random bends: bit-identical to stock (3 modes x Stretch)");
        auto v = defaults();
        const Out a = render(v, inL, inR);
        v[kBend] = 1;
        const Out b = render(v, inL, inR);
        bool id = true;
        for (int i = 0; i < n; ++i) if (a.l[(size_t)i] != b.l[(size_t)i]) { id = false; break; }
        check(id, "Bend On with every bend at 0: still stock");
    }

    // ---- 11. every bend does something, stays bounded, and the tail dies -------------------------------------------
    {
        const int n = (int)(FS * 24);
        pluckIn(inL, inR, n, 0.5f, 8);                       // four seconds of notes, then silence
        auto base = defaults();
        base[kLength] = 56;                                  // about 4 s
        const Out stock = render(base, inL, inR);
        bool all = true;
        for (int k = kBXtal; k <= kBMatrix; ++k)
        {
            auto v = base;
            v[kBend] = 1;
            v[(size_t)k] = k == kBMatrix ? 2.0f : 127.0f;
            const Out o = render(v, inL, inR);
            double d = 0.0;
            for (size_t i = 0; i < 4 * S; ++i) d = std::max(d, (double)std::fabs(o.l[i] - stock.l[i]));
            const double tail = db(rms(o.l, 22 * S, 24 * S));
            const bool ok = finite(o.l) && finite(o.r) && peak(o.l) < 0.951 && d > 1e-3 && tail < -50.0;
            std::printf("      bend %d at full: differs by %.3f, peak %.2f, tail after 18 s %.1f dB  %s\n", k - kBXtal, d, peak(o.l), tail, ok ? "" : "<--");
            if (!ok) all = false;
        }
        check(all, "each bend at full: audible, finite, bounded, the tail dies");
        auto v = base;
        v[kBend] = 1;
        for (int k = kBXtal; k <= kBStarve; ++k) v[(size_t)k] = 127;
        v[kBMatrix] = 1; v[kLength] = 127; v[kReso] = 127; v[kFilter] = 127;
        const Out o = render(v, inL, inR);
        check(finite(o.l) && peak(o.l) < 0.951 && peak(o.r) < 0.951, "every bend at full, Length, Reso and Filter at full: finite and bounded");
    }

    // ---- 12. every factory program: finite, under full scale, not silent, with a tail ----------------------------
    {
        const int n = (int)(FS * 10);
        pluckIn(inL, inR, n, 0.5f, 8);
        bool all = true;
        int idx = 0;
        for (const ProgDef& pd : programs())
        {
            auto v = defaults();
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            const Out o = render(v, inL, inR);
            const double body = db(std::max(rms(o.l, S, 4 * S), rms(o.r, S, 4 * S)));
            const double tail = db(std::max(rms(o.l, (size_t)(4.6 * S), (size_t)(5.6 * S)), rms(o.r, (size_t)(4.6 * S), (size_t)(5.6 * S))));
            const double in = db(rms(inL, S, 4 * S));
            const bool ok = finite(o.l) && finite(o.r) && peak(o.l) < 0.98 && peak(o.r) < 0.98 && body > -40.0 && tail > -90.0
                            && body - in < 4.0 && body - in > -6.0;
            std::printf("      %2d %-22s body %+5.1f dB vs in, tail %6.1f dB, peak %.2f  %s\n", idx++, pd.name, body - in, tail,
                        std::max(peak(o.l), peak(o.r)), ok ? "" : "<--");
            if (!ok) all = false;
        }
        check(all, "all programs: finite, under full scale, level within -6..+4 dB, a tail after the notes stop");
    }

    // ---- 13. stress: random parameters every block, odd block sizes, NaN and full-scale input ---------------------
    {
        auto e = std::make_unique<sp::Engine>();
        e->prepare(FS);
        std::mt19937 g(11);
        std::uniform_real_distribution<float> u(0.0f, 1.0f);
        std::vector<float> a(512), b(512), oL(512), oR(512);
        bool ok = true;
        double pk = 0.0;
        for (int blk = 0; blk < 4000 && ok; ++blk)
        {
            float v[kNumParams];
            for (int k = 0; k < kNumParams; ++k) v[k] = u(g) * 127.0f;
            v[kMode] = std::floor(u(g) * 2.99f); v[kPreset] = std::floor(u(g) * 8.99f); v[kBMatrix] = std::floor(u(g) * 2.99f);
            v[kStretch] = u(g) < 0.5f; v[kEngage] = u(g) < 0.8f; v[kTails] = u(g) < 0.5f; v[kBend] = u(g) < 0.6f;
            e->set(toSettings(v));
            const int m = 1 + (int)(u(g) * 511.0f);
            for (int i = 0; i < m; ++i) { a[(size_t)i] = 2.0f * u(g) - 1.0f; b[(size_t)i] = 2.0f * u(g) - 1.0f; }
            if (blk % 97 == 0) a[0] = std::numeric_limits<float>::quiet_NaN();
            if (blk % 131 == 0) b[1] = std::numeric_limits<float>::infinity();
            if (blk % 211 == 0) e->reset();
            e->process(a.data(), b.data(), oL.data(), oR.data(), m);
            for (int i = 0; i < m; ++i)
            {
                if (!std::isfinite(oL[(size_t)i]) || !std::isfinite(oR[(size_t)i])) { ok = false; break; }
                pk = std::max(pk, (double)std::max(std::fabs(oL[(size_t)i]), std::fabs(oR[(size_t)i])));
            }
        }
        std::printf("      stress peak %.2f\n", pk);
        check(ok && pk <= 1.0001, "stress: 4000 random blocks, NaN / Inf input: finite and bounded");
    }

    // ---- 14. sample rates ------------------------------------------------------------------------------------------
    {
        bool ok = true;
        for (float fs : { 44100.0f, 88200.0f, 96000.0f, 192000.0f })
        {
            auto e = std::make_unique<sp::Engine>();
            auto v = defaults();
            e->set(toSettings(v.data()));
            e->prepare(fs);
            std::vector<float> a(256), oL(256), oR(256);
            double p = 0.0, en = 0.0;
            for (int blk = 0; blk < (int)(fs * 2 / 256); ++blk)
            {
                for (int i = 0; i < 256; ++i) a[(size_t)i] = 0.3f * std::sin(0.03f * (float)(blk * 256 + i));
                e->process(a.data(), a.data(), oL.data(), oR.data(), 256);
                for (float x : oL) { if (!std::isfinite(x)) ok = false; p = std::max(p, (double)std::fabs(x)); en += (double)x * x; }
            }
            if (p > 1.0 || en < 1.0) ok = false;
        }
        check(ok, "44.1 / 88.2 / 96 / 192 kHz: runs, finite, sounding");
    }

    // ---- 15. speed -------------------------------------------------------------------------------------------------
    {
        const int n = (int)(FS * 20);
        pluckIn(inL, inR, n);
        auto v = defaults();
        v[kMode] = 2; v[kBend] = 1; v[kBJitter] = 60; v[kBRot] = 60;
        const auto t0 = std::chrono::steady_clock::now();
        const Out o = render(v, inL, inR);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("      20 s of audio in %.3f s: %.0fx real time on this PC (%.2f %% of a core), checksum %.3f\n", sec, 20.0 / sec,
                    sec / 20.0 * 100.0, rms(o.l, 0, o.l.size()));
        check(sec < 2.0, "speed: at least 10x real time on the PC");
    }

    std::printf("\n%d failure(s)\n", gFail);
    return gFail;
}
