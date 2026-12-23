// spirez_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "spirez_engine.h"
#include "spirez_params.h"

#include <algorithm>
#include <cmath>
#include <initializer_list>

namespace spp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                        // Level: 0 dB
    64, 64, 0,                 // Length 5.2 s, Frequency noon, Mode Man
    64, 0, 64,                 // Mix 50 %, Preset Live, Filter 50 %
    0, 1,                      // Stretch off, Activate on
    50, 67, 64, 0, 1,          // Morph 1.6 s, Reso Q 3, Width 100 %, Lo Cut off, Tails on
    0, 0, 0, 0, 0, 0, 0, 0,    // BENT
};

inline sp::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    sp::Settings s;
    s.level = v[kLevel]; s.length = v[kLength]; s.frequency = v[kFrequency]; s.mix = v[kMix]; s.filter = v[kFilter];
    s.mode = std::clamp(i(kMode), 0, 2);
    s.preset = std::clamp(i(kPreset), 0, 8);
    s.stretch = b(kStretch); s.engage = b(kEngage); s.tails = b(kTails);
    s.morph = v[kMorph]; s.reso = v[kReso]; s.width = v[kWidth]; s.lowCut = v[kLowCut];
    s.bend = b(kBend);
    s.bXtal = v[kBXtal]; s.bJitter = v[kBJitter]; s.bAddr = v[kBAddr]; s.bRot = v[kBRot];
    s.bSqueal = v[kBSqueal]; s.bStarve = v[kBStarve];
    s.bMatrix = std::clamp(i(kBMatrix), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs. Mode 0 = Man, 1 = Env, 2 = LFO. The last four carry bends.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Stone Chapel", { { kLength, 40 }, { kFrequency, 84 }, { kMix, 44 }, { kFilter, 36 } } },
        { "Cathedral Wash", { { kLength, 96 }, { kFrequency, 60 }, { kMix, 62 }, { kFilter, 70 } } },
        { "Micro Loop Halo", { { kLength, 78 }, { kFrequency, 74 }, { kMix, 70 }, { kFilter, 20 }, { kReso, 40 } } },
        { "Tidal Sweep", { { kMode, 2 }, { kLength, 88 }, { kFrequency, 38 }, { kMix, 66 }, { kFilter, 104 } } },
        { "Slow Panner", { { kMode, 2 }, { kLength, 100 }, { kFrequency, 14 }, { kMix, 72 }, { kFilter, 127 }, { kWidth, 100 } } },
        { "Chewy Flange", { { kMode, 2 }, { kLength, 62 }, { kFrequency, 100 }, { kMix, 56 }, { kFilter, 118 }, { kReso, 88 } } },
        { "Pick Bloom", { { kMode, 1 }, { kLength, 72 }, { kFrequency, 88 }, { kMix, 58 }, { kFilter, 112 } } },
        { "Quack Hall", { { kMode, 1 }, { kLength, 50 }, { kFrequency, 110 }, { kMix, 52 }, { kFilter, 127 }, { kReso, 84 } } },
        { "Drone Keep", { { kLength, 122 }, { kFrequency, 54 }, { kMix, 78 }, { kFilter, 92 } } },
        { "Half Speed Abbey", { { kStretch, 1 }, { kLength, 86 }, { kFrequency, 70 }, { kMix, 64 }, { kFilter, 60 } } },
        { "Tape Slowdown", { { kStretch, 1 }, { kMorph, 96 }, { kLength, 70 }, { kFrequency, 82 }, { kMix, 60 }, { kFilter, 48 } } },
        { "Dungeon", { { kLength, 110 }, { kFrequency, 22 }, { kMix, 78 }, { kFilter, 127 }, { kReso, 78 } } },
        { "Glass Hall", { { kLength, 60 }, { kFrequency, 114 }, { kMix, 50 }, { kFilter, 30 }, { kLowCut, 46 } } },
        { "Drum Room", { { kLength, 18 }, { kFrequency, 96 }, { kMix, 34 }, { kFilter, 24 }, { kLowCut, 52 } } },
        { "Keys Cloud", { { kLength, 90 }, { kFrequency, 78 }, { kMix, 54 }, { kFilter, 56 }, { kWidth, 110 }, { kLowCut, 36 } } },
        { "Send: Wet Only", { { kMix, 127 }, { kLength, 84 }, { kFrequency, 70 }, { kFilter, 64 }, { kLowCut, 40 } } },
        { "Bent: Slow Crystal", { { kBend, 1 }, { kBXtal, 70 }, { kBJitter, 30 }, { kLength, 80 }, { kMix, 66 } } },
        { "Bent: Seasick Bells", { { kBend, 1 }, { kBJitter, 96 }, { kBAddr, 60 }, { kLength, 74 }, { kFilter, 30 }, { kMix, 64 } } },
        { "Bent: Whistling Keep", { { kBend, 1 }, { kBSqueal, 84 }, { kMode, 2 }, { kFrequency, 44 }, { kFilter, 127 }, { kLength, 70 }, { kMix, 56 } } },
        { "Bent: Rotten Mortar", { { kBend, 1 }, { kBRot, 92 }, { kBStarve, 40 }, { kBMatrix, 1 }, { kLength, 66 }, { kMix, 62 } } },
    };
    return p;
}

}  // namespace spp
