#pragma once
#include <algorithm>
#include <cmath>

namespace particle_radius_settings
{
constexpr const char *CurrentKey = "ParticleLightRadiusV2";
constexpr const char *LegacyKey = "ParticleLightRadius";
constexpr const char *UnitsKey = "ParticleLightRadiusUnits";
constexpr int Version = 2;
constexpr float Reference = 5.0f;
constexpr float LegacyMinimum = 0.25f, LegacyMaximum = 16.0f;
constexpr float Minimum = LegacyMinimum / Reference;
constexpr float Maximum = LegacyMaximum / Reference;
constexpr float Default = Maximum;

inline float Clean(float value)
{
    return std::isfinite(value) ? std::clamp(value, Minimum, Maximum) : Default;
}

inline float FromLegacy(float value)
{
    // Preserve the former clamp and invalid-value fallback before changing
    // units. Old 5x becomes current 1x; old 1x remains the same reach at 0.2x.
    const float previous = std::isfinite(value) ? std::clamp(value, LegacyMinimum, LegacyMaximum) : 1.0f;
    return previous / Reference;
}

inline float ToLegacy(float value)
{
    return Clean(value) * Reference;
}

template<class Get, class Set, class Has> float Load(Get get, Set set, Has present)
{
    float current = Default, legacy = 1.0f;
    // Presence is separate from numeric parsing: a malformed saved current
    // choice still takes precedence, and malformed legacy values retain the
    // old fallback instead of silently acquiring the larger fresh baseline.
    const bool modern = present(CurrentKey);
    const bool parsedCurrent = modern && get(CurrentKey, current);
    const bool old = !modern && present(LegacyKey);
    if (old) get(LegacyKey, legacy);
    const float value = modern ? Clean(current) : old ? FromLegacy(legacy) : Default;
    int version = 0;
    get(UnitsKey, version);
    // Publish value before marker. Retaining the immutable legacy key makes
    // interruption safe, and a marker alone never suppresses conversion.
    if (!modern || !parsedCurrent || current != value) set(CurrentKey, value);
    if (version < Version) set(UnitsKey, Version);
    return value;
}

template<class Set> void Store(float value, Set set)
{
    set(CurrentKey, Clean(value));
    set(UnitsKey, Version);
}
}
