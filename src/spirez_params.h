// spirez_params.h - Spirez parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The pedal's face, strip by strip: LENGTH and FREQUENCY (big knobs), the MAN / ENV / LFO toggle between them, MIX,
// PRESET and FILTER (small knobs), the STRETCH and ACTIVATE footswitches. Everything else is ours and lives on the
// deck. Knobs are 0..127 like the rest of the family.

#pragma once

namespace spp {

enum P
{
    kLevel,                                     // output trim, +-12 dB. Parameter 0 is nudged by the host on load.
    // --- the pedal face --------------------------------------------------------------------------------------------
    kLength,                                    // LENGTH: decay time and density of the reverb
    kFrequency,                                 // FREQUENCY: cutoff (Man), envelope sensitivity (Env) or LFO rate (LFO)
    kMode,                                      // MAN / ENV / LFO: what moves the filter
    kMix,                                       // MIX: dry / wet
    kPreset,                                    // PRESET: Live (the knobs) or one of eight built-in scenes
    kFilter,                                    // FILTER: how much of the resonant low-pass is in the reverb paths
    kStretch,                                   // STRETCH footswitch: the whole machine runs at half clock
    kEngage,                                    // ACTIVATE footswitch
    // --- ours, on the deck -----------------------------------------------------------------------------------------
    kMorph,                                     // how long STRETCH takes to bend down / back up (the pedal's hold layer)
    kReso,                                      // resonance of the low-pass (fixed inside the pedal)
    kWidth,                                     // stereo width of the effect, 0..200 %
    kLowCut,                                    // high-pass on the effect only
    kTails,                                     // On = the reverb rings out after ACTIVATE is switched off
    // --- BENT page: circuit bends on the DSP board, all inert while Bend is down ----------------------------------
    kBXtal, kBJitter, kBAddr, kBRot, kBSqueal, kBStarve, kBMatrix, kBend,
    kNumParams
};

}  // namespace spp
