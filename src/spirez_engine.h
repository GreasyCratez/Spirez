// spirez_engine.h - the Spirez DSP: a stereo reverberant filter.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (per channel, left and right run side by side and feed one shared reverb):
//
//   in --+--------------------------------------------------------------- dry ---------------+
//        |                                                                                   v
//        +-> [clock domain: runs at 1x, or glides down to 1/2x while STRETCH is on]         MIX -> LEVEL -> out
//               |                                                                            ^
//               v                                                                            |
//            micro loops (3 short feedback delays, 23..63 ms, long feedback)                 |
//               |                                                                            |
//               +-> resonant low-pass A (FILTER fades it in)                                 |
//               v                                                                            |
//            diffusers (3 all-passes) -> 8-line feedback delay network ("cathedral"),        |
//               |                        a gentle low-pass inside two of its lines           |
//               v                        (FILTER fades it in)                                |
//            resonant low-pass B (FILTER fades it in)                                        |
//               |                                                                            |
//        <- back to the host's clock (linear interpolation) -> lo cut -> width -> governor --+
//
// The cutoff of every low-pass comes from one control: the FREQUENCY knob (MAN: left and right move in opposite
// directions), your picking (ENV) or a slow sine that is opposite left and right (LFO).
// STRETCH does not process the sound: it slows the clock the whole wet engine runs on. Everything in it gets twice as
// long and an octave lower, the cutoffs and the LFO drop with it, and you hear the bend while the clock glides.
//
// Nothing here is measured from a real unit: the maker publishes no numbers. Every time, frequency and curve is our
// own choice (docs/DESIGN.md).
//
// Realtime: all memory is allocated in the constructor. process() allocates nothing, locks nothing, calls nobody.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace sp {

constexpr float kPi = 3.14159265358979f;

inline float clamp01(float x) { return x < 1.0f ? (x > 0.0f ? x : 0.0f) : 1.0f; }
inline float frac127(float v) { return clamp01(v / 127.0f); }
inline float levelDb(float v) { return (v >= 64.0f ? (v - 64.0f) / 63.0f : (v - 64.0f) / 64.0f) * 12.0f; }
inline float levelGain(float v) { return std::pow(10.0f, levelDb(v) / 20.0f); }
inline float lengthSec(float v) { return 0.6f * std::pow(75.0f, frac127(v)); }          // 0.6 .. 45 s (RT60)
inline float cutoffHz(float c) { return 70.0f * std::pow(2.0f, 7.6f * clamp01(c)); }    // 70 Hz .. 13.6 kHz
inline float lfoHz(float v) { return 0.03f * std::pow(100.0f, frac127(v)); }            // 0.03 .. 3 Hz
inline float morphSec(float v) { const float x = frac127(v); return 10.0f * x * x; }    // 0 (instant) .. 10 s
inline float resoQ(float v) { return 0.7f * std::pow(16.0f, frac127(v)); }              // 0.7 .. 11.2
inline float lowCutHz(float v) { return v < 0.5f ? 0.0f : 20.0f * std::pow(40.0f, frac127(v)); }   // off, 20 .. 800 Hz
inline float widthAmt(float v) { v = std::max(0.0f, v); return v <= 64.0f ? v / 64.0f : 1.0f + (v - 64.0f) / 63.0f; }   // 0 .. 2, 64 = 1

// The eight built-in scenes of the PRESET knob: Length, Frequency, Mode, Mix, Filter (the five things the pedal's own
// presets store that have a panel control).
struct Scene { float length, frequency; int mode; float mix, filter; };
constexpr Scene kScenes[8] = {
    { 46, 80, 0, 44, 40 },      // 1 chapel: short, open
    { 92, 62, 0, 60, 64 },      // 2 cathedral
    { 84, 40, 2, 64, 100 },     // 3 tidal: a slow sweep across the room
    { 70, 86, 1, 58, 112 },     // 4 bloom: opens with your picking
    { 120, 52, 0, 86, 90 },     // 5 drone keep
    { 100, 18, 2, 72, 127 },    // 6 slow pan
    { 60, 112, 0, 50, 30 },     // 7 glass hall
    { 110, 24, 0, 78, 127 },    // 8 dungeon
};

struct Settings
{
    float level = 64, length = 64, frequency = 64, mix = 64, filter = 64;
    int mode = 0, preset = 0;                    // mode 0 Man, 1 Env, 2 LFO; preset 0 = Live, 1..8 = a scene
    bool stretch = false, engage = true, tails = true;
    float morph = 50, reso = 67, width = 64, lowCut = 0;
    bool bend = false;
    float bXtal = 0, bJitter = 0, bAddr = 0, bRot = 0, bSqueal = 0, bStarve = 0;
    int bMatrix = 0;                             // 0 Stock, 1 Cross, 2 Invert
};

// A power-of-two delay line.
struct Line
{
    std::vector<float> buf;
    uint32_t mask = 0, w = 0;
    void alloc(uint32_t size) { buf.assign(size, 0.0f); mask = size - 1; w = 0; }
    void clear() { std::fill(buf.begin(), buf.end(), 0.0f); w = 0; }
    float read(uint32_t d) const { return buf[(w - d) & mask]; }
    float readFrac(float d) const
    {
        const uint32_t i = (uint32_t)d;
        const float f = d - (float)i;
        const float a = buf[(w - i) & mask], b = buf[(w - i - 1) & mask];
        return a + (b - a) * f;
    }
    void write(float x) { buf[w & mask] = x; ++w; }
};

// Topology-preserving state variable low-pass (after Zavalishin's "The Art of VA Filter Design"; the equations are
// textbook, the code is ours).
struct Svf
{
    float ic1 = 0, ic2 = 0, a1 = 0, a2 = 0, a3 = 0;
    void clear() { ic1 = ic2 = 0.0f; }
    void set(float g, float k)
    {
        a1 = 1.0f / (1.0f + g * (g + k));
        a2 = g * a1;
        a3 = g * a2;
    }
    float lp(float x)
    {
        const float v3 = x - ic2;
        const float v1 = a1 * ic1 + a2 * v3;
        const float v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1;
        ic2 = 2.0f * v2 - ic2;
        return v2;
    }
};

inline float softLimit(float x, float knee, float lim)  // linear to the knee, then bends over; never past lim
{
    const float a = std::fabs(x);
    if (a <= knee) return x;
    const float over = (a - knee) / (lim - knee);
    const float y = knee + (lim - knee) * (over / (1.0f + over));
    return x < 0.0f ? -y : y;
}

class Engine
{
public:
    static constexpr int kFdn = 8, kMicro = 3, kAp = 3, kCtl = 16;

    Engine()
    {
        for (auto& l : fdn_) l.alloc(32768);
        for (auto& c : micro_) for (auto& l : c) l.alloc(16384);
        for (auto& c : ap_) for (auto& l : c) l.alloc(4096);
    }

    void prepare(float fs)
    {
        fs_ = std::min(192000.0f, std::max(8000.0f, fs));
        const float k = fs_ / 48000.0f;
        static const int fdn48[kFdn] = { 1987, 2311, 2657, 2963, 3433, 3847, 4283, 4909 };
        static const int micro48[2][kMicro] = { { 1103, 1759, 2707 }, { 1297, 1933, 3011 } };
        static const int ap48[2][kAp] = { { 229, 373, 541 }, { 263, 409, 587 } };
        for (int i = 0; i < kFdn; ++i) fdnLen_[i] = (uint32_t)(fdn48[i] * k) | 1u;
        for (int c = 0; c < 2; ++c)
        {
            for (int i = 0; i < kMicro; ++i) microLen_[c][i] = (uint32_t)(micro48[c][i] * k) | 1u;
            for (int i = 0; i < kAp; ++i) apLen_[c][i] = (uint32_t)(ap48[c][i] * k) | 1u;
        }
        gainC_ = 1.0f - std::exp(-1.0f / (0.006f * fs_));
        govC_ = 1.0f - std::exp(-1.0f / (0.045f * fs_));
        holdC_ = std::exp(-1.0f / (8.0f * fs_));
        inC_ = 1.0f - std::exp(-1.0f / (0.25f * fs_));
        envAtk_ = 1.0f - std::exp(-1.0f / (0.004f * fs_));
        envRel_ = 1.0f - std::exp(-1.0f / (0.28f * fs_));
        cutC_ = 1.0f - std::exp(-(float)kCtl / (0.035f * fs_));
        dampC_ = 1.0f - std::exp(-2.0f * kPi * 6500.0f / fs_);
        microDampC_ = 1.0f - std::exp(-2.0f * kPi * 5200.0f / fs_);
        modInc_[0] = 0.31f / fs_;
        modInc_[1] = 0.47f / fs_;
        modDepth_ = 7.0f * k;
        reset();
    }

    void reset()
    {
        for (auto& l : fdn_) l.clear();
        for (auto& c : micro_) for (auto& l : c) l.clear();
        for (auto& c : ap_) for (auto& l : c) l.clear();
        for (auto& f : svfA_) f.clear();
        for (auto& f : svfB_) f.clear();
        for (auto& f : svfLoop_) f.clear();
        for (float& d : fdnDamp_) d = 0.0f;
        for (auto& c : microDamp_) for (float& d : c) d = 0.0f;
        acc_ = 0.0f; accL_ = accR_ = 0.0f; accN_ = 0;
        y0L_ = y0R_ = y1L_ = y1R_ = 0.0f;
        logR_ = 0.0f; ratio_ = 1.0f; ratioInit_ = false;
        env_ = 0.0f; lfoPh_ = 0.0f; modPh_[0] = 0.0f; modPh_[1] = 0.37f;
        cut_[0] = cut_[1] = 0.5f; cutInit_ = false;
        ctl_ = 0; hostCtl_ = 0;
        eng_ = s_.engage ? 1.0f : 0.0f;
        mixWet_ = mixDry_ = -1.0f; outG_ = -1.0f; widthS_ = -1.0f;
        hpL_ = hpR_ = 0.0f;
        pIn_ = pHold_ = pWet_ = 0.0f; gov_ = 1.0f;
        jit_ = jitTarget_ = 0.0f; jitCount_ = 0;
        rng_ = 0x2545F491u;
    }

    void set(const Settings& s) { s_ = s; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        // what the panel says, or the scene the PRESET knob picked
        float length = s_.length, frequency = s_.frequency, mix = s_.mix, filter = s_.filter;
        int mode = s_.mode;
        if (s_.preset >= 1 && s_.preset <= 8)
        {
            const Scene& sc = kScenes[s_.preset - 1];
            length = sc.length; frequency = sc.frequency; mode = sc.mode; mix = sc.mix; filter = sc.filter;
        }
        mode_ = mode;
        freq_ = frac127(frequency);
        filt_ = frac127(filter);
        const bool bend = s_.bend;

        // decay: every loop loses 60 dB in the same time
        const float t60 = lengthSec(length) * 1.22f;                         // the damping in the loops eats about a fifth
        const float lenX = frac127(length);
        float gsum = 0.0f;
        for (int i = 0; i < kFdn; ++i)
        {
            fdnG_[i] = std::pow(10.0f, -3.0f * (float)fdnLen_[i] / (t60 * fs_));
            gsum += fdnG_[i] * fdnG_[i];
        }
        fdnIn_ = std::sqrt(std::max(1.0e-5f, 1.0f - gsum / kFdn));          // long tails take less in, so they do not pile up
        int shift = 0;
        if (bend && s_.bAddr > 0.5f) shift = 1 + std::min(2, (int)(frac127(s_.bAddr) * 2.999f));
        float msum = 0.0f;
        for (int c = 0; c < 2; ++c)
            for (int i = 0; i < kMicro; ++i)
            {
                microRd_[c][i] = std::max<uint32_t>(8u, microLen_[c][i] >> shift);
                microG_[c][i] = std::pow(10.0f, -3.0f * (float)microRd_[c][i] / (0.6f * t60 * fs_));
                msum += microG_[c][i] * microG_[c][i];
            }
        microIn_ = std::sqrt(std::max(1.0e-5f, 1.0f - msum / (2 * kMicro)));
        apG_ = 0.42f + 0.28f * lenX;                                         // LENGTH also thickens the reflections
        q_ = resoQ(s_.reso);
        if (bend && s_.bSqueal > 0.0f) q_ *= 1.0f + 14.0f * frac127(s_.bSqueal) * frac127(s_.bSqueal);
        qComp_ = 1.0f / (1.0f + 0.22f * std::max(0.0f, std::min(q_, 12.0f) - 0.7f));
        rotQ_ = 0.0f;
        if (bend && s_.bRot > 0.5f) rotQ_ = std::pow(2.0f, -(13.0f - 10.0f * frac127(s_.bRot)));
        starve_ = bend ? frac127(s_.bStarve) : 0.0f;
        matrix_ = bend ? s_.bMatrix : 0;

        // the clock: 0 = full speed, -1 = half (one octave down)
        float logTarget = s_.stretch ? -1.0f : 0.0f;
        if (bend) logTarget -= frac127(s_.bXtal);
        const float msec = morphSec(s_.morph);
        const float logStep = msec < 0.004f ? 4.0f : 1.0f / (msec * fs_);
        const float jitAmt = bend ? 0.4f * frac127(s_.bJitter) : 0.0f;
        if (!ratioInit_) { logR_ = logTarget; ratio_ = std::exp2(logR_); ratioInit_ = true; }

        const float wetT = std::sin(frac127(mix) * 0.5f * kPi);
        const float dryT = std::cos(frac127(mix) * 0.5f * kPi);
        const float outT = levelGain(s_.level);
        const float widT = widthAmt(s_.width);
        if (mixWet_ < 0.0f) { mixWet_ = wetT; mixDry_ = dryT; outG_ = outT; widthS_ = widT; }
        const float engT = s_.engage ? 1.0f : 0.0f;
        const bool tails = s_.tails;
        const float fcut = lowCutHz(s_.lowCut);
        const float hpC = fcut > 0.0f ? 1.0f - std::exp(-2.0f * kPi * fcut / fs_) : 0.0f;

        for (int i = 0; i < n; ++i)
        {
            float l = inL[i], r = inR[i];
            if (!std::isfinite(l)) l = 0.0f;
            if (!std::isfinite(r)) r = 0.0f;

            eng_ += gainC_ * (engT - eng_);
            if (engT < 0.5f && eng_ < 1.0e-4f) eng_ = 0.0f;
            if (engT > 0.5f && eng_ > 0.9999f) eng_ = 1.0f;

            // ---- the clock ---------------------------------------------------------------------------------------
            if (--hostCtl_ <= 0)
            {
                hostCtl_ = kCtl;
                float target = logTarget;
                if (jitAmt > 0.0f)
                {
                    if (--jitCount_ <= 0)
                    {
                        jitTarget_ = bendNoise();
                        jitCount_ = 40 + (int)((bendNoise() * 0.5f + 0.5f) * 500.0f);
                    }
                    jit_ += 0.02f * (jitTarget_ - jit_);
                    target += jit_ * jitAmt;
                }
                const float step = logStep * kCtl;
                if (logR_ < target) logR_ = std::min(target, logR_ + step);
                else if (logR_ > target) logR_ = std::max(target, logR_ - step);
                ratio_ = logR_ >= 0.0f ? 1.0f : std::exp2(std::max(-2.5f, logR_));
            }
            accL_ += l * eng_;
            accR_ += r * eng_;
            ++accN_;
            acc_ += ratio_;
            if (acc_ >= 1.0f)
            {
                acc_ -= 1.0f;
                const float inv = 1.0f / (float)accN_;
                y0L_ = y1L_; y0R_ = y1R_;
                tick(accL_ * inv, accR_ * inv, y1L_, y1R_);
                accL_ = accR_ = 0.0f; accN_ = 0;
            }
            float wl = y0L_ + (y1L_ - y0L_) * acc_;
            float wr = y0R_ + (y1R_ - y0R_) * acc_;

            // ---- back on the host's clock: lo cut, width ---------------------------------------------------------
            if (hpC > 0.0f)
            {
                hpL_ += hpC * (wl - hpL_); wl -= hpL_;
                hpR_ += hpC * (wr - hpR_); wr -= hpR_;
            }
            widthS_ += gainC_ * (widT - widthS_);
            const float mid = 0.5f * (wl + wr), side = 0.5f * (wl - wr) * widthS_;
            wl = mid + side;
            wr = mid - side;

            // ---- level governor: the effect is kept from rising above the music that made it ---------------------
            const float mono = 0.5f * (l + r);
            pIn_ += inC_ * (mono * mono * eng_ - pIn_);
            pHold_ = std::max(pIn_, pHold_ * holdC_);
            pWet_ += govC_ * (0.5f * (wl * wl + wr * wr) - pWet_);
            float g = 1.0f;
            const float ceil = pHold_ * kRoom;
            if (pWet_ > ceil && pWet_ > 1.0e-9f) g = std::sqrt(std::max(ceil, 1.0e-9f) / pWet_);
            gov_ += gainC_ * (g - gov_);
            wl *= gov_;
            wr *= gov_;

            // ---- mix: the dry sound always passes when the pedal is off ------------------------------------------
            mixWet_ += gainC_ * (wetT - mixWet_);
            mixDry_ += gainC_ * (dryT - mixDry_);
            outG_ += gainC_ * (outT - outG_);
            if (eng_ <= 0.0f && !tails)
            {
                outL[i] = l;
                outR[i] = r;
                continue;
            }
            const float dry = 1.0f + eng_ * (mixDry_ - 1.0f);
            const float wet = mixWet_ * (tails ? 1.0f : eng_);
            const float lg = 1.0f + eng_ * (outG_ - 1.0f);
            outL[i] = softLimit((l * dry + wl * wet) * lg, 0.85f, 0.95f);
            outR[i] = softLimit((r * dry + wr * wet) * lg, 0.85f, 0.95f);
        }
    }

    float clockRatio() const { return ratio_; }

private:
    static constexpr float kRoom = 0.70f;        // the wet's power ceiling against the held input power
    static constexpr float kWetTrim = 3.6f;      // brings the raw reverb up to about the input's level

    float bendNoise()                             // BENT's own generator: -1..1
    {
        rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5;
        return (float)(int32_t)rng_ * (1.0f / 2147483648.0f);
    }

    static float coefG(float fc, float fs) { return std::tan(kPi * std::min(0.45f, std::max(20.0f / fs, fc / fs))); }

    void control(float xl, float xr)
    {
        // what moves the filter
        float cl, cr;
        if (mode_ == 1)
        {
            const float e = clamp01(std::sqrt(env_) * 2.4f);
            cl = 0.12f + (0.2f + 0.8f * freq_) * 0.86f * e;
            cr = cl;
        }
        else if (mode_ == 2)
        {
            lfoPh_ += lfoHz(freq_ * 127.0f) * (float)kCtl / fs_;
            if (lfoPh_ >= 1.0f) lfoPh_ -= 1.0f;
            const float s = std::sin(2.0f * kPi * lfoPh_);
            cl = 0.5f + 0.40f * s;
            cr = 0.5f - 0.40f * s;
        }
        else
        {
            cl = freq_;
            cr = 1.0f - freq_;
        }
        if (!cutInit_) { cut_[0] = cl; cut_[1] = cr; cutInit_ = true; }
        const float cc = mode_ == 1 ? std::min(1.0f, cutC_ * 3.0f) : cutC_;
        cut_[0] += cc * (cl - cut_[0]);
        cut_[1] += cc * (cr - cut_[1]);
        const float k = 1.0f / q_;
        for (int c = 0; c < 2; ++c)
        {
            const float fc = cutoffHz(cut_[c]);
            const float g = coefG(fc, fs_);
            svfA_[c].set(g, k);
            svfB_[c].set(g, k);
            svfLoop_[c].set(coefG(fc * 2.0f, fs_), 1.41421356f);              // no peak: the loop gain stays under 1
        }
        if (!(std::isfinite(y1L_) && std::isfinite(y1R_)) || !(std::isfinite(xl) && std::isfinite(xr))) clearState_ = true;
    }

    void tick(float xl, float xr, float& outL, float& outR)
    {
        if (--ctl_ <= 0)
        {
            ctl_ = kCtl;
            control(xl, xr);
            if (clearState_)
            {
                clearState_ = false;
                for (auto& l : fdn_) l.clear();
                for (auto& c : micro_) for (auto& l : c) l.clear();
                for (auto& c : ap_) for (auto& l : c) l.clear();
                for (auto& f : svfA_) f.clear();
                for (auto& f : svfB_) f.clear();
                for (auto& f : svfLoop_) f.clear();
                for (float& d : fdnDamp_) d = 0.0f;
                for (auto& c : microDamp_) for (float& d : c) d = 0.0f;
                y1L_ = y1R_ = y0L_ = y0R_ = 0.0f;
                xl = xr = 0.0f;
            }
        }
        const float a = std::fabs(0.5f * (xl + xr));
        env_ += (a > env_ ? envAtk_ : envRel_) * (a - env_);

        // ---- micro loops: three short echoes a side that keep repeating ---------------------------------------------
        float x[2] = { xl + 1.0e-20f, xr + 1.0e-20f };
        float tap[2][kMicro];
        float pre[2];
        for (int c = 0; c < 2; ++c)
        {
            float sum = 0.0f;
            for (int i = 0; i < kMicro; ++i)
            {
                tap[c][i] = micro_[c][i].read(microRd_[c][i]);
                sum += tap[c][i];
            }
            pre[c] = x[c] * 0.5f + sum * 0.62f;
        }
        for (int c = 0; c < 2; ++c)
            for (int i = 0; i < kMicro; ++i)
            {
                // a little of the other side's echo leaks in, so a mono input spreads
                float fb = matrix_ == 1 ? tap[1 - c][i] : 0.82f * tap[c][i] + 0.18f * tap[1 - c][(i + 1) % kMicro];
                microDamp_[c][i] += microDampC_ * (fb - microDamp_[c][i]);
                float wv = x[c] * microIn_ + microDamp_[c][i] * microG_[c][i];
                if (rotQ_ > 0.0f) wv = std::trunc(wv / rotQ_) * rotQ_;              // bit rot: a short word, cut toward zero so it dies
                micro_[c][i].write(wv);
            }

        // ---- low-pass A, then the diffusers -------------------------------------------------------------------------
        for (int c = 0; c < 2; ++c)
        {
            float f = svfA_[c].lp(pre[c]) * qComp_;
            if (q_ > 12.0f) { svfA_[c].ic1 = softLimit(svfA_[c].ic1, 2.25f, 3.0f); svfA_[c].ic2 = softLimit(svfA_[c].ic2, 2.25f, 3.0f); }
            float v = pre[c] + filt_ * (f - pre[c]);
            for (int i = 0; i < kAp; ++i)
            {
                const float d = ap_[c][i].read(apLen_[c][i]);
                const float w = v + apG_ * d;
                ap_[c][i].write(w);
                v = d - apG_ * w;
            }
            pre[c] = v;
        }

        // ---- the cathedral: eight delay lines mixed by a Householder reflection ------------------------------------
        float o[kFdn];
        for (int i = 0; i < kFdn; ++i) o[i] = fdn_[i].read(fdnLen_[i]);
        for (int m = 0; m < 2; ++m)                                           // two lines breathe a little
        {
            modPh_[m] += modInc_[m];
            if (modPh_[m] >= 1.0f) modPh_[m] -= 1.0f;
            const float tri = 4.0f * std::fabs(modPh_[m] - 0.5f) - 1.0f;
            const int li = m == 0 ? 2 : 5;
            o[li] = fdn_[li].readFrac((float)fdnLen_[li] + modDepth_ * (1.0f + tri));
        }
        float s = 0.0f;
        for (int i = 0; i < kFdn; ++i) s += o[i];
        s *= 2.0f / kFdn;
        const float sign = matrix_ == 2 ? -1.0f : 1.0f;
        const float loopMix = 0.7f * filt_;
        for (int i = 0; i < kFdn; ++i)
        {
            float fb = sign * (o[i] - s);
            fdnDamp_[i] += dampC_ * (fb - fdnDamp_[i]);
            fb = fdnDamp_[i];
            if (i == 0 || i == 5)                                             // the low-pass crosses the reverb here too
            {
                const int c = i == 0 ? 0 : 1;
                fb += loopMix * (svfLoop_[c].lp(fb) - fb);
            }
            fdn_[i].write(pre[i & 1] * fdnIn_ + fb * fdnG_[i]);
        }
        float wl = 0.5f * (o[0] - o[2] + o[4] - o[6]);
        float wr = 0.5f * (o[1] - o[3] + o[5] - o[7]);

        // ---- low-pass B ---------------------------------------------------------------------------------------------
        float fl = svfB_[0].lp(wl) * qComp_, fr = svfB_[1].lp(wr) * qComp_;
        if (q_ > 12.0f)
            for (auto& f : svfB_) { f.ic1 = softLimit(f.ic1, 2.25f, 3.0f); f.ic2 = softLimit(f.ic2, 2.25f, 3.0f); }
        wl += filt_ * (fl - wl);
        wr += filt_ * (fr - wr);
        wl *= kWetTrim;
        wr *= kWetTrim;

        if (starve_ > 0.0f)                                                   // a dying supply: lopsided, sputtering
        {
            const float top = 1.0f - 0.92f * starve_, dz = 0.012f * starve_;
            for (float* w : { &wl, &wr })
            {
                float v = *w;
                v = v > dz ? v - dz : (v < -dz ? v + dz : 0.0f);
                v = std::min(top, std::max(-0.55f * top, v));
                *w = v * (1.0f + 1.5f * starve_);
            }
        }
        outL = wl;
        outR = wr;
    }

    Settings s_;
    float fs_ = 48000.0f;
    Line fdn_[kFdn], micro_[2][kMicro], ap_[2][kAp];
    uint32_t fdnLen_[kFdn] = {}, microLen_[2][kMicro] = {}, microRd_[2][kMicro] = {}, apLen_[2][kAp] = {};
    float fdnG_[kFdn] = {}, fdnDamp_[kFdn] = {}, microG_[2][kMicro] = {}, microDamp_[2][kMicro] = {};
    float fdnIn_ = 0.3f, microIn_ = 0.3f, apG_ = 0.5f, q_ = 3.0f, qComp_ = 1.0f, rotQ_ = 0.0f, starve_ = 0.0f;
    int matrix_ = 0, mode_ = 0;
    float freq_ = 0.5f, filt_ = 0.5f;
    Svf svfA_[2], svfB_[2], svfLoop_[2];
    float gainC_ = 0.01f, govC_ = 0.001f, inC_ = 0.0001f, holdC_ = 1.0f, envAtk_ = 0.01f, envRel_ = 0.001f, cutC_ = 0.01f;
    float dampC_ = 0.5f, microDampC_ = 0.5f, modInc_[2] = {}, modPh_[2] = {}, modDepth_ = 7.0f;
    float acc_ = 0.0f, accL_ = 0.0f, accR_ = 0.0f;
    int accN_ = 0, ctl_ = 0, hostCtl_ = 0;
    float y0L_ = 0, y0R_ = 0, y1L_ = 0, y1R_ = 0;
    float logR_ = 0.0f, ratio_ = 1.0f;
    bool ratioInit_ = false, cutInit_ = false, clearState_ = false;
    float env_ = 0.0f, lfoPh_ = 0.0f, cut_[2] = { 0.5f, 0.5f };
    float eng_ = 1.0f, mixWet_ = -1.0f, mixDry_ = -1.0f, outG_ = -1.0f, widthS_ = -1.0f;
    float hpL_ = 0.0f, hpR_ = 0.0f;
    float pIn_ = 0.0f, pHold_ = 0.0f, pWet_ = 0.0f, gov_ = 1.0f;
    float jit_ = 0.0f, jitTarget_ = 0.0f;
    int jitCount_ = 0;
    uint32_t rng_ = 0x2545F491u;
};

}  // namespace sp
