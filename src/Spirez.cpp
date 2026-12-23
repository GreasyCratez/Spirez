// Spirez.cpp - Spirez: a stereo reverberant filter for standalone MPCs, modelled on the behaviour of a boutique
// "reverberant filter" pedal: micro loops into a cathedral reverb with a resonant low-pass woven through both, and a
// footswitch that slows the whole machine to half speed.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/spirez_engine.h (signal flow in its header), the parameter list in src/spirez_params.h, the
// defaults / settings map / factory programs in src/spirez_map.h (shared with the tests). This file feeds the engine
// and formats the values for the screen.
//
// Threads (the MoodRing 0.1.3 way): Spirez never calls the host, never writes its own parameters and starts no
// threads. prepare() / reset() can arrive on the UI thread while process() runs (host contract), so they only raise a
// flag and the engine is reset at the start of the next block, on the audio thread. The delay lines are allocated once,
// in the constructor. The lamps are drawn by the skin straight from the Activate and Stretch parameters.
//
// MIDI: effects get none on the MPC.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "spirez_engine.h"
#include "spirez_map.h"
#include "spirez_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace spp;

class Spirez : public mpc::Plugin
{
public:
    Spirez() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);                     // output trim; parameter 0 is nudged by the host on load
        // the pedal face
        knob("length", "Length", kLength);                  // decay time and density
        knob("frequency", "Frequency", kFrequency);         // cutoff / envelope sensitivity / LFO rate, by Mode
        addParam(choiceParam("mode", "Mode", { "Man", "Env", "LFO" }, (int)kDef[kMode]));
        knob("mix", "Mix", kMix);                           // dry / wet
        addParam(choiceParam("preset", "Preset", { "Live", "1", "2", "3", "4", "5", "6", "7", "8" }, (int)kDef[kPreset]));
        knob("filter", "Filter", kFilter);                  // how much low-pass is in the reverb paths
        sw("stretch", "Stretch", kStretch);                 // half clock: twice as long, an octave down
        sw("engage", "Activate", kEngage);                  // the pedal's on / off
        // ours, on the deck
        knob("morph", "Morph", kMorph);                     // how long Stretch takes to bend
        knob("reso", "Reso", kReso);                        // resonance of the low-pass
        knob("width", "Width", kWidth);                     // stereo width of the effect
        knob("lowcut", "Lo Cut", kLowCut);                  // high-pass on the effect
        sw("tails", "Tails", kTails);                       // the reverb rings out after Activate goes off
        // BENT page: circuit bends on the DSP board. Plugin-only; inert while Bend is down.
        knob("b_xtal", "Xtal", kBXtal);                     // a pot on the crystal: the clock runs slow
        knob("b_jitter", "Jitter", kBJitter);               // a finger on the timing cap: the clock wanders
        knob("b_addr", "Addr", kBAddr);                     // an address line tied low: the micro loops shorten
        knob("b_rot", "Rot", kBRot);                        // fewer memory bits in the micro loops
        knob("b_squeal", "Squeal", kBSqueal);               // the filter's resonance pulled up until it whistles
        knob("b_starve", "Starve", kBStarve);               // a dying supply on the output stage
        addParam(choiceParam("b_matrix", "Matrix", { "Stock", "Cross", "Invert" }, 0));   // the feedback wiring
        addParam(boolParam("b_bend", "Bend", false));                                      // the master: down = stock
        if (numParams() != kNumParams) mpc::log("Spirez: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(false); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        engine_.set(toSettings(v));

        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x * 100.0f)); out = buf; };
        auto hz = [&](float f)
        {
            if (f >= 1000.0f) std::snprintf(buf, sizeof buf, "%.1f kHz", (double)(f / 1000.0f));
            else std::snprintf(buf, sizeof buf, "%d Hz", (int)std::lround(f));
            out = buf;
        };
        switch (index)
        {
            case kLevel:
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)sp::levelDb(v)); out = buf; return true;
            case kLength:
                std::snprintf(buf, sizeof buf, "%.1f s", (double)sp::lengthSec(v)); out = buf; return true;
            case kFrequency:
            {
                const int mode = (int)std::lround(param(kMode).toPlain(getNormalised(kMode)));
                if (mode == 1) { std::snprintf(buf, sizeof buf, "Sens %d %%", (int)std::lround(sp::frac127(v) * 100.0f)); out = buf; }
                else if (mode == 2) { std::snprintf(buf, sizeof buf, "%.2f Hz", (double)sp::lfoHz(v)); out = buf; }
                else hz(sp::cutoffHz(sp::frac127(v)));
                return true;
            }
            case kMix: case kFilter: pct(sp::frac127(v)); return true;
            case kWidth: pct(sp::widthAmt(v)); return true;
            case kMorph:
            {
                const float s = sp::morphSec(v);
                if (s < 0.004f) out = "Instant";
                else { std::snprintf(buf, sizeof buf, "%.1f s", (double)s); out = buf; }
                return true;
            }
            case kReso:
                std::snprintf(buf, sizeof buf, "Q %.1f", (double)sp::resoQ(v)); out = buf; return true;
            case kLowCut:
            {
                const float f = sp::lowCutHz(v);
                if (f <= 0.0f) out = "Off"; else hz(f);
                return true;
            }
            case kBXtal: case kBJitter: case kBAddr: case kBRot: case kBSqueal: case kBStarve:
                if (iv <= 0) { out = "Off"; return true; }
                pct(sp::frac127(v)); return true;
            default: break;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Spirez";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'p', 'r', 'z');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    sp::Engine engine_;
    double fs_ = 48000.0;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Spirez)
